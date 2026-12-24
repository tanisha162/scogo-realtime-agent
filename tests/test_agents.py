"""Tests for the pieces, then for the whole agents. Times are real (a few seconds each)."""

import asyncio
import random

from realtime_agent.episode import run_episode
from realtime_agent.model import ModelConfig, SimulatedModel, parse_click
from realtime_agent.pipelined import Intent, LatestFrame, PendingClick, PipelinedAgent
from realtime_agent.sim import Frame, World, make_scenario


def run(coroutine):
    return asyncio.run(coroutine)


async def many(jobs):
    """Run several episodes at the same time to save waiting."""
    return await asyncio.gather(*(run_episode(*job) for job in jobs))


# ---------- small pieces ----------

def test_parse_click_accepts_a_good_command():
    click = parse_click("CLICK save_button 120 300\n")
    assert (click.target, click.x, click.y) == ("save_button", 120, 300)


def test_parse_click_rejects_bad_commands():
    assert parse_click("NOOP\n") is None
    assert parse_click("CLICK nothing_here 1 2") is None        # unknown target
    assert parse_click("CLICK save_button abc 2") is None       # not numbers
    assert parse_click("CLICK save_button 99999 2") is None     # off the screen
    assert parse_click("") is None


def test_latest_frame_keeps_only_the_newest_and_counts_replaced_frames():
    slot = LatestFrame()
    for i in range(5):
        slot.put(Frame(i, 0.0, (), i))
    assert slot.peek().frame_id == 4
    assert slot.replaced_unread == 4       # 4 frames were thrown away unread
    slot.take()
    slot.put(Frame(5, 0.0, (), 5))
    assert slot.replaced_unread == 4       # that one was read, nothing new was lost


def test_noise_is_not_a_change_but_a_moved_button_is():
    layout = (("save_button", 1, 2),)
    a, b = Frame(1, 0.0, layout, noise=1), Frame(2, 0.1, layout, noise=2)
    c = Frame(3, 0.2, (("save_button", 1, 42),), noise=3)
    assert not b.changed_from(a)
    assert c.changed_from(b)
    assert a.changed_from(None)


def test_intent_resets_handled_only_when_the_text_changes():
    async def check():
        intent = Intent()
        intent.update("click the save", False)
        intent.handled = True
        intent.update("click the save", True)           # same text, now final
        assert intent.handled and intent.final
        intent.update("click the cancel", False)        # different text
        assert not intent.handled and not intent.final
    run(check())


def test_model_reads_coordinates_from_the_frame_it_was_given():
    async def check():
        world = World("save_button", shift_at=0.0)       # UI is already shifted
        model = SimulatedModel(ModelConfig(speed=0.01), random.Random(1))
        text = ""
        async for token in model.stream(world.capture(), "click the save button", warm=True):
            text += token
        assert parse_click(text).y == 340
        assert model.calls == 1
    run(check())


# ---------- the executor, one decision at a time ----------

def make_agent(shift_at=None):
    scenario = make_scenario("plain", random.Random(0))
    world = World("save_button", shift_at=shift_at)
    agent = PipelinedAgent(world, scenario, SimulatedModel(ModelConfig(), random.Random(0)))
    agent.slot.put(world.capture())
    return agent, world


def test_execute_drops_a_command_made_for_an_old_sentence():
    async def check():
        agent, world = make_agent()
        agent.intent.update("click the cancel button", True)
        pending = PendingClick(parse_click("CLICK save_button 120 300"), "click the save button", 1)
        assert await agent.handle(pending) == "stale"
        assert world.clicks == []
    run(check())


def test_execute_re_aims_when_the_ui_moved():
    async def check():
        agent, world = make_agent(shift_at=0.0)           # buttons are 40 px lower now
        agent.slot.put(world.capture())
        agent.intent.update("click the save button", True)
        pending = PendingClick(parse_click("CLICK save_button 120 300"), "click the save button", 1)
        assert await agent.handle(pending) == "clicked"
        assert (world.clicks[0].x, world.clicks[0].y) == (120, 340)
        assert world.clicks[0].correct and agent.retargeted == 1
    run(check())


def test_execute_waits_for_the_final_sentence_in_safe_mode():
    async def check():
        agent, world = make_agent()
        agent.intent.update("click the save button", False)       # still being spoken
        pending = PendingClick(parse_click("CLICK save_button 120 300"), "click the save button", 1)
        task = asyncio.create_task(agent.handle(pending))
        await asyncio.sleep(0.1)
        assert not task.done() and world.clicks == []             # waiting
        agent.intent.update("click the save button", True)        # now final
        assert await asyncio.wait_for(task, 1) == "clicked"
    run(check())


def test_execute_drops_a_command_whose_target_left_the_screen():
    async def check():
        agent, world = make_agent()
        agent.slot.put(Frame(9, 0.0, (("cancel_button", 260, 300),), 9))   # save_button is gone
        agent.intent.update("click the save button", True)
        pending = PendingClick(parse_click("CLICK save_button 120 300"), "click the save button", 1)
        assert await agent.handle(pending) == "missing"
        assert world.clicks == []
    run(check())


# ---------- whole agents ----------

def test_pipelined_answers_in_under_a_second_and_beats_the_sequential_loop():
    results = run(many([("pipelined", "plain", s) for s in range(4)]
                       + [("sequential", "plain", s) for s in range(4)]))
    pipelined = [r for r in results if r.mode == "pipelined"]
    sequential = [r for r in results if r.mode == "sequential"]
    assert all(r.correct for r in pipelined + sequential)
    assert all(r.latency < 1.0 for r in pipelined)
    assert min(r.latency for r in sequential) > max(r.latency for r in pipelined)


def test_pipelined_survives_ui_changes_that_break_the_sequential_agent():
    jobs = [(mode, "ui_shift", seed) for mode in ("pipelined", "sequential") for seed in range(12)]
    results = run(many(jobs))
    pipelined = [r for r in results if r.mode == "pipelined"]
    sequential = [r for r in results if r.mode == "sequential"]
    assert all(r.correct for r in pipelined)
    assert any(r.retargeted for r in pipelined)           # re-aiming really happened
    assert not all(r.correct for r in sequential)         # the old loop clicks the wrong spot sometimes


def test_changing_the_sentence_is_safe_by_default_and_wrong_when_eager():
    results = run(many([("pipelined", "revision", s) for s in range(4)]
                       + [("pipelined_eager", "revision", s) for s in range(4)]))
    safe = [r for r in results if r.mode == "pipelined"]
    eager = [r for r in results if r.mode == "pipelined_eager"]
    assert all(r.correct for r in safe)
    assert not any(r.correct for r in eager)              # it clicked "save" too early


def test_no_instruction_means_no_model_calls_until_the_user_speaks():
    result = run(run_episode("pipelined", "plain", 0))
    first_call = [e for e in result.events if e[1] == "INFER" and "model call" in e[2]][0]
    assert first_call[0] >= 1.0                           # nothing was paid for while idle
    baseline = run(run_episode("sequential", "plain", 0))
    assert baseline.model_calls > result.model_calls

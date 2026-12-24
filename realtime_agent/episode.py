"""Run one test situation with one agent and measure what happened."""

import asyncio
import random
from dataclasses import dataclass

from realtime_agent.model import ModelConfig, SimulatedModel
from realtime_agent.pipelined import PipelinedAgent
from realtime_agent.sequential import SequentialAgent
from realtime_agent.sim import World, make_scenario

MODES = ("sequential", "pipelined", "pipelined_eager")
GIVE_UP_AFTER = 6.0     # seconds after the user stops talking


@dataclass
class Result:
    mode: str
    kind: str
    seed: int
    clicked: bool
    correct: bool           # the FIRST click was the right button in the right place
    latency: float          # seconds from "user stops talking" to the first click
    model_calls: int
    frames_captured: int
    frames_changed: int     # frames that passed the change filter (pipelined only)
    retargeted: int         # clicks re-aimed because the UI moved
    events: list


def build_agent(mode, world, scenario, model):
    if mode == "sequential":
        return SequentialAgent(world, scenario, model)
    if mode == "pipelined":
        return PipelinedAgent(world, scenario, model, require_final=True)
    if mode == "pipelined_eager":
        return PipelinedAgent(world, scenario, model, require_final=False)
    raise ValueError("unknown mode: " + mode)


async def run_episode(mode, kind, seed, config=None):
    rng = random.Random(seed)
    scenario = make_scenario(kind, rng)
    world = World(scenario.target, shift_at=scenario.shift_at)
    model = SimulatedModel(config or ModelConfig(), random.Random(seed + 1000))
    agent = build_agent(mode, world, scenario, model)

    tasks = [asyncio.create_task(c) for c in agent.coroutines()]
    deadline = scenario.speech_end + GIVE_UP_AFTER
    while not world.clicks and world.now() < deadline:
        await asyncio.sleep(0.01)
    for task in tasks:
        task.cancel()
    await asyncio.gather(*tasks, return_exceptions=True)

    first = world.clicks[0] if world.clicks else None
    if mode == "sequential":
        captured, changed = agent.iterations, agent.iterations
    else:
        captured, changed = agent.frames_captured, agent.frames_changed
    return Result(
        mode=mode, kind=kind, seed=seed,
        clicked=first is not None,
        correct=bool(first and first.correct),
        latency=(first.at - scenario.speech_end) if first else float("nan"),
        model_calls=model.calls,
        frames_captured=captured,
        frames_changed=changed,
        retargeted=getattr(agent, "retargeted", 0),
        events=world.events,
    )

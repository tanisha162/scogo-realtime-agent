"""The pipelined agent: observe, listen, infer and execute run at the same time.

observe()  watches the screen at 30 FPS and keeps only the newest frame.
listen()   follows the user's words as they are spoken.
infer()    starts the model as soon as there is something worth asking.
execute()  checks each command against the CURRENT screen and runs it.

Answers to the four hard questions from the challenge:
  1. 30 FPS screen, slow model  -> the frame slot only keeps the newest frame,
     and frames that only differ by noise are thrown away.
  2. UI changes while the model works -> execute() looks up the target in the
     newest frame and clicks where it is NOW (or drops the command).
  3. User changes the sentence -> the running model call is cancelled, and a
     command made for the old sentence is dropped as stale.
  4. Cost -> the model is only called when there is an instruction to act on.
     No instruction, no model call, however much the screen changes.
"""

import asyncio
from dataclasses import dataclass

from realtime_agent.model import Click, parse_click
from realtime_agent.sim import screen_stream, speech_stream

MIN_WORDS = 3   # do not pay for a model call on one or two words


class LatestFrame:
    """A slot that holds only the newest frame (this is the back pressure)."""

    def __init__(self):
        self.frame = None
        self.unread = False
        self.replaced_unread = 0    # frames that were replaced before anyone used them

    def put(self, frame):
        if self.unread:
            self.replaced_unread += 1
        self.frame = frame
        self.unread = True

    def peek(self):
        return self.frame

    def take(self):
        self.unread = False
        return self.frame


class Intent:
    """What the user has said so far."""

    def __init__(self):
        self.text = ""
        self.final = False          # True once speech-to-text says the sentence is finished
        self.handled = False        # True once a click was executed for this text
        self.updated = asyncio.Event()

    def update(self, text, final):
        if text != self.text:
            self.text = text
            self.handled = False
        self.final = final
        self.updated.set()


@dataclass
class PendingClick:
    click: Click
    intent_text: str    # the sentence this command was made for
    frame_id: int       # the screenshot the model was looking at


class PipelinedAgent:
    def __init__(self, world, scenario, model, require_final=True):
        self.world = world
        self.scenario = scenario
        self.model = model
        # True  = wait until the sentence is final before clicking (safe).
        # False = click as soon as the command is fully streamed (fast, risky).
        self.require_final = require_final

        self.slot = LatestFrame()
        self.intent = Intent()
        self.state_changed = asyncio.Event()
        self.actions = asyncio.Queue()

        self.gen_task = None        # the model call that is running now
        self.gen_text = None        # the sentence that model call is for
        self.produced_text = None   # the last sentence we already got an answer for

        self.frames_captured = 0
        self.frames_changed = 0
        self.retargeted = 0
        self.dropped_stale = 0

    def coroutines(self):
        return [self.observe(), self.listen(), self.infer(), self.execute()]

    # ---- loop 1: see ----------------------------------------------------
    async def observe(self):
        previous = None
        async for frame in screen_stream(self.world):
            self.frames_captured += 1
            if frame.changed_from(previous):
                previous = frame
                self.frames_changed += 1
                self.slot.put(frame)
                self.state_changed.set()
            # Frames with only noise are dropped here. Nothing else sees them.

    # ---- loop 2: hear ---------------------------------------------------
    async def listen(self):
        async for text, final in speech_stream(self.world, self.scenario.speech):
            self.intent.update(text, final)
            self.world.log("HEAR", "%r%s" % (text, " [final]" if final else ""))
            self.state_changed.set()

    # ---- loop 3: think --------------------------------------------------
    async def infer(self):
        while True:
            await self.state_changed.wait()
            self.state_changed.clear()

            text = self.intent.text
            if self.intent.handled or len(text.split()) < MIN_WORDS:
                continue    # nothing worth asking the model (this keeps cost low)

            running = self.gen_task is not None and not self.gen_task.done()
            if running and self.gen_text == text:
                continue    # already working on exactly this sentence
            if running:
                self.gen_task.cancel()      # the user changed the sentence
                self.world.log("INFER", "cancelled model call for %r" % self.gen_text)
            elif self.produced_text == text:
                continue    # we already have an answer for this sentence

            frame = self.slot.take()
            if frame is None:
                continue
            self.gen_text = text
            self.world.log("INFER", "model call for %r" % text)
            self.gen_task = asyncio.create_task(self.generate(frame, text))

    async def generate(self, frame, text):
        buffer = ""
        async for token in self.model.stream(frame, text, warm=True):
            buffer += token
            if buffer.endswith("\n"):       # one full command has been streamed
                click = parse_click(buffer)
                buffer = ""
                if click is not None:
                    self.world.log("INFER", "command ready: click %s at (%d, %d)"
                                   % (click.target, click.x, click.y))
                    await self.actions.put(PendingClick(click, text, frame.frame_id))
        self.produced_text = text

    # ---- loop 4: act ----------------------------------------------------
    async def execute(self):
        while True:
            pending = await self.actions.get()
            await self.handle(pending)

    async def handle(self, pending):
        """Decide what to do with one command. Returns what happened."""
        # Wait until the user has finished the sentence (unless eager mode).
        while True:
            if pending.intent_text != self.intent.text:
                self.dropped_stale += 1
                self.world.log("EXECUTE", "dropped stale command for %r" % pending.intent_text)
                return "stale"
            if self.intent.final or not self.require_final:
                break
            self.intent.updated.clear()
            await self.intent.updated.wait()

        # The screen may have changed since the model looked at it.
        # Find the target in the newest frame and click where it is now.
        frame = self.slot.peek()
        positions = {name: (x, y) for name, x, y in frame.layout}
        target = pending.click.target
        if target not in positions:
            self.world.log("EXECUTE", "%s is gone from the screen, dropped" % target)
            self.produced_text = None       # allow the model to try again
            self.state_changed.set()
            return "missing"

        x, y = positions[target]
        if (x, y) != (pending.click.x, pending.click.y):
            self.retargeted += 1
            self.world.log("EXECUTE", "UI moved: (%d, %d) -> (%d, %d), re-aimed"
                           % (pending.click.x, pending.click.y, x, y))
        self.world.click(target, x, y)
        self.intent.handled = True
        return "clicked"

"""The traditional agent: capture, send, wait for the whole answer, act, repeat."""

import asyncio

from realtime_agent.model import parse_click
from realtime_agent.sim import speech_stream


class SequentialAgent:
    def __init__(self, world, scenario, model):
        self.world = world
        self.scenario = scenario
        self.model = model
        self.final_text = ""        # this agent only trusts finished sentences
        self.iterations = 0

    def coroutines(self):
        return [self.listen(), self.loop()]

    async def listen(self):
        async for text, final in speech_stream(self.world, self.scenario.speech):
            if final:
                self.final_text = text

    async def loop(self):
        config = self.model.config
        while True:
            self.iterations += 1
            frame = self.world.capture()                      # 1. screenshot
            await asyncio.sleep(config.capture_cost * config.speed)   # ...and encode it
            instruction = self.final_text
            self.world.log("LOOP", "request %d (instruction: %r)" % (self.iterations, instruction))

            answer = ""                                       # 2. send, 3. wait for ALL of it
            async for token in self.model.stream(frame, instruction, warm=False):
                answer += token

            click = parse_click(answer)
            if click is not None:                             # 4. act
                self.world.click(click.target, click.x, click.y)
                return
            # nothing to do yet: go round again, and pay for another model call

"""A simulated multimodal model that streams its answer token by token.

The delays are ASSUMPTIONS, not measurements of a real model. They are all
in ModelConfig so they are easy to see and change. What the benchmark really
tests is how each agent design copes with those delays.
"""

import asyncio
from dataclasses import dataclass

from realtime_agent.sim import BASE_LAYOUT, SCREEN_HEIGHT, SCREEN_WIDTH

# Words the model recognises in the instruction.
KEYWORDS = {
    "save": "save_button",
    "cancel": "cancel_button",
    "submit": "submit_button",
    "close": "close_button",
}


@dataclass
class ModelConfig:
    speed: float = 1.0          # 2.0 means a model that is twice as slow
    cold_upload: float = 0.12   # a fresh HTTPS request: handshake + upload screenshot
    warm_upload: float = 0.02   # persistent connection: send only the new frame
    cold_ttft: float = 0.45     # time to first token, prompt not cached
    warm_ttft: float = 0.22     # time to first token, prompt prefix cached
    per_token: float = 0.02     # seconds per generated token
    capture_cost: float = 0.05  # sequential agent: screenshot + encode before each request


@dataclass
class Click:
    target: str
    x: int
    y: int


def parse_click(text):
    """Turn "CLICK save_button 120 300" into a Click. Anything else gives None."""
    parts = text.split()
    if len(parts) != 4 or parts[0] != "CLICK":
        return None
    target = parts[1]
    if target not in BASE_LAYOUT:
        return None
    if not (parts[2].isdigit() and parts[3].isdigit()):
        return None
    x, y = int(parts[2]), int(parts[3])
    if not (0 <= x <= SCREEN_WIDTH and 0 <= y <= SCREEN_HEIGHT):
        return None
    return Click(target, x, y)


class SimulatedModel:
    def __init__(self, config, rng):
        self.config = config
        self.rng = rng
        self.calls = 0          # every request is paid for, even if we cancel it

    async def stream(self, frame, intent_text, warm):
        """Yield the answer one token at a time.

        `warm` means a persistent connection with a cached prompt prefix.
        The model reads coordinates from the frame it was given, like a real
        model would. If the screen changes afterwards, those numbers are stale.
        """
        self.calls += 1
        c = self.config
        upload = c.warm_upload if warm else c.cold_upload
        first_token = c.warm_ttft if warm else c.cold_ttft
        first_token *= self.rng.uniform(0.8, 1.2)       # network and load vary
        await asyncio.sleep((upload + first_token) * c.speed)

        for token in self._answer(frame, intent_text):
            await asyncio.sleep(c.per_token * c.speed)
            yield token

    def _answer(self, frame, intent_text):
        positions = {name: (x, y) for name, x, y in frame.layout}
        for word, name in KEYWORDS.items():
            if word in intent_text and name in positions:
                x, y = positions[name]
                return ["CLICK", " ", name, " ", str(x), " ", str(y), "\n"]
        return ["NOOP", "\n"]

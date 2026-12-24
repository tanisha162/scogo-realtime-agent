"""A tiny simulated computer: a screen that streams frames and a user who speaks.

Everything here is fake on purpose, so the benchmark runs anywhere and is
repeatable. The agents in pipelined.py and sequential.py only touch the
screen through `screen_stream` and the voice through `speech_stream`, so a
real screen grabber and a real speech-to-text engine could replace them.
"""

import asyncio
import time
from dataclasses import dataclass

# Where each button sits on the screen when nothing has moved.
BASE_LAYOUT = {
    "save_button": (120, 300),
    "cancel_button": (260, 300),
    "submit_button": (400, 300),
    "close_button": (540, 300),
}
SCREEN_WIDTH = 800
SCREEN_HEIGHT = 600

# After the user stops talking, speech-to-text waits this long before it
# says "that sentence is final". Both agents live with the same delay.
ENDPOINT_DELAY = 0.25


@dataclass(frozen=True)
class Frame:
    """One screenshot. `layout` is what is on the screen: (name, x, y) items.

    `noise` changes on every frame (cursor blink, animation). It is NOT a
    real change, so it is left out of the comparison in changed_from().
    """
    frame_id: int
    taken_at: float
    layout: tuple
    noise: int

    def changed_from(self, other):
        return other is None or self.layout != other.layout


@dataclass
class Click:
    at: float          # seconds since the run started
    target: str
    x: int
    y: int
    correct: bool      # right button AND right place on the screen at that moment


class World:
    """The simulated screen. It also records every click that is executed."""

    def __init__(self, intended_target, shift_at=None, shift_dy=40):
        self.start = time.monotonic()
        self.intended_target = intended_target
        self.shift_at = shift_at      # time when the whole UI jumps down
        self.shift_dy = shift_dy
        self.frames_made = 0
        self.clicks = []
        self.events = []              # (time, who, message) for the demo timeline

    def now(self):
        return time.monotonic() - self.start

    def log(self, who, message):
        self.events.append((self.now(), who, message))

    def positions(self):
        """Where every button really is, right now."""
        moved = self.shift_at is not None and self.now() >= self.shift_at
        dy = self.shift_dy if moved else 0
        return {name: (x, y + dy) for name, (x, y) in BASE_LAYOUT.items()}

    def capture(self):
        """Take a screenshot of the screen as it is at this moment."""
        self.frames_made += 1
        items = sorted((name, x, y) for name, (x, y) in self.positions().items())
        # A harmless clock widget that changes every 0.4 s. It is a real
        # change on screen, but it is not related to any instruction.
        items.append(("clock", int(self.now() / 0.4), 0))
        return Frame(self.frames_made, self.now(), tuple(items), noise=self.frames_made)

    def click(self, target, x, y):
        true_x, true_y = self.positions().get(target, (-1000, -1000))
        correct = (target == self.intended_target
                   and abs(x - true_x) <= 3 and abs(y - true_y) <= 3)
        self.clicks.append(Click(self.now(), target, x, y, correct))
        self.log("EXECUTE", "click %s at (%d, %d) -> %s"
                 % (target, x, y, "correct" if correct else "WRONG"))


@dataclass
class Scenario:
    name: str
    speech: list          # (time, text so far, is_final)
    speech_end: float     # when the user actually stops talking
    target: str           # the button the user really wants
    shift_at: float = None


def make_scenario(kind, rng):
    """Build one test situation. `rng` makes the random parts repeatable."""
    if kind == "plain":
        # The user says "click the save button". Nothing else happens.
        speech = [
            (1.0, "click", False),
            (1.3, "click the save", False),
            (1.9, "click the save button", False),
            (1.9 + ENDPOINT_DELAY, "click the save button", True),
        ]
        return Scenario("plain", speech, 1.9, "save_button")

    if kind == "ui_shift":
        # Same sentence, but the whole UI jumps down 40 px at a random moment
        # around the time the agent acts. (Stress test for stale coordinates.)
        speech = [
            (1.0, "click", False),
            (1.3, "click the save", False),
            (1.9, "click the save button", False),
            (1.9 + ENDPOINT_DELAY, "click the save button", True),
        ]
        return Scenario("ui_shift", speech, 1.9, "save_button",
                        shift_at=rng.uniform(1.9, 3.4))

    if kind == "revision":
        # The user changes their mind in the middle of the sentence.
        speech = [
            (1.0, "click", False),
            (1.3, "click the save", False),
            (1.9, "click the save no wait", False),
            (2.2, "click the cancel", False),
            (2.5, "click the cancel button", False),
            (2.5 + ENDPOINT_DELAY, "click the cancel button", True),
        ]
        return Scenario("revision", speech, 2.5, "cancel_button")

    raise ValueError("unknown scenario: " + kind)


async def screen_stream(world, fps=30):
    """Yield a new screenshot 30 times per second, forever."""
    while True:
        yield world.capture()
        await asyncio.sleep(1 / fps)


async def speech_stream(world, events):
    """Yield (text so far, is_final) at the times the speech engine reports them."""
    for at, text, final in events:
        wait = at - world.now()
        if wait > 0:
            await asyncio.sleep(wait)
        yield text, final

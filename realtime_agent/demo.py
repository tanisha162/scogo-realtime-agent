"""Watch one situation happen, with a timeline, for each agent design.

    python -m realtime_agent.demo                       # the UI-moves situation
    python -m realtime_agent.demo --scenario revision   # the user changes their mind
    python -m realtime_agent.demo --scenario plain --seed 3
"""

import argparse
import asyncio

from realtime_agent.episode import run_episode

MODE_NAMES = {
    "sequential": "TRADITIONAL (capture -> send -> wait -> act -> repeat)",
    "pipelined": "PIPELINED (observe / listen / infer / execute at the same time)",
    "pipelined_eager": "PIPELINED, EAGER (acts before the sentence is final)",
}


def print_result(result):
    print()
    print("=" * 78)
    print(MODE_NAMES[result.mode])
    print("=" * 78)
    for at, who, message in result.events:
        print("  %5.2fs  %-8s %s" % (at, who, message))
    print("-" * 78)
    if not result.clicked:
        print("  RESULT: no click at all")
    else:
        print("  RESULT: %s, %.2fs after the user stopped talking, %d model calls"
              % ("CORRECT click" if result.correct else "WRONG click",
                 result.latency, result.model_calls))


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--scenario", default="ui_shift",
                        choices=["plain", "ui_shift", "revision"])
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--modes", nargs="+",
                        default=["sequential", "pipelined"],
                        choices=["sequential", "pipelined", "pipelined_eager"])
    args = parser.parse_args()

    print("Scenario: %s (seed %d). 'Latency' = time from the moment the user stops talking."
          % (args.scenario, args.seed))
    # One after the other, so the timelines do not interleave.
    for mode in args.modes:
        print_result(await run_episode(mode, args.scenario, args.seed))


if __name__ == "__main__":
    asyncio.run(main())

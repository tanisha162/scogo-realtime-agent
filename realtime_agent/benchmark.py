"""Compare the traditional loop with the pipelined agent.

    python -m realtime_agent.benchmark            # 10 seeds, writes RESULTS.md
    python -m realtime_agent.benchmark --seeds 20

All model delays are ASSUMPTIONS (see ModelConfig in model.py). The numbers
show how each DESIGN copes with those delays, not how fast a real model is.
"""

import argparse
import asyncio
import json
import math
from dataclasses import asdict
from statistics import mean, median

from realtime_agent.episode import MODES, run_episode
from realtime_agent.model import ModelConfig

KINDS = ("plain", "ui_shift", "revision")
SPEEDS = (0.5, 1.0, 2.0, 3.0)


def percentile(values, p):
    if not values:
        return float("nan")
    values = sorted(values)
    index = min(len(values) - 1, math.ceil(p / 100 * len(values)) - 1)
    return values[index]


def summarize(results):
    """One row of numbers for a group of runs."""
    n = len(results)
    good = [r for r in results if r.correct]
    wrong = [r for r in results if r.clicked and not r.correct]
    good_latency = [r.latency for r in good]
    return {
        "runs": n,
        "correct_pct": 100 * len(good) / n,
        "wrong_pct": 100 * len(wrong) / n,
        "median_latency": median(good_latency) if good else float("nan"),
        "p95_latency": percentile(good_latency, 95),
        "under_1s_pct": 100 * sum(1 for r in good if r.latency < 1.0) / n,
        "model_calls": mean(r.model_calls for r in results),
        "frames_captured": mean(r.frames_captured for r in results),
        "frames_changed": mean(r.frames_changed for r in results),
        "retargeted": sum(r.retargeted for r in results),
    }


def seconds(value):
    return "-" if value != value else "%.2f s" % value    # value != value means "not a number"


async def run_all(seeds):
    by_group = {}
    for kind in KINDS:
        # All 3 modes x all seeds of one situation run at the same time (saves minutes).
        jobs = [(mode, kind, seed) for mode in MODES for seed in range(seeds)]
        for result in await asyncio.gather(*(run_episode(*job) for job in jobs)):
            by_group.setdefault((kind, result.mode), []).append(result)

    sensitivity = {}
    for speed in SPEEDS:
        config = ModelConfig(speed=speed)
        jobs = [(mode, "plain", seed, config)
                for mode in ("sequential", "pipelined") for seed in range(seeds)]
        for result in await asyncio.gather(*(run_episode(*job) for job in jobs)):
            sensitivity.setdefault((speed, result.mode), []).append(result)
    return by_group, sensitivity


def build_report(by_group, sensitivity, seeds):
    lines = []
    lines.append("# Benchmark results\n")
    lines.append("Simulated screen (30 FPS), simulated speech, simulated model. %d seeds per row. "
                 "Latency = time from the moment the user stops talking to the first click. "
                 "Latency is counted only for correct clicks. The last column of the first table "
                 "(under 1 s) is out of ALL runs, so a wrong or missing click counts as a miss.\n" % seeds)

    lines.append("## 1. Each situation, each design\n")
    lines.append("| Situation | Design | Correct first click | Wrong click | Median latency | p95 latency "
                 "| Under 1 s | Model calls | Frames seen | Frames that changed |")
    lines.append("|---|---|---|---|---|---|---|---|---|---|")
    summaries = {}
    for kind in KINDS:
        for mode in MODES:
            s = summarize(by_group[(kind, mode)])
            summaries["%s/%s" % (kind, mode)] = s
            lines.append("| %s | %s | %.0f%% | %.0f%% | %s | %s | %.0f%% | %.1f | %.0f | %.0f |" % (
                kind, mode, s["correct_pct"], s["wrong_pct"], seconds(s["median_latency"]),
                seconds(s["p95_latency"]), s["under_1s_pct"], s["model_calls"],
                s["frames_captured"], s["frames_changed"]))

    lines.append("\n## 2. How slow can the model be before the 1-second target is lost?\n")
    lines.append("Situation: plain. `speed` multiplies every model delay (2.0 = a model twice as slow).\n")
    lines.append("| Model speed | Design | Median latency | p95 latency | Under 1 s |")
    lines.append("|---|---|---|---|---|")
    sens_summaries = {}
    for speed in SPEEDS:
        for mode in ("sequential", "pipelined"):
            s = summarize(sensitivity[(speed, mode)])
            sens_summaries["%s/%s" % (speed, mode)] = s
            lines.append("| %.1fx | %s | %s | %s | %.0f%% |" % (
                speed, mode, seconds(s["median_latency"]), seconds(s["p95_latency"]), s["under_1s_pct"]))

    config = asdict(ModelConfig())
    lines.append("\n## 3. Assumptions behind these numbers\n")
    lines.append("```")
    for key, value in config.items():
        lines.append("%-14s = %s" % (key, value))
    lines.append("endpoint delay = 0.25 s (silence before speech-to-text says the sentence is final)")
    lines.append("screen         = 30 FPS, a clock widget that changes every 0.4 s, pixel noise on every frame")
    lines.append("```")
    return "\n".join(lines) + "\n", {"situations": summaries, "sensitivity": sens_summaries}


async def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--seeds", type=int, default=10)
    args = parser.parse_args()

    by_group, sensitivity = await run_all(args.seeds)
    report, numbers = build_report(by_group, sensitivity, args.seeds)
    print(report)
    with open("RESULTS.md", "w", encoding="utf-8") as f:
        f.write(report)
    with open("results.json", "w", encoding="utf-8") as f:
        json.dump(numbers, f, indent=2)
    print("written: RESULTS.md and results.json")


if __name__ == "__main__":
    asyncio.run(main())

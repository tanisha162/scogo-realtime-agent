# Findings

# Findings

## Summary

The latest run of the simulation (10 seeds per row) measured median latency of **0.37 s** from the end of
speech to the first click for the safe pipelined design, versus **1.44 s** for the sequential baseline.
Every pipelined plain-instruction run was under one second; none of the sequential runs were. These are
results under configured delays, not measurements of a real model or real computer.

Reproduce the benchmark with `python -m realtime_agent.benchmark`. Full generated tables and raw summary
statistics are in `RESULTS.md` and `results.json`.

## Scenarios

| Scenario | Design | Correct first click | Median latency | Under 1 s |
|---|---|---:|---:|---:|
| Plain | Sequential | 100% | 1.44 s | 0% |
| Plain | Pipelined, safe | 100% | 0.37 s | 100% |
| UI moves | Sequential | 60% | 1.48 s | 0% |
| UI moves | Pipelined, safe | 100% | 0.37 s | 100% |
| Instruction revised | Sequential | 100% | 1.37 s | 10% |
| Instruction revised | Pipelined, safe | 100% | 0.38 s | 100% |
| Instruction revised | Pipelined, eager | 0% | — | 0% |

The traditional loop waits until its current request finishes before beginning another. The pipelined
design overlaps inference with incoming speech, streams commands, and validates the target against the
latest frame before clicking. In the UI-move scenario it re-aimed 3 times across 10 seeds.

## Back pressure and model-call count

The screen simulator emits frames at 30 FPS. The pipelined agent stores only the latest frame instead of
building a queue, and ignores frame differences that are only noise. In the plain case it processed about
70 captured frames per run, of which about 6 passed the change filter, while making 2 model calls. The
sequential baseline made 5 calls for the same case.

Inference is gated until a recognized instruction reaches three words, so changing frames alone does not
cause model calls. A revised instruction cancels an in-flight generation and invalidates older commands;
the safe pipelined agent made 4 calls per revision run. Cancelled requests still count as calls in this
simulation.

## Safety and latency trade-off

The default design waits for the speech stream to mark the instruction final before acting. Eager mode
does not: it can click before the user finishes speaking. In the revision scenario, eager mode acted on
the partial "save" instruction and was wrong in all 10 runs. In the plain scenario it had a negative
latency (about -0.23 s), meaning it clicked before the end of speech; that apparent speedup is not safe
for instructions that may be revised.

Under the configured model delays, the pipelined design remained under one second in all 10 runs at 2x
the baseline model speed, but only 10% of runs at 3x. At baseline speed, the sequential median was
1.39 s, while the pipelined median was 0.36 s. The full sensitivity table is in `RESULTS.md`.

## Limits

- The screen, speech stream, and model are simulated. No live desktop capture, microphone, speech
  recognition, WebRTC, or model API is used; this repository does not include a live desktop demo.
- Model delays and the warm/cold timing differences are assumptions in `ModelConfig`, not measured
  network or model performance. There is no actual persistent connection or prompt cache in the simulator.
- The UI-move result is a seeded stress test that moves the simulated UI around action time; its error
  rate is not a prediction of real-world UI behavior.
- Correctness means the intended simulated button and coordinates were clicked. Ten seeds show the
  behavior under these test cases, not statistical guarantees.
- Benchmark times use real clocks and can vary by a few hundredths of a second between runs.

## Default timing assumptions

```
cold_upload  0.12 s   simulated fresh request and screenshot upload
warm_upload  0.02 s   simulated persistent-connection upload
cold_ttft    0.45 s   simulated first-token delay without prompt caching
warm_ttft    0.22 s   simulated first-token delay with a cached prompt prefix
per_token    0.02 s   simulated delay per generated token
capture_cost 0.05 s   simulated screenshot capture/encoding cost in sequential mode
endpoint     0.25 s   silence before simulated speech marks the sentence final
each first-token delay has +/-20% seeded random jitter
```

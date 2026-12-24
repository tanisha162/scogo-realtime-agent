# Benchmark results

Simulated screen (30 FPS), simulated speech, simulated model. 10 seeds per row. Latency = time from the moment the user stops talking to the first click. Latency is counted only for correct clicks. The last column of the first table (under 1 s) is out of ALL runs, so a wrong or missing click counts as a miss.

## 1. Each situation, each design

| Situation | Design | Correct first click | Wrong click | Median latency | p95 latency | Under 1 s | Model calls | Frames seen | Frames that changed |
|---|---|---|---|---|---|---|---|---|---|
| plain | sequential | 100% | 0% | 1.41 s | 1.65 s | 0% | 5.0 | 5 | 5 |
| plain | pipelined | 100% | 0% | 0.38 s | 0.41 s | 100% | 2.0 | 73 | 6 |
| plain | pipelined_eager | 100% | 0% | -0.23 s | -0.20 s | 100% | 1.0 | 54 | 5 |
| ui_shift | sequential | 60% | 40% | 1.47 s | 1.68 s | 0% | 5.0 | 5 | 5 |
| ui_shift | pipelined | 100% | 0% | 0.37 s | 0.43 s | 100% | 2.0 | 71 | 6 |
| ui_shift | pipelined_eager | 100% | 0% | -0.23 s | -0.20 s | 100% | 1.0 | 52 | 5 |
| revision | sequential | 100% | 0% | 1.43 s | 1.58 s | 10% | 5.8 | 6 | 6 |
| revision | pipelined | 100% | 0% | 0.38 s | 0.39 s | 100% | 4.0 | 89 | 8 |
| revision | pipelined_eager | 0% | 100% | - | - | 0% | 1.0 | 52 | 5 |

## 2. How slow can the model be before the 1-second target is lost?

Situation: plain. `speed` multiplies every model delay (2.0 = a model twice as slow).

| Model speed | Design | Median latency | p95 latency | Under 1 s |
|---|---|---|---|---|
| 0.5x | sequential | 0.80 s | 0.98 s | 100% |
| 0.5x | pipelined | 0.24 s | 0.24 s | 100% |
| 1.0x | sequential | 1.44 s | 1.63 s | 0% |
| 1.0x | pipelined | 0.43 s | 0.44 s | 100% |
| 2.0x | sequential | 2.21 s | 2.46 s | 0% |
| 2.0x | pipelined | 0.79 s | 0.88 s | 100% |
| 3.0x | sequential | 3.90 s | 4.49 s | 0% |
| 3.0x | pipelined | 1.11 s | 1.23 s | 10% |

## 3. Assumptions behind these numbers

```
speed          = 1.0
cold_upload    = 0.12
warm_upload    = 0.02
cold_ttft      = 0.45
warm_ttft      = 0.22
per_token      = 0.02
capture_cost   = 0.05
endpoint delay = 0.25 s (silence before speech-to-text says the sentence is final)
screen         = 30 FPS, a clock widget that changes every 0.4 s, pixel noise on every frame
```

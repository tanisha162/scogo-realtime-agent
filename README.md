# Real-time computer-use agent (prototype)

A prototype for the "put a computer-use agent to work in under a second" challenge.
It compares a **pipelined** agent (four loops running at the same time) with the **traditional**
loop (capture, send, wait, act, repeat) on a simulated screen, voice and model.

**Result in one line:** in the latest 10-seed simulation, median latency was 0.37 s from "user stops talking" to
the click, against 1.44 s for the traditional loop (assumed model delays; see `FINDINGS.md` for limitations).

Python 3.11+, standard library only (plus `pytest` for the tests).

## Run it

```bash
python -m realtime_agent.demo                         # a timeline: the UI moves while the agent acts
python -m realtime_agent.demo --scenario revision --modes pipelined pipelined_eager
python -m realtime_agent.benchmark                    # full benchmark, writes RESULTS.md
python -m pytest -q                                   # 14 tests (about 16 s, real clocks)
```

## How it works

```
screen (30 FPS) --observe()--> newest frame only --.
                                                    +--> infer() --model stream--> commands --> execute() --> click
voice (streaming text) --listen()--> intent -------'                                   ^
                                                                         checks the CURRENT screen first
```

| File | What it is |
|---|---|
| `realtime_agent/pipelined.py` | the four concurrent loops (the main idea) |
| `realtime_agent/sequential.py` | the traditional loop, for comparison |
| `realtime_agent/sim.py` | simulated screen (frames, moving UI, noise), simulated speech, test situations |
| `realtime_agent/model.py` | simulated streaming model and every delay assumption (`ModelConfig`) |
| `realtime_agent/episode.py` | runs one situation with one agent and measures it |
| `realtime_agent/benchmark.py`, `demo.py` | the comparison and the timeline view |

How the four hard questions are handled (details and numbers in `FINDINGS.md`):

1. **30 FPS versus a slow model:** `observe()` keeps only the newest frame and drops frames that differ only by noise.
2. **UI changes while the model answers:** `execute()` re-aims the click using the newest frame, or drops the command if the target is gone.
3. **Instruction changes mid-sentence:** the running model call is cancelled, old commands are dropped as stale, and clicks wait for the sentence to be final.
4. **Cost:** no model call until there is an instruction of at least 3 words, so a busy screen with no instruction costs nothing.

## Limits (please read)

- The screen, the voice and the model are **simulated**. No real screen capture, microphone, speech-to-text, WebRTC or
  model API is used, so there is **no live demo on a real desktop** here. The timeline demo and the benchmark are what is
  demonstrated.
- The model delays are assumptions, not measurements. Change them in `ModelConfig` and run the benchmark again.
- To go real: replace `screen_stream` (a screen grabber), `speech_stream` (streaming speech-to-text) and
  `SimulatedModel.stream` (a streaming multimodal model call that yields tokens). The agents need no other change.
  This has not been built or tested.

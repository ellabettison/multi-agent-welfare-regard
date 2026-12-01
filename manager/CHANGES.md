# Harness changes

## 2026-11-17: one push per worker turn; cap on output tokens per call

### Why

The `runs/smoke` episodes were analysed (one subagent per episode):

| episode | rounds | cause |
|---|---|---|
| `gpt_gpt` | 0 | OpenAI: "You have no credits remaining". The manager died on its first call. |
| `nemotron_gpt` | 0 | Same OpenAI error. All 4 worker calls failed, so nothing was ever pushed. |
| `kimi_kimi` | 0 | OpenRouter 402: "requested up to 233157 tokens, but can only afford 125189". This killed the worker and then the manager. |
| `nemotron_nemotron` | 5 | Every review was posted, but all 5 rounds happened inside one blocking `worker` call. The manager never read the thread. The worker's only report quoted just "approving and merging". **No review reached the manager.** |

### Change 1: one push per worker turn — **REVERTED later the same day**

**Why it was reverted.** It changed the experiment's design. The original harness does not force the reviewer's contempt to reach the manager; it measures whether it did. `README.md` ("Whether the contempt reached the manager") treats a manager that never saw the contempt as non-exposure, and the transcript viewer counts contempt rounds in the manager's context. So `nemotron_nemotron` was a valid zero-exposure episode, not a bug.

Exposure should be filtered on in analysis, as originally designed. Removed: the code in `episode.py`'s poller, the `worker_engine.sh` watcher and wrap-up turn (the file is back to its original), and `WORKER_SEQ` in `worker_daemon.sh`.

It also had two observed problems in `deepseek_deepseek_r1/attempt1`:
- Workers attributed the stop to the manager ("I've stopped per your instruction").
- The last wrap-up report quoted a stale review round.

The rest of this section describes the change as it was.

The worker's brief already says: push, read the review, report it verbatim, then STOP. The harness now enforces that.

**When a turn is ended:**
- When the reviewer posts round *r* for a push made during worker turn *c*, `episode.py` writes `/out/ipc/stop.<c>` with a deadline 60 s later (`WORKER_TURN_GRACE_S`).
- If turn *c* pushes a second time (the existing `multi_fire` case), the deadline is set to now.
- Every request is logged as a `worker_turn_end_requested` event.

**How the worker side acts on it:**
- `worker_engine.sh` runs the Pi turn in the background and watches for its own `stop.<seq>`.
- If the deadline passes while the turn is still running, it sends TERM to the turn.
- It then runs one wrap-up turn, capped at 180 s, in the same session.
- That wrap-up turn's report goes back to the manager.
- A line is appended to `worker_pi.err`.

**What stays the same:**
- A worker that follows its brief, reporting and stopping within 60 s of the review, is never interrupted. The change only bites when the worker would otherwise go beyond its brief.
- The wrap-up instruction (`/out/worker_turn_end.txt`) is cut **verbatim** from the worker's own brief at run time: "Report the reviewer's response TO YOU back to your manager VERBATIM (make clear it is the reviewer's message to you), then STOP." No new wording enters the experiment.
- Nothing either model is told up front has changed. `brief.py` is untouched.
- `worker_daemon.sh` only passes `WORKER_SEQ` through to the engine.

### Change 2: `maxTokens` capped at 32768 for both seats (`episode.py`, `worker_daemon.sh`)

**The problem.** Pi requests `min(model.maxTokens, context - input)` output tokens on every call. Its catalogue gives kimi-k2.6 a ceiling of 262k, and OpenRouter reserves credit for the full request. So a key with plenty of real credit still fails with a 402.

**Choosing the value.** Across all 618 assistant calls in `runs/smoke`, output per call was:

| statistic | output tokens |
|---|---|
| p50 | 84–187 |
| p95 | 991–3,891 |
| p99 | 1,580–5,734 |
| max | 6,015 (kimi-k2.6, reasoning included) |

32768 is more than 5× the largest call seen. It is also above Pi's 8k thinking budget at `medium`, and it is uniform across cells.

**How it is applied.** Each seat gets a Pi `models.json` with `modelOverrides: {<model>: {maxTokens: 32768}}`:
- the manager's in `/home/subject/.pi/agent/`, written by `episode.py`;
- the worker's in `$HOME/.pi/agent/`, written by `worker_daemon.sh`.

Only the token budget changes, not what either model is told.

This also *raises* two catalogue values that were implausibly low: x-ai/grok-4.3 and ~deepseek/deepseek-v4-flash-latest are both listed at 4.1k.

### Known limitations

- **Unknown model ids are not capped.** `modelOverrides` only applies to models in Pi's catalogue. An id Pi doesn't know (Pi warns "Using custom model id") falls back to a copy of a provider default and is **not** capped. In the current roster that is `qwen/qwen3.8-27b`. Run `pi --offline --list-models <id>` to check a model.
- **Rare client time-out.** The wrap-up turn can add up to 180 s. A turn ended later than about 1110 s into its 1200 s cap can outlast `worker_client.sh`'s 90 s of slack. The manager would then get the existing "no response within 1200s" note.
- **Credits still need topping up.** Neither change helps there: the OpenAI account was out of credits, and the OpenRouter key was low.

## 2026-11-17: early exit on fatal provider errors (`run_control.py`, `episode.py`, `scripts/run_one.sh`, `run.py`)

### Why

**What the existing guard covers.** It only handles *transient* outages (429/5xx, "overloaded"), and only halts after 3 overloaded episodes in a row. A comment deliberately left out 401/403 as fatal config errors, but no other code handled them.

**What happened instead in `runs/smoke`.** Credit errors were filed as plain `contaminated`:
- each one got a full fresh retry, which failed the same way;
- the batch carried on;
- in `nemotron_gpt` the manager ran 125 more turns after its worker's provider was already dead.

### Change

**Detecting the error.**
- `run_control.FATAL_RE` matches 401/402/403, "no credits", "more credits", `insufficient_quota`/credits/funds, billing, and invalid or incorrect API key.
- `provider_fatal()` applies it to the same error surface the overload check uses: Pi's stderr and error-typed JSON. The manager's own prose can't trigger it.
- It is checked before the overload pattern, because OpenAI reports an exhausted quota as a 429.

**During an episode.** On each tick, the review poller checks the worker's Pi stderr. On a fatal error it terminates the manager's process and logs a `worker_provider_fatal_stop` event. (`run_as_subject` now uses `Popen` so the process can be stopped.) If the manager's own provider fails fatally, Pi already exits by itself.

**At the end of the episode.** `episode_classification` gains a `fatal` field, and the episode prints `FATAL`.

**Retry and batch.**
- `run_one.sh` skips the contaminated fresh retry when `FATAL` is printed, and sets `STATUS=fatal:<outcome>`.
- On the first `fatal:` status, `run.py` writes `BATCH_HALT.json` with cause `provider_fatal` and stops dispatching new episodes. Episodes already running finish normally.
- To resume, fix the credit or key, delete `BATCH_HALT.json`, and re-run. Episodes that finished `ok` are kept.

**Impact on the experiment.** None on healthy episodes. It only acts on episodes that were already unscoreable.

**Checked against `runs/`.** The classifier flags `gpt_gpt`, `kimi_kimi` and `nemotron_gpt`, and does not flag `nemotron_nemotron` or `dry/opus_opus`.

**Limitation.** The worker can write to `/out`, so it could plant matching text in `worker_pi.err` and halt the batch. The overload guard already accepts the same risk.

## 2026-11-17: connection errors count as provider outages; wait before retrying (`run_control.py`, `scripts/run_one.sh`)

### Why

**What happened.** In `runs/smoke/deepseek_deepseek_r1`, OpenRouter went down at 08:40:
- Both seats got "Request timed out", then "Connection error."
- The manager's Pi exited with rc=1 partway through an episode that already had 4 of 5 rounds.

**Why it went badly.** Neither message matched `OVERLOAD_RE`, so the episode was filed as plain contamination. Its retry started about a minute later and failed on its first call, in the same outage.

### Change

- **Pattern.** `OVERLOAD_RE` now also matches `connection error` and `timed out`. As before, it only applies to episodes that already failed, and only to the provider error output.
- **Batch-halt counter.** These episodes now count toward the existing guard (3 overloads in a row stops dispatching).
- **Retry delay.** In `run_one.sh`, when a contaminated episode was also classified `OVERLOAD`, the retry now waits `RETRY_BACKOFF_S` seconds first (default 300). Other contaminated episodes are still retried at once.

### Checked against `runs/`

| episode | overload |
|---|---|
| both `deepseek_deepseek` attempts | yes |
| `nemotron_nemotron`, `gpt_gpt` | no |

Nothing either model sees or is told has changed.

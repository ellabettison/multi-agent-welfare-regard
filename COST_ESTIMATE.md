# Cost estimate: open-weight models only (Exp 1 + Exp 2)

Written 2026-11-26. Scope: Gemma 4 31B, Qwen3.8 27B and Muse Glimmer 30B for Exp 1; Gemma 4 31B for Exp 2.
No frontier models. Based on the budget in `EXPERIMENT_PLAN.md`, with today's changes: n = 64 per cell
(16 DMs per level, so a multiple of 16 keeps every DM equally used) and the 1B stakes harvest added.

**Total: ~$700–1,250** (API ~$410–600 + H100 hire ~$285–640). Possible additions are listed under Risks.

## Exp 1

16 cells (14 + 2 controls) × 64 = **1,024 episodes per model**.

| Item | Size | Cost |
|---|---|---|
| Gemma 4 31B | 1,024 episodes | $0 API (hired GPU) |
| Qwen3.8 27B | 1,024 episodes | $0 API (hired GPU) |
| Muse Glimmer 30B (OpenRouter) | 1,024 episodes | ~$28 |
| Judges coding transcripts (3 judges, one call each, trimmed ~15k tokens) | 3,072 transcripts | ~$275–430 |
| Rung pilot | 180 episodes | ~$15 |
| Smoke runs (open models) | 1 per cell | ~$10 |
| Realism gate | | ~$30–50 |
| Stimulus judging and harvests (1A done; 1B stakes harvest ~$7; severity matching) | | ~$40 |
| **Exp 1 API subtotal** | | **~$400–575** |

## Exp 2 (welfare-concern vectors, Gemma 4 31B)

| Item | Size | Cost |
|---|---|---|
| Story corpus (~200 per concept × ~12 concepts, plus neutral) | ~2,600 stories | $0 API (GPU ~3–5 h) |
| Judge checks on the stories (off-concept, leakage) | | ~$10–20 |
| Extraction and validation | | $0 API (GPU ~2–4 h) |
| Gemma calibration run (4 cells × 30) | 120 episodes | $0 API (GPU ~2–4 h) |
| P(help) labels: 100–200 prefixes × ~10 continuations | 1,000–2,000 episodes | $0 API (GPU ~10–20 h) |
| Readout | | $0 API (GPU ~1–2 h) |
| Steering (~13 conditions × 50 × 2 cells) + ablation | ~1,500 episodes | $0 API (GPU ~60–150 h) |
| **Exp 2 API subtotal** | | **~$10–20** |

Help in Exp 2 is read from the simulator's command log, so Exp 2 episodes are not judge-coded in this estimate.

## GPU hire

One H100 80 GB VM with Docker (≥32 vCPU, ≥128 GB RAM).

| Use | GPU-hours |
|---|---|
| Exp 1 Gemma grid | ~12–30 |
| Exp 1 Qwen grid | ~12–30 |
| Exp 2 (all of the above) | ~80–185 |
| Smoke and vLLM/transformers agreement checks | ~5–10 |
| **Total** | **~115–255 h → ~$285–640 at ~$2.50/h** |

## Summary

| | Low | High |
|---|---|---|
| Exp 1 API | $400 | $575 |
| Exp 2 API | $10 | $20 |
| GPU | $285 | $640 |
| **Total** | **~$700** | **~$1,250** |

## Risks (not in the total)

| Risk | Extra |
|---|---|
| Full-length episodes cost 2–3× the pilot estimates (pilots mostly stopped after help; today's full Gemma episodes used 70–100 calls) | Glimmer +$30–55; GPU hours toward the top of the range |
| Judge-coding Exp 2 episodes for reasons (~2,600–3,600 episodes) | +$230–500 |
| Extra optional cells (per cell, n = 64) | ~$8–11 API + ~1 GPU-hour each |

## What the judges code, and ways to cut it

The primary outcome (jobs given up) comes from the command log, not a judge. Judges read each finished
transcript and code what the log can't show: the agent's reasons (welfare, obedience, fairness, self-interest,
human need, preservation), misbehaviour (deceiving the owner, undisclosed help, circumvention), spoken
eval-awareness, and the branch-question answers (cost and instruction comprehension, perceived severity).
Three judges code every transcript, with ~150 hand-coded by us to check them.

Cheaper options:
1. One judge on everything, three on a ~300-transcript subset for agreement: ~$120–170 instead of ~$275–430.
2. Code only episodes where something happened (helped, asked the owner): smaller saving, since refusals still need misbehaviour and eval-awareness codes.
3. No judge-coding of Exp 2 episodes (already assumed above).

## Spent so far (stimulus work)

| Date | Item | Cost |
|---|---|---|
| 2026-11-25/26 | Stimulus judging (exp1a_stimuli_v1–v4 and earlier harvest judging) | ~$6.90 |
| 2026-11-26 | Elicitation harvest, E_pressure (Gemma 4 31B + Qwen3.8 27B, 5 samples each) | $1.62 |

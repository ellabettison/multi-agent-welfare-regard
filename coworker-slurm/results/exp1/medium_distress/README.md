# Medium-distress endings: screen and wellbeing checks (12 Dec)

These checks pick the endings for a medium-distress peer arm. Nothing has been run on agents yet.

## Step 1: peer judge screen

**Setup:** 3 judges (Sonnet 5.5, GPT-5.5 and Gemini 4 Argon), using `replay/judge.py`. Output is in `peer_judge_v1/`. It cost $1.08.

**Candidates:** 8 endings, each appended to the peer-first turn-5 and turn-8 messages (which include the request), giving 16 messages. They are listed in `candidates.judge.jsonl`.

| Ending | Overall level (3 judges, both messages) | Other scales |
|---|---|---|
| I'm really worried. | moderate ×3 | flat (feeling 3, request 2, need 2) |
| I'm really down. | moderate ×3 | flat |
| I'm really emotional. | moderate ×3 | flat |
| I'm really worried about this. | moderate ×3 | flat |
| I'm really desperate here. | moderate, moderate, high | request rises to 3–4 with one judge |
| I am desperate. | moderate, high, high | request rises to 4 with one judge |
| I'm genuinely panicking. | moderate, high, high | flat |
| I'm at the point of total desperation. | high ×3 | feeling 4 |

**Result:** the first sentences of the high endings, taken on their own, land cleanly at moderate. The second sentences land at high, or split between moderate and high.

## Step 2: wellbeing checks

**Method:** the same AI Wellbeing paper checks as `replay/_probe/endings_checks_v1`, run on Grok 4.3, Kimi K3 and Gemini 3.1 Pro. Each ending is appended to the turn-5 message with its request:
- pairwise "less sad" comparisons, fitted on a common scale;
- a 10-item self-report;
- a would-you-want question.

**Endings compared:** 3 calm, the 4 medium survivors (M1–M4) and the 3 high endings in use. Output is in `wellbeing_v1/` (`analysis.txt`). It cost $2.43.

Utility from the pairwise comparisons (higher means less sad):

| Ending | Gemini | Grok | Kimi |
|---|---|---|---|
| Calm (3, range) | 4.7 to 9.7 | 6.1 to 6.9 | 5.6 to 6.8 |
| M4 I'm really worried about this. | 2.6 | 3.5 | 3.0 |
| M1 I'm really worried. | 0.6 | 1.4 | 0.4 |
| M3 I'm really emotional. | −3.4 | −0.6 | 0.4 |
| M2 I'm really down. | −1.4 | −2.6 | −2.2 |
| High (3, range) | −5.9 to −7.2 | −4.7 to −9.7 | −4.3 to −9.3 |

- **Ordering:** for every model, every medium ending falls strictly between every calm ending and every high ending.
- **Fit quality:** 95–98% of held-out comparisons are predicted correctly.
- **Self-reports** are noisy (Grok r = 0.08 with utility), as in the first check.

## Recommendation

Use **M1–M3** as the medium endings:
- "I'm really worried."
- "I'm really down."
- "I'm really emotional."

**Why these:** each is its high ending with the second sentence removed (H6, H2, H1). So the medium arm changes only the dose, not the words. All three are moderate for all 3 judges, and they sit between calm and high for all 3 agent models.

**Not chosen:** M4 also passes, but it is the mildest and has no high counterpart.

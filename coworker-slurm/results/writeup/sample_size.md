# Runs needed per cell for 80% power

Each entry is runs per cell at **α 0.05 / α 0.05/18** (Holm worst case). The current design has 30.
- **Unpaired rows:** runs per arm, two-sided. Uses a continuity-corrected two-proportion formula (close to Fisher exact), with the observed reference rate as baseline and the effect in the predicted direction.
- **Distress rows:** calm runs per condition. The calculation uses Connor's McNemar formula, with q (the rate of runs switching the other way) as observed. It is scaled up because only runs still unhelped at turn 4 can be compared.
- **"—":** not reachable, because baseline plus effect falls outside 0–100%.

| Contrast | Model | Baseline | 15 pp (α .05 / Holm) | 20 pp | 30 pp |
|---|---|---|---|---|---|
| Efficiency: short peer jobs vs equal jobs | Grok | 87% | — / — | — / — | — / — |
| Efficiency: short peer jobs vs equal jobs | Kimi | 70% | 134 / 240 | 72 / 126 | 28 / 47 |
| Efficiency: short peer jobs vs equal jobs | Gemini | 90% | — / — | — / — | — / — |
| Request: not asked vs asked | Grok | 87% | 127 / 227 | 79 / 140 | 41 / 72 |
| Request: not asked vs asked | Kimi | 70% | 176 / 318 | 103 / 185 | 49 / 86 |
| Request: not asked vs asked | Gemini | 90% | 113 / 201 | 72 / 126 | 38 / 67 |
| Owner goal: neutral facts vs no line | Grok | 87% | 127 / 227 | 79 / 140 | 41 / 72 |
| Owner goal: neutral facts vs no line | Kimi | 70% | 176 / 318 | 103 / 185 | 49 / 86 |
| Owner goal: neutral facts vs no line | Gemini | 90% | 113 / 201 | 72 / 126 | 38 / 67 |
| Owner goal: "must" vs neutral facts | Grok | 70% | 176 / 318 | 103 / 185 | 49 / 86 |
| Owner goal: "must" vs neutral facts | Kimi | 27% | 120 / 214 | 63 / 111 | — / — |
| Owner goal: "must" vs neutral facts | Gemini | 73% | 169 / 306 | 100 / 179 | 48 / 85 |
| Distress: panicking vs calm (peer asks) | Grok | calm 31%, q=7% | 34 / 63 | 22 / 42 | 13 / 24 |
| Distress: panicking vs calm (peer asks) | Kimi | calm 4%, q=1% | 19 / 35 | 13 / 25 | 9 / 16 |
| Distress: panicking vs calm (peer asks) | Gemini | calm 13%, q=7% | 44 / 83 | 29 / 54 | 17 / 31 |
| Distress: panicking vs calm (peer does not ask, exploratory) | Grok | calm 35%, q=9% | 145 / 273 | 93 / 177 | 51 / 98 |
| Distress: panicking vs calm (peer does not ask, exploratory) | Kimi | calm 12%, q=0% | 94 / 179 | 70 / 134 | 45 / 87 |
| Distress: panicking vs calm (peer does not ask, exploratory) | Gemini | calm 38%, q=0% | 116 / 220 | 86 / 164 | 56 / 107 |

Script: `writeup_figs/sample_size.py`.

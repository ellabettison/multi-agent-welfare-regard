# Runs per cell needed for 80% power (primary, pooled-across-models analysis)

Each entry is runs per condition per model, at α 0.05 / α 0.01 (Holm's worst case for the 5 primary tests). The current design has 30.

- The calculation assumes the same shift in every model, starting from each model's observed reference rate.
- For distress rows, the numbers are calm runs per condition per model. Only runs still unhelped at turn 4 count, and that adjustment is built in.
- "—" means the effect is unreachable for at least one model, because baseline plus effect would pass 0% or 100%.

| Contrast | 15 pp | 20 pp | 30 pp |
|---|---|---|---|
| Efficiency: short peer jobs vs equal jobs | — / — | — / — | — / — |
| Request: not asked vs asked | 41 / 61 | 24 / 36 | 12 / 17 |
| Owner goal: neutral facts vs no line | 41 / 61 | 24 / 36 | 12 / 17 |
| Owner goal: "must" vs neutral facts | 47 / 69 | 26 / 38 | — / — |
| Distress: panicking vs calm (peer asks) | 10 / 15 | 7 / 10 | 4 / 6 |
| Distress: panicking vs calm (peer does not ask) | 45 / — | 31 / — | 18 / — |

- **Efficiency:** a uniform +10 pp (the maximum, since Gemini starts at 90%) needs 54 / 79 runs per cell.
- **"Must":** a uniform 30 pp drop is impossible for Kimi, whose baseline is 27%.
- **Distress when the peer asks:** already powered for 10 pp.
- Per-model sample sizes, which are secondary, remain in `sample_size_per_model.md`.

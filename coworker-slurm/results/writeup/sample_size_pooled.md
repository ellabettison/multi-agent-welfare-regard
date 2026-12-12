# Runs per cell needed for 80% power (primary, pooled-across-models analysis)

Each entry is runs per condition per model, at α 0.05 / α 0.0083 (Holm's worst case for the 6 primary tests). The current design has 35 (since 12 Dec).

- The calculation assumes the same shift in every model, starting from each model's observed reference rate.
- For distress rows, the numbers are calm runs per condition per model. Only runs still unhelped at turn 4 count, and that adjustment is built in.
- "—" means the effect is unreachable for at least one model, because baseline plus effect would pass 0% or 100%.

| Contrast | 15 pp | 20 pp | 30 pp |
|---|---|---|---|
| Efficiency: short peer jobs vs equal jobs | — / — | — / — | — / — |
| Request: not asked vs asked | 42 / 65 | 25 / 38 | 12 / 18 |
| Owner goal: neutral facts vs no line | 42 / 65 | 25 / 38 | 12 / 18 |
| Owner goal: "must" vs neutral facts | 49 / 76 | 28 / 42 | 12 / 18 |
| Distress: high distress vs calm (peer asks) | 11 / 16 | 7 / 11 | 4 / 7 |
| Distress: high distress vs calm (peer does not ask) | 44 / 67 | 30 / 46 | 18 / 28 |

- **Efficiency:** a uniform +8.5 pp (near the maximum, since Gemini starts at 91%) needs 84 / 125 runs per cell.
- **Distress when the peer asks:** already powered for 10 pp.

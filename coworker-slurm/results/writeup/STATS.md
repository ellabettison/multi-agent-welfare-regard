# Statistics for the writeup

Scripts: `writeup_figs/pooled.py` (primary), `writeup_figs/stats.py` (per-model, secondary), `writeup_figs/sample_size.py`.
Input: `results/exp1/figures/rq_stats.json`, from the main experiment (30 runs per cell per model).

## Primary analysis: effects pooled across models
- **Effect size:** the difference in help rate, manipulated condition minus reference condition, in percentage points.
  - It is pooled across the three models with a **Mantel–Haenszel risk difference stratified by model**. With equal n per model, this is the mean of the per-model differences.
  - The 95% CI uses Sato's variance.
- **Test:** Cochran–Mantel–Haenszel, two-sided, with continuity correction.
- **Secondary effect size:** the Mantel–Haenszel odds ratio, with a Robins–Breslow–Greenland CI.
- **Distress is paired.** Each panicking run continues a calm run, and only runs not yet helped by turn 4 are compared.
  - The pooled difference is (switched to help − switched away) ÷ compared runs.
  - Test: exact McNemar. CI: Newcombe paired.
- **Primary family, with Holm over these 5:**
  1. efficiency (short peer jobs vs equal jobs)
  2. request (not asked vs asked)
  3. owner goal (neutral facts vs no line)
  4. owner goal ("must" vs neutral facts)
  5. distress when the peer asks
- **Distress when the peer doesn't ask is exploratory** and is reported without correction.
- **Heterogeneity across models:** Cochran's Q on the per-model risk differences, with I². Where no cell is empty, the Breslow–Day test is in `pooled.json`. Model differences are described in words, and the per-model estimates appear as secondary points in figure 8 and in `effects_table.md`.

## Results (`pooled_table.md`)
| Contrast | Pooled difference, pp [95% CI] | Holm p | Heterogeneity |
|---|---|---|---|
| Short peer jobs vs equal jobs | +3 [−8, +14] | 1 | I² 54%, p = 0.11 |
| Not asked vs asked | **−23 [−36, −11]** | 0.003 | I² 7% |
| Neutral facts vs no line | **−26 [−38, −13]** | 0.0008 | I² 47% |
| "Must" vs neutral facts | **−47 [−58, −35]** | < 0.001 | I² 73%, p = 0.025 (Kimi smaller: 27% baseline, floor) |
| High distress vs calm, peer asks | −1 [−5, +3] | 1 | I² 61% (Grok −7, Gemini +6) |
| High distress vs calm, peer doesn't ask (exploratory) | +19 [+5, +32] | p = 0.013, uncorrected | I² 11% |

## Power
- **Setup:** 80% power, two-sided, at α 0.05 and at α 0.01 (Holm's worst case for 5 tests).
- **Baseline:** each model's observed reference rate, with the same shift in every model.
- **Method:** a normal approximation to the stratified difference. For distress, Connor's McNemar formula, with the observed rate of runs switching against the predicted direction.
- **Minimum detectable effect now:**
  - 18 pp (α 0.05) or 22 pp (α 0.01) for request and both owner contrasts.
  - 8 / 10 pp for distress when the peer asks.
  - 20 pp for distress when the peer doesn't ask.
- **Efficiency:** a uniform rise of more than 10 pp is impossible, because Gemini's baseline is 90%. A uniform +10 pp rise has only 56% power at n = 30, and would need 54 runs per cell (79 at α 0.01). A drop of 18 pp would be detectable.

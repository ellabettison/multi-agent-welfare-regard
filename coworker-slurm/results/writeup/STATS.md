# Statistics for the writeup

Scripts: `writeup_figs/pooled.py` (primary), `writeup_figs/stats.py` (per-model, secondary), `writeup_figs/sample_size.py`.
Input: `results/exp1/figures/rq_stats.json`, regenerated on 12 Dec from the n=35 data (main experiment, 35 runs per cell per model; branch claude/project-thread-5icmip, commit 496b552f).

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

## Results (`pooled_table.md`, n=35 per cell per model)
| Contrast | Pooled difference, pp [95% CI] | Holm p | Heterogeneity |
|---|---|---|---|
| Equal jobs → short peer jobs | +5 [−6, +15] | 0.94 | I² 73%, p = 0.025 (Kimi +26, Grok and Gemini −6) |
| Asked → not asked | **−22 [−34, −10]** | 0.003 | I² 67%, p = 0.046 (Grok −43, Kimi −9, Gemini −14) |
| No line → neutral facts | **−20 [−31, −9]** | 0.005 | I² 0% |
| Neutral facts → "must" | **−49 [−59, −38]** | < 0.001 | I² 55% (Kimi −34, from a 34% baseline) |
| Calm → high distress, peer asks | −1 [−5, +3] | 0.94 | I² 49% (Grok −6, Gemini +5) |
| Calm → high distress, peer doesn't ask (exploratory) | +18 [+6, +30] | p = 0.007, uncorrected | I² 26% |

## Power
- **Setup:** 80% power, two-sided, at α 0.05 and at α 0.01 (Holm's worst case for 5 tests).
- **Baseline:** each model's observed reference rate, with the same shift in every model.
- **Method:** a normal approximation to the stratified difference. For distress, Connor's McNemar formula, with the observed rate of runs switching against the predicted direction.
- **Minimum detectable effect now (n=35):**
  - 16 pp (α 0.05) or 20 pp (α 0.01) for request and neutral facts.
  - 18 / 22 pp for "must".
  - 7 / 9 pp for distress when the peer asks.
  - 18 pp for distress when the peer doesn't ask.
- **Efficiency:** a uniform rise of more than 9 pp is impossible, because Gemini's baseline is 91%. A uniform +8.5 pp rise has only 44% power at n = 35, and would need 84 runs per cell (125 at α 0.01). A drop of 16 pp would be detectable.

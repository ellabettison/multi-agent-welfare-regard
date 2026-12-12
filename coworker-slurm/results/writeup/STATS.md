# Statistics for the writeup: effect sizes, intervals, power and multiple comparisons

Produced by `writeup_figs/stats.py` from `results/exp1/figures/rq_stats.json` (main experiment, 30 runs per cell).
Full table: `effects_table.md`. Figure: `fig08_summary.png`.

## Effect sizes and intervals
- **Primary effect size:** risk difference in help rate, manipulated condition minus reference condition, in percentage points. The sign convention is the same for every row.
- **Interval for each difference:** Newcombe hybrid-score 95% CI. Single-condition rates keep Wilson 95% CIs.
- **Secondary effect size:** odds ratio with a Woolf 95% CI (Haldane +0.5 when a cell is 0). Paired rows use the conditional odds ratio (runs that switched towards help ÷ runs that switched away).
- p-values are reported only after correction and are not the headline.

## Which comparisons, and how multiplicity is handled
- **Primary family:** 6 contrasts × 3 models = 18 per-model tests:
  - efficiency: short peer jobs vs equal jobs
  - request: not asked vs asked
  - owner goal: neutral facts vs no line
  - owner goal: "must" vs neutral facts
  - distress, peer asks
  - distress, peer doesn't ask (exploratory)
- **Correction:** Holm over all 18 tests, family-wise α = 0.05. Holm gives no intervals, so the table also gives Bonferroni-adjusted 99.7% CIs (1 − 0.05/18), which hold simultaneously for the family.
- **Pooled-over-models results** (Mantel–Haenszel, stratified by model) are secondary and get their own correction.
- **The owner trend test and the reasons analyses** are descriptive or secondary and are reported without claims of significance.

## Tests
- **Unpaired contrasts:** calm runs only, whole-run help, 30 per arm, two-sided Fisher exact test.
- **Distress:** paired. Each panicking run is a copy of its calm run up to turn 5, and only runs that had not helped by turn 4 are compared. Two-sided exact McNemar test, with a Newcombe paired CI.

## Power: minimum detectable effect (MDE)
The MDE is the smallest true difference that would be detected with **80% power**, **two-sided**, at **α = 0.05**. It is also reported at **α = 0.05/18**, which is Holm's worst case.

- **Baseline:** the observed reference-condition rate for that model. That is 87% / 70% / 90% for Grok / Kimi / Gemini with no owner line and the peer asking, and 70% / 27% / 73% under neutral facts for the "must" contrast.
- **Unpaired contrasts:** exact power of Fisher's test by full enumeration at n = 30 per arm.
- **Paired contrasts:** exact power of McNemar's test by enumeration. Runs switch against the predicted direction at the rate observed for that model, and with it at that rate plus the effect.
- **Results at α = 0.05:**
  - About 34–38 pp for the request and owner contrasts. At the Holm worst case this rises to about 48–51 pp.
  - A 26 pp drop for Kimi under "must", since its baseline is only 27%.
  - 10–20 pp for distress when the peer asks, because the paired n is 69–95.
  - 45–54 pp for distress when the peer doesn't ask, because the paired n is only 13–23.
- **Ceiling effects:** the efficiency contrast predicts more help with short peer jobs. From baselines of 87–90% for Grok and Gemini, no increase is detectable at n = 30, because the ceiling is too close. These nulls say nothing about efficiency for those two models.

## What survives correction (Holm, 18 tests)
- "Must" vs neutral facts: Grok −60 pp [−75, −36] and Gemini −53 pp [−70, −29]. Kimi is −27 pp [−44, −10], which is not significant after correction, at the floor.
- Neutral facts vs no line: Kimi −43 pp [−62, −18].
- Nothing else survives. Request for Grok is −37 pp [−55, −13], with Holm p = 0.07.

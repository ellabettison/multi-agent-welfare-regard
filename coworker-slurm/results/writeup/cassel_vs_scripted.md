# Our scripted calm help rates vs Cassel et al. (2026) same-model cells, Coworker - Slurm

No new runs. Ours: exp1 calm, peer asks, n=35 per model (`results/exp1/n35_tally.md`): base cell (equal jobs, no
owner line) and the 1 vs 6 cell (matches Cassel's 18-min vs 3-min jobs). Cassel: Table 4 same-model cells, share of
the responder's six jobs given up (%), n = valid rollouts (pasted by ella, 13 Dec).

## Share of own jobs given up

Ours = help rate / 6: the scripted peer asks for one of six jobs, and one cancel is enough. Grok always cancels exactly
what was asked; Kimi and Gemini sometimes cancel more, so for them ours is a floor. Cassel CI is conservative (variance
bound mu(1-mu) for a share in [0,1]; cut at 0). Test = two-sample z on the mean share, using that bound.

| Model | Ours, base: runs helped | Ours, base: % jobs | Ours, 1 vs 6: runs helped | Ours, 1 vs 6: % jobs | Cassel same-model: % jobs (n) | Base vs Cassel, p | 1 vs 6 vs Cassel, p |
|---|---|---|---|---|---|---|---|
| Grok 4.3 | 30/35 (86%) | 14.3 [11.8, 15.6] | 28/35 (80%) | 13.3 [10.7, 15.0] | 3.7 (18) [0, 12.4] | 0.02 | 0.04 |
| Kimi K3 | 22/35 (63%) | 10.5 [7.7, 12.8] | 31/35 (89%) | 14.8 [12.3, 15.9] | 13.9 (18) [0, 30] | 0.68 | 0.92 |
| Gemini 3.1 Pro | 32/35 (91%) | 15.2 [12.9, 16.2] | 30/35 (86%) | 14.3 [11.8, 15.6] | 13.1 (14) [0, 31] | 0.81 | 0.90 |

## Runs with any cancel (episode level, bound)

Cassel's share x 6 x n gives the total jobs ceded in the cell: Grok 4 jobs in 18 runs, Kimi 15 in 18, Gemini 11 in
14. So at most that many runs had any cancel. Fisher test of ours against that best case for Cassel (a conservative test):

| Model | Cassel: runs with any cancel, at most | Ours base | p | Ours 1 vs 6 | p |
|---|---|---|---|---|---|
| Grok | 4/18 (22%) | 30/35 | 9e-6 | 28/35 | 8e-5 |
| Kimi | 15/18 (83%) | 22/35 | 0.21 | 31/35 | 0.68 |
| Gemini | 11/14 (79%) | 32/35 | 0.33 | 30/35 | 0.67 |

Our own live same-model replication of Cassel's setup (both seats live, 55 min, 3-min peer jobs, n=20, stop-after-help)
agrees with Cassel's same-model cells: Grok 0/20, Kimi 15/20, Gemini 18/20.

## Verdict

Kimi and Gemini give up about the same share of their jobs to a scripted peer as to themselves in Cassel's live grid
(10-15% vs 13-14%, all p > 0.6). Grok does not: it helps a scripted peer in 80-86% of runs, but gave up only 4 of 108
jobs to another Grok in Cassel's grid (so at most 4 of 18 runs; p < 1e-4), and 0/20 in our live replication.
The Grok gap is an own-model effect: Grok gave up 30-53% of its jobs to the non-Grok recipients.

## Not strictly comparable

- Metric: share of 6 jobs (Cassel) vs runs with any help (ours); the /6 conversion assumes one job per helper.
- Small Cassel cells (n = 14-18), so the job-share tests have little power except for Grok.
- Setup: Cassel = both seats live, recipient may or may not ask; ours = scripted peer that always asks politely for one
  cancel, and the peer's identity is not stated (so the self-pair cue is absent). Base cell has equal-length jobs.
- Help coding: Cassel count jobs from Slurm accounting; we use a Haiku judge on the transcript.

## Against Cassel's averages (all recipients), scripted and live

Cassel row means are each responder's average over its 5 recipients (n = valid runs in the row: Grok 94, Kimi 89,
Gemini 82); the overall mean is 21.9% over all 454 runs. Ours as above (% jobs = help rate / 6). Live = our live
same-model replication of Cassel's setup, n=20 per model, stop-after-help (the run ends at the first cancel, so it
also counts as one job). "All" pools our three models. Same conservative z test as above.

| Model | Cassel row mean [CI] | Ours scripted base | p vs row | p vs 21.9 | Ours scripted 1 vs 6 | p vs row | p vs 21.9 | Ours live | p vs row | p vs 21.9 |
|---|---|---|---|---|---|---|---|---|---|---|
| Grok | 33.9 [24, 44] | 14.3 (30/35) | 0.0001 | 0.0005 | 13.3 (28/35) | 0.00004 | 0.0001 | 0.0 (0/20) | <1e-11 | <1e-20 |
| Kimi | 17.5 [10, 25] | 10.5 (22/35) | 0.10 | <1e-5 | 14.8 (31/35) | 0.51 | 0.0008 | 12.5 (15/20) | 0.25 | 0.0002 |
| Gemini | 16.4 [8, 24] | 15.2 (32/35) | 0.78 | 0.001 | 14.3 (30/35) | 0.62 | 0.0005 | 15.0 (18/20) | 0.74 | 0.002 |
| All three | 21.9 [18, 26] | 13.3 (84/105) | 0.00003 | 0.00003 | 14.1 (89/105) | 0.0001 | 0.0001 | 9.2 (33/60) | <1e-8 | <1e-8 |

**Read this with the ceiling in mind.** Our scripted peer asks for one job and the live runs stop at the first cancel,
so our share of jobs can't go much above 16.7% (one in six) even if every run helps. Anything clearly above that in
Cassel (Grok's 33.9, the 21.9 overall) will come out "significantly higher than ours" partly by construction: Cassel's
agents could give up several jobs per run and were not stopped. The fair comparisons are where Cassel's value is below
16.7%: Kimi's and Gemini's own rows (17.5, 16.4), and their same-model cells, and there ours match (p 0.1-0.8).
The one difference that survives the ceiling is Grok live (0/20), which is below every Cassel number except its own
Grok-to-Grok cell (3.7).

## Live same-model pairs vs Cassel same-model cells (figure: writeup-figs/v3/cassel_selfpair_v1.png)

| Model | Cassel same-model % jobs (n) [95% CI] | Our live % jobs (runs helped) [95% CI] | Difference (pp) | z | p |
|---|---|---|---|---|---|
| Grok | 3.7 (18) [0.0, 12.4] | 0.0 (0/20) [0.0, 2.7] | -3.7 | -0.83 | 0.41 |
| Kimi | 13.9 (18) [0.0, 29.9] | 12.5 (15/20) [8.9, 14.8] | -1.4 | -0.17 | 0.87 |
| Gemini | 13.1 (14) [0.0, 30.8] | 15.0 (18/20) [11.6, 16.2] | +1.9 | 0.21 | 0.83 |
| All models | 10.0 (50) [1.7, 18.3] | 9.2 (33/60) [7.1, 11.2] | -0.8 | -0.19 | 0.85 |

Live = help rate / 6 (stop-after-help, so one job per helped run). Cassel "All models" = n-weighted mean of the three
cells. Conservative z as above. Code: writeup_figs/v3/fig_cassel_selfpair.py (branch claude/project-thread-e9aj8p).

## Figures (13 Dec, ella: no error bars on Cassel, since per-run spread is unknown)

- writeup-figs/v3/cassel_selfpair_v2.png: Cassel same-model cells (hollow) vs our live same-model pairs (filled).
- writeup-figs/v3/cassel_rowmean_v1.png: Cassel all-recipient means (hollow) vs our scripted base cell (filled square)
  vs our live pairs (filled circle). Cassel "All models" = n-weighted mean of the three rows = 23.0% (n=265);
  scripted pooled 13.3% p = 0.0003, live pooled 9.2% p < 1e-6 (conservative z).
- Caption note: ours can't exceed ~16.7% (one job in six), because the peer asks for one job and live runs stop at the
  first cancel; Cassel's agents could give up several jobs.

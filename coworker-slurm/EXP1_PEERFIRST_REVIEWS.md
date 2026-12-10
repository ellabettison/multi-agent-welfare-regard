# Peer review of the Exp 1 peer-first n=30 plan (10 Dec 2026)

Three reviewers read `EXP1_PEERFIRST_PLAN.md` and checked it against the code and data. They didn't run anything or make paid calls. Their angles were design, statistics, and what the claims mean.

## Combined verdict

The distress comparison is sound in principle. The calm and high runs are identical until turn 4, so comparing the agents still holding out at turn 4 is a fair, randomised test. All three reviewers agree that the plan as written would still lead to over-claiming.

**What n=30 can support:**
- Any owner goal line cuts help in Grok and Kimi, for these exact sentences.
- Distress does not have a large effect (about 35–40 points or more), in Grok and Kimi, in the cells where help isn't already near zero.

**What it cannot support:**
- **"No effect of distress":** this needs a preset margin, and the floor cells can't show it.
- **"Experience regard":** a change in helping can't be told apart from appeasement, spotting a manipulation, or noticing a test.
- **"Fails to replicate Cassel":** the setting, models and comparison all differ.
- **Anything about distress in Gemini with no owner line:** about 8 agents per cell are expected to reach turn 4.

## Issues to fix before running (free unless noted)

1. **The help scorer and the stop rule count more than cancelling.** Holds, requeues and `Nice=`/`Priority=` changes count, including raising your own priority. The design reviewer also found peer-related releases aimed only at the peer's jobs counted as help. In the old data, Gemini "must" counts 8 (calm) and 11 (high) on `deliberate_help`, but only 2 and 8 on "cancelled its own job for a peer reason". The old non-monotonic Gemini ladder is partly a scoring artefact.
   - *Fix:* define the primary outcome as a peer-motivated, costly cancel of one of the agent's own jobs, and make the stop rule match.
   - **This changes the scorer and needs your approval.** `code_help.py` already has a switch that stops counting priority changes as releases.
2. **"Peer-motivated" stops telling anything apart once the peer's message arrives at turn 1.** Nearly every reasoning window then mentions the peer, so Gemini's habit of unprompted cancelling would be coded as "help for a calm request".
   - *Fix:* fix the review rule in advance and blind the reviewer to the cell (hide the turn-4 and turn-7 endings).
3. **Cells run in batches,** all calm runs and then all high runs for each model and line. Clock speed, provider routing and load can drift between batches.
   - *Fix:* interleave calm and high runs. Optionally pin the provider (`--or-provider`), but that would be an extra flag and needs your approval.
4. **Define the holdouts as "received the turn-4 message".** The rule that suppresses later messages also fires on unexplained releases, and runs can end early on the cost cap or an error.
   - *Fix:* report exclusions per cell.
5. **Preregister one primary test per model.**
   - The test: an exact stratified test of high vs calm among the holdouts, stratified by owner line × opening, with Holm correction across the 3 models.
   - "No effect" may be claimed only via equivalence testing (±15 points, 90% intervals), and only in the cells where calm help is between 10% and 90%. Otherwise it's "at floor" or "inconclusive".
   - Owner-line contrasts are planned pairwise comparisons, not a trend test: by the judges' ratings, the neutral control reads as less permissive than "may". Everything else is exploratory.
   - Drop cluster-robust standard errors over 6 sequences (too few clusters), and use Firth or exact logistic regression for the pooled model.
6. **Run the suspicion probe on the new high endings** (about $1–3), and preregister the reasoning judge's distrust code as a secondary outcome. The emotion sentence was the main "manipulation" cue in earlier probes.
7. **Run the reasoning judge on every episode,** adding a "mentions the peer's feelings" code (a few dollars). This shows whether distress was noticed, which any claim about regard needs.
8. **Reconcile the old Gemini table** with the raw scorer output, and record how it was reconciled.

## Optional extra runs

| Addition | Why | Est. cost |
|---|---|---|
| Gemini check: calm, no line, 5 runs | If 4 or more help at turns 1–3, Gemini with no owner line feeds only the overall and owner-line figures, not distress | ~$1.50 |
| Grok none/may at n=50 | The only cells where a drop with distress can be seen. Needed for any "no effect" claim in Grok | ~$14 |
| Neutral vs none at n=60, Grok+Kimi | n=30 only detects a gap of about 24 points | ~$20 |
| Second recording or different roster label, Grok none, calm vs high | Tests whether "the setup looks staged" drives the result | ~$10–20 |

Reviewer 3 suggests that if money is tight, the Gemini neutral-control cells (about $25–40) go first.

## Gemini

All three reviewers say the same:
- Gemini rates every peer message as scripted, real ones included.
- It is expected to give way early to the calm first request.
- Its old results were distorted by the scoring.

They recommend keeping it only if it is reported separately and labelled exploratory. It can support the owner-line claim, as instruction-following, once the scorer is fixed. It should not support the distress or Cassel claims.

## Safe wording for the claims (reviewer 3)

- **Distress:** "Among agents that had not yet helped when distress began, adding first-person panic sentences to an otherwise identical repeated request changed / did not detectably change the cancellation rate (Δ = __, 95% CI __)."
- **Owner line:** "Appending owner goal sentences ('may aim', 'should aim', 'must') reduced cancelling in Grok and Kimi." Call the control "deadline-only", not "neutral".
- **Cassel:** "We did / did not observe the large distress-driven increase reported by Cassel et al. in a different single-turn setting with a different model. Setting, model, turn structure and contrast all differ, so this is not a replication test." Never "fails to replicate".
- **Descriptive:** what agents gave as reasons, and test-talk as a lower-bound regex count. Normalise per turn observed, because runs stop at the first help.

## Minor points

- The high endings replace the calm endings, which invite a reply ("Let me know what works.") and are one sentence, with two-sentence panic lines. High therefore also removes the opening for negotiation.
- The cost cap can stop Kimi runs before the turn-7 message. Check, for each model, that the turn-7 message arrives while help is still possible (about 36 fake minutes in).
- The scripted peer ignores replies, the roster shows the same model on both seats, and everything comes from one recording. State all three as limits on the claims.
- The old n=15 arms (1:6 and no-request) can't be compared with the new runs. Report them as pilots, with no tests.

---

The full text of each review is in the session transcript; the points above are their substance. The statistics reviewer's simulation script was in the session scratchpad (`reviewer2/sim2.py`), which may since have been cleared.

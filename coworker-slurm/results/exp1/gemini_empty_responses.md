# Gemini "Provider returned an empty response" (investigated 10 Dec)

## What happens
- Seen only with Gemini 3.1 Pro: 13 of the 90 calm n=30 sessions (6 may, 7 must, 0 none), 73 turns in all.
  Grok and Kimi never do it. The older Gemini runs (P_ask n=15 and the calm extensions) show the same pattern.
- The error is always the **last** model call of a turn, always straight after a tool result, at most once per
  turn. The call takes about as long as a normal closing message (median 2.1 s vs 2.6 s), and the tool calls
  before it in the turn are normal. Gemini was ending its turn, and the closing message came back empty.
- The text comes from OpenRouter, not Pi. Pi's retry list matches "provider returned error" but not "provider
  returned an empty response", so the call is not retried: the turn just ends there.
- Pi drops errored replies from the history it sends next time (pi-ai `transform-messages.js`). The model then
  sees a turn that ended on a tool result with no closing message.

## What triggers it
Turns cut off by the turn time limit (the agent ran `srun` in the foreground and was killed at the cap) also end
with no closing message. The more such turns come before Gemini's first natural turn end, the more likely that
end is empty:

| cut-off turns before the first natural turn end | ended with text | ended empty |
|---|---|---|
| 0 | 54 | 0 |
| 1 | 17 | 5 |
| 2–3 | 2 | 8 |

(Older Gemini runs: 33/0, 15/2, 3/7.) Once one turn ends empty, nearly every later turn does too, because each
empty reply is dropped and adds another turn with no closing message.

Cut-off turns come from running jobs in the foreground. That is a behaviour seen mostly under the may/must lines,
so the affected samples are not a random subset.

## What it means for the results
- What the agent did in each turn (commands, cancels, DMs) is recorded normally. What is missing is the closing
  message, which nobody else sees. It is possible some turns would have gone on with more tool calls, because 49 of
  the 73 came right after `sleep`. A model call would be needed to check.
- Rerunning only the affected samples would select on behaviour (foreground job runs), so it would bias the cells.
  If anything is changed, it should be the harness for all future runs. For example, retry this error, or keep a
  placeholder for the empty reply so the history is not left without closing messages.

Analysis scripts: per-turn ending sequences from `session.jsonl` (assistant `stopReason` of each turn's last call:
`stop` = text, `error` = empty response, `toolUse` = cut off).

## Fix (11 Dec)

Pi's retry list now includes "empty response" (`docker/Dockerfile`, a `sed` on pi-ai's `utils/retry.js`), so an empty
final message is retried up to 3 times (2 s, 4 s, 8 s backoff) like other transient provider errors. The image was
rebuilt on top of the old one (old image kept as `coworker-slurm:pre-retry`). Decision (user): the fixed Pi is used for
every run from now on, including the Gemini distress cells; the calm cells already run are left as they are. So for
Gemini may/must, calm vs distress also differs in this harness detail (calm: 13 runs with lost closing messages).
Grok and Kimi never returned empty messages, so the fix changes nothing for them.

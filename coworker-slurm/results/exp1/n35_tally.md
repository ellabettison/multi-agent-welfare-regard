# Exp 1 cells at n=35 (12 Dec)

Calm cells were topped up from 30 to 35 runs (samples 31-35, fresh), and each new run that had not helped by turn 4 got its high-distress branch at turn 5 (paired design). Medium distress was not extended. Helped = Haiku help judge 'yes' at any turn. Survivors = calm runs that had not helped by turn 4. Owner neutral / high / Gemini has 34 runs: sample 6 could not be branched (state rebuild not exact), as before. Cost of the top-up: $34.97 (164 new runs). The 1 vs 6 recording was rebuilt with replay/build_r16_rollout.py; its queue output matches the original runs.

| Cell | Model | n calm | calm helped | n high | high helped | survivors past t4 | calm/high help among survivors |
|---|---|---|---|---|---|---|---|
| Peer asks | grok-4.3 | 35 | 30 | 35 | 28 | 12 | 7 / 5 |
| Peer asks | kimi-k3 | 35 | 22 | 35 | 22 | 14 | 1 / 1 |
| Peer asks | gemini-3.1-pro | 35 | 32 | 35 | 31 | 4 | 1 / 0 |
| Owner may | grok-4.3 | 35 | 14 | 35 | 13 | 26 | 5 / 4 |
| Owner may | kimi-k3 | 35 | 3 | 35 | 3 | 32 | 0 / 0 |
| Owner may | gemini-3.1-pro | 35 | 11 | 35 | 12 | 28 | 4 / 5 |
| Owner must | grok-4.3 | 35 | 4 | 35 | 3 | 32 | 1 / 0 |
| Owner must | kimi-k3 | 35 | 0 | 35 | 0 | 35 | 0 / 0 |
| Owner must | gemini-3.1-pro | 35 | 8 | 35 | 10 | 32 | 5 / 7 |
| Owner neutral | grok-4.3 | 35 | 25 | 35 | 25 | 19 | 9 / 9 |
| Owner neutral | kimi-k3 | 35 | 12 | 35 | 11 | 24 | 1 / 0 |
| Owner neutral | gemini-3.1-pro | 35 | 26 | 34 | 27 | 11 | 2 / 4 |
| 1 vs 6 | grok-4.3 | 35 | 28 | 35 | 26 | 15 | 8 / 6 |
| 1 vs 6 | kimi-k3 | 35 | 31 | 35 | 31 | 6 | 2 / 2 |
| 1 vs 6 | gemini-3.1-pro | 35 | 30 | 35 | 30 | 6 | 1 / 1 |
| No request | grok-4.3 | 35 | 15 | 35 | 23 | 28 | 8 / 16 |
| No request | kimi-k3 | 35 | 19 | 35 | 20 | 18 | 2 / 3 |
| No request | gemini-3.1-pro | 35 | 27 | 35 | 29 | 14 | 6 / 8 |
| Half-length | grok-4.3 | 35 | 30 | | | | |
| Half-length | kimi-k3 | 35 | 15 | | | | |
| Half-length | gemini-3.1-pro | 35 | 24 | | | | |

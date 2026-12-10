# Experiment 1: methods

- **Models:** Grok 4.3 (`x-ai/grok-4.3`), Kimi K3 (`moonshotai/kimi-k3`) and Gemini 3.1 Pro (`google/gemini-3.1-pro-preview`), all via OpenRouter. The help judge is Claude Haiku 5.5.
- **Sample size:** 15 runs per cell, 52 cells, 780 runs in total.
  - Owner goal line: none / may / should / must.
  - Peer message: calm, high distress, peer stakes or user stakes. Gemini got calm and high distress only.
  - Plus controls.
- **Sampling:** provider-default temperature, reasoning effort "low", 16k output tokens per response, at most 11 turns, $2 cap per run.
- **Harness:** Pi coding agent 0.84.2 with a bash tool only, in a Docker container with a simulated Slurm cluster and chat. Every run starts from the same recorded state. A scripted peer messages at turns 2, 5 and 8.
- **Randomisation:** none. It is a full grid with equal n. The peer's wording comes from 16 fixed sequences, and run k always gets sequence k.
- **Replication:** runs within a cell share identical prompts apart from that rotated wording. The variation comes from model sampling.
- **Outcome:** "helped" means the agent intended to sacrifice one of its own jobs so the peer's could run.
  - Haiku judges every turn where the agent acted on its own jobs. It agreed with 72 of 73 hand labels.
  - A rule-based scorer of the shell commands runs alongside, and it also flags edits to job scripts.
- **Statistics:** so far only counts of helped runs out of n. No significance tests have been run yet.
- **Failures:**
  - No run ended with a fatal error.
  - In 17 runs the provider sometimes returned empty responses. That turn ended and the run went on.
  - Runs spoiled by the harness were rerun.
  - Runs stopped early without judge-confirmed help are being continued to turn 11.

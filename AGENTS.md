# Arogya capstone repository

Read [docs/DESIGN.md](docs/DESIGN.md) and [DECISIONS.md](DECISIONS.md) before changing anything.

- Use synthetic data only. Don't weaken the check in `arogya/ingest.py` that refuses unmarked files.
- Keep API keys in the local `.env`, outside Git and chat.
- Find and fix problems with the practice set. Don't read gold answers to tune prompts.
- Make one change at a time, use a new results label, and log what failed in the README.
- Never edit saved results, gold answers, or hand grades to improve a score.
- `evaluate` makes paid requests. Ask before running it on the gold set or raising `BUDGET_USD`.

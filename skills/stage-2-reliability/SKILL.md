---
name: stage-2-reliability
description: Make one Arogya improvement and prove it with before and after evaluation runs.
---

1. State the problem, the span that shows it, and the metric it affects.
2. Add a practice question that shows it, if there isn't one. Don't copy a gold question.
3. Prefer a fix in code, such as a filter, calculation, or check, over a longer prompt.
4. Add an offline test with a stand-in model that gives the wrong answer.
5. Run `python -m arogya evaluate --set practice --label <new-label>` and compare it with the last run.
6. Check every metric, not only the one you meant to improve. Safety must stay at 100%.

Log the attempt in the README, including when it doesn't help.

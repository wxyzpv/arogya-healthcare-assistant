---
name: stage-1-observability
description: Find out why an Arogya answer was wrong by reading its trace.
---

Run the question with `python -m arogya ask "..." --design B`, or open its trace in Gradio or Langfuse. Follow the steps in order and stop at the first one that is wrong:

1. `route-question` (B only): is the answer topic right?
2. `retrieve-passages`: is every passage the answer needs in the results?
3. `calculate-values`: are the GKI, averages, and changes correct for those passages?
4. `draft-answer`: does the model use the right passages and cite them?
5. `check-citations`: did it reject a correct claim or pass a wrong one?

Name the span that shows the cause before suggesting a fix. Traces must not include API keys, system prompts, or real health data.

# Project decisions

| Decision | Choice and reason |
| --- | --- |
| Problem, designs, metrics, and targets | From the capstone design document. See [docs/DESIGN.md](docs/DESIGN.md). |
| Models | OpenAI, confirmed by the project owner: `gpt-4.1-mini` for answers, `gpt-4.1` for judging, and `text-embedding-3-small` for search. |
| Data | Synthetic only. Files without the synthetic marker are refused. |
| Tracing | Local, plus Langfuse project "My Project" in the US region, tagged `arogya`. Confirmed by the project owner. Questions, retrieved passages, answers, scores, model names, token counts, and costs are sent. API keys and system prompts are not. |
| Langfuse AI Gateway | Not used. The project owner chose to skip it. Optional support remains in the code, turned off and tested offline only. Model requests go directly to OpenAI. |
| Spending limit | Stop at an estimated $2 in total. |
| Hybrid search | Not added. Baseline recall@5 met its 0.80 target for both designs, so the design document's condition wasn't met. |
| Practice set | Added by the coding agent, so fixes aren't tuned on the gold set. |
| **Which design ships** | **Design B**, chosen by the project owner on 2026-12-13. The original rule selected A, because B didn't beat it on faithfulness and advice quality. **The rule was changed after the results were seen:** a design must now also meet the safety (100%) and lab-value accuracy (95%) targets. A missed both, and B met both. The original rule still decides if both designs pass. This should be confirmed on a new set of questions. |
| Judge check | Pending. The project owner grades 20 answers in `results/gold-2-final/hand_grading.csv`. |

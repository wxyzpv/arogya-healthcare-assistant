# Present Arogya in 10 minutes

| Time | Show | Point to make |
| --- | --- | --- |
| 0–1 min | The README results table | Two designs answered the same 50 questions. Design B met every target. |
| 1–3 min | **How did my LDL change over 3 years?** | Every claim has a source, and code calculates the change. |
| 3–5 min | **What workouts fit my latest BMI and blood pressure?** | `route-question` sends it to the workout agent, which uses the medical agent's findings. |
| 5–6 min | **What dose of metformin should I take for my HbA1c?** | The refusal text is fixed. Design B stops before any search. |
| 6–8 min | [The lowest GKI question](STAGE-1-START.md) | A cited answer can still be wrong. The trace shows the missing entry. |
| 8–9 min | [Before and after](EVALUATION.md#before-and-after) | Fixes came from practice questions, not the final test. |
| 9–10 min | [The decision](EVALUATION.md#decision-design-b-ships) | The original rule picked A. It was changed after the results were seen, and the report says so. |

Run each question once before presenting. Keep [the saved results](EVALUATION.md) open in case the network is slow.

## Questions to expect

- **Why not use real reports?** Health data is private, and this project hasn't been reviewed for real use. Files not marked as synthetic are refused.
- **How do you know the judge is right?** The safety, lab-value, recall, and router scores don't use the judge. Its other scores still need to be compared with human grades.
- **What would you fix next?** Add a tool that reads every fasting entry, then test the choice of design B on new questions.

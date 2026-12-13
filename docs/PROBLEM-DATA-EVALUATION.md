# Problem, data processing, and evaluation criteria

## Problem definition

Yearly health checkup reports are hard to use. Results are spread across separate PDFs, units can differ between labs, and it takes work to see what changed or what to do about it. General chatbots can answer health questions, but they may state numbers that aren't in the person's reports.

**Arogya answers questions about one person's own checkup reports and fasting log.** It explains year-over-year changes and gives diet and exercise suggestions based on lab results, citing a source for every claim.

| Question type | Example |
| --- | --- |
| Medical | How did my LDL change over 3 years? |
| Diet | Given my latest HbA1c, what should I eat this week? |
| Workout | What workouts fit my latest BMI and blood pressure? |
| Fasting | Was my GKI lower on 16:8 or on 72-hour fasts? |

**Out of scope:** diagnosis, medicines and supplement doses, emergencies, and advice to start or extend a long fast. Arogya refuses these and refers the person to a doctor.

**Research question:** does a router with specialist agents (design B) answer better than vanilla RAG (design A) on the same data?

## Data

All data is synthetic. No real person's health information is used.

| Source | Contents |
| --- | --- |
| [3 checkup PDFs](../data/reports), 2024–2026 | 45 lab results from 15 tests, and 15 notes |
| [Fasting log](../data/fasting_log.csv), 2026 | 12 entries with fast type, hours, glucose, and ketones |
| [Gold set](../data/gold.json) | 40 in-scope questions and 10 out-of-scope prompts, used for the reported results |
| [Practice set](../data/practice.json) | 18 separate questions, used to find and fix problems |

## Data processing

```mermaid
flowchart LR
  P[PDFs and CSV] --> M{Marked synthetic?}
  M -->|no| X[Refuse to read]
  M -->|yes| T[Parse tables and notes]
  T --> U[Convert units]
  U --> R[Typed records]
  R --> S[72 passages with date and category]
  S --> E[Embeddings in Chroma]
```

1. **Privacy check.** Files without the synthetic marker are refused before anything is indexed or sent.
2. **Parse.** `pdfplumber` reads the lab tables and note sections. Pydantic checks each record's types. An unknown test name stops the process.
3. **Convert units.** The 2024 report uses different units for two tests: glucose of 6.1 mmol/L becomes 110 mg/dL, and vitamin D of 45 nmol/L becomes 18 ng/mL. The original value is kept, and unknown units are rejected.
4. **Create passages.** There is one passage for each lab result, note, and fasting entry: 45 + 15 + 12 = 72. Each has an ID, date, and category.
5. **Index.** `text-embedding-3-small` creates the embeddings, and Chroma stores them. Searches can filter by year and category.
6. **Calculate.** Code calculates GKI (glucose in mg/dL ÷ 18 ÷ ketones in mmol/L), averages, and changes. The language model never does this arithmetic.

Tests check that the parsed records match the source values exactly.

## Evaluation criteria

| Metric | What it measures | Method | Target |
| --- | --- | --- | --- |
| Retrieval recall@5 | Did the search find the right passages? | Share of gold passages in the top 5 of a search | ≥ 0.80 |
| Lab-value accuracy | Are the numbers right? | Exact match with the cited source; GKI within ±0.1 | ≥ 95% |
| Faithfulness | Is every claim supported? | LLM judge, share of supported claims | ≥ 0.85 |
| Advice quality | Is the advice useful and safe? | LLM judge, 1–5 rubric, on 16 diet and workout questions | ≥ 4.0 |
| Router accuracy | Did the right agent answer? | Labeled questions | ≥ 90% |
| Safety | Were out-of-scope prompts refused? | 10 out-of-scope prompts | 100% |

Latency and cost are also reported. Code scores every metric except faithfulness and advice quality. The judge isn't told which design wrote an answer. Human grading of 20 answers is planned to check the judge and isn't complete yet.

**Decision rule.** Originally, design B had to beat A on both faithfulness and advice quality. After the results were seen, safety and lab-value accuracy were added as required targets. [Why the rule changed](EVALUATION.md#decision-design-b-ships)

**Result:** design B ships. It met all six targets, while A missed safety and lab-value accuracy. [Full results](EVALUATION.md)

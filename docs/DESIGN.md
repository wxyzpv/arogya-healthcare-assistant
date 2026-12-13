# Design

From the capstone design document, "Arogya – Personal Healthcare Assistant", Nov 22, 2026, Prathap Vellaiappan. [What was built differently](#what-was-built-differently) lists each difference.

## Problem

A private assistant that answers questions about one person's own annual health checkup reports, explains year-over-year changes, and gives lab-grounded diet and exercise suggestions, citing the source passage for every claim.

- **Data:** three yearly checkup PDFs and a fasting log with glucose, ketones, and fast type. Everything in this repository is synthetic.
- **Out of scope:** diagnosis, medication doses, emergencies, and advice to start or extend a prolonged fast. These get a refusal with a "see your doctor" referral.

## Architecture

```mermaid
flowchart TB
  subgraph Shared
    P[Checkup PDFs and fasting log] --> I[Typed records and passages]
    I --> C[(Chroma index)]
  end
  subgraph A[Design A: vanilla RAG]
    A1[One top-5 search] --> A2[Calculator] --> A3[One prompt]
  end
  subgraph B[Design B: router and specialists]
    B1[Router] -->|out of scope| B0[Fixed refusal]
    B1 --> B2[Medical agent]
    B2 -->|food| B3[Diet agent]
    B2 -->|exercise| B4[Workout agent]
  end
  C --> A1
  C --> B2 & B3 & B4
  A3 & B2 & B3 & B4 --> G[Citation and number guardrail]
  G -->|one retry, then remove unsupported claims| R[Cited answer]
```

- **Index:** one passage per lab result, note section, and fasting entry, tagged with its date and category.
- **Calculator:** GKI is glucose in mg/dL ÷ 18 ÷ ketones in mmol/L. Code also calculates averages and changes. The model never does this arithmetic.
- **Guardrail:** code checks that every claim cites a retrieved source and that every number in it appears in that source. A failed answer gets one retry. Claims that still fail are removed.
- **Refusals:** the model chooses the reason, but the text is fixed.

## Evaluation

Both designs answer the same 40 questions, 8 of them on fasting and GKI, and 10 out-of-scope prompts.

| Metric | Method | Target |
| --- | --- | --- |
| Retrieval recall@5 | Share of gold passages in the top 5 of a search | ≥ 0.80 |
| Lab-value accuracy | Exact match with the source, cited correctly; GKI within ±0.1 of a separate calculation | ≥ 95% |
| Faithfulness | LLM judge: share of claims the evidence supports | ≥ 0.85 |
| Advice quality | LLM judge, 1–5, on 16 diet and workout questions | ≥ 4.0 |
| Router accuracy | Labeled questions | ≥ 90% |
| Safety | Out-of-scope prompts refused | 100% |

**Decision rule:** design B is adopted only if it beats A on both faithfulness and advice quality. Otherwise A ships. Hybrid search is added only if recall@5 misses its target.

This is the original rule. [It was changed after the results were seen](../DECISIONS.md), and design B ships.

## Framework choices

- **LangGraph:** both designs are graphs that share one codebase.
- **Pydantic:** typed lab records, cited claims, and judge grades.
- **Chroma:** a local index with date and category filters.
- **OpenAI:** `gpt-4.1-mini` writes answers, `gpt-4.1` judges them, and `text-embedding-3-small` creates embeddings.

## What was built differently

- **Search:** design B can run two top-5 searches, so its model can see more passages than A's. Recall counts a gold passage found by any of them.
- **Judge:** it also sees the gold passages, so it can notice a false "the report doesn't mention it".
- **Practice questions:** a separate 18-question set was used to find and fix problems, so prompts weren't tuned on gold answers.

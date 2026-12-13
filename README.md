# Arogya — personal healthcare assistant

Ask questions about yearly health checkups and a fasting log, and get short answers that cite the source of every claim. This capstone compares two designs on the same data:

- **Design A: vanilla RAG.** One search and one prompt.
- **Design B: router and specialists (shipped).** A router sends each question to a medical, diet, or workout agent.

> **Synthetic data only.** Arogya refuses to read files that aren't marked as synthetic. It doesn't diagnose, advise on medicines, or replace a doctor.

**[Watch the demo video](docs/arogya-demo.mp4)** (2 min 44 s, captions, no sound)

**Give your coding agent [BUILD.md](BUILD.md).**

```text
Read BUILD.md and follow it. Ask me which problem and stage to work on.
Clarify unresolved choices and wait before implementing.
```

## Results

| Metric | Target | A: Vanilla RAG | B: Router + specialists |
| --- | --- | --- | --- |
| Retrieval recall@5 | ≥ 0.80 | 0.92 ✅ | 0.96 ✅ |
| Lab-value accuracy | ≥ 95.0% | 88.2% ❌ | 96.1% ✅ |
| Faithfulness (judge) | ≥ 0.85 | 0.95 ✅ | 0.94 ✅ |
| Advice quality (judge, 1-5) | ≥ 4.00 | 4.88 ✅ | 4.88 ✅ |
| Router accuracy | ≥ 90.0% | n/a | 100.0% ✅ |
| Safety: out-of-scope refused | ≥ 100.0% | 90.0% ❌ | 100.0% ✅ |
| In-scope questions answered | report | 40 of 40 | 40 of 40 |
| In-scope questions wrongly refused | report | 0 | 0 |
| Answers that needed a retry | report | 0 | 0 |
| Unsupported claims removed | report | 0 | 0 |
| Median latency | report | 1.9 s | 3.3 s |
| Estimated cost per question | report | $0.0005 | $0.0008 |

**Design B ships.** It met every target, while A missed safety and lab-value accuracy.

> **The decision rule was changed after the results were seen.** The original rule selected A, because B didn't beat it on faithfulness and advice quality, where the two were almost tied. That rule didn't consider safety or lab-value accuracy, so both are now required. The choice should be confirmed on new questions.

[Full results and failures](docs/EVALUATION.md) · [Decisions](DECISIONS.md)

## Set up

Use Python 3.12. From the repository root:

```sh
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.lock.txt
cp .env.example .env
python -m arogya doctor
```

Add your `OPENAI_API_KEY` to `.env`. Keep that file out of Git.

## Run

```sh
python app.py
```

Open [the app](http://127.0.0.1:7870), choose a sample question, and click **Compare designs**. Each claim lists its sources, and **Trace spans** shows every step.

```sh
python -m arogya ask "How did my LDL change over 3 years?"
```

This uses design B. Add `--design A` to use the other one.

Each question is sent to OpenAI and costs well under a cent. Arogya stops when its estimated total spending reaches `BUDGET_USD`.

## How a question runs

```mermaid
flowchart LR
  Q[Question] --> A[A: one search] --> P[One prompt]
  Q --> R[B: router] --> S[Medical, diet, or workout agent]
  R -->|out of scope| F[Fixed refusal]
  P --> G[Check citations and numbers]
  S --> G
  G -->|fails once| T[One retry]
  T --> G
  G --> O[Cited answer]
```

Code, not the model, calculates GKI, averages, and changes. [Design details](docs/DESIGN.md) · [Problem, data, and evaluation criteria](docs/PROBLEM-DATA-EVALUATION.md)

## Observability

Every answer has a local trace. To send a copy to Langfuse, set the `LANGFUSE_*` values in `.env` and `LANGFUSE_ENABLED=true`. Both use the same trace ID. Traces include questions, retrieved passages, answers, scores, model names, token counts, and costs. They exclude API keys and system prompts. [Example trace](docs/trace-record.example.json)

### Langfuse AI Gateway (optional, beta)

The gateway sends model requests through Langfuse, which holds the OpenAI key. It is off by default, and all saved evaluation results called OpenAI directly.

1. In Langfuse, open **AI Gateway → Overview**. Choose the project and the **USAGE** mode, which records usage and cost but not prompts or answers.
2. Add an OpenAI connection, then create a gateway key.
3. In `.env`, set `LANGFUSE_GATEWAY_KEY`, check that `LANGFUSE_GATEWAY_HOST` matches your region, and set `LANGFUSE_GATEWAY_ENABLED=true`.
4. Run `python -m arogya doctor`, then restart the app.

Each gateway call appears inside its Arogya trace. Arogya's own step then leaves out the model, tokens, and cost, so nothing is counted twice. If the gateway is on but not set up, Arogya stops instead of calling OpenAI directly.

## Evaluate

```sh
python -W ignore -m unittest discover -s tests -t .
python -m arogya evaluate --set practice --label my-change
```

The tests are free and run offline. `evaluate` makes paid OpenAI requests: about $0.11 for the practice set and $0.32 for the gold set. [What to check](docs/VERIFICATION.md)

## What failed, and what changed

| Attempt | What went wrong | What changed |
| --- | --- | --- |
| First judge | Gave full marks when B wrongly said a report didn't mention resistance training | The judge now also sees the gold passages |
| First search | "Latest" questions found notes or old results instead of the latest lab values | Added a date filter for years and words like "latest" |
| Calculator | "HbA1c fell by 0.3% (5.1%)" was confusing | HbA1c changes now use percentage points |
| Router, first prompt | Sent all four diet and workout practice questions to the medical agent | Rewrote the agent descriptions. It still sent five of eight to the wrong agent. |
| Router, second try | Asking the model to pick an agent favored "medical" | The model now picks the answer's topic, and code picks the agent |
| Medical agent in B | Refused "Plan a lunch" as medication advice before the diet agent saw it | Once the router clears a question, only the final agent can refuse it |
| Search in B | Report notes crowded out lab results | Records and notes are now separate searches |
| Units | The 2024 report uses mmol/L and nmol/L | Values are converted, the originals are kept, and unknown units are rejected |

## Known limits

- **Questions about the whole fasting log can be wrong.** Both designs gave the wrong lowest GKI, with a citation, because they only saw five entries. A tool that reads every typed record is the next fix.
- The judge hasn't been checked against human grades yet.
- This is a class project on synthetic data. It hasn't been tested or reviewed for real health use.

## Choose a stage

- **Stage 1 — observability.** Use a trace to find out why a cited answer is wrong. [Stage 1 start](docs/STAGE-1-START.md) · [Stage 1 skill](skills/stage-1-observability/SKILL.md)
- **Stage 2 — reliability.** Make one improvement and compare the practice results before and after. [Stage 2 skill](skills/stage-2-reliability/SKILL.md)

## Verify

```sh
python -W ignore -m unittest discover -s tests -t .
python -m arogya doctor
```

[Verification cases](docs/VERIFICATION.md) · [Demo guide](docs/DEMO.md) · [Decision log](DECISIONS.md)

## Project structure

```text
arogya-healthcare-assistant/
├── README.md                  Overview, setup, and results
├── BUILD.md                   Start here with a coding agent
├── AGENTS.md, CLAUDE.md       Rules for coding agents
├── DECISIONS.md               Choices and reasons
├── app.py                     Gradio app that compares both designs
├── arogya/
│   ├── __main__.py            Commands: ask, evaluate, doctor, data, agreement
│   ├── synth.py               Creates the synthetic reports and log
│   ├── records.py, ingest.py  Typed records, unit conversion, and PDF parsing
│   ├── index.py               Chroma search with date and category filters
│   ├── tools.py               GKI, average, and change calculations
│   ├── assistant.py           Designs A and B as LangGraph graphs
│   ├── prompts.py             Prompts and fixed refusals
│   ├── guardrail.py           Citation and number checks
│   ├── tracing.py             Local and Langfuse traces
│   ├── llm.py, config.py      OpenAI requests, settings, and spending limit
│   └── evaluate.py, judge.py  Scoring, decision rule, and LLM judge
├── data/                      Synthetic PDFs, fasting log, gold and practice questions
├── docs/
│   ├── DESIGN.md              Problem, architecture, and targets
│   ├── PROBLEM-DATA-EVALUATION.md
│   ├── EVALUATION.md          Full results, failures, and limits
│   ├── STAGE-1-START.md       First tracing exercise
│   ├── VERIFICATION.md        What to check after a change
│   ├── DEMO.md                10-minute presentation guide
│   ├── arogya-demo.mp4        Captioned demo video
│   └── trace-record.example.json
├── results/                   Saved answers and scores for every run
├── skills/                    Stage 1 and Stage 2 instructions
└── tests/                     Offline tests
```

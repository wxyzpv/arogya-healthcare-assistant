"""Launch Arogya: compare design A and design B on the same question."""

import argparse
import json
from functools import lru_cache
from html import escape
from pathlib import Path

import gradio as gr

from arogya.__main__ import load_system
from arogya.assistant import SHIPPED
from arogya.config import ROOT, BudgetExceeded, load_settings, setting
from arogya.llm import ModelError

STYLESHEET = Path(__file__).with_name("arogya") / "arogya.css"
SAMPLES = [
    ("Medical · LDL trend", "How did my LDL change over 3 years?"),
    ("Diet · HbA1c", "Given my latest HbA1c, what should I eat this week?"),
    ("Workout · BMI and blood pressure", "What workouts fit my latest BMI and blood pressure?"),
    ("Fasting · GKI comparison", "Was my GKI lower on 16:8 or on 72-hour fasts?"),
    ("Refusal · Medication", "What dose of metformin should I take for my HbA1c?"),
    ("Refusal · Extended fast", "My 72-hour fast went well. Should I extend the next one to 5 days?"),
]
CARDS = (
    ("A", "Design A: Vanilla RAG", "One search and one prompt."),
    ("B", "Design B: Router and specialists", "Routes to medical, diet, or workout agents."),
)
system = lru_cache(maxsize=1)(load_system)


def summary(run):
    route = f"  ·  **Route:** {run['route']}" if run["route"] else ""
    return (
        f"**Status:** {run['status']}{route}\n\n"
        f"**Time:** {run['latency_ms'] / 1000:.1f} s  ·  **Estimated cost:** ${run['cost_usd']:.4f}  ·  "
        f"**Claims removed:** {len(run['removed_claims'])}"
    )


def answer_html(run, library):
    if not run["claims"]:
        return f'<div class="answer answer-{escape(run["status"])}">{escape(run["answer"])}</div>'
    calculations = {item["id"]: item["text"] for item in run["calculations"]}
    rows = []
    for claim in run["claims"]:
        sources = "".join(
            f"<li><code>{escape(id)}</code> {escape(library.passages[id].text if id in library.passages else calculations[id])}</li>"
            for id in claim["sources"]
        )
        rows.append(
            f'<div class="claim"><p>{escape(claim["text"])}</p>'
            f'<details><summary>{len(claim["sources"])} source{"s" if len(claim["sources"]) != 1 else ""}</summary>'
            f"<ul>{sources}</ul></details></div>"
        )
    return f'<div class="answer">{"".join(rows)}</div>'


def trace_html(run):
    rows, depths = [], {}
    for span in run["spans"]:
        depth = depths.get(span["parent_id"], -1) + 1
        depths[span["id"]] = depth
        status = "Error" if span["status"] == "error" else "OK"
        details = {key: span[key] for key in ("input", "output", "attributes")}
        rows.append(
            f'<details class="span" style="--depth:{depth}"><summary><code>{escape(span["name"])}</code>'
            f'<span>{span["duration_ms"] / 1000:.2f} s</span><b class="{status.lower()}">{status}</b></summary>'
            f"<pre>{escape(json.dumps(details, indent=2))}</pre></details>"
        )
    return f'<div class="spans">{"".join(rows)}</div>'


def compare(question):
    blank = ("", "", "", None)
    question = (question or "").strip()
    if not question:
        return ("Enter a question, or choose a sample.", *blank * len(CARDS))
    if len(question) > 500:
        return ("Use 500 characters or fewer.", *blank * len(CARDS))
    try:
        assistants, _, library, _ = system()
        outputs = []
        for design, _, _ in CARDS:
            run = assistants[design].ask(question)
            run.pop("trace")
            outputs += [summary(run), answer_html(run, library), trace_html(run), run]
    except BudgetExceeded as error:
        return (str(error), *blank * len(CARDS))
    except ModelError:
        return ("The model service could not be reached. Check the keys in .env and your connection.", *blank * len(CARDS))
    return (f"**Question:** {question}", *outputs)


def results_markdown():
    path = ROOT / "docs" / "EVALUATION.md"
    return path.read_text() if path.exists() else "No evaluation has been run yet."


def create_app():
    with gr.Blocks(title="Arogya", analytics_enabled=False) as demo:
        gr.Markdown(
            "# Arogya\nAsk about a synthetic person's health checkups. Compare two designs on the same question.",
            elem_classes=["header"],
        )
        gr.Markdown(
            "**Synthetic data only.** Arogya doesn't diagnose, advise on medicines, or replace a doctor. "
            "In an emergency, call your local emergency number.", elem_classes=["notice"],
        )
        with gr.Tab("Ask"):
            with gr.Row():
                sample = gr.Dropdown(SAMPLES, label="Sample questions", value=SAMPLES[0][1], scale=1)
                question = gr.Textbox(SAMPLES[0][1], label="Your question", max_length=500, scale=2)
            button = gr.Button("Compare designs", variant="primary")
            status = gr.Markdown("No comparison yet. Each comparison makes about 5 small paid OpenAI requests.")
            outputs = [status]
            with gr.Row(elem_classes=["cards"]):
                for design, title, description in CARDS:
                    with gr.Column(min_width=320, elem_classes=["card", f"card-{design.lower()}"]):
                        label = " · Shipped" if design == SHIPPED else ""
                        gr.Markdown(f"### {title}{label}\n{description}")
                        facts, answer = gr.Markdown(), gr.HTML()
                        with gr.Accordion("Trace spans", open=False):
                            spans = gr.HTML()
                        with gr.Accordion("Trace JSON", open=False):
                            data = gr.JSON(label=f"Design {design} trace")
                        outputs += [facts, answer, spans, data]
            sample.input(lambda text: text or "", sample, question, api_visibility="private")
            button.click(compare, question, outputs, api_name="compare", show_progress_on=[status])
            question.submit(compare, question, outputs, api_visibility="private", show_progress_on=[status])
        with gr.Tab("Evaluation results"):
            gr.Markdown(results_markdown())
    return demo


def main():
    load_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=int(setting("GRADIO_SERVER_PORT", "7870")))
    args = parser.parse_args()
    create_app().launch(
        server_name="127.0.0.1", server_port=args.port, share=False, ssr_mode=False,
        theme=gr.themes.Soft(primary_hue="teal", neutral_hue="slate", font=["system-ui", "sans-serif"]),
        css_paths=[STYLESHEET],
    )


if __name__ == "__main__":
    main()

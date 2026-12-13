"""Ask a question, run an evaluation, or check the setup."""

import argparse
import json
import sys

from .config import DATA, Ledger, load_settings


def load_system():
    from .assistant import DESIGNS, Assistant
    from .index import Retriever
    from .ingest import Library
    from .llm import OpenAIClient
    from .tracing import get_langfuse

    library, llm = Library(DATA), OpenAIClient()
    retriever, langfuse = Retriever(library, llm), get_langfuse()
    return {name: Assistant(name, library, retriever, llm, langfuse) for name in DESIGNS}, llm, library, langfuse


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("data", help="Recreate the synthetic reports and fasting log.")
    commands.add_parser("doctor", help="Check the data and settings without calling a model.")
    ask = commands.add_parser("ask", help="Answer one question and print its trace as JSON.")
    ask.add_argument("question")
    ask.add_argument("--design", choices=("A", "B"), default="B", help="B is the shipped design.")
    evaluate = commands.add_parser("evaluate", help="Score both designs. This makes paid OpenAI requests.")
    evaluate.add_argument("--set", choices=("practice", "gold"), default="practice")
    evaluate.add_argument("--label", help="Results folder name. Reuse it to continue a stopped run.")
    grades = commands.add_parser("agreement", help="Compare your hand grades with the judge.")
    grades.add_argument("--label", default="gold")
    args = parser.parse_args()
    load_settings()

    if args.command == "data":
        from .synth import write_all

        write_all(DATA)
        print("Created synthetic reports and the fasting log in data/.")
    elif args.command == "doctor":
        from .ingest import Library
        from .tracing import get_langfuse

        library = Library(DATA)
        print(f"Data: {len(library.labs)} lab results, {len(library.notes)} notes, {len(library.fasts)} fasting entries.")
        from .llm import ModelError, gateway_settings

        try:
            route = "Langfuse AI Gateway" if gateway_settings() else "OpenAI directly"
        except ModelError:
            route = "gateway is on but not set up. Check LANGFUSE_GATEWAY_HOST and LANGFUSE_GATEWAY_KEY"
        print(f"Model requests: {route}.")
        print(f"Langfuse sending: {'on' if get_langfuse() else 'off'}. Estimated OpenAI spending: ${Ledger().total():.2f}.")
    elif args.command == "ask":
        from .tracing import flush

        assistants, _, _, langfuse = load_system()
        run = assistants[args.design].ask(args.question)
        run.pop("trace")
        print(json.dumps(run, indent=2))
        flush(langfuse)
        return int(run["status"] == "failed")
    elif args.command == "evaluate":
        from .evaluate import run_set, table, write_hand_grading
        from .tracing import flush

        label = args.label or args.set
        before = Ledger().total()
        assistants, llm, library, langfuse = load_system()
        summary, rows = run_set(args.set, assistants, llm, library, label)
        flush(langfuse)
        print(table(summary))
        print(f"\nShips: {summary['ships'] or 'neither design'}. The original rule alone selects {summary['decision']}. Estimated cost of this run: ${Ledger().total() - before:.2f}.")
        if args.set == "gold":
            print(f"Hand-grading sheet: {write_hand_grading(rows, library, label)}")
    else:
        from .evaluate import agreement

        print(json.dumps(agreement(args.label), indent=2) if agreement(args.label) else "No grades entered yet.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

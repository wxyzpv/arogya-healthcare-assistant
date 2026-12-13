"""Check every claim's citations and numbers in code, without asking a model."""

import re

# Skip digits inside names such as HbA1c and T4, but still check "150mg".
NUMBER = re.compile(r"(?<![A-Za-z\d.])\d+(?:\.\d+)?")
# Small counting words such as "2 checkups" are not health values.
COUNTS = {1.0, 2.0, 3.0}


def numbers(text):
    return [(float(found), len(found.partition(".")[2])) for found in NUMBER.findall(text)]


def supporting_text(sources, passages, calculations):
    """Return the cited passage text and calculation text for one claim."""
    cited = {id for id in sources if id in passages}
    used = [calculations[id] for id in sources if id in calculations]
    for calculation in used:
        cited.update(calculation.sources)
    return " ".join(passages[id].text for id in sorted(cited)), " ".join(item.text for item in used)


def check_claim(claim, question, passages, calculations):
    """Return the problems with one claim. An empty list means it passed."""
    known = passages.keys() | calculations.keys()
    if not claim.sources:
        return ["no citation"]
    unknown = [id for id in claim.sources if id not in known]
    if unknown:
        return [f"unknown source {id}" for id in unknown]
    passage_text, calculation_text = supporting_text(claim.sources, passages, calculations)
    exact = {value for value, _ in numbers(passage_text + " " + question)} | COUNTS
    calculated = [value for value, _ in numbers(calculation_text)]
    problems = []
    for value, places in numbers(claim.text):
        # Source values must match exactly. Only calculated results may be rounded.
        rounded = any(abs(value - other) <= 0.5 * 10**-places + 1e-9 for other in calculated)
        if value not in exact and not rounded:
            problems.append(f"number {value:g} is not in the cited sources")
    return problems

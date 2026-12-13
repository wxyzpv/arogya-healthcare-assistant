"""Calculator tools. The model never does this arithmetic."""

from collections import defaultdict
from statistics import mean

from pydantic import BaseModel

from .records import TESTS, number


class Calculation(BaseModel):
    """A calculated result that answers can cite. `sources` are the passages it used."""

    id: str
    text: str
    sources: list[str]


def gki(glucose_mg_dl, ketones_mmol_l):
    """Glucose ketone index: glucose in mmol/L divided by ketones in mmol/L."""
    if ketones_mmol_l <= 0:
        raise ValueError("Ketones must be above zero to calculate GKI.")
    return glucose_mg_dl / 18 / ketones_mmol_l


def calculate(passages, library):
    """Calculate GKI, GKI averages, and lab changes for the retrieved records only."""
    results = []
    by_type, by_test = defaultdict(list), defaultdict(list)
    for passage in passages:
        if passage.id in library.fasts:
            fast = library.fasts[passage.id]
            by_type[fast.fast_type].append(fast)
            results.append(Calculation(
                id=f"calc-gki-{fast.date}", sources=[fast.id],
                text=f"GKI for the {fast.fast_type} fast on {fast.date} = {number(fast.glucose)} / 18 / "
                f"{number(fast.ketones)} = {gki(fast.glucose, fast.ketones):.2f}",
            ))
        elif passage.id in library.labs:
            by_test[library.labs[passage.id].test].append(library.labs[passage.id])

    for kind, fasts in by_type.items():
        if len(fasts) > 1:
            average = mean(gki(fast.glucose, fast.ketones) for fast in fasts)
            results.append(Calculation(
                id=f"calc-gki-average-{kind}", sources=[fast.id for fast in fasts],
                text=f"Average GKI across the {len(fasts)} retrieved {kind} fasts = {average:.2f}",
            ))
    for test, labs in by_test.items():
        if len(labs) > 1:
            first, last = min(labs, key=lambda lab: lab.date), max(labs, key=lambda lab: lab.date)
            change = last.value - first.value
            # A percent of a percentage is confusing, so HbA1c changes use percentage points.
            points = last.unit == "%"
            amount = f"{number(round(abs(change), 2))} {'percentage points' if points else last.unit}"
            percent = "" if points else f" ({abs(change / first.value * 100):.1f}%)"
            direction = "fell" if change < 0 else "rose" if change > 0 else "did not change"
            results.append(Calculation(
                id=f"calc-change-{test}", sources=[first.id, last.id],
                text=f"{TESTS[test].name} {direction} by {amount}{percent} from {first.date} to {last.date}",
            ))
    return results

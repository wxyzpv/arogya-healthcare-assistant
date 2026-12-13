"""Parse checkup PDFs and the fasting log into typed records and passages."""

import csv
import re
from datetime import date

import pdfplumber

from .records import NAMES, FastRecord, Note, fast_passage, lab_passage, make_lab, note_passage
from .synth import MARKER, SECTIONS


class NotSyntheticError(ValueError):
    """Stop before any unmarked health data is indexed or sent anywhere."""


def parse_report(path):
    with pdfplumber.open(path) as pdf:
        text = "\n".join(page.extract_text() or "" for page in pdf.pages)
        rows = [row for page in pdf.pages for table in page.extract_tables() for row in table]
    if MARKER not in text:
        raise NotSyntheticError(f"{path.name} is not marked as synthetic, so it was not read.")
    when = date.fromisoformat(re.search(r"Report date: (\d{4}-\d{2}-\d{2})", text).group(1))

    labs = []
    for row in rows:
        cells = [(cell or "").strip() for cell in row]
        if len(cells) < 4 or cells[1] == "Test":
            continue
        key = NAMES.get(cells[1].lower())
        if key is None:
            raise ValueError(f"Unknown test in {path.name}: {cells[1]}")
        labs.append(make_lab(key, when, float(cells[2]), cells[3]))

    notes = [
        Note(date=when, section=section, category=SECTIONS[section], text=" ".join(body.split()))
        for section, body in re.findall(r"Section: (\w+)\n(.*?)(?=\nSection: |\Z)", text, re.S)
    ]
    return labs, notes


def parse_fasting_log(path):
    with open(path, newline="") as file:
        if MARKER not in file.readline():
            raise NotSyntheticError(f"{path.name} is not marked as synthetic, so it was not read.")
        return [
            FastRecord(
                date=row["date"], fast_type=row["fast_type"], hours=row["hours"],
                glucose=row["glucose_mg_dl"], ketones=row["ketones_mmol_l"],
            )
            for row in csv.DictReader(file)
        ]


class Library:
    """Every record and passage, found by ID."""

    def __init__(self, folder):
        self.labs, self.notes = {}, {}
        for path in sorted((folder / "reports").glob("*.pdf")):
            labs, notes = parse_report(path)
            self.labs.update({lab.id: lab for lab in labs})
            self.notes.update({note.id: note for note in notes})
        self.fasts = {fast.id: fast for fast in parse_fasting_log(folder / "fasting_log.csv")}
        self.passages = {
            passage.id: passage
            for passage in (
                *map(lab_passage, self.labs.values()),
                *map(note_passage, self.notes.values()),
                *map(fast_passage, self.fasts.values()),
            )
        }
        self.report_dates = sorted({lab.date for lab in self.labs.values()})

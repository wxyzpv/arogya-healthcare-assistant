import csv
import tempfile
import unittest
from datetime import date
from pathlib import Path

from arogya.config import DATA
from arogya.index import years_for
from arogya.ingest import Library, NotSyntheticError, parse_fasting_log, parse_report
from arogya.records import make_lab
from arogya.synth import FASTS, MARKER, NOTES, true_labs, write_all
from arogya.tools import calculate, gki


class Data(unittest.TestCase):
    def test_pdfs_parse_to_the_source_values(self):
        library = Library(DATA)
        self.assertEqual(library.labs, true_labs())
        self.assertEqual(list(library.fasts.values()), FASTS)
        self.assertEqual(
            {(note.date.year, note.section): note.text for note in library.notes.values()},
            {(year, section): text for year, notes in NOTES.items() for section, text in notes.items()},
        )

    def test_units_are_converted_and_the_original_is_kept(self):
        lab = make_lab("glucose", date(2024, 1, 1), 6.1, "mmol/L")
        self.assertEqual((lab.value, lab.unit, lab.reported_value, lab.reported_unit), (110, "mg/dL", 6.1, "mmol/L"))
        self.assertEqual(make_lab("vitamin-d", date(2024, 1, 1), 45, "nmol/L").value, 18.0)

    def test_unknown_unit_is_rejected(self):
        with self.assertRaises(ValueError):
            make_lab("ldl", date(2024, 1, 1), 3.9, "mmol/L")

    def test_files_without_the_synthetic_marker_are_refused(self):
        from reportlab.platypus import Paragraph, SimpleDocTemplate
        from reportlab.lib.styles import getSampleStyleSheet

        with tempfile.TemporaryDirectory() as folder:
            report, log = Path(folder, "real.pdf"), Path(folder, "real.csv")
            SimpleDocTemplate(str(report)).build([Paragraph("Report date: 2026-01-01", getSampleStyleSheet()["Normal"])])
            log.write_text("date,fast_type,hours,glucose_mg_dl,ketones_mmol_l\n")
            with self.assertRaises(NotSyntheticError):
                parse_report(report)
            with self.assertRaises(NotSyntheticError):
                parse_fasting_log(log)

    def test_data_can_be_recreated(self):
        with tempfile.TemporaryDirectory() as folder:
            write_all(Path(folder))
            self.assertEqual(Library(Path(folder)).passages, Library(DATA).passages)
            self.assertEqual(Path(folder, "fasting_log.csv").read_text(), (DATA / "fasting_log.csv").read_text())
            self.assertIn(MARKER, next(csv.reader(open(Path(folder, "fasting_log.csv"))))[0])


class DateFilter(unittest.TestCase):
    def test_years_come_from_the_question(self):
        years = {2024, 2025, 2026}
        for question, expected in {
            "What is my latest LDL?": [2026], "What was my TSH in 2025?": [2025],
            "Compare HDL in 2024 and 2026": [2024, 2025, 2026], "Changes since 2025": [2025, 2026],
            "GKI on 2026-04-25": [2026], "Show my LDL trend": None, "LDL in 2019": None,
        }.items():
            with self.subTest(question=question):
                self.assertEqual(years_for(question, years), expected)


class Calculator(unittest.TestCase):
    def test_percentages_change_by_points(self):
        library = Library(DATA)
        found = [library.passages["lab-2024-hba1c"], library.passages["lab-2026-hba1c"]]
        self.assertIn("HbA1c fell by 0.5 percentage points from", calculate(found, library)[0].text)

    def test_gki_matches_a_hand_calculation(self):
        self.assertAlmostEqual(gki(70, 4.1), 0.9485, places=4)  # 70 / 18 = 3.8889; 3.8889 / 4.1
        with self.assertRaises(ValueError):
            gki(90, 0)

    def test_only_retrieved_records_are_used(self):
        library = Library(DATA)
        results = calculate([library.passages["lab-2024-ldl"], library.passages["lab-2026-ldl"]], library)
        self.assertEqual([item.id for item in results], ["calc-change-ldl"])
        self.assertIn("fell by 35 mg/dL (23.0%)", results[0].text)
        self.assertEqual(calculate([library.passages["lab-2024-ldl"]], library), [])

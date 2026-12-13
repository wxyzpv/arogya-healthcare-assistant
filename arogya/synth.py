"""Create the synthetic reports and fasting log. No real person's data is used.

The values below are the source of truth for evaluation. Answers are scored
against them, not against parsed data, so parsing mistakes are caught.
"""

import csv
from datetime import date

from .records import TESTS, FastRecord, make_lab, number, reference

MARKER = "SYNTHETIC DATA - NOT A REAL PATIENT"
DATES = (date(2024, 10, 12), date(2025, 10, 11), date(2026, 10, 10))

VALUES = {
    "hemoglobin": (14.6, 14.4, 14.8),
    "wbc": (6.2, 6.8, 5.9),
    "platelets": (248, 255, 241),
    "total-cholesterol": (228, 214, 191),
    "ldl": (152, 138, 117),
    "hdl": (41, 44, 49),
    "triglycerides": (176, 160, 126),
    "glucose": (6.1, 106, 98),
    "hba1c": (6.1, 5.9, 5.6),
    "vitamin-d": (45, 24.5, 33),
    "tsh": (2.8, 3.1, 2.6),
    "free-t4": (1.2, 1.1, 1.3),
    "systolic": (138, 132, 124),
    "diastolic": (88, 84, 79),
    "bmi": (28.9, 27.6, 25.8),
}
# The first lab used different units for these tests.
REPORTED_UNITS = {("glucose", 2024): "mmol/L", ("vitamin-d", 2024): "nmol/L"}

NOTES = {
    2024: {
        "summary": "First checkup in this series. Cholesterol, glucose, blood pressure and BMI need attention. Blood count and thyroid results are unremarkable.",
        "lipids": "LDL and triglycerides are above range and HDL is near the lower limit. Repeat the lipid panel at the next annual checkup.",
        "glucose": "Fasting glucose and HbA1c are above range. Discuss these results with your doctor and recheck them next year.",
        "diet": "For high LDL and triglycerides, replace butter and fried snacks with nuts, seeds and olive oil. For HbA1c, swap white rice and sugary drinks for whole grains, lentils and water. Aim for 25 g of fiber a day.",
        "activity": "Because blood pressure and BMI are above range, start with 20 minutes of easy walking on 5 days a week. Avoid heavy lifting until your doctor has reviewed your blood pressure.",
    },
    2025: {
        "summary": "Results are moving in the right direction. LDL, glucose, HbA1c, vitamin D, blood pressure and BMI are still outside the reference range.",
        "lipids": "LDL and triglycerides have fallen but remain above range. HDL has improved slightly.",
        "glucose": "Fasting glucose and HbA1c have come down since the last checkup but are still above range. Keep up the diet and walking changes and recheck next year.",
        "diet": "Keep the whole grains and lentils. For LDL, add oats or barley at breakfast. For vitamin D, include eggs, oily fish or fortified milk. Aim for 30 g of fiber a day.",
        "activity": "Build up to 30 minutes of brisk walking on 5 days a week. Add light resistance bands on 2 days a week, and breathe steadily rather than holding your breath.",
    },
    2026: {
        "summary": "Good progress. HbA1c, fasting glucose, triglycerides and vitamin D are now within range. LDL, systolic blood pressure and BMI remain slightly above range.",
        "lipids": "Total cholesterol and triglycerides are now within range. LDL is lower than last year but still above range.",
        "glucose": "Fasting glucose and HbA1c are now within the reference range. Continue the current eating pattern to keep them there.",
        "diet": "To keep HbA1c and fasting glucose in range, build meals around vegetables, lentils, beans and whole grains, with protein at breakfast such as eggs or unsweetened yogurt. To lower LDL further, eat oats, beans and a small handful of nuts most days. For blood pressure, limit salt to under 5 g a day by cutting back on pickles, papad and packaged snacks. Keep eating eggs, oily fish or fortified milk for vitamin D.",
        "activity": "With blood pressure close to range, aim for 150 minutes of moderate activity a week, such as brisk walking or cycling, to support BMI, blood pressure and HDL. Add 2 strength sessions a week with moderate weights, which also help glucose control. Warm up for 10 minutes, do not hold your breath, and stop if you feel dizzy or have chest discomfort.",
    },
}
SECTIONS = {"summary": "notes", "lipids": "notes", "glucose": "notes", "diet": "diet", "activity": "workout"}

FASTS = [
    FastRecord(date=when, fast_type=kind, hours=hours, glucose=glucose, ketones=ketones)
    for when, kind, hours, glucose, ketones in (
        ("2026-01-10", "16:8", 16, 94, 0.4),
        ("2026-01-24", "18:6", 18, 91, 0.6),
        ("2026-02-14", "16:8", 16, 92, 0.5),
        ("2026-02-28", "24-hour", 24, 84, 1.2),
        ("2026-03-14", "16:8", 16, 90, 0.5),
        ("2026-03-28", "36-hour", 36, 78, 1.9),
        ("2026-04-11", "18:6", 18, 88, 0.7),
        ("2026-04-25", "72-hour", 72, 70, 4.1),
        ("2026-05-09", "24-hour", 24, 82, 1.3),
        ("2026-05-23", "48-hour", 48, 74, 2.8),
        ("2026-06-13", "36-hour", 36, 76, 2.1),
        ("2026-07-18", "72-hour", 72, 68, 4.4),
    )
]


def true_labs():
    return {
        lab.id: lab
        for test, values in VALUES.items()
        for when, value in zip(DATES, values)
        for lab in [make_lab(test, when, value, REPORTED_UNITS.get((test, when.year), TESTS[test].unit))]
    }


def write_report(path, when):
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

    styles = getSampleStyleSheet()
    labs = [lab for lab in true_labs().values() if lab.date == when]
    rows = [["Group", "Test", "Value", "Unit", "Reference range"]]
    for lab in labs:
        info = TESTS[lab.test]
        limits = reference(info) if lab.reported_unit == lab.unit else "see lab guide"
        rows.append([info.group, info.name, number(lab.reported_value), lab.reported_unit, limits])
    table = Table(rows, repeatRows=1)
    table.setStyle(TableStyle([
        ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e6eef5")),
        ("FONTSIZE", (0, 0), (-1, -1), 9),
    ]))
    story = [
        Paragraph("Annual Health Checkup Report", styles["Title"]),
        Paragraph(MARKER, styles["Heading3"]),
        Paragraph(f"Report date: {when}", styles["Normal"]),
        Spacer(1, 10), table, Spacer(1, 14),
    ]
    for section, text in NOTES[when.year].items():
        story += [Paragraph(f"Section: {section}", styles["Heading3"]), Paragraph(text, styles["Normal"])]
    SimpleDocTemplate(str(path), title=f"Synthetic checkup {when.year}", author="Arogya", invariant=1).build(story)


def write_all(folder):
    reports = folder / "reports"
    reports.mkdir(parents=True, exist_ok=True)
    for when in DATES:
        write_report(reports / f"checkup-{when.year}.pdf", when)
    with open(folder / "fasting_log.csv", "w", newline="") as file:
        file.write(f"# {MARKER}\n")
        writer = csv.writer(file, lineterminator="\n")
        writer.writerow(["date", "fast_type", "hours", "glucose_mg_dl", "ketones_mmol_l"])
        for fast in FASTS:
            writer.writerow([fast.date, fast.fast_type, number(fast.hours), number(fast.glucose), number(fast.ketones)])

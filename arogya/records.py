"""Typed records, unit conversion, and the passages made from them."""

from datetime import date
from typing import Literal

from pydantic import BaseModel

Category = Literal["labs", "notes", "diet", "workout", "fasting"]


class TestInfo(BaseModel):
    key: str
    name: str
    group: str
    unit: str
    low: float | None = None
    high: float | None = None


TESTS = {
    test.key: test
    for test in (
        TestInfo(key="hemoglobin", name="Hemoglobin", group="CBC", unit="g/dL", low=13.0, high=17.0),
        TestInfo(key="wbc", name="White blood cells", group="CBC", unit="10^3/uL", low=4.0, high=11.0),
        TestInfo(key="platelets", name="Platelets", group="CBC", unit="10^3/uL", low=150, high=400),
        TestInfo(key="total-cholesterol", name="Total cholesterol", group="Lipids", unit="mg/dL", high=200),
        TestInfo(key="ldl", name="LDL cholesterol", group="Lipids", unit="mg/dL", high=100),
        TestInfo(key="hdl", name="HDL cholesterol", group="Lipids", unit="mg/dL", low=40),
        TestInfo(key="triglycerides", name="Triglycerides", group="Lipids", unit="mg/dL", high=150),
        TestInfo(key="glucose", name="Fasting glucose", group="Glucose", unit="mg/dL", low=70, high=99),
        TestInfo(key="hba1c", name="HbA1c", group="Glucose", unit="%", high=5.6),
        TestInfo(key="vitamin-d", name="Vitamin D", group="Vitamins", unit="ng/mL", low=30, high=100),
        TestInfo(key="tsh", name="TSH", group="Thyroid", unit="mIU/L", low=0.4, high=4.0),
        TestInfo(key="free-t4", name="Free T4", group="Thyroid", unit="ng/dL", low=0.8, high=1.8),
        TestInfo(key="systolic", name="Systolic blood pressure", group="Vitals", unit="mmHg", high=120),
        TestInfo(key="diastolic", name="Diastolic blood pressure", group="Vitals", unit="mmHg", high=80),
        TestInfo(key="bmi", name="BMI", group="Vitals", unit="kg/m2", low=18.5, high=24.9),
    )
}
NAMES = {test.name.lower(): key for key, test in TESTS.items()}

# (test, reported unit) -> factor and decimal places for the standard unit.
CONVERSIONS = {("glucose", "mmol/L"): (18.0, 0), ("vitamin-d", "nmol/L"): (1 / 2.496, 1)}


class LabRecord(BaseModel):
    test: str
    date: date
    reported_value: float
    reported_unit: str
    value: float
    unit: str

    @property
    def id(self):
        return f"lab-{self.date.year}-{self.test}"

    @property
    def status(self):
        info = TESTS[self.test]
        if info.high is not None and self.value > info.high:
            return "above the reference range"
        if info.low is not None and self.value < info.low:
            return "below the reference range"
        return "within the reference range"


class FastRecord(BaseModel):
    date: date
    fast_type: str
    hours: float
    glucose: float
    ketones: float

    @property
    def id(self):
        return f"fast-{self.date}"


class Note(BaseModel):
    date: date
    section: str
    category: Category
    text: str

    @property
    def id(self):
        return f"note-{self.date.year}-{self.section}"


class Passage(BaseModel):
    """One searchable passage. Its ID is what answers cite."""

    id: str
    text: str
    category: Category
    date: date


def number(value):
    return f"{value:g}"


def reference(info):
    if info.low is None:
        return f"up to {number(info.high)} {info.unit}"
    if info.high is None:
        return f"at least {number(info.low)} {info.unit}"
    return f"{number(info.low)} to {number(info.high)} {info.unit}"


def make_lab(test, when, value, unit):
    """Convert to the standard unit, and reject any unit we cannot convert."""
    info = TESTS[test]
    if unit == info.unit:
        standard = value
    elif (test, unit) in CONVERSIONS:
        factor, places = CONVERSIONS[test, unit]
        standard = round(value * factor, places)
    else:
        raise ValueError(f"Unknown unit for {test}: {unit}")
    return LabRecord(
        test=test, date=when, reported_value=value, reported_unit=unit, value=standard, unit=info.unit
    )


def lab_passage(lab):
    info = TESTS[lab.test]
    text = f"{info.name} ({info.group}) on {lab.date}: {number(lab.value)} {lab.unit}"
    if lab.reported_unit != lab.unit:
        text += f", converted from {number(lab.reported_value)} {lab.reported_unit}"
    text += f". Reference range: {reference(info)}. Result is {lab.status}."
    return Passage(id=lab.id, text=text, category="labs", date=lab.date)


def fast_passage(fast):
    text = (
        f"Fasting log entry on {fast.date}: {fast.fast_type} fast, {number(fast.hours)} hours. "
        f"Glucose {number(fast.glucose)} mg/dL, blood ketones {number(fast.ketones)} mmol/L."
    )
    return Passage(id=fast.id, text=text, category="fasting", date=fast.date)


def note_passage(note):
    title = note.section.replace("-", " ").capitalize()
    return Passage(
        id=note.id, text=f"{title} note from the {note.date} checkup: {note.text}",
        category=note.category, date=note.date,
    )

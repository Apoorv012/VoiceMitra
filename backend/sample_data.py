"""Made-up people with two weeks of history: medicines, doses taken and missed, calls with transcripts,
symptoms and alerts to the family. Used to fill a demo database (backend/seed_demo.py) and to give each
visitor of the public demo their own patient (backend/demo.py).

Nobody here is real, and the phone numbers can't be dialled.
"""

from __future__ import annotations

import random
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta, timezone

from backend import db
from backend.insights import TZ
from backend.models import (
    Call, CallLogEntry, CallLogEntryType, CallType, Caregiver, CaregiverNotification, CaregiverNotifyOn, DailyLog,
    Dosage, DoseConfidence, DoseEvent, DoseFrequency, DoseSource, DoseStatus, MedicineStatus, Patient, PatientStatus,
    Prescription, PrescriptionSource, Symptom, SymptomSeverity,
)
from domains.med_adherence.caregiver import unwell_message
from domains.med_adherence.guardrails import ESCALATE_AT_SERIOUSNESS, OFFER_DOCTOR_AT_SERIOUSNESS
from domains.med_adherence.prompts import caregiver_line

DAYS = 14

Medicine = tuple[str, str, list[str]]  # name, dose, times


@dataclass
class Unwell:
    """What the patient reported on one day: how serious (1-10), in whose words, and as symptoms."""

    score: int
    said: str
    summary: str
    symptoms: list[tuple[str, str | None, str, str]]  # name, where, how bad, since when


@dataclass
class Person:
    name: str
    age: int
    phone: str
    address: str
    about: str
    caregiver: tuple[str, str] | None = None  # name, relation
    allergies: list[str] = field(default_factory=list)
    meds: list[Medicine] = field(default_factory=list)
    own: list[Medicine] = field(default_factory=list)          # added by the patient themself
    takes: Callable[[int], float] = lambda days_ago: 0.9       # how likely a dose was taken that many days ago
    unwell: dict[int, Unwell] = field(default_factory=dict)    # days ago -> what they reported


RAMESH = Person(
    "Ramesh Sharma", 67, "+910000000001", "Rohini, Delhi", "Hypertension, on treatment for 6 years.",
    caregiver=("Anita Sharma", "wife"), allergies=["Penicillin"],
    meds=[("Amlodipine", "5 mg, 1 tablet", ["09:00"]), ("Metformin", "500 mg, 1 tablet", ["09:00", "21:00"])],
    own=[("Calcium + Vitamin D3", "1 tablet after lunch", ["14:00"])],
    takes=lambda d: 0.93,
    unwell={9: Unwell(3, "Subah sar mein halka dard tha, ab theek hai.", "Mild headache in the morning, gone by afternoon.",
                      [("Headache", "head", "mild", "since morning")])})

SUNITA = Person(
    "Sunita Verma", 72, "+910000000002", "Dwarka, Delhi", "Type 2 diabetes. Lives alone; daughter checks in by phone.",
    caregiver=("Neha Verma", "daughter"),
    meds=[("Glimepiride", "2 mg, 1 tablet", ["08:30"]), ("Atorvastatin", "10 mg, 1 tablet", ["21:00"])],
    own=[("Multivitamin", "1 capsule", ["10:00"])],
    takes=lambda d: 0.9 if d > 5 else 0.5,
    unwell={1: Unwell(6, "Do din se khansi hai, aur halka bukhar. Khaane ka mann nahi karta.",
                      "Cough and mild fever for 2 days; feeling weak and not eating well.",
                      [("Cough", "chest", "moderate", "2 days"), ("Fever", None, "moderate", "2 days")])})

ARJUN = Person(
    "Arjun", 21, "+910000000003", "Delhi", "No known chronic conditions.", caregiver=("Rakesh", "father"),
    meds=[("PCM 500", "1 tablet", ["09:00", "21:00"])], takes=lambda d: 0.85)

MOHAN = Person(
    "Mohan Lal", 80, "+910000000004", "Karol Bagh, Delhi", "Heart failure, on diuretics. High risk.",
    caregiver=("Vikas Lal", "son"), allergies=["Sulfa drugs", "Aspirin"],
    meds=[("Furosemide", "40 mg, 1 tablet", ["08:00"]), ("Ramipril", "5 mg, 1 tablet", ["08:00", "20:00"])],
    takes=lambda d: 0.75,
    unwell={0: Unwell(9, "Subah se seene mein dard hai, aur saans phool rahi hai.",
                      "Chest pain and breathlessness since this morning.",
                      [("Chest pain", "chest", "severe", "since morning"),
                       ("Breathlessness", None, "severe", "since morning")])})

KAVITA = Person("Kavita Joshi", 58, "+910000000005", "Saket, Delhi", "Newly registered.")

PEOPLE = [RAMESH, SUNITA, ARJUN, MOHAN, KAVITA]


def _utc(day: date, hhmm: str) -> datetime:
    """A local wall-clock time as the naive UTC the database stores."""
    hour, minute = (int(x) for x in hhmm.split(":"))
    return datetime.combine(day, time(hour, minute), tzinfo=TZ).astimezone(timezone.utc).replace(tzinfo=None)


def _transcript(when: datetime, patient: str, took: bool | None, unwell: Unwell | None,
                caregiver: str | None) -> list[CallLogEntry]:
    """A short, believable check-in."""
    agent, them, tool = CallLogEntryType.agent_said, CallLogEntryType.patient_said, CallLogEntryType.tool_call
    out: list[CallLogEntry] = []

    def add(kind: CallLogEntryType, seconds: int, text: str | None = None, **kw) -> None:
        out.append(CallLogEntry(type=kind, timestamp=when + timedelta(seconds=seconds), content=text, **kw))

    add(agent, 0, f"Namaste, kya main {patient} ji se baat kar rahi hoon?")
    add(them, 9, "Haan ji, boliye.")
    if took is not None:
        add(agent, 14, "Kya aapne apni dawai li?")
        add(them, 24, "Haan ji, le li." if took else "Nahi, bhool gaye.")
        add(tool, 30, tool_name="log_dose_event", tool_result={"ok": True},
            tool_args={"status": "taken" if took else "not_taken", "confidence": "high"})
    add(agent, 36, "Achha. Aur aapki tabiyat kaisi hai?")
    if unwell is None:
        add(them, 46, "Sab theek hai.")
        add(agent, 52, "Dhanyawad. Apna dhyan rakhiyega, namaste.")
        return out
    add(them, 46, unwell.said)
    alert = unwell.score >= OFFER_DOCTOR_AT_SERIOUSNESS
    add(tool, 54, tool_name="alert_caregiver" if alert else "update_daily_log",
        tool_args={"summary": unwell.summary, "seriousness": unwell.score}, tool_result={"ok": True})
    add(agent, 60, caregiver_line(english=False, caregiver_name=caregiver, urgent=unwell.score >= ESCALATE_AT_SERIOUSNESS)
        if alert else "Maine note kar liya hai. Apna dhyan rakhiyega, namaste.")
    return out


def _prescription(patient: Patient, source: PrescriptionSource, medicines: list[Medicine], starts: date,
                  ends: date | None) -> Prescription:
    rx = Prescription(patient_id=patient.id, source=source)
    rx.medicines = [
        Dosage(prescription_id=rx.id, medicine_name=name, dosage=dose, from_date=starts, to_date=ends,
               frequency=DoseFrequency.fixed_times, times=times)
        for name, dose, times in medicines
    ]
    patient.prescription_ids.append(rx.id)
    return rx


async def add_person(who: Person, *, rng: random.Random, doctor_id: str | None = None,
                     demo_until: datetime | None = None) -> tuple[Patient, Caregiver | None]:
    """Save `who` as a new patient with their history, and their family contact if they have one."""
    now = datetime.utcnow()
    today = datetime.now(TZ).date()
    patient = Patient(name=who.name, age=who.age, phone_number=who.phone, address=who.address,
                      allergies=who.allergies, description=who.about, demo_until=demo_until)
    caregiver = None
    if who.caregiver:
        caregiver = Caregiver(patient_id=patient.id, name=who.caregiver[0], relation=who.caregiver[1],
                              phone_number="+910000000000")
        patient.caregiver_id = caregiver.id

    prescriptions: list[Prescription] = []
    if who.meds:
        prescriptions.append(_prescription(patient, PrescriptionSource.prescribed, who.meds,
                                           today - timedelta(days=DAYS + 3), today + timedelta(days=30)))
    if who.own:
        prescriptions.append(_prescription(patient, PrescriptionSource.own, who.own, today - timedelta(days=6), None))

    doses: list[DoseEvent] = []
    calls: list[Call] = []
    logs: list[DailyLog] = []
    alerts: list[CaregiverNotification] = []
    first = who.name.split()[0]
    for ago in range(DAYS - 1, -1, -1) if who.meds else []:
        day = today - timedelta(days=ago)
        call = Call(patient_id=patient.id, type=CallType.medicine_reminder, doctor_id=doctor_id)
        events = []
        for dosage in (m for rx in prescriptions for m in rx.medicines if day >= m.from_date):
            for at in dosage.times:
                asked = _utc(day, at) + timedelta(minutes=5)
                if asked + timedelta(minutes=35) > now:
                    continue  # hasn't happened yet
                took = rng.random() < who.takes(ago)
                events.append(DoseEvent(
                    patient_id=patient.id, dosage_id=dosage.id, scheduled_at=asked, recorded_at=asked,
                    status=DoseStatus.taken if took else DoseStatus.not_taken, confidence=DoseConfidence.high,
                    source=DoseSource.patient_self_report, recorded_via_call_id=call.id,
                    note=None if took else rng.choice(["forgot", "was out of the house", "felt nauseous"])))
        unwell = who.unwell.get(ago)
        if not events and unwell is None:
            continue  # nothing was asked and nothing was reported that day
        took_first = events[0].status == DoseStatus.taken if events else None
        # Something reported today was reported a few hours ago, whatever the time is now.
        call.date_time = events[0].recorded_at if events and not (unwell and ago == 0) else now - timedelta(hours=3)
        if took_first is not None:
            call.medicine_status = MedicineStatus.taken if took_first else MedicineStatus.not_taken
        call.patient_status = PatientStatus.good
        call.logs = _transcript(call.date_time, first, took_first, unwell, caregiver.name if caregiver else None)
        if unwell is not None:
            reported = call.date_time + timedelta(minutes=1)
            urgent = unwell.score >= ESCALATE_AT_SERIOUSNESS
            call.patient_status = PatientStatus.urgent if urgent else PatientStatus.remedy
            logs.append(DailyLog(
                patient_id=patient.id, call_id=call.id, summary=unwell.summary, seriousness=unwell.score,
                created_at=reported,
                symptoms=[Symptom(name=n, location=where, severity=SymptomSeverity(bad), duration_note=since)
                          for n, where, bad, since in unwell.symptoms]))
            if caregiver and unwell.score >= OFFER_DOCTOR_AT_SERIOUSNESS:
                call.caregiver_notified = True
                reason = unwell.summary[0].lower() + unwell.summary[1:].rstrip(".")
                alerts.append(CaregiverNotification(
                    patient_id=patient.id, caregiver_id=caregiver.id, call_id=call.id, urgent=urgent,
                    trigger=CaregiverNotifyOn.escalation, created_at=reported,
                    message=unwell_message(patient.name, reason, urgent=urgent)))
        doses += events
        calls.append(call)

    # The patient last: until then nothing points at the rest, so a half-made person is never shown.
    for col, rows in [(db.caregivers_col, [caregiver] if caregiver else []), (db.prescriptions_col, prescriptions),
                      (db.dose_events_col, doses), (db.calls_col, calls), (db.daily_logs_col, logs),
                      (db.caregiver_notifications_col, alerts), (db.patients_col, [patient])]:
        if rows:
            await col().insert_many([db.model_to_doc(r) for r in rows])
    return patient, caregiver

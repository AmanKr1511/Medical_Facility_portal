"""
clinical/pdf.py

Generates a clean, formatted A4 PDF of the IIT Ropar Medical Centre OPD Slip & Prescription
using ReportLab, combining data from slip_payload (if supplied by the frontend) and
database records (Appointment, StudentProfile, DoctorProfile, MedicalRecord, Prescription).
"""
import io
from xml.sax.saxutils import escape

from django.utils import timezone
from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _safe(value, fallback=""):
    """Escape XML special characters for ReportLab Paragraph markup."""
    if value is None:
        return escape(str(fallback))
    text = str(value).strip()
    if not text:
        return escape(str(fallback))
    return escape(text)


def _format_complaints(complaints_raw, fallback_reason=""):
    if isinstance(complaints_raw, list) and complaints_raw:
        parts = []
        for item in complaints_raw:
            if isinstance(item, dict):
                c = (item.get("complaint") or "").strip()
                d = (item.get("duration") or "").strip()
                if c and d:
                    parts.append(f"{c} ({d})")
                elif c:
                    parts.append(c)
            elif item:
                parts.append(str(item).strip())
        if parts:
            return ", ".join(parts)
    elif isinstance(complaints_raw, str) and complaints_raw.strip():
        return complaints_raw.strip()

    return (fallback_reason or "").strip() or "Routine consultation"


def _format_frequency(med):
    """Build readable dosage frequency string from either frontend or DB medicine fields."""
    times = str(med.get("timesPerDay") or "").strip()
    if times == "3":
        freq = "TDS"
    elif times == "2":
        freq = "BD"
    elif times == "1":
        freq = "OD"
    elif times == "4":
        freq = "QID"
    else:
        freq = str(med.get("dosage_frequency") or "OD").strip()
    return freq


def _collect_slip_context(appointment, slip_payload=None):
    """Merge slip_payload with Appointment/MedicalRecord/Prescription database state."""
    payload = slip_payload if isinstance(slip_payload, dict) else {}
    student = getattr(appointment, "student", None)
    doctor = getattr(appointment, "doctor", None)
    record = getattr(appointment, "medical_record", None)
    prescription = getattr(appointment, "prescription", None)

    patient_name = payload.get("patientName") or payload.get("patient_name") or (student.name if student else "Patient")
    opd_number = payload.get("opdNumber") or payload.get("opd_number") or appointment.opd_number or f"APT-{appointment.id}"
    token_number = payload.get("tokenNumber") or payload.get("token_number") or appointment.token_number or "-"

    apt_date = payload.get("date") or (
        appointment.appointment_date.strftime("%d/%m/%Y") if appointment.appointment_date else ""
    )
    apt_time = payload.get("time") or (
        appointment.appointment_time.strftime("%I:%M %p") if appointment.appointment_time else ""
    )

    age = payload.get("age")
    if age in (None, "") and student and student.date_of_birth:
        today = timezone.localdate()
        dob = student.date_of_birth
        age = today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))
    if age in (None, ""):
        age = "-"

    gender = payload.get("gender") or (student.gender if student else "") or "-"
    department = (
        payload.get("courseDepartment")
        or payload.get("department")
        or (student.program if student and student.program else "")
        or (student.department if student else "")
        or "-"
    )
    entry_no = payload.get("institutionId") or payload.get("roll_no") or (student.roll_no if student else "") or "-"
    guardian = (
        payload.get("fatherHusbandName")
        or payload.get("father_husband_name")
        or (student.emergency_contact_name if student else "")
        or "-"
    )
    allergies = payload.get("allergies") or (student.allergies if student else "") or "None reported"
    category = payload.get("patientCategory") or payload.get("patient_category") or (
        "Student" if student and student.program else "Visitor"
    )

    diagnosis = (
        payload.get("diagnosis")
        or (record.diagnosis if record else "")
        or "Routine OPD Consultation"
    )

    exam = payload.get("examination")
    if not isinstance(exam, dict) or not exam:
        exam = record.examination if (record and isinstance(record.examination, dict)) else {}

    complaints_raw = payload.get("complaints")
    if not complaints_raw and record and record.complaints:
        complaints_raw = record.complaints
    complaints_text = _format_complaints(complaints_raw, appointment.reason)

    notes = (
        payload.get("notes")
        or payload.get("doctor_notes")
        or (record.doctor_notes if record else "")
        or (prescription.instructions if prescription else "")
        or ""
    )

    tests = payload.get("tests") or payload.get("selectedTests") or payload.get("selected_tests")
    if not isinstance(tests, list):
        tests = record.selected_tests if (record and isinstance(record.selected_tests, list)) else []

    prescriptions = payload.get("prescriptions") or payload.get("medicines")
    if not isinstance(prescriptions, list) or not prescriptions:
        prescriptions = []
        if prescription:
            for pm in prescription.medicines.select_related("medicine").all():
                prescriptions.append(
                    {
                        "name": pm.medicine.name,
                        "strength": pm.medicine.strength,
                        "dose": "1",
                        "dosage_frequency": pm.dosage_frequency,
                        "days": pm.duration_days,
                        "quantity": pm.prescribed_quantity,
                        "instructions": "",
                    }
                )

    raw_doc_name = payload.get("doctorName") or payload.get("doctor_name") or (doctor.name if doctor else "Medical Officer")
    doctor_name = raw_doc_name if str(raw_doc_name).startswith("Dr.") else f"Dr. {raw_doc_name}"
    doctor_spec = (doctor.specialization if doctor else "") or "Medical Officer"
    doctor_cabin = (doctor.cabin if doctor else "") or "IIT Ropar Medical Centre"

    return {
        "patient_name": patient_name,
        "opd_number": opd_number,
        "token_number": token_number,
        "date": apt_date,
        "time": apt_time,
        "age": age,
        "gender": gender,
        "department": department,
        "entry_no": entry_no,
        "guardian": guardian,
        "allergies": allergies,
        "category": category,
        "diagnosis": diagnosis,
        "exam": exam,
        "complaints_text": complaints_text,
        "notes": notes,
        "tests": tests,
        "prescriptions": prescriptions,
        "doctor_name": doctor_name,
        "doctor_spec": doctor_spec,
        "doctor_cabin": doctor_cabin,
    }


def generate_opd_slip_pdf(appointment, slip_payload=None) -> bytes:
    """
    Build a formatted A4 OPD Slip & Prescription PDF and return raw PDF bytes.
    """
    ctx = _collect_slip_context(appointment, slip_payload=slip_payload)

    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=14 * mm,
        rightMargin=14 * mm,
        topMargin=12 * mm,
        bottomMargin=12 * mm,
        title=f"OPD Slip {ctx['opd_number']}",
    )

    styles = getSampleStyleSheet()
    navy = colors.HexColor("#0f2b4c")
    slate = colors.HexColor("#475569")
    border_col = colors.HexColor("#94a3b8")
    light_bg = colors.HexColor("#f8fafc")
    accent_bg = colors.HexColor("#eef4fb")

    inst_title = ParagraphStyle(
        "InstTitle", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=13.5, leading=17, textColor=navy, alignment=TA_CENTER,
    )
    inst_sub = ParagraphStyle(
        "InstSub", parent=styles["Normal"], fontName="Helvetica",
        fontSize=9, leading=12.5, textColor=slate, alignment=TA_CENTER,
    )
    doc_heading = ParagraphStyle(
        "DocHeading", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=12.5, leading=16, textColor=colors.white, alignment=TA_CENTER,
    )
    meta_style = ParagraphStyle(
        "Meta", parent=styles["Normal"], fontName="Helvetica",
        fontSize=9, leading=12.5, textColor=colors.HexColor("#0f172a"), alignment=TA_LEFT,
    )
    col_header_style = ParagraphStyle(
        "ColHeader", parent=styles["Normal"], fontName="Helvetica-Bold",
        fontSize=9.5, leading=13, textColor=navy, alignment=TA_LEFT,
    )
    body_style = ParagraphStyle(
        "Body", parent=styles["Normal"], fontName="Helvetica",
        fontSize=9, leading=13, textColor=colors.HexColor("#0f172a"), alignment=TA_LEFT,
    )
    sig_style = ParagraphStyle(
        "Sig", parent=styles["Normal"], fontName="Helvetica",
        fontSize=9, leading=12.5, textColor=colors.HexColor("#0f172a"), alignment=TA_RIGHT,
    )

    story = []

    # 1. Institution Header
    story.append(Paragraph("INDIAN INSTITUTE OF TECHNOLOGY ROPAR", inst_title))
    story.append(Paragraph("Medical Center / Rupnagar-140001, Punjab, India", inst_sub))
    story.append(Paragraph("Medical Centre Emergency Contact No. 01881-235193, 90410-53926", inst_sub))
    story.append(Spacer(1, 4 * mm))

    # 2. OPD Banner
    banner_tbl = Table([[Paragraph("OPD SLIP &amp; PRESCRIPTION", doc_heading)]], colWidths=[182 * mm])
    banner_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), navy),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(banner_tbl)
    story.append(Spacer(1, 3 * mm))

    # 3. Patient Demographics Table
    meta_rows = [
        [
            Paragraph(f"<b>Name:</b> {_safe(ctx['patient_name'])}", meta_style),
            Paragraph(f"<b>IPD/OPD No.:</b> {_safe(ctx['opd_number'])}", meta_style),
            Paragraph(f"<b>Token / Date:</b> #{_safe(ctx['token_number'])} | {_safe(ctx['date'])}", meta_style),
        ],
        [
            Paragraph(f"<b>Age / Gender:</b> {_safe(ctx['age'])} yrs / {_safe(ctx['gender'])}", meta_style),
            Paragraph(f"<b>Entry No.:</b> {_safe(ctx['entry_no'])}", meta_style),
            Paragraph(f"<b>Category:</b> {_safe(ctx['category'])}", meta_style),
        ],
        [
            Paragraph(f"<b>Department:</b> {_safe(ctx['department'])}", meta_style),
            Paragraph(f"<b>Father's/Husband's:</b> {_safe(ctx['guardian'])}", meta_style),
            Paragraph(f"<b>Allergies:</b> {_safe(ctx['allergies'])}", meta_style),
        ],
    ]
    meta_tbl = Table(meta_rows, colWidths=[64 * mm, 58 * mm, 60 * mm])
    meta_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), light_bg),
            ("GRID", (0, 0), (-1, -1), 0.5, border_col),
            ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
            ("LEFTPADDING", (0, 0), (-1, -1), 6),
            ("RIGHTPADDING", (0, 0), (-1, -1), 6),
            ("TOPPADDING", (0, 0), (-1, -1), 4),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ])
    )
    story.append(meta_tbl)
    story.append(Spacer(1, 2.5 * mm))

    # 4. Diagnosis Bar
    diag_tbl = Table(
        [[Paragraph(f"<b>Diagnosis:</b> &nbsp;{_safe(ctx['diagnosis'])}", meta_style)]],
        colWidths=[182 * mm],
    )
    diag_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, -1), accent_bg),
            ("BOX", (0, 0), (-1, -1), 0.75, navy),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
        ])
    )
    story.append(diag_tbl)
    story.append(Spacer(1, 3 * mm))

    # 5. Two-Column Clinical Table (Vitals/Reports | Notes & Treatment)
    exam = ctx["exam"] or {}
    vitals_lines = [
        f"<b>BP:</b> {_safe(exam.get('bp'), '-')} mmHg",
        f"<b>PR:</b> {_safe(exam.get('pulse'), '-')} /min",
        f"<b>Temp:</b> {_safe(exam.get('temperature'), '-')} °F",
        f"<b>SpO2:</b> {_safe(exam.get('spo2'), '-')} %",
        f"<b>O/E:</b> {_safe(exam.get('oe'), 'NAD')}",
    ]
    if exam.get("remarks"):
        vitals_lines.append(f"<b>Remarks:</b> {_safe(exam.get('remarks'))}")
    if ctx["tests"]:
        tests_str = ", ".join(_safe(t) for t in ctx["tests"] if t)
        if tests_str:
            vitals_lines.append(f"<br/><b>Ordered Tests:</b><br/>{tests_str}")

    vitals_para = Paragraph("<br/>".join(vitals_lines), body_style)

    treatment_parts = [f"<b>C/o:</b> {_safe(ctx['complaints_text'])}<br/><br/><b>Adv / Treatment:</b>"]
    if ctx["notes"]:
        treatment_parts.append(f"&bull; {_safe(ctx['notes'])}")

    for idx, med in enumerate(ctx["prescriptions"], start=1):
        if not isinstance(med, dict):
            continue
        m_name = _safe(med.get("name"), "Medicine")
        m_strength = _safe(med.get("strength"), "")
        m_dose = _safe(med.get("dose"), "1")
        m_freq = _safe(_format_frequency(med))
        m_days = _safe(med.get("days") or med.get("duration_days"), "3")
        m_instr = (med.get("instructions") or "").strip()
        instr_part = f" ({_safe(m_instr)})" if m_instr else ""
        strength_part = f" {m_strength}" if m_strength else ""
        treatment_parts.append(
            f"{idx}. <b>{m_name}{strength_part}</b> &ndash; {m_dose} tab {m_freq} for {m_days} days{instr_part}."
        )

    if not ctx["prescriptions"]:
        treatment_parts.append("&bull; Supportive care and rest as advised.")

    if ctx["tests"]:
        tests_str = ", ".join(_safe(t) for t in ctx["tests"] if t)
        if tests_str:
            treatment_parts.append(f"&bull; <b>Lab / Investigations:</b> {tests_str}")

    treatment_parts.append("&bull; Review if symptoms persist.")
    treatment_para = Paragraph("<br/>".join(treatment_parts), body_style)

    clinical_tbl = Table(
        [
            [
                Paragraph("Date / Vitals &amp; Reports", col_header_style),
                Paragraph("Notes &amp; Treatment (Rx)", col_header_style),
            ],
            [vitals_para, treatment_para],
        ],
        colWidths=[54 * mm, 128 * mm],
    )
    clinical_tbl.setStyle(
        TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), accent_bg),
            ("GRID", (0, 0), (-1, -1), 0.6, border_col),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("LEFTPADDING", (0, 0), (-1, -1), 7),
            ("RIGHTPADDING", (0, 0), (-1, -1), 7),
            ("TOPPADDING", (0, 0), (-1, -1), 6),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 8),
        ])
    )
    story.append(clinical_tbl)
    story.append(Spacer(1, 8 * mm))

    # 6. Doctor Signature Block (text-only)
    sig_html = (
        f"<b>{_safe(ctx['doctor_name'])}</b><br/>"
        f"{_safe(ctx['doctor_spec'])}<br/>"
        f"{_safe(ctx['doctor_cabin'])}<br/>"
        f"Date: {_safe(ctx['date'])} &nbsp;&nbsp; Time: {_safe(ctx['time'])}"
    )
    story.append(Paragraph(sig_html, sig_style))

    doc.build(story)
    return buffer.getvalue()

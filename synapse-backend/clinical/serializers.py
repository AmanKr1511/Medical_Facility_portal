"""
clinical/serializers.py

Serializers for:
  - Appointment booking (student + public)
  - Doctor dashboard queue
  - Medical record creation/update
  - Patient visit history
"""
from rest_framework import serializers

from accounts.serializers import DoctorListSerializer, StudentProfileSerializer
from .models import (
    Appointment,
    AppointmentStatus,
    DoctorAvailability,
    MedicalRecord,
    Prescription,
    PrescriptionMedicine,
)


class DoctorAvailabilitySerializer(serializers.ModelSerializer):
    day_name = serializers.SerializerMethodField()

    class Meta:
        model = DoctorAvailability
        fields = ["id", "day_of_week", "day_name", "start_time", "end_time", "slot_minutes"]

    def get_day_name(self, obj):
        days = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
        return days[obj.day_of_week]


# ── Appointment ────────────────────────────────────────────────────────────

class AppointmentBookSerializer(serializers.ModelSerializer):
    """Used by student to create a new appointment."""

    class Meta:
        model = Appointment
        fields = [
            "id", "doctor", "appointment_date", "appointment_time",
            "reason", "is_emergency",
        ]
        read_only_fields = ["id"]

    def create(self, validated_data):
        from django.db import transaction
        student = self.context["request"].user.student_profile

        with transaction.atomic():
            # Assign the next sequential token for this doctor+date (FCFS)
            from django.db.models import Max
            existing_max = Appointment.objects.filter(
                doctor=validated_data["doctor"],
                appointment_date=validated_data["appointment_date"],
            ).aggregate(max_token=Max("token_number"))["max_token"] or 0

            from django.utils import timezone
            token = existing_max + 1
            validated_data["token_number"] = token
            if not validated_data.get("opd_number"):
                validated_data["opd_number"] = f"OPD-{timezone.now().strftime('%m%d')}-{token:03d}"
            validated_data["student"] = student
            appointment = super().create(validated_data)

        return appointment


class AppointmentListSerializer(serializers.ModelSerializer):
    """Doctor's queue and student's appointment list view."""
    patient_name = serializers.CharField(source="student.name")
    patient_email = serializers.EmailField(source="student.user.email", read_only=True)
    roll_no = serializers.CharField(source="student.roll_no")
    doctor_name = serializers.CharField(source="doctor.name", read_only=True)
    doctor_specialization = serializers.CharField(source="doctor.specialization", read_only=True)
    patient_category = serializers.SerializerMethodField()
    has_prescription = serializers.SerializerMethodField()
    age = serializers.SerializerMethodField()
    gender = serializers.CharField(source="student.gender", read_only=True)
    department = serializers.CharField(source="student.department", read_only=True)
    program = serializers.CharField(source="student.program", read_only=True)
    hostel = serializers.CharField(source="student.hostel", read_only=True)
    phone = serializers.CharField(source="student.phone", read_only=True)
    allergies = serializers.CharField(source="student.allergies", read_only=True)
    current_medicines = serializers.CharField(source="student.current_medicines", read_only=True)
    past_illness = serializers.CharField(source="student.past_illness", read_only=True)
    father_husband_name = serializers.CharField(source="student.emergency_contact_name", read_only=True)
    diagnosis = serializers.SerializerMethodField()
    examination = serializers.SerializerMethodField()
    doctor_notes = serializers.SerializerMethodField()
    selected_tests = serializers.SerializerMethodField()
    complaints = serializers.SerializerMethodField()
    prescribed_medicines = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "id", "token_number", "opd_number", "doctor_name", "doctor_specialization",
            "patient_name", "patient_email", "roll_no", "patient_category",
            "age", "gender", "department", "program", "hostel", "phone",
            "allergies", "current_medicines", "past_illness", "father_husband_name",
            "appointment_date", "appointment_time",
            "status", "is_emergency", "reason", "has_prescription",
            "diagnosis", "examination", "doctor_notes", "selected_tests",
            "complaints", "prescribed_medicines",
        ]

    def get_patient_category(self, obj):
        program = obj.student.program or ""
        if "PhD" in program or "M.Tech" in program or "M.S." in program:
            return "Research Scholar"
        elif program:
            return "Student"
        return "Staff"

    def get_has_prescription(self, obj):
        return hasattr(obj, "prescription")

    def get_age(self, obj):
        dob = getattr(obj.student, "date_of_birth", None)
        if not dob:
            return 21
        from django.utils import timezone
        today = timezone.localdate()
        return today.year - dob.year - ((today.month, today.day) < (dob.month, dob.day))

    def get_diagnosis(self, obj):
        return obj.medical_record.diagnosis if hasattr(obj, "medical_record") else ""

    def get_examination(self, obj):
        return obj.medical_record.examination if hasattr(obj, "medical_record") else None

    def get_doctor_notes(self, obj):
        return obj.medical_record.doctor_notes if hasattr(obj, "medical_record") else ""

    def get_selected_tests(self, obj):
        return obj.medical_record.selected_tests if hasattr(obj, "medical_record") else []

    def get_complaints(self, obj):
        if hasattr(obj, "medical_record") and obj.medical_record.complaints:
            return obj.medical_record.complaints
        return [{"complaint": obj.reason, "duration": "Today"}] if obj.reason else []

    def get_prescribed_medicines(self, obj):
        if hasattr(obj, "prescription"):
            return VisitMedicineSerializer(obj.prescription.medicines.all(), many=True).data
        return []


class AppointmentStatusUpdateSerializer(serializers.ModelSerializer):
    """Doctor updates appointment status (Waiting → Consulting → Completed / No Show)."""
    class Meta:
        model = Appointment
        fields = ["status"]

    def validate_status(self, value):
        allowed = [
            AppointmentStatus.BOOKED,
            AppointmentStatus.IN_PROGRESS,
            AppointmentStatus.COMPLETED,
            AppointmentStatus.CANCELLED,
            AppointmentStatus.NO_SHOW,
        ]
        if value not in allowed:
            raise serializers.ValidationError(f"Invalid status transition: {value}")
        return value


# ── Medical Record / Consultation ─────────────────────────────────────────

class PrescriptionMedicineWriteSerializer(serializers.Serializer):
    medicine_id = serializers.IntegerField(required=False, allow_null=True)
    name = serializers.CharField(max_length=200, required=False, allow_blank=True, default="")
    strength = serializers.CharField(max_length=50, required=False, allow_blank=True, default="")
    form = serializers.CharField(max_length=50, required=False, allow_blank=True, default="Tablet")
    dosage_frequency = serializers.CharField(max_length=100, required=False, allow_blank=True, default="1-0-1")
    duration_days = serializers.IntegerField(min_value=1, default=3)
    prescribed_quantity = serializers.IntegerField(min_value=1, default=1)

    def validate(self, data):
        if not data.get("medicine_id") and not (data.get("name") or "").strip():
            raise serializers.ValidationError("Either medicine_id or name is required.")
        return data


class ConsultationWriteSerializer(serializers.Serializer):
    """
    Doctor submits the full consultation form:
    Creates/updates MedicalRecord and creates Prescription with medicines.
    """
    # Medical record fields
    complaints = serializers.ListField(child=serializers.DictField(), default=list)
    examination = serializers.DictField(default=dict)
    symptoms = serializers.CharField(required=False, allow_blank=True, default="")
    diagnosis = serializers.CharField()
    doctor_notes = serializers.CharField(required=False, allow_blank=True, default="")
    diagnostic_reports = serializers.ListField(
        child=serializers.DictField(), required=False, default=list
    )
    selected_tests = serializers.ListField(
        child=serializers.CharField(), required=False, default=list
    )
    # Prescription fields
    instructions = serializers.CharField(required=False, allow_blank=True, default="")
    payment_status = serializers.ChoiceField(
        choices=["CREDIT_STUDENT", "PAID_CASH", "PENDING_CASH"],
        default="CREDIT_STUDENT",
    )
    medicines = PrescriptionMedicineWriteSerializer(many=True, required=False, default=list)
    deliver_to_pharmacy = serializers.BooleanField(default=True)
    delivery_target = serializers.ChoiceField(
        choices=["patient", "pharmacy", "pharmacist", "both"],
        required=False,
        allow_blank=True,
        default="",
    )
    patient_email = serializers.EmailField(required=False, allow_blank=True, default="")
    send_slip_email = serializers.BooleanField(required=False, default=False)


class MedicalRecordSerializer(serializers.ModelSerializer):
    class Meta:
        model = MedicalRecord
        fields = [
            "id", "appointment", "student", "doctor",
            "complaints", "examination", "symptoms",
            "diagnosis", "doctor_notes", "diagnostic_reports",
            "selected_tests", "created_at", "updated_at",
        ]
        read_only_fields = ["id", "appointment", "student", "doctor", "created_at", "updated_at"]


# ── Patient History ────────────────────────────────────────────────────────

class VisitMedicineSerializer(serializers.ModelSerializer):
    name = serializers.CharField(source="medicine.name")
    strength = serializers.CharField(source="medicine.strength")

    class Meta:
        model = PrescriptionMedicine
        fields = ["name", "strength", "dosage_frequency", "duration_days", "prescribed_quantity"]


class PatientVisitSerializer(serializers.ModelSerializer):
    """One visit record as returned to the patient."""
    doctor_name = serializers.CharField(source="doctor.name")
    date = serializers.DateField(source="appointment_date")
    opd_number = serializers.CharField(default="", allow_blank=True)
    medicines = serializers.SerializerMethodField()
    diagnosis = serializers.SerializerMethodField()
    complaint = serializers.SerializerMethodField()
    prescription_status = serializers.SerializerMethodField()

    class Meta:
        model = Appointment
        fields = [
            "id", "date", "doctor_name", "opd_number",
            "complaint", "diagnosis",
            "medicines", "prescription_status",
        ]

    def get_medicines(self, obj):
        if hasattr(obj, "prescription"):
            return VisitMedicineSerializer(obj.prescription.medicines.all(), many=True).data
        return []

    def get_diagnosis(self, obj):
        if hasattr(obj, "medical_record"):
            return obj.medical_record.diagnosis
        return ""

    def get_prescription_status(self, obj):
        if hasattr(obj, "prescription"):
            return obj.prescription.status
        return ""

    def get_complaint(self, obj):
        if hasattr(obj, "medical_record") and obj.medical_record.complaints:
            return ", ".join(
                c.get("complaint", "") for c in obj.medical_record.complaints
            )
        return obj.reason or ""


# ── Public / Kiosk Appointment Booking ─────────────────────────────────────

class PublicAppointmentBookSerializer(serializers.Serializer):
    """
    Kiosk / Walk-in / Public booking without prior login.
    Creates or looks up the StudentProfile (or guest record),
    and assigns an immediate sequential token.
    """
    name = serializers.CharField(max_length=150)
    email = serializers.EmailField()
    age = serializers.IntegerField(required=False, min_value=1, max_value=120)
    gender = serializers.CharField(max_length=20, required=False, allow_blank=True)
    entry_number = serializers.CharField(max_length=50, required=False, allow_blank=True)
    department = serializers.CharField(max_length=100, required=False, allow_blank=True)
    father_or_husband_name = serializers.CharField(max_length=150, required=False, allow_blank=True)
    complaints = serializers.CharField()
    past_illness = serializers.CharField(required=False, allow_blank=True, default="")
    allergies = serializers.CharField(required=False, allow_blank=True, default="")
    doctor_id = serializers.IntegerField()
    appointment_date = serializers.DateField()
    appointment_time = serializers.TimeField()
    is_emergency = serializers.BooleanField(default=False)
    phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    emergency_contact_name = serializers.CharField(max_length=150, required=False, allow_blank=True, default="")
    emergency_contact_phone = serializers.CharField(max_length=20, required=False, allow_blank=True, default="")
    report_file = serializers.FileField(required=False, allow_null=True)
    report_name = serializers.CharField(required=False, allow_blank=True, default="")
    report_type = serializers.CharField(required=False, allow_blank=True, default="Lab Report")
    session_token = serializers.CharField(required=False, allow_blank=True, default="")



# ── Patient Reports ────────────────────────────────────────────────────────

class PatientReportSerializer(serializers.ModelSerializer):
    formatted_date = serializers.SerializerMethodField()
    formatted_size = serializers.SerializerMethodField()
    file_url = serializers.SerializerMethodField()

    class Meta:
        from .models import PatientReport
        model = PatientReport
        fields = [
            "id", "report_name", "report_type", "file_url",
            "file_size", "formatted_size", "mime_type",
            "summary", "uploaded_at", "formatted_date",
        ]

    def get_formatted_date(self, obj):
        return obj.uploaded_at.strftime("%d %b %Y, %I:%M %p")

    def get_formatted_size(self, obj):
        size = obj.file_size
        if size >= 1024 * 1024:
            return f"{size / (1024 * 1024):.2f} MB"
        elif size >= 1024:
            return f"{size / 1024:.1f} KB"
        return f"{size} B"

    def get_file_url(self, obj):
        request = self.context.get("request")
        if obj.file:
            if request:
                return request.build_absolute_uri(obj.file.url)
            return obj.file.url
        return ""

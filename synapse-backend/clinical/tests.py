"""
Tests for SYNapse clinical email workflows:
  1. New patient credentials generation & email on public/Consult Now booking
  2. Celery task dispatch with synchronous fallback when worker is unavailable
  3. OPD Slip PDF generation and email delivery for 'patient' / 'both' targets
"""
from datetime import date, time
from unittest.mock import patch

from django.core import mail
from django.test import override_settings
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from accounts.models import DoctorProfile, StudentProfile, User, UserRole
from clinical.models import Appointment, MedicalRecord
from clinical.pdf import generate_opd_slip_pdf
from clinical.tasks import (
    dispatch_celery_task,
    send_new_patient_credentials_email,
    send_opd_slip_pdf_email,
)


@override_settings(
    EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend",
    DEFAULT_FROM_EMAIL="2026aim1007@iitrpr.ac.in",
)
class EmailWorkflowTests(APITestCase):
    def setUp(self):
        self.doctor_user = User.objects.create_user(
            email="dr.test@iitrpr.ac.in",
            password="docpassword123",
            role=UserRole.DOCTOR,
        )
        self.doctor = DoctorProfile.objects.create(
            user=self.doctor_user,
            name="Dr. Meera Iyer",
            specialization="General Physician",
            cabin="OPD Room 101",
        )
        self.public_book_url = reverse("clinical-appointment-public")

    def test_public_booking_creates_user_and_emails_credentials(self):
        payload = {
            "name": "Riya Verma",
            "email": "riya.verma@iitrpr.ac.in",
            "age": 20,
            "gender": "Female",
            "entry_number": "2024CSB1001",
            "department": "CSE",
            "complaints": "High fever and headache for 2 days",
            "doctor_id": self.doctor.id,
            "appointment_date": str(date.today()),
            "appointment_time": "10:15:00",
        }

        with patch("config.celery.app.control.inspect") as mock_inspect:
            # Simulate Celery worker not running -> fallback execution runs synchronously
            mock_inspect.return_value.registered.return_value = {}
            resp = self.client.post(self.public_book_url, payload, format="json")

        self.assertEqual(resp.status_code, status.HTTP_201_CREATED)
        self.assertTrue(resp.data["success"])
        self.assertTrue(resp.data["account_created"])
        opd_number = resp.data["opd_number"]
        token_number = resp.data["token_number"]

        user = User.objects.get(email="riya.verma@iitrpr.ac.in")
        self.assertTrue(hasattr(user, "student_profile"))
        self.assertEqual(user.student_profile.name, "Riya Verma")
        self.assertEqual(user.student_profile.roll_no, "2024CSB1001")

        # Two emails: credentials email + appointment confirmation email
        self.assertEqual(len(mail.outbox), 2)
        cred_email = next(m for m in mail.outbox if "Credentials" in m.subject)
        self.assertEqual(cred_email.from_email, "2026aim1007@iitrpr.ac.in")
        self.assertEqual(cred_email.to, ["riya.verma@iitrpr.ac.in"])
        self.assertIn("riya.verma@iitrpr.ac.in", cred_email.body)
        self.assertIn(opd_number, cred_email.body)
        self.assertIn(f"#{token_number}", cred_email.body)

        # Extract temporary password and verify user can log in with it
        pwd_line = next(line for line in cred_email.body.splitlines() if "Temporary Password:" in line)
        raw_password = pwd_line.split("Temporary Password:", 1)[1].strip()
        self.assertEqual(len(raw_password), 10)
        self.assertTrue(user.check_password(raw_password))

        # Verify booking again with same email does NOT recreate account or send credentials again
        mail.outbox.clear()
        with patch("config.celery.app.control.inspect") as mock_inspect:
            mock_inspect.return_value.registered.return_value = {}
            resp2 = self.client.post(self.public_book_url, payload, format="json")

        self.assertEqual(resp2.status_code, status.HTTP_201_CREATED)
        self.assertFalse(resp2.data["account_created"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertNotIn("Credentials", mail.outbox[0].subject)

    def test_send_opd_slip_pdf_email_targets_and_pdf_generation(self):
        patient_user = User.objects.create_user(
            email="patient.slip@iitrpr.ac.in",
            password="patpassword123",
            role=UserRole.STUDENT,
        )
        student = StudentProfile.objects.create(
            user=patient_user,
            roll_no="2024MEB1002",
            name="Kabir Malhotra",
            department="Mechanical",
            program="B.Tech",
            gender="Male",
            allergies="Sulfa drugs",
        )
        appointment = Appointment.objects.create(
            student=student,
            doctor=self.doctor,
            appointment_date=date.today(),
            appointment_time=time(11, 0),
            token_number=7,
            opd_number="OPD-1130-007",
            reason="Cough & cold",
        )
        MedicalRecord.objects.create(
            appointment=appointment,
            student=student,
            doctor=self.doctor,
            complaints=[{"complaint": "Dry cough", "duration": "3 days"}],
            examination={"bp": "120/80", "pulse": "78", "temperature": "99.4", "spo2": "99", "oe": "NAD"},
            diagnosis="Acute Upper Respiratory Infection & Mild Fever",
            doctor_notes="Steam inhalation & warm water gargles",
            selected_tests=["CBC"],
        )

        # Verify PDF generator directly (including special XML characters)
        pdf_bytes = generate_opd_slip_pdf(
            appointment,
            slip_payload={
                "diagnosis": "URTI & Sore Throat <Acute>",
                "prescriptions": [
                    {
                        "name": "Paracetamol",
                        "strength": "500 mg",
                        "dose": "1",
                        "timesPerDay": "3",
                        "days": 3,
                        "instructions": "After food & water",
                    }
                ],
            },
        )
        self.assertTrue(pdf_bytes.startswith(b"%PDF-"))
        self.assertGreater(len(pdf_bytes), 1000)

        send_slip_url = reverse("clinical-appointment-send-slip", args=[appointment.id])

        # Unauthenticated must fail
        unauth_resp = self.client.post(send_slip_url, {"delivery_target": "patient"}, format="json")
        self.assertEqual(unauth_resp.status_code, status.HTTP_401_UNAUTHORIZED)

        self.client.force_authenticate(user=self.doctor_user)

        # 1. Pharmacy only -> no email sent
        mail.outbox.clear()
        resp_pharma = self.client.post(send_slip_url, {"delivery_target": "pharmacy"}, format="json")
        self.assertEqual(resp_pharma.status_code, status.HTTP_200_OK)
        self.assertFalse(resp_pharma.data["emailed"])
        self.assertEqual(len(mail.outbox), 0)

        # 2. Patient only -> falls back to appointment.student.user.email
        mail.outbox.clear()
        with patch("config.celery.app.control.inspect") as mock_inspect:
            mock_inspect.return_value.registered.return_value = {}
            resp_pat = self.client.post(
                send_slip_url,
                {
                    "delivery_target": "patient",
                    "slip_payload": {
                        "diagnosis": "Viral Fever",
                        "prescriptions": [
                            {
                                "name": "Cetirizine",
                                "strength": "10 mg",
                                "dose": "1",
                                "timesPerDay": "1",
                                "days": 5,
                                "instructions": "At bedtime",
                            }
                        ],
                    },
                },
                format="json",
            )
        self.assertEqual(resp_pat.status_code, status.HTTP_200_OK)
        self.assertTrue(resp_pat.data["emailed"])
        self.assertEqual(resp_pat.data["recipient_email"], "patient.slip@iitrpr.ac.in")
        self.assertEqual(resp_pat.data["filename"], "OPD_Slip_OPD-1130-007.pdf")

        self.assertEqual(len(mail.outbox), 1)
        sent = mail.outbox[0]
        self.assertEqual(sent.from_email, "2026aim1007@iitrpr.ac.in")
        self.assertEqual(sent.to, ["patient.slip@iitrpr.ac.in"])
        self.assertEqual(len(sent.attachments), 1)
        att_name, att_content, att_mime = sent.attachments[0]
        self.assertEqual(att_name, "OPD_Slip_OPD-1130-007.pdf")
        self.assertEqual(att_mime, "application/pdf")
        self.assertTrue(att_content.startswith(b"%PDF-"))

        # 3. Both with explicit email override
        mail.outbox.clear()
        with patch("config.celery.app.control.inspect") as mock_inspect:
            mock_inspect.return_value.registered.return_value = {}
            resp_both = self.client.post(
                send_slip_url,
                {
                    "delivery_target": "both",
                    "patient_email": "alt.kabir@iitrpr.ac.in",
                },
                format="json",
            )
        self.assertEqual(resp_both.status_code, status.HTTP_200_OK)
        self.assertTrue(resp_both.data["emailed"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["alt.kabir@iitrpr.ac.in"])

    def test_dispatch_celery_task_uses_delay_when_worker_registered(self):
        with patch("config.celery.app.control.inspect") as mock_inspect, patch.object(
            send_new_patient_credentials_email, "delay"
        ) as mock_delay:
            mock_inspect.return_value.registered.return_value = {
                "celery@worker1": [send_new_patient_credentials_email.name]
            }
            dispatch_celery_task(send_new_patient_credentials_email, 1, "Pass123456", 2)
            mock_delay.assert_called_once_with(1, "Pass123456", 2)

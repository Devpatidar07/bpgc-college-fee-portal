import io
import os
import unittest
from decimal import Decimal

# Importing the WSGI module creates its default app. Keep that bootstrap isolated
# from any real local/production database while the tests are imported.
_original_database_url = os.environ.get("DATABASE_URL")
_original_admin_password = os.environ.get("ADMIN_PASSWORD")
os.environ["DATABASE_URL"] = "sqlite://"
os.environ["ADMIN_PASSWORD"] = "test-bootstrap-password-123"
from app import create_app
if _original_database_url is None:
    os.environ.pop("DATABASE_URL", None)
else:
    os.environ["DATABASE_URL"] = _original_database_url
if _original_admin_password is None:
    os.environ.pop("ADMIN_PASSWORD", None)
else:
    os.environ["ADMIN_PASSWORD"] = _original_admin_password
from extensions import db
from models import Enrollment, FeeStructure, Payment, Student, User


class FeePortalWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.app = create_app({
            "TESTING": True,
            "WTF_CSRF_ENABLED": False,
            "SECRET_KEY": "test-secret-key-only",
            "SQLALCHEMY_DATABASE_URI": "sqlite://",
        })
        self.client = self.app.test_client()
        with self.app.app_context():
            db.drop_all()
            db.create_all()
            admin = User(username="testadmin")
            admin.set_password("Test-Admin-Password-123")
            db.session.add(admin)
            db.session.commit()

    def tearDown(self):
        with self.app.app_context():
            db.session.remove()
            db.drop_all()

    def sign_in(self):
        return self.client.post("/login", data={
            "username": "testadmin",
            "password": "Test-Admin-Password-123",
        }, follow_redirects=True)

    def test_login_protects_dashboard(self):
        response = self.client.get("/")
        self.assertEqual(response.status_code, 302)
        response = self.sign_in()
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"COLLEGE FINANCE OVERVIEW", response.data)

    def test_fee_rate_update_applies_to_matching_students_only(self):
        with self.app.app_context():
            boy = Student(admission_no="BPGC001", full_name="Aarav Sharma", gender="Boy")
            girl = Student(admission_no="BPGC002", full_name="Anaya Verma", gender="Girl")
            other_year = Student(admission_no="BPGC003", full_name="Kabir Jain", gender="Boy")
            db.session.add_all([boy, girl, other_year])
            db.session.flush()
            boy_enrolment = Enrollment(student=boy, academic_year="2026-27", class_name="B.A. First Year", total_fee=Decimal("10000"))
            girl_enrolment = Enrollment(student=girl, academic_year="2026-27", class_name="B.A. First Year", total_fee=Decimal("9000"))
            old_year_enrolment = Enrollment(student=other_year, academic_year="2025-26", class_name="B.A. First Year", total_fee=Decimal("8000"))
            db.session.add_all([boy_enrolment, girl_enrolment, old_year_enrolment])
            db.session.commit()
        self.sign_in()
        response = self.client.post("/fees", data={
            "academic_year": "2026-27",
            "class_name": "B.A. First Year",
            "boy_fee": "12000",
            "girl_fee": "11000",
            "other_fee": "",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            self.assertEqual(Enrollment.query.filter_by(academic_year="2026-27", class_name="B.A. First Year").filter(Enrollment.student.has(gender="Boy")).first().total_fee, Decimal("12000.00"))
            self.assertEqual(Enrollment.query.filter_by(academic_year="2026-27", class_name="B.A. First Year").filter(Enrollment.student.has(gender="Girl")).first().total_fee, Decimal("11000.00"))
            self.assertEqual(Enrollment.query.filter_by(academic_year="2025-26").first().total_fee, Decimal("8000.00"))
            self.assertEqual(FeeStructure.query.count(), 2)

    def test_payment_creates_receipt_and_updates_due(self):
        with self.app.app_context():
            student = Student(admission_no="BPGC010", full_name="Meera Patil", gender="Girl")
            db.session.add(student)
            db.session.flush()
            enrollment = Enrollment(student=student, academic_year="2026-27", class_name="B.Com First Year", total_fee=Decimal("15000"))
            db.session.add(enrollment)
            db.session.commit()
            enrollment_id = enrollment.id
            student_id = student.id
        self.sign_in()
        response = self.client.post(f"/enrollments/{enrollment_id}/payments", data={
            "amount": "5000",
            "paid_on": "2026-12-18",
            "payment_mode": "UPI",
            "transaction_ref": "UTR-TEST-001",
            "notes": "First instalment",
        }, follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn(b"BPGC/2026/", response.data)
        with self.app.app_context():
            payment = Payment.query.one()
            enrollment = db.session.get(Enrollment, enrollment_id)
            self.assertEqual(payment.receipt_no, f"BPGC/2026/{payment.id:06d}")
            self.assertEqual(enrollment.paid_amount, Decimal("5000.00"))
            self.assertEqual(enrollment.due_amount, Decimal("10000.00"))
        profile = self.client.get(f"/students/{student_id}")
        self.assertEqual(profile.status_code, 200)
        self.assertIn(b"Year-wise fee history", profile.data)

    def test_csv_import_creates_students_and_enrolments(self):
        self.sign_in()
        csv_content = (
            "admission_no,full_name,father_name,gender,mobile,email,class_name,academic_year,total_fee\n"
            "BPGC101,Riya Joshi,Manoj Joshi,Girl,9876543210,,B.Sc First Year,2026-27,12500\n"
        )
        response = self.client.post("/students/import", data={
            "file": (io.BytesIO(csv_content.encode("utf-8")), "students.csv")
        }, content_type="multipart/form-data", follow_redirects=True)
        self.assertEqual(response.status_code, 200)
        with self.app.app_context():
            self.assertEqual(Student.query.filter_by(admission_no="BPGC101").count(), 1)
            enrollment = Enrollment.query.join(Student).filter(Student.admission_no == "BPGC101").one()
            self.assertEqual(enrollment.total_fee, Decimal("12500.00"))


if __name__ == "__main__":
    unittest.main()

from datetime import datetime, date
from decimal import Decimal

from flask_login import UserMixin
from werkzeug.security import generate_password_hash, check_password_hash

from extensions import db


class User(UserMixin, db.Model):
    __tablename__ = "users"

    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False, index=True)
    password_hash = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    def set_password(self, password: str) -> None:
        self.password_hash = generate_password_hash(password)

    def check_password(self, password: str) -> bool:
        return check_password_hash(self.password_hash, password)


class Student(db.Model):
    __tablename__ = "students"

    id = db.Column(db.Integer, primary_key=True)
    admission_no = db.Column(db.String(40), unique=True, nullable=False, index=True)
    full_name = db.Column(db.String(160), nullable=False, index=True)
    father_name = db.Column(db.String(160), default="")
    gender = db.Column(db.String(16), nullable=False, default="Other", index=True)
    mobile = db.Column(db.String(24), default="")
    email = db.Column(db.String(160), default="")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    enrollments = db.relationship(
        "Enrollment", back_populates="student", cascade="all, delete-orphan",
        order_by="Enrollment.academic_year.desc()"
    )

    def __repr__(self) -> str:
        return f"<Student {self.admission_no}: {self.full_name}>"


class FeeStructure(db.Model):
    __tablename__ = "fee_structures"
    __table_args__ = (
        db.UniqueConstraint("academic_year", "class_name", "gender", name="uq_fee_year_class_gender"),
    )

    id = db.Column(db.Integer, primary_key=True)
    academic_year = db.Column(db.String(9), nullable=False, index=True)
    class_name = db.Column(db.String(80), nullable=False, index=True)
    gender = db.Column(db.String(16), nullable=False)
    total_fee = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    updated_by = db.Column(db.String(80), default="admin")


class Enrollment(db.Model):
    __tablename__ = "enrollments"
    __table_args__ = (
        db.UniqueConstraint("student_id", "academic_year", name="uq_student_academic_year"),
    )

    id = db.Column(db.Integer, primary_key=True)
    student_id = db.Column(db.Integer, db.ForeignKey("students.id", ondelete="CASCADE"), nullable=False, index=True)
    academic_year = db.Column(db.String(9), nullable=False, index=True)
    class_name = db.Column(db.String(80), nullable=False, index=True)
    total_fee = db.Column(db.Numeric(12, 2), nullable=False, default=Decimal("0.00"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    student = db.relationship("Student", back_populates="enrollments")
    payments = db.relationship(
        "Payment", back_populates="enrollment", cascade="all, delete-orphan",
        order_by="Payment.paid_on.desc(), Payment.id.desc()"
    )

    @property
    def paid_amount(self) -> Decimal:
        return sum((payment.amount for payment in self.payments), Decimal("0.00"))

    @property
    def due_amount(self) -> Decimal:
        return max(Decimal("0.00"), Decimal(self.total_fee or 0) - self.paid_amount)

    @property
    def excess_amount(self) -> Decimal:
        return max(Decimal("0.00"), self.paid_amount - Decimal(self.total_fee or 0))

    @property
    def payment_status(self) -> str:
        if Decimal(self.total_fee or 0) <= 0 and self.paid_amount <= 0:
            return "Unconfigured"
        if self.due_amount <= 0:
            return "Paid"
        if self.paid_amount > 0:
            return "Partial"
        return "Due"


class Payment(db.Model):
    __tablename__ = "payments"

    id = db.Column(db.Integer, primary_key=True)
    enrollment_id = db.Column(db.Integer, db.ForeignKey("enrollments.id", ondelete="CASCADE"), nullable=False, index=True)
    amount = db.Column(db.Numeric(12, 2), nullable=False)
    paid_on = db.Column(db.Date, nullable=False, default=date.today, index=True)
    payment_mode = db.Column(db.String(24), nullable=False, default="Cash")
    transaction_ref = db.Column(db.String(100), default="")
    receipt_no = db.Column(db.String(40), unique=True, nullable=False, index=True)
    notes = db.Column(db.String(500), default="")
    recorded_by = db.Column(db.String(80), default="admin")
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    enrollment = db.relationship("Enrollment", back_populates="payments")

    @property
    def student(self):
        return self.enrollment.student

import csv
import io
import os
import secrets
from datetime import date, datetime, timedelta
from decimal import Decimal
from pathlib import Path

from flask import (
    Flask, flash, make_response, redirect, render_template, request,
    url_for,
)
from flask_login import current_user, login_required, login_user, logout_user
from dotenv import load_dotenv
from sqlalchemy import func, or_
from sqlalchemy.orm import joinedload, selectinload

from extensions import csrf, db, login_manager
from models import Enrollment, FeeStructure, Payment, Student, User
from utils import GENDERS, PAYMENT_MODES, current_academic_year, format_inr, parse_money

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")


def create_app(test_config=None):
    app = Flask(__name__, instance_relative_config=True)
    Path(app.instance_path).mkdir(parents=True, exist_ok=True)
    database_url = os.environ.get("DATABASE_URL", f"sqlite:///{Path(app.instance_path) / 'fee_portal.db'}")
    if database_url.startswith("postgres://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgres://"):]
    elif database_url.startswith("postgresql://"):
        database_url = "postgresql+psycopg://" + database_url[len("postgresql://"):]
    app.config.from_mapping(
        SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this-secret"),
        SQLALCHEMY_DATABASE_URI=database_url,
        SQLALCHEMY_TRACK_MODIFICATIONS=False,
        MAX_CONTENT_LENGTH=5 * 1024 * 1024,
        SESSION_COOKIE_HTTPONLY=True,
        SESSION_COOKIE_SAMESITE="Lax",
        SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
        REMEMBER_COOKIE_HTTPONLY=True,
        REMEMBER_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "0") == "1",
        PERMANENT_SESSION_LIFETIME=timedelta(hours=8),
    )
    if test_config:
        app.config.update(test_config)

    db.init_app(app)
    login_manager.init_app(app)
    csrf.init_app(app)
    login_manager.login_view = "login"
    login_manager.login_message = "Please sign in to access the fee portal."
    login_manager.login_message_category = "info"

    app.jinja_env.filters["inr"] = format_inr

    @login_manager.user_loader
    def load_user(user_id):
        return db.session.get(User, int(user_id))

    @app.after_request
    def set_security_headers(response):
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response

    @app.context_processor
    def inject_globals():
        return {
            "current_year": current_academic_year(),
            "today": date.today(),
            "college_name": "Bherulal Patidar Govt. P. G. College, Mhow",
            "college_short": "BPGC",
            "year_options": sorted(
                {row[0] for row in db.session.query(Enrollment.academic_year).distinct().all()}
                | {row[0] for row in db.session.query(FeeStructure.academic_year).distinct().all()}
                | {current_academic_year()}, reverse=True
            ),
        }

    with app.app_context():
        db.create_all()
        _ensure_initial_admin(app)

    # --------------------------- authentication ---------------------------
    @app.route("/login", methods=["GET", "POST"])
    def login():
        if current_user.is_authenticated:
            return redirect(url_for("dashboard"))
        if request.method == "POST":
            username = request.form.get("username", "").strip()
            password = request.form.get("password", "")
            user = User.query.filter_by(username=username).first()
            if user and user.is_active and user.check_password(password):
                login_user(user, remember=request.form.get("remember") == "on")
                next_url = request.args.get("next", "")
                if next_url.startswith("/") and not next_url.startswith("//"):
                    return redirect(next_url)
                flash("Welcome back. Your college fee workspace is ready.", "success")
                return redirect(url_for("dashboard"))
            flash("The username or password was not correct.", "danger")
        return render_template("login.html")

    @app.post("/logout")
    @login_required
    def logout():
        logout_user()
        flash("You have been securely signed out.", "info")
        return redirect(url_for("login"))

    # -------------------------------- home ---------------------------------
    @app.get("/")
    @login_required
    def dashboard():
        year = request.args.get("year", current_academic_year()).strip() or current_academic_year()
        enrollments = (
            Enrollment.query.options(
                joinedload(Enrollment.student), selectinload(Enrollment.payments)
            ).filter_by(academic_year=year).all()
        )
        total_students = len(enrollments)
        total_fee = sum((Decimal(e.total_fee or 0) for e in enrollments), Decimal("0.00"))
        total_paid = sum((e.paid_amount for e in enrollments), Decimal("0.00"))
        total_due = sum((e.due_amount for e in enrollments), Decimal("0.00"))
        paid_count = sum(1 for e in enrollments if Decimal(e.total_fee or 0) > 0 and e.due_amount <= 0)
        due_count = sum(1 for e in enrollments if e.due_amount > 0)
        collection_rate = float((total_paid / total_fee * 100) if total_fee else 0)

        class_totals = {}
        for enrollment in enrollments:
            bucket = class_totals.setdefault(enrollment.class_name, {"fee": Decimal("0"), "paid": Decimal("0"), "due": Decimal("0"), "count": 0})
            bucket["fee"] += Decimal(enrollment.total_fee or 0)
            bucket["paid"] += enrollment.paid_amount
            bucket["due"] += enrollment.due_amount
            bucket["count"] += 1
        class_rows = sorted(class_totals.items(), key=lambda item: item[0].lower())

        months = []
        first_month = date.today().replace(day=1)
        for offset in range(5, -1, -1):
            month_index = first_month.month - offset
            year_index = first_month.year
            while month_index <= 0:
                month_index += 12
                year_index -= 1
            start = date(year_index, month_index, 1)
            end = date(year_index + (1 if month_index == 12 else 0), 1 if month_index == 12 else month_index + 1, 1)
            amount = db.session.query(func.coalesce(func.sum(Payment.amount), 0)).filter(
                Payment.paid_on >= start, Payment.paid_on < end
            ).scalar() or 0
            months.append({"label": start.strftime("%b"), "value": float(amount)})

        recent_payments = (
            Payment.query.options(
                joinedload(Payment.enrollment).joinedload(Enrollment.student)
            ).order_by(Payment.created_at.desc()).limit(6).all()
        )
        due_students = sorted(
            (e for e in enrollments if e.due_amount > 0),
            key=lambda e: e.due_amount,
            reverse=True,
        )[:7]

        return render_template(
            "dashboard.html", year=year, total_students=total_students,
            total_fee=total_fee, total_paid=total_paid, total_due=total_due,
            paid_count=paid_count, due_count=due_count,
            collection_rate=collection_rate, class_rows=class_rows,
            months=months, recent_payments=recent_payments,
            due_students=due_students,
        )

    # ------------------------------- students ------------------------------
    @app.get("/students")
    @login_required
    def students():
        year = request.args.get("year", current_academic_year()).strip()
        query_text = request.args.get("q", "").strip()
        class_filter = request.args.get("class_name", "").strip()
        gender_filter = request.args.get("gender", "").strip()
        status_filter = request.args.get("status", "").strip()

        query = (
            db.session.query(Enrollment)
            .join(Enrollment.student)
            .options(joinedload(Enrollment.student), selectinload(Enrollment.payments))
            .filter(Enrollment.academic_year == year)
        )
        if query_text:
            like = f"%{query_text}%"
            query = query.filter(or_(Student.full_name.ilike(like), Student.admission_no.ilike(like), Student.father_name.ilike(like), Student.mobile.ilike(like)))
        if class_filter:
            query = query.filter(Enrollment.class_name == class_filter)
        if gender_filter:
            query = query.filter(Student.gender == gender_filter)
        all_rows = query.order_by(Enrollment.class_name.asc(), Student.full_name.asc()).all()
        if status_filter == "due":
            all_rows = [e for e in all_rows if e.due_amount > 0]
        elif status_filter == "paid":
            all_rows = [e for e in all_rows if Decimal(e.total_fee or 0) > 0 and e.due_amount <= 0]
        page = max(1, request.args.get("page", 1, type=int))
        per_page = max(len(all_rows), 1) if class_filter else 25
        total_pages = max(1, (len(all_rows) + per_page - 1) // per_page)
        page = min(page, total_pages)
        rows = all_rows[(page - 1) * per_page: page * per_page]
        class_names = sorted({e.class_name for e in Enrollment.query.filter_by(academic_year=year).all()}, key=str.lower)
        return render_template(
            "students.html", rows=rows, year=year, q=query_text,
            class_filter=class_filter, gender_filter=gender_filter,
            status_filter=status_filter, class_names=class_names,
            page=page, total_pages=total_pages, total_results=len(all_rows),
        )

    @app.route("/students/new", methods=["GET", "POST"])
    @login_required
    def student_new():
        if request.method == "POST":
            admission_no = request.form.get("admission_no", "").strip()
            full_name = request.form.get("full_name", "").strip()
            father_name = request.form.get("father_name", "").strip()
            gender = request.form.get("gender", "").strip()
            mobile = request.form.get("mobile", "").strip()
            email = request.form.get("email", "").strip()
            class_name = request.form.get("class_name", "").strip()
            year = request.form.get("academic_year", current_academic_year()).strip()
            if not all([admission_no, full_name, gender, class_name, year]):
                flash("Admission number, student name, gender, class and academic year are required.", "danger")
                return render_template("student_form.html", student=None, year=year)
            if gender not in GENDERS:
                flash("Please select a valid gender.", "danger")
                return render_template("student_form.html", student=None, year=year)
            if Student.query.filter_by(admission_no=admission_no).first():
                flash("That admission number already exists. Open the existing student profile instead.", "warning")
                return render_template("student_form.html", student=None, year=year)
            if (len(admission_no) > 40 or len(full_name) > 160 or len(father_name) > 160
                    or len(class_name) > 80 or len(year) > 9 or len(mobile) > 24 or len(email) > 160):
                flash("One or more fields exceed the allowed length.", "danger")
                return render_template("student_form.html", student=None, year=year)
            structure = FeeStructure.query.filter_by(academic_year=year, class_name=class_name, gender=gender).first()
            try:
                fee = Decimal(structure.total_fee) if structure else parse_money(request.form.get("total_fee", "0"), "Total fee")
            except ValueError as exc:
                flash(str(exc), "danger")
                return render_template("student_form.html", student=None, year=year)
            student = Student(admission_no=admission_no, full_name=full_name, father_name=father_name, gender=gender, mobile=mobile, email=email)
            enrollment = Enrollment(academic_year=year, class_name=class_name, total_fee=fee, student=student)
            db.session.add(student)
            db.session.add(enrollment)
            db.session.commit()
            flash(f"{full_name} has been added to the student database.", "success")
            return redirect(url_for("student_detail", student_id=student.id))
        return render_template("student_form.html", student=None, year=request.args.get("year", current_academic_year()))

    @app.route("/students/<int:student_id>/edit", methods=["GET", "POST"])
    @login_required
    def student_edit(student_id):
        student = db.get_or_404(Student, student_id)
        if request.method == "POST":
            full_name = request.form.get("full_name", "").strip()
            gender = request.form.get("gender", "").strip()
            father_name = request.form.get("father_name", "").strip()
            mobile = request.form.get("mobile", "").strip()
            email = request.form.get("email", "").strip()
            if not full_name or gender not in GENDERS:
                flash("Student name and a valid gender are required.", "danger")
                return render_template("student_form.html", student=student, year=current_academic_year())
            if len(full_name) > 160 or len(father_name) > 160 or len(mobile) > 24 or len(email) > 160:
                flash("One or more fields exceed the allowed length.", "danger")
                return render_template("student_form.html", student=student, year=current_academic_year())
            if gender != student.gender and student.enrollments:
                flash("Gender cannot be changed after fee enrolments exist, because each enrolment has a historical gender-based fee rate.", "warning")
                return render_template("student_form.html", student=student, year=current_academic_year())
            student.full_name = full_name
            student.father_name = father_name
            student.gender = gender
            student.mobile = mobile
            student.email = email
            db.session.commit()
            flash("Student profile updated successfully.", "success")
            return redirect(url_for("student_detail", student_id=student.id))
        return render_template("student_form.html", student=student, year=current_academic_year())

    @app.route("/students/<int:student_id>/enroll", methods=["GET", "POST"])
    @login_required
    def student_enroll(student_id):
        student = db.get_or_404(Student, student_id)
        year = request.args.get("year", current_academic_year())
        if request.method == "POST":
            year = request.form.get("academic_year", "").strip()
            class_name = request.form.get("class_name", "").strip()
            if not year or not class_name:
                flash("Academic year and class are required.", "danger")
                return render_template("enrollment_form.html", student=student, year=year)
            if Enrollment.query.filter_by(student_id=student.id, academic_year=year).first():
                flash("This student already has an enrollment for that academic year.", "warning")
                return render_template("enrollment_form.html", student=student, year=year)
            structure = FeeStructure.query.filter_by(academic_year=year, class_name=class_name, gender=student.gender).first()
            try:
                fee = Decimal(structure.total_fee) if structure else parse_money(request.form.get("total_fee", "0"), "Total fee")
            except ValueError as exc:
                flash(str(exc), "danger")
                return render_template("enrollment_form.html", student=student, year=year)
            enrollment = Enrollment(student=student, academic_year=year, class_name=class_name, total_fee=fee)
            db.session.add(enrollment)
            db.session.commit()
            flash(f"Academic year {year} has been added to {student.full_name}'s fee history.", "success")
            return redirect(url_for("student_detail", student_id=student.id))
        return render_template("enrollment_form.html", student=student, year=year)

    @app.get("/students/<int:student_id>")
    @login_required
    def student_detail(student_id):
        student = (
            Student.query.options(
                selectinload(Student.enrollments).selectinload(Enrollment.payments)
            ).filter_by(id=student_id).first_or_404()
        )
        return render_template("student_detail.html", student=student)

    # ------------------------------ fee setup ------------------------------
    @app.route("/fees", methods=["GET", "POST"])
    @login_required
    def fees():
        if request.method == "POST":
            year = request.form.get("academic_year", current_academic_year()).strip()
            class_name = request.form.get("class_name", "").strip()
            if not year or not class_name:
                flash("Select an academic year and enter a class name.", "danger")
                return redirect(url_for("fees"))
            if len(year) > 9 or len(class_name) > 80:
                flash("Academic year or class name is too long.", "danger")
                return redirect(url_for("fees"))
            values = {
                "Boy": request.form.get("boy_fee", "").strip(),
                "Girl": request.form.get("girl_fee", "").strip(),
                "Other": request.form.get("other_fee", "").strip(),
            }
            updates = []
            try:
                for gender, raw in values.items():
                    if raw == "":
                        continue
                    amount = parse_money(raw, f"{gender} fee")
                    updates.append((gender, amount))
            except ValueError as exc:
                flash(str(exc), "danger")
                return redirect(url_for("fees"))
            if not updates:
                flash("Enter at least one gender-wise fee amount.", "warning")
                return redirect(url_for("fees"))
            matching_by_gender = {}
            for gender, amount in updates:
                matching = (
                    Enrollment.query.join(Enrollment.student)
                    .options(selectinload(Enrollment.payments))
                    .filter(Enrollment.academic_year == year, Enrollment.class_name == class_name, Student.gender == gender)
                    .all()
                )
                overpaid = [enrollment for enrollment in matching if enrollment.paid_amount > amount]
                if overpaid:
                    db.session.rollback()
                    flash(f"The {gender.lower()} fee cannot be set below a payment already received for {len(overpaid)} matching student(s). Review those payment records first.", "danger")
                    return redirect(url_for("fees", year=year))
                matching_by_gender[gender] = matching
            for gender, amount in updates:
                structure = FeeStructure.query.filter_by(academic_year=year, class_name=class_name, gender=gender).first()
                if structure:
                    structure.total_fee = amount
                    structure.updated_at = datetime.utcnow()
                    structure.updated_by = current_user.username
                else:
                    db.session.add(FeeStructure(academic_year=year, class_name=class_name, gender=gender, total_fee=amount, updated_by=current_user.username))
                # Snapshot the newly configured rate into all matching existing enrollments.
                for enrollment in matching_by_gender[gender]:
                    enrollment.total_fee = amount
            db.session.commit()
            flash(f"Fee rates saved for {class_name} ({year}) and applied to existing matching student records.", "success")
            return redirect(url_for("fees", year=year))

        year = request.args.get("year", current_academic_year()).strip()
        structures = FeeStructure.query.filter_by(academic_year=year).order_by(FeeStructure.class_name.asc(), FeeStructure.gender.asc()).all()
        grouped = {}
        for item in structures:
            grouped.setdefault(item.class_name, {})[item.gender] = item
        classes = sorted(set(grouped) | {e[0] for e in db.session.query(Enrollment.class_name).filter_by(academic_year=year).distinct().all()}, key=str.lower)
        return render_template("fees.html", year=year, grouped=grouped, classes=classes)

    # -------------------------------- dues ---------------------------------
    @app.get("/dues")
    @login_required
    def dues():
        year = request.args.get("year", current_academic_year()).strip()
        class_filter = request.args.get("class_name", "").strip()
        gender_filter = request.args.get("gender", "").strip()
        query_text = request.args.get("q", "").strip()
        query = (
            Enrollment.query.join(Enrollment.student)
            .options(joinedload(Enrollment.student), selectinload(Enrollment.payments))
            .filter(Enrollment.academic_year == year)
        )
        if class_filter:
            query = query.filter(Enrollment.class_name == class_filter)
        if gender_filter:
            query = query.filter(Student.gender == gender_filter)
        if query_text:
            like = f"%{query_text}%"
            query = query.filter(or_(Student.full_name.ilike(like), Student.admission_no.ilike(like), Student.mobile.ilike(like)))
        rows = [e for e in query.order_by(Enrollment.class_name.asc(), Student.full_name.asc()).all() if e.due_amount > 0]
        total_due = sum((e.due_amount for e in rows), Decimal("0.00"))
        class_names = sorted({e[0] for e in db.session.query(Enrollment.class_name).filter_by(academic_year=year).distinct().all()}, key=str.lower)
        return render_template("dues.html", rows=rows, year=year, class_filter=class_filter,
                               gender_filter=gender_filter, q=query_text, total_due=total_due,
                               class_names=class_names)

    @app.get("/dues/export.csv")
    @login_required
    def export_dues():
        year = request.args.get("year", current_academic_year()).strip()
        class_filter = request.args.get("class_name", "").strip()
        gender_filter = request.args.get("gender", "").strip()
        query_text = request.args.get("q", "").strip()
        query = Enrollment.query.join(Enrollment.student).options(joinedload(Enrollment.student), selectinload(Enrollment.payments)).filter(Enrollment.academic_year == year)
        if class_filter:
            query = query.filter(Enrollment.class_name == class_filter)
        if gender_filter:
            query = query.filter(Student.gender == gender_filter)
        if query_text:
            like = f"%{query_text}%"
            query = query.filter(or_(Student.full_name.ilike(like), Student.admission_no.ilike(like), Student.mobile.ilike(like)))
        rows = [e for e in query.order_by(Enrollment.class_name.asc(), Student.full_name.asc()).all() if e.due_amount > 0]
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["Admission No", "Student Name", "Father Name", "Gender", "Class", "Academic Year", "Total Fee", "Paid", "Due", "Mobile"])
        for e in rows:
            s = e.student
            writer.writerow([s.admission_no, s.full_name, s.father_name, s.gender, e.class_name, e.academic_year, e.total_fee, e.paid_amount, e.due_amount, s.mobile])
        response = make_response("\ufeff" + output.getvalue())
        response.headers["Content-Type"] = "text/csv; charset=utf-8"
        response.headers["Content-Disposition"] = f"attachment; filename=fee-dues-{year}.csv"
        return response

    # ------------------------------- payments ------------------------------
    @app.route("/payments", methods=["GET"])
    @login_required
    def payments():
        year = request.args.get("year", current_academic_year()).strip()
        query_text = request.args.get("q", "").strip()
        mode = request.args.get("mode", "").strip()
        query = (
            Payment.query.join(Payment.enrollment).join(Enrollment.student)
            .options(joinedload(Payment.enrollment).joinedload(Enrollment.student))
            .filter(Enrollment.academic_year == year)
        )
        if query_text:
            like = f"%{query_text}%"
            query = query.filter(or_(Student.full_name.ilike(like), Student.admission_no.ilike(like), Payment.receipt_no.ilike(like), Payment.transaction_ref.ilike(like)))
        if mode:
            query = query.filter(Payment.payment_mode == mode)
        rows = query.order_by(Payment.paid_on.desc(), Payment.id.desc()).limit(200).all()
        return render_template("payments.html", rows=rows, year=year, q=query_text, mode=mode)

    @app.post("/enrollments/<int:enrollment_id>/payments")
    @login_required
    def record_payment(enrollment_id):
        enrollment = db.get_or_404(Enrollment, enrollment_id)
        amount_raw = request.form.get("amount", "")
        paid_on_raw = request.form.get("paid_on", "").strip()
        mode = request.form.get("payment_mode", "Cash").strip()
        transaction_ref = request.form.get("transaction_ref", "").strip()
        notes = request.form.get("notes", "").strip()
        try:
            amount = parse_money(amount_raw, "Payment amount")
            paid_on = date.fromisoformat(paid_on_raw) if paid_on_raw else date.today()
        except (ValueError, TypeError) as exc:
            flash(str(exc) or "Enter a valid payment date.", "danger")
            return redirect(url_for("student_detail", student_id=enrollment.student_id))
        paid_before = db.session.query(func.coalesce(func.sum(Payment.amount), 0)).filter_by(enrollment_id=enrollment.id).scalar() or Decimal("0.00")
        due = max(Decimal("0.00"), Decimal(enrollment.total_fee or 0) - Decimal(paid_before))
        if amount <= 0:
            flash("Payment amount must be greater than zero.", "danger")
            return redirect(url_for("student_detail", student_id=enrollment.student_id))
        if amount > due:
            flash(f"Payment exceeds the current due of {format_inr(due)}. Please enter a smaller amount.", "danger")
            return redirect(url_for("student_detail", student_id=enrollment.student_id))
        if mode not in PAYMENT_MODES:
            flash("Select a valid payment mode.", "danger")
            return redirect(url_for("student_detail", student_id=enrollment.student_id))
        payment = Payment(
            enrollment=enrollment, amount=amount, paid_on=paid_on,
            payment_mode=mode, transaction_ref=transaction_ref[:100],
            receipt_no="PENDING", notes=notes[:500], recorded_by=current_user.username,
        )
        db.session.add(payment)
        db.session.flush()
        payment.receipt_no = f"BPGC/{paid_on.year}/{payment.id:06d}"
        db.session.commit()
        flash(f"Payment recorded. Receipt {payment.receipt_no} is ready.", "success")
        return redirect(url_for("receipt", payment_id=payment.id))

    @app.get("/receipts/<int:payment_id>")
    @login_required
    def receipt(payment_id):
        payment = (
            Payment.query.options(joinedload(Payment.enrollment).joinedload(Enrollment.student))
            .filter_by(id=payment_id).first_or_404()
        )
        return render_template("receipt.html", payment=payment)

    # ------------------------------- csv tools -----------------------------
    @app.get("/students/import/template.csv")
    @login_required
    def import_template():
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["admission_no", "full_name", "father_name", "gender", "mobile", "email", "class_name", "academic_year", "total_fee"])
        writer.writerow(["BPGC-2026-001", "Aarav Sharma", "Ramesh Sharma", "Boy", "9876543210", "", "B.A. First Year", current_academic_year(), "12000"])
        response = make_response("\ufeff" + output.getvalue())
        response.headers["Content-Type"] = "text/csv; charset=utf-8"
        response.headers["Content-Disposition"] = "attachment; filename=bpgc-student-import-template.csv"
        return response

    @app.route("/students/import", methods=["GET", "POST"])
    @login_required
    def import_students():
        if request.method == "POST":
            upload = request.files.get("file")
            if not upload or not upload.filename:
                flash("Choose a CSV file to upload.", "warning")
                return redirect(url_for("import_students"))
            if not upload.filename.lower().endswith(".csv"):
                flash("Only CSV files are supported.", "danger")
                return redirect(url_for("import_students"))
            try:
                text = upload.stream.read().decode("utf-8-sig")
                reader = csv.DictReader(io.StringIO(text))
                required = {"admission_no", "full_name", "gender", "class_name", "academic_year"}
                if not reader.fieldnames or not required.issubset({h.strip() for h in reader.fieldnames if h}):
                    flash("CSV is missing required columns. Download the template and use its headers.", "danger")
                    return redirect(url_for("import_students"))
                added_students = 0
                added_enrollments = 0
                skipped = 0
                errors = []
                for line_number, row in enumerate(reader, start=2):
                    try:
                        admission_no = (row.get("admission_no") or "").strip()
                        full_name = (row.get("full_name") or "").strip()
                        gender = (row.get("gender") or "").strip().title()
                        class_name = (row.get("class_name") or "").strip()
                        year = (row.get("academic_year") or current_academic_year()).strip()
                        if not all([admission_no, full_name, gender, class_name, year]):
                            raise ValueError("required value is blank")
                        if gender not in GENDERS:
                            raise ValueError("gender must be Boy, Girl or Other")
                        father_name = (row.get("father_name") or "").strip()
                        mobile = (row.get("mobile") or "").strip()
                        email = (row.get("email") or "").strip()
                        if (len(admission_no) > 40 or len(full_name) > 160 or len(father_name) > 160
                                or len(class_name) > 80 or len(year) > 9 or len(mobile) > 24 or len(email) > 160):
                            raise ValueError("one or more values exceed the allowed length")
                        student = Student.query.filter_by(admission_no=admission_no).first()
                        if student and Enrollment.query.filter_by(student_id=student.id, academic_year=year).first():
                            skipped += 1
                            continue
                        structure = FeeStructure.query.filter_by(academic_year=year, class_name=class_name, gender=gender).first()
                        raw_fee = (row.get("total_fee") or "0").strip()
                        fee = Decimal(structure.total_fee) if structure else parse_money(raw_fee, "Total fee")
                        if not student:
                            student = Student(
                                admission_no=admission_no, full_name=full_name,
                                father_name=father_name,
                                gender=gender, mobile=mobile, email=email,
                            )
                            db.session.add(student)
                            db.session.flush()
                            added_students += 1
                        else:
                            # Existing identity data remains authoritative; CSV can only add a new year.
                            if student.gender != gender:
                                raise ValueError("gender does not match the existing student profile")
                        db.session.add(Enrollment(student=student, academic_year=year, class_name=class_name, total_fee=fee))
                        added_enrollments += 1
                    except Exception as exc:
                        errors.append(f"Row {line_number}: {str(exc)}")
                db.session.commit()
                flash(f"Import complete: {added_students} new students, {added_enrollments} enrollments added, {skipped} duplicate enrollments skipped.", "success")
                if errors:
                    for error in errors[:8]:
                        flash(error, "warning")
                    if len(errors) > 8:
                        flash(f"{len(errors) - 8} more rows had errors and were skipped.", "warning")
                return redirect(url_for("students"))
            except UnicodeDecodeError:
                db.session.rollback()
                flash("The file must be UTF-8 encoded. Save the spreadsheet as CSV UTF-8 and try again.", "danger")
                return redirect(url_for("import_students"))
            except Exception:
                db.session.rollback()
                app.logger.exception("Student CSV import failed")
                flash("The CSV could not be imported. Check the file format and try again.", "danger")
                return redirect(url_for("import_students"))
        return render_template("import_students.html")

    # -------------------------------- admin --------------------------------
    @app.route("/settings", methods=["GET", "POST"])
    @login_required
    def settings():
        if request.method == "POST":
            current_password = request.form.get("current_password", "")
            new_password = request.form.get("new_password", "")
            confirm_password = request.form.get("confirm_password", "")
            if not current_user.check_password(current_password):
                flash("Current password is incorrect.", "danger")
            elif len(new_password) < 12:
                flash("Use a new password with at least 12 characters.", "danger")
            elif new_password != confirm_password:
                flash("New password and confirmation do not match.", "danger")
            else:
                current_user.set_password(new_password)
                db.session.commit()
                flash("Password changed successfully. Use the new password next time you sign in.", "success")
                return redirect(url_for("settings"))
        return render_template("settings.html")

    @app.get("/health")
    def health():
        return {"status": "ok", "service": "BPGC Fee Portal"}

    @app.errorhandler(413)
    def file_too_large(_error):
        flash("The selected file is larger than the 5 MB upload limit.", "danger")
        return redirect(url_for("import_students"))

    return app


def _ensure_initial_admin(app):
    if User.query.first():
        return
    username = os.environ.get("ADMIN_USERNAME", "admin").strip() or "admin"
    password = os.environ.get("ADMIN_PASSWORD")
    generated = not password
    password = password or secrets.token_urlsafe(18)
    user = User(username=username)
    user.set_password(password)
    db.session.add(user)
    db.session.commit()
    if generated:
        print("\n" + "=" * 68)
        print("BPGC FEE PORTAL — FIRST-RUN ADMIN CREDENTIALS")
        print(f"Username: {username}")
        print(f"Password: {password}")
        print("Copy this password now, sign in, then change it in Settings.")
        print("=" * 68 + "\n")
    else:
        print(f"BPGC Fee Portal: initial admin '{username}' created from ADMIN_PASSWORD.")


app = create_app()

if __name__ == "__main__":
    debug = os.environ.get("FLASK_DEBUG", "0") == "1"
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=debug)

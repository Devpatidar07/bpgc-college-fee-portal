# BPGC College Fee Portal

A responsive, database-backed fee-management dashboard built for **Bherulal Patidar Govt. P. G. College, Mhow**.

The portal focuses on the college office workflow: student master data, class-wise enrolment, one-time boys/girls fee configuration, due tracking, payment recording, printable receipts and a year-wise fee ledger on every student profile.

## Included modules

| Module | What it does |
|---|---|
| Overview dashboard | Total enrolled students, total fee demand, collected amount, outstanding dues, collection trend, class-wise progress, recent receipts and students with the highest dues. |
| Student directory | Add and edit student bio, search by name/admission number/mobile, filter by class, gender and payment status. |
| CSV bulk import | Import complete class lists and multiple classes from Excel/Google Sheets CSV exports. A downloadable template is included. |
| Fee structure | Configure one total fee for boys and another for girls by class and academic year. A single save applies the rates to every matching existing enrolment and becomes the default for future enrolments. |
| Fee dues | Search the students with outstanding fees, filter by class and gender, see the entire filtered class list and export dues to CSV. |
| Payments & receipts | Record partial or full payments by Cash, UPI, Bank Transfer, Cheque or Online; capture date and transaction reference; generate a unique receipt number and print/save a receipt as PDF. |
| Student 360 profile | Personal details, lifetime totals, each academic year's fee, paid amount, balance due and the complete payment/receipt timeline. Add a new academic year without overwriting earlier history. |
| Account settings | Change the administrator password. Passwords are stored as secure hashes. |

## Technology

- Python 3.10+
- Flask 3.1
- SQLAlchemy / Flask-SQLAlchemy
- SQLite by default for simple local setup
- PostgreSQL supported for a multi-user hosted deployment
- Responsive HTML, custom CSS and lightweight vanilla JavaScript (no front-end build step)

## Run locally on macOS

1. Extract the ZIP and open Terminal in the `college-fee-portal` folder.
2. Run:

   ```bash
   chmod +x run.sh
   ./run.sh
   ```

3. The script creates a Python virtual environment, installs dependencies, creates a private `.env` file and starts the application.
4. Open **http://127.0.0.1:5000** in your browser.
5. On first startup, the terminal prints a one-time generated administrator username and password. Copy the password, sign in and change it under **Settings**. The generated password is not stored in a plaintext file.

The database is created automatically at `instance/fee_portal.db`. It remains on disk between restarts. The `.env` file, database and virtual environment are excluded from the ZIP/repository by `.gitignore`.

### Set your own administrator credentials before first launch (optional)

Open `.env` after the first `./run.sh` setup, or create it from `.env.example`, then set:

```env
SECRET_KEY=a-long-random-secret-value
ADMIN_USERNAME=collegeadmin
ADMIN_PASSWORD=a-strong-password-with-at-least-12-characters
```

Restart the app. Initial admin settings are used only when the database has no user yet. To reset/create an administrator later, run:

```bash
source .venv/bin/activate
python manage.py
```

`manage.py` prompts for a new password without echoing it.

## First-time college setup

Recommended order:

1. Sign in and change the generated administrator password.
2. Open **Fee structure**. For each academic year and class/course, enter the boys' and girls' fee amounts (and Other, when applicable) together, then click **Apply fee rates**.
3. Open **Students → Bulk import** and download the CSV template. Add the complete student list in Excel or Google Sheets. Use the exact column headers and values `Boy`, `Girl` or `Other` in the gender column. Save/export as **CSV UTF-8** and upload it.
4. The system creates each student and their academic-year enrolment. Where a class/gender fee rate is already configured, that master rate is applied automatically.
5. Check **Fee dues** and open any student's profile to verify the total fee, paid amount and due amount.
6. As fees are received, use the student's profile to record a full or partial payment. Print the generated receipt or save it as PDF.

### CSV template columns

Required: `admission_no`, `full_name`, `gender`, `class_name`, `academic_year`.

Optional: `father_name`, `mobile`, `email`, `total_fee`.

`admission_no` must be unique. The same student can appear in a later academic year to create another enrolment, but a duplicate admission-number + academic-year record is skipped. If a fee structure is present for the year, class and gender, its amount takes precedence over `total_fee` in the CSV.

## Fee calculation and historical records

- Each student has one permanent student record identified by admission number.
- Each academic year has a separate enrolment with its own class/course and total-fee snapshot.
- Fee structures are keyed by **academic year + class + gender**.
- Saving a boys'/girls' rate updates all existing enrolments that match that exact academic year, class and gender. Future enrolments use the saved rate.
- Payments are attached to a specific academic-year enrolment, not just to the student. This preserves the timeline from admission onwards.
- Due is `max(total fee − payments recorded for that enrolment, 0)`. The portal prevents a new payment from exceeding the current due.
- Changing a rate in one academic year does not change the student's fee history in other academic years.

## Deploy a demo on Vercel

See [`VERCEL_DEPLOYMENT.md`](VERCEL_DEPLOYMENT.md) for the GitHub-to-Vercel walkthrough. This project is detected as a Flask/Python app from its root-level `app.py` and `requirements.txt`; use a hosted PostgreSQL database for Vercel rather than the local SQLite file.

## Online deployment

For actual college-office use across several computers, deploy the app behind HTTPS and use a managed PostgreSQL database rather than a local SQLite file. The included `Procfile` is compatible with platforms that build from Python dependencies and provide a persistent environment-variable configuration.

Set these environment variables in the hosting provider:

```env
SECRET_KEY=<long-random-secret>
ADMIN_USERNAME=<college-admin-username>
ADMIN_PASSWORD=<strong-initial-password>
DATABASE_URL=postgresql+psycopg://<user>:<password>@<host>:5432/<database>
COOKIE_SECURE=1
PORT=5000
```

The `psycopg` PostgreSQL driver is included in `requirements.txt`. Make sure the hosted PostgreSQL database is provisioned and reachable before starting the service. The database tables are created on first application startup. For production, use a managed database with automated backups and restrict access to the admin URL.

If you deploy on a platform that needs an explicit start command, use:

```bash
gunicorn --preload --workers 2 --threads 4 --timeout 60 --bind 0.0.0.0:$PORT app:app
```

Do not run multiple application workers against a database file stored on an ephemeral container filesystem. Use PostgreSQL for a hosted multi-user setup.

## Run the automated workflow tests

After installing dependencies, run:

```bash
source .venv/bin/activate
python -m unittest discover -s tests -v
```

The tests cover sign-in protection, fee-rate updates, payment/receipt creation and CSV enrolment.

## Backups

For a local SQLite deployment, stop the app and copy `instance/fee_portal.db` to a secure backup location. For a hosted deployment, enable automated PostgreSQL backups and test restoration periodically. Treat database backups as confidential student financial records.

## Security and operational notes

- Login required for student and fee data; only the administrator account is created by default.
- Passwords are hashed using Werkzeug's password hashing support.
- State-changing forms use CSRF protection.
- Secure, HTTP-only and same-site session-cookie settings are enabled; enable `COOKIE_SECURE=1` when HTTPS is active.
- Upload size is limited to 5 MB and only CSV imports are accepted.
- Student names, guardian details, contact information, admission numbers and financial transactions are sensitive college records. Use HTTPS, least-privilege staff access, regular backups and the college's approved data-retention policy before entering live student information.

### Scope of this release

This is an administrator-operated fee ledger and collection dashboard. It does **not** connect to a bank/payment gateway, auto-verify UPI payments, send SMS/WhatsApp notifications, provide separate student/parent logins, or manage multiple staff permission levels. Payments are recorded by an authorised office administrator after the college verifies receipt through its normal process. These integrations can be added as a later phase after the college confirms its payment provider and staff workflow.

## Project structure

```text
college-fee-portal/
├── app.py                  # Flask application and routes
├── extensions.py           # Database, login and CSRF extensions
├── models.py               # Student, enrolment, fee structure and payment models
├── utils.py                # Academic-year, INR and validation helpers
├── manage.py               # Administrator password reset/setup helper
├── requirements.txt
├── .env.example
├── Procfile
├── run.sh
├── instance/               # SQLite database is created here (not included)
├── templates/              # Responsive dashboard and module screens
├── static/css/app.css      # Design system, animation and responsive styling
├── static/js/app.js        # Charts, navigation and page interactions
└── tests/                  # Automated workflow tests
```

# Deploy BPGC Fee Portal to Vercel (GitHub)

This project can be deployed as a Flask/Python application on Vercel. It already has the required Vercel-detectable layout:

- `app.py` is at the project root and exports a Flask instance named `app`.
- `requirements.txt` lists Flask and the PostgreSQL driver.
- `templates/` and `static/` contain the UI assets.
- `.python-version` pins Python 3.12.

**No `vercel.json`, `api/index.py`, Node.js setup, or Gunicorn start command is required for the current Vercel Flask runtime.** Vercel loads the WSGI application directly.

## 1. Prepare the project folder

Extract the ZIP. Open Terminal in the inner `college-fee-portal` folder — the folder that directly contains `app.py`, `requirements.txt`, `templates/` and `static/`.

Do not upload the outer wrapper folder as the app root. The GitHub repository's top level should look like this:

```text
bpgc-college-fee-portal/
├── app.py
├── requirements.txt
├── .python-version
├── models.py
├── extensions.py
├── templates/
├── static/
└── ...
```

## 2. Create a GitHub repository and push

First create an **empty** repository on GitHub, for example `bpgc-college-fee-portal`. Do not add a README, license or `.gitignore` on GitHub because this project already has them.

In Terminal, from the project folder, run the following commands. Replace `YOUR-GITHUB-USERNAME` with your GitHub username:

```bash
git init
git add .
git status --short
git commit -m "Initial commit - BPGC College Fee Portal"
git branch -M main
git remote add origin https://github.com/YOUR-GITHUB-USERNAME/bpgc-college-fee-portal.git
git push -u origin main
```

Before `git commit`, check `git status`. Do **not** commit `.env`, `.venv/`, `instance/fee_portal.db`, student CSV files, database backups, or real student data. The included `.gitignore` excludes the normal local environment and database files. Never put passwords or database connection strings in source code.

If `remote origin already exists` appears, inspect it with `git remote -v` rather than adding a second origin. If Git asks you to authenticate, complete GitHub's browser/device sign-in or use a GitHub-supported credential method; do not paste a password into the repository.

## 3. Create a hosted PostgreSQL database

Vercel serverless functions do not provide durable local SQLite storage. Create a PostgreSQL database using a provider such as **Neon** from the Vercel Marketplace or another managed PostgreSQL provider.

Copy the provider's PostgreSQL connection string. Prefer its pooled connection string for a serverless application when the provider offers one. Keep the password private.

The application accepts a normal `postgresql://...` URL and converts it to the `postgresql+psycopg://...` SQLAlchemy driver format. Do not use the local SQLite path for a hosted demo.

## 4. Import the GitHub repository into Vercel

1. Sign in to Vercel.
2. Choose **Add New → Project**.
3. Import `bpgc-college-fee-portal` from GitHub and authorise repository access if prompted.
4. Set **Root Directory** to `.` (the repository root; the folder containing `app.py`).
5. Let Vercel detect the Python/Flask application. Do not select Next.js.
6. Leave Build Command and Output Directory at their defaults/blank unless Vercel explicitly asks for a value.
7. Add the environment variables listed in the next section before deploying.
8. Deploy.

## 5. Set Vercel environment variables

In **Vercel → Project → Settings → Environment Variables**, add the following for **Production** and **Preview** as appropriate:

| Name | Value |
|---|---|
| `DATABASE_URL` | Your hosted PostgreSQL connection string |
| `SECRET_KEY` | A long, random, private secret (at least 32 random bytes) |
| `ADMIN_USERNAME` | A demo administrator username, e.g. `collegeadmin` |
| `ADMIN_PASSWORD` | A unique strong password, at least 12 characters |
| `COOKIE_SECURE` | `1` |

`FLASK_DEBUG` should remain unset or `0`. `PORT` is not required on Vercel. Do not use the local `.env` file in place of Vercel's Environment Variables settings.

Generate a suitable `SECRET_KEY` locally in Terminal with:

```bash
python3 -c "import secrets; print(secrets.token_urlsafe(48))"
```

Use the generated value only in Vercel's Environment Variables screen. Do not commit it to GitHub or share it in screenshots/messages.

If the database provider supplies the URL under another variable name, copy its value into a Vercel environment variable named exactly `DATABASE_URL` (or adjust the application configuration deliberately).

## 6. Verify the deployment

When deployment completes, open the Vercel URL. Check:

- `/health` returns a small JSON response with `status: ok`.
- `/login` loads.
- Login succeeds using the `ADMIN_USERNAME` and `ADMIN_PASSWORD` values configured for that deployment.
- The dashboard opens and you can add a **dummy demo student**.
- A test payment, receipt, due amount and student history behave as expected.

The app creates its tables and creates the initial administrator when the database is first empty. Initial admin environment variables are only used when no user exists yet. Changing `ADMIN_PASSWORD` later does not automatically reset an existing user's password; change it through the app's Settings page.

## Demo safety checklist

- Use only fictional/demo student names, admission numbers, phone numbers and fee records on a client-facing preview.
- Do not import real student records or financial information into a public demo deployment.
- Use a strong unique demo password and change it before sharing access.
- Give the client the login through a separate private channel, not in a public repository or README.
- A demo deployment is not a substitute for production readiness, access roles, verified payment-gateway integration, backup/restore testing or a college security review.

## Updating the deployed app

After editing locally:

```bash
git add .
git commit -m "Describe the update"
git push
```

Vercel automatically creates a new deployment from the connected GitHub branch. By default, pushes to `main` update Production; other branches generally create Preview deployments.

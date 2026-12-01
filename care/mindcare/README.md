# MindCare Clinic Portal

## Local setup (Windows PowerShell)

From this directory:

```powershell
..\mind\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python manage.py migrate
python manage.py createsuperuser
python manage.py runserver
```

Open `http://127.0.0.1:8000/`. Clients can register from the homepage. Sign-in accepts a username or the account email. Superusers are sent to the administration dashboard; clients are sent to their home dashboard. The login form's **Remember me** option controls whether the session persists after the browser closes.

Clients and staff can enable authenticator-app two-factor authentication in **Settings**. Setup is completed only after a current six-digit code verifies. Once enabled, the second-factor gate also applies to Django admin and API pages. Keep the displayed setup key private. Staff accounts are created from **Clients and staff** by enabling **Staff status**; staff can access only conversations in which they participate.

New client accounts are created only after the registrant enters a six-digit code sent to their email. The code expires exactly three minutes after it is sent, allows five attempts, and can be resent after a 60-second cooldown (at most three resends). Each new code replaces the previous one. Codes are stored only as salted hashes. In local development, the console email backend prints the code in the runserver terminal. Configure Brevo as described below to deliver codes to real inboxes. Entering the code verifies access to that mailbox; an email-format check by itself cannot establish that an inbox exists.

Transactional email (sign-up codes and password-reset codes) is sent through **Brevo**. Use one of these two options. Keep both secrets in environment variables or your host's secret store, never in source control:

- **Brevo HTTPS API (recommended):** create an API key in Brevo under **SMTP & API → API keys**.
- **Brevo SMTP relay:** use the SMTP login and SMTP key shown in Brevo under **SMTP & API → SMTP**.

DEFAULT_FROM_EMAIL must be a sender address you have verified in Brevo. A Gmail address can receive codes, but it is not used as the sending server.

```powershell
$env:BREVO_API_KEY = 'your-brevo-api-key'
$env:DEFAULT_FROM_EMAIL = 'MindCare Haven <verified-sender@your-domain.example>'
# Or, instead of BREVO_API_KEY, the Brevo SMTP relay:
# $env:EMAIL_HOST_USER = 'your-brevo-login@example.com'
# $env:EMAIL_HOST_PASSWORD = 'your-brevo-smtp-key'
# $env:EMAIL_HOST = 'smtp-relay.brevo.com'   # default
# $env:EMAIL_PORT = '587'                    # default
```

EMAIL_TIMEOUT (default 15 seconds) bounds how long a send may wait. A code is reported as sent only when Brevo or the SMTP server accepts the message. Acceptance does not guarantee inbox delivery, so the verification pages tell users to check their spam folder. Delivery failures are logged without the code or the recipient address.

Uploaded logos are stored under `media/clinic/branding/` during development. Configure durable private media storage and backups before deploying.

## Languages

The interface is available in **English** and **Kinyarwanda**. Use the language selector in the header, or on the sign-in and sign-up pages. The choice is stored in a cookie named `mindcare_language`, so it stays selected as the user moves between pages. Only translated languages are offered.

Translations live in `locale/rw/LC_MESSAGES/django.po`. After editing them, compile the catalogue (this needs GNU gettext `msgfmt` on the PATH):

```powershell
python manage.py makemessages -l rw --no-obsolete -e html,py,txt
python manage.py compilemessages -l rw
```

The Kinyarwanda text is a first pass and should be reviewed by a fluent speaker before clinical use. It covers the header and menu, sign-in, sign-up, password recovery, and both verification pages. Admin screens, client dashboards, homepage content, and form error messages still show English.

## Administration

The admin portal provides client/staff account management, appointment status updates, private assessment review, dynamic form creation and response review, audience-targeted announcements, client messaging, resource publishing, staff-directory management, assignments, and website branding. The built-in system console is available at `/clinic-console/`. Clients can update/remove their profile photos, export their data, and permanently delete their account after password confirmation; related client records are deleted with the account. Resources support article, guide, and tool categories with optional cover images. Assignment documents use private storage and owner-checked downloads.

Administrators can configure personalized welcome announcements in **Website settings**. Add `{name}` to the message, choose a spoken language and preferred voice gender, set a repeat interval, and preview before saving. The browser selects the closest installed voice for that language and gender; if gender cannot be identified, it uses a same-language voice with a subtle pitch adjustment. Voice availability and autoplay behavior depend on each user’s browser and operating system, and some browsers require an initial interaction before playing speech.

The `/forms/` route opens the form-management page for a superuser and the client form list for a client; `/admin/forms/` is the explicit administrator URL. The builder allows individual or multiple client recipients, or all clients by leaving recipients unselected. Save a draft, use **Preview**, then **Publish / share**. Submitted answers are stored against the signed-in client, visible to superusers in **Review responses**, and clients can view only their own submission. Published forms are also listed on the client's dashboard. Published forms with no selected clients are available to all clients; selecting clients restricts access to those accounts. Once responses exist, their question definitions cannot be changed, preserving the meaning of stored answers.

Announcements, resources, forms, and assignments each have administrator-controlled publish/unpublish actions. Recipients are stored in the existing database relations; assignments shared with all active clients are saved as individual client-owned assignment records. Clients see only announcements, resources, forms, and assignments intended for their account or for all clients.

Form fields are entered one per line using:

```text
Question label|type|required
Optional notes|textarea|optional
Mood|select|required|Calm,Anxious,Low
```

Supported types are `text`, `textarea`, `email`, `number`, `date`, `select`, `radio`, `multiselect`, `checkbox`, `yesno`, and `rating`. Choice values for dropdown and choice questions are separated by commas.

Password recovery emails a six-digit OTP to the account's registered email address. It expires exactly three minutes after it is issued, allows five attempts, and is replaced whenever a new code is issued. An account may be issued at most five codes per hour, and resends wait 60 seconds. The verification page looks the same whether or not an account exists. The reset flow also uses a session-bound verification step and Django's configured password validators. In development, the console backend prints the OTP to the runserver terminal; set the Brevo variables above to deliver email. Do not store Brevo keys or SMTP passwords in source control.

## Workflow smoke tests

After `python manage.py migrate` and `python manage.py runserver`, verify these flows with a superuser and separate client accounts:

1. Open `/forms/` as a superuser, create a form with at least one required question, select one client (or leave the recipient list empty to target all), save, preview, and publish.
2. Sign in as the selected client and submit the form. Confirm that it appears under **My forms** and on the client dashboard; verify a different client cannot open the private form or response.
3. Return as superuser and open **Review responses** to check the saved answers. Unpublish, republish, edit, and delete a test form.
4. Create and publish an announcement, resource, and assignment for a test client; verify the client dashboard shows them and a different client does not. For a second assignment, choose all active clients and confirm each client receives an individual assignment.
5. Use **Forgot Password?**, inspect the OTP from the configured email backend, verify it, set a new password, and sign in. Also verify expired and incorrect codes are rejected.
6. Upload or retain the clinic logo in **Website settings**, then refresh the landing, login, registration, admin, and client pages to check the circular logo rendering.

## Checks

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
python manage.py test Clinic
```

## Deployment and sensitive data

The development defaults are not a production security certification. Set `DJANGO_SECRET_KEY` to a unique secret, set `DJANGO_DEBUG=false`, and set `DJANGO_ALLOWED_HOSTS` to the deployed hostnames. Production mode requires HTTPS and sends HSTS for `DJANGO_HSTS_SECONDS` seconds (default 3600). Raise it to 31536000 only after HTTPS is confirmed on every hostname. Use a production database, private and durable media storage, encrypted backups, monitored email delivery, access logging, data-retention procedures, and a security/privacy review before storing real clinical information. Protect the database because it includes TOTP seeds and sensitive client records. Do not expose uploaded media or database backups publicly. The development SQLite database is not encrypted at rest. Google/Facebook sign-in is not configured; the login page intentionally does not show inactive social-login buttons.

## Hosting

The same code runs locally, on PythonAnywhere and on Render. The database is chosen by the `DATABASE_URL` environment variable:

- **No `DATABASE_URL`** → SQLite file `db.sqlite3` (local development and PythonAnywhere).
- **`DATABASE_URL` set** → that database (Render PostgreSQL). Render's disk is wiped on every deploy, so SQLite cannot be used there.

### Render (PostgreSQL)

`render.yaml` is a Blueprint that creates a free PostgreSQL database (`mindcare-db`) and the `mindcare` web service, and links them via `DATABASE_URL`. In Render: **New → Blueprint →** pick this repository → **Apply**. `build.sh` installs requirements, runs `collectstatic` and `migrate`. To create the first admin automatically, add `DJANGO_SUPERUSER_USERNAME`, `DJANGO_SUPERUSER_EMAIL` and `DJANGO_SUPERUSER_PASSWORD` in the service's Environment tab and redeploy (or run `python manage.py createsuperuser` from the Render Shell). Uploaded files on Render are lost on redeploy; use external storage for uploads in production.

### PythonAnywhere (SQLite)

In a Bash console with the `mindcare-venv` virtualenv:

```bash
cd ~/mindcare/care/mindcare
git pull            # or upload the changed files
pip install -r requirements.txt
python manage.py migrate
python manage.py collectstatic --noinput
```

Web tab static mappings: `/static/` → `/home/mindcare250/mindcare/care/mindcare/staticfiles`, `/media/` → `/home/mindcare250/mindcare/care/mindcare/media`. Then click **Reload**.

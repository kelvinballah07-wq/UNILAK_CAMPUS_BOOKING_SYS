# Campus Booking: Online Booking and Usage Tracking System for University Libraries and Laboratories

A web application for UNILAK's library and laboratories. Students book rooms, computers and
equipment on a calendar that cannot be double-booked. Library and laboratory staff approve requests
and send feedback, check equipment in and out by QR code, track maintenance and read usage analytics.

Built by Kelvin B. Ballah for a third-year Software Engineering dissertation at UNILAK, Kigali.
The design is described in Chapter 4 of the dissertation.

**Stack:** React 18 (Vite) · Flask 3 REST API · MySQL (SQLite for quick local runs) · JWT sign-in

---

## Contents

1. [Who uses it](#who-uses-it)
2. [Features](#features)
3. [Business rules](#business-rules)
4. [How double-booking is prevented](#how-double-booking-is-prevented)
5. [Run it on your computer (Windows and XAMPP)](#run-it-on-your-computer-windows-and-xampp)
6. [Demo accounts and a quick tour](#demo-accounts-and-a-quick-tour)
7. [Updating to a new version](#updating-to-a-new-version)
8. [Troubleshooting](#troubleshooting)
9. [Tests](#tests)
10. [Scheduled checks](#scheduled-checks)
11. [Deploying](#deploying)
12. [Project structure](#project-structure)
13. [API endpoints](#api-endpoints)

---

## Who uses it

| Role | What they do |
| --- | --- |
| **Student** | Browses resources, books free slots on a calendar, collects and returns equipment, sees their bookings, staff feedback, notifications and reliability score. Only students make bookings. |
| **Library staff** | Handle **library** resources only: approve or reject library requests with feedback, run the library desk (QR check-out and check-in), manage library resources and their maintenance. |
| **Laboratory staff** | The same, for **laboratory** resources only. |
| **Administrator** | Sees and does everything staff can, in both areas, and manages users: roles, staff departments, student registration numbers, suspensions and unsuitable photos. |

Each staff account has a **department** (Library or Laboratory) that the administrator sets on the
Users page. Staff without a department handle both areas until one is set.

---

## Features

### Booking

- **Calendar view** (day, week and month) for every resource, built with FullCalendar. Students see
  their own bookings in blue; other people's bookings show only as "Taken".
- **Students choose how long they need it.** Clicking a free time on the calendar (or the
  **Book this item** button) opens a booking form. The student picks a start date and time, then enters
  **how long**: a number of **hours**, or for equipment in both the library and the laboratory, a number
  of **days**. Quick picks (1, 2, 3 days…) fill it in. The form shows the return time and checks the
  calendar as they type ("Available for all 3 days" or "Already booked …"), so clashes are caught before
  sending. Rooms and computers are booked by the hour.
- **Longest booking per resource:** staff set it in hours or days in Manage resources: up to 24 hours
  for rooms and computers, and up to 14 days for equipment.
- **Double-booking prevention** that holds even when two students press Book at the same moment
  (see [below](#how-double-booking-is-prevented)).
- **Booking rules:** a booking can start at most 14 days ahead, cannot be longer than the resource's
  longest booking, and cannot be made while suspended or while an item is flagged for maintenance.
- A printable **booking slip** with an animated "Booked" or "Requested" stamp after each booking.
- **My bookings:** upcoming bookings (cancel or open the calendar), history, staff feedback next to each
  decided request, and the reliability score with its history.

### Opening hours and closed days

- Each desk has **weekly opening hours** (defaults: library Mon–Fri 07:00–22:00, Sat 08:00–18:00,
  closed Sun; laboratory Mon–Fri 08:00–18:00, closed at weekends). Staff change them under
  **Manage resources → Opening hours**, each desk for its own area.
- **Bookings must start and end while the desk is open**, so students can collect and return items. A
  loan of several days may run through closed days (a Friday-to-Monday loan is fine) but must start and
  end on open days. The calendar greys out closed hours and won't let students drag across them.
- **Closed days** (public holidays, exam weeks, staff training) are added with a reason. Bookings that
  start or end on those days are cancelled, and the students are told. Closed days show on the calendar
  as shaded blocks.
- Utilization in Analytics is measured against these real opening hours.

### Waiting list

- When the time a student wants is taken, the booking form offers **Notify me if it becomes free**.
- If that time frees up (a booking is cancelled, rejected, expires or isn't collected, or an item comes
  back early), the waiting students get a notification and an email with a link to book it. The first
  to book gets it, and booking it closes their waiting-list entry.
- Students see and leave their waiting-list entries on My bookings (at most 5 at a time). Entries
  expire when the time starts.
- Analytics counts **waiting-list requests** per resource: evidence of unmet demand.

### Approval workflow with feedback

- Resources can be set to **need staff approval**. Requests for them wait as *pending*, and the slot
  stays blocked meanwhile.
- **Each request goes only to its own desk.** A library request notifies the library staff and appears
  in their Approvals queue. A laboratory request does the same for laboratory staff. Neither desk can
  see, approve, reject or cancel the other's bookings. Administrators see both.
- Staff write **feedback** with the decision, up to 500 characters, with ready-made sentences suited to
  the library or laboratory. The student receives it as a message from that staff member, with their
  name and photo, in the notification bell, on the Notifications page and on My bookings.
- Rejecting **without** feedback asks the staff member to confirm first, so students are rarely left
  without a reason.
- Requests nobody approves before their start time expire automatically, and the student is told.

### Service desk and QR codes

- Every equipment item has a **QR code**. Staff print it from Manage resources.
- At the desk, staff **scan** with the laptop or phone camera, or type the code. The first scan checks
  the item out to the student whose booking is due (from 15 minutes before the start). The next scan
  checks it back in.
- After a scan, the desk shows the **student's profile photo**, so staff can check that the right
  person is collecting.
- **Condition check at return:** when an item comes back, staff record **Good condition**, **Damaged**
  or **Missing parts**, with a note for the last two. A damaged item is taken out of service for repair
  at once (its maintenance record says why), the student sees the note, and a damaged return earns no
  on-time bonus.
- The desk lists items currently out, with overdue items highlighted, and today's collections. Each desk
  sees and scans only its own area's items. Scanning another area's item says which desk it belongs to.

### Usage analytics (staff and administrators)

- Totals for 7, 30 or 90 days: bookings, on-time return rate, average lateness, no-shows, items out,
  items flagged, downtime and suspended students. The numbers count up when the page opens.
- Charts: bookings by hour of day, bookings by status, and the most used resources by **utilization**
  (booked hours ÷ opening hours). A table view of every resource is available under the charts.
- **Click any bar to see who is behind it.** Clicking the 06:00 bar, for example, opens a pop-up listing
  every booking that started between 06:00 and 06:59 in the chosen period. Each row shows the student
  (photo, name and registration number), the equipment or resource, the date and time, the length and the
  status, with totals per item at the top. The status and most-used-resources bars, and the resource
  names in the table, open the same pop-up.
- **Export:** **Export report** downloads a **bookings CSV** (one row per booking, with collection,
  return, lateness and condition) or a **resource summary CSV** (bookings, hours, utilization, no-shows,
  late and damaged returns, waiting-list requests), both ready for Excel. It can also **print the page
  or save it as a PDF** as a titled report.
- **Each desk sees its own area.** Library staff see library figures only and laboratory staff
  laboratory figures only. Administrators see both.

### Maintenance auto-flag with downtime tracking

- An item is **flagged automatically** after **X uses** since its last service, or after **Y days**,
  whichever comes first. X and Y are set per resource.
- A flagged item cannot be booked or checked out. Its future bookings are cancelled and the students
  told. Staff of that area are notified.
- Staff can also flag an item by hand, and clear the flag with notes once it has been serviced.
- The **maintenance history** records every flag, its reason, who cleared it and the downtime.

### Overdue alerts and reliability score

- Every student starts at **100 points**. Returning on time adds 2 (up to 100). A late return costs 10,
  plus 5 for each extra full day. Not collecting equipment (a **no-show**) costs 5.
- Below 50 points, booking is **suspended for 7 days**. Afterwards the score is restored to 60. An
  administrator can lift a suspension early.
- When equipment becomes overdue, the student is warned (with the penalty they will receive) and the
  staff of that area are alerted.
- **Every penalty is a notification** that says why, how many points were lost and the new score, with
  a link to the score history.

### Reminders

- **An hour before a booking starts,** the student gets a reminder: for equipment, when to collect it
  and when it becomes a no-show; for rooms, when the booking starts.
- **Two hours before equipment is due back,** they're reminded to return it.
- Reminders arrive as notifications and by email. Students can turn the emails off in
  **Settings → Preferences**.
- `REMINDERS_ENABLED` in `rules.py` switches reminders off, so no-show and late-return rates can be
  compared with and without them (for Chapter 5).

### Notifications

- The **bell** at the top right shows the number of unread notifications. Clicking it opens a panel
  with the latest ones, including staff feedback as message bubbles. "See all" opens the full
  Notifications page.
- Students are notified of approvals, rejections, feedback, cancellations, expired requests, overdue
  items, penalties, suspensions and their end. Staff are notified of new and changed requests, overdue
  items and maintenance flags, **for their own area only**.

### Accounts and security

- **Accounts created by the administrator.** Students cannot sign themselves up, so each student has exactly one
  account and penalties cannot be escaped with a second one. The admin adds students one at a time or uploads a
  CSV class list (Full name, Registration number, Email) on the Users page; each student gets an invitation email
  with a link to set their password (valid 72 hours, usable once). Registration numbers and emails are unique.
- **Deactivating accounts.** Accounts are never deleted. The admin can deactivate one (for example a student who
  has left): it is signed out at once, cannot sign in or book, and its upcoming bookings are cancelled and offered
  to the waiting list. Its history, score and penalties are kept, and Reactivate restores it unchanged.
  Links last 24 hours, and a new one can be requested.
- **Forgot and reset password** by email. Reset links last 60 minutes and work only once.
- Passwords are stored as salted hashes. Password strength is shown while typing. Sign-in uses JWT
  tokens that expire after 12 hours.
- Every rule is checked by the server, not only hidden in the interface: role checks, department
  checks, the registration-number lock, the photo checks and the booking rules.
- Logging out asks for confirmation.

### Thesis library
Library staff (and administrators) add past theses as PDF files so current students can read them as guidance.

- **Adding a thesis:** Thesis library, then **Add a thesis**. Enter the title, author, supervisor, department, year, abstract, keywords and final mark, and attach the PDF (up to 20 MB). Only theses marked 14/20 or higher can be added, and staff must confirm the author agreed to share it.
- **Reading:** students search by title, author, keyword, department or year, open a thesis to see its abstract and citation, then **Read online**.
- **Copy protection:** pages are sent as pictures, not text, with the student's name, registration number and the date and time stamped across them. For students only a band of a few lines is sharp (it follows the mouse, or moves where they tap) and the rest is blurred, so a screenshot holds a few lines at most. On laptops the page blurs completely when the student switches window, presses Print Screen or starts a screenshot shortcut. Before their first thesis, students accept a reading agreement (checked by the server). Right-click, dragging, printing and the copy shortcuts are blocked. No website can fully block screenshots or phone photos; the stamp shows who took them.
- **Downloads:** off by default. Staff can allow the download of a thesis when the author agreed to it.
- **Storage:** PDFs are kept in the database in 1 MB pieces (table `thesis_chunks`), because Render's disk is wiped on every restart.

### Settings (account menu, top right)

- **Profile:**
  - **Profile photo:** upload, drag and zoom inside a circle, or remove. Any image the browser can open
    is accepted (JPEG, PNG, GIF, WebP, AVIF, BMP, SVG, ICO), plus iPhone **HEIC** and **TIFF**, which are
    converted in the browser. Every photo is saved as a small 320 × 320 JPEG.
  - **Full name.**
  - **Registration number:** shown but **locked**. Students cannot change it. Only an administrator can
    correct it, from the Users page, and two accounts cannot share one.
- **Password:** change it (the current password is required).
- **Preferences:**
  - **Appearance:** *Device default* (follows the computer or phone), *Light* or *Dark*. Every page,
    chart and calendar has a dark version, and the saved choice is applied before the page appears, so
    there is no white flash.
  - **Reduce animations:** turns movement off. The device's own reduced-motion setting is always
    respected.

### Design

- An academic look in UNILAK blue and white: Source Serif 4 headings over Source Sans 3 text, and
  journal-style tables with strong top and bottom rules. Fonts are bundled, so they work offline.
- Purposeful animation: a sliding underline in the menu, cascading cards and rows, counting numbers, the
  booking stamp, and gentle dialogs.
- Works on phones: the menu collapses and tables turn into stacked cards.
- Accessible: keyboard focus is visible, dialogs close with Escape, and identity is never shown by
  colour alone.

---

## Business rules

Every number the university may want to change is in **`backend/app/rules.py`**.

| Rule | Value |
| --- | --- |
| Furthest ahead a booking can start | 14 days |
| Default longest booking (set per resource) | 4 hours |
| Longest booking staff can allow | 24 hours for rooms and computers; 14 days for equipment |
| Equipment can be collected from | 15 minutes before the start |
| Not collected by the start + 30 minutes | No-show |
| Starting score / maximum | 100 / 100 |
| On-time return | +2 |
| Late return | −10, plus −5 per extra full day |
| No-show | −5 |
| Suspended when the score falls below | 50, for 7 days, then restored to 60 |
| Maintenance flag after (defaults, set per resource) | X = 50 uses or Y = 90 days |
| Staff feedback length | up to 500 characters |
| Reminders | 60 minutes before a booking starts; 120 minutes before equipment is due |
| Waiting-list entries per student | 5 at a time |
| Default opening hours | Library Mon–Fri 07:00–22:00, Sat 08:00–18:00; laboratory Mon–Fri 08:00–18:00 |
| Opening hours used for utilization | 12 hours a day |
| Time zone in messages | Africa/Kigali |

---

## How double-booking is prevented

Every booking request runs in one database transaction:

1. The resource's row is locked with `SELECT ... FOR UPDATE`.
2. The overlap check (`start < new_end AND end > new_start`) runs as a locking read, so it sees
   bookings committed a moment earlier.
3. Only then is the booking inserted.

A second request for the same resource waits for the lock, then sees the first booking and is refused.
The test `test_simultaneous_requests_cannot_double_book` fires 10 requests at the same slot at the same
moment and checks that exactly one succeeds. It passes on MySQL and SQLite, and it fails if the lock is
removed.

---

## Run it on your computer (Windows and XAMPP)

You need **Python 3.11 or newer**, **Node.js 18 or newer**, and **XAMPP** (for MySQL).

> **Tip:** keep the project **outside OneDrive**, for example in `C:\Projects\booking-system`. OneDrive
> can empty files while they are being copied over, especially `backend\app\__init__.py`.

You run the project in **two PowerShell windows**:

| Window | Folder | Command |
| --- | --- | --- |
| 1, backend | `booking-system\backend` | `python wsgi.py` |
| 2, frontend | `booking-system\frontend` | `npm run dev` |

Python commands run in **backend**. npm commands run in **frontend**.

### 1. Database

Start **MySQL** in the XAMPP Control Panel, open phpMyAdmin (or the MySQL command line) and run:

```sql
CREATE DATABASE booking_system CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
```

The backend creates the tables itself in step 2. `database/schema.sql` shows the same tables as SQL,
for reference and for the dissertation appendix. Import it only into an **empty** database.

### 2. Backend (Flask API)

```powershell
cd backend
pip install -r requirements.txt
Copy-Item .env.example .env
python -m flask --app wsgi seed --with-history
python wsgi.py
```

- `.env` holds your settings. The example already points at XAMPP's default MySQL user (`root`, no
  password). Edit `DATABASE_URL` if yours is different.
- `seed --with-history` creates the tables, the demo accounts and resources, and 30 days of past
  bookings for the analytics page. Leave out `--with-history` for an empty system.
- When Flask starts it prints which database it uses: `* Database: MySQL at localhost:3306/booking_system`.
  If it prints a SQLite warning instead, `.env` is missing or has no `DATABASE_URL`.

Flask runs on port 5000. If you run it on another port, create `frontend\.env` with, for example,
`VITE_PROXY_TARGET=http://127.0.0.1:5002`.

### 3. Frontend (React)

In the second window:

```powershell
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. Vite forwards every `/api` call to Flask.

### Email (verification and password reset)

- **Without a mail account (default):** leave `MAIL_SERVER` empty in `backend\.env`. Each email, with
  its link, is printed in the Flask window. Copy the link into the browser.
- **With Gmail:** turn on 2-Step Verification for the Google account, create an **App Password**
  (Google Account → Security → App passwords), then set these in `backend\.env` and restart Flask:

  ```
  MAIL_SERVER=smtp.gmail.com
  MAIL_PORT=587
  MAIL_USE_TLS=1
  MAIL_USERNAME=your.address@gmail.com
  MAIL_PASSWORD=the-16-character-app-password
  MAIL_FROM=Campus Booking <your.address@gmail.com>
  FRONTEND_URL=http://localhost:5173
  ```

---

## Demo accounts and a quick tour

Every demo account's password is **`Password123`**. The demo accounts are already verified.

| Role | Email | Department |
| --- | --- | --- |
| Administrator | admin@unilak.ac.rw | both |
| Library staff | librarian@unilak.ac.rw | Library |
| Laboratory staff | labtech@unilak.ac.rw | Laboratory |
| Students | student1@unilak.ac.rw, student2@unilak.ac.rw, student3@unilak.ac.rw | |

**Approvals and feedback:**

1. As a student, book the **Projector (portable)** (library) and the **Oscilloscope** (laboratory).
   Both need approval. In a database seeded before this version, the projector does not need approval
   yet: as the librarian, open **Manage resources**, edit it and tick **Bookings need staff approval**.
2. Sign in as the **librarian**. The bell shows only the projector request, and Approvals lists only
   it. Approve it with feedback.
3. Sign in as the **lab technician**. Only the oscilloscope request is there. Reject it with feedback.
4. Sign in as the student again and open the bell: both decisions are there, each with the staff
   member's message.

**QR check-out and check-in:**

1. As a student, open equipment that does not need approval (for example the **Arduino Starter Kit**),
   press **Book this item**, choose a start time of now and a length in hours or days.
2. As the lab technician, open **Manage resources**, press **QR** on that item, then go to the
   **Laboratory desk** and scan it with **Scan with camera**, or type the code shown under the QR.
3. Scan again to check it back in. Wait past the end time first to see a late-return penalty reach the
   student.

---

## Updating to a new version

1. **Stop** Flask and `npm run dev` (press Ctrl+C in each window) before copying anything.
2. Copy only the folders and files you were told to update, **not** the whole `backend` folder. The zip
   does not contain `backend\.env`, so replacing the whole folder deletes your settings.
3. In the backend window, update the database. This adds new columns and tables and keeps all your data:

   ```powershell
   python -m flask --app wsgi upgrade-db
   ```

   It is safe to run any number of times. When nothing is left to do it prints
   "Database is already up to date."
4. In the frontend window run `npm install` (new packages may have been added), then start both
   again.

---

## Troubleshooting

| Message | Cause and fix |
| --- | --- |
| `ImportError: cannot import name 'create_app' from 'app'` | `backend\app\__init__.py` is empty, usually after copying inside OneDrive while Flask was running. Copy that one file again from the zip and check that it is about 6 KB. |
| `WARNING: no DATABASE_URL found ... using a local SQLite file` | `backend\.env` is missing. Run `Copy-Item .env.example .env` in the backend folder, then restart Flask. |
| `no such table: users` | Same cause: Flask is using an empty SQLite file. Restore `.env` as above. |
| `Unknown column 'users.photo_key'` (or another new column) | The database is older than the code. Run `python -m flask --app wsgi upgrade-db`. |
| Emails never arrive from Render | Render's free plan blocks SMTP. Use `BREVO_API_KEY` with a sender verified in Brevo (see Deploying). Errors appear in Render's **Logs**. |
| `RuntimeError: Unsafe production settings` | `APP_ENV=production` is set and a setting is unsafe. The message lists what to fix (usually the secret keys or `CORS_ORIGINS`). On your laptop, leave `APP_ENV` out. |
| "This account is locked after too many wrong passwords" | 5 wrong passwords in a row. Wait 15 minutes, or use **Forgot password**, which unlocks it. |
| `npm error enoent Could not read package.json` | npm was run in the backend folder. Run it in `frontend`. |
| "Something went wrong" when signing in | Flask is not running, or it runs on a different port from the one Vite forwards to. See `VITE_PROXY_TARGET` above. |
| Analytics error about a missing resource | A resource was deleted while it still had bookings. Use **Retired** in Manage resources instead of deleting resources. |

---

## Tests

```powershell
cd backend
pytest
```

There are **52 tests**, and they run on SQLite by default. To run them on MySQL, create an empty
`booking_test` database first. The tests create and drop the tables in it.

```powershell
$env:TEST_DATABASE_URL = "mysql+pymysql://root:@localhost/booking_test"
pytest
```

| File | What it covers |
| --- | --- |
| `test_rules.py` | Simultaneous requests (no double-booking), QR check-out and return, late returns, penalties and their notifications, suspension and its end, no-shows, overdue alerts, maintenance flags by uses and by days |
| `test_api.py` | Registration, sign-in and roles, booking rules and overlaps, approval workflow, rescheduling, cancelling, analytics |
| `test_auth.py` | Email verification, password reset, settings, the registration-number lock |
| `test_photos.py` | Photo upload, replace, remove, rejecting non-images, admin removal |
| `test_feedback.py` | Library and laboratory feedback reaching the student with the sender's name, length limit |
| `test_departments.py` | Each desk receives and decides only its own requests, area limits on scans and resource management, admin setting departments |
| `test_analytics_drilldown.py` | The bookings behind a chart bar match its height, are limited to the desk's own area, and follow the browser's time zone |
| `test_new_features.py` | Opening hours and closed days, reminders (once, email opt-out), damaged returns, CSV reports per area, the waiting list |
| `test_production.py` | Unsafe production settings refused, account lockout, limits per address, the cron address, security headers, create-admin, no demo seed in production |
| `test_durations.py` | Booking equipment for days, the longest-booking limit, multi-day loans blocking the whole period, rooms limited to hours |

---

## Scheduled checks

No-shows, overdue alerts, expired requests, time-based maintenance flags and the end of suspensions are
handled by `run_checks()` in `backend/app/services/checks.py`. It runs:

- automatically, at most once a minute, while the API is being used;
- when staff press **Run checks now** on the Analytics page;
- with `python -m flask --app wsgi run-checks`, which a server can run on a schedule (cron);
- on the live site, every 5 minutes from cron-job.org through `/api/cron/run-checks` (see Deploying).

---

## Deploying

The live site has three parts: the database on **TiDB Cloud**, the **Flask API** on **Render** and
the **React site** on **Vercel**, all on free plans. On the live server set `APP_ENV=production`. The
app then **refuses to start** with settings that are only safe on a laptop, and lists what to fix:
default secret keys, CORS open to every site, no MySQL, no email, or a `localhost` frontend address.

Two limits of Render's free plan shape the steps below:
- **No SMTP email.** Free services can't use port 587, so email goes through **Brevo's** HTTPS API.
- **No server shell.** The one-time setup commands run from your laptop, connected to TiDB.

### 1. Database (TiDB Cloud)

1. At tidbcloud.com create a free **Serverless** cluster, then open **Connect**.
2. Generate a password, and note the **Host**, **Port** (4000) and **User** (it looks like `2aBcD3eF.root`).
3. In the SQL editor, run `CREATE DATABASE booking_system;`
4. Your address is then
   `mysql+pymysql://USER:PASSWORD@HOST:4000/booking_system`.
   The app turns on the encrypted connection TiDB requires by itself.

### 2. Email (Brevo)

1. Create a free account at brevo.com (300 emails a day).
2. **Settings → Senders:** add your Gmail address and confirm it from your inbox.
3. **SMTP & API → API keys:** generate a key (it starts with `xkeysib-`).

### 3. Backend (Render)

- **New → Web Service** from your GitHub repository. Root directory `backend`, plan **Free**.
- Build command: `pip install -r requirements.txt`
- Start command: `gunicorn wsgi:app --workers 2 --timeout 60`
- **Environment:** add every setting in `backend/.env.production.example`: `APP_ENV`,
  `DATABASE_URL`, `SECRET_KEY` and `JWT_SECRET_KEY` (two **different** values from
  `python -c "import secrets; print(secrets.token_hex(32))"`), `CORS_ORIGINS` and `FRONTEND_URL`
  (your Vercel address, e.g. `https://unilak-campus-booking.vercel.app`), `BREVO_API_KEY`,
  `MAIL_FROM` and `CRON_TOKEN`. Python 3.12 comes from `backend/.python-version`.

### 4. One-time setup, from your laptop

In PowerShell, in the `backend` folder, point the commands at TiDB for this window only. Your
`.env` file is not changed:

```powershell
$env:DATABASE_URL = "mysql+pymysql://USER:PASSWORD@HOST:4000/booking_system"
python -m flask --app wsgi init-db          # tables and default opening hours
python -m flask --app wsgi create-admin     # your administrator, with a password you choose
python -m flask --app wsgi seed-resources   # optional: the sample resources (includes the books)
python -m flask --app wsgi seed-books       # optional: only the library's 100 books
python -m flask --app wsgi seed-lab-equipment   # optional: only the laboratory's 35 items
Remove-Item Env:DATABASE_URL                # back to your local database
```

Never run `seed` against TiDB: it creates demo accounts whose password is in this README. When you
deploy a newer version later, run `upgrade-db` the same way.

### 5. Frontend (Vercel)

- **Add New → Project** from the same repository. Root directory `frontend`, framework **Vite**.
- Environment variable `VITE_API_URL` = your Render address, without `/api` (for example
  `https://unilak-campus-booking-api.onrender.com`).
- `vercel.json` already sends every page to `index.html`, so refreshing a page works.
- If Vercel gives a different address from the one in Render's `CORS_ORIGINS` and `FRONTEND_URL`,
  update those two settings on Render.

### 6. Scheduled checks (cron-job.org)

Reminders, no-shows, overdue alerts, expired requests and time-based maintenance flags are handled by
the scheduled checks. Free servers sleep when nobody visits, so an outside timer must run them:

- At cron-job.org (free), create a job that calls
  `https://YOUR-API.onrender.com/api/cron/run-checks?token=YOUR_CRON_TOKEN` **every 5 minutes**.
- It also keeps the free server awake, so the site answers quickly.
- Without `CRON_TOKEN` the address is switched off (404), and a wrong token is refused.

### Security on the live site

- **SQL injection:** every query goes through SQLAlchemy with bound parameters; no user input is
  ever pasted into SQL text.
- **Sign-in protection:** after 5 wrong passwords in a row an account is locked for 15 minutes; a
  password reset unlocks it. One address may try at most 20 sign-ins in 15 minutes, and request at
  most 5 invitation, verification or reset emails an hour.
- **HTTPS** is provided by Render and Vercel, which the camera scanning also needs. The API sends
  security headers, including HSTS in production.
- **Secrets** live only in the hosts' environment settings, never in GitHub. `.env` files are
  ignored by `.gitignore`.

---

## Project structure

```
booking-system/
├── backend/
│   ├── app/
│   │   ├── books.py         the library's 100 books (seed-books)
│   │   ├── lab_equipment.py the laboratory's 35 items (seed-lab-equipment)
│   │   ├── __init__.py      app factory; commands: init-db, create-admin, seed, seed-resources, seed-books, seed-lab-equipment,
│   │   │                    upgrade-db, run-checks; the cron address
│   │   ├── security.py      production settings check and request limits
│   │   ├── config.py        settings read from .env
│   │   ├── rules.py         business rules and their numbers
│   │   ├── models.py        database tables (Chapter 4, section 4.5)
│   │   ├── auth_utils.py    login and role checks
│   │   ├── routes/          REST endpoints: auth, resources, bookings and scan, admin, analytics,
│   │   │                    photos, schedule (opening hours, closed days, waiting list)
│   │   ├── services/        booking, scan, scoring, maintenance, checks, notify, mailer, tokens,
│   │   │                    hours (opening hours), waitlist
│   │   └── seed.py          demo data
│   ├── tests/               pytest suite (52 tests)
│   ├── requirements.txt
│   ├── .env.example         copy to .env on your laptop
│   ├── .env.production.example   the settings for the live server
│   └── wsgi.py
├── frontend/
│   ├── src/
│   │   ├── pages/           one file per screen (Chapter 4, screens table)
│   │   ├── components/      layout, booking form, notification bell, photo editor, shared UI
│   │   ├── api.js, auth.jsx API client and sign-in state
│   │   ├── prefs.js         theme and animation preferences
│   │   └── styles.css       the visual design, light and dark themes
│   ├── index.html
│   └── package.json
├── database/schema.sql      MySQL schema generated from the models
└── docs/screenshots/        screenshots of the running system
```

---

## API endpoints

All endpoints start with `/api` and return JSON. Signed-in requests send `Authorization: Bearer <token>`.
"Staff" means library or laboratory staff acting on **their own area**, or an administrator.

| Method | Path | Who | Purpose |
| --- | --- | --- | --- |
| POST | /auth/register | anyone | Closed: returns 403, accounts are created by the administrator |
| GET | /auth/invite | anyone with the link | Name, email and registration number behind an invitation link |
| POST | /auth/accept-invite | anyone with the link | Set the first password and sign in |
| POST | /admin/students | admin | Add one student and email the invitation |
| POST | /admin/students/import | admin | Add students from a CSV class list |
| POST | /admin/users/{id}/invite | admin | Send the invitation again |
| POST | /admin/users/{id}/deactivate | admin | Turn an account off: signs it out, cancels upcoming bookings, keeps its history |
| POST | /admin/users/{id}/reactivate | admin | Turn a deactivated account back on, with the same history and score |
| POST | /auth/verify-email, /auth/resend-verification | anyone | Confirm the email (signs in), send a new link |
| POST | /auth/login | anyone | Sign in (returns a token); refused until the email is confirmed |
| POST | /auth/forgot-password, /auth/reset-password | anyone | Email a reset link, set a new password |
| GET, PUT | /auth/me | signed in | Your account; change your name (the registration number is locked) |
| POST | /auth/change-password | signed in | Change password |
| GET | /auth/me/score-events | student | Your score history |
| PUT, DELETE | /auth/me/photo | signed in | Upload (multipart field `photo`) or remove your profile photo |
| GET | /photos/{key} | anyone with the link | A profile photo; the key is random and changes on every upload |
| GET | /resources | signed in | List resources (filters: `area`, `type`, `q`) |
| POST, PUT | /resources, /resources/{id} | staff | Add or edit a resource in your area |
| GET | /resources/{id}/bookings | signed in | Calendar events for a resource |
| POST | /resources/{id}/flag, /resources/{id}/clear-flag | staff | Flag for maintenance, clear the flag |
| GET | /resources/maintenance | staff | Maintenance history for your area |
| POST | /bookings | student | Book a slot |
| GET | /bookings/mine | student | Your bookings |
| PUT | /bookings/{id} | owner, staff | Move a booking |
| POST | /bookings/{id}/cancel | owner, staff | Cancel |
| GET | /bookings/pending | staff | Approval queue for your area |
| POST | /bookings/{id}/decide | staff | Approve or reject: `{"approve": true, "note": "feedback for the student"}` |
| GET | /bookings/out | staff | Items out and today's collections for your area |
| GET | /scan/lookup | staff | What a scan would do (`?code=`), so the desk can ask for the condition on returns |
| POST | /scan | staff | QR check-out, or check-in with condition: `{"code": "RES-…", "condition": "damaged", "note": "…"}` |
| GET | /hours | signed in | Opening hours and upcoming closed days of both desks |
| PUT | /hours/{area} | staff | Set your desk's weekly hours |
| POST, DELETE | /closures, /closures/{id} | staff | Add closed days (cancels affected bookings) or remove them |
| POST | /waitlist | student | Wait for a taken time |
| GET, DELETE | /waitlist/mine, /waitlist/{id} | student | Your waiting-list entries; leave one |
| GET | /analytics/report.csv | staff | CSV report: `?kind=bookings` or `?kind=resources`, `&days=30` |
| GET | /notifications | signed in | Your notifications, with staff feedback and sender |
| POST | /notifications/read-all | signed in | Mark all as read |
| GET | /analytics/summary | staff | Analytics data for your area (`?days=30`) |
| GET | /analytics/bookings | staff | The bookings behind a chart bar: `?days=30&hour=6`, `?status=no_show` or `?resource_id=3` |
| POST | /admin/run-checks | staff | Run the scheduled checks now |
| GET, POST | /cron/run-checks | scheduler with `CRON_TOKEN` | Run the scheduled checks (for cron-job.org) |
| GET | /users, /users/{id}/score-events | staff | Users, a student's score history |
| PUT | /users/{id} | admin | Change role, staff department or registration number |
| POST | /users/{id}/lift-suspension | admin | End a suspension early |
| DELETE | /users/{id}/photo | admin | Remove an unsuitable photo |

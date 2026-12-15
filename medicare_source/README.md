# MediCare – Clinic Booking, Pharmacy & Symptom Tracker (Python + Flask + MySQL)

Clients book doctors, order medicines by category and track symptoms.
Desktop web app (sidebar layout, light/dark theme) inspired by the CareSync kit. Languages: English, Русский, O'zbekcha.

## 0. Desktop program (Windows, no browser tabs)

1. Make sure the MySQL service is running.
2. Double-click `Setup.bat` once (creates `venv`, installs packages, puts a **MediCare** shortcut on the Desktop).
3. Double-click the **MediCare** shortcut (or `MediCare.bat`).
4. On first start enter your MySQL password in the dialog. It is saved to `.env`.

MediCare opens in its own window (Edge/Chrome app mode, no tabs, no address bar). Closing the window stops the program. Data stays in MySQL.

## 1. Run it (command line alternative)

```bash
pip install -r requirements.txt

# MySQL must be running. Set your connection (defaults shown):
export DB_HOST=localhost DB_PORT=3306 DB_USER=root DB_PASSWORD=yourpassword DB_NAME=medicare
# Windows PowerShell:  $env:DB_PASSWORD="yourpassword"

python app.py            # creates database, tables, 8 doctors and 26 medicines on first start
```
Open http://127.0.0.1:5000

**Upgrading from the previous version (clients only)?** The database did not change: replace the files and restart, nothing else.

**Upgrading from version 1 or 2?** The tables changed. Run `DROP DATABASE medicare;` in MySQL once, then start again.

### Account
Click *Sign up* to create a client account. There is no doctor login: doctors are a list the client books from.

## 2. Features

| Feature | How it works |
|---|---|
| **Appointment booking** | Pick doctor → date → the time list shows **only free slots** for that doctor and date. Past dates and days the doctor does not work are rejected. Each doctor has working weekdays (`doctors.work_days`). |
| **No double booking** | Booking runs in a **database transaction** that locks the doctor row, re-checks the slot, then inserts. A `UNIQUE (doctor_id, appt_date, appt_time)` key is the last safety net. |
| **Order medicines by category** | 7 categories, search, cart, checkout with delivery address, order history, cancel (stock is returned). Checkout checks and lowers stock in one transaction. |
| **Symptom tracker** | Log symptom + severity 1–5 + notes, edit/delete, 14-day chart, suggests a specialist, shows an emergency warning at severity 5.  |
| **Dashboard** | Health index ring (0-100 from the last 7 days of symptoms), upcoming visits, active orders, 14-day chart and a recent-activity feed. |
| **Next free time + one-click booking** | Every doctor card shows the earliest free time. *Book this time* opens the booking page with date and time already selected. |
| **Symptom → doctor → pharmacy** | After you log a symptom, the care plan shows the right specialist, their earliest free time and over-the-counter medicines you can add to the cart. No self-medication is suggested for chest pain. |
| **Calendar + export** | Month calendar of appointments. *Add to calendar* downloads an `.ics` file for Google / Outlook / Apple Calendar. |
| **Ctrl+K search** | Press `Ctrl+K` (or `Cmd+K`) anywhere to search doctors, medicines and pages, in the current language. Arrows + Enter to open. |
| **Dark mode** | Button in the top bar, remembered in the browser. |
| 3 languages | `i18n.py`; EN / RU / UZ switch on every page. |

## 3. Project requirements checklist

| Requirement | Where |
|---|---|
| MySQL connection | `db.py` (PyMySQL), `schema.sql` (8 tables) |
| CRUD | Appointments, patients, symptom logs, orders (create/read/cancel) |
| User interface | `templates/`, `static/style.css`: desktop layout, also usable on narrow screens |
| Main functions | booking rules, pharmacy, symptoms (above) |
| Testing | `tests/` – 56 tests, run `pytest -q` (SQLite, no MySQL needed) |

## 4. Files

```
app.py        routes (pages and forms)
logic.py      business rules + all multi-step transactions
db.py         query(), query_one(), execute(), transaction(), init_db() + sample data
schema.sql    tables       i18n.py   texts in 3 languages
templates/    HTML pages   static/   style.css + logo.svg
tests/        automated tests
```

## 5. Notes
- Slots: 09–12 and 14–17 hourly, up to 60 days ahead (`SLOTS`, `MAX_DAYS_AHEAD` in `logic.py`).
- Passwords are hashed, every form has a CSRF token, patients only reach their own data.
- Set `SECRET_KEY` in the environment before deploying.
- Medicine prices are in UZS and are examples only.

## 6. A friendly address instead of 127.0.0.1:5000

The site opens at the clean address `/` (the login page for guests, the dashboard after login).
To use a name instead of numbers on your own computer (Windows):
1. Start **Notepad as administrator**, open `C:\Windows\System32\drivers\etc\hosts` (file type: *All files*).
2. Add the line `127.0.0.1 medicare.test` at the bottom and save.
3. In PowerShell: `$env:PORT="80"` then `python app.py` and open **http://medicare.test**.
   (If port 80 is busy use `$env:PORT="8080"` and open http://medicare.test:8080.)

A public name such as `medicare.uz` needs a domain and a server (hosting), see the chat notes.

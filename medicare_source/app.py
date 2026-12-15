"""MediCare - clinic booking, pharmacy and symptom tracker (Flask + MySQL).  Run:  python app.py"""
import calendar
import os
import secrets
from datetime import date, datetime, timedelta
from functools import wraps

from flask import (Flask, Response, abort, flash, g, jsonify, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import db
import logic
from i18n import LANGS, TEXT
from logic import Rejected, parse_date

CATEGORIES = {"pain": "💊", "cold": "🤧", "vitamins": "🍊", "skin": "🧴",
              "stomach": "🍵", "firstaid": "🩹", "baby": "🍼"}
SYMPTOMS = {  # symptom -> which kind of doctor to suggest
    "headache": "neurology", "fever": "general", "cough": "general", "sore_throat": "ent",
    "fatigue": "general", "nausea": "general", "stomach_ache": "general",
    "back_pain": "orthopedics", "dizziness": "neurology", "rash": "dermatology",
    "chest_pain": "cardiology", "toothache": "dentistry"}
SYMPTOM_MEDS = {  # symptom -> pharmacy category with over-the-counter options (None = see a doctor)
    "headache": "pain", "fever": "pain", "cough": "cold", "sore_throat": "cold",
    "fatigue": "vitamins", "nausea": "stomach", "stomach_ache": "stomach",
    "back_pain": "pain", "dizziness": "vitamins", "rash": "skin",
    "chest_pain": None, "toothache": "pain"}
MAX_QTY = 10


def create_app(config=None):
    app = Flask(__name__)
    app.config.update(SECRET_KEY=os.getenv("SECRET_KEY", "dev-change-me"), CSRF_ENABLED=True)
    if config:
        app.config.update(config)
    app.jinja_env.filters["money"] = lambda v: f"{int(v):,}".replace(",", " ")
    db.init_db()

    # ---------- helpers: language, CSRF, login ----------
    def t(key):
        lang = session.get("lang", "en")
        return TEXT[lang].get(key) or TEXT["en"].get(key, key)

    def reject_text(e):
        return f"{t(e.key)} {e.extra}".strip()

    def csrf_token():
        return session.setdefault("csrf", secrets.token_hex(16))

    def get_cart():
        return {int(k): v for k, v in session.get("cart", {}).items()}

    def save_cart(cart):
        session["cart"] = {str(k): v for k, v in cart.items()}

    def build_trend(logs):
        """Worst severity per day for the last 14 days (for the small bar charts)."""
        today = date.today()
        worst = {}
        for log in logs:
            worst[log["logged_on"]] = max(worst.get(log["logged_on"], 0), log["severity"])
        return [{"label": f"{(today - timedelta(days=i)).day:02d}",
                 "sev": worst.get((today - timedelta(days=i)).isoformat(), 0)}
                for i in range(13, -1, -1)]

    @app.context_processor
    def inject():
        return dict(t=t, lang=session.get("lang", "en"), LANGS=LANGS, csrf_token=csrf_token,
                    me=g.get("user"), cart_count=sum(get_cart().values()),
                    CATEGORIES=CATEGORIES, SYMPTOMS=SYMPTOMS, today_iso=date.today().isoformat())

    @app.before_request
    def load_user_and_check_csrf():
        if request.method == "POST" and app.config["CSRF_ENABLED"]:
            token = session.get("csrf")
            if not token or request.form.get("csrf") != token:
                abort(400)
        g.user = None
        if "user_id" in session:
            g.user = db.query_one("SELECT id, full_name, email, phone FROM patients "
                                  "WHERE id = %s", (session["user_id"],))
            if g.user is None:
                session.pop("user_id")

    def login_required(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            if g.user is None:
                flash(t("msg_login_first"), "error")
                return redirect(url_for("index"))
            return view(*args, **kwargs)
        return wrapper

    @app.route("/lang/<code>")
    def set_lang(code):
        if code in LANGS:
            session["lang"] = code
        return redirect(request.referrer or url_for("index"))

    # ---------- accounts ----------
    @app.route("/", methods=["GET", "POST"])
    def index():
        """The address stays a clean '/': the login page for guests, the dashboard after login."""
        return home() if g.user else login()

    @app.route("/signup", methods=["GET", "POST"])
    def signup():
        if g.user:
            return redirect(url_for("index"))
        if request.method == "POST":
            f = {k: request.form.get(k, "").strip() for k in
                 ("full_name", "email", "phone", "password", "confirm")}
            f["email"] = f["email"].lower()
            error = None
            if not all([f["full_name"], f["email"], f["phone"], f["password"]]) or "@" not in f["email"]:
                error = "msg_required"
            elif len(f["password"]) < 6:
                error = "msg_pw_short"
            elif f["password"] != f["confirm"]:
                error = "msg_pw_match"
            elif db.query_one("SELECT id FROM patients WHERE email = %s", (f["email"],)):
                error = "msg_email_taken"
            if error:
                flash(t(error), "error")
            else:
                try:
                    uid = db.execute(
                        "INSERT INTO patients (full_name, email, phone, password_hash) "
                        "VALUES (%s, %s, %s, %s)",
                        (f["full_name"], f["email"], f["phone"],
                         generate_password_hash(f["password"])))
                except db.INTEGRITY:
                    flash(t("msg_email_taken"), "error")
                else:
                    session["user_id"] = uid
                    return redirect(url_for("index"))
        return render_template("signup.html")

    @app.route("/login", methods=["GET", "POST"])
    def login():
        if g.user:
            return redirect(url_for("index"))
        if request.method == "POST":
            row = db.query_one("SELECT id, password_hash FROM patients WHERE email = %s",
                               (request.form.get("email", "").strip().lower(),))
            if row and check_password_hash(row["password_hash"], request.form.get("password", "")):
                session["user_id"] = row["id"]
                return redirect(url_for("index"))
            flash(t("msg_bad_login"), "error")
        return render_template("login.html")

    @app.route("/logout")
    def logout():
        session.pop("user_id", None)
        session.pop("cart", None)
        return redirect(url_for("index"))

    @app.route("/profile", methods=["GET", "POST"])
    @login_required
    def profile():
        if request.method == "POST":
            name = request.form.get("full_name", "").strip()
            email = request.form.get("email", "").strip().lower()
            phone = request.form.get("phone", "").strip()
            new_pw = request.form.get("new_password", "")
            other = db.query_one("SELECT id FROM patients WHERE email = %s AND id <> %s",
                                 (email, g.user["id"]))
            error = None
            if not (name and phone) or "@" not in email:
                error = "msg_required"
            elif other:
                error = "msg_email_taken"
            elif new_pw and len(new_pw) < 6:
                error = "msg_pw_short"
            if error:
                flash(t(error), "error")
            else:
                db.execute("UPDATE patients SET full_name = %s, email = %s, phone = %s WHERE id = %s",
                           (name, email, phone, g.user["id"]))
                if new_pw:
                    db.execute("UPDATE patients SET password_hash = %s WHERE id = %s",
                               (generate_password_hash(new_pw), g.user["id"]))
                flash(t("msg_profile"), "ok")
                return redirect(url_for("profile"))
        return render_template("profile.html")

    @app.route("/profile/delete", methods=["POST"])
    @login_required
    def delete_account():
        db.execute("DELETE FROM patients WHERE id = %s", (g.user["id"],))  # everything cascades
        session.clear()
        flash(t("msg_deleted"), "ok")
        return redirect(url_for("index"))

    # ---------- doctors + home ----------
    @app.route("/home")
    @login_required
    def home():
        uid, today = g.user["id"], date.today()
        appts = my_appointments(uid)
        upcoming = [a for a in appts if is_upcoming(a)]
        logs = db.query("SELECT * FROM symptom_logs WHERE patient_id = %s "
                        "ORDER BY logged_on DESC, id DESC", (uid,))
        orders_ = db.query("SELECT * FROM orders WHERE patient_id = %s ORDER BY id DESC", (uid,))
        events = [{"when": a["appt_date"], "icon": "📅", "title": a["doctor_name"],
                   "sub": f"{a['appt_date']} · {a['appt_time']}", "url": url_for("appointments")}
                  for a in appts]
        events += [{"when": o["created_at"][:10], "icon": "📦",
                    "title": f"{t('order_no')} #{o['id']}",
                    "sub": f"{o['created_at'][:10]} · {o['total']:,} {t('currency')}".replace(",", " "),
                    "url": url_for("orders")} for o in orders_]
        events += [{"when": l["logged_on"], "icon": "🌡️", "title": t("sym_" + l["symptom"]),
                    "sub": f"{l['logged_on']} · {l['severity']}/5", "url": url_for("symptoms")}
                   for l in logs]
        events.sort(key=lambda e: e["when"], reverse=True)
        return render_template(
            "home.html", next_appt=upcoming[0] if upcoming else None,
            score=logic.health_index(logs), trend=build_trend(logs), events=events[:6],
            n_upcoming=len(upcoming), n_orders=sum(o["status"] == "placed" for o in orders_),
            n_week=sum((today - date.fromisoformat(l["logged_on"])).days < 7 for l in logs))

    @app.route("/doctors")
    @login_required
    def doctors():
        q = request.args.get("q", "").strip()
        spec = request.args.get("specialty", "")
        rows = db.query("SELECT * FROM doctors WHERE name LIKE %s AND (%s = '' OR specialty = %s) "
                        "ORDER BY rating DESC", (f"%{q}%", spec, spec))
        specialties = [r["specialty"] for r in
                       db.query("SELECT DISTINCT specialty FROM doctors ORDER BY specialty")]
        return render_template("doctors.html", doctors=rows, specialties=specialties, q=q, spec=spec,
                               next_free=logic.earliest_slots(rows))

    # ---------- global search for the Ctrl+K palette ----------
    @app.route("/api/search")
    @login_required
    def api_search():
        q = request.args.get("q", "").strip().lower()
        pages = [("home", "dashboard", "🏠"), ("doctors", "find_doctor", "👨‍⚕️"),
                 ("appointments", "my_appts", "📅"), ("pharmacy", "pharmacy", "💊"),
                 ("symptoms", "symptoms", "🌡️"), ("orders", "my_orders", "📦"),
                 ("cart", "cart", "🛒"), ("profile", "profile", "🧑")]
        found = [{"icon": icon, "title": t(key), "sub": "", "url": url_for(endpoint)}
                 for endpoint, key, icon in pages if q in t(key).lower()]
        if q:
            for d in db.query("SELECT id, name, specialty FROM doctors ORDER BY rating DESC"):
                spec = t("spec_" + d["specialty"])
                if q in d["name"].lower() or q in spec.lower():
                    found.append({"icon": "👨‍⚕️", "title": d["name"], "sub": spec,
                                  "url": url_for("book", doctor_id=d["id"])})
            for m in db.query("SELECT name, category, price FROM medicines ORDER BY name"):
                cat = t("cat_" + m["category"])
                if q in m["name"].lower() or q in cat.lower():
                    found.append({"icon": CATEGORIES[m["category"]], "title": m["name"],
                                  "sub": f"{cat} · {m['price']:,} {t('currency')}".replace(",", " "),
                                  "url": url_for("pharmacy", q=m["name"])})
        return jsonify(found[:12])

    # ---------- appointments (patient) ----------
    def my_appointments(patient_id):
        return db.query(
            "SELECT a.*, d.name AS doctor_name, d.specialty FROM appointments a "
            "JOIN doctors d ON d.id = a.doctor_id "
            "WHERE a.patient_id = %s ORDER BY a.appt_date, a.appt_time", (patient_id,))

    def is_upcoming(a):
        return f"{a['appt_date']} {a['appt_time']}" >= datetime.now().strftime("%Y-%m-%d %H:%M")

    @app.route("/appointments")
    @login_required
    def appointments():
        rows = my_appointments(g.user["id"])
        upcoming = [a for a in rows if is_upcoming(a)]
        past = [a for a in rows if not is_upcoming(a)][::-1]
        # month calendar (?month=2026-12)
        try:
            year, month = map(int, request.args.get("month", "").split("-"))
            first = date(year, month, 1)
        except ValueError:
            first = date.today().replace(day=1)
        by_day = {}
        for a in rows:
            by_day.setdefault(a["appt_date"], []).append(a)
        weeks = [[{"day": d.day, "in_month": d.month == first.month, "today": d == date.today(),
                   "appts": by_day.get(d.isoformat(), [])} for d in week]
                 for week in calendar.Calendar(0).monthdatescalendar(first.year, first.month)]
        return render_template(
            "appointments.html", upcoming=upcoming, past=past, weeks=weeks,
            month_key=f"month_{first.month}", year=first.year,
            prev_month=(first - timedelta(days=1)).strftime("%Y-%m"),
            next_month=(first + timedelta(days=32)).replace(day=1).strftime("%Y-%m"))

    @app.route("/appointments/<int:appt_id>.ics")
    @login_required
    def appointment_ics(appt_id):
        appt = own_appointment_or_404(appt_id)
        doctor = db.query_one("SELECT name FROM doctors WHERE id = %s", (appt["doctor_id"],))
        return Response(logic.ics_file(appt, doctor["name"]), mimetype="text/calendar",
                        headers={"Content-Disposition": f"attachment; filename=medicare-{appt_id}.ics"})

    def booking_page(doctor, appt=None):
        """Shared by 'book' (appt=None) and 'reschedule' (appt=existing row)."""
        d_str = request.values.get("date") or (appt["appt_date"] if appt else "")
        d = parse_date(d_str)
        ignore = appt["id"] if appt else None
        msg = logic.date_error(d, doctor) if (d_str or request.method == "POST") else None

        if request.method == "POST" and not msg:
            try:
                logic.save_appointment(g.user["id"], doctor, d, request.form.get("time", ""),
                                       request.form.get("reason", "").strip()[:255], ignore)
            except Rejected as e:
                flash(reject_text(e), "error")  # slots are re-read below, so the list is fresh
            else:
                flash(t("msg_updated" if appt else "msg_booked"), "ok")
                return redirect(url_for("appointments"))
        if msg:
            flash(t(msg), "error")

        slots = logic.free_slots(doctor, d, ignore) if d and not msg else None
        today = date.today()
        return render_template(
            "book.html", doctor=doctor, appt=appt, date=d_str, slots=slots,
            current=(appt["appt_time"] if appt and d_str == appt["appt_date"]
                     else request.args.get("time", "")),
            reason=request.form.get("reason", appt["reason"] if appt else ""),
            today=today.isoformat(),
            max_date=(today + timedelta(days=logic.MAX_DAYS_AHEAD)).isoformat())

    @app.route("/book/<int:doctor_id>", methods=["GET", "POST"])
    @login_required
    def book(doctor_id):
        doctor = db.query_one("SELECT * FROM doctors WHERE id = %s", (doctor_id,))
        if doctor is None:
            abort(404)
        return booking_page(doctor)

    def own_appointment_or_404(appt_id):
        appt = db.query_one("SELECT * FROM appointments WHERE id = %s AND patient_id = %s",
                            (appt_id, g.user["id"]))
        if appt is None:
            abort(404)
        return appt

    @app.route("/appointments/<int:appt_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_appointment(appt_id):
        appt = own_appointment_or_404(appt_id)
        doctor = db.query_one("SELECT * FROM doctors WHERE id = %s", (appt["doctor_id"],))
        return booking_page(doctor, appt)

    @app.route("/appointments/<int:appt_id>/delete", methods=["POST"])
    @login_required
    def delete_appointment(appt_id):
        own_appointment_or_404(appt_id)
        db.execute("DELETE FROM appointments WHERE id = %s AND patient_id = %s",
                   (appt_id, g.user["id"]))
        flash(t("msg_cancelled"), "ok")
        return redirect(url_for("appointments"))

    # ---------- pharmacy: order medicines by category ----------
    @app.route("/pharmacy")
    @login_required
    def pharmacy():
        q = request.args.get("q", "").strip()
        category = request.args.get("category", "")
        medicines = db.query("SELECT * FROM medicines WHERE name LIKE %s "
                             "AND (%s = '' OR category = %s) ORDER BY name",
                             (f"%{q}%", category, category))
        return render_template("pharmacy.html", medicines=medicines, q=q, category=category)

    @app.route("/cart")
    @login_required
    def cart():
        items, total = [], 0
        for med_id, qty in sorted(get_cart().items()):
            med = db.query_one("SELECT * FROM medicines WHERE id = %s", (med_id,))
            if med:
                med.update(qty=qty, line=med["price"] * qty)
                items.append(med)
                total += med["line"]
        return render_template("cart.html", items=items, total=total)

    @app.route("/cart/add/<int:med_id>", methods=["POST"])
    @login_required
    def cart_add(med_id):
        med = db.query_one("SELECT * FROM medicines WHERE id = %s", (med_id,))
        if med is None:
            abort(404)
        cart_ = get_cart()
        qty = cart_.get(med_id, 0) + 1
        if qty > min(MAX_QTY, med["stock"]):
            flash(f"{t('msg_no_stock')} {med['name']}", "error")
        else:
            cart_[med_id] = qty
            save_cart(cart_)
            flash(t("msg_added"), "ok")
        return redirect(request.referrer or url_for("pharmacy"))

    @app.route("/cart/update/<int:med_id>", methods=["POST"])
    @login_required
    def cart_update(med_id):
        cart_ = get_cart()
        med = db.query_one("SELECT stock FROM medicines WHERE id = %s", (med_id,))
        try:
            qty = int(request.form.get("qty", "0"))
        except ValueError:
            qty = 0
        if med is None or qty <= 0:
            cart_.pop(med_id, None)
        elif med_id in cart_:
            cart_[med_id] = min(qty, MAX_QTY, med["stock"])
        save_cart(cart_)
        return redirect(url_for("cart"))

    @app.route("/cart/remove/<int:med_id>", methods=["POST"])
    @login_required
    def cart_remove(med_id):
        cart_ = get_cart()
        cart_.pop(med_id, None)
        save_cart(cart_)
        flash(t("msg_removed"), "ok")
        return redirect(url_for("cart"))

    @app.route("/checkout", methods=["POST"])
    @login_required
    def checkout():
        address = request.form.get("address", "").strip()[:255]
        if not address:
            flash(t("msg_required"), "error")
            return redirect(url_for("cart"))
        try:
            logic.place_order(g.user["id"], get_cart(), address)
        except Rejected as e:
            flash(reject_text(e), "error")
            return redirect(url_for("cart"))
        session.pop("cart", None)
        flash(t("msg_order_placed"), "ok")
        return redirect(url_for("orders"))

    @app.route("/orders")
    @login_required
    def orders():
        rows = db.query("SELECT * FROM orders WHERE patient_id = %s ORDER BY id DESC", (g.user["id"],))
        for order in rows:
            order["items"] = db.query(
                "SELECT m.name, i.qty, i.price FROM order_items i "
                "JOIN medicines m ON m.id = i.medicine_id WHERE i.order_id = %s", (order["id"],))
        return render_template("orders.html", orders=rows)

    @app.route("/orders/<int:order_id>/cancel", methods=["POST"])
    @login_required
    def cancel_order(order_id):
        try:
            logic.cancel_order(g.user["id"], order_id)
        except Rejected:
            abort(404)
        flash(t("msg_order_cancelled"), "ok")
        return redirect(url_for("orders"))

    # ---------- symptom tracker (Create / Read / Update / Delete) ----------
    def read_symptom_form():
        symptom = request.form.get("symptom", "")
        try:
            severity = int(request.form.get("severity", ""))
        except ValueError:
            severity = 0
        logged_on = parse_date(request.form.get("logged_on", ""))
        today = date.today()
        ok = (symptom in SYMPTOMS and 1 <= severity <= 5 and logged_on is not None
              and today - timedelta(days=365) <= logged_on <= today)
        notes = request.form.get("notes", "").strip()[:255]
        return ok, (symptom, severity, logged_on.isoformat() if logged_on else None, notes)

    def symptoms_page(entry=None):
        if request.method == "POST":
            ok, (symptom, severity, logged_on, notes) = read_symptom_form()
            if not ok:
                flash(t("msg_bad_symptom"), "error")
            else:
                if entry:
                    db.execute("UPDATE symptom_logs SET symptom = %s, severity = %s, logged_on = %s, "
                               "notes = %s WHERE id = %s AND patient_id = %s",
                               (symptom, severity, logged_on, notes, entry["id"], g.user["id"]))
                else:
                    db.execute("INSERT INTO symptom_logs (patient_id, symptom, severity, logged_on, "
                               "notes) VALUES (%s, %s, %s, %s, %s)",
                               (g.user["id"], symptom, severity, logged_on, notes))
                flash(t("msg_symptom_saved"), "ok")
                return redirect(url_for("symptoms"))

        logs = db.query("SELECT * FROM symptom_logs WHERE patient_id = %s "
                        "ORDER BY logged_on DESC, id DESC", (g.user["id"],))
        latest = logs[0] if logs else None
        care = None
        if latest and latest["symptom"] in SYMPTOMS:  # symptom -> doctor -> earliest time -> medicines
            specialty = SYMPTOMS[latest["symptom"]]
            docs = db.query("SELECT * FROM doctors WHERE specialty = %s", (specialty,))
            slots = logic.earliest_slots(docs)
            best = min(((slots[d["id"]], d) for d in docs if d["id"] in slots),
                       key=lambda pair: pair[0], default=None)
            category = SYMPTOM_MEDS.get(latest["symptom"])
            care = {"specialty": specialty, "slot": best[0] if best else None,
                    "doctor": best[1] if best else None,
                    "meds": db.query("SELECT * FROM medicines WHERE category = %s AND stock > 0 "
                                     "ORDER BY price LIMIT 3", (category,)) if category else []}
        return render_template("symptoms.html", logs=logs, trend=build_trend(logs), entry=entry,
                               today=date.today().isoformat(), care=care,
                               score=logic.health_index(logs),
                               urgent=bool(latest and latest["severity"] == 5))

    @app.route("/symptoms", methods=["GET", "POST"])
    @login_required
    def symptoms():
        return symptoms_page()

    def own_symptom_or_404(entry_id):
        entry = db.query_one("SELECT * FROM symptom_logs WHERE id = %s AND patient_id = %s",
                             (entry_id, g.user["id"]))
        if entry is None:
            abort(404)
        return entry

    @app.route("/symptoms/<int:entry_id>/edit", methods=["GET", "POST"])
    @login_required
    def edit_symptom(entry_id):
        return symptoms_page(own_symptom_or_404(entry_id))

    @app.route("/symptoms/<int:entry_id>/delete", methods=["POST"])
    @login_required
    def delete_symptom(entry_id):
        own_symptom_or_404(entry_id)
        db.execute("DELETE FROM symptom_logs WHERE id = %s AND patient_id = %s",
                   (entry_id, g.user["id"]))
        flash(t("msg_symptom_deleted"), "ok")
        return redirect(url_for("symptoms"))

    return app


if __name__ == "__main__":
    # HOST / PORT can be changed from the environment, e.g. PORT=80 for http://medicare.test
    create_app().run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")), debug=True)

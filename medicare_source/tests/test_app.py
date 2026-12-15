"""Tests for the main functions. They run on SQLite so no MySQL server is needed:  pytest -q"""
import threading
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta

import pytest

import db
import logic
from i18n import TEXT


@pytest.fixture
def app(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "test.db"))
    from app import create_app
    return create_app({"TESTING": True, "CSRF_ENABLED": False})


@pytest.fixture
def client(app):
    return app.test_client()


# ---------- helpers ----------
def day_with_weekday(iso_weekday, min_days=2):
    """Next date (at least min_days ahead) that falls on iso_weekday (1=Mon .. 7=Sun)."""
    d = date.today() + timedelta(days=min_days)
    while d.isoweekday() != iso_weekday:
        d += timedelta(days=1)
    return d.isoformat()


def future_day(n=3):
    """A bookable date for doctor 1 (works Mon-Fri): at least n days ahead, never a weekend."""
    d = date.today() + timedelta(days=n)
    while d.isoweekday() > 5:
        d += timedelta(days=1)
    return d.isoformat()


def signup(client, email="ann@example.com", name="Ann Lee"):
    return client.post("/signup", data={"full_name": name, "email": email, "phone": "+998901234567",
                                        "password": "secret1", "confirm": "secret1"},
                       follow_redirects=True)


def book(client, doctor_id=1, day=None, time="10:00", reason="check-up"):
    return client.post(f"/book/{doctor_id}", data={"date": day or future_day(), "time": time,
                                                   "reason": reason}, follow_redirects=True)


def count(table):
    return db.query_one(f"SELECT COUNT(*) AS n FROM {table}")["n"]


def stock(med_id):
    return db.query_one("SELECT stock FROM medicines WHERE id = %s", (med_id,))["stock"]


# ================= accounts =================
def test_signup_logs_in_and_shows_home(client):
    r = signup(client)
    assert r.status_code == 200 and b"Welcome, Ann" in r.data


def test_signup_rejects_duplicate_email_short_password_and_mismatch(client):
    signup(client)
    client.get("/logout")
    assert b"already registered" in signup(client, name="Other").data
    bad = client.post("/signup", data={"full_name": "X", "email": "x@x.com", "phone": "1",
                                       "password": "123", "confirm": "123"})
    assert b"at least 6" in bad.data
    bad = client.post("/signup", data={"full_name": "X", "email": "x@x.com", "phone": "1",
                                       "password": "123456", "confirm": "654321"})
    assert b"do not match" in bad.data
    assert count("patients") == 1


def test_login_logout_and_wrong_password(client):
    signup(client)
    client.get("/logout")
    assert b"Wrong email or password" in client.post(
        "/login", data={"email": "ann@example.com", "password": "nope"}).data
    r = client.post("/login", data={"email": "ANN@example.com", "password": "secret1"},
                    follow_redirects=True)
    assert b"Welcome, Ann" in r.data
    client.get("/logout")
    assert client.get("/home").status_code == 302


def test_password_is_stored_hashed(client):
    signup(client)
    assert db.query_one("SELECT password_hash FROM patients")["password_hash"] != "secret1"


def test_pages_require_login(client):
    for url in ("/home", "/doctors", "/appointments", "/profile", "/book/1", "/pharmacy",
                "/cart", "/orders", "/symptoms"):
        assert client.get(url).status_code == 302, url


# ================= doctors =================
def test_doctor_list_search_filter_and_working_days(client):
    signup(client)
    r = client.get("/doctors")
    assert b"Dr. Aziz Karimov" in r.data and b"Mon" in r.data
    r = client.get("/doctors?q=Dilnoza")
    assert b"Dilnoza" in r.data and b"Aziz" not in r.data
    r = client.get("/doctors?specialty=dentistry")
    assert b"Bekzod" in r.data and b"Aziz" not in r.data
    assert b"No doctors found" in client.get("/doctors?q=zzzz").data


# ================= appointment booking =================
def test_book_appointment_then_read_it(client):
    signup(client)
    r = book(client)
    assert b"Appointment booked!" in r.data and b"10:00" in r.data and b"check-up" in r.data
    assert count("appointments") == 1


def test_time_list_shows_only_free_slots(client):
    signup(client)
    day = future_day()
    book(client, day=day, time="10:00")
    page = client.get(f"/book/1?date={day}").data
    assert b'value="10:00"' not in page and b'value="11:00"' in page
    assert page.count(b'name="time"') == len(logic.SLOTS) - 1


def test_double_booking_blocked_for_second_patient(client):
    signup(client)
    day = future_day()
    book(client, day=day, time="10:00")
    client.get("/logout")
    signup(client, email="bob@example.com", name="Bob")
    assert b"just taken" in book(client, day=day, time="10:00").data
    assert count("appointments") == 1
    assert b"Appointment booked!" in book(client, doctor_id=4, day=day, time="10:00").data


def test_concurrent_booking_only_one_wins(app):
    """Two patients press 'confirm' at the same moment: exactly one booking may exist."""
    signup(app.test_client())
    signup(app.test_client(), email="bob@example.com", name="Bob")
    doctor = db.query_one("SELECT * FROM doctors WHERE id = 1")
    d = logic.parse_date(future_day())
    barrier = threading.Barrier(2)

    def attempt(patient_id):
        barrier.wait()
        try:
            logic.save_appointment(patient_id, doctor, d, "10:00", "")
            return "ok"
        except logic.Rejected as e:
            return e.key

    with ThreadPoolExecutor(2) as pool:
        results = list(pool.map(attempt, [1, 2]))
    assert sorted(results) == ["msg_slot_taken", "ok"]
    assert count("appointments") == 1


def test_database_unique_key_is_the_last_defence(client):
    signup(client)
    day = future_day()
    book(client, day=day, time="10:00")
    with pytest.raises(db.INTEGRITY):
        db.execute("INSERT INTO appointments (patient_id, doctor_id, appt_date, appt_time) "
                   "VALUES (1, 1, %s, '10:00')", (day,))


def test_past_and_far_dates_are_rejected(client):
    signup(client)
    yesterday = (date.today() - timedelta(days=1)).isoformat()
    assert b"from today up to 60 days" in book(client, day=yesterday).data
    far = (date.today() + timedelta(days=200)).isoformat()
    assert b"from today up to 60 days" in book(client, day=far).data
    assert b"choose a date" in client.post("/book/1", data={"time": "10:00"}).data
    assert count("appointments") == 0


def test_days_the_doctor_does_not_work_are_rejected(client):
    signup(client)
    saturday = day_with_weekday(6)  # Dr. Aziz works Mon-Fri
    assert b"does not work on this day" in book(client, day=saturday).data
    page = client.get(f"/book/1?date={saturday}").data
    assert b"does not work" in page and b'name="time"' not in page  # no time list at all
    # Dr. Dilnoza works Mon/Wed/Fri only
    assert b"does not work" in book(client, doctor_id=2, day=day_with_weekday(2)).data
    assert b"Appointment booked!" in book(client, doctor_id=2, day=day_with_weekday(3)).data
    assert count("appointments") == 1


def test_unknown_time_slot_is_rejected(client):
    signup(client)
    assert b"just taken" in book(client, time="03:00").data
    assert count("appointments") == 0


def test_reschedule_appointment(client):
    signup(client)
    book(client, time="10:00")
    appt_id = db.query_one("SELECT id FROM appointments")["id"]
    day2 = future_day(5)
    r = client.post(f"/appointments/{appt_id}/edit",
                    data={"date": day2, "time": "15:00", "reason": "follow-up"}, follow_redirects=True)
    assert b"Appointment updated." in r.data
    row = db.query_one("SELECT * FROM appointments WHERE id = %s", (appt_id,))
    assert (row["appt_date"], row["appt_time"], row["reason"]) == (day2, "15:00", "follow-up")
    assert count("appointments") == 1


def test_can_keep_own_slot_when_rescheduling(client):
    signup(client)
    day = future_day()
    book(client, day=day, time="10:00")
    appt_id = db.query_one("SELECT id FROM appointments")["id"]
    r = client.post(f"/appointments/{appt_id}/edit",
                    data={"date": day, "time": "10:00", "reason": "new reason"}, follow_redirects=True)
    assert b"Appointment updated." in r.data


def test_cancel_appointment(client):
    signup(client)
    book(client)
    appt_id = db.query_one("SELECT id FROM appointments")["id"]
    r = client.post(f"/appointments/{appt_id}/delete", follow_redirects=True)
    assert b"Appointment cancelled." in r.data and count("appointments") == 0


def test_cannot_touch_other_patients_appointments(client):
    signup(client)
    book(client)
    appt_id = db.query_one("SELECT id FROM appointments")["id"]
    client.get("/logout")
    signup(client, email="bob@example.com", name="Bob")
    assert client.get(f"/appointments/{appt_id}/edit").status_code == 404
    assert client.post(f"/appointments/{appt_id}/delete").status_code == 404
    assert count("appointments") == 1
    assert b"10:00" not in client.get("/appointments").data


# ================= pharmacy =================
def test_pharmacy_categories_and_search(client):
    signup(client)
    assert b"Paracetamol" in client.get("/pharmacy").data
    r = client.get("/pharmacy?category=vitamins")
    assert b"Vitamin C" in r.data and b"Paracetamol" not in r.data
    r = client.get("/pharmacy?q=ibu")
    assert b"Ibuprofen" in r.data and b"Vitamin C" not in r.data
    assert b"Pain relief" in client.get("/pharmacy").data  # category chips


def test_cart_add_update_remove(client):
    signup(client)
    client.post("/cart/add/1")
    client.post("/cart/add/1")
    client.post("/cart/add/2")
    page = client.get("/cart").data
    assert b"Paracetamol" in page and b"Ibuprofen" in page and b"26 000" in page
    assert b"<b>3</b>" in page  # cart badge in the header
    client.post("/cart/update/1", data={"qty": "5"})
    assert b'value="5"' in client.get("/cart").data
    client.post("/cart/remove/2")
    assert b"Ibuprofen" not in client.get("/cart").data
    client.post("/cart/update/1", data={"qty": "0"})
    assert b"Your cart is empty" in client.get("/cart").data


def test_cart_quantity_is_capped_by_stock(client):
    signup(client)
    db.execute("UPDATE medicines SET stock = 2 WHERE id = 1")
    client.post("/cart/add/1")
    client.post("/cart/add/1")
    assert b"Not enough stock" in client.post("/cart/add/1", follow_redirects=True).data
    client.post("/cart/update/1", data={"qty": "9"})
    assert b'value="2"' in client.get("/cart").data


def test_checkout_creates_order_and_lowers_stock(client):
    signup(client)
    client.post("/cart/add/1")
    client.post("/cart/add/1")
    client.post("/cart/add/2")
    r = client.post("/checkout", data={"address": "Amir Temur 1, Tashkent"}, follow_redirects=True)
    assert b"Order placed" in r.data and b"26 000" in r.data and b"Amir Temur 1" in r.data
    assert (stock(1), stock(2)) == (118, 79)
    assert b"Your cart is empty" in client.get("/cart").data
    assert count("orders") == 1 and count("order_items") == 2


def test_checkout_needs_address_and_items(client):
    signup(client)
    client.post("/cart/add/1")
    assert b"required" in client.post("/checkout", data={"address": ""}, follow_redirects=True).data
    client.post("/cart/remove/1")
    assert b"Your cart is empty" in client.post("/checkout", data={"address": "x"},
                                                follow_redirects=True).data
    assert count("orders") == 0


def test_order_fails_as_a_whole_when_one_item_is_out_of_stock(client):
    signup(client)
    db.execute("UPDATE medicines SET stock = 1 WHERE id = 2")
    with pytest.raises(logic.Rejected) as err:
        logic.place_order(1, {1: 2, 2: 5}, "addr")
    assert err.value.key == "msg_no_stock" and err.value.extra == "Ibuprofen 200 mg"
    assert count("orders") == 0 and stock(1) == 120  # nothing was changed


def test_order_transaction_rolls_back_on_crash(client, monkeypatch):
    signup(client)
    original = db.Tx.execute

    def failing(self, sql, args=()):
        if sql.startswith("UPDATE medicines SET stock = stock -"):
            raise RuntimeError("simulated crash")
        return original(self, sql, args)

    monkeypatch.setattr(db.Tx, "execute", failing)
    with pytest.raises(RuntimeError):
        logic.place_order(1, {1: 1}, "addr")
    assert count("orders") == 0 and count("order_items") == 0 and stock(1) == 120


def test_cancel_order_restocks_and_is_private(client):
    signup(client)
    client.post("/cart/add/1")
    client.post("/checkout", data={"address": "somewhere"})
    assert stock(1) == 119
    client.get("/logout")
    signup(client, email="bob@example.com", name="Bob")
    assert client.post("/orders/1/cancel").status_code == 404  # not Bob's order
    client.get("/logout")
    client.post("/login", data={"email": "ann@example.com", "password": "secret1"})
    r = client.post("/orders/1/cancel", follow_redirects=True)
    assert b"Order cancelled" in r.data and stock(1) == 120
    assert client.post("/orders/1/cancel").status_code == 404  # cannot cancel twice
    assert stock(1) == 120


# ================= symptom tracker =================
def log_symptom(client, symptom="headache", severity="3", day=None, notes=""):
    return client.post("/symptoms", data={"symptom": symptom, "severity": severity,
                                          "logged_on": day or date.today().isoformat(),
                                          "notes": notes}, follow_redirects=True)


def test_log_symptom_and_see_suggested_specialist(client):
    signup(client)
    r = log_symptom(client, notes="since morning")
    assert b"Symptom saved." in r.data and b"Headache" in r.data and b"since morning" in r.data
    assert b"Neurologist" in r.data and b"specialty=neurology" in r.data
    assert b"Last 14 days" in r.data


def test_symptom_validation(client):
    signup(client)
    tomorrow = (date.today() + timedelta(days=1)).isoformat()
    for bad in (dict(symptom="xyz"), dict(severity="9"), dict(severity="abc"), dict(day=tomorrow),
                dict(day="nonsense")):
        assert b"Check the symptom" in log_symptom(client, **bad).data
    assert count("symptom_logs") == 0


def test_symptom_edit_delete_and_privacy(client):
    signup(client)
    log_symptom(client)
    entry_id = db.query_one("SELECT id FROM symptom_logs")["id"]
    r = client.post(f"/symptoms/{entry_id}/edit", follow_redirects=True, data={
        "symptom": "cough", "severity": "4", "logged_on": date.today().isoformat(), "notes": "dry"})
    assert b"Cough" in r.data and b"dry" in r.data and count("symptom_logs") == 1
    client.get("/logout")
    signup(client, email="bob@example.com", name="Bob")
    assert client.get(f"/symptoms/{entry_id}/edit").status_code == 404
    assert client.post(f"/symptoms/{entry_id}/delete").status_code == 404
    client.get("/logout")
    client.post("/login", data={"email": "ann@example.com", "password": "secret1"})
    assert b"Entry deleted." in client.post(f"/symptoms/{entry_id}/delete", follow_redirects=True).data
    assert count("symptom_logs") == 0


def test_severe_symptom_shows_emergency_warning(client):
    signup(client)
    assert b"emergency" not in log_symptom(client, severity="2").data
    assert b"emergency" in log_symptom(client, symptom="chest_pain", severity="5").data


# ================= profile =================
def test_update_profile_and_password(client):
    signup(client)
    r = client.post("/profile", data={"full_name": "Ann Smith", "email": "ann2@example.com",
                                      "phone": "123", "new_password": "newpass1"}, follow_redirects=True)
    assert b"Profile updated." in r.data and b"Ann Smith" in r.data
    client.get("/logout")
    r = client.post("/login", data={"email": "ann2@example.com", "password": "newpass1"},
                    follow_redirects=True)
    assert b"Welcome, Ann" in r.data


def test_profile_email_must_be_unique(client):
    signup(client, email="bob@example.com", name="Bob")
    client.get("/logout")
    signup(client)
    r = client.post("/profile", data={"full_name": "Ann", "email": "bob@example.com", "phone": "1"})
    assert b"already registered" in r.data


def test_delete_account_removes_everything_of_the_patient(client):
    signup(client)
    book(client)
    log_symptom(client)
    client.post("/cart/add/1")
    client.post("/checkout", data={"address": "somewhere"})
    r = client.post("/profile/delete", follow_redirects=True)
    assert b"account was deleted" in r.data
    for table in ("patients", "appointments", "symptom_logs", "orders", "order_items"):
        assert count(table) == 0, table


# ================= languages, logo, security =================
def test_language_switch(client):
    assert b"Log in" in client.get("/login").data
    client.get("/lang/ru")
    assert "Войти".encode() in client.get("/login").data
    client.get("/lang/uz")
    assert b"Kirish" in client.get("/login").data


def test_translations_are_complete():
    for lang in ("ru", "uz"):
        assert set(TEXT[lang]) == set(TEXT["en"]), lang
    import app as app_module
    needed = ({f"spec_{d[1]}" for d in db.DOCTORS} | {f"cat_{c}" for c in app_module.CATEGORIES}
              | {f"sym_{s}" for s in app_module.SYMPTOMS} | {f"day_{n}" for n in range(1, 8)}
              | {f"status_{s}" for s in ("placed", "cancelled")}
              | {f"msg_{m}" for m in ("not_working", "slot_taken", "no_stock")})
    assert needed <= set(TEXT["en"])
    assert {m[1] for m in db.MEDICINES} == set(app_module.CATEGORIES)


def test_every_page_renders_in_every_language(app, client):
    signup(client)
    book(client)
    log_symptom(client)
    client.post("/cart/add/1")
    client.post("/checkout", data={"address": "somewhere"})
    client.post("/cart/add/2")
    appt_id = db.query_one("SELECT id FROM appointments")["id"]
    for lang in ("en", "ru", "uz"):
        client.get(f"/lang/{lang}")
        for url in ("/home", "/doctors", "/appointments", "/profile", "/pharmacy",
                    "/pharmacy?category=baby", "/cart", "/orders", "/symptoms",
                    f"/book/1?date={future_day()}", f"/appointments/{appt_id}/edit"):
            assert client.get(url).status_code == 200, (lang, url)


def test_new_logo_is_served_and_used(client):
    r = client.get("/static/logo.svg")
    assert r.status_code == 200 and b"<svg" in r.data
    assert b"logo.svg" in client.get("/login").data


def test_csrf_blocks_posts_without_token(tmp_path, monkeypatch):
    monkeypatch.setenv("DB_BACKEND", "sqlite")
    monkeypatch.setenv("SQLITE_PATH", str(tmp_path / "csrf.db"))
    from app import create_app
    c = create_app({"TESTING": True}).test_client()  # CSRF stays on
    assert c.post("/login", data={"email": "a@a.com", "password": "x"}).status_code == 400


def test_doctor_side_is_removed(client):
    """Only clients can sign in. Doctors are just a list to book from."""
    assert client.post("/login", data={"email": "aziz@medicare.uz", "password": "doctor123"}).status_code == 200
    signup(client)
    assert client.get("/doctor").status_code == 404
    assert b"Doctor panel" not in client.get("/home").data


# ================= v4: smart features =================
def test_earliest_slot_matches_brute_force_and_skips_taken_times(client):
    signup(client)
    doctors = db.query("SELECT * FROM doctors")
    result = logic.earliest_slots(doctors)
    for doc in doctors:  # compare with the slow, obvious way
        expected = None
        for i in range(15):
            d = date.today() + timedelta(days=i)
            free = logic.free_slots(doc, d)
            if free:
                expected = (d.isoformat(), free[0])
                break
        assert result[doc["id"]] == expected, doc["name"]
    first = result[1]
    book(client, day=first[0], time=first[1])           # take Dr. Aziz's earliest time
    assert logic.earliest_slots(doctors)[1] != first     # ...the next one is now offered


def test_doctors_page_has_one_click_quick_book(client):
    signup(client)
    date_, time_ = logic.earliest_slots(db.query("SELECT * FROM doctors"))[1]
    page = client.get("/doctors").data
    assert b"Next free" in page and f"date={date_}&amp;time={time_}".encode() in page
    booking = client.get(f"/book/1?date={date_}&time={time_}").data
    assert f'value="{time_}" checked'.encode() in booking  # the time is already selected
    r = client.post("/book/1", data={"date": date_, "time": time_}, follow_redirects=True)
    assert b"Appointment booked!" in r.data


def test_health_index():
    today = date.today().isoformat()
    old = (date.today() - timedelta(days=20)).isoformat()
    assert logic.health_index([]) == 100
    assert logic.health_index([{"logged_on": today, "severity": 4}]) == 84      # recent: x4
    assert logic.health_index([{"logged_on": (date.today() - timedelta(days=5)).isoformat(),
                                "severity": 4}]) == 92                          # older: x2
    assert logic.health_index([{"logged_on": old, "severity": 5}]) == 100       # too old: ignored
    assert logic.health_index([{"logged_on": today, "severity": 5}] * 9) == 0   # never below 0


def test_dashboard_shows_score_stats_and_activity(client):
    signup(client)
    page = client.get("/home").data
    assert b"Book your first visit" in page and b">100<" in page and b"Nothing here yet" in page
    log_symptom(client, "fever", "4")
    log_symptom(client, "cough", "3")
    book(client)
    client.post("/cart/add/1")
    client.post("/checkout", data={"address": "somewhere"})
    page = client.get("/home").data
    assert b">72<" in page                                   # 100 - (4+3)*4
    assert b"Fever" in page and b"Cough" in page and b"Order #1" in page and b"Add to calendar" in page


def test_calendar_export_ics(client):
    signup(client)
    day = future_day()
    book(client, day=day, time="14:00", reason="Cough, fever; since monday")
    appt_id = db.query_one("SELECT id FROM appointments")["id"]
    r = client.get(f"/appointments/{appt_id}.ics")
    text = r.get_data(as_text=True)
    assert r.status_code == 200 and r.mimetype == "text/calendar"
    assert "attachment" in r.headers["Content-Disposition"]
    assert f"DTSTART:{day.replace('-', '')}T140000" in text and f"DTEND:{day.replace('-', '')}T150000" in text
    assert "SUMMARY:MediCare: Dr. Aziz Karimov" in text and r"Cough\, fever\; since monday" in text
    client.get("/logout")
    signup(client, email="bob@example.com", name="Bob")
    assert client.get(f"/appointments/{appt_id}.ics").status_code == 404  # not Bob's


def test_month_calendar(client):
    signup(client)
    day = future_day(40)  # likely next month or the one after
    book(client, day=day, time="11:00")
    d = date.fromisoformat(day)
    page = client.get(f"/appointments?month={d.strftime('%Y-%m')}").data
    assert f"{d.year}".encode() in page and b'class="ev"' in page and b"11:00 Aziz Karimov" in page
    page = client.get("/appointments?month=2030-01").data
    assert b"January 2030" in page and b'class="ev"' not in page
    for junk in ("garbage", "2026-13", "0000-01", "99999-1"):
        assert client.get(f"/appointments?month={junk}").status_code == 200  # falls back safely


def test_global_search_api(client):
    assert client.get("/api/search?q=x").status_code == 302  # login required
    signup(client)
    titles = lambda q: [r["title"] for r in client.get(f"/api/search?q={q}").get_json()]
    assert "Dashboard" in titles("") and "Pharmacy" in titles("pharm")
    assert "Dr. Dilnoza Rakhimova" in titles("dilnoza")
    assert "Dr. Dilnoza Rakhimova" in titles("cardio")            # by specialty
    assert "Vitamin C 1000 mg" in titles("vitamin")
    assert "Paracetamol 500 mg" in titles("pain")                  # by category
    assert titles("zzzzzz") == []
    client.get("/lang/ru")
    assert "Dr. Dilnoza Rakhimova" in titles("кардиолог")          # search follows the language
    assert len(client.get("/api/search?q=a").get_json()) <= 12
    hit = [r for r in client.get("/api/search?q=dilnoza").get_json()][0]
    assert hit["url"] == "/book/2"


def test_symptom_care_plan_links_doctor_slot_and_medicines(client):
    signup(client)
    page = log_symptom(client, "headache", "3").data
    assert b"Suggested care" in page and b"Earliest visit" in page and b"Dr. Jasur Ibragimov" in page
    assert b"Book this time" in page and b"Pharmacy picks" in page and b"Paracetamol" in page
    assert b"Not medical advice" in page
    page = log_symptom(client, "chest_pain", "3").data              # no self-medication for chest pain
    assert b"Cardiologist" in page and b"Pharmacy picks" not in page
    # adding a suggested medicine works straight from the care plan
    log_symptom(client, "cough", "2")
    r = client.post("/cart/add/7", follow_redirects=True)
    assert b"Added to cart." in r.data


def test_desktop_shell_and_palette(client):
    page = client.get("/login").data
    assert b"auth-hero" in page and b"Book in seconds" in page and b'id="palette"' not in page
    signup(client)
    page = client.get("/home").data
    for marker in (b'class="side"', b'id="open-search"', b'id="palette"', b'id="theme-btn"', b"Ctrl K"):
        assert marker in page, marker
    assert client.get("/login").status_code == 302  # logged-in users skip the login page
    assert client.get("/signup").status_code == 302


def test_fever_suggests_fever_reducers_not_cold_remedies(client):
    signup(client)
    page = log_symptom(client, "fever", "3").data
    assert b"Paracetamol" in page and b"Throat lozenges" not in page


def test_clean_address_no_login_or_home_in_the_url(client):
    r = client.get("/")
    assert r.status_code == 200 and b"Log in" in r.data            # login page is served at '/', no redirect
    r = client.post("/", data={"email": "nobody@x.com", "password": "bad"})
    assert r.status_code == 200 and b"Wrong email or password" in r.data
    signup(client)
    client.get("/logout")
    r = client.post("/", data={"email": "ann@example.com", "password": "secret1"})
    assert r.status_code == 302 and r.headers["Location"].endswith("/")  # back to '/', not '/home'
    assert b"Welcome, Ann" in client.get("/").data                  # the dashboard lives at '/' too
    assert client.get("/logout", follow_redirects=False).headers["Location"].endswith("/")

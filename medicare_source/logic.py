"""Business rules. Anything that changes several rows runs inside ONE database transaction,
so it either fully succeeds or leaves the database untouched."""
from datetime import date, datetime, timedelta, timezone

import db

SLOTS = ["09:00", "10:00", "11:00", "12:00", "14:00", "15:00", "16:00", "17:00"]
MAX_DAYS_AHEAD = 60


class Rejected(Exception):
    """A business rule said no. `key` is the translation key of the message to show."""

    def __init__(self, key, extra=""):
        super().__init__(key)
        self.key = key
        self.extra = extra


# ---------- appointment booking ----------
def parse_date(text):
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except (ValueError, TypeError):
        return None


def date_error(d, doctor):
    """Message key if this doctor can't be booked on date d, else None."""
    if d is None:
        return "msg_pick_date"
    today = date.today()
    if d < today or d > today + timedelta(days=MAX_DAYS_AHEAD):
        return "msg_bad_date"
    if str(d.isoweekday()) not in doctor["work_days"]:
        return "msg_not_working"
    return None


def free_slots(doctor, d, ignore_id=None, tx=None):
    """Only the times that are still free for this doctor on this date."""
    if date_error(d, doctor):
        return []
    run = tx.query if tx else db.query
    rows = run("SELECT id, appt_time FROM appointments WHERE doctor_id = %s AND appt_date = %s",
               (doctor["id"], d.isoformat()))
    taken = {r["appt_time"] for r in rows if r["id"] != ignore_id}
    now = datetime.now().strftime("%H:%M")
    return [s for s in SLOTS if s not in taken and not (d == date.today() and s <= now)]


def save_appointment(patient_id, doctor, d, slot, reason, appt_id=None):
    """Create (appt_id=None) or reschedule an appointment. Raises Rejected."""
    err = date_error(d, doctor)
    if err:
        raise Rejected(err)
    try:
        with db.transaction() as tx:
            # Lock the doctor's row: bookings for one doctor now happen one at a time,
            # so two patients can never both see the same slot as free.
            tx.query_one("SELECT id FROM doctors WHERE id = %s", (doctor["id"],), lock=True)
            if slot not in free_slots(doctor, d, appt_id, tx):
                raise Rejected("msg_slot_taken")
            if appt_id:
                own = tx.query_one("SELECT id FROM appointments WHERE id = %s AND patient_id = %s",
                                   (appt_id, patient_id), lock=True)
                if not own:
                    raise Rejected("msg_not_found")
                tx.execute("UPDATE appointments SET appt_date = %s, appt_time = %s, reason = %s "
                           "WHERE id = %s", (d.isoformat(), slot, reason, appt_id))
            else:
                tx.execute("INSERT INTO appointments (patient_id, doctor_id, appt_date, appt_time, "
                           "reason) VALUES (%s, %s, %s, %s, %s)",
                           (patient_id, doctor["id"], d.isoformat(), slot, reason))
    except db.INTEGRITY:  # last line of defence: the UNIQUE key in the database
        raise Rejected("msg_slot_taken")


# ---------- smart features ----------
def earliest_slots(doctors, horizon=14):
    """Next free (date, time) for every doctor within `horizon` days. One query for all doctors."""
    today = date.today()
    rows = db.query("SELECT doctor_id, appt_date, appt_time FROM appointments "
                    "WHERE appt_date >= %s AND appt_date <= %s",
                    (today.isoformat(), (today + timedelta(days=horizon)).isoformat()))
    taken = {(r["doctor_id"], r["appt_date"], r["appt_time"]) for r in rows}
    now = datetime.now().strftime("%H:%M")
    result = {}
    for doc in doctors:
        for i in range(horizon + 1):
            d = today + timedelta(days=i)
            if str(d.isoweekday()) not in doc["work_days"]:
                continue
            free = [s for s in SLOTS if (doc["id"], d.isoformat(), s) not in taken
                    and not (i == 0 and s <= now)]
            if free:
                result[doc["id"]] = (d.isoformat(), free[0])
                break
    return result


def health_index(logs, today=None):
    """0-100 score from the last 7 days of symptom logs (100 = no symptoms). Indicative only."""
    today = today or date.today()
    penalty = 0
    for log in logs:
        age = (today - date.fromisoformat(log["logged_on"])).days
        if 0 <= age < 7:
            penalty += log["severity"] * (4 if age <= 2 else 2)  # recent symptoms weigh more
    return max(0, 100 - penalty)


def ics_file(appt, doctor_name):
    """An .ics calendar entry (opens in Google/Outlook/Apple Calendar) for one appointment."""
    start = datetime.strptime(f"{appt['appt_date']} {appt['appt_time']}", "%Y-%m-%d %H:%M")
    fmt = "%Y%m%dT%H%M%S"
    esc = lambda text: text.replace("\\", "\\\\").replace(",", "\\,").replace(";", "\\;").replace("\n", " ")
    return "\r\n".join([
        "BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//MediCare//EN", "BEGIN:VEVENT",
        f"UID:medicare-appointment-{appt['id']}@medicare",
        f"DTSTAMP:{datetime.now(timezone.utc).strftime(fmt)}Z",
        f"DTSTART:{start.strftime(fmt)}", f"DTEND:{(start + timedelta(hours=1)).strftime(fmt)}",
        f"SUMMARY:{esc('MediCare: ' + doctor_name)}",
        f"DESCRIPTION:{esc(appt.get('reason') or '')}",
        "END:VEVENT", "END:VCALENDAR", ""])


# ---------- pharmacy orders ----------
def place_order(patient_id, cart, address):
    """cart = {medicine_id: qty}. Checks stock, creates the order and lowers stock - together."""
    with db.transaction() as tx:
        lines, total = [], 0
        for med_id, qty in sorted(cart.items()):  # same lock order every time -> no deadlocks
            med = tx.query_one("SELECT id, name, price, stock FROM medicines WHERE id = %s",
                               (med_id,), lock=True)
            if not med:
                continue
            if med["stock"] < qty:
                raise Rejected("msg_no_stock", med["name"])
            lines.append((med, qty))
            total += med["price"] * qty
        if not lines:
            raise Rejected("cart_empty")
        order_id = tx.execute("INSERT INTO orders (patient_id, total, address) VALUES (%s, %s, %s)",
                              (patient_id, total, address))
        for med, qty in lines:
            tx.execute("INSERT INTO order_items (order_id, medicine_id, qty, price) "
                       "VALUES (%s, %s, %s, %s)", (order_id, med["id"], qty, med["price"]))
            tx.execute("UPDATE medicines SET stock = stock - %s WHERE id = %s", (qty, med["id"]))
        return order_id


def cancel_order(patient_id, order_id):
    """Cancel a placed order and put the medicines back in stock - together."""
    with db.transaction() as tx:
        order = tx.query_one("SELECT id FROM orders WHERE id = %s AND patient_id = %s "
                             "AND status = 'placed'", (order_id, patient_id), lock=True)
        if not order:
            raise Rejected("msg_not_found")
        items = tx.query("SELECT medicine_id, qty FROM order_items WHERE order_id = %s "
                         "ORDER BY medicine_id", (order_id,))
        for item in items:
            tx.execute("UPDATE medicines SET stock = stock + %s WHERE id = %s",
                       (item["qty"], item["medicine_id"]))
        tx.execute("UPDATE orders SET status = 'cancelled' WHERE id = %s", (order_id,))

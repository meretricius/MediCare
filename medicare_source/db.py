"""Tiny database layer.

Production: MySQL through PyMySQL.
Tests:      set DB_BACKEND=sqlite (same SQL, no MySQL server needed).

query() / query_one() / execute()  -> one statement, committed immediately.
transaction()                       -> several statements that succeed or fail together.
"""
import os
import sqlite3
from contextlib import contextmanager
from datetime import date, datetime
from decimal import Decimal


try:
    import pymysql
    INTEGRITY = (sqlite3.IntegrityError, pymysql.IntegrityError)
except ImportError:  # only happens when running the tests without PyMySQL
    pymysql = None
    INTEGRITY = (sqlite3.IntegrityError,)

HERE = os.path.dirname(os.path.abspath(__file__))
ENV_FILE = os.path.join(HERE, ".env")


def load_env_file(path=ENV_FILE):
    """Read KEY=VALUE lines from .env into the environment (real environment variables win)."""
    if not os.path.exists(path):
        return
    with open(path, encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, value = line.split("=", 1)
                os.environ.setdefault(key.strip(), value.strip().strip('"'))


def save_setting(key, value, path=ENV_FILE):
    """Write KEY=VALUE into .env (replacing an old value) and use it right away."""
    lines = []
    if os.path.exists(path):
        with open(path, encoding="utf-8") as f:
            lines = [l.rstrip("\n") for l in f if not l.strip().startswith(key + "=")]
    lines.append(f"{key}={value}")
    with open(path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")
    os.environ[key] = value


load_env_file()

DOCTORS = [  # (name, specialty, rating, years, working weekdays 1=Mon..7=Sun)
    ("Dr. Aziz Karimov", "general", 4.8, 12, "12345"),
    ("Dr. Dilnoza Rakhimova", "cardiology", 4.9, 15, "135"),
    ("Dr. Sardor Yusupov", "dermatology", 4.7, 8, "246"),
    ("Dr. Malika Tursunova", "pediatrics", 4.9, 10, "123456"),
    ("Dr. Jasur Ibragimov", "neurology", 4.6, 14, "1245"),
    ("Dr. Nodira Saidova", "ent", 4.5, 7, "3456"),
    ("Dr. Bekzod Alimov", "dentistry", 4.7, 9, "12345"),
    ("Dr. Gulnora Hasanova", "orthopedics", 4.4, 11, "2346"),
]

MEDICINES = [  # (name, category, price in UZS, stock)
    ("Paracetamol 500 mg", "pain", 6000, 120), ("Ibuprofen 200 mg", "pain", 14000, 80),
    ("Diclofenac gel 30 g", "pain", 22000, 40), ("No-Spa 40 mg", "pain", 25000, 60),
    ("Saline nasal spray", "cold", 18000, 70), ("Throat lozenges", "cold", 15000, 90),
    ("Cough syrup 100 ml", "cold", 28000, 50), ("Antiviral tablets", "cold", 45000, 35),
    ("Vitamin C 1000 mg", "vitamins", 35000, 60), ("Vitamin D3 2000 IU", "vitamins", 48000, 45),
    ("Multivitamin 60 tabs", "vitamins", 85000, 30), ("Omega-3 capsules", "vitamins", 90000, 25),
    ("Moisturizing cream", "skin", 45000, 40), ("Sunscreen SPF 50", "skin", 70000, 30),
    ("Antiseptic cream", "skin", 16000, 55),
    ("Activated charcoal", "stomach", 7000, 100), ("Probiotic 20 caps", "stomach", 65000, 35),
    ("Antacid chewables", "stomach", 18000, 60), ("Oral rehydration salts", "stomach", 9000, 80),
    ("Bandage roll", "firstaid", 5000, 100), ("Antiseptic solution", "firstaid", 12000, 70),
    ("Adhesive plasters", "firstaid", 8000, 90), ("Digital thermometer", "firstaid", 55000, 20),
    ("Baby paracetamol syrup", "baby", 24000, 40), ("Diaper rash cream", "baby", 32000, 35),
    ("Baby saline drops", "baby", 20000, 45),
]


def use_sqlite():
    return os.getenv("DB_BACKEND", "mysql") == "sqlite"


def db_name():
    return os.getenv("DB_NAME", "medicare")


def connect(with_db=True):
    if use_sqlite():
        conn = sqlite3.connect(os.getenv("SQLITE_PATH", "medicare.db"))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        return conn
    return pymysql.connect(
        host=os.getenv("DB_HOST", "localhost"),
        port=int(os.getenv("DB_PORT", "3306")),
        user=os.getenv("DB_USER", "root"),
        password=os.getenv("DB_PASSWORD", ""),
        database=db_name() if with_db else None,
        charset="utf8mb4",
        cursorclass=pymysql.cursors.DictCursor,
    )


def _clean(row):
    """Turn a DB row into a plain dict with template friendly values."""
    out = {}
    for key, value in dict(row).items():
        if isinstance(value, (date, datetime)):
            value = value.isoformat()
        elif isinstance(value, Decimal):
            value = float(value)
        out[key] = value
    return out


def _do(cur, sql, args, mode, lock=False):
    if use_sqlite():
        sql = sql.replace("%s", "?")
    elif lock:
        sql += " FOR UPDATE"  # MySQL row lock until the transaction ends
    cur.execute(sql, args)
    if mode == "all":
        return [_clean(r) for r in cur.fetchall()]
    if mode == "one":
        row = cur.fetchone()
        return _clean(row) if row else None
    return cur.lastrowid


def _single(sql, args, mode):
    conn = connect()
    try:
        result = _do(conn.cursor(), sql, args, mode)
        conn.commit()
        return result
    finally:
        conn.close()


def query(sql, args=()):
    """SELECT many rows -> list of dicts."""
    return _single(sql, args, "all")


def query_one(sql, args=()):
    """SELECT one row -> dict or None."""
    return _single(sql, args, "one")


def execute(sql, args=()):
    """INSERT / UPDATE / DELETE -> last inserted id."""
    return _single(sql, args, "write")


class Tx:
    """Statements run inside one transaction. Pass lock=True to a SELECT to lock the rows."""

    def __init__(self, conn):
        self.cur = conn.cursor()

    def query(self, sql, args=(), lock=False):
        return _do(self.cur, sql, args, "all", lock)

    def query_one(self, sql, args=(), lock=False):
        return _do(self.cur, sql, args, "one", lock)

    def execute(self, sql, args=()):
        return _do(self.cur, sql, args, "write")


@contextmanager
def transaction():
    """with db.transaction() as tx: ...   Commits at the end, rolls back on ANY exception."""
    conn = connect()
    try:
        if use_sqlite():
            conn.execute("BEGIN IMMEDIATE")  # take the write lock now, like SELECT .. FOR UPDATE
        yield Tx(conn)
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db():
    """Create the database, tables and sample data (safe to call on every start)."""
    if not use_sqlite():
        conn = connect(with_db=False)
        try:
            conn.cursor().execute(
                f"CREATE DATABASE IF NOT EXISTS `{db_name()}` CHARACTER SET utf8mb4")
            conn.commit()
        finally:
            conn.close()

    with open(os.path.join(HERE, "schema.sql"), encoding="utf-8") as f:
        # drop comment lines first, so a ';' inside a comment can never split a statement
        schema = "\n".join(l for l in f.read().splitlines() if not l.strip().startswith("--"))
    if use_sqlite():  # translate the few MySQL-only words
        schema = schema.replace("INT AUTO_INCREMENT PRIMARY KEY",
                                "INTEGER PRIMARY KEY AUTOINCREMENT")
        schema = schema.replace("ENGINE=InnoDB DEFAULT CHARSET=utf8mb4", "")

    conn = connect()
    try:
        cur = conn.cursor()
        for statement in schema.split(";"):
            if statement.strip():
                cur.execute(statement)
        conn.commit()
    finally:
        conn.close()

    if query_one("SELECT COUNT(*) AS n FROM doctors")["n"] == 0:
        for name, spec, rating, years, days in DOCTORS:
            execute("INSERT INTO doctors (name, specialty, rating, experience, work_days) "
                    "VALUES (%s, %s, %s, %s, %s)", (name, spec, rating, years, days))
    if query_one("SELECT COUNT(*) AS n FROM medicines")["n"] == 0:
        for name, category, price, stock in MEDICINES:
            execute("INSERT INTO medicines (name, category, price, stock) VALUES (%s, %s, %s, %s)",
                    (name, category, price, stock))

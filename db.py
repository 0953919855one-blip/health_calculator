"""SQLite 儲存層：使用者帳號（PBKDF2 雜湊密碼）與健康紀錄。"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

DB_PATH = Path(os.environ.get("HEALTH_DB", Path(__file__).parent / "data" / "health.db"))
_ITERATIONS = 200_000

RECORD_COLUMNS = [
    ("weight", "體重(kg)"),
    ("bmi", "BMI"),
    ("waist", "腰圍(cm)"),
    ("sbp", "SBP"),
    ("dbp", "DBP"),
    ("fpg", "FPG"),
    ("tg", "TG"),
    ("hdl", "HDL-C"),
    ("abnormal", "異常項數"),
    ("score", "健康分數"),
]


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with closing(_connect()) as conn, conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS users (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                username TEXT UNIQUE NOT NULL,
                salt TEXT NOT NULL,
                pw_hash TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS records (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
                ts TEXT NOT NULL,
                weight REAL, bmi REAL, waist REAL,
                sbp INTEGER, dbp INTEGER, fpg REAL, tg REAL, hdl REAL,
                abnormal INTEGER, score INTEGER
            );
            CREATE INDEX IF NOT EXISTS idx_records_user ON records(user_id, ts);
            """
        )


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITERATIONS).hex()


def register(username: str, password: str) -> tuple[bool, str]:
    username = username.strip()
    if not re.fullmatch(r"[A-Za-z0-9_\-\.]{3,32}", username):
        return False, "帳號需為 3~32 字元的英數字、底線、減號或點。"
    if len(password) < 8:
        return False, "密碼至少需要 8 個字元。"
    salt = secrets.token_hex(16)
    try:
        with closing(_connect()) as conn, conn:
            conn.execute(
                "INSERT INTO users (username, salt, pw_hash, created_at) VALUES (?, ?, ?, ?)",
                (username, salt, _hash(password, salt), datetime.now().isoformat(timespec="seconds")),
            )
    except sqlite3.IntegrityError:
        return False, "此帳號已被使用。"
    return True, "註冊成功，請登入。"


def authenticate(username: str, password: str) -> int | None:
    """驗證成功回傳 user_id，失敗回傳 None。"""
    with closing(_connect()) as conn:
        row = conn.execute("SELECT id, salt, pw_hash FROM users WHERE username = ?", (username.strip(),)).fetchone()
    if row is None:
        # 對不存在的帳號也做一次雜湊，避免用時間差判斷帳號是否存在
        _hash(password, "00" * 16)
        return None
    return row["id"] if hmac.compare_digest(_hash(password, row["salt"]), row["pw_hash"]) else None


def add_record(user_id: int, rec: dict) -> None:
    cols = [c for c, _ in RECORD_COLUMNS]
    with closing(_connect()) as conn, conn:
        conn.execute(
            f"INSERT INTO records (user_id, ts, {', '.join(cols)}) VALUES (?, ?, {', '.join('?' * len(cols))})",
            (user_id, datetime.now().strftime("%Y-%m-%d %H:%M"), *[rec[c] for c in cols]),
        )


def list_records(user_id: int) -> list[dict]:
    cols = [c for c, _ in RECORD_COLUMNS]
    with closing(_connect()) as conn:
        rows = conn.execute(
            f"SELECT ts, {', '.join(cols)} FROM records WHERE user_id = ? ORDER BY ts, id", (user_id,)
        ).fetchall()
    labels = dict(RECORD_COLUMNS)
    return [{"時間": r["ts"], **{labels[c]: r[c] for c in cols}} for r in rows]


def clear_records(user_id: int) -> None:
    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM records WHERE user_id = ?", (user_id,))

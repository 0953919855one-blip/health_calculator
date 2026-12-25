"""儲存層：若已設定 SUPABASE_URL 與 SUPABASE_KEY（環境變數或 Streamlit secrets），
則使用 Supabase Auth + PostgreSQL（搭配 RLS）；否則自動退回本機 SQLite。"""
import hashlib
import hmac
import os
import re
import secrets
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

import requests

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

# ───────────────────────── 設定讀取 ─────────────────────────
def _get_config() -> tuple[str, str]:
    url = os.environ.get("SUPABASE_URL", "").strip()
    key = os.environ.get("SUPABASE_KEY", "").strip()
    if not (url and key):
        try:
            import streamlit as st

            url = str(st.secrets.get("SUPABASE_URL", "")).strip()
            key = str(st.secrets.get("SUPABASE_KEY", "")).strip()
        except Exception:
            pass
    return url.rstrip("/"), key


def is_supabase() -> bool:
    url, key = _get_config()
    return bool(url and key)


def _sb_headers(access_token: str | None = None) -> dict[str, str]:
    _, key = _get_config()
    headers = {"apikey": key, "Content-Type": "application/json"}
    if access_token:
        headers["Authorization"] = f"Bearer {access_token}"
    return headers


# ───────────────────────── SQLite（本機退回方案） ─────────────────────────
DB_PATH = Path(os.environ.get("HEALTH_DB", Path(__file__).parent / "data" / "health.db"))
_ITERATIONS = 200_000


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def _hash(password: str, salt: str) -> str:
    return hashlib.pbkdf2_hmac("sha256", password.encode(), bytes.fromhex(salt), _ITERATIONS).hex()


# ───────────────────────── 公開介面 ─────────────────────────
def init_db() -> None:
    if is_supabase():
        return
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


def register(identifier: str, password: str) -> tuple[bool, str]:
    identifier = identifier.strip()
    if len(password) < 8:
        return False, "密碼至少需要 8 個字元。"

    if is_supabase():
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", identifier):
            return False, "請輸入有效的 Email 地址。"
        url, _ = _get_config()
        try:
            resp = requests.post(
                f"{url}/auth/v1/signup",
                headers=_sb_headers(),
                json={"email": identifier, "password": password},
                timeout=15,
            )
        except requests.RequestException as exc:
            return False, f"連線至資料庫失敗：{exc}"
        data = resp.json() if resp.content else {}
        if resp.status_code >= 400:
            msg = data.get("msg") or data.get("error_description") or data.get("message") or resp.text
            if "already" in str(msg).lower() or "registered" in str(msg).lower():
                return False, "此 Email 已被註冊。"
            return False, f"註冊失敗：{msg}"
        # 若專案開啟 Email 驗證，signup 不會立刻回傳 access_token
        if not data.get("access_token"):
            return True, "註冊成功！請先至信箱點擊驗證連結後再登入。"
        return True, "註冊成功，請登入。"

    if not re.fullmatch(r"[A-Za-z0-9_\-\.]{3,32}", identifier):
        return False, "帳號需為 3~32 字元的英數字、底線、減號或點。"
    salt = secrets.token_hex(16)
    try:
        with closing(_connect()) as conn, conn:
            conn.execute(
                "INSERT INTO users (username, salt, pw_hash, created_at) VALUES (?, ?, ?, ?)",
                (identifier, salt, _hash(password, salt), datetime.now().isoformat(timespec="seconds")),
            )
    except sqlite3.IntegrityError:
        return False, "此帳號已被使用。"
    return True, "註冊成功，請登入。"


def authenticate(identifier: str, password: str) -> dict | None:
    """驗證成功回傳 {'id': ..., 'name': ..., 'token': ...}，失敗回傳 None。"""
    identifier = identifier.strip()
    if is_supabase():
        url, _ = _get_config()
        try:
            resp = requests.post(
                f"{url}/auth/v1/token?grant_type=password",
                headers=_sb_headers(),
                json={"email": identifier, "password": password},
                timeout=15,
            )
        except requests.RequestException:
            return None
        if resp.status_code >= 400:
            return None
        data = resp.json()
        user = data.get("user") or {}
        token = data.get("access_token")
        if not (user.get("id") and token):
            return None
        return {"id": user["id"], "name": user.get("email") or identifier, "token": token}

    with closing(_connect()) as conn:
        row = conn.execute("SELECT id, salt, pw_hash FROM users WHERE username = ?", (identifier,)).fetchone()
    if row is None:
        _hash(password, "00" * 16)
        return None
    if not hmac.compare_digest(_hash(password, row["salt"]), row["pw_hash"]):
        return None
    return {"id": row["id"], "name": identifier, "token": None}


def add_record(user: dict, rec: dict) -> None:
    cols = [c for c, _ in RECORD_COLUMNS]
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    if is_supabase():
        url, _ = _get_config()
        payload = {"user_id": user["id"], "ts": ts, **{c: rec[c] for c in cols}}
        resp = requests.post(
            f"{url}/rest/v1/health_records",
            headers={**_sb_headers(user.get("token")), "Prefer": "return=minimal"},
            json=payload,
            timeout=15,
        )
        resp.raise_for_status()
        return

    with closing(_connect()) as conn, conn:
        conn.execute(
            f"INSERT INTO records (user_id, ts, {', '.join(cols)}) VALUES (?, ?, {', '.join('?' * len(cols))})",
            (user["id"], ts, *[rec[c] for c in cols]),
        )


def list_records(user: dict) -> list[dict]:
    cols = [c for c, _ in RECORD_COLUMNS]
    labels = dict(RECORD_COLUMNS)
    if is_supabase():
        url, _ = _get_config()
        select = ",".join(["ts", *cols])
        resp = requests.get(
            f"{url}/rest/v1/health_records?select={select}&order=created_at.asc,id.asc",
            headers=_sb_headers(user.get("token")),
            timeout=15,
        )
        resp.raise_for_status()
        return [{"時間": r["ts"], **{labels[c]: r[c] for c in cols}} for r in resp.json()]

    with closing(_connect()) as conn:
        rows = conn.execute(
            f"SELECT ts, {', '.join(cols)} FROM records WHERE user_id = ? ORDER BY ts, id", (user["id"],)
        ).fetchall()
    return [{"時間": r["ts"], **{labels[c]: r[c] for c in cols}} for r in rows]


def clear_records(user: dict) -> None:
    if is_supabase():
        url, _ = _get_config()
        resp = requests.delete(
            f"{url}/rest/v1/health_records?user_id=eq.{user['id']}",
            headers=_sb_headers(user.get("token")),
            timeout=15,
        )
        resp.raise_for_status()
        return

    with closing(_connect()) as conn, conn:
        conn.execute("DELETE FROM records WHERE user_id = ?", (user["id"],))

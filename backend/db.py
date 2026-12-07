# -*- coding: utf-8 -*-
from __future__ import annotations
import os
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

def data_dir() -> Path:
    """Resolved on every call so tests/processes can point at a temp store."""
    return Path(os.environ.get("LEATHERTAN_DATA") or "/data")


def db_path() -> Path:
    return data_dir() / "leathertan.sqlite3"


# Backwards-compatible module constants (snapshot at import time).
DATA = data_dir()
DB_PATH = db_path()

SCHEMA = """
CREATE TABLE IF NOT EXISTS raw_hide(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  hide_lot TEXT NOT NULL,
  species TEXT NOT NULL,
  wet_kg REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS lime_unhair(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  lime_no TEXT NOT NULL,
  hide_lot TEXT NOT NULL,
  lime_pct REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS pickle_bath(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  pickle_no TEXT NOT NULL,
  hide_lot TEXT NOT NULL,
  ph REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS tan_drum(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  drum_no TEXT NOT NULL,
  hide_lot TEXT NOT NULL,
  chrome_pct REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS neutral_retan(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  neut_no TEXT NOT NULL,
  drum_no TEXT NOT NULL,
  retan_pct REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS dye_fatliquor(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  dye_no TEXT NOT NULL,
  drum_no TEXT NOT NULL,
  fat_pct REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS dry_set(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  dry_no TEXT NOT NULL,
  drum_no TEXT NOT NULL,
  moisture_pct REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS tan_cert(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cert_no TEXT NOT NULL,
  drum_no TEXT NOT NULL,
  grade REAL NOT NULL,
  status TEXT NOT NULL,
  note TEXT,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT
);
CREATE TABLE IF NOT EXISTS cert_edge(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cert_id INTEGER NOT NULL,
  ref TEXT,
  chrome_slot TEXT,            -- 铬滴定摘要边
  pickle_slot TEXT,            -- 浸酸封口令边
  dry_slot TEXT,               -- 干燥含水裁边
  outbound INTEGER NOT NULL DEFAULT 0,        -- 外发集合
  main_signature_unchanged INTEGER NOT NULL DEFAULT 1,
  actor TEXT,
  created_at TEXT,
  updated_at TEXT,
  UNIQUE(cert_id)
);
CREATE TABLE IF NOT EXISTS cert_shadow(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cert_id INTEGER NOT NULL,
  ref TEXT,
  intent TEXT,                 -- 抬证心愿
  state TEXT NOT NULL,         -- pending / materialized / empty / history
  box_ref TEXT,                -- 旁路账册物化证匣意图
  actor TEXT,
  session TEXT,
  created_at TEXT
);
CREATE TABLE IF NOT EXISTS cert_lift(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  cert_id INTEGER NOT NULL,
  ref TEXT NOT NULL,
  form TEXT,
  actor TEXT,
  session TEXT,
  created_at TEXT,
  UNIQUE(ref)                  -- 同卷抬证只留一笔
);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  username TEXT UNIQUE NOT NULL,
  password TEXT NOT NULL,
  role TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS audit_log(
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  table_name TEXT, row_id INTEGER, action TEXT, detail TEXT, actor TEXT, created_at TEXT
);
"""


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def connect(timeout: float = 15.0) -> sqlite3.Connection:
    d = data_dir()
    d.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(db_path(), timeout=timeout)
    conn.row_factory = sqlite3.Row
    # WAL + NORMAL keeps DDL fast on slow (WSL / bind-mount) filesystems while
    # still giving readers snapshot isolation and writers a single lock.
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA synchronous=NORMAL")
    except sqlite3.OperationalError:
        pass
    return conn


def immediate_transaction(conn: sqlite3.Connection):
    """BEGIN IMMEDIATE serialises writers across connections/processes.

    Used by write gates that must be check-then-insert safe (e.g. cert lift
    contention: two terminals grabbing the same roll leaves exactly one entry).
    """
    conn.isolation_level = None  # autocommit; we drive BEGIN/COMMIT ourselves
    conn.execute("BEGIN IMMEDIATE")
    return conn


def ensure_db() -> None:
    with connect() as conn:
        conn.executescript(SCHEMA)
        conn.commit()


def audit(table: str, row_id: int, action: str, detail: str, actor: str) -> None:
    with connect() as conn:
        conn.execute(
            "INSERT INTO audit_log(table_name, row_id, action, detail, actor, created_at) VALUES (?,?,?,?,?,?)",
            (table, row_id, action, detail, actor, now_iso()),
        )
        conn.commit()

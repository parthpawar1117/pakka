"""The insurer's claim store. SQLite, one file."""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing
from datetime import datetime
from pathlib import Path

STATUSES = ("New", "Surveyor assigned", "Closed")       # steps, never a decision


class Store:
    def __init__(self, path: Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._open()) as db, db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS claims(
                    ref TEXT PRIMARY KEY, received_at TEXT NOT NULL, status TEXT NOT NULL,
                    policy TEXT, vehicle TEXT, injury INTEGER, sample INTEGER NOT NULL DEFAULT 0, body TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS history(ref TEXT NOT NULL, at TEXT NOT NULL, status TEXT NOT NULL);
            """)

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def add(self, claim: dict, sample: bool = False) -> bool:
        """False when this reference is already here, so a resend is harmless."""
        now, f = datetime.now().isoformat(timespec="seconds"), claim["fields"]
        with closing(self._open()) as db, db:
            new = db.execute("INSERT OR IGNORE INTO claims VALUES(?,?,?,?,?,?,?,?)",
                             (claim["ref"], now, "New", f.get("policy"), f.get("vehicle"), bool(f.get("injury")),
                              sample, json.dumps(claim, ensure_ascii=False))).rowcount
            if new:
                db.execute("INSERT INTO history VALUES(?,?,?)", (claim["ref"], now, "New"))
        return bool(new)

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        return {**json.loads(r["body"]), "status": r["status"], "received_at": r["received_at"], "sample": bool(r["sample"])}

    def all(self) -> list[dict]:
        with closing(self._open()) as db:
            return [self._row(r) for r in db.execute("SELECT * FROM claims ORDER BY sample, received_at DESC, rowid DESC LIMIT 500")]

    def get(self, ref: str) -> dict | None:
        with closing(self._open()) as db:
            r = db.execute("SELECT * FROM claims WHERE ref=?", (ref,)).fetchone()
            if not r:
                return None
            steps = db.execute("SELECT at, status FROM history WHERE ref=? ORDER BY rowid", (ref,)).fetchall()
        return {**self._row(r), "history": [dict(s) for s in steps]}

    def move(self, ref: str, status: str) -> bool:
        with closing(self._open()) as db, db:
            if not db.execute("UPDATE claims SET status=? WHERE ref=?", (status, ref)).rowcount:
                return False
            db.execute("INSERT INTO history VALUES(?,?,?)", (ref, datetime.now().isoformat(timespec="seconds"), status))
        return True

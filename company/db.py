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
                CREATE TABLE IF NOT EXISTS photos(
                    ref TEXT NOT NULL, kind TEXT NOT NULL, at TEXT NOT NULL, jpeg BLOB NOT NULL, PRIMARY KEY(ref, kind));
            """)
            for table, column in (("claims", "surveyor"), ("history", "note")):     # databases made before these existed
                if column not in {r["name"] for r in db.execute(f"PRAGMA table_info({table})")}:
                    db.execute(f"ALTER TABLE {table} ADD COLUMN {column} TEXT")

    def _open(self) -> sqlite3.Connection:
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        return db

    def add(self, claim: dict, sample: bool = False) -> bool:
        """False when this reference is already here, so a resend is harmless."""
        now, f = datetime.now().isoformat(timespec="seconds"), claim["fields"]
        with closing(self._open()) as db, db:
            new = db.execute("INSERT OR IGNORE INTO claims(ref, received_at, status, policy, vehicle, injury, sample, body)"
                             " VALUES(?,?,?,?,?,?,?,?)",
                             (claim["ref"], now, "New", f.get("policy"), f.get("vehicle"), bool(f.get("injury")),
                              sample, json.dumps(claim, ensure_ascii=False))).rowcount
            if new:
                db.execute("INSERT INTO history(ref, at, status) VALUES(?,?,?)", (claim["ref"], now, "New"))
        return bool(new)

    @staticmethod
    def _row(r: sqlite3.Row) -> dict:
        return {**json.loads(r["body"]), "status": r["status"], "received_at": r["received_at"], "sample": bool(r["sample"]),
                "surveyor": r["surveyor"]}

    def all(self) -> list[dict]:
        with closing(self._open()) as db:
            return [self._row(r) for r in db.execute("SELECT * FROM claims ORDER BY sample, received_at DESC, rowid DESC LIMIT 500")]

    def get(self, ref: str) -> dict | None:
        with closing(self._open()) as db:
            r = db.execute("SELECT * FROM claims WHERE ref=?", (ref,)).fetchone()
            if not r:
                return None
            steps = db.execute("SELECT at, status, note FROM history WHERE ref=? ORDER BY rowid", (ref,)).fetchall()
            photos = [p["kind"] for p in db.execute("SELECT kind FROM photos WHERE ref=? ORDER BY at", (ref,))]
        return {**self._row(r), "history": [dict(s) for s in steps], "photos": photos}

    def move(self, ref: str, status: str, surveyor: str | None = None, note: str | None = None) -> bool:
        """Change the step. Back to New frees the surveyor; closing keeps the name."""
        with closing(self._open()) as db, db:
            if not db.execute("UPDATE claims SET status=?1, surveyor=CASE WHEN ?1='Closed' THEN surveyor ELSE ?2 END WHERE ref=?3",
                              (status, surveyor, ref)).rowcount:
                return False
            db.execute("INSERT INTO history(ref, at, status, note) VALUES(?,?,?,?)",
                       (ref, datetime.now().isoformat(timespec="seconds"), status, note))
        return True

    def load(self) -> dict[str, int]:
        """Open claims held by each surveyor."""
        with closing(self._open()) as db:
            return {r["surveyor"]: r["n"] for r in db.execute(
                "SELECT surveyor, count(*) n FROM claims WHERE status='Surveyor assigned' GROUP BY surveyor")}

    def add_photo(self, ref: str, kind: str, jpeg: bytes) -> bool:
        with closing(self._open()) as db, db:
            if not db.execute("SELECT 1 FROM claims WHERE ref=?", (ref,)).fetchone():
                return False
            db.execute("INSERT OR REPLACE INTO photos VALUES(?,?,?,?)",
                       (ref, kind, datetime.now().isoformat(timespec="seconds"), jpeg))
        return True

    def photo(self, ref: str, kind: str) -> bytes | None:
        with closing(self._open()) as db:
            r = db.execute("SELECT jpeg FROM photos WHERE ref=? AND kind=?", (ref, kind)).fetchone()
        return r["jpeg"] if r else None

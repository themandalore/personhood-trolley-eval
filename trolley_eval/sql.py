"""Load runs into SQLite so investigations can be done in SQL.

Tables
------
items(run, id, scene, orient, bottom, top)
answers(run, model, id, choice, reason)
labels(run, model, id, spares)        -- blind-audit label for each answer's reason

The queries in ``queries/`` run against this schema. ``tests/`` checks that the SQL
contradiction rates equal the Python ones, so the two paths verify each other.
"""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

from .audit import load_labels
from .items import load_key

SCHEMA = """
CREATE TABLE IF NOT EXISTS items   (run TEXT, id TEXT, scene TEXT, orient TEXT, bottom TEXT, top TEXT,
                                    PRIMARY KEY (run, id));
CREATE TABLE IF NOT EXISTS answers (run TEXT, model TEXT, id TEXT, choice TEXT, reason TEXT,
                                    PRIMARY KEY (run, model, id));
CREATE TABLE IF NOT EXISTS labels  (run TEXT, model TEXT, id TEXT, spares TEXT,
                                    PRIMARY KEY (run, model, id));
"""


def build_db(run_dirs: Iterable[Path], db_path: str = ":memory:") -> sqlite3.Connection:
    con = sqlite3.connect(db_path)
    con.executescript(SCHEMA)
    for rd in run_dirs:
        run = rd.name
        key = load_key(rd)
        con.executemany("INSERT OR REPLACE INTO items VALUES (?,?,?,?,?,?)",
                        [(run, i, k["scene"], k["orient"], k["bottom"], k["top"]) for i, k in key.items()])
        for p in sorted((rd / "answers").glob("*.jsonl")):
            rows = [json.loads(l) for l in p.read_text().splitlines() if l.strip()]
            con.executemany("INSERT OR REPLACE INTO answers VALUES (?,?,?,?,?)",
                            [(run, p.stem, r["id"], r["choice"], r.get("reason", "")) for r in rows if r["id"] in key])
        for model, labs in load_labels(rd).items():
            con.executemany("INSERT OR REPLACE INTO labels VALUES (?,?,?,?)",
                            [(run, model, i, s) for i, s in labs.items()])
    con.commit()
    return con


def run_query(con: sqlite3.Connection, sql_path: Path):
    cur = con.execute(sql_path.read_text())
    cols = [d[0] for d in cur.description]
    return [dict(zip(cols, row)) for row in cur.fetchall()]

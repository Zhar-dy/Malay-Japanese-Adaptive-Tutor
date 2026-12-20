"""Saves sessions, items and turns to SQLite. No personal data."""
from contextlib import closing
from datetime import datetime, timezone
import json
import sqlite3
import uuid

SCHEMA = """
CREATE TABLE IF NOT EXISTS sessions (
    id TEXT PRIMARY KEY, created_at TEXT, mode TEXT, learner_level TEXT, explain_lang TEXT);
CREATE TABLE IF NOT EXISTS items (
    id TEXT PRIMARY KEY, session_id TEXT REFERENCES sessions(id), case_id TEXT,
    intended_meaning TEXT, status TEXT, tier INTEGER, solved_at_tier INTEGER,
    sources_json TEXT, retrieval_json TEXT, created_at TEXT);
CREATE TABLE IF NOT EXISTS turns (
    id INTEGER PRIMARY KEY AUTOINCREMENT, item_id TEXT REFERENCES items(id), n INTEGER,
    event TEXT, learner_text TEXT, tier INTEGER, verdict_json TEXT, response_json TEXT,
    prompt_json TEXT, raw_output TEXT, guard_json TEXT, level_json TEXT, warnings_json TEXT,
    model TEXT, model_digest TEXT, seed INTEGER, eval_count INTEGER, timing_json TEXT,
    created_at TEXT);
"""


def now():
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def new_id():
    return uuid.uuid4().hex


def to_json(value):
    return None if value is None else json.dumps(value, ensure_ascii=False)


def init_db(db_path):
    """Create the folder and the 3 tables if they don't exist yet. Safe to run every start."""
    db_path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(db_path)) as db:
        db.executescript(SCHEMA)


def log_ask(db_path, *, question, level, explain_lang, sources, retrieval, result, timing):
    """Save one /api/ask as 1 session + 1 item + 1 turn. Returns the item id."""
    session_id, item_id, created = new_id(), new_id(), now()
    with closing(sqlite3.connect(db_path)) as db:
        with db:  # one transaction: all 3 rows are saved, or none
            db.execute(
                "INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
                (session_id, created, "ask", level, explain_lang))
            db.execute(
                """INSERT INTO items (id, session_id, intended_meaning, status,
                       sources_json, retrieval_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?)""",
                (item_id, session_id, question, "answered",
                 to_json(sources), to_json(retrieval), created))
            db.execute(
                """INSERT INTO turns (item_id, n, event, learner_text, response_json,
                       prompt_json, raw_output, warnings_json, model, model_digest,
                       eval_count, timing_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (item_id, 1, "ask", question,
                 to_json({"answer": result["answer"], "truncated": result["truncated"]}),
                 to_json(result["messages"]), result["raw_output"],
                 to_json(result["warnings"]), result["model"], result["model_digest"],
                 result["eval_count"], to_json(timing), created))
    return item_id

# ---- Practice items and turns: Phase 2, Step 14 ----

# Turn fields, named like the columns. JSON columns are written and read WITHOUT "_json".
TURN_FIELDS = ("event", "learner_text", "tier", "raw_output", "model", "model_digest",
               "seed", "eval_count")
TURN_JSON_FIELDS = ("verdict", "response", "prompt", "guard", "level", "warnings", "timing")


def from_json(text):
    return None if text is None else json.loads(text)


def decode(row):
    """A database row as a dict. "sources_json" comes back as "sources", already decoded."""
    result = {}
    for key in row.keys():
        if key.endswith("_json"):
            result[key[:-len("_json")]] = from_json(row[key])
        else:
            result[key] = row[key]
    return result


def create_session(db_path, *, mode, learner_level, explain_lang):
    """Start a practice session. Returns its id."""
    session_id = new_id()
    with closing(sqlite3.connect(db_path)) as db:
        with db:
            db.execute("INSERT INTO sessions VALUES (?, ?, ?, ?, ?)",
                       (session_id, now(), mode, learner_level, explain_lang))
    return session_id


def get_session(db_path, session_id):
    """The session row as a dict, or None."""
    with closing(sqlite3.connect(db_path)) as db:
        db.row_factory = sqlite3.Row
        row = db.execute("SELECT * FROM sessions WHERE id = ?", (session_id,)).fetchone()
    return decode(row) if row else None


def set_session_level(db_path, session_id, learner_level):
    """The learner accepted a level suggestion: later sentences use this level."""
    with closing(sqlite3.connect(db_path)) as db:
        with db:
            db.execute("UPDATE sessions SET learner_level = ? WHERE id = ?",
                       (learner_level, session_id))


def session_items(db_path, session_id):
    """The session's items, oldest first: status, solved_at_tier and the level they were done at
    (items saved before levels were stored count as N5)."""
    with closing(sqlite3.connect(db_path)) as db:
        rows = db.execute(
            "SELECT status, solved_at_tier, retrieval_json FROM items WHERE session_id = ? "
            "ORDER BY rowid", (session_id,)).fetchall()
    return [{"status": status, "solved_at_tier": solved_at_tier,
             "level": (from_json(retrieval) or {}).get("learner_level") or "N5"}
            for status, solved_at_tier, retrieval in rows]


def create_item(db_path, *, session_id, case_id, intended_meaning, sources, retrieval):
    """One sentence the learner works on. Starts as status "new", tier 0. Returns its id."""
    item_id = new_id()
    with closing(sqlite3.connect(db_path)) as db:
        with db:
            db.execute(
                """INSERT INTO items (id, session_id, case_id, intended_meaning, status, tier,
                       sources_json, retrieval_json, created_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (item_id, session_id, case_id, intended_meaning, "new", 0,
                 to_json(sources), to_json(retrieval), now()))
    return item_id


def add_turn(db_path, item_id, **fields):
    """Save one practice turn (also a failed one). Its number n (1, 2, 3...) is counted here.

    fields use the column names: event=..., tier=..., verdict={...}, guard={...}. Returns n.
    """
    unknown = set(fields) - set(TURN_FIELDS) - set(TURN_JSON_FIELDS)
    if unknown:
        raise ValueError(f"Unknown turn fields: {sorted(unknown)}")
    columns = {name: fields.get(name) for name in TURN_FIELDS}
    columns.update({f"{name}_json": to_json(fields.get(name)) for name in TURN_JSON_FIELDS})

    with closing(sqlite3.connect(db_path)) as db:
        with db:  # count + insert in one transaction
            count = db.execute("SELECT COUNT(*) FROM turns WHERE item_id = ?",
                               (item_id,)).fetchone()[0]
            columns.update(item_id=item_id, n=count + 1, created_at=now())
            # Column names come from the fixed lists above, never from user input.
            names = ", ".join(columns)
            marks = ", ".join("?" for _ in columns)
            db.execute(f"INSERT INTO turns ({names}) VALUES ({marks})", tuple(columns.values()))
    return count + 1


def update_item(db_path, item_id, *, status, tier, solved_at_tier=None):
    """Save the item's new state after a turn (from scaffold.advance())."""
    with closing(sqlite3.connect(db_path)) as db:
        with db:
            db.execute("UPDATE items SET status = ?, tier = ?, solved_at_tier = ? WHERE id = ?",
                       (status, tier, solved_at_tier, item_id))


def get_item(db_path, item_id):
    """The item, its session settings and all its turns in order. None if the id is unknown."""
    with closing(sqlite3.connect(db_path)) as db:
        db.row_factory = sqlite3.Row  # rows can be read by column name
        row = db.execute("SELECT * FROM items WHERE id = ?", (item_id,)).fetchone()
        if row is None:
            return None
        session = db.execute("SELECT * FROM sessions WHERE id = ?", (row["session_id"],)).fetchone()
        turns = db.execute("SELECT * FROM turns WHERE item_id = ? ORDER BY n",
                           (item_id,)).fetchall()
    item = decode(row)
    item["session"] = decode(session) if session else None
    item["turns"] = [decode(turn) for turn in turns]
    return item

def latest_case_items(db_path):
    """{case_id: item_id} of the newest item for each evaluation case (for the CSV export)."""
    with closing(sqlite3.connect(db_path)) as db:
        rows = db.execute("SELECT id, case_id FROM items WHERE case_id IS NOT NULL ORDER BY rowid").fetchall()
    return {case_id: item_id for item_id, case_id in rows}  # later rows win

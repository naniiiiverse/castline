"""Database layer: SQLite locally, Postgres (Neon/Supabase/Render) via DATABASE_URL.

Photos and proof documents are stored as BLOB/BYTEA in the `files.data` column so
they persist wherever the database lives, with permission checks unchanged.
"""
import os
import sqlite3

import psycopg2
from psycopg2.extras import RealDictCursor
from flask import current_app, g


def _schema(autoincrement, blob_type, pragma):
    return (pragma + """
CREATE TABLE IF NOT EXISTS users (
  id          INTEGER PRIMARY KEY %(pk)s,
  google_sub  TEXT NOT NULL UNIQUE,
  email       TEXT NOT NULL UNIQUE,
  name        TEXT NOT NULL DEFAULT '',
  role        TEXT CHECK(role IN ('model', 'agency', 'admin')),
  status      TEXT NOT NULL DEFAULT 'pending'
              CHECK(status IN ('pending', 'approved', 'rejected', 'banned')),
  created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS models (
  user_id      INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  dob          TEXT NOT NULL,
  area         TEXT NOT NULL,
  height_cm    INTEGER NOT NULL,
  hair         TEXT NOT NULL,
  experience   TEXT NOT NULL CHECK(experience IN ('Fresher', 'Experienced')),
  languages    TEXT NOT NULL DEFAULT '',
  categories   TEXT NOT NULL DEFAULT '[]',
  social       TEXT NOT NULL DEFAULT '',
  weight_kg    INTEGER,
  skin_tone    TEXT,
  video_url    TEXT NOT NULL DEFAULT '',
  intro        TEXT NOT NULL DEFAULT '',
  submitted_at INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS agencies (
  user_id        INTEGER PRIMARY KEY REFERENCES users(id) ON DELETE CASCADE,
  reg_number     TEXT NOT NULL,
  proof_file_id  INTEGER,
  website        TEXT NOT NULL DEFAULT '',
  social         TEXT NOT NULL DEFAULT '',
  contact_person TEXT NOT NULL,
  submitted_at   INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS files (
  id            INTEGER PRIMARY KEY %(pk)s,
  owner_id      INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  kind          TEXT NOT NULL CHECK(kind IN ('photo', 'proof')),
  filename      TEXT NOT NULL UNIQUE,
  content_type  TEXT NOT NULL,
  size_bytes    INTEGER NOT NULL,
  data          %(blob)s,
  status        TEXT NOT NULL DEFAULT 'pending'
                CHECK(status IN ('pending', 'approved', 'rejected')),
  created_at    INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS casting_calls (
  id          INTEGER PRIMARY KEY %(pk)s,
  agency_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  title       TEXT NOT NULL,
  shoot_date  TEXT NOT NULL,
  shoot_time  TEXT NOT NULL,
  area        TEXT NOT NULL,
  venue       TEXT NOT NULL,
  lead        TEXT NOT NULL,
  needed      INTEGER NOT NULL,
  last_date   TEXT NOT NULL,
  pay         TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'pending'
              CHECK(status IN ('pending', 'approved', 'rejected', 'removed')),
  created_at  INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS applications (
  id         INTEGER PRIMARY KEY %(pk)s,
  call_id    INTEGER NOT NULL REFERENCES casting_calls(id) ON DELETE CASCADE,
  model_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  status     TEXT NOT NULL DEFAULT 'applied'
             CHECK(status IN ('applied', 'shortlisted', 'selected', 'not selected')),
  created_at INTEGER NOT NULL,
  UNIQUE(call_id, model_id)
);
CREATE INDEX IF NOT EXISTS idx_apps_model ON applications(model_id, created_at);

CREATE TABLE IF NOT EXISTS application_log (
  id         INTEGER PRIMARY KEY %(pk)s,
  model_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  call_id    INTEGER NOT NULL REFERENCES casting_calls(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_apply_log ON application_log(model_id, created_at);

CREATE TABLE IF NOT EXISTS threads (
  id         INTEGER PRIMARY KEY %(pk)s,
  agency_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  model_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  created_at INTEGER NOT NULL,
  UNIQUE(agency_id, model_id)
);

CREATE TABLE IF NOT EXISTS messages (
  id         INTEGER PRIMARY KEY %(pk)s,
  thread_id  INTEGER NOT NULL REFERENCES threads(id) ON DELETE CASCADE,
  sender_id  INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  body       TEXT NOT NULL,
  created_at INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_messages_thread ON messages(thread_id, id);

CREATE TABLE IF NOT EXISTS reports (
  id          INTEGER PRIMARY KEY %(pk)s,
  reporter_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  target_id   INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  target_type TEXT NOT NULL DEFAULT 'user',
  call_id     INTEGER REFERENCES casting_calls(id) ON DELETE CASCADE,
  reason      TEXT NOT NULL,
  details     TEXT NOT NULL DEFAULT '',
  created_at  INTEGER NOT NULL,
  resolved    INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS rate_limits (
  key          TEXT PRIMARY KEY,
  window_start INTEGER NOT NULL,
  count        INTEGER NOT NULL DEFAULT 0
);
""" % {"pk": autoincrement, "blob": blob_type})


SCHEMA_SQLITE = _schema("AUTOINCREMENT", "BLOB", "PRAGMA foreign_keys = ON;\n")
SCHEMA_PG = _schema("BIGSERIAL", "BYTEA", "")


class _PgAdapter:
    """Give psycopg2 the same small execute/commit interface as sqlite3."""

    def __init__(self, connection):
        self._conn = connection

    def execute(self, sql, params=()):
        cur = self._conn.cursor(cursor_factory=RealDictCursor)
        cur.execute(sql.replace("?", "%s"), tuple(params))
        return cur

    def commit(self):
        self._conn.commit()

    def close(self):
        self._conn.close()


def _connect_pg(dsn):
    return psycopg2.connect(dsn) if "sslmode=" in dsn else psycopg2.connect(dsn, sslmode="require")


def get_db():
    if "db" not in g:
        dsn = current_app.config.get("DATABASE_URL")
        if dsn:
            g.db = _PgAdapter(_connect_pg(dsn))
        else:
            g.db = sqlite3.connect(current_app.config["DATABASE"])
            g.db.row_factory = sqlite3.Row
            g.db.execute("PRAGMA foreign_keys = ON")
    return g.db


def close_db(_error=None):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db(app):
    os.makedirs(app.config["DATA_DIR"], exist_ok=True)
    dsn = app.config.get("DATABASE_URL")
    if dsn:
        conn = _connect_pg(dsn)
        conn.cursor().execute(SCHEMA_PG)
        columns = {
            row[0] for row in conn.cursor().execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'reports'"
            ).fetchall()
        }
        if "target_type" not in columns:
            conn.cursor().execute("ALTER TABLE reports ADD COLUMN target_type TEXT NOT NULL DEFAULT 'user'")
        if "call_id" not in columns:
            conn.cursor().execute("ALTER TABLE reports ADD COLUMN call_id INTEGER REFERENCES casting_calls(id) ON DELETE CASCADE")
        file_columns = {
            row[0] for row in conn.cursor().execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'files'"
            ).fetchall()
        }
        if "data" not in file_columns:
            conn.cursor().execute("ALTER TABLE files ADD COLUMN data BYTEA")
        conn.commit()
        conn.close()
    else:
        os.makedirs(app.config["UPLOAD_DIR"], exist_ok=True)
        conn = sqlite3.connect(app.config["DATABASE"])
        conn.executescript(SCHEMA_SQLITE)
        columns = {row[1] for row in conn.execute("PRAGMA table_info(reports)")}
        if "target_type" not in columns:
            conn.execute("ALTER TABLE reports ADD COLUMN target_type TEXT NOT NULL DEFAULT 'user'")
        if "call_id" not in columns:
            conn.execute("ALTER TABLE reports ADD COLUMN call_id INTEGER")
        file_columns = {row[1] for row in conn.execute("PRAGMA table_info(files)")}
        if "data" not in file_columns:
            conn.execute("ALTER TABLE files ADD COLUMN data BLOB")
        conn.commit()
        conn.close()


def one(sql, params=()):
    return get_db().execute(sql, params).fetchone()


def all_rows(sql, params=()):
    return get_db().execute(sql, params).fetchall()


def run(sql, params=()):
    db = get_db()
    cur = db.execute(sql, params)
    db.commit()
    return cur

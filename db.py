"""YUSUF NEWS - database layer.
SQLite by default (local dev). Postgres when DATABASE_URL is set (e.g. Neon free tier
on Render). A thin wrapper translates ? placeholders and returns dict-like rows."""
import os, sqlite3
from contextlib import contextmanager

DATABASE_URL = os.environ.get("DATABASE_URL")
USE_PG = bool(DATABASE_URL)
DB_PATH = os.environ.get("YUSUFNEWS_DB", os.path.join(os.path.dirname(__file__), "news.db"))

if USE_PG:
    import psycopg2, psycopg2.extras

SCHEMA_SQLITE = """
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name_ar TEXT NOT NULL, name_en TEXT NOT NULL, slug TEXT UNIQUE NOT NULL, is_custom INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL, feed_url TEXT NOT NULL UNIQUE, website_url TEXT,
  country TEXT, category TEXT, language TEXT DEFAULT 'ar',
  description TEXT, license_url TEXT, logo_url TEXT,
  enabled INTEGER DEFAULT 1, favorite INTEGER DEFAULT 0,
  show_excerpt INTEGER DEFAULT 1, show_image INTEGER DEFAULT 0,
  update_frequency_minutes INTEGER DEFAULT 30,
  last_synced_at TEXT, sync_status TEXT DEFAULT 'never', sync_error TEXT,
  etag TEXT, last_modified TEXT, usage_note TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS articles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  external_id TEXT NOT NULL, canonical_url TEXT, title TEXT NOT NULL,
  author TEXT, excerpt TEXT, published_at TEXT, image_url TEXT, language TEXT,
  norm_title TEXT,
  created_at TEXT DEFAULT (datetime('now')),
  UNIQUE(source_id, external_id)
);
CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_source ON articles(source_id);
CREATE INDEX IF NOT EXISTS idx_articles_norm ON articles(norm_title);
CREATE TABLE IF NOT EXISTS copyright_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  publisher TEXT NOT NULL, contact_email TEXT NOT NULL,
  original_url TEXT, yusufnews_url TEXT, details TEXT NOT NULL,
  status TEXT DEFAULT 'new', created_at TEXT DEFAULT (datetime('now'))
);
"""

SCHEMA_PG = """
CREATE TABLE IF NOT EXISTS categories (
  id SERIAL PRIMARY KEY,
  name_ar TEXT NOT NULL, name_en TEXT NOT NULL, slug TEXT UNIQUE NOT NULL, is_custom INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sources (
  id SERIAL PRIMARY KEY,
  name TEXT NOT NULL, feed_url TEXT NOT NULL UNIQUE, website_url TEXT,
  country TEXT, category TEXT, language TEXT DEFAULT 'ar',
  description TEXT, license_url TEXT, logo_url TEXT,
  enabled INTEGER DEFAULT 1, favorite INTEGER DEFAULT 0,
  show_excerpt INTEGER DEFAULT 1, show_image INTEGER DEFAULT 0,
  update_frequency_minutes INTEGER DEFAULT 30,
  last_synced_at TEXT, sync_status TEXT DEFAULT 'never', sync_error TEXT,
  etag TEXT, last_modified TEXT, usage_note TEXT,
  created_at TEXT DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD"T"HH24:MI:SS')
);
CREATE TABLE IF NOT EXISTS articles (
  id SERIAL PRIMARY KEY,
  source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  external_id TEXT NOT NULL, canonical_url TEXT, title TEXT NOT NULL,
  author TEXT, excerpt TEXT, published_at TEXT, image_url TEXT, language TEXT,
  norm_title TEXT,
  created_at TEXT DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD"T"HH24:MI:SS'),
  UNIQUE(source_id, external_id)
);
CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_source ON articles(source_id);
CREATE INDEX IF NOT EXISTS idx_articles_norm ON articles(norm_title);
CREATE TABLE IF NOT EXISTS copyright_reports (
  id SERIAL PRIMARY KEY,
  publisher TEXT NOT NULL, contact_email TEXT NOT NULL,
  original_url TEXT, yusufnews_url TEXT, details TEXT NOT NULL,
  status TEXT DEFAULT 'new', created_at TEXT DEFAULT to_char(now() AT TIME ZONE 'utc', 'YYYY-MM-DD"T"HH24:MI:SS')
);
"""

DEFAULT_CATEGORIES = [
    ("أخبار عاجلة", "Breaking News", "breaking"),
    ("سياسة", "Politics", "politics"),
    ("اقتصاد وأعمال", "Economy & Business", "economy"),
    ("تقنية", "Technology", "technology"),
    ("ذكاء اصطناعي", "Artificial Intelligence", "ai"),
    ("أمن سيبراني", "Cybersecurity", "cybersecurity"),
    ("صحة", "Healthcare", "healthcare"),
    ("رياضة", "Sports", "sports"),
    ("تعليم", "Education", "education"),
    ("علوم", "Science", "science"),
    ("أخبار العالم", "World News", "world"),
    ("أخبار محلية", "Local News", "local"),
    ("طاقة", "Energy", "energy"),
    ("بيئة", "Environment", "environment"),
    ("ثقافة", "Culture", "culture"),
    ("ترفيه", "Entertainment", "entertainment"),
]

DEFAULT_COUNTRIES = [
    ("السعودية", "Saudi Arabia"), ("مصر", "Egypt"), ("الإمارات", "UAE"),
    ("الكويت", "Kuwait"), ("قطر", "Qatar"), ("البحرين", "Bahrain"),
    ("عُمان", "Oman"), ("الولايات المتحدة", "United States"),
    ("بريطانيا", "United Kingdom"), ("فرنسا", "France"),
    ("ألمانيا", "Germany"), ("تركيا", "Turkey"),
    ("دولي", "Global / International"),
]

class _Cursor:
    def __init__(self, cur):
        self.cur = cur
    def fetchone(self):
        return self.cur.fetchone()
    def fetchall(self):
        return self.cur.fetchall()
    @property
    def rowcount(self):
        return self.cur.rowcount

class _PgConn:
    """psycopg2 connection wrapper: ? placeholders -> %s, dict rows."""
    def __init__(self, conn):
        self.conn = conn
    def execute(self, sql, params=()):
        cur = self.conn.cursor(cursor_factory=psycopg2.extras.RealDictCursor)
        cur.execute(sql.replace("?", "%s"), params)
        return _Cursor(cur)
    def executemany(self, sql, seq):
        cur = self.conn.cursor()
        cur.executemany(sql.replace("?", "%s"), seq)
        return _Cursor(cur)
    def executescript(self, script):
        cur = self.conn.cursor()
        for stmt in script.split(";"):
            if stmt.strip():
                cur.execute(stmt)

@contextmanager
def get_db():
    if USE_PG:
        conn = psycopg2.connect(DATABASE_URL)
        try:
            yield _PgConn(conn)
            conn.commit()
        finally:
            conn.close()
    else:
        conn = sqlite3.connect(DB_PATH, timeout=15)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys=ON")
        try:
            yield conn
            conn.commit()
        finally:
            conn.close()

EXTRA_SQLITE = """
CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS source_errors (
  id INTEGER PRIMARY KEY AUTOINCREMENT, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  ts TEXT NOT NULL, error TEXT NOT NULL
);
"""
EXTRA_PG = """
CREATE TABLE IF NOT EXISTS settings (k TEXT PRIMARY KEY, v TEXT);
CREATE TABLE IF NOT EXISTS source_errors (
  id SERIAL PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  ts TEXT NOT NULL, error TEXT NOT NULL
);
"""
# columns added after the first release (idempotent migration)
NEW_SOURCE_COLUMNS = [("library_key", "TEXT"), ("deleted_at", "TEXT"), ("is_draft", "INTEGER DEFAULT 0"),
                      ("last_success_at", "TEXT"), ("error_count", "INTEGER DEFAULT 0")]

def _migrate(conn):
    if USE_PG:
        for col, typ in NEW_SOURCE_COLUMNS:
            conn.execute("ALTER TABLE sources ADD COLUMN IF NOT EXISTS %s %s" % (col, typ))
    else:
        have = {r["name"] for r in conn.execute("PRAGMA table_info(sources)").fetchall()}
        for col, typ in NEW_SOURCE_COLUMNS:
            if col not in have:
                conn.execute("ALTER TABLE sources ADD COLUMN %s %s" % (col, typ))
    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_sources_library_key ON sources(library_key)")

def get_setting(conn, k, default=None):
    r = conn.execute("SELECT v FROM settings WHERE k=?", (k,)).fetchone()
    return r["v"] if r else default

def set_setting(conn, k, v):
    conn.execute("INSERT INTO settings (k, v) VALUES (?, ?) ON CONFLICT(k) DO UPDATE SET v=excluded.v", (k, v))

def init_db():
    with get_db() as conn:
        conn.executescript(SCHEMA_PG if USE_PG else SCHEMA_SQLITE)
        conn.executescript(EXTRA_PG if USE_PG else EXTRA_SQLITE)
        _migrate(conn)
        count = conn.execute("SELECT COUNT(*) c FROM categories").fetchone()["c"]
        if count == 0:
            conn.executemany(
                "INSERT INTO categories (name_ar, name_en, slug) VALUES (?,?,?)",
                DEFAULT_CATEGORIES)

def category_names(lang="ar"):
    with get_db() as conn:
        rows = conn.execute("SELECT name_ar, name_en, slug FROM categories ORDER BY id").fetchall()
    if lang == "ar":
        return [(r["slug"], r["name_ar"]) for r in rows]
    return [(r["slug"], r["name_en"]) for r in rows]

def country_label(en_name, lang="ar"):
    if lang != "ar":
        return en_name
    for ar, en in DEFAULT_COUNTRIES:
        if en == en_name:
            return ar
    return en_name

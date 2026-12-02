"""YUSUF NEWS - database layer (SQLite for MVP/local; Postgres-ready via DATABASE_URL note in README)."""
import sqlite3, os, time
from contextlib import contextmanager

DB_PATH = os.environ.get("YUSUFNEWS_DB", os.path.join(os.path.dirname(__file__), "news.db"))

SCHEMA = """
CREATE TABLE IF NOT EXISTS categories (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name_ar TEXT NOT NULL,
  name_en TEXT NOT NULL,
  slug TEXT UNIQUE NOT NULL,
  is_custom INTEGER DEFAULT 0
);
CREATE TABLE IF NOT EXISTS sources (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  name TEXT NOT NULL,
  feed_url TEXT NOT NULL UNIQUE,
  website_url TEXT,
  country TEXT,
  category TEXT,
  language TEXT DEFAULT 'ar',
  description TEXT,
  license_url TEXT,
  logo_url TEXT,
  enabled INTEGER DEFAULT 1,
  favorite INTEGER DEFAULT 0,
  show_excerpt INTEGER DEFAULT 1,
  show_image INTEGER DEFAULT 0,
  update_frequency_minutes INTEGER DEFAULT 30,
  last_synced_at TEXT,
  sync_status TEXT DEFAULT 'never',
  sync_error TEXT,
  etag TEXT,
  last_modified TEXT,
  created_at TEXT DEFAULT (datetime('now'))
);
CREATE TABLE IF NOT EXISTS articles (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  source_id INTEGER NOT NULL REFERENCES sources(id) ON DELETE CASCADE,
  external_id TEXT NOT NULL,
  canonical_url TEXT,
  title TEXT NOT NULL,
  author TEXT,
  excerpt TEXT,
  published_at TEXT,
  image_url TEXT,
  language TEXT,
  created_at TEXT DEFAULT (datetime('now')),
  UNIQUE(source_id, external_id)
);
CREATE INDEX IF NOT EXISTS idx_articles_published ON articles(published_at DESC);
CREATE INDEX IF NOT EXISTS idx_articles_source ON articles(source_id);
CREATE INDEX IF NOT EXISTS idx_articles_title ON articles(title);
CREATE TABLE IF NOT EXISTS copyright_reports (
  id INTEGER PRIMARY KEY AUTOINCREMENT,
  publisher TEXT NOT NULL,
  contact_email TEXT NOT NULL,
  original_url TEXT,
  yusufnews_url TEXT,
  details TEXT NOT NULL,
  status TEXT DEFAULT 'new',
  created_at TEXT DEFAULT (datetime('now'))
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

@contextmanager
def get_db():
    conn = sqlite3.connect(DB_PATH, timeout=15)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys=ON")
    try:
        yield conn
        conn.commit()
    finally:
        conn.close()

def init_db():
    with get_db() as conn:
        conn.executescript(SCHEMA)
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

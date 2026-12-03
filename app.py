"""YUSUF NEWS - Flask application. Phase 1 MVP + Phase 2 (clustering, saved articles,
personalization, source monitoring). Arabic-first, RTL, guest mode (cookie/localStorage),
admin protected by ADMIN_TOKEN env."""
import os, re, math, threading, time
from functools import wraps
from datetime import datetime, timedelta
from flask import (Flask, request, redirect, url_for, render_template, session,
                   abort, make_response, g)
import db, i18n
from feed_engine import fetch_feed, test_feed, validate_url, FeedError
from sanitize import sanitize_html

app = Flask(__name__)
app.secret_key = os.environ.get("SECRET_KEY", "dev-only-change-me")
ADMIN_TOKEN = os.environ.get("ADMIN_TOKEN", "")
PAGE_SIZE = 24

db.init_db()

# ---------------- language / theme ----------------
def get_lang():
    lang = request.cookies.get("yn_lang", "ar")
    return lang if lang in ("ar", "en") else "ar"

@app.template_filter("clean")
def clean_filter(html):
    """Re-sanitize stored feed HTML at render time (defense in depth)."""
    return sanitize_html(html or "")

@app.context_processor
def inject_globals():
    lang = get_lang()
    return {"lang": lang, "dir": i18n.STRINGS[lang]["dir"],
            "t": lambda k: i18n.t(lang, k),
            "country_label": lambda c: db.country_label(c, lang)}

@app.route("/lang/<lang>")
def set_lang(lang):
    resp = make_response(redirect(request.referrer or url_for("home")))
    if lang in ("ar", "en"):
        resp.set_cookie("yn_lang", lang, max_age=365*24*3600, samesite="Lax")
    return resp

# ---------------- sync engine ----------------
def log_error(conn, sid, msg, ts):
    conn.execute("INSERT INTO source_errors (source_id, ts, error) VALUES (?,?,?)", (sid, ts, msg[:300]))
    conn.execute("""DELETE FROM source_errors WHERE source_id=? AND id NOT IN
                    (SELECT id FROM (SELECT id FROM source_errors WHERE source_id=? ORDER BY id DESC LIMIT 20) x)""",
                 (sid, sid))

def sync_source(source):
    now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
    with db.get_db() as conn:
        try:
            result = fetch_feed(source["feed_url"], source["etag"], source["last_modified"])
        except FeedError as e:
            conn.execute("UPDATE sources SET sync_status='error', sync_error=?, last_synced_at=?, error_count=COALESCE(error_count,0)+1 WHERE id=?",
                         (str(e), now, source["id"]))
            log_error(conn, source["id"], str(e), now)
            return {"status": "error", "error": str(e)}
        if result["status"] == "not_modified":
            conn.execute("UPDATE sources SET sync_status='ok', sync_error=NULL, last_synced_at=?, last_success_at=? WHERE id=?",
                         (now, now, source["id"]))
            return {"status": "not_modified"}
        added = 0
        for e in result["entries"]:
            cur = conn.execute(
                """INSERT INTO articles
                   (source_id, external_id, canonical_url, title, author, excerpt, published_at, image_url, language)
                   VALUES (?,?,?,?,?,?,?,?,?)
                   ON CONFLICT(source_id, external_id) DO NOTHING""",
                (source["id"], e["external_id"], e["canonical_url"], e["title"], e["author"],
                 e["excerpt"], e["published_at"], e["image_url"], source["language"]))
            added += cur.rowcount
        conn.execute("""UPDATE sources SET sync_status='ok', sync_error=NULL, last_synced_at=?, last_success_at=?,
                        etag=?, last_modified=? WHERE id=?""",
                     (now, now, result["etag"], result["last_modified"], source["id"]))
        return {"status": "ok", "added": added}

def sync_due_sources():
    with db.get_db() as conn:
        rows = conn.execute("SELECT * FROM sources WHERE enabled=1 AND deleted_at IS NULL AND is_draft=0").fetchall()
    now = datetime.utcnow()
    due = []
    for s in rows:
        last = s["last_synced_at"]
        if not last:
            due.append(s); continue
        try:
            last_dt = datetime.strptime(last[:19], "%Y-%m-%dT%H:%M:%S")
        except ValueError:
            due.append(s); continue
        if (now - last_dt).total_seconds() >= (s["update_frequency_minutes"] or 30) * 60:
            due.append(s)
    results = []
    for s in due:
        results.append((s["id"], sync_source(dict(s))))
    return results

def scheduler_loop():
    while True:
        try:
            sync_due_sources()
        except Exception:
            pass
        time.sleep(60)

if os.environ.get("DISABLE_SCHEDULER") != "1":
    _t = threading.Thread(target=scheduler_loop, daemon=True)
    _t.start()

# ---------------- query helpers ----------------
def base_article_query(args):
    where, params = ["s.deleted_at IS NULL"], []
    q = (args.get("q") or "").strip()
    if q:
        where.append("(a.title LIKE ? OR a.excerpt LIKE ? OR s.name LIKE ?)")
        like = "%" + q + "%"
        params += [like, like, like]
    for key, col in (("country", "s.country"), ("category", "s.category"), ("lang", "s.language")):
        v = args.get(key)
        if v:
            where.append(col + " = ?"); params.append(v)
    src = args.get("source", type=int)
    if src:
        where.append("s.id = ?"); params.append(src)
    if args.get("fav") == "1":
        where.append("s.favorite = 1")
    dfrom, dto = args.get("from"), args.get("to")
    if dfrom:
        where.append("a.published_at >= ?"); params.append(dfrom + "T00:00:00")
    if dto:
        where.append("a.published_at <= ?"); params.append(dto + "T23:59:59")
    order = "ASC" if args.get("sort") == "oldest" else "DESC"
    sql = f"""SELECT a.*, s.name AS source_name, s.country, s.category, s.show_excerpt, s.show_image
              FROM articles a JOIN sources s ON s.id = a.source_id
              WHERE {' AND '.join(where)}
              ORDER BY COALESCE(a.published_at, a.created_at) {order}, a.id {order}"""
    return sql, params

def trending_topics(limit=12):
    """Platform-generated keyword frequency from recent headlines (clearly labeled in UI)."""
    since = (datetime.utcnow() - timedelta(hours=48)).strftime("%Y-%m-%dT%H:%M:%S")
    with db.get_db() as conn:
        rows = conn.execute(
            "SELECT title FROM articles WHERE COALESCE(published_at, created_at) >= ? LIMIT 800",
            (since,)).fetchall()
    stop = set("في من على إلى عن أن هذا هذه ذلك مع بعد قبل خلال عبر بين لدى حول ضد أمام تحت فوق عند أو و لا لم لن ما هو هي the a an and or of to in for on at with from by as is are was were it its be been".split())
    counts = {}
    for r in rows:
        for w in re.findall(r"[؀-ۿ]{4,}|[A-Za-z]{5,}", r["title"]):
            wl = w.lower()
            if wl in stop:
                continue
            counts[w] = counts.get(w, 0) + 1
    common = sorted(counts.items(), key=lambda x: -x[1])
    return [(w, c) for w, c in common if c >= 2][:limit]

# ---------------- public routes ----------------
@app.route("/")
def home():
    with db.get_db() as conn:
        source_count = conn.execute("SELECT COUNT(*) c FROM articles a JOIN sources s ON s.id=a.source_id WHERE s.deleted_at IS NULL").fetchone()["c"]
        sources = conn.execute("SELECT id, name FROM sources WHERE deleted_at IS NULL AND is_draft=0 ORDER BY name").fetchall()
        countries = conn.execute("SELECT DISTINCT country FROM sources WHERE deleted_at IS NULL AND country IS NOT NULL AND country != ''").fetchall()
        active_n = conn.execute("SELECT COUNT(*) c FROM sources WHERE enabled=1 AND deleted_at IS NULL AND is_draft=0").fetchone()["c"]
    if source_count == 0:
        return render_template("onboarding.html", active_n=active_n)
    page = max(1, request.args.get("page", default=1, type=int))
    sql, params = base_article_query(request.args)
    with db.get_db() as conn:
        total = len(conn.execute(sql, params).fetchall())
        rows = conn.execute(sql + " LIMIT ? OFFSET ?", params + [PAGE_SIZE, (page-1)*PAGE_SIZE]).fetchall()
        cats = db.category_names(get_lang())
        grouped = {}
        if not any(request.args.get(k) for k in ("q","country","category","source","from","to")):
            for r in conn.execute(
                """SELECT a.*, s.name AS source_name, s.country FROM articles a
                   JOIN sources s ON s.id=a.source_id
                   WHERE s.deleted_at IS NULL AND s.country IS NOT NULL AND s.country != ''
                   ORDER BY COALESCE(a.published_at,a.created_at) DESC LIMIT 400""").fetchall():
                grouped.setdefault(r["country"], [])
                if len(grouped[r["country"]]) < 4:
                    grouped[r["country"]].append(r)
    pages = max(1, math.ceil(total / PAGE_SIZE))
    filtered = any(request.args.get(k) for k in ("q","country","category","source","from","to","sort"))
    return render_template("index.html", articles=rows, sources=sources, categories=cats,
                           countries=[c["country"] for c in countries], page=page, pages=pages,
                           total=total, filtered=filtered,
                           trending=trending_topics() if not filtered else [],
                           grouped=grouped if not filtered else {})

@app.route("/article/<int:article_id>")
def article(article_id):
    with db.get_db() as conn:
        a = conn.execute(
            """SELECT a.*, s.name AS source_name, s.country, s.category, s.website_url,
                      s.show_excerpt, s.show_image, s.license_url
               FROM articles a JOIN sources s ON s.id=a.source_id WHERE a.id=?""",
            (article_id,)).fetchone()
        if not a:
            abort(404)
        # related coverage (phase 2): Jaccard title similarity across publishers
        # within a 36-hour window. Unrelated stories sharing only a keyword are
        # never merged (full title word sets are compared).
        related = []
        base_words = title_words(a["title"])
        if base_words and a["published_at"]:
            try:
                base_dt = datetime.strptime(a["published_at"][:19], "%Y-%m-%dT%H:%M:%S")
                w1 = (base_dt - timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M:%S")
                w2 = (base_dt + timedelta(hours=36)).strftime("%Y-%m-%dT%H:%M:%S")
            except ValueError:
                w1 = w2 = None
            rows = []
            if w1:
                rows = conn.execute(
                    """SELECT a2.id, a2.title, s2.name AS source_name, a2.published_at, a2.source_id
                       FROM articles a2 JOIN sources s2 ON s2.id=a2.source_id
                       WHERE a2.id != ? AND a2.published_at BETWEEN ? AND ?
                       LIMIT 300""",
                    (article_id, w1, w2)).fetchall()
            scored = []
            for r in rows:
                sim = jaccard(base_words, title_words(r["title"]))
                if sim >= 0.5:
                    scored.append((sim, r))
            scored.sort(key=lambda x: -x[0])
            related = [r for _, r in scored[:8]]
    return render_template("article.html", a=a, related=related)

STOPWORDS = set("في من على إلى عن أن إن هذا هذه ذلك تلك مع بعد قبل خلال عبر بين لدى حول ضد أمام تحت فوق عند أو لا لم لن ما هو هي التي الذي the a an and or of to in for on at with from by as is are was were it its be been new says after over".split())

def title_words(title):
    return set(w.lower() for w in re.findall(r"[؀-ۿ]{3,}|[A-Za-z]{4,}", title or "") if w.lower() not in STOPWORDS)

def normalize_title(title):
    """Phase 2: normalized headline for duplicate clustering."""
    return " ".join(sorted(title_words(title)))[:300]

def jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)

# ensure norm_title column (phase 2 clustering)
if not db.USE_PG:  # legacy SQLite dev DBs; fresh schemas already include these columns
    with db.get_db() as conn:
        scols = [r["name"] for r in conn.execute("PRAGMA table_info(sources)").fetchall()]
        if "usage_note" not in scols:
            conn.execute("ALTER TABLE sources ADD COLUMN usage_note TEXT")
        cols = [r["name"] for r in conn.execute("PRAGMA table_info(articles)").fetchall()]
        if "norm_title" not in cols:
            conn.execute("ALTER TABLE articles ADD COLUMN norm_title TEXT")
            conn.execute("CREATE INDEX IF NOT EXISTS idx_articles_norm ON articles(norm_title)")

_orig_sync_source = sync_source
def sync_source(source):  # noqa: F811 - wrap to compute norm_title
    res = _orig_sync_source(source)
    if res.get("status") == "ok" and res.get("added"):
        with db.get_db() as conn:
            rows = conn.execute("SELECT id, title FROM articles WHERE source_id=? AND (norm_title IS NULL OR norm_title='')",
                                (source["id"],)).fetchall()
            for r in rows:
                conn.execute("UPDATE articles SET norm_title=? WHERE id=?",
                             (normalize_title(r["title"]), r["id"]))
    return res

DISCOVERABLE_FEEDS = [
    {"name": "بي بي سي عربي (BBC Arabic)", "feed_url": "https://feeds.bbci.co.uk/arabic/rss.xml",
     "website_url": "https://www.bbc.com/arabic", "country": "United Kingdom", "category": "world", "language": "ar",
     "show_excerpt": 1, "show_image": 0,
     "usage_note": "BBC terms (bbc.com/terms, s.15): feed content must remain unchanged with prominent linked credit to BBC; personal, non-commercial use only — business use requires BBC permission. Suggested setting: excerpt on, images off."},
    {"name": "BBC News (English)", "feed_url": "https://feeds.bbci.co.uk/news/rss.xml",
     "website_url": "https://www.bbc.com/news", "country": "United Kingdom", "category": "world", "language": "en",
     "show_excerpt": 1, "show_image": 0,
     "usage_note": "BBC terms (bbc.com/terms, s.15): unchanged feed content, prominent linked credit; personal, non-commercial use only — business use requires BBC permission. Suggested setting: excerpt on, images off."},
    {"name": "سكاي نيوز عربية (Sky News Arabia)", "feed_url": "https://www.skynewsarabia.com/web/rss",
     "website_url": "https://www.skynewsarabia.com", "country": "UAE", "category": "breaking", "language": "ar",
     "show_excerpt": 0, "show_image": 0,
     "usage_note": "RSS republishing terms not confirmed. Link-only mode by default (headline, source, date, link); enable excerpt only after confirming the publisher's RSS terms."},
    {"name": "الجزيرة الإنجليزية (Al Jazeera English)", "feed_url": "https://www.aljazeera.com/xml/rss/all.xml",
     "website_url": "https://www.aljazeera.com", "country": "Qatar", "category": "world", "language": "en",
     "show_excerpt": 0, "show_image": 0,
     "usage_note": "RSS republishing terms not confirmed. Link-only mode by default; enable excerpt only after confirming the publisher's RSS terms."},
    {"name": "عرب نيوز (Arab News)", "feed_url": "https://www.arabnews.com/rss.xml",
     "website_url": "https://www.arabnews.com", "country": "Saudi Arabia", "category": "world", "language": "en",
     "show_excerpt": 0, "show_image": 0,
     "usage_note": "RSS republishing terms not confirmed. Link-only mode by default; enable excerpt only after confirming the publisher's RSS terms."},
]

# ---------------- source management: default library, user sources, deleted sources ----------------
import library as lib  # noqa: E402

LIB_COLS = ("name", "feed_url", "website_url", "country", "category", "language", "description",
            "show_excerpt", "usage_note")

def now_s():
    return datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")

def norm_feed(u):
    u = (u or "").strip().lower()
    u = re.sub(r"^https?://(www\.)?", "", u)
    return u.rstrip("/")

def lib_insert(conn, e):
    """Create a user-list copy of a library entry. Paused (never auto-activated). Returns True if created."""
    if not e["feed_url"]:
        return False
    cur = conn.execute(
        """INSERT INTO sources (name, feed_url, website_url, country, category, language, description,
           license_url, enabled, show_excerpt, show_image, usage_note, library_key)
           VALUES (?,?,?,?,?,?,?,?,0,?,0,?,?) ON CONFLICT DO NOTHING""",
        (e["name"], e["feed_url"], e["website_url"], e["country"], e["category"], e["language"],
         e["description"], None, e["show_excerpt"], e["usage_note"], e["key"]))
    return cur.rowcount > 0

def seed_library():
    """First run only: copy the default library into the user's list as PAUSED sources.
    Nothing is fetched until the user activates a source. Never repeats (settings flag)."""
    with db.get_db() as conn:
        if db.get_setting(conn, "library_seeded"):
            return 0
        n = 0
        for e in lib.LIBRARY:
            if lib_insert(conn, e):
                n += 1
        db.set_setting(conn, "library_seeded", now_s())
        return n

seed_library()

def src_status(s):
    if s["is_draft"]:
        return "draft"
    return "active" if s["enabled"] else "paused"

@app.route("/welcome/dismiss")
def welcome_dismiss():
    resp = make_response(redirect(url_for("sources_page")))
    resp.set_cookie("yn_welcome", "1", max_age=365*24*3600, samesite="Lax")
    return resp

@app.route("/sources")
def sources_page():
    a = request.args
    q = (a.get("q") or "").strip().lower()
    fcountry, fcat, flang = a.get("country") or "", a.get("category") or "", a.get("language") or ""
    sort = a.get("sort") or "name"
    def keep(name, name_en, country, cat, language):
        if q and q not in (name or "").lower() and q not in (name_en or "").lower():
            return False
        return ((not fcountry or country == fcountry) and (not fcat or cat == fcat)
                and (not flang or language == flang))
    with db.get_db() as conn:
        rows = [dict(r) for r in conn.execute("SELECT * FROM sources ORDER BY name").fetchall()]
    live = [r for r in rows if not r["deleted_at"]]
    deleted = [r for r in rows if r["deleted_at"]]
    for r in live:
        r["status"] = src_status(r)
        le = lib.LIB_BY_KEY.get(r["library_key"] or "")
        r["rss_status"] = le["rss_status"] if le else None
        r["name_en"] = le["name_en"] if le else ""
    total, active_n = len(live), sum(1 for r in live if r["status"] == "active")
    vis = [r for r in live if keep(r["name"], r["name_en"], r["country"], r["category"], r["language"])]
    if sort == "status":
        order = {"active": 0, "paused": 1, "draft": 2}
        vis.sort(key=lambda r: (order[r["status"]], r["name"].lower()))
    else:
        vis.sort(key=lambda r: r["name"].lower())
    by_key = {r["library_key"]: r for r in rows if r["library_key"]}
    library_groups = []
    for gkey, g_ar, g_en in lib.GROUPS:
        items = []
        for e in lib.LIBRARY:
            if e["group"] != gkey or not keep(e["name"], e["name_en"], e["country"], e["category"], e["language"]):
                continue
            row = by_key.get(e["key"])
            if e["rss_status"] == "unavailable":
                state = "unavailable"
            elif row and row["deleted_at"]:
                state = "deleted"
            elif row:
                state = "in_list"
            else:
                state = "available"
            items.append((e, state, row))
        if items:
            library_groups.append((g_ar if get_lang() == "ar" else g_en, items))
    deleted = [r for r in deleted if keep(r["name"], "", r["country"], r["category"], r["language"])]
    countries = sorted({r["country"] for r in rows if r["country"]} | {e["country"] for e in lib.LIBRARY if e["country"]})
    return render_template("sources.html", sources=vis, deleted=deleted, library_groups=library_groups,
                           total=total, active_n=active_n, shown=len(vis),
                           categories=db.category_names(get_lang()), countries=countries,
                           f=dict(q=a.get("q") or "", country=fcountry, category=fcat, language=flang, sort=sort),
                           welcome=(request.cookies.get("yn_welcome") != "1"),
                           lang_names={"ar": "العربية", "en": "English", "fr": "Français", "tr": "Türkçe"})

def _form_values(f):
    freq = max(5, min(1440, f.get("update_frequency_minutes", type=int) or 30))
    return dict(name=f.get("name", "").strip()[:200], feed_url=f.get("feed_url", "").strip()[:2048],
                website_url=f.get("website_url", "").strip()[:2048], country=f.get("country") or None,
                category=f.get("category") or None, language=f.get("language", "ar"),
                description=f.get("description", "").strip()[:1000],
                license_url=f.get("license_url", "").strip()[:2048] or None,
                logo_url=f.get("logo_url", "").strip()[:2048] or None,
                show_excerpt=1 if f.get("show_excerpt") else 0, show_image=1 if f.get("show_image") else 0,
                update_frequency_minutes=freq, usage_note=f.get("usage_note", "").strip()[:1000] or None,
                enabled=1 if f.get("enabled") else 0)

def _render_form(vals, error=None, test_msg=None, test_ok=None, test_count=None, can_draft=False):
    return render_template("source_form.html", source=vals, error=error, test_msg=test_msg, test_ok=test_ok,
                           test_count=test_count, can_draft=can_draft, categories=db.category_names(get_lang()),
                           countries=db.DEFAULT_COUNTRIES, discover=None, is_new=True)

@app.route("/sources/add", methods=["GET", "POST"])
def source_add():
    if request.method != "POST":
        return _render_form({"enabled": 1, "show_excerpt": 0, "show_image": 0, "language": "ar",
                             "update_frequency_minutes": 30})
    f = request.form
    vals = _form_values(f)
    action = f.get("action", "save")
    try:
        validate_url(vals["feed_url"])
    except FeedError as e:
        return _render_form(vals, error=e_text(str(e)), can_draft=True) if action != "test" else \
            _render_form(vals, test_msg=e_text(str(e)), test_ok=False, can_draft=True)
    if action == "test":
        ok, msg, count = test_feed(vals["feed_url"])
        return _render_form(vals, test_msg=("" if ok else e_text(msg)), test_ok=ok, test_count=count, can_draft=not ok)
    # duplicate check (same feed URL, including deleted sources)
    with db.get_db() as conn:
        for r in conn.execute("SELECT id, feed_url, name, deleted_at FROM sources").fetchall():
            if norm_feed(r["feed_url"]) == norm_feed(vals["feed_url"]):
                msg = ("هذا المصدر موجود بالفعل في قائمتك." if get_lang() == "ar" else "This source is already in your list.")
                if r["deleted_at"]:
                    msg = ("هذا المصدر محذوف سابقًا. استعده من قسم المصادر المحذوفة." if get_lang() == "ar"
                           else "This source was deleted earlier. Restore it from Deleted sources.")
                return _render_form(vals, error=msg)
    draft = action == "draft"
    if not draft:
        ok, msg, count = test_feed(vals["feed_url"])
        if not ok:
            return _render_form(vals, error=e_text(msg), can_draft=True)
    with db.get_db() as conn:
        conn.execute(
            """INSERT INTO sources (name, feed_url, website_url, country, category, language, description,
               license_url, logo_url, show_excerpt, show_image, update_frequency_minutes, usage_note, enabled, is_draft)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (vals["name"], vals["feed_url"], vals["website_url"], vals["country"], vals["category"],
             vals["language"], vals["description"], vals["license_url"], vals["logo_url"], vals["show_excerpt"],
             vals["show_image"], vals["update_frequency_minutes"], vals["usage_note"],
             0 if draft else vals["enabled"], 1 if draft else 0))
    return redirect(url_for("sources_page"))

def e_text(code):
    ar = {"invalid_url": "الرابط غير صالح", "scheme_not_allowed": "الرابط يجب أن يبدأ بـ http أو https",
          "port_not_allowed": "المنفذ غير مسموح", "dns_failed": "تعذر الوصول إلى النطاق",
          "blocked_ip_range": "عنوان غير مسموح", "malformed_feed": "المحتوى ليس RSS/Atom صالحًا"}
    en = {"invalid_url": "Invalid URL", "scheme_not_allowed": "URL must start with http or https",
          "port_not_allowed": "Port not allowed", "dns_failed": "Could not resolve the domain",
          "blocked_ip_range": "Address not allowed", "malformed_feed": "Content is not a valid RSS/Atom feed"}
    m = (ar if get_lang() == "ar" else en).get(code)
    return m or code

@app.route("/sources/<int:sid>/toggle", methods=["POST"])
def source_toggle(sid):
    with db.get_db() as conn:
        s = conn.execute("SELECT * FROM sources WHERE id=? AND deleted_at IS NULL", (sid,)).fetchone()
        if s and not s["is_draft"]:
            conn.execute("UPDATE sources SET enabled = 1 - enabled WHERE id=?", (sid,))
    return redirect(request.referrer or url_for("sources_page"))

@app.route("/sources/<int:sid>/favorite")
def source_favorite(sid):
    with db.get_db() as conn:
        conn.execute("UPDATE sources SET favorite = 1 - favorite WHERE id=? AND deleted_at IS NULL", (sid,))
    return redirect(request.referrer or url_for("sources_page"))

@app.route("/sources/<int:sid>/delete", methods=["POST"])
def source_delete(sid):
    """Soft delete: leaves the user's list and stops syncing. Stored articles are kept (hidden from the
    feed) so a restore brings everything back. Use /purge for permanent removal."""
    with db.get_db() as conn:
        conn.execute("UPDATE sources SET deleted_at=?, enabled=0 WHERE id=? AND deleted_at IS NULL", (now_s(), sid))
    return redirect(url_for("sources_page") + "#deleted")

@app.route("/sources/<int:sid>/restore", methods=["POST"])
def source_restore(sid):
    with db.get_db() as conn:
        s = conn.execute("SELECT * FROM sources WHERE id=? AND deleted_at IS NOT NULL", (sid,)).fetchone()
        if s:
            e = lib.LIB_BY_KEY.get(s["library_key"] or "")
            if e and e["feed_url"]:   # library source: restore the original library data
                conn.execute("""UPDATE sources SET deleted_at=NULL, enabled=0, name=?, feed_url=?, website_url=?, country=?,
                                category=?, language=?, description=?, show_excerpt=?, usage_note=? WHERE id=?""",
                             (e["name"], e["feed_url"], e["website_url"], e["country"], e["category"], e["language"],
                              e["description"], e["show_excerpt"], e["usage_note"], sid))
            else:
                conn.execute("UPDATE sources SET deleted_at=NULL, enabled=0 WHERE id=?", (sid,))
    return redirect(url_for("sources_page"))

@app.route("/sources/<int:sid>/purge", methods=["POST"])
def source_purge(sid):
    """Permanent removal of a source and its stored articles (publisher/owner request)."""
    with db.get_db() as conn:
        conn.execute("DELETE FROM articles WHERE source_id=? AND source_id IN (SELECT id FROM sources WHERE deleted_at IS NOT NULL)", (sid,))
        conn.execute("DELETE FROM sources WHERE id=? AND deleted_at IS NOT NULL", (sid,))
    return redirect(url_for("sources_page") + "#deleted")

@app.route("/sources/library/<key>/add", methods=["POST"])
def library_add(key):
    e = lib.LIB_BY_KEY.get(key)
    if not e or not e["feed_url"]:
        abort(404)
    with db.get_db() as conn:
        row = conn.execute("SELECT id, deleted_at FROM sources WHERE library_key=?", (key,)).fetchone()
        if row is None:
            lib_insert(conn, e)
        elif row["deleted_at"]:
            pass
    if row is not None and row["deleted_at"]:
        return source_restore(row["id"])
    return redirect(url_for("sources_page") + "#library")

@app.route("/sources/library/reset", methods=["GET", "POST"])
def library_reset():
    """Restore default sources: re-adds missing/deleted library sources (paused) and resets library
    metadata to the original values. Keeps on/off state, favorites and every custom source."""
    if request.method == "GET":
        return render_template("confirm_reset.html")
    with db.get_db() as conn:
        for e in lib.LIBRARY:
            if not e["feed_url"]:
                continue
            row = conn.execute("SELECT id, deleted_at FROM sources WHERE library_key=?", (e["key"],)).fetchone()
            if row is None:
                lib_insert(conn, e)
            elif row["deleted_at"]:
                conn.execute("""UPDATE sources SET deleted_at=NULL, enabled=0, name=?, feed_url=?, website_url=?, country=?,
                                category=?, language=?, description=?, show_excerpt=?, usage_note=? WHERE id=?""",
                             (e["name"], e["feed_url"], e["website_url"], e["country"], e["category"], e["language"],
                              e["description"], e["show_excerpt"], e["usage_note"], row["id"]))
            else:
                conn.execute("""UPDATE sources SET name=?, feed_url=?, website_url=?, country=?, category=?, language=?,
                                description=?, show_excerpt=?, usage_note=? WHERE id=?""",
                             (e["name"], e["feed_url"], e["website_url"], e["country"], e["category"], e["language"],
                              e["description"], e["show_excerpt"], e["usage_note"], row["id"]))
    return redirect(url_for("sources_page"))

@app.route("/sources/<int:sid>/edit", methods=["GET", "POST"])
def source_edit(sid):
    with db.get_db() as conn:
        src = conn.execute("SELECT * FROM sources WHERE id=? AND deleted_at IS NULL", (sid,)).fetchone()
        if not src:
            abort(404)
        src = dict(src)
    def form(vals, **kw):
        return render_template("source_form.html", source=vals, error=kw.get("error"), test_msg=kw.get("test_msg"),
                               test_ok=kw.get("test_ok"), test_count=kw.get("test_count"), can_draft=False,
                               categories=db.category_names(get_lang()), countries=db.DEFAULT_COUNTRIES, is_new=False)
    if request.method == "POST":
        vals = _form_values(request.form)
        vals["is_draft"] = src["is_draft"]
        try:
            validate_url(vals["feed_url"])
        except FeedError as e:
            return form(vals, error=e_text(str(e)))
        if request.form.get("action") == "test":
            ok, msg, count = test_feed(vals["feed_url"])
            return form(vals, test_msg=("" if ok else e_text(msg)), test_ok=ok, test_count=count)
        with db.get_db() as conn:
            for r in conn.execute("SELECT id, feed_url FROM sources WHERE id != ?", (sid,)).fetchall():
                if norm_feed(r["feed_url"]) == norm_feed(vals["feed_url"]):
                    return form(vals, error=("هذا الرابط مستخدم في مصدر آخر." if get_lang() == "ar" else "This feed URL is used by another source."))
        is_draft = src["is_draft"]
        enabled = vals["enabled"]
        if is_draft or norm_feed(vals["feed_url"]) != norm_feed(src["feed_url"]):
            ok, msg, count = test_feed(vals["feed_url"])
            if not ok:
                if not is_draft:
                    return form(vals, error=e_text(msg))
                enabled = 0       # stays a draft until a test passes
            else:
                is_draft = 0
        with db.get_db() as conn:
            conn.execute(
                """UPDATE sources SET name=?, feed_url=?, website_url=?, country=?, category=?, language=?,
                   description=?, license_url=?, logo_url=?, show_excerpt=?, show_image=?, update_frequency_minutes=?,
                   usage_note=?, enabled=?, is_draft=?, etag=CASE WHEN feed_url=? THEN etag ELSE NULL END WHERE id=?""",
                (vals["name"], vals["feed_url"], vals["website_url"], vals["country"], vals["category"],
                 vals["language"], vals["description"], vals["license_url"], vals["logo_url"], vals["show_excerpt"],
                 vals["show_image"], vals["update_frequency_minutes"], vals["usage_note"], enabled, is_draft,
                 vals["feed_url"], sid))
        return redirect(url_for("sources_page"))
    return form(src)

@app.route("/sources/<int:sid>/test")
def source_test(sid):
    with db.get_db() as conn:
        src = conn.execute("SELECT * FROM sources WHERE id=?", (sid,)).fetchone()
    if not src:
        abort(404)
    ok, msg, count = test_feed(src["feed_url"])
    with db.get_db() as conn:
        conn.execute("UPDATE sources SET sync_status=?, sync_error=? WHERE id=?",
                     ("ok" if ok else "error", None if ok else msg, sid))
    return render_template("test_result.html", ok=ok, msg=msg, count=count, src=src)

@app.route("/sources/<int:sid>/sync")
def source_sync(sid):
    with db.get_db() as conn:
        src = conn.execute("SELECT * FROM sources WHERE id=?", (sid,)).fetchone()
    if not src:
        abort(404)
    if src["deleted_at"] or src["is_draft"] or not src["enabled"]:
        return render_template("test_result.html", ok=False, msg="inactive_source", count=0, src=src, synced=True)
    last = src["last_synced_at"]
    if last:
        try:
            if (datetime.utcnow() - datetime.strptime(last[:19], "%Y-%m-%dT%H:%M:%S")).total_seconds() < 60:
                return render_template("test_result.html", ok=True, msg="rate_limited", count=0, src=src, synced=True)
        except ValueError:
            pass
    res = sync_source(dict(src))
    return render_template("test_result.html", ok=res.get("status") in ("ok","not_modified"),
                           msg=res.get("status",""), count=res.get("added",0), src=src, synced=True)

# ---------------- copyright center ----------------
@app.route("/copyright", methods=["GET", "POST"])
def copyright_page():
    sent = False
    if request.method == "POST":
        f = request.form
        pub = f.get("publisher","").strip()[:300]
        email = f.get("contact_email","").strip()[:300]
        details = f.get("details","").strip()[:5000]
        if pub and email and details:
            with db.get_db() as conn:
                conn.execute(
                    "INSERT INTO copyright_reports (publisher, contact_email, original_url, yusufnews_url, details) VALUES (?,?,?,?,?)",
                    (pub, email, f.get("original_url","").strip()[:2048],
                     f.get("yusufnews_url","").strip()[:2048], details))
            sent = True
    return render_template("copyright.html", sent=sent)

# ---------------- admin ----------------
def admin_required(fn):
    @wraps(fn)
    def wrapper(*a, **kw):
        if not session.get("is_admin"):
            return redirect(url_for("admin_login"))
        return fn(*a, **kw)
    return wrapper

@app.before_request
def protect_source_management():
    """Source management (list, add, edit, enable, delete, library) needs the admin token."""
    if request.path.startswith("/sources") and not session.get("is_admin"):
        return redirect(url_for("admin_login", next=request.path if request.method == "GET" else "/sources"))

def _safe_next(n):
    return n if n and n.startswith("/") and not n.startswith("//") and "\\" not in n else None

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        if ADMIN_TOKEN and request.form.get("token") == ADMIN_TOKEN:
            session["is_admin"] = True
            return redirect(_safe_next(request.args.get("next")) or url_for("admin_dashboard"))
        error = "invalid"
    return render_template("admin_login.html", error=error, configured=bool(ADMIN_TOKEN))

@app.route("/admin/logout")
def admin_logout():
    session.clear()
    return redirect(url_for("home"))

@app.route("/admin")
@admin_required
def admin_dashboard():
    with db.get_db() as conn:
        stats = {
            "sources": conn.execute("SELECT COUNT(*) c FROM sources").fetchone()["c"],
            "enabled": conn.execute("SELECT COUNT(*) c FROM sources WHERE enabled=1").fetchone()["c"],
            "articles": conn.execute("SELECT COUNT(*) c FROM articles").fetchone()["c"],
            "failed": conn.execute("SELECT COUNT(*) c FROM sources WHERE sync_status='error'").fetchone()["c"],
        }
        health = conn.execute("SELECT * FROM sources ORDER BY sync_status DESC, name").fetchall()
        complaints = conn.execute("SELECT * FROM copyright_reports ORDER BY created_at DESC").fetchall()
    return render_template("admin.html", stats=stats, health=health, complaints=complaints)

@app.route("/admin/complaints/<int:cid>/status/<status>")
@admin_required
def complaint_status(cid, status):
    if status in ("new", "in_review", "resolved"):
        with db.get_db() as conn:
            conn.execute("UPDATE copyright_reports SET status=? WHERE id=?", (status, cid))
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/categories/add", methods=["POST"])
@admin_required
def admin_add_category():
    f = request.form
    slug = re.sub(r"[^a-z0-9-]", "", (f.get("slug") or "").lower().replace(" ", "-"))[:60]
    if slug and f.get("name_ar") and f.get("name_en"):
        with db.get_db() as conn:
            conn.execute("INSERT INTO categories (name_ar, name_en, slug, is_custom) VALUES (?,?,?,1) ON CONFLICT(slug) DO NOTHING",
                         (f["name_ar"].strip()[:100], f["name_en"].strip()[:100], slug))
    return redirect(url_for("admin_dashboard"))

@app.route("/admin/sync-all")
@admin_required
def admin_sync_all():
    results = sync_due_sources()
    return redirect(url_for("admin_dashboard"))

@app.after_request
def security_headers(resp):
    resp.headers["X-Content-Type-Options"] = "nosniff"
    resp.headers["X-Frame-Options"] = "SAMEORIGIN"
    resp.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    resp.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' https: data:; "
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; font-src https://fonts.gstatic.com; "
        "script-src 'self'")
    return resp

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=int(os.environ.get("PORT", 8000)))

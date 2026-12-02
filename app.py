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
def sync_source(source):
    now = datetime.utcnow().strftime("%Y-%m-%dT%H:%M:%S")
    with db.get_db() as conn:
        try:
            result = fetch_feed(source["feed_url"], source["etag"], source["last_modified"])
        except FeedError as e:
            conn.execute("UPDATE sources SET sync_status='error', sync_error=?, last_synced_at=? WHERE id=?",
                         (str(e), now, source["id"]))
            return {"status": "error", "error": str(e)}
        if result["status"] == "not_modified":
            conn.execute("UPDATE sources SET sync_status='ok', sync_error=NULL, last_synced_at=? WHERE id=?",
                         (now, source["id"]))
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
        conn.execute("""UPDATE sources SET sync_status='ok', sync_error=NULL, last_synced_at=?,
                        etag=?, last_modified=? WHERE id=?""",
                     (now, result["etag"], result["last_modified"], source["id"]))
        return {"status": "ok", "added": added}

def sync_due_sources():
    with db.get_db() as conn:
        rows = conn.execute("SELECT * FROM sources WHERE enabled=1").fetchall()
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
    where, params = ["s.enabled=1"], []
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
        source_count = conn.execute("SELECT COUNT(*) c FROM sources").fetchone()["c"]
        sources = conn.execute("SELECT id, name FROM sources WHERE enabled=1 ORDER BY name").fetchall()
        countries = conn.execute("SELECT DISTINCT country FROM sources WHERE country IS NOT NULL AND country != ''").fetchall()
    if source_count == 0:
        return render_template("onboarding.html")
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
                   WHERE s.enabled=1 AND s.country IS NOT NULL AND s.country != ''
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

@app.route("/sources")
def sources_page():
    with db.get_db() as conn:
        rows = conn.execute("SELECT * FROM sources ORDER BY favorite DESC, name").fetchall()
        cats = db.category_names(get_lang())
    return render_template("sources.html", sources=rows, categories=cats, countries=db.DEFAULT_COUNTRIES)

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

@app.route("/sources/add", methods=["GET", "POST"])
def source_add():
    if request.method == "POST":
        f = request.form
        freq = max(5, min(1440, f.get("update_frequency_minutes", type=int) or 30))
        feed_url = f.get("feed_url", "").strip()[:2048]
        err = None
        try:
            validate_url(feed_url)
        except FeedError as e:
            err = str(e)
        if not err:
            ok, msg, count = test_feed(feed_url)
            if not ok:
                err = msg
        if err:
            return render_template("source_form.html", source=None, error=err,
                                   categories=db.category_names(get_lang()), countries=db.DEFAULT_COUNTRIES)
        try:
            with db.get_db() as conn:
                conn.execute(
                    """INSERT INTO sources (name, feed_url, website_url, country, category, language,
                       description, license_url, logo_url, show_excerpt, show_image, update_frequency_minutes, usage_note)
                       VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (f.get("name", "").strip()[:200], f.get("feed_url", "").strip()[:2048],
                     f.get("website_url", "").strip()[:2048], f.get("country") or None,
                     f.get("category") or None, f.get("language", "ar"),
                     f.get("description", "").strip()[:1000], f.get("license_url", "").strip()[:2048] or None,
                     f.get("logo_url", "").strip()[:2048] or None,
                     1 if f.get("show_excerpt") else 0, 1 if f.get("show_image") else 0, freq,
                     f.get("usage_note", "").strip()[:1000] or None))
        except Exception as e:
            return render_template("source_form.html", source=None, error=str(e),
                                   categories=db.category_names(get_lang()), countries=db.DEFAULT_COUNTRIES)
        return redirect(url_for("sources_page"))
    return render_template("source_form.html", source=None, error=None,
                           categories=db.category_names(get_lang()), countries=db.DEFAULT_COUNTRIES,
                           discover=DISCOVERABLE_FEEDS)

@app.route("/sources/<int:sid>/edit", methods=["GET", "POST"])
def source_edit(sid):
    with db.get_db() as conn:
        src = conn.execute("SELECT * FROM sources WHERE id=?", (sid,)).fetchone()
        if not src:
            abort(404)
        if request.method == "POST":
            f = request.form
            freq = max(5, min(1440, f.get("update_frequency_minutes", type=int) or 30))
            feed_url = f.get("feed_url", "").strip()[:2048]
            try:
                validate_url(feed_url)
            except FeedError as e:
                return render_template("source_form.html", source=src, error=str(e),
                                       categories=db.category_names(get_lang()), countries=db.DEFAULT_COUNTRIES)
            conn.execute(
                """UPDATE sources SET name=?, feed_url=?, website_url=?, country=?, category=?, language=?,
                   description=?, license_url=?, logo_url=?, show_excerpt=?, show_image=?, update_frequency_minutes=?, usage_note=?
                   WHERE id=?""",
                (f.get("name","").strip()[:200], f.get("feed_url","").strip()[:2048],
                 f.get("website_url","").strip()[:2048], f.get("country") or None, f.get("category") or None,
                 f.get("language","ar"), f.get("description","").strip()[:1000],
                 f.get("license_url","").strip()[:2048] or None, f.get("logo_url","").strip()[:2048] or None,
                 1 if f.get("show_excerpt") else 0, 1 if f.get("show_image") else 0, freq, sid,
                 f.get("usage_note","").strip()[:1000] or None))
            return redirect(url_for("sources_page"))
    return render_template("source_form.html", source=src, error=None,
                           categories=db.category_names(get_lang()), countries=db.DEFAULT_COUNTRIES)

@app.route("/sources/<int:sid>/toggle")
def source_toggle(sid):
    with db.get_db() as conn:
        conn.execute("UPDATE sources SET enabled = 1 - enabled WHERE id=?", (sid,))
    return redirect(url_for("sources_page"))

@app.route("/sources/<int:sid>/favorite")
def source_favorite(sid):
    with db.get_db() as conn:
        conn.execute("UPDATE sources SET favorite = 1 - favorite WHERE id=?", (sid,))
    return redirect(request.referrer or url_for("sources_page"))

@app.route("/sources/<int:sid>/delete", methods=["POST"])
def source_delete(sid):
    with db.get_db() as conn:
        conn.execute("DELETE FROM articles WHERE source_id=?", (sid,))
        conn.execute("DELETE FROM sources WHERE id=?", (sid,))
    return redirect(url_for("sources_page"))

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

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    error = None
    if request.method == "POST":
        if ADMIN_TOKEN and request.form.get("token") == ADMIN_TOKEN:
            session["is_admin"] = True
            return redirect(url_for("admin_dashboard"))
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

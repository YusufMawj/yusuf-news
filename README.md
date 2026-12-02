# YUSUF NEWS

**Your News. Your Sources. One Smart Platform.**
*(أخبارك. مصادرك. منصة ذكية واحدة.)*

An independent, copyright-first RSS/Atom news aggregation platform. Arabic-first (RTL)
with full English (LTR) support, dark/light themes, and a mobile-first responsive design.
Users — not the platform — decide which sources are aggregated. There is no fixed
publisher list and no fake news data: with zero sources the app shows an onboarding screen.

## Features

**Phase 1 (MVP)**
- Responsive homepage with Breaking/Latest news cards, Trending Topics (clearly labeled
  as platform-generated analysis), News by Country
- RSS 2.0 and Atom ingestion engine: server-side fetching, ETag/Last-Modified caching,
  retries, timeouts, size caps, safe redirect handling
- Source manager: add/edit/delete, enable/disable, test connection, sync now, per-source
  update frequency, favorites, country/category/language metadata, license URL,
  per-source excerpt and image display switches
- Source discovery: suggestions of official public feeds; nothing is added without the
  user's own submit
- 16 default categories + admin-created custom categories; 13 suggested countries +
  free-text country entry (no invented country associations)
- Search by keyword, filter by country / category / source / date / language,
  sort latest-first (default) or oldest-first, paginated (24/page)
- Copyright & Content Policy page with complaint form and documented review/takedown
  workflow (new → in review → resolved)
- Admin dashboard (token-protected): ingestion stats, source health, complaints,
  custom categories, sync-all
- Copyright-safe display: headline + publisher + date + original link always;
  excerpt only from the official feed; publisher thumbnails hot-linked only when
  explicitly enabled per source; every card has a "Read Original Article" button
- Guest mode: theme, language and bookmarks in browser storage (no account needed)

**Phase 2 (included)**
- Duplicate/related coverage detection: normalized headline + Jaccard title similarity
  (≥ 0.5) within a 36-hour window, shown as "Related Coverage" with separate links to
  each original article. Unrelated stories sharing only keywords are never merged.
- Saved articles (bookmarks, browser storage)
- Advanced source monitoring (sync status, errors, last sync on admin health page)

**Phase 3 (not built — by design)**
- AI summaries, personalized alerts, email digests, analytics. No paid services or APIs
  are used anywhere; phase 3 must not be activated without explicit approval.

## Security (see SECURITY.md)
- SSRF guard: http/https only, ports 80/443 only, DNS resolution checked against
  private/loopback/link-local/reserved ranges (blocks cloud metadata endpoints),
  redirects followed manually with re-validation at every hop (max 5)
- XSS: all imported HTML sanitized through a whitelist (no scripts/events/iframes);
  titles stored as plain text; excerpts re-sanitized at render time; strict CSP
  (`script-src 'self'`), nosniff, frame and referrer headers
- Admin endpoints require the `ADMIN_TOKEN` session; Flask sessions signed with `SECRET_KEY`
- SQL via parameterized queries; foreign keys and unique constraints enforced

## Run locally

```bash
pip install -r requirements.txt
cp .env.example .env   # set SECRET_KEY and ADMIN_TOKEN
python app.py          # serves on http://127.0.0.1:8000
```

A background thread syncs due sources every minute (per-source frequency, default 30 min).
To sync via cron instead: `DISABLE_SCHEDULER=1` and run `python sync_worker.py --once`.

## Deploy on Render (free tier) + Neon Postgres (free tier)

Render free web services do not support persistent disks, so SQLite alone would reset
on every redeploy. Use a free Neon Postgres database for persistence (SQLite remains
the default for local development).

1. Push this folder to a GitHub repo.
2. Create a free Neon database and copy its connection string
   (`postgresql://user:pass@host/dbname?sslmode=require`).
3. Render → New → Web Service → public Git repository:
   - Build command: `pip install -r requirements.txt`
   - Start command: `gunicorn app:app --bind 0.0.0.0:$PORT`
   - Plan: Free
4. Environment variables: `SECRET_KEY` (long random), `ADMIN_TOKEN` (strong),
   `DATABASE_URL` (the Neon connection string).
5. Free-tier services sleep when idle: the first request after idle is slow, and the
   in-process scheduler only runs while the service is awake. For reliable periodic
   sync use a free external cron hitting `/admin/sync-all`, or run
   `python sync_worker.py --once` as a scheduled job. (Render Cron Jobs and disks are
   paid features — do not enable without approval.)

## Notes
- No fake news data is seeded. The database starts empty by design.
- Database: SQLite by default. The suggested data structure in the master prompt maps
  to `sources`, `articles`, `categories`, `copyright_reports` (+ `norm_title` for
  clustering). Registered-user accounts and cross-device sync are future work (guest
  mode covers phase 1–2 requirements).

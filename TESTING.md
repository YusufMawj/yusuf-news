# YUSUF NEWS — Testing Report (Dec 3, 2026)

Tested locally (Flask dev server, Python 3.10, headless Chrome for visual checks) with
live feeds: BBC Arabic RSS, Sky News Arabia RSS, Al Jazeera English RSS, GitHub
CPython releases Atom.

## Tested successfully

| # | Acceptance test | Result |
|---|---|---|
| 1 | Add a valid RSS feed | PASS — BBC Arabic, Sky News Arabia, Al Jazeera EN ingested (24/92/25 entries) |
| 2 | Add a valid Atom feed | PASS — GitHub CPython releases.atom ingested (10 entries) |
| 3 | Reject malformed feed URLs | PASS — non-feed URL (`example.com`) → `malformed_feed`; bad scheme → `scheme_not_allowed`; SSRF targets rejected at add time |
| 4 | Disable and re-enable a source | PASS — toggle works, articles hidden/shown |
| 5 | Delete a source | PASS — source + its articles removed (cascade), confirmation prompt shown |
| 6 | Verify synchronization | PASS — manual sync and due-source sync; ETag/Last-Modified stored; sync status/errors recorded |
| 7 | Verify duplicate detection | PASS — two differently-worded titles of the same story matched (Jaccard ≥ 0.5, ≤36h apart) and shown as Related Coverage; a keyword-sharing unrelated story scored 0.18 and was NOT merged |
| 8 | Chronological sorting | PASS — latest-first default; oldest-first verified |
| 9 | Country and category filtering | PASS — `?country=United Kingdom` returns BBC only; `?country=Egypt` correctly returns "no results"; category filter returns tech feed only |
| 10 | Arabic RTL | PASS — default `dir="rtl"`, Arabic typography (Cairo font), screenshots verified |
| 11 | English LTR | PASS — `dir="ltr"`, full English UI via language switch |
| 12 | Dark and light modes | PASS — both themes screenshot-verified; cookie-backed, no inline scripts (CSP-safe) |
| 13 | Mobile responsiveness | PASS — 390px viewport screenshot verified; mobile-first CSS, nav wraps |
| 14 | Original article links | PASS — every card and reader page has "Read Original Article" (noopener) to the publisher URL |
| 15 | Full articles not copied | PASS — only feed excerpts stored (600 chars max, sanitized); reader page shows a notice that the full article is on the publisher's site |
| 16 | Unauthorized images not displayed | PASS — thumbnails off by default (`show_image=0`); none rendered until explicitly enabled per source; images never copied, only hot-linked when enabled |
| 17 | SSRF and XSS protection | PASS — localhost/private/metadata IPs and non-80/443 ports blocked, redirects re-validated; stored `<script>`/`onclick` payload in a title/excerpt rendered inert (autoescape + double sanitization); strict CSP present |
| 18 | RSS errors do not crash the app | PASS — 403 (Al Arabiya) and 404 feeds recorded as `error` status, UI and other syncs unaffected |

Also verified: onboarding screen with zero sources (no fake news data), trending-topics
labeling, search by keyword, date filters, pagination, favorites / "My Sources" filter,
bookmarks in browser storage, source discovery prefill (user approval required to save),
custom categories from admin, complaint submission and admin status workflow, admin auth
(302 to login when unauthenticated), security headers.

## Failed tests
- None.

## Not tested
- Load/performance under many sources (only 4 feeds tested).
- The in-process scheduler's long-term behavior (short-circuited in tests; sync functions
  were called directly). Render free-tier sleep behavior is documented in README.
- Screen-reader accessibility audit.

## Known limitations
- Guest mode keeps bookmarks/theme/language in browser storage only; registered accounts
  and cross-device sync are future work (Phase 1 allows guest mode).
- Related-coverage detection compares title word sets; very short titles may under-match.
- Trending Topics is simple keyword frequency from the last 48h of collected headlines,
  labeled in the UI as platform-generated analysis.
- Admin uses a single shared token (no per-user admin accounts).

## Sources library (Dec 3, 2026, local, SQLite)
Scripted run of 32 checks, all pass: first-run seeding (21 paused, none active), activate and
receive news, disable stops fetching and keeps old news, soft delete keeps articles, restore from
library with original data, unavailable sources cannot be added, add valid feed, duplicate
(including trailing-slash variant and library feed) rejected, invalid feed rejected with
draft option, draft never fetched, reload/re-init does not reseed, restore-defaults keeps custom
sources, edit does not alter the library, permanent delete. Visual check: desktop and mobile
Arabic RTL. NOT tested: Postgres (Neon) migration path, English UI of the new page, tablet width.

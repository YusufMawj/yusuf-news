# YUSUF NEWS — Source-Rights Check (release gate, Dec 3, 2026)

RSS parsing success is NOT permission to display publisher material. This check is
recorded next to the deploy approval and must hold before anything is deployed.

## Rules enforced in the build
1. Fresh install ships with ZERO sources and ZERO articles (news.db is gitignored and
   deleted before commit; no test feeds or rows exist in release data). First run shows
   the empty onboarding screen.
2. Source discovery is opt-in: suggestions only prefill the add form; a source is
   created only when the user presses Save, and each suggestion carries its per-source
   usage note into the source record (stored in `sources.usage_note`, shown on the
   source manager and the edit form).
3. Display permissions per source (enforced in templates):
   - Always shown: headline, publisher name, publication date, original article link.
   - Excerpt: only when the source's `show_excerpt` is on (default: off for
     terms-unconfirmed sources).
   - Images: only when the source's `show_image` is on (default: off everywhere);
     images are hot-linked from the publisher, never copied to our servers.
4. Uncertain feeds stay link-only: Sky News Arabia, Al Jazeera EN and Arab News
   suggestions default to headline+attribution+date+link until their RSS terms are
   confirmed.
5. BBC feeds (bbc.com/terms, section 15): feed content must remain unchanged with
   prominent linked credit to the BBC; use is personal and non-commercial — business
   use requires BBC permission. Suggestions default to excerpt on (content unchanged,
   credit linked on every card and reader page), images off. If YUSUF NEWS is ever
   used commercially, BBC feeds must be removed or written permission obtained first.
6. Paywalled/auth-protected feeds (HTTP 401/403) are recorded as errors, never
   circumvented.
7. Publishers can request removal via /copyright; verified complaints lead to
   immediate source disable or deletion.

## Update Dec 3, 2026: default sources library (pending owner approval to deploy)
- The release now ships a catalog of 35 named publishers (library.py). 21 have a feed that
  was fetched and parsed on 2026-12-03; 14 are listed as "No RSS available" (feed_url is
  empty, cannot be activated): Reuters, AP, AFP, Al Arabiya, SPA, MENA, SIS, Ahram Gate,
  Al-Masry Al-Youm, Shorouk, Masrawy, CNBC Arabia, FIFA, Goal.
- On first run the 21 feed-backed entries are copied into the user's list PAUSED. Nothing is
  fetched until the user switches a source on. No articles ship. (This replaces rule 1's
  "zero sources": the list is catalog metadata, not feeds in use.)
- Rule 3/4 defaults still apply: every library source is link-only except BBC (unchanged feed,
  linked credit, personal use); images off everywhere.
- Deleting a source soft-deletes it (hidden, restorable); "Delete permanently" removes it and
  its stored articles on request.

- Release approval: owner said "do the best and publish" (Dec 3 09:15). Chosen: ship preloaded-but-paused;
  source management (/sources*) requires the admin token, so visitors cannot add, enable or delete sources.

## Approval record
- Deploy approval by the owner: PENDING (he reviews in the morning; nothing deployed).
- This file, TESTING.md, COPYRIGHT.md and SECURITY.md ship with the code.

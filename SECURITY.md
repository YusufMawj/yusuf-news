# YUSUF NEWS — Security Notes

## SSRF protection (feed_engine.py)
- Only `http://` and `https://` feed URLs are accepted; ports restricted to 80/443.
- Hostnames are DNS-resolved at fetch time; every resolved IP is rejected if it is
  private (RFC1918), loopback, link-local (incl. 169.254.169.254 cloud metadata),
  multicast, reserved, or unspecified.
- Redirects are followed manually (max 5) and **every hop is re-validated** with the
  same checks, so a public URL cannot redirect into an internal network.
- 12s timeout, 6 MB size cap, 2 retries with backoff. Feeds that fail are marked
  `error` with the reason and never crash ingestion.

## XSS protection
- Imported feed HTML passes a whitelist sanitizer (`b/i/u/br/p/ul/ol/li/a/blockquote/span`
  only; `a` hrefs restricted to http/https with `rel="noopener noreferrer nofollow"`).
- Titles/authors are stored as plain text and rendered through template autoescaping.
- Excerpts are sanitized at ingestion **and** re-sanitized at render time.
- Strict Content-Security-Policy: `default-src 'self'`, `script-src 'self'` (no inline
  scripts), images limited to `self`/https/data, styles allow the Google Fonts CDN.
- `X-Content-Type-Options: nosniff`, `X-Frame-Options: SAMEORIGIN`,
  `Referrer-Policy: strict-origin-when-cross-origin`.
- No imported scripts are ever executed; external links use `noopener`.

## Access control
- Admin dashboard requires a session established with the `ADMIN_TOKEN` environment
  variable. All admin routes are behind `@admin_required`.
- Flask session cookies are signed with `SECRET_KEY`. Both must be set to strong values
  in production (see `.env.example`).

## Data
- All SQL uses parameterized queries. Unique constraint `(source_id, external_id)`
  prevents duplicate entries. `ON DELETE CASCADE` removes a source's articles with it.

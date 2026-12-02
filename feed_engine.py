"""YUSUF NEWS - RSS/Atom ingestion engine.

Security-first fetching:
- Only http/https feed URLs, ports 80/443.
- SSRF guard: DNS-resolved IPs are checked against private/loopback/link-local/
  reserved ranges; redirects are followed manually and every hop re-validated
  (this also blocks cloud-metadata endpoints such as 169.254.169.254).
- Timeouts, size cap, retry with backoff, ETag/Last-Conditional caching.
- All imported HTML is sanitized through sanitize.py before it is stored.
"""
import ipaddress, socket, time, hashlib
from urllib.parse import urlparse, urljoin
import requests
import feedparser
from sanitize import sanitize_html, strip_tags

MAX_REDIRECTS = 5
TIMEOUT = 12
MAX_BYTES = 6 * 1024 * 1024
RETRIES = 2
USER_AGENT = "YusufNews/1.0 (+independent RSS reader; respects publisher terms)"

class FeedError(Exception):
    pass

def _is_blocked_ip(ip_str):
    try:
        ip = ipaddress.ip_address(ip_str)
    except ValueError:
        return True
    return (ip.is_private or ip.is_loopback or ip.is_link_local or
            ip.is_multicast or ip.is_reserved or ip.is_unspecified)

def validate_url(url):
    """Return normalized URL or raise FeedError. Re-validates DNS each call."""
    if not url or len(url) > 2048:
        raise FeedError("invalid_url")
    p = urlparse(url.strip())
    if p.scheme not in ("http", "https"):
        raise FeedError("scheme_not_allowed")
    if not p.hostname:
        raise FeedError("invalid_url")
    if p.port not in (None, 80, 443):
        raise FeedError("port_not_allowed")
    try:
        infos = socket.getaddrinfo(p.hostname, p.port or (443 if p.scheme == "https" else 80),
                                   proto=socket.IPPROTO_TCP)
    except socket.gaierror:
        raise FeedError("dns_failed")
    for info in infos:
        if _is_blocked_ip(info[4][0]):
            raise FeedError("blocked_ip_range")
    return url.strip()

def fetch_feed(url, etag=None, last_modified=None):
    """Fetch + parse a feed. Returns dict: {status, entries, etag, last_modified, title}.
    status: ok | not_modified | error."""
    current = validate_url(url)
    headers = {"User-Agent": USER_AGENT, "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*"}
    if etag:
        headers["If-None-Match"] = etag
    if last_modified:
        headers["If-Modified-Since"] = last_modified

    resp = None
    for attempt in range(RETRIES + 1):
        try:
            hops = 0
            while True:
                resp = requests.get(current, headers=headers, timeout=TIMEOUT,
                                    allow_redirects=False, stream=True)
                if resp.is_redirect or resp.is_permanent_redirect:
                    hops += 1
                    if hops > MAX_REDIRECTS:
                        raise FeedError("too_many_redirects")
                    loc = resp.headers.get("Location", "")
                    nxt = urljoin(current, loc)
                    current = validate_url(nxt)  # re-validate every hop (SSRF)
                    continue
                break
            break
        except FeedError:
            raise
        except requests.RequestException as e:
            if attempt >= RETRIES:
                raise FeedError("network_error: %s" % type(e).__name__)
            time.sleep(1.5 * (attempt + 1))
    if resp is None:
        raise FeedError("network_error")

    if resp.status_code == 304:
        return {"status": "not_modified", "entries": [], "etag": etag, "last_modified": last_modified}
    if resp.status_code in (401, 403):
        raise FeedError("access_denied_http_%d" % resp.status_code)
    if resp.status_code >= 400:
        raise FeedError("http_%d" % resp.status_code)

    chunks, total = [], 0
    for chunk in resp.iter_content(65536):
        total += len(chunk)
        if total > MAX_BYTES:
            raise FeedError("feed_too_large")
        chunks.append(chunk)
    raw = b"".join(chunks)
    parsed = feedparser.parse(raw)
    if parsed.bozo and not parsed.entries and not getattr(parsed, "feed", None):
        raise FeedError("malformed_feed")
    if not parsed.entries and not parsed.feed.get("title"):
        raise FeedError("malformed_feed")

    entries = []
    for e in parsed.entries[:100]:
        link = (e.get("link") or "").strip()
        if not link.startswith(("http://", "https://")):
            continue
        title = strip_tags(e.get("title", ""))[:500]
        if not title:
            continue
        summary_raw = e.get("summary") or (e.get("content", [{}])[0].get("value") if e.get("content") else "") or ""
        excerpt = sanitize_html(summary_raw)[:600]
        author = strip_tags(e.get("author", ""))[:200] or None
        published = None
        for key in ("published_parsed", "updated_parsed"):
            t = e.get(key)
            if t:
                published = time.strftime("%Y-%m-%dT%H:%M:%S", t)
                break
        image = None
        for media in e.get("media_content", []) or []:
            if media.get("url", "").startswith("https://"):
                image = media["url"]; break
        if not image:
            for enc in e.get("enclosures", []) or []:
                if str(enc.get("type", "")).startswith("image/") and enc.get("href", "").startswith("https://"):
                    image = enc["href"]; break
        ext = e.get("id") or link
        external_id = hashlib.sha256(ext.encode("utf-8", "ignore")).hexdigest()[:40]
        entries.append({"external_id": external_id, "canonical_url": link[:2048],
                        "title": title, "author": author, "excerpt": excerpt,
                        "published_at": published, "image_url": image})
    return {"status": "ok", "entries": entries,
            "etag": resp.headers.get("ETag"), "last_modified": resp.headers.get("Last-Modified"),
            "title": strip_tags(parsed.feed.get("title", ""))[:200]}

def test_feed(url):
    """Validate a feed without storing anything. Returns (ok, message, sample_count)."""
    try:
        result = fetch_feed(url)
    except FeedError as e:
        return False, str(e), 0
    return True, result["status"], len(result["entries"])

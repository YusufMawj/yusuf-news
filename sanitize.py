"""Whitelist HTML sanitizer for imported feed content. No scripts, no events,
no iframes/objects; links forced to safe schemes with rel=noopener."""
from html.parser import HTMLParser
from html import escape

ALLOWED_TAGS = {"b", "strong", "i", "em", "u", "br", "p", "ul", "ol", "li", "a", "blockquote", "span"}
ALLOWED_SCHEMES = ("http://", "https://")

class _Sanitizer(HTMLParser):
    def __init__(self, strip_all=False):
        super().__init__(convert_charrefs=True)
        self.out = []
        self.strip_all = strip_all
    def handle_starttag(self, tag, attrs):
        if self.strip_all or tag not in ALLOWED_TAGS:
            return
        if tag == "a":
            href = ""
            for k, v in attrs:
                if k.lower() == "href" and v and v.strip().lower().startswith(ALLOWED_SCHEMES):
                    href = v.strip()
            if href:
                self.out.append('<a href="%s" target="_blank" rel="noopener noreferrer nofollow">' % escape(href, quote=True))
            return
        self.out.append("<%s>" % tag)
    def handle_endtag(self, tag):
        if not self.strip_all and tag in ALLOWED_TAGS and tag != "br":
            self.out.append("</%s>" % tag)
    def handle_data(self, data):
        self.out.append(escape(data))
    def handle_entityref(self, name):
        self.out.append("&%s;" % name)

def sanitize_html(raw, strip_all=False):
    if not raw:
        return ""
    s = _Sanitizer(strip_all=strip_all)
    try:
        s.feed(raw[:20000])
    except Exception:
        return escape(raw[:2000])
    return "".join(s.out)


class _Stripper(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.out = []
    def handle_data(self, data):
        self.out.append(data)

def strip_tags(raw):
    """Plain text with all markup removed and entities decoded. Safe to store
    and render through normal template autoescaping."""
    if not raw:
        return ""
    p = _Stripper()
    try:
        p.feed(raw[:20000])
    except Exception:
        return raw[:2000]
    return "".join(p.out)

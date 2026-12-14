"""Fresh News: approved RSS links, bounded in-process RAM cache, no article archive."""
import hashlib
import http.client
import ipaddress
import json
import re
import socket
import ssl
import threading
import time
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from concurrent.futures import ThreadPoolExecutor
from html import unescape
from html.parser import HTMLParser
from collections import deque
from urllib.parse import urlsplit, urljoin
from defusedxml import ElementTree
from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request, session
from itsdangerous import URLSafeTimedSerializer, BadSignature
import chat_store as store
import chat_news_ai as news_ai
from news_default_sources import DEFAULT_SOURCES
from chat_auth import login_required, admin_required, csrf_required

bp = Blueprint("fresh_news", __name__)
CATEGORIES = ("Zpravodajství", "Regionální", "Česko", "Svět", "Politika", "Ekonomika", "Sport",
              "Technologie", "Věda", "Kultura", "Bydlení", "Psychologie", "Vztahy", "Zdraví",
              "Rodina", "Cestování", "Auto", "Podnikání", "Finance", "Příroda", "Gastronomie")
DEFAULTS = {"categories": list(CATEGORIES), "foreign": True, "regions": ""}
CACHE_TTL = 600
CACHE_LIMIT = 128
PAGE_SIZE = 6
MAX_BYTES = 524288
_lock = threading.Lock()
_cache = {}
_inflight = set()
_pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="fresh-news")
_submissions = {}
FRAME_ANCESTORS = "https://freshcrackers.cz https://www.freshcrackers.cz"


def clean(value, size):
    return " ".join(unescape(re.sub(r"<[^>]*>", "", str(value or ""))).split())[:size]


def url(value):
    value = str(value or "").strip()
    if not value or len(value) > 1800 or any(ord(c) < 33 for c in value) or any(c in value for c in "\\<>"):
        raise ValueError("Neplatná URL.")
    p = urlsplit(value)
    if p.scheme != "https" or not p.hostname or p.username or p.password or p.port not in (None, 443):
        raise ValueError("Použij veřejnou HTTPS adresu.")
    host = p.hostname.encode("idna").decode("ascii").lower()
    if not re.fullmatch(r"(?:[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}", host):
        raise ValueError("Použij veřejnou doménu.")
    if host.endswith((".local", ".internal", ".localhost", ".lan", ".home", ".test", ".invalid", ".onion")):
        raise ValueError("Nepovolená doména.")
    if re.search(r"(?:^|&)(?:token|secret|password|api.?key|auth|nonce)=", p.query, re.I):
        raise ValueError("URL nesmí obsahovat přístupové údaje.")
    return p._replace(netloc=host, fragment="").geturl()


def public_ips(host):
    addresses = list(dict.fromkeys(x[4][0] for x in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM)))
    if not addresses or any(not ipaddress.ip_address(a).is_global or ipaddress.ip_address(a).is_multicast for a in addresses):
        raise ValueError("Neveřejný síťový cíl.")
    return addresses


def fetch_public(address, article_host=None):
    # Every redirect gets a new validation. Pin TCP to the validated IP;
    # TLS still validates the original hostname. No cookies, proxy or credentials.
    deadline = time.monotonic() + 8
    for _ in range(3):
        p = urlsplit(url(address))
        if article_host and not (p.hostname == article_host or p.hostname.endswith('.'+article_host)):
            raise ValueError('Článek odkazuje mimo schválenou doménu.')
        ips = public_ips(p.hostname)
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise TimeoutError()
        conn = http.client.HTTPSConnection(p.hostname, 443, timeout=min(remaining, 3), context=ssl.create_default_context())
        conn._create_connection = lambda _addr, timeout, source_address=None: socket.create_connection((ips[0], 443), timeout, source_address)
        try:
            target = p.path or "/"
            if p.query:
                target += "?" + p.query
            conn.request("GET", target, headers={"Accept": ("text/html" if article_host else "application/rss+xml, application/atom+xml, application/xml, text/xml"), "Accept-Encoding": "identity", "User-Agent": "FreshNews/1.0"})
            response = conn.getresponse()
            if response.status in (301, 302, 303, 307, 308):
                address = urljoin(address, response.getheader("Location") or "")
                continue
            if response.status != 200 or response.getheader("Content-Encoding", "identity").lower() != "identity":
                raise ValueError("Zdroj není dostupný.")
            chunks = bytearray()
            while len(chunks) <= MAX_BYTES:
                if time.monotonic() > deadline:
                    raise TimeoutError()
                chunk = response.read1(min(16384, MAX_BYTES + 1 - len(chunks)))
                if not chunk:
                    break
                chunks.extend(chunk)
                if len(chunks) > MAX_BYTES:
                    raise ValueError("RSS je příliš velké.")
            return bytes(chunks), url(address)
        finally:
            conn.close()
    raise ValueError("Příliš mnoho přesměrování.")


def local_tag(element):
    return element.tag.rsplit("}", 1)[-1].lower()


def parse_date(value):
    try:
        try:
            dt = parsedate_to_datetime(value)
        except (ValueError, TypeError):
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            return ""
        return dt.astimezone(timezone.utc).isoformat()
    except (ValueError, TypeError, OverflowError, AttributeError):
        return ""


class FeedImageParser(HTMLParser):
    """Extract only image URLs from supplied RSS HTML; never fetch article pages."""
    def __init__(self, base):
        super().__init__(convert_charrefs=True)
        self.base=base
        self.image=None
    def handle_starttag(self, tag, attrs):
        if tag.lower()!="img" or self.image:return
        a=dict(attrs)
        # Exclude tiny tracking pixels; lazy-loaded WP images commonly use data-src.
        if a.get("width") in ("0","1") or a.get("height") in ("0","1"):return
        for candidate in (a.get("data-src"),a.get("data-lazy-src"),a.get("src")):
            if not candidate:continue
            try:self.image=url(urljoin(self.base,candidate));return
            except (ValueError,UnicodeError):pass


def parse_feed(raw, base):
    root = ElementTree.fromstring(raw)
    if local_tag(root) not in ("rss", "feed", "rdf"):
        raise ValueError("Nejde o RSS ani Atom.")
    items = []
    for node in root.iter():
        if local_tag(node) not in ("item", "entry"):
            continue
        if len(items) >= 30:
            break
        title = link = date = ""
        for child in node:
            tag = local_tag(child)
            if tag == "title":
                title = clean("".join(child.itertext()), 350)
            elif tag == "link" and not link and child.get("rel", "alternate") == "alternate":
                link = child.get("href") or child.text or ""
            elif tag in ("pubdate", "published", "updated", "date") and not date:
                date = parse_date(child.text or "")
        try:
            link = url(urljoin(base, link)) if link else ""
        except (ValueError, UnicodeError):
            continue
        if title and link:
            item = {"title": title, "url": link, "date": date}
            # Only URLs provided by the approved feed; no page scraping,
            # downloading, proxying or persistent image storage.
            for child in node.iter():
                tag = local_tag(child)
                namespace = child.tag.rsplit("}", 1)[0].lstrip("{") if "}" in child.tag else ""
                mime = (child.get("type") or "").lower()
                candidate = ""
                if namespace.rstrip("/") == "http://search.yahoo.com/mrss" and (
                        tag == "thumbnail" or tag == "content" and (mime.startswith("image/") or child.get("medium") == "image")):
                    candidate = child.get("url") or ""
                elif tag == "enclosure" and mime.startswith("image/"):
                    candidate = child.get("url") or ""
                elif tag == "link" and child.get("rel") == "enclosure" and mime.startswith("image/"):
                    candidate = child.get("href") or ""
                elif tag == "image":
                    candidate = child.get("url") or child.get("href") or (child.text or "").strip()
                    if not candidate:
                        candidate = next(((x.text or "").strip() for x in child if local_tag(x) == "url"), "")
                if candidate:
                    try:
                        item["image"] = url(urljoin(base, candidate))
                        break
                    except (ValueError, UnicodeError):
                        pass
            if not item.get("image"):
                # Standard WordPress RSS puts HTML into CDATA content:encoded or description.
                for field in ("encoded","content","description","summary"):
                    for child in node:
                        if local_tag(child)!=field:continue
                        parser=FeedImageParser(link)
                        try:parser.feed((child.text or "")[:262144])
                        except (ValueError,UnicodeError):continue
                        if parser.image:
                            item["image"]=parser.image
                            break
                    if item.get("image"):break
            items.append(item)
    return items


def _refresh(address):
    try:
        raw, base = fetch_public(address)
        result = (parse_feed(raw, base), True)
        ttl = CACHE_TTL
    except Exception:
        result = ([], False)
        ttl = 60
    with _lock:
        now = time.monotonic()
        for key in list(_cache):
            if _cache[key][0] <= now:
                _cache.pop(key, None)
        while len(_cache) >= CACHE_LIMIT:
            _cache.pop(next(iter(_cache)))
        _cache[address] = (now + ttl, result)
        _inflight.discard(address)
    return result


def feed_batch(addresses):
    """Submit a bounded page in parallel, with one shared request deadline."""
    pending = {}
    ready = {}
    now = time.monotonic()
    with _lock:
        for key in list(_cache):
            if _cache[key][0] <= now:
                _cache.pop(key, None)
        for address in dict.fromkeys(addresses):
            if address in _cache:
                ready[address] = _cache[address][1]
            elif address not in _inflight and len(_inflight) < 12:
                _inflight.add(address)
                pending[address] = _pool.submit(_refresh, address)
    deadline = now + 10
    for address, future in pending.items():
        try:
            ready[address] = future.result(timeout=max(0, deadline - time.monotonic()))
        except TimeoutError:
            pass
    return ready


def media_key(row):
    return urlsplit(row["website"]).hostname.removeprefix("www.")


def preferences(uid):
    row = store.fetchone("SELECT preferences_json FROM chat_news_preferences WHERE user_id=%s", (uid,))
    try:
        data = json.loads(row["preferences_json"]) if row else {}
        return {"categories": [c for c in data.get("categories", DEFAULTS["categories"]) if c in CATEGORIES],
                "foreign": data.get("foreign", True) is True, "regions": str(data.get("regions", ""))[:500]}
    except (ValueError, TypeError, AttributeError, KeyError):
        return dict(DEFAULTS)


def sources():
    return store.fetchall("SELECT id,name,website,feed_url,language,country,region,category,translate_titles,article_allowed FROM chat_news_sources WHERE status='active' ORDER BY id")


def select_sources(rows, prefs, category, favorites, favorite_only=False):
    selected = []
    regions = [r.strip().casefold() for r in prefs["regions"].split(",") if r.strip()]
    for row in rows:
        key = media_key(row)
        if not prefs["foreign"] and (row["country"].upper() != "CZ" or row["language"].lower() != "cs"):
            continue
        if favorite_only and key not in favorites:
            continue
        if not favorite_only:
            if category != "Pro mě" and row["category"] != category:
                continue
            if category == "Pro mě" and row["category"] not in prefs["categories"]:
                continue
            if row["category"] == "Regionální" and regions and not any(r in row["region"].casefold() for r in regions):
                continue
        selected.append(row)
    # Round-robin across publishers, so many feeds from one publisher do not dominate.
    groups = {}
    for row in selected:
        groups.setdefault(media_key(row), []).append(row)
    out = []
    while groups:
        for key in list(groups):
            out.append(groups[key].pop(0))
            if not groups[key]:
                del groups[key]
    return out


def balanced_publishers(rows,favorites):
    """Group by publisher domain; alternate categories within each publisher.
    First pass across categories, favorite as a tie-break only, never by volume.
    """
    publishers={}
    for row in rows:
        publishers.setdefault(media_key(row),[]).append(row)
    buckets={}
    for key,feeds in publishers.items():
        categories={}
        for row in feeds:categories.setdefault(row["category"],deque()).append(row)
        ordered=[]
        while categories:
            for category in list(categories):
                ordered.append(categories[category].popleft())
                if not categories[category]:del categories[category]
        buckets.setdefault(ordered[0]["category"],[]).append((key,ordered))
    for group in buckets.values():group.sort(key=lambda pair:(pair[0] not in favorites,pair[0]))
    out=[]
    while buckets:
        for category in list(buckets):
            out.append(buckets[category].pop(0))
            if not buckets[category]:del buckets[category]
    return out


def balanced_page(rows,page,favorites):
    # One feed per publisher per round; all publishers receive a turn before
    # a publisher repeats. A publisher with several feeds rotates between them.
    groups=balanced_publishers(rows,favorites)
    if not groups:return [],0,False
    pages=(len(groups)+PAGE_SIZE-1)//PAGE_SIZE
    round_no,slot=divmod(page,pages)
    if round_no>=max(len(feeds)*30 for _,feeds in groups):return [],0,False
    chunk=[]
    for _,feeds in groups[slot*PAGE_SIZE:(slot+1)*PAGE_SIZE]:
        if round_no>=len(feeds)*30:continue
        row=feeds[round_no%len(feeds)]
        chunk.append((row,round_no//len(feeds)))
    has_more=page+1<pages*max(len(feeds)*30 for _,feeds in groups)
    return chunk,round_no,has_more


def next_balanced_page(rows,page,favorites,loaded):
    groups=balanced_publishers(rows,favorites)
    if not groups:return None
    pages=(len(groups)+PAGE_SIZE-1)//PAGE_SIZE
    bound=pages*max(len(feeds)*30 for _,feeds in groups)
    now=time.monotonic()
    with _lock:
        known={k:v[1] for k,v in _cache.items() if v[0]>now}
    known.update(loaded)
    for candidate in range(page+1,bound):
        round_no,slot=divmod(candidate,pages)
        for _,feeds in groups[slot*PAGE_SIZE:(slot+1)*PAGE_SIZE]:
            if round_no>=len(feeds)*30:continue
            row=feeds[round_no%len(feeds)]
            offset=round_no//len(feeds)
            if row["feed_url"] not in known:return candidate
            items,ok=known[row["feed_url"]]
            if ok and offset<len(items):return candidate
            # Failed feeds may recover on a later refresh; don't loop over 30 empty pages.
    return None


def _favorite_keys(uid):
    return {r["media_key"] for r in store.fetchall("SELECT media_key FROM chat_news_favorites WHERE user_id=%s", (uid,))}


def digest(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


@bp.get("/news")
def index():
    uid = g.user["id"] if g.user else None
    prefs = preferences(uid) if uid else DEFAULTS
    favorites = _favorite_keys(uid) if uid else set()
    rows = sources()
    media = {}
    for row in rows:
        if not prefs["foreign"] and (row["country"].upper() != "CZ" or row["language"].lower() != "cs"):
            continue
        media.setdefault(media_key(row), row)
    view = request.args.get("view", "feed")
    if view not in ("feed", "favorites", "saved"):
        abort(404)
    if view != "feed" and not uid:
        return redirect("/account/register")
    category = request.args.get("category", "Pro mě")
    if category not in ("Pro mě", *CATEGORIES):
        abort(400)
    try:
        page = max(0, min(10000, int(request.args.get("page", 0))))
    except ValueError:
        abort(400)
    selected = select_sources(rows, prefs, category, favorites, view == "favorites")
    if view == "favorites" and request.args.get("media"):
        selected = [r for r in selected if media_key(r) == request.args["media"]]
    return render_template("news.html", categories=prefs["categories"], category=category, view=view,
                           page=page, media=media, favorites=favorites,
                           selected_media=request.args.get("media", ""),
                           saved=store.fetchall("SELECT url,source_name FROM chat_news_bookmarks WHERE user_id=%s ORDER BY created_at DESC LIMIT 200", (uid,)) if uid and view=="saved" else [],
                           has_sources=bool(selected))


@bp.get("/api/news/feed")
def feed():
    uid = g.user["id"] if g.user else None
    prefs = preferences(uid) if uid else DEFAULTS
    favorites = _favorite_keys(uid) if uid else set()
    favorite_only = request.args.get("view") == "favorites"
    if favorite_only and not uid:
        abort(401)
    category = request.args.get("category", "Pro mě")
    if category not in ("Pro mě", *CATEGORIES):
        abort(400)
    try:
        page = max(0, min(10000, int(request.args.get("page", 0))))
    except ValueError:
        abort(400)
    rows = select_sources(sources(), prefs, category, favorites, favorite_only)
    if favorite_only and request.args.get("media"):
        rows = [r for r in rows if media_key(r) == request.args["media"]]
    # At most six sources per request and three network workers per process.
    start = page * PAGE_SIZE
    balanced=category=="Pro mě" and not favorite_only
    if balanced:
        selections,round_no,has_more=balanced_page(rows,page,favorites)
        chunk=[row for row,_ in selections]
        offsets={row["id"]:offset for row,offset in selections}
    else:
        chunk=rows[start:start+PAGE_SIZE]
        has_more=start+PAGE_SIZE<len(rows)
    items, unavailable, seen = [], 0, set()
    loaded = feed_batch([row["feed_url"] for row in chunk])
    for row in chunk:
        news, ok = loaded.get(row["feed_url"], ([], None))
        if ok is not True:
            unavailable += 1
        if balanced:
            # Sort within this publisher, not globally by publishing volume.
            news=sorted(news,key=lambda item:item["date"],reverse=True)
            index=offsets[row["id"]]
            news=news[index:index+1]
        for item in news:
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            items.append(dict(item, source=row["name"], media=media_key(row), language=row["language"],
                              country=row["country"], category=row["category"], translate_titles=bool(row["translate_titles"]),
                              article_allowed=bool(row["article_allowed"]), article_token=_article_signer().dumps([row["id"],item["url"]]),
                              click_token=_click_signer().dumps(row["id"])))
    if not balanced:items.sort(key=lambda i: i["date"], reverse=True)
    next_page=next_balanced_page(rows,page,favorites,loaded) if balanced else (page+1 if has_more else None)
    news_ai.translate_titles(items)
    return jsonify(items=items, unavailable=unavailable, more=next_page is not None, next_page=next_page, sources=len(chunk))


@bp.post("/account/news/preferences")
@login_required
@csrf_required
def save_preferences():
    data = {"categories": [c for c in CATEGORIES if c in request.form.getlist("categories")],
            "foreign": request.form.get("foreign") == "1", "regions": clean(request.form.get("regions"), 500)}
    with store.transaction() as cur:
        cur.execute("INSERT INTO chat_news_preferences(user_id,preferences_json) VALUES(%s,%s) ON DUPLICATE KEY UPDATE preferences_json=VALUES(preferences_json)",
                    (g.user["id"], json.dumps(data, ensure_ascii=False)))
    session.pop("fresh_news_proposal",None)
    flash("Nastavení Fresh News bylo uloženo.", "success")
    return redirect("/account/profile#fresh-news")


@bp.post("/api/news/favorite")
@login_required
@csrf_required
def favorite():
    data = request.get_json(silent=True) or {}
    key = str(data.get("media", ""))
    if key not in {media_key(r) for r in sources()}:
        abort(400)
    with store.transaction() as cur:
        if data.get("enabled") is True:
            cur.execute("INSERT IGNORE INTO chat_news_favorites(user_id,media_key) VALUES(%s,%s)", (g.user["id"], key))
        else:
            cur.execute("DELETE FROM chat_news_favorites WHERE user_id=%s AND media_key=%s", (g.user["id"], key))
    return jsonify(ok=True)


@bp.post("/api/news/bookmark")
@login_required
@csrf_required
def bookmark():
    data = request.get_json(silent=True) or {}
    try:
        address = url(data.get("url"))
    except (ValueError, UnicodeError):
        abort(400)
    uid = g.user["id"]
    key = digest(address)
    with store.transaction() as cur:
        if data.get("enabled") is True:
            cur.execute("SELECT id FROM chat_users WHERE id=%s FOR UPDATE", (uid,))
            cur.execute("SELECT COUNT(*) AS n FROM chat_news_bookmarks WHERE user_id=%s", (uid,))
            if cur.fetchone()["n"] >= 200:
                return jsonify(ok=False,error="Limit 200 uložených odkazů."), 409
            cur.execute("INSERT IGNORE INTO chat_news_bookmarks(user_id,url_hash,url,source_name) VALUES(%s,%s,%s,%s)",
                        (uid, key, address, clean(data.get("source"),160)))
        else:
            cur.execute("DELETE FROM chat_news_bookmarks WHERE user_id=%s AND url_hash=%s", (uid,key))
    return jsonify(ok=True)


@bp.get("/api/news/bookmarks")
@login_required
def bookmarks():
    return jsonify(urls=[r["url"] for r in store.fetchall("SELECT url FROM chat_news_bookmarks WHERE user_id=%s", (g.user["id"],))], favorites=sorted(_favorite_keys(g.user["id"])))


def source_form(form, public=False):
    name = clean(form.get("name"),160)
    website = url(form.get("website"))
    feed_url = url(form.get("feed_url"))
    language = clean(form.get("language"),8).lower()
    country = clean(form.get("country"),80).upper()
    category = form.get("category", "")
    contact = clean(form.get("contact_name"),160)
    email = clean(form.get("contact_email"),254)
    if not name or not re.fullmatch(r"[a-z]{2,3}(?:-[a-z]{2})?", language) or not re.fullmatch(r"[A-Z]{2}",country) or category not in CATEGORIES:
        raise ValueError("Vyplň název, jazyk (např. cs), zemi (CZ) a kategorii.")
    if public and (not contact or not email or form.get("consent") != "1"):
        raise ValueError("Doplň kontaktní údaje a potvrzení oprávnění.")
    if email and not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+",email):
        raise ValueError("Neplatný kontaktní e-mail.")
    status = "pending" if public else form.get("status", "pending")
    if status not in ("active","pending","disabled"):
        raise ValueError("Neplatný stav.")
    return (name,website,feed_url,digest(feed_url),language,country,clean(form.get("region"),160),category,contact,email,status)


@bp.route("/admin/news", methods=["GET","POST"])
@admin_required
def admin():
    if request.method == "POST":
        return _admin_write()
    rows = store.fetchall("SELECT s.*, (SELECT COALESCE(SUM(c.clicks),0) FROM chat_news_clicks c WHERE c.source_id=s.id AND c.day>=UTC_DATE()-INTERVAL 29 DAY) AS clicks_30d FROM chat_news_sources s ORDER BY status='pending' DESC, name, id")
    return render_template("admin_news.html", rows=rows, categories=CATEGORIES,
                           embed='<iframe src="https://chat.freshcrackers.cz/news/submit" title="Přidat médium do Fresh News" width="100%" height="850" loading="lazy"></iframe>')


@csrf_required
def _admin_write():
    try:
        action = request.form.get("action")
        rid = int(request.form.get("id", "0"))
        with store.transaction() as cur:
            if action == "seed":
                for name,website,feed_url,language,country,region,category,note in DEFAULT_SOURCES:
                    cur.execute("INSERT IGNORE INTO chat_news_sources(name,website,feed_url,feed_hash,language,country,region,category,rights_note,status) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,'pending')",
                                (name,website,feed_url,digest(feed_url),language,country,region,category,note))
            elif action == "delete" and rid:
                cur.execute("DELETE FROM chat_news_sources WHERE id=%s", (rid,))
            elif action == "save":
                vals = source_form(request.form)
                note=clean(request.form.get("rights_note"),1000)
                title_ok=request.form.get("translate_titles")=="1"
                article_ok=request.form.get("article_allowed")=="1"
                if (title_ok or article_ok or vals[-1]=="active") and not note:
                    raise ValueError("Před aktivací nebo překladem zapiš ověřené podmínky či oprávnění zdroje.")
                if rid:
                    cur.execute("UPDATE chat_news_sources SET name=%s,website=%s,feed_url=%s,feed_hash=%s,language=%s,country=%s,region=%s,category=%s,contact_name=%s,contact_email=%s,status=%s,translate_titles=%s,article_allowed=%s,rights_note=%s WHERE id=%s", (*vals,int(title_ok),int(article_ok),note,rid))
                else:
                    cur.execute("INSERT INTO chat_news_sources(name,website,feed_url,feed_hash,language,country,region,category,contact_name,contact_email,status,translate_titles,article_allowed,rights_note) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", (*vals,int(title_ok),int(article_ok),note))
            else:
                abort(400)
        flash("Zdroj byl aktualizován.", "success")
    except (ValueError, UnicodeError) as exc:
        flash(str(exc), "error")
    except store.pymysql.IntegrityError:
        flash("Tento RSS feed už je evidovaný.", "error")
    return redirect("/admin/news")


def _signer():
    return URLSafeTimedSerializer(current_app.secret_key, salt="fresh-news-public-submit-v1")


@bp.route("/news/submit", methods=["GET","POST"])
def submit():
    # Cross-origin iframe: signed form token instead of a third-party session cookie.
    g.embed_frame_origin = FRAME_ANCESTORS
    error = ""
    if request.method == "POST":
        if request.headers.get("Origin") not in (None, "https://chat.freshcrackers.cz", request.host_url.rstrip("/")):
            abort(403)
        try:
            if _signer().loads(request.form.get("form_token",""), max_age=3600) != "submit":
                abort(403)
        except BadSignature:
            abort(403)
        if request.form.get("homepage"):
            abort(400)
        # Bounded per-worker abuse throttle. Pending requests never trigger network I/O.
        now = time.monotonic()
        ip = digest(request.remote_addr or "unknown")
        with _lock:
            for k in list(_submissions):
                if _submissions[k][0] <= now:
                    _submissions.pop(k, None)
            expiry, count = _submissions.get(ip, (now+3600,0))
            if count >= 5 or len(_submissions) >= 4096:
                abort(429)
            _submissions[ip] = (expiry,count+1)
        try:
            vals = source_form(request.form, public=True)
            with store.transaction() as cur:
                cur.execute("INSERT INTO chat_news_sources(name,website,feed_url,feed_hash,language,country,region,category,contact_name,contact_email,status) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", vals)
            return render_template("news_submit.html", success=True, categories=CATEGORIES, form_token="")
        except (ValueError, UnicodeError) as exc:
            error = str(exc)
        except store.pymysql.IntegrityError:
            error = "Tento zdroj již evidujeme."
    return render_template("news_submit.html", error=error, categories=CATEGORIES, form_token=_signer().dumps("submit"))


def _article_signer():
    return URLSafeTimedSerializer(current_app.secret_key,salt="fresh-news-article-v1")

def _click_signer():
    return URLSafeTimedSerializer(current_app.secret_key,salt="fresh-news-click-v1")

@bp.post("/api/news/click")
def click():
    # Aggregate only; never record IP, user ID, article URL or title in SQL.
    if request.headers.get("Sec-Fetch-Site") not in (None,"same-origin"):
        abort(403)
    data=request.get_json(silent=True) or {}
    if not isinstance(data,dict):abort(400)
    try: sid=int(_click_signer().loads(data.get("token",""),max_age=1800))
    except (BadSignature,TypeError,ValueError):abort(400)
    with store.transaction() as cur:
        cur.execute("INSERT INTO chat_news_clicks(source_id,day,clicks) SELECT id,UTC_DATE(),1 FROM chat_news_sources WHERE id=%s AND status='active' ON DUPLICATE KEY UPDATE clicks=clicks+1",(sid,))
    return jsonify(ok=True)

def configuration_intent(message):
    return bool(re.match(r"^\s*(?:prosím\s+)?(?:nastav|sestav|uprav|vytvoř)\b.{0,80}\bfresh news\b",message,re.I|re.S))

def preference_proposal(prompt):
    if not isinstance(prompt,str) or not 1<=len(prompt.strip())<=2000:
        raise news_ai.NewsAIError("Zadání musí mít nejvýše 2000 znaků.")
    out=news_ai.engine("preferences",prompt.strip()).get("output")
    if not isinstance(out,dict) or not isinstance(out.get("categories"),list) or not isinstance(out.get("regions"),str) or not isinstance(out.get("foreign"),bool):
        raise news_ai.NewsAIError("Neplatný návrh.")
    return {"categories":[x for x in CATEGORIES if x in out["categories"]],"regions":clean(out["regions"],500),"foreign":out["foreign"]}

def proposed_profile(uid):
    proposal=session.get("fresh_news_proposal")
    if isinstance(proposal,dict) and proposal.get("uid")==uid and proposal.get("until",0)>time.time():
        return proposal.get("preferences")
    return None

def configure_from_chat(prompt,uid):
    try:
        proposal=preference_proposal(prompt)
        # Only structured preferences; no prompt, article content or chat history.
        session["fresh_news_proposal"]={"uid":uid,"until":int(time.time())+600,"preferences":proposal}
        topics=", ".join(proposal["categories"]) or "žádná témata"
        return ("Připravil jsem návrh tvého Fresh News. Témata: "+topics+
            ". Zahraniční média: "+("ano" if proposal["foreign"] else "ne")+
            ". Regiony: "+(proposal["regions"] or "bez omezení")+
            ". [Zkontrolovat a uložit nastavení](https://chat.freshcrackers.cz/account/profile#fresh-news). Zatím jsem nic nezměnil.")
    except news_ai.NewsAIError as exc:
        return str(exc)+" [Nastav si Fresh News ručně](https://chat.freshcrackers.cz/account/profile#fresh-news)."

@bp.post("/api/news/preferences/propose")
@login_required
@csrf_required
def propose_preferences():
    data=request.get_json(silent=True) or {}
    if not isinstance(data,dict):abort(400)
    prompt=data.get("prompt")
    if not isinstance(prompt,str) or not 1<=len(prompt.strip())<=2000:abort(400)
    try:
        return jsonify(ok=True,proposal=preference_proposal(prompt))
    except news_ai.NewsAIError as exc:return jsonify(ok=False,error=str(exc)),503

def _article_context(token):
    try:
        sid,address=_article_signer().loads(token,max_age=3600)
        address=url(address)
        sid=int(sid)
    except (BadSignature,ValueError,TypeError,UnicodeError):abort(400)
    row=store.fetchone("SELECT id,name,website,feed_url,language,article_allowed FROM chat_news_sources WHERE id=%s AND status='active'",(sid,))
    if not row:abort(404)
    return row,address

@bp.post("/api/news/article")
@login_required
@csrf_required
def article_ai():
    data=request.get_json(silent=True) or {}
    if not isinstance(data,dict):abort(400)
    kind=data.get("kind")
    if kind not in ("article","question"):abort(400)
    row,address=_article_context(data.get("token",""))
    if not news_ai.enabled():return jsonify(ok=False,error="Soukromé AI zpracování zatím není aktivní."),503
    if not g.user.get("fresh_user_id"):return jsonify(ok=False,error="Propoj účet s Fresh AI Engine."),403
    try:
        if kind=="question":
            question=data.get("question")
            if not isinstance(question,str) or not 1<=len(question.strip())<=700:abort(400)
        if row["article_allowed"]:
            try:
                raw,_=fetch_public(address,article_host=media_key(row))
                body=news_ai.extract_article(raw)
                scope="text získaný z veřejné stránky"
            except (ValueError,OSError,TimeoutError,news_ai.NewsAIError):
                if kind=="article":raise news_ai.NewsAIError("Článek se nepodařilo bezpečně načíst. Otevři originál.") from None
                body=""
        else:
            if kind=="article":raise news_ai.NewsAIError("Pro tento zdroj nemáme potvrzené oprávnění k překladu článku.")
            body=""
        if kind=="article":
            result=news_ai.engine("article",body,g.user)
        else:
            if not body:
                # A source may be discussed based on its published title only;
                # no article body retrieval when permission was not granted.
                with _lock:
                    cached=_cache.get(row["feed_url"])
                    rows=cached[1][0] if cached and cached[0]>time.monotonic() else []
                    title=next((x["title"] for x in rows if x["url"]==address),"")
                if not title:raise news_ai.NewsAIError("Titulek už není v dočasné paměti. Vrať se do feedu a obnov jej.")
                body="K dispozici je pouze titulek, nikoliv text článku: "+title
                scope="pouze titulek, nikoliv obsah článku"
            result=news_ai.engine("question",{"source":row["name"]+" ("+scope+")","article":body[:11000],"question":question.strip()},g.user)
        output=result.get("output")
        if not isinstance(output,str) or not output.strip():raise news_ai.NewsAIError("AI nevrátila použitelnou odpověď.")
        return jsonify(ok=True,output=output,scope=scope,credits_charged=result.get("credits_charged",0),source=row["name"],url=address)
    except news_ai.NewsAIError as exc:return jsonify(ok=False,error=str(exc)),503

@bp.get("/news/article")
def article():
    return render_template("news_article.html",ai_enabled=news_ai.enabled(), categories=(preferences(g.user["id"]) if g.user else DEFAULTS)["categories"],view="article",category="")

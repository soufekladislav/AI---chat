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
from urllib.parse import urlsplit, urljoin
from defusedxml import ElementTree
from flask import Blueprint, abort, current_app, flash, g, jsonify, redirect, render_template, request
from itsdangerous import URLSafeTimedSerializer, BadSignature
import chat_store as store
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


def fetch_public(address):
    # Every redirect gets a new validation. Pin TCP to the validated IP;
    # TLS still validates the original hostname. No cookies, proxy or credentials.
    deadline = time.monotonic() + 8
    for _ in range(3):
        p = urlsplit(url(address))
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
            conn.request("GET", target, headers={"Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml", "Accept-Encoding": "identity", "User-Agent": "FreshNews/1.0"})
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
            items.append({"title": title, "url": link, "date": date})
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
    return store.fetchall("SELECT id,name,website,feed_url,language,country,region,category FROM chat_news_sources WHERE status='active' ORDER BY id")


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
    chunk = rows[start:start+PAGE_SIZE]
    items, unavailable, seen = [], 0, set()
    loaded = feed_batch([row["feed_url"] for row in chunk])
    for row in chunk:
        news, ok = loaded.get(row["feed_url"], ([], None))
        if ok is not True:
            unavailable += 1
        for item in news:
            if item["url"] in seen:
                continue
            seen.add(item["url"])
            items.append(dict(item, source=row["name"], media=media_key(row), language=row["language"],
                              country=row["country"], category=row["category"]))
    items.sort(key=lambda i: i["date"], reverse=True)
    return jsonify(items=items, unavailable=unavailable, more=start+PAGE_SIZE<len(rows), sources=len(chunk))


@bp.post("/account/news/preferences")
@login_required
@csrf_required
def save_preferences():
    data = {"categories": [c for c in CATEGORIES if c in request.form.getlist("categories")],
            "foreign": request.form.get("foreign") == "1", "regions": clean(request.form.get("regions"), 500)}
    with store.transaction() as cur:
        cur.execute("INSERT INTO chat_news_preferences(user_id,preferences_json) VALUES(%s,%s) ON DUPLICATE KEY UPDATE preferences_json=VALUES(preferences_json)",
                    (g.user["id"], json.dumps(data, ensure_ascii=False)))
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
    rows = store.fetchall("SELECT * FROM chat_news_sources ORDER BY status='pending' DESC, name, id")
    return render_template("admin_news.html", rows=rows, categories=CATEGORIES,
                           embed='<iframe src="https://chat.freshcrackers.cz/news/submit" title="Přidat médium do Fresh News" width="100%" height="850" loading="lazy"></iframe>')


@csrf_required
def _admin_write():
    try:
        action = request.form.get("action")
        rid = int(request.form.get("id", "0"))
        with store.transaction() as cur:
            if action == "delete" and rid:
                cur.execute("DELETE FROM chat_news_sources WHERE id=%s", (rid,))
            elif action == "save":
                vals = source_form(request.form)
                if rid:
                    cur.execute("UPDATE chat_news_sources SET name=%s,website=%s,feed_url=%s,feed_hash=%s,language=%s,country=%s,region=%s,category=%s,contact_name=%s,contact_email=%s,status=%s WHERE id=%s", (*vals,rid))
                else:
                    cur.execute("INSERT INTO chat_news_sources(name,website,feed_url,feed_hash,language,country,region,category,contact_name,contact_email,status) VALUES(%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s)", vals)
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


@bp.get("/news/article")
def article():
    # No fetching arbitrary article URLs and no AI submission until Engine's
    # zero-retention path and the publisher's translation permissions are verified.
    return render_template("news_article.html")

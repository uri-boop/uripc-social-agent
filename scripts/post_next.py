#!/usr/bin/env python3
"""URI PC social agent.

KIND=feed  (default): publishes the next feed post to Facebook, Instagram and
           Google Business Profile, and adds it to linkedin.xml (an RSS feed that
           Zapier watches and posts to the URIpc LinkedIn page). Every 3rd feed post is a tip carousel; the
           rest are ads from posts.json. Once enough data exists, every 4th ad
           slot re-posts a top performer (by Instagram insights).
KIND=story: publishes the next story (content/stories.json) to Instagram and,
           where allowed, the Facebook page.

Each run also refreshes Instagram insights for recent posts and writes report.md.

Env: META_PAGE_TOKEN (or META_USER_TOKEN); optional IG_LOCATION_ID;
     GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN,
     GBP_ACCOUNT_ID, GBP_LOCATION_ID; DRY_RUN=1 prints only."""
import json, os, re, sys, time, uuid, datetime, urllib.request, urllib.parse, urllib.error
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from captions import ad_caption, tip_caption

G = "https://graph.facebook.com/v21.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = os.environ.get("DRY_RUN") == "1"
KIND = (os.environ.get("KIND") or "feed").strip().lower()
TOKEN = os.environ.get("META_USER_TOKEN", "") or os.environ.get("META_PAGE_TOKEN", "")
IG_LOCATION_ID = os.environ.get("IG_LOCATION_ID", "").strip()

FB_PAGE_ID = "1399932236909006"
IG_ACCOUNT_ID = "17841400865377142"

GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
GBP_ACCOUNT_ID = os.environ.get("GBP_ACCOUNT_ID", "")
GBP_LOCATION_ID = os.environ.get("GBP_LOCATION_ID", "")

CAROUSEL_EVERY = 3      # every 3rd feed post is a tip carousel
BEST_OF_EVERY = 4       # every 4th ad slot re-posts a top performer
BEST_OF_MIN_SCORED = 6  # ...once at least this many ads have insights
BEST_OF_GAP_DAYS = 60   # don't repeat the same ad within this many days
TODAY = datetime.date.today()
WA_LINE = "💬 לחצו לוואטסאפ: https://wa.me/972547800270"  # clickable on Facebook only
RAW = "https://raw.githubusercontent.com/uri-boop/uripc-social-agent/main/"
LI_KEEP = 10  # posts kept in linkedin.xml


class ApiError(Exception):
    pass


def call(method, path, fields=None, files=None, token=None):
    """Call the Meta Graph API. Raises ApiError on failure."""
    url = f"{G}/{path}"; data = None; headers = {}
    fields = dict(fields or {}); fields["access_token"] = token or TOKEN
    if files:
        b = uuid.uuid4().hex; parts = []
        for k, v in fields.items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
        for k, (fn, content) in files.items():
            parts.append(f'--{b}\r\nContent-Disposition: form-data; name="{k}"; filename="{fn}"\r\nContent-Type: image/png\r\n\r\n'.encode() + content + b"\r\n")
        parts.append(f"--{b}--\r\n".encode()); data = b"".join(parts)
        headers["Content-Type"] = f"multipart/form-data; boundary={b}"
    elif method == "POST":
        data = urllib.parse.urlencode(fields).encode()
    else:
        url += "?" + urllib.parse.urlencode(fields)
    req = urllib.request.Request(url, data=data, method=method, headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as r: return json.load(r)
    except urllib.error.HTTPError as e:
        raise ApiError(f"{path}: {e.read().decode()[:500]}")
    except urllib.error.URLError as e:
        raise ApiError(f"{path}: {e}")


def get_page_token():
    try:
        pages = call("GET", "me/accounts", {"fields": "id,name,access_token"}).get("data", [])
        if pages:
            page = next((p for p in pages if p["id"] == FB_PAGE_ID), pages[0])
            print(f"Got page token from /me/accounts for: {page.get('name')}")
            return page["access_token"]
    except ApiError:
        pass
    try:
        resp = call("GET", FB_PAGE_ID, {"fields": "access_token,name"})
        if "access_token" in resp:
            print(f"Got page token from /{FB_PAGE_ID} for: {resp.get('name')}")
            return resp["access_token"]
    except ApiError:
        pass
    print("Using the configured token as the page token.")
    return TOKEN


def token_scopes(tok):
    try:
        d = call("GET", "debug_token", {"input_token": tok}, token=tok).get("data", {})
        return set(d.get("scopes", []))
    except ApiError as e:
        print(f"Note: could not read token permissions ({str(e)[:120]})")
        return None


def location_id(tok):
    """IG location tag: IG_LOCATION_ID if set, else the Facebook page itself if it has an address."""
    if IG_LOCATION_ID: return IG_LOCATION_ID
    try:
        loc = call("GET", FB_PAGE_ID, {"fields": "location"}, token=tok).get("location") or {}
        if "latitude" in loc: return FB_PAGE_ID
    except ApiError:
        pass
    return None


# ---------- upload helpers ----------
def upload_unpublished(path, tok):
    """Upload an image to the page (unpublished) -> (photo_id, public_url)."""
    img = open(f"{ROOT}/{path}", "rb").read()
    ph = call("POST", f"{FB_PAGE_ID}/photos", {"published": "false"},
              {"source": (os.path.basename(path), img)}, token=tok)["id"]
    url = call("GET", ph, {"fields": "images"}, token=tok)["images"][0]["source"]
    return ph, url


def wait_ready(cid, tok):
    for _ in range(40):
        st = call("GET", cid, {"fields": "status_code"}, token=tok).get("status_code")
        if st == "FINISHED": return
        if st == "ERROR": raise ApiError(f"Instagram processing failed for {cid}")
        time.sleep(3)
    raise ApiError(f"Instagram processing timed out for {cid}")


def ig_container(fields, tok, loc):
    """Create an IG container; if the location tag is refused, retry without it."""
    if loc:
        try:
            return call("POST", f"{IG_ACCOUNT_ID}/media", {**fields, "location_id": loc}, token=tok)["id"]
        except ApiError as e:
            print(f"Location tag refused, posting without it ({str(e)[:150]})")
    return call("POST", f"{IG_ACCOUNT_ID}/media", fields, token=tok)["id"]


def ig_publish(cid, tok):
    wait_ready(cid, tok)
    return call("POST", f"{IG_ACCOUNT_ID}/media_publish", {"creation_id": cid}, token=tok)["id"]


def ig_first_comment(media_id, text, tok):
    try:
        call("POST", f"{media_id}/comments", {"message": text}, token=tok)
        print("Hashtags added as first comment.")
        return True
    except ApiError as e:
        print(f"WARNING: first comment failed ({str(e)[:150]})")
        return False


# ---------- Google Business Profile ----------
def get_google_access_token():
    data = urllib.parse.urlencode({
        "client_id": GOOGLE_CLIENT_ID, "client_secret": GOOGLE_CLIENT_SECRET,
        "refresh_token": GOOGLE_REFRESH_TOKEN, "grant_type": "refresh_token"}).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r: return json.load(r)["access_token"]
    except (urllib.error.HTTPError, urllib.error.URLError, KeyError) as e:
        print(f"WARNING: Could not get Google access token: {e}"); return None


PHONE_RE = re.compile(r"(\+?972|0)[\s-]?\d{1,2}[\s-]?\d{3}[\s-]?\d{4}|wa\.me/")


def gbp_text(text):
    """Google may remove posts with contact details in the text, so drop every
    line with a phone number or WhatsApp link; the CALL button uses the profile's phone."""
    lines = [l for l in text.split("\n") if not PHONE_RE.search(l)]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def google_get(url, gt):
    req = urllib.request.Request(url, headers={"Authorization": f"Bearer {gt}"})
    with urllib.request.urlopen(req, timeout=60) as r: return json.load(r)


def gbp_ids(gt):
    """Account and location IDs: from secrets if set, else found once via the API.
    IDs are not printed (public repo logs)."""
    if GBP_ACCOUNT_ID and GBP_LOCATION_ID: return GBP_ACCOUNT_ID, GBP_LOCATION_ID
    found = []
    accts = google_get("https://mybusinessaccountmanagement.googleapis.com/v1/accounts", gt)
    for a in accts.get("accounts", []):
        aid = a["name"].split("/")[-1]
        locs = google_get(f"https://mybusinessbusinessinformation.googleapis.com/v1/accounts/{aid}"
                          "/locations?readMask=name,title&pageSize=100", gt)
        for l in locs.get("locations", []):
            found.append((aid, l["name"].split("/")[-1], l.get("title", "")))
    match = [f for f in found if "uripc" in f[2].lower()] or (found if len(found) == 1 else [])
    if len(match) != 1:
        raise RuntimeError(f"GBP: found {len(found)} location(s), could not pick one")
    print(f"GBP location: {match[0][2]}")
    return match[0][0], match[0][1]


def gbp_check():
    """Dry-run check: token, IDs and posts API reachable. Publishes nothing."""
    if not (GOOGLE_CLIENT_ID and GOOGLE_REFRESH_TOKEN):
        print("GBP check: missing Google credentials."); return
    gt = get_google_access_token()
    if not gt: return
    try:
        acc, loc = gbp_ids(gt)
        google_get(f"https://mybusiness.googleapis.com/v4/accounts/{acc}/locations/{loc}/localPosts?pageSize=1", gt)
        print("GBP check: OK")
    except urllib.error.HTTPError as e:
        print(f"GBP check failed: {e.code} {e.read().decode()[:400]}")
    except (urllib.error.URLError, RuntimeError, KeyError) as e:
        print(f"GBP check failed: {e}")


def post_to_gbp(text, image_url):
    if not (GOOGLE_CLIENT_ID and GOOGLE_REFRESH_TOKEN):
        print("Skipped GBP - missing Google credentials."); return
    gt = get_google_access_token()
    if not gt: return
    try:
        acc, loc = gbp_ids(gt)
    except (urllib.error.HTTPError, urllib.error.URLError, RuntimeError, KeyError) as e:
        print(f"WARNING: GBP location lookup failed (non-fatal): {e}"); return
    url = f"https://mybusiness.googleapis.com/v4/accounts/{acc}/locations/{loc}/localPosts"
    body = {"topicType": "STANDARD", "languageCode": "he", "summary": gbp_text(text)[:1500],
            "callToAction": {"actionType": "CALL"}}
    if image_url: body["media"] = [{"mediaFormat": "PHOTO", "sourceUrl": image_url}]
    req = urllib.request.Request(url, data=json.dumps(body).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {gt}", "Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=120) as r: print("GBP post: OK", json.load(r).get("state", ""))
    except urllib.error.HTTPError as e:
        print(f"WARNING: GBP post failed (non-fatal): {e.read().decode()[:300]}")


# ---------- LinkedIn (via Zapier: RSS by Zapier -> LinkedIn company update) ----------
def linkedin_text(text, tags):
    return f"{text}\n\n🌐 uripc.com\n\n{tags}".strip()


def linkedin_add(state, key, text, tags, image):
    """Adds the post to state and rewrites linkedin.xml. Zapier checks the file's raw
    URL and posts each new item to the LinkedIn page. Never fails the run."""
    try:
        now = datetime.datetime.now(datetime.timezone.utc)
        items = state.setdefault("linkedin", [])
        items.append({"guid": f"{key}-{now:%Y%m%d%H%M}", "title": text.split("\n")[0].strip()[:100],
                      "text": linkedin_text(text, tags), "image": RAW + image,
                      "date": now.strftime("%a, %d %b %Y %H:%M:%S +0000")})
        state["linkedin"] = items[-LI_KEEP:]
        write_linkedin_feed(state)
        print("LinkedIn feed: added", key)
    except Exception as e:  # noqa: BLE001
        print(f"WARNING: LinkedIn feed not updated (non-fatal): {e}")


def write_linkedin_feed(state):
    from xml.sax.saxutils import escape
    out = ['<?xml version="1.0" encoding="UTF-8"?>', '<rss version="2.0">', "<channel>",
           "<title>URIpc posts for LinkedIn</title>", "<link>https://uripc.com</link>",
           "<description>Posts of the URIpc social agent, for LinkedIn via Zapier</description>",
           "<language>he</language>"]
    for it in reversed(state.get("linkedin", [])):  # newest first
        out += ["<item>", f"<title>{escape(it['title'])}</title>",
                f"<link>https://uripc.com/#{escape(it['guid'])}</link>",  # unique per item for Zapier's dedupe
                f'<guid isPermaLink="false">{escape(it["guid"])}</guid>', f"<pubDate>{it['date']}</pubDate>",
                f"<description>{escape(it['text'])}</description>",
                f'<enclosure url="{escape(it["image"])}" type="image/png" length="0"/>', "</item>"]
    out += ["</channel>", "</rss>", ""]
    open(f"{ROOT}/linkedin.xml", "w", encoding="utf8").write("\n".join(out))


# ---------- insights ----------
def metric_value(item):
    if "total_value" in item: return item["total_value"].get("value", 0) or 0
    vals = item.get("values") or [{}]
    return vals[-1].get("value", 0) or 0


def refresh_insights(state, tok):
    """Score recent Instagram posts: reach + saves/shares/comments/likes weighted."""
    scores = state.setdefault("scores", {}); updated = 0
    for m in state.get("media", []):
        age = (TODAY - datetime.date.fromisoformat(m["date"])).days
        if m.get("kind") == "story" or age < 1 or age > 45: continue
        try:
            data = call("GET", f"{m['ig_id']}/insights",
                        {"metric": "reach,saved,likes,comments,shares"}, token=tok).get("data", [])
        except ApiError as e:
            print(f"Insights unavailable ({str(e)[:150]})"); return
        v = {d["name"]: metric_value(d) for d in data}
        m["stats"] = v
        scores[m["key"]] = v.get("reach", 0) + 8 * v.get("saved", 0) + 5 * v.get("shares", 0) \
            + 3 * v.get("comments", 0) + 2 * v.get("likes", 0)
        updated += 1
    print(f"Insights refreshed for {updated} posts.")


def write_report(state, posts, tips):
    names = {f"ad-{p['id']}": p["caption"].split("\n")[0] for p in posts}
    names.update({t["id"]: "קרוסלה: " + t["title"] for t in tips})
    latest = {}
    for m in state.get("media", []):
        if m.get("stats"): latest[m["key"]] = m
    rows = sorted(latest.values(), key=lambda m: -state.get("scores", {}).get(m["key"], 0))
    out = ["# דוח ביצועים – אינסטגרם", "", f"עודכן: {TODAY.isoformat()}", "",
           "ציון = חשיפה + 8×שמירות + 5×שיתופים + 3×תגובות + 2×לייקים", "",
           "| # | פוסט | תאריך | חשיפה | לייקים | תגובות | שמירות | שיתופים | ציון |",
           "|---|---|---|---|---|---|---|---|---|"]
    for i, m in enumerate(rows, 1):
        s = m["stats"]
        out.append(f"| {i} | {names.get(m['key'], m['key'])} | {m['date']} | {s.get('reach', 0)} | {s.get('likes', 0)} "
                   f"| {s.get('comments', 0)} | {s.get('saved', 0)} | {s.get('shares', 0)} | {state['scores'].get(m['key'], 0)} |")
    if not rows: out.append("| | עדיין אין נתונים (צריך הרשאת instagram_manage_insights) | | | | | | | |")
    open(f"{ROOT}/report.md", "w", encoding="utf8").write("\n".join(out) + "\n")


# ---------- choosing what to post ----------
def pick_feed(state, posts, tips):
    n = state.get("feed_count", 0)
    tips_on = [t for t in tips if t.get("enabled", True)]
    if tips_on and n % CAROUSEL_EVERY == CAROUSEL_EVERY - 1:
        todo = [t for t in tips_on if t["id"] not in state.setdefault("tips_posted", [])]
        if not todo:
            state["tips_posted"] = []; todo = tips_on
        return "carousel", todo[0]
    ads = [p for p in posts if p.get("enabled", True)]
    slot = state.get("ad_slots", 0)
    scores = state.get("scores", {})
    scored = [p for p in ads if f"ad-{p['id']}" in scores]
    if slot % BEST_OF_EVERY == BEST_OF_EVERY - 1 and len(scored) >= BEST_OF_MIN_SCORED:
        recent = {m["key"] for m in state.get("media", [])
                  if (TODAY - datetime.date.fromisoformat(m["date"])).days < BEST_OF_GAP_DAYS}
        best = [p for p in sorted(scored, key=lambda p: -scores[f"ad-{p['id']}"]) if f"ad-{p['id']}" not in recent]
        if best: return "bestof", best[0]
    todo = [p for p in ads if p["id"] not in state["posted"]]
    if not todo:
        print("All ads posted - starting a new cycle (best performers first).")
        state["posted"] = []; state["cycle"] = state.get("cycle", 0) + 1
        todo = sorted(ads, key=lambda p: -scores.get(f"ad-{p['id']}", -1))
    return "ad", todo[0]


def main():
    posts = json.load(open(f"{ROOT}/posts.json", encoding="utf8"))
    tips = json.load(open(f"{ROOT}/content/tips.json", encoding="utf8"))
    stories = json.load(open(f"{ROOT}/content/stories.json", encoding="utf8"))
    sp = f"{ROOT}/state.json"
    state = json.load(open(sp, encoding="utf8")) if os.path.exists(sp) else {}
    state.setdefault("posted", []); state.setdefault("media", [])
    if not TOKEN: sys.exit("Missing META_PAGE_TOKEN secret.")

    me = call("GET", "me", {"fields": "id,name"})
    print(f"Token valid for: {me.get('name')} (ID {me.get('id')}) | mode: {KIND}")
    tok = get_page_token()
    refresh_insights(state, tok)

    # ----- story -----
    if KIND == "story":
        todo = [s for s in stories if s.get("enabled", True) and s["id"] not in state.setdefault("stories_posted", [])]
        if not todo:
            state["stories_posted"] = []; todo = [s for s in stories if s.get("enabled", True)]
        st = todo[0]; img = st.get("image") or f"images/stories/{st['id']}.png"
        print(f"Next story: {st['id']} ({img})")
        if DRY: print("DRY RUN - nothing published."); return
        ph, url = upload_unpublished(img, tok)
        ig = ig_publish(call("POST", f"{IG_ACCOUNT_ID}/media", {"image_url": url, "media_type": "STORIES"}, token=tok)["id"], tok)
        print("Instagram story:", ig)
        try:
            print("Facebook story:", call("POST", f"{FB_PAGE_ID}/photo_stories", {"photo_id": ph}, token=tok).get("post_id"))
        except ApiError as e:
            print(f"Facebook story skipped ({str(e)[:150]})")
        state["stories_posted"].append(st["id"])
        state["media"].append({"key": st["id"], "kind": "story", "ig_id": ig, "date": TODAY.isoformat()})
        save(state, sp, posts, tips); return

    # ----- feed -----
    kind, item = pick_feed(state, posts, tips)
    scopes = token_scopes(tok)
    tags_in_comment = scopes is not None and "instagram_manage_comments" in scopes
    loc = location_id(tok)
    if kind == "carousel":
        key = item["id"]; text, tags = tip_caption(item, state.get("feed_count", 0))
        images = [f"images/carousels/{item['id']}-{i}.png" for i in range(1, len(item["slides"]) + 3)]
    else:
        key = f"ad-{item['id']}"; text, tags = ad_caption(item, state.get("cycle", 0) + (1 if kind == "bestof" else 0))
        images = [item["image"]]
    ig_caption = text if tags_in_comment else f"{text}\n\n{tags}"
    print(f"Next: {kind} {key} ({len(images)} image/s) | location: {loc or 'none'} | hashtags in comment: {tags_in_comment}")
    print("---- caption ----\n" + ig_caption + "\n-----------------")
    if DRY:
        gbp_check()
        print("---- LinkedIn (via Zapier) ----\n" + linkedin_text(text, tags) + f"\nimage: {RAW}{images[0]}")
        print("DRY RUN - nothing published."); return

    uploads = [upload_unpublished(p, tok) for p in images]
    errors = []; ok = False
    # Facebook
    try:
        f = {"message": f"{text}\n\n{WA_LINE}\n\n{tags}"}
        for i, (ph, _) in enumerate(uploads): f[f"attached_media[{i}]"] = json.dumps({"media_fbid": ph})
        print("Facebook post:", call("POST", f"{FB_PAGE_ID}/feed", f, token=tok).get("id")); ok = True
    except ApiError as e:
        errors.append(f"Facebook: {e}")
    # Instagram
    ig = None
    try:
        if len(uploads) == 1:
            cid = ig_container({"image_url": uploads[0][1], "caption": ig_caption}, tok, loc)
        else:
            kids = []
            for _, u in uploads:
                c = call("POST", f"{IG_ACCOUNT_ID}/media", {"image_url": u, "is_carousel_item": "true"}, token=tok)["id"]
                wait_ready(c, tok); kids.append(c)
            cid = ig_container({"media_type": "CAROUSEL", "children": ",".join(kids), "caption": ig_caption}, tok, loc)
        ig = ig_publish(cid, tok); ok = True
        print("Instagram post:", ig)
        if tags_in_comment: ig_first_comment(ig, tags, tok)
    except ApiError as e:
        errors.append(f"Instagram: {e}")
    # Google Business Profile (no hashtags there)
    post_to_gbp(text, uploads[0][1])

    if ok:  # mark as done even if one platform failed, to avoid duplicate posts next run
        state["feed_count"] = state.get("feed_count", 0) + 1
        if kind == "carousel": state.setdefault("tips_posted", []).append(item["id"])
        else: state["ad_slots"] = state.get("ad_slots", 0) + 1
        if kind == "ad": state["posted"].append(item["id"])
        if ig: state["media"].append({"key": key, "kind": kind, "ig_id": ig, "date": TODAY.isoformat()})
        linkedin_add(state, key, text, tags, images[0])
        save(state, sp, posts, tips)
    if errors: sys.exit("ERRORS:\n" + "\n".join(errors))


def save(state, sp, posts, tips):
    state["media"] = state["media"][-150:]
    json.dump(state, open(sp, "w", encoding="utf8"), indent=1, ensure_ascii=False)
    write_report(state, posts, tips)


if __name__ == "__main__":
    try:
        main()
    except ApiError as e:
        sys.exit(f"Meta API error: {e}")

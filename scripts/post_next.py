#!/usr/bin/env python3
"""Publishes the next unposted ad to Facebook, Instagram, and Google Business Profile.
Env: META_USER_TOKEN or META_PAGE_TOKEN — a user/page access token with
     pages_manage_posts, instagram_basic, instagram_content_publish.
     GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, GOOGLE_REFRESH_TOKEN — OAuth2
     credentials for Google Business Profile API.
     GBP_ACCOUNT_ID, GBP_LOCATION_ID — Google Business Profile identifiers.
     FB_PAGE_ID and IG_ACCOUNT_ID are hardcoded below.
     DRY_RUN=1 prints only."""
import json, os, sys, time, uuid, urllib.request, urllib.parse, urllib.error

G = "https://graph.facebook.com/v21.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = os.environ.get("DRY_RUN") == "1"
TOKEN = os.environ.get("META_USER_TOKEN", "") or os.environ.get("META_PAGE_TOKEN", "")

# --- Hardcoded IDs (from Meta Business Suite) ---
FB_PAGE_ID = "1399932236909006"
IG_ACCOUNT_ID = "17841400865377142"

# --- Google Business Profile ---
GOOGLE_CLIENT_ID = os.environ.get("GOOGLE_CLIENT_ID", "")
GOOGLE_CLIENT_SECRET = os.environ.get("GOOGLE_CLIENT_SECRET", "")
GOOGLE_REFRESH_TOKEN = os.environ.get("GOOGLE_REFRESH_TOKEN", "")
GBP_ACCOUNT_ID = os.environ.get("GBP_ACCOUNT_ID", "")
GBP_LOCATION_ID = os.environ.get("GBP_LOCATION_ID", "")


def call(method, path, fields=None, files=None, token=None):
    """Call Meta Graph API."""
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
        body = e.read().decode()[:500]
        sys.exit(f"Meta API error on {path}: {body}")


def get_page_token():
    """Try to get a Page access token. Falls back to the user token."""
    # Method 1: /me/accounts (works when token has page permissions)
    try:
        resp = call("GET", "me/accounts", {"fields": "id,name,access_token"})
        pages = resp.get("data", [])
        if pages:
            page = next((p for p in pages if p["id"] == FB_PAGE_ID), pages[0])
            print(f"Got page token from /me/accounts for: {page.get('name')}")
            return page["access_token"]
    except SystemExit:
        pass

    # Method 2: /{page_id}?fields=access_token
    try:
        resp = call("GET", FB_PAGE_ID, {"fields": "access_token,name"})
        if "access_token" in resp:
            print(f"Got page token from /{FB_PAGE_ID} for: {resp.get('name')}")
            return resp["access_token"]
    except SystemExit:
        pass

    # Fallback: use the user token directly (may work if user is page admin)
    print("WARNING: Could not obtain a dedicated page token. Using user token as fallback.")
    return TOKEN


def get_google_access_token():
    """Exchange the refresh token for a fresh access token."""
    data = urllib.parse.urlencode({
        "client_id": GOOGLE_CLIENT_ID,
        "client_secret": GOOGLE_CLIENT_SECRET,
        "refresh_token": GOOGLE_REFRESH_TOKEN,
        "grant_type": "refresh_token",
    }).encode()
    req = urllib.request.Request("https://oauth2.googleapis.com/token", data=data, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.load(r)["access_token"]
    except (urllib.error.HTTPError, KeyError) as e:
        print(f"WARNING: Could not get Google access token: {e}")
        return None


def post_to_gbp(caption, image_url, google_token):
    """Create a LocalPost on Google Business Profile."""
    url = (f"https://mybusiness.googleapis.com/v4/"
           f"accounts/{GBP_ACCOUNT_ID}/locations/{GBP_LOCATION_ID}/localPosts")
    post_body = {
        "topicType": "STANDARD",
        "languageCode": "he",
        "summary": caption,
    }
    if image_url:
        post_body["media"] = [{"mediaFormat": "PHOTO", "sourceUrl": image_url}]
    body = json.dumps(post_body).encode()
    headers = {
        "Authorization": f"Bearer {google_token}",
        "Content-Type": "application/json",
    }
    req = urllib.request.Request(url, data=body, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        err = e.read().decode()[:500]
        print(f"WARNING: GBP post failed: {err}")
        return None


def main():
    posts = json.load(open(f"{ROOT}/posts.json", encoding="utf8"))
    sp = f"{ROOT}/state.json"
    state = json.load(open(sp)) if os.path.exists(sp) else {"posted": []}
    todo = [p for p in posts if p.get("enabled", True) and p["id"] not in state["posted"]]
    if not todo:
        print("All ads posted - starting a new cycle.")
        state["posted"] = []
        todo = [p for p in posts if p.get("enabled", True)]
    p = todo[0]; print(f"Next: ad {p['id']} ({p['image']})")

    if not TOKEN:
        sys.exit("Missing META_USER_TOKEN secret."); return

    # Verify token is valid
    me = call("GET", "me", {"fields": "id,name"})
    print(f"Token valid for user: {me.get('name')} (ID {me.get('id')})")

    page_token = get_page_token()
    print(f"Using Page ID: {FB_PAGE_ID}")
    print(f"Using IG Account ID: {IG_ACCOUNT_ID}")

    if DRY:
        print(f"DRY RUN - would publish ad {p['id']}")
        print("Caption:", p["caption"][:200])
        return

    # --- Real publish ---
    img = open(f"{ROOT}/{p['image']}", "rb").read()

    # 1) Upload photo unpublished to the page
    ph = call("POST", f"{FB_PAGE_ID}/photos", {"published": "false"},
              {"source": (os.path.basename(p["image"]), img)}, token=page_token)["id"]
    url = call("GET", ph, {"fields": "images"}, token=page_token)["images"][0]["source"]

    # 2) Facebook post
    fb = call("POST", f"{FB_PAGE_ID}/feed",
              {"message": p["caption"], "attached_media[0]": json.dumps({"media_fbid": ph})},
              token=page_token)
    print("Facebook post:", fb.get("id"))

    # 3) Instagram post
    if IG_ACCOUNT_ID:
        cid = call("POST", f"{IG_ACCOUNT_ID}/media",
                    {"image_url": url, "caption": p["caption"]}, token=page_token)["id"]
        for _ in range(20):
            st = call("GET", cid, {"fields": "status_code"}, token=page_token).get("status_code")
            if st == "FINISHED": break
            if st == "ERROR": sys.exit("Instagram media processing failed")
            time.sleep(3)
        ig = call("POST", f"{IG_ACCOUNT_ID}/media_publish", {"creation_id": cid}, token=page_token)
        print("Instagram post:", ig.get("id"))
    else:
        print("Skipped Instagram - no IG_ACCOUNT_ID configured.")

    # 4) Google Business Profile post
    if GOOGLE_CLIENT_ID and GOOGLE_REFRESH_TOKEN and GBP_ACCOUNT_ID and GBP_LOCATION_ID:
        google_token = get_google_access_token()
        if google_token:
            gbp = post_to_gbp(p["caption"], url, google_token)
            if gbp:
                print("GBP post:", gbp.get("name"))
            else:
                print("WARNING: GBP posting failed (non-fatal).")
        else:
            print("WARNING: Could not obtain Google access token. Skipping GBP.")
    else:
        print("Skipped GBP - missing Google credentials or location IDs.")

    state["posted"].append(p["id"]); json.dump(state, open(sp, "w"), indent=1)


main()

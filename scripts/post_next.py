#!/usr/bin/env python3
"""Publishes the next unposted ad to a Facebook Page and an Instagram business account.
Env: META_USER_TOKEN (a user access token with pages_manage_posts, instagram_basic,
     instagram_content_publish). The script auto-discovers the Page ID, Page Token,
     and IG Business Account from /me/accounts.
     DRY_RUN=1 prints only."""
import json, os, sys, time, uuid, urllib.request, urllib.parse, urllib.error

G = "https://graph.facebook.com/v21.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = os.environ.get("DRY_RUN") == "1"
USER_TOKEN = os.environ.get("META_USER_TOKEN", "") or os.environ.get("META_PAGE_TOKEN", "")


def call(method, path, fields=None, files=None, token=None):
    """Call Meta Graph API. Uses the given token or USER_TOKEN by default."""
    url = f"{G}/{path}"; data = None; headers = {}
    fields = dict(fields or {}); fields["access_token"] = token or USER_TOKEN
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


def discover_page():
    """Call /me/accounts to find the Page and its Instagram business account."""
    resp = call("GET", "me/accounts", {"fields": "id,name,access_token,instagram_business_account"})
    pages = resp.get("data", [])
    if not pages:
        sys.exit("No Facebook Pages found for this token. Make sure the token has pages_manage_posts permission.")
    # Prefer a page with 'URI' in the name; fall back to the first one
    page = next((p for p in pages if "uri" in p.get("name", "").lower()), pages[0])
    page_id = page["id"]
    page_token = page["access_token"]
    ig_id = (page.get("instagram_business_account") or {}).get("id", "")
    print(f"Auto-discovered page: {page.get('name')} (ID {page_id})")
    if ig_id:
        print(f"Instagram business account: {ig_id}")
    else:
        print("WARNING: No Instagram business account linked to this page.")
    return page_id, page_token, ig_id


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

    if not USER_TOKEN:
        print("Missing META_USER_TOKEN secret."); return
    if DRY:
        print("DRY RUN - testing token and page discovery...")
        page_id, page_token, ig_id = discover_page()
        print(f"Would publish ad {p['id']} to page {page_id}" + (f" and IG {ig_id}" if ig_id else " (no IG)"))
        print("Caption:", p["caption"][:200]); return

    # --- Real publish ---
    page_id, page_token, ig_id = discover_page()
    img = open(f"{ROOT}/{p['image']}", "rb").read()

    # 1) Upload photo unpublished to the page (uses PAGE token)
    ph = call("POST", f"{page_id}/photos", {"published": "false"},
              {"source": (os.path.basename(p["image"]), img)}, token=page_token)["id"]
    url = call("GET", ph, {"fields": "images"}, token=page_token)["images"][0]["source"]

    # 2) Facebook post
    fb = call("POST", f"{page_id}/feed",
              {"message": p["caption"], "attached_media[0]": json.dumps({"media_fbid": ph})},
              token=page_token)
    print("Facebook post:", fb.get("id"))

    # 3) Instagram post (if IG is connected)
    if ig_id:
        cid = call("POST", f"{ig_id}/media",
                    {"image_url": url, "caption": p["caption"]}, token=page_token)["id"]
        for _ in range(20):
            st = call("GET", cid, {"fields": "status_code"}, token=page_token).get("status_code")
            if st == "FINISHED": break
            if st == "ERROR": sys.exit("Instagram media processing failed")
            time.sleep(3)
        ig = call("POST", f"{ig_id}/media_publish", {"creation_id": cid}, token=page_token)
        print("Instagram post:", ig.get("id"))
    else:
        print("Skipped Instagram - no business account linked.")

    state["posted"].append(p["id"]); json.dump(state, open(sp, "w"), indent=1)


main()

#!/usr/bin/env python3
"""Publishes the next unposted ad to a Facebook Page and an Instagram business account.
Env: META_PAGE_TOKEN, FB_PAGE_ID, IG_USER_ID (GitHub Secrets). DRY_RUN=1 prints only."""
import json, os, sys, time, uuid, urllib.request, urllib.parse, urllib.error
G = "https://graph.facebook.com/v21.0"
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DRY = os.environ.get("DRY_RUN") == "1"
TOKEN = os.environ.get("META_PAGE_TOKEN", ""); PAGE = os.environ.get("FB_PAGE_ID", ""); IG = os.environ.get("IG_USER_ID", "")

def call(method, path, fields=None, files=None):
    url = f"{G}/{path}"; data = None; headers = {}
    fields = dict(fields or {}); fields["access_token"] = TOKEN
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
        sys.exit(f"Meta API error on {path}: {e.read().decode()[:500]}")

def main():
    posts = json.load(open(f"{ROOT}/posts.json", encoding="utf8"))
    sp = f"{ROOT}/state.json"
    state = json.load(open(sp)) if os.path.exists(sp) else {"posted": []}
    todo = [p for p in posts if p.get("enabled", True) and p["id"] not in state["posted"]]
    if not todo:
        print("All ads posted - starting a new cycle."); state["posted"] = []; todo = [p for p in posts if p.get("enabled", True)]
    p = todo[0]; print(f"Next: ad {p['id']} ({p['image']})")
    if DRY or not (TOKEN and PAGE and IG):
        print("DRY RUN / missing secrets - nothing published.\n" + p["caption"]); return
    me = call("GET", "me", {"fields": "id,name"})
    print("Token belongs to:", me.get("name"), "| matches FB_PAGE_ID:", str(me.get("id")) == PAGE.strip(), "| FB_PAGE_ID length:", len(PAGE), "| has whitespace:", PAGE != PAGE.strip(), "| IG_USER_ID length:", len(IG), "| token length:", len(TOKEN))
    img = open(f"{ROOT}/{p['image']}", "rb").read()
    # 1) upload photo unpublished to the page: gives a hosted image reused by Facebook post and Instagram
    ph = call("POST", f"{PAGE}/photos", {"published": "false"}, {"source": (os.path.basename(p["image"]), img)})["id"]
    url = call("GET", ph, {"fields": "images"})["images"][0]["source"]
    # 2) Facebook post
    fb = call("POST", f"{PAGE}/feed", {"message": p["caption"], "attached_media[0]": json.dumps({"media_fbid": ph})})
    print("Facebook post:", fb.get("id"))
    # 3) Instagram post
    cid = call("POST", f"{IG}/media", {"image_url": url, "caption": p["caption"]})["id"]
    for _ in range(20):
        st = call("GET", cid, {"fields": "status_code"}).get("status_code")
        if st == "FINISHED": break
        if st == "ERROR": sys.exit("Instagram media processing failed")
        time.sleep(3)
    ig = call("POST", f"{IG}/media_publish", {"creation_id": cid})
    print("Instagram post:", ig.get("id"))
    state["posted"].append(p["id"]); json.dump(state, open(sp, "w"), indent=1)

main()

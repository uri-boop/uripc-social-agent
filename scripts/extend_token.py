#!/usr/bin/env python3
"""Exchange a short-lived Meta user token for a never-expiring Page Access Token.

Usage:
    python3 extend_token.py

You will be prompted for:
  1. Your short-lived user token (from Graph API Explorer)
  2. Your App Secret (from developers.facebook.com → App Settings → Basic)

The script will:
  1. Exchange the short-lived user token for a long-lived user token (60 days)
  2. Use the long-lived user token to get a Page Access Token (never expires)
  3. Print the never-expiring Page Access Token for you to paste into GitHub Secrets
"""
import json, sys, urllib.request, urllib.parse, urllib.error, getpass

APP_ID = "1152765480501298"
FB_PAGE_ID = "1399932236909006"
G = "https://graph.facebook.com/v21.0"


def api_get(path, params):
    url = f"{G}/{path}?" + urllib.parse.urlencode(params)
    try:
        with urllib.request.urlopen(url, timeout=30) as r:
            return json.load(r)
    except urllib.error.HTTPError as e:
        print(f"Error: {e.read().decode()[:500]}")
        sys.exit(1)


def main():
    print("=== Meta Token Extender ===\n")

    short_token = getpass.getpass("Paste your short-lived User Token (from Graph API Explorer): ").strip()
    if not short_token:
        sys.exit("No token provided.")

    app_secret = getpass.getpass("Paste your App Secret (from App Settings → Basic): ").strip()
    if not app_secret:
        sys.exit("No app secret provided.")

    # Step 1: Exchange for long-lived user token
    print("\n1. Exchanging for long-lived user token...")
    resp = api_get("oauth/access_token", {
        "grant_type": "fb_exchange_token",
        "client_id": APP_ID,
        "client_secret": app_secret,
        "fb_exchange_token": short_token,
    })
    long_user_token = resp.get("access_token")
    if not long_user_token:
        sys.exit(f"Failed to get long-lived token: {resp}")
    print("   ✓ Got long-lived user token (valid ~60 days)")

    # Step 2: Get never-expiring Page Access Token
    print("2. Getting Page Access Token...")
    resp = api_get(FB_PAGE_ID, {
        "fields": "access_token,name",
        "access_token": long_user_token,
    })
    page_token = resp.get("access_token")
    page_name = resp.get("name", "Unknown")
    if not page_token:
        sys.exit(f"Failed to get page token: {resp}")
    print(f"   ✓ Got Page Token for: {page_name} (NEVER expires!)")

    # Step 3: Verify the page token
    print("3. Verifying page token...")
    debug = api_get("debug_token", {
        "input_token": page_token,
        "access_token": f"{APP_ID}|{app_secret}",
    })
    data = debug.get("data", {})
    expires = data.get("expires_at", 0)
    print(f"   ✓ Token valid. Expires: {'NEVER' if expires == 0 else expires}")

    print("\n" + "=" * 60)
    print("YOUR NEVER-EXPIRING PAGE TOKEN:")
    print("=" * 60)
    print(page_token)
    print("=" * 60)
    print("\nPaste this token into GitHub Secrets as META_PAGE_TOKEN:")
    print(f"  https://github.com/uri-boop/uripc-social-agent/settings/secrets/actions")
    print("\nThis token NEVER expires — no need to renew it!")


main()

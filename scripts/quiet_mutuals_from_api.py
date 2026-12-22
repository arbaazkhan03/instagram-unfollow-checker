#!/usr/bin/env python3
"""
Find mutuals who have NEVER commented on your posts (or not within N months),
using the official Instagram Graph API (professional/Business/Creator accounts).

Why this is separate from the web app:
  Instagram's data download only records YOUR likes and comments, never who
  likes/comments on YOU. The API is the only official way to see who commented
  on your posts. It still CANNOT tell you who *liked* your posts -- Meta removed
  that years ago; the API returns a like *count*, never the list of likers.
  So this script covers COMMENTS only. People who engage with you by liking,
  watching stories, or DMing (but never commenting) will still look "quiet"
  here -- treat the result as one signal, not a verdict.

What you need (one-time setup): see scripts/API_SETUP.md for the click-path.
  - A Meta developer app with the "Instagram API with Instagram Login" product.
  - An access token for YOUR professional account with these permissions:
        instagram_business_basic, instagram_business_manage_comments
  - Your followers/following list from the normal data download (the API does
    NOT expose your follower list -- only a count).

Your token is a credential. This script reads it from the IG_ACCESS_TOKEN
environment variable (preferred) or a local file, never from the command line,
and never prints it.

Usage:
    export IG_ACCESS_TOKEN='EAAG...'        # or put it in scripts/.ig_token
    python3 scripts/quiet_mutuals_from_api.py --data /path/to/unzipped/export
    python3 scripts/quiet_mutuals_from_api.py --months 3
    python3 scripts/quiet_mutuals_from_api.py --all        # never commented, ever
"""

import argparse
import glob
import json
import os
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
from urllib.request import urlopen, Request
from urllib.error import HTTPError, URLError

API_BASE = "https://graph.instagram.com"
HERE = os.path.dirname(os.path.abspath(__file__))


# ----------------------------- token loading -----------------------------
def load_token(token_file):
    """Load the access token from env or a local file. Never printed."""
    tok = os.environ.get("IG_ACCESS_TOKEN", "").strip()
    if tok:
        return tok
    for path in (token_file, os.path.join(HERE, ".ig_token"),
                 os.path.join(os.getcwd(), ".ig_token")):
        if path and os.path.isfile(path):
            with open(path, encoding="utf-8") as f:
                tok = f.read().strip()
            if tok:
                return tok
    sys.exit(
        "No access token found.\n"
        "  Set it in your shell:   export IG_ACCESS_TOKEN='your-token'\n"
        "  or save it to a file:   scripts/.ig_token  (git-ignored)\n"
        "See scripts/API_SETUP.md for how to generate the token."
    )


# ------------------------------- API calls -------------------------------
def api_get(url, token=None, params=None):
    """GET a Graph API URL (or a full paging.next URL) and return parsed JSON."""
    if params is None:
        params = {}
    if token and "access_token" not in url:
        params = {**params, "access_token": token}
    if params:
        url = url + ("&" if "?" in url else "?") + urlencode(params)
    req = Request(url, headers={"User-Agent": "quiet-mutuals/1.0"})
    try:
        with urlopen(req, timeout=30) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except HTTPError as e:
        body = e.read().decode("utf-8", "replace")
        msg = body
        try:
            err = json.loads(body).get("error", {})
            msg = err.get("message", body)
            if err.get("code") == 190:
                msg += ("\n  -> Your token is invalid or expired. Generate a fresh one "
                        "(see scripts/API_SETUP.md).")
            if err.get("code") in (10, 200, 2635):
                msg += ("\n  -> Missing permission. Your token needs "
                        "instagram_business_basic and instagram_business_manage_comments.")
        except Exception:
            pass
        sys.exit(f"API error (HTTP {e.code}): {msg}")
    except URLError as e:
        sys.exit(f"Network error: {e.reason}")


def paged(url, token, params):
    """Yield items across all pages following paging.next."""
    first = True
    while url:
        data = api_get(url, token=token, params=(params if first else None))
        first = False
        for item in data.get("data", []):
            yield item
        url = data.get("paging", {}).get("next")


def iso_to_epoch(s):
    """Instagram timestamps look like 2024-06-01T12:00:00+0000."""
    if not s:
        return 0
    try:
        return int(datetime.strptime(s, "%Y-%m-%dT%H:%M:%S%z").timestamp())
    except ValueError:
        try:
            return int(datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp())
        except ValueError:
            return 0


def fetch_commenters(token, sleep):
    """Return {username_lower: latest_comment_epoch} across all your media."""
    me = api_get(f"{API_BASE}/me", token=token,
                 params={"fields": "user_id,username"})
    username = me.get("username", "(unknown)")
    print(f"Authenticated as @{username}. Fetching your posts...")

    media = list(paged(f"{API_BASE}/me/media", token,
                        {"fields": "id,timestamp,media_type,comments_count", "limit": 100}))
    with_comments = [m for m in media if int(m.get("comments_count", 0) or 0) > 0]
    print(f"  {len(media)} posts found, {len(with_comments)} have comments. Reading commenters...")

    latest = {}
    for i, m in enumerate(with_comments, 1):
        for c in paged(f"{API_BASE}/{m['id']}/comments", token,
                       {"fields": "username,timestamp,text", "limit": 50}):
            u = (c.get("username") or "").strip().lower()
            if not u:
                continue
            ts = iso_to_epoch(c.get("timestamp"))
            if ts > latest.get(u, 0):
                latest[u] = ts
        if sleep:
            time.sleep(sleep)
        if i % 25 == 0:
            print(f"    ...processed {i}/{len(with_comments)} posts")
    print(f"  {len(latest)} distinct people have commented on your posts.")
    return latest


# ------------------------- local data (download) -------------------------
def usernames_from_entries(entries):
    names = set()
    for entry in entries:
        sld = entry.get("string_list_data", [])
        if not sld and entry.get("title"):
            names.add(entry["title"].strip())
        for item in sld:
            value = (item.get("value") or entry.get("title") or "").strip()
            if value:
                names.add(value)
    return names


def load_json(path):
    with open(path, encoding="utf-8") as f:
        return json.load(f)


def find_connections_dir(data_dir):
    """Locate followers_and_following/ under the given data dir (or the script dir)."""
    candidates = [data_dir, HERE, os.getcwd()] if data_dir else [HERE, os.getcwd()]
    for base in candidates:
        if not base:
            continue
        direct = os.path.join(base, "connections", "followers_and_following")
        if os.path.isdir(direct):
            return direct
        hits = glob.glob(os.path.join(base, "**", "followers_and_following"), recursive=True)
        if hits:
            return hits[0]
    sys.exit(
        "Couldn't find your 'connections/followers_and_following' folder.\n"
        "Point me at your unzipped export with:  --data /path/to/unzipped/export"
    )


def load_mutuals(conn_dir):
    following_file = os.path.join(conn_dir, "following.json")
    if not os.path.isfile(following_file):
        sys.exit(f"Missing {following_file}")
    following_data = load_json(following_file)
    following = usernames_from_entries(
        following_data.get("relationships_following", following_data))

    followers = set()
    follower_files = sorted(glob.glob(os.path.join(conn_dir, "followers_*.json")))
    if not follower_files and os.path.isfile(os.path.join(conn_dir, "followers.json")):
        follower_files = [os.path.join(conn_dir, "followers.json")]
    for ff in follower_files:
        d = load_json(ff)
        entries = d if isinstance(d, list) else d.get("relationships_followers", [])
        followers |= usernames_from_entries(entries)

    mutuals = sorted(following & followers, key=str.lower)
    return mutuals, len(following), len(followers)


# ---------------------------------- main ----------------------------------
def main():
    ap = argparse.ArgumentParser(description="Mutuals who never comment on your posts (Instagram Graph API).")
    ap.add_argument("--data", help="Path to your unzipped Instagram export (the folder containing connections/).")
    ap.add_argument("--months", type=int, default=1, help="Flag mutuals with no comment in the last N months (default 1).")
    ap.add_argument("--all", action="store_true", help="Flag mutuals who have NEVER commented (ignores --months).")
    ap.add_argument("--token-file", help="Path to a file containing your access token.")
    ap.add_argument("--sleep", type=float, default=0.0, help="Seconds to pause between posts (gentle on rate limits).")
    ap.add_argument("--out", default="quiet_mutuals.csv", help="Where to write the CSV result.")
    args = ap.parse_args()

    token = load_token(args.token_file)
    conn_dir = find_connections_dir(args.data)
    mutuals, n_following, n_followers = load_mutuals(conn_dir)
    commenters = fetch_commenters(token, args.sleep)

    now = int(datetime.now(timezone.utc).timestamp())
    cutoff = None if args.all else now - args.months * 30 * 24 * 3600

    rows = []  # (username, last_comment_epoch_or_0)
    for u in mutuals:
        last = commenters.get(u.lower(), 0)
        if cutoff is None:
            if last == 0:
                rows.append((u, 0))
        elif last < cutoff:
            rows.append((u, last))
    rows.sort(key=lambda r: (r[1], r[0].lower()))  # never-commented first

    window = "ever" if args.all else f"the last {args.months} month(s)"
    print()
    print(f"Following: {n_following}   Followers: {n_followers}   Mutuals: {len(mutuals)}")
    print(f"Mutuals who haven't commented on you in {window}: {len(rows)}\n")
    for u, last in rows:
        when = datetime.fromtimestamp(last, timezone.utc).strftime("%Y-%m-%d") if last else "never"
        print(f"  {u:<30} last comment: {when:<12} https://www.instagram.com/{u}")

    out_path = args.out if os.path.isabs(args.out) else os.path.join(os.getcwd(), args.out)
    with open(out_path, "w", encoding="utf-8") as f:
        f.write("username,profile_url,last_comment\n")
        for u, last in rows:
            when = datetime.fromtimestamp(last, timezone.utc).strftime("%Y-%m-%d") if last else "never"
            safe = u.replace('"', '""')
            f.write(f'"{safe}","https://www.instagram.com/{u}","{when}"\n')
    print(f"\nSaved CSV to: {out_path}")
    print("Note: COMMENTS only. Someone who likes/DMs you but never comments will appear here.")


if __name__ == "__main__":
    main()

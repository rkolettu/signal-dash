"""Fetch original X posts for tracked accounts.

Set SORSA_API_KEY for Sorsa's read-only user timeline (one page per account).
Leave it unset to keep the legacy TWITTERAPI_IO_KEY path. Keys are never shared.
"""
import os, time
import requests
from officials import by_platform
from ingest.pipeline import process

BASE = "https://api.twitterapi.io/twitter/user/last_tweets"
SLEEP = 3

def _timeline(handle, sorsa_key, legacy_key):
    if not sorsa_key:
        r = requests.get(BASE, params={"userName": handle},
                         headers={"X-API-Key": legacy_key}, timeout=20)
        r.raise_for_status()
        return (r.json().get("data") or {}).get("tweets", [])

    username = handle.lstrip("@")
    r = requests.post(
        "https://api.sorsa.io/v3/user-tweets",
        headers={"ApiKey": sorsa_key},
        json={"username": username, "type": "posts", "with_replies": False},
        timeout=20, allow_redirects=False,
    )
    r.raise_for_status()
    return [
        {
            "createdAt": post["created_at"],
            "text": post.get("full_text") or "",
            "url": f"https://x.com/{username}/status/{post['id']}",
            "likeCount": post.get("likes_count") or 0,
            "retweetCount": post.get("retweet_count") or 0,
        }
        for post in r.json()["tweets"]
        if post.get("id") and post.get("created_at")
        and not post.get("is_reply") and not post.get("retweeted_status")
    ]


def fetch(limit_per_account: int = 20):
    sorsa_key = os.getenv("SORSA_API_KEY", "").strip()
    legacy_key = "" if sorsa_key else os.environ["TWITTERAPI_IO_KEY"]
    raw = []
    for name, handle in by_platform("x"):
        try:
            tweets = _timeline(handle, sorsa_key, legacy_key)[:limit_per_account]
            for t in tweets:
                if t.get("isReply") or t.get("retweeted_tweet"):
                    continue  # original posts only
                raw.append({
                    "official": name,
                    "handle": handle,
                    "platform": "x",
                    "posted_at": t["createdAt"],
                    "text": t.get("text", ""),
                    "url": t.get("url"),
                    "engagement": (t.get("likeCount", 0) + t.get("retweetCount", 0)),
                })
        except Exception as e:
            print(f"[x] {handle} failed: {e}")
        time.sleep(SLEEP)
    return process(raw)

if __name__ == "__main__":
    import db; db.init()
    print(fetch())

#!/usr/bin/env python3
"""Email the band when someone comments on the YouTube channel.

Runs on a schedule (see .github/workflows/youtube-comment-alerts.yml).
Each run asks the YouTube Data API for the channel's most recent comment
threads, compares them with the comment IDs it has already seen, and sends
one email listing anything new.

Settings come from environment variables (GitHub repository secrets):
  YOUTUBE_API_KEY   API key from Google Cloud Console (YouTube Data API v3)
  CHANNEL_HANDLE    e.g. @chasewalkerband   (or set CHANNEL_ID instead)
  CHANNEL_ID        e.g. UCxxxxxxxxxxxxxxxxxxxxxx (optional if handle given)
  SMTP_USER         Gmail address that sends the alerts
  SMTP_PASSWORD     Gmail app password for that address
  NOTIFY_TO         comma-separated list of addresses to alert
  STATE_FILE        where seen comment IDs are kept (default: seen.json)

Standard library only, so there is nothing to install.
"""

import html
import json
import os
import smtplib
import sys
import urllib.parse
import urllib.request
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage

API = "https://www.googleapis.com/youtube/v3/"
MAX_SEEN = 5000          # remember at most this many comment IDs
PAGES = 2                # 100 threads per page; plenty for a 15-minute gap
FIRST_RUN_WINDOW = timedelta(hours=24)


def api_get(endpoint, **params):
    params["key"] = os.environ["YOUTUBE_API_KEY"]
    url = API + endpoint + "?" + urllib.parse.urlencode(params)
    with urllib.request.urlopen(url, timeout=30) as resp:
        return json.load(resp)


def resolve_channel_id():
    if os.environ.get("CHANNEL_ID"):
        return os.environ["CHANNEL_ID"]
    handle = os.environ.get("CHANNEL_HANDLE", "").strip()
    if not handle:
        sys.exit("Set CHANNEL_HANDLE or CHANNEL_ID.")
    data = api_get("channels", part="id", forHandle=handle)
    items = data.get("items") or []
    if not items:
        sys.exit(f"No YouTube channel found for handle {handle!r}.")
    return items[0]["id"]


def fetch_comments(channel_id):
    """Return recent comments (top-level and replies) as flat dicts."""
    comments = []
    page_token = None
    for _ in range(PAGES):
        params = dict(part="snippet,replies", allThreadsRelatedToChannelId=channel_id,
                      maxResults=100, order="time", textFormat="plainText")
        if page_token:
            params["pageToken"] = page_token
        data = api_get("commentThreads", **params)
        for thread in data.get("items", []):
            top = thread["snippet"]["topLevelComment"]
            video_id = thread["snippet"].get("videoId", "")
            comments.append(flatten(top, video_id, is_reply=False))
            for reply in (thread.get("replies") or {}).get("comments", []):
                comments.append(flatten(reply, video_id, is_reply=True))
        page_token = data.get("nextPageToken")
        if not page_token:
            break
    return comments


def flatten(c, video_id, is_reply):
    s = c["snippet"]
    return {
        "id": c["id"],
        "video_id": video_id,
        "author": s.get("authorDisplayName", "Someone"),
        "author_channel": (s.get("authorChannelId") or {}).get("value", ""),
        "text": s.get("textDisplay", ""),
        "published": s.get("publishedAt", ""),
        "is_reply": is_reply,
    }


def video_titles(video_ids):
    titles = {}
    ids = [v for v in set(video_ids) if v]
    for i in range(0, len(ids), 50):
        data = api_get("videos", part="snippet", id=",".join(ids[i:i + 50]))
        for v in data.get("items", []):
            titles[v["id"]] = v["snippet"]["title"]
    return titles


def parse_time(stamp):
    return datetime.fromisoformat(stamp.replace("Z", "+00:00"))


def load_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def save_state(path, seen_ids):
    with open(path, "w") as f:
        json.dump({"seen": seen_ids[-MAX_SEEN:]}, f)


def build_email(new, titles):
    count = len(new)
    subject = (f"New YouTube comment from {new[0]['author']}" if count == 1
               else f"{count} new YouTube comments")
    text_parts, html_parts = [], []
    for c in new:
        title = titles.get(c["video_id"], "a video")
        link = f"https://www.youtube.com/watch?v={c['video_id']}&lc={c['id']}"
        kind = "replied" if c["is_reply"] else "commented"
        when = parse_time(c["published"]).strftime("%b %d, %I:%M %p UTC")
        text_parts.append(f"{c['author']} {kind} on \"{title}\" ({when}):\n"
                          f"{c['text']}\n{link}\n")
        html_parts.append(
            f"<p><b>{html.escape(c['author'])}</b> {kind} on "
            f"<i>{html.escape(title)}</i> <small>({when})</small><br>"
            f"<span style='white-space:pre-wrap'>{html.escape(c['text'])}</span><br>"
            f"<a href='{html.escape(link)}'>View and reply</a></p>")
    footer = "Manage all comments in YouTube Studio: https://studio.youtube.com/"
    msg = EmailMessage()
    msg["Subject"] = subject
    msg.set_content("\n".join(text_parts) + "\n" + footer)
    msg.add_alternative("<hr>".join(html_parts)
                        + f"<p><small><a href='https://studio.youtube.com/'>"
                          f"Open YouTube Studio</a></small></p>", subtype="html")
    return msg


def send_email(msg):
    user = os.environ["SMTP_USER"]
    recipients = [a.strip() for a in os.environ["NOTIFY_TO"].split(",") if a.strip()]
    msg["From"] = f"Chase Walker Band Alerts <{user}>"
    msg["To"] = ", ".join(recipients)
    host = os.environ.get("SMTP_HOST", "smtp.gmail.com")
    with smtplib.SMTP_SSL(host, int(os.environ.get("SMTP_PORT", "465")), timeout=30) as s:
        s.login(user, os.environ["SMTP_PASSWORD"])
        s.send_message(msg)


def main():
    state_path = os.environ.get("STATE_FILE", "seen.json")
    channel_id = resolve_channel_id()
    comments = fetch_comments(channel_id)
    # Don't alert on the channel's own replies.
    comments = [c for c in comments if c["author_channel"] != channel_id]

    state = load_state(state_path)
    if state is None:
        # First run (or memory was lost): only alert on the last day's comments
        # so we don't email the channel's entire history.
        cutoff = datetime.now(timezone.utc) - FIRST_RUN_WINDOW
        new = [c for c in comments if parse_time(c["published"]) >= cutoff]
        seen = []
        print(f"No saved state; treating {len(new)} comment(s) from the last day as new.")
    else:
        seen = state.get("seen", [])
        known = set(seen)
        new = [c for c in comments if c["id"] not in known]

    new.sort(key=lambda c: c["published"])
    if new:
        msg = build_email(new, video_titles(c["video_id"] for c in new))
        if os.environ.get("DRY_RUN"):
            print(msg)
        else:
            send_email(msg)
        print(f"Sent alert for {len(new)} new comment(s).")
    else:
        print("No new comments.")

    known = set(seen)
    seen += [c["id"] for c in comments if c["id"] not in known]
    save_state(state_path, seen)


if __name__ == "__main__":
    main()

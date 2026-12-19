# YouTube comment alerts

Every 15 minutes, GitHub checks the Chase Walker Band YouTube channel for new
comments and replies. If there are any, it sends one email to everyone on the
list with each comment's author, the video, the comment text and a link
straight to it. The band's own replies are skipped.

The program is `check_comments.py`. The schedule is in
`.github/workflows/youtube-comment-alerts.yml`. It runs on GitHub's servers,
so no computer needs to be left on.

## One-time setup (about 15 minutes)

### 1. Get a YouTube API key (free)
1. Go to https://console.cloud.google.com/ and sign in with any Google account.
2. Create a project (any name, for example "CWB comment alerts").
3. Open **APIs & Services → Library**, search for **YouTube Data API v3** and click **Enable**.
4. Open **APIs & Services → Credentials → Create credentials → API key**. Copy the key.
5. Optional but recommended: click the key, and under **API restrictions** limit it to "YouTube Data API v3".

At this volume the free daily quota (10,000 units) is more than enough. Each check uses about 3 units.

### 2. Set up a Gmail account to send the alerts
Use any Gmail account, such as the band's or one made just for this.
1. Turn on 2-Step Verification for that account (https://myaccount.google.com/security).
2. Go to https://myaccount.google.com/apppasswords, create an app password named
   "YouTube alerts" and copy the 16-character password.

### 3. Add the settings to GitHub
In this repo on GitHub, go to **Settings → Secrets and variables → Actions → New repository secret**
and add each of these:

| Name | Value |
|---|---|
| `YOUTUBE_API_KEY` | the key from step 1 |
| `CHANNEL_HANDLE` | the channel's handle, e.g. `@chasewalkerband` (check the exact handle in YouTube Studio) |
| `SMTP_USER` | the Gmail address from step 2 |
| `SMTP_PASSWORD` | the app password from step 2 |
| `NOTIFY_TO` | everyone who should get alerts, comma-separated: `you@example.com, denise@example.com, chase@example.com` |

### 4. Test it
Go to the **Actions** tab, choose **YouTube comment alerts** and click **Run workflow**.
The first run emails any comments from the last 24 hours, so you can confirm it
works. After that it only emails comments it hasn't sent before.

## Good to know
- **Adding or removing people:** edit the `NOTIFY_TO` secret.
- **Text alerts:** most carriers turn an email into a text. Adding, for example,
  `5551234567@vtext.com` (Verizon) or `5551234567@txt.att.net` (AT&T) to `NOTIFY_TO`
  also sends a text message.
- **Timing:** GitHub sometimes starts scheduled runs a few minutes late, so alerts
  usually arrive within 15 to 25 minutes of a comment.
- **Comments held for review:** comments YouTube holds as possible spam (or because
  of a link) are only visible to the channel owner, so they won't trigger an alert.
  Check **YouTube Studio → Comments → Held for review** once in a while.
- **Replies:** for each thread the API only returns the latest few replies, so a
  reply on a very busy thread could be missed. This is unlikely to matter here.
- **Pausing:** if this repo has no commits for 60 days, GitHub pauses scheduled jobs
  and emails the repo owner. Re-enable it from the Actions tab.

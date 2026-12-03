# Getting credentials — step by step

You need this for four platforms. Total setup time is roughly 40–60 minutes
if you do them in order, most of it waiting on Meta's app review screens.

**Order matters.** Do Substack first (2 minutes, no application needed), then
Reddit (5 minutes), then Threads (20 minutes, plus a wait), then LinkedIn
(15 minutes, the fiddliest part).

---

## 1. Substack — 2 minutes, no application

You only need the publication name, and it is public. It is the part of your
publication URL before `.substack.com`.

Open your published article in a browser. The address bar shows something
like:

```
https://your-name.substack.com/p/the-student-ai-economy
                              ^^^^^^^^^^^
```

That part (`your-name`) is the publication name.

```json
"substack": {
  "publication": "your-name"
}
```

**Optional but worth it:** impressions and open rate need a session cookie.
If you want those, see section 6.

---

## 2. Reddit — 5 minutes

1. Go to <https://www.reddit.com/prefs/apps>
2. Scroll to the bottom, click **"create another app..."**
3. Fill in:
   - name: `gmh-pipeline`
   - type: **script**
   - description: `personal analytics pipeline`
   - redirect uri: `http://localhost:8080` (anything is fine, it is unused
     for the password grant we use)
4. Click **create app**
5. Under your app, copy:
   - **client id** — the short string under the app name
   - **client secret** — click "secret" to reveal

Then tell me your Reddit username.

```json
"reddit": {
  "client_id": "abc123",
  "client_secret": "xyz789",
  "username": "your_reddit_username",
  "password": "your_reddit_password"
}
```

Note: Reddit's own API terms discourage using a second account to vote, and
plain automation from a datacenter IP often gets blocked. We only read your
own posts and post as you — no voting, no messaging. I will add a delay
between calls to stay well inside the rate limit.

---

## 3. Threads — 20 minutes plus review

This is the one worth doing properly, because Threads is the only platform
here that gives you **automatic audience demographics**.

### Prerequisites

- An **Instagram professional account** (Business or Creator). A personal
  account will not work. You can switch in the Instagram app:
  Settings → Account type and tools → Switch to professional account.
- A **Facebook Page** linked to that Instagram account.

### Create the app

1. Go to <https://developers.facebook.com/apps>
2. **My Apps → Create App**
3. Choose use case **"Other"**, then pick
   **"Instagram API with Instagram Login for Business"**
4. Fill in your app details (name `gmh-pipeline`, contact email, business
   use case — pick anything reasonable)
5. Create the app

### Add the Threads product

1. In your app dashboard, find **"Add product"** or the **Threads API**
   tile and add it.
2. Go to **Instagram → API setup for Threads** (left sidebar).
3. Connect your Instagram professional account and Facebook Page.
4. You will need to **add a `threads_basic` permission**.

### Get a long-lived token

1. Go to **Threads → API Setup for Threads**.
2. Under **"Long-lived token"**, click **Generate**.
3. **Copy it somewhere safe immediately** — it is shown once.
4. It should start with `AAAB...` or `EAA...` and be very long.

```json
"threads": {
  "app_id": "123456789012345",
  "app_secret": "your_app_secret",
  "access_token": "EAAxxxxx..."
}
```

### What we can do with it

- Read your posts, views, likes, replies, reposts, quotes
- Read follower count and click count
- **Read follower demographics** — country, city, age band, gender
  (needs at least 100 followers, and returns one dimension per call)
- Publish posts through the official API

If the demographics endpoint returns an error, it is almost always the
100-follower threshold, not a permissions problem. We will retry when you
cross it.

---

## 4. LinkedIn — 15 minutes, fiddliest

### Create the app

1. Go to <https://www.linkedin.com/developers/apps>
2. **Create app** → name `gmh-pipeline`
3. On the app page, find **Products** and add **"Share on LinkedIn"**
   (this grants `w_member_social`).
4. Go to **Auth** → **OAuth 2.0** → **3-legged** and add the scopes:
   - `openid`
   - `profile`
   - `w_member_social`
5. Under **Redirect URIs**, add `http://localhost:8080/callback`

### Get the token

Open this URL in your browser, replacing the two placeholders:

```
https://www.linkedin.com/oauth/v2/authorization?response_type=code&client_id=YOUR_CLIENT_ID&redirect_uri=http://localhost:8080/callback&scope=openid%20profile%20w_member_social&state=gmh
```

You will log in and approve. The browser will end up at a URL that does not
load — **that is fine**. Copy the `code` parameter out of the address bar:

```
http://localhost:8080/callback?code=1234567890ABCDEF&state=gmh
                   ^^^^^^^^^^^^^^^^ this part
```

### What we can and cannot do

**Can**: publish posts to your profile automatically. `w_member_social` is
open self-serve.

**Cannot**: read your own posts back. `r_member_social` has been closed to
new applications, and member analytics (`r_member_postAnalytics`) sits
behind Community Management, which requires a registered company, a verified
business email and a Page admin vouching for the app. So LinkedIn metrics
stay manual — you read them in the app and drop them into a snapshot file.

This asymmetry is worth stating plainly in an interview: we can publish to
LinkedIn automatically but cannot automatically measure it.

```json
"linkedin": {
  "client_id": "your_client_id",
  "client_secret": "your_client_secret"
}
```

---

## 5. Where the credentials go

Create the file:

```
config/secrets.json
```

Copy `config/secrets.example.json` and fill it in. **It is gitignored** and
never leaves your machine — the collectors read it locally, and nothing is
sent anywhere except to the platform APIs themselves.

If you would rather not put your Reddit password in a file, say so and I will
switch that adapter to read it from an environment variable instead.

---

## 6. Optional: the Substack cookie (for impressions and open rate)

Only needed if you want impressions and open rate rather than just public
reaction counts.

1. Log in to your Substack in Chrome.
2. Open DevTools (F12) → **Application** tab → **Cookies** →
   `https://your-name.substack.com`
3. Copy the values of `substack.sid` and `connect.sid`
4. Put them in the config as
   `"cookie": "substack.sid=xxx; connect.sid=yyy"`

**Treat this cookie like a password.** It grants full access to your
publication. Do not commit it, do not paste it into a chat, and delete it from
the file if you ever suspect it leaked. If you would rather not deal with
this, skip it — the public endpoints still give you post list, subscriber
count and public reactions, and the dashboard labels those clearly.

---

## What you can skip

If you want something working tonight, **Substack alone is enough** to get
the first version of the behaviour analysis layer running. Reddit next
(quickest of the remaining). Threads is the one that buys you automatic
audience data, so it is worth doing if you can. LinkedIn can wait — it is
the one platform where the automated path gives you publishing but not
measurement.

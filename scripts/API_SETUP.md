# Getting an Instagram API token (for `quiet_mutuals_from_api.py`)

This script needs a read token for **your own** professional (Business/Creator)
account. It reads who **commented** on your posts — the only inbound engagement
Instagram's official API exposes. It **cannot** read who *liked* your posts
(Meta removed that; the API only returns a like *count*), and it **cannot** read
your follower list (that still comes from your normal data download).

You run this on your own machine against your own account. In the app's
**development mode** this needs **no Meta App Review**, because you're the app
owner using your own account.

---

## One-time setup (~10 minutes)

1. **Create a Meta developer app**
   - Go to <https://developers.facebook.com/apps/> → **Create app**.
   - Pick use case **Other** → app type **Business**.
   - Give it any name (e.g. `my-ig-reader`).

2. **Add the Instagram product**
   - In the app dashboard → **Add product** → **Instagram** → **Set up**.
   - Choose **API setup with Instagram login** (this is the path that needs
     **no Facebook Page**).

3. **Add yourself as a tester**
   - Under **Instagram** → **API setup with Instagram login** →
     *"Add accounts"* / **Business login settings**, add your own professional
     account and accept the invite (you may need to accept it from the
     Instagram app under **Settings → Apps and websites**).

4. **Set permissions (scopes)**
   - Request these scopes in the login settings:
     - `instagram_business_basic`
     - `instagram_business_manage_comments`

5. **Generate a token**
   - Use the **"Generate token"** button for your account in the Instagram
     API setup panel. It produces a short-lived token.
   - (Optional but recommended) exchange it for a **long-lived** token (~60
     days) with the token-exchange call shown in the same panel / docs.
   - Copy the token. **Treat it like a password.**

---

## Give the token to the script

Either export it for your shell session:

```bash
export IG_ACCESS_TOKEN='paste-your-token-here'
```

…or save it to a git-ignored file (the repo's `.gitignore` already excludes it):

```bash
echo 'paste-your-token-here' > scripts/.ig_token
```

Never commit the token, never paste it into a chat, never put it in the code.

---

## Run it

```bash
# default: mutuals who haven't commented in the last 1 month
python3 scripts/quiet_mutuals_from_api.py --data /path/to/unzipped/export

# other windows
python3 scripts/quiet_mutuals_from_api.py --months 3
python3 scripts/quiet_mutuals_from_api.py --all     # never commented, ever
```

`--data` points at the folder you unzipped from "Download your information"
(the one containing `connections/`). If you put this script inside that folder,
you can omit `--data`.

Output prints to the screen and writes `quiet_mutuals.csv`.

---

## Reading the result honestly

- It lists mutuals who **never typed a comment** on your posts in the window.
- Many real fans only **like** or watch **stories** and never comment, so they
  will show up here even though they do engage. Use it as a hint, not proof.
- The strongest "cold" signal is someone who is quiet here **and** also appears
  in the web app's "mutuals you never interact with" list — neither of you
  reaches out.

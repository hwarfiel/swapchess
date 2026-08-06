# SwapChess

Chess with a twist: on your turn, you can **swap** any of your non-pawn pieces with one of your own pawns. The piece teleports to the pawn's square — the pawn is sacrificed.

## Rules of SwapMove
- On your turn you may either make a normal move **or** perform a SwapMove
- Pick any of your non-pawn pieces (knight, bishop, rook, queen, king)
- Pick any of your own pawns
- The non-pawn piece moves to the pawn's square; the pawn is captured/removed
- You cannot swap into check
- The bot also occasionally makes swap moves

## Features
- ♟ Play vs Bot (Novice / Skilled / Master) — uses Stockfish when available, otherwise a smart fallback
- 👥 Multiplayer via room code — share a 6-character code with a friend (one-tap copy)
- ⇄ Visual swap mode — click the swap toggle or press **S** to activate
- Captured-pieces tray with live material advantage
- Promotion picker, check highlighting, move history
- Player names (remembered locally) and a "Play Again" rematch button
- Installable PWA with offline app shell, tuned for mobile

## Local Development

```bash
pip install -r requirements.txt
uvicorn main:app --reload
# Open http://localhost:8000
```

## Deploy to Railway

1. Push this folder to a GitHub repo
2. Go to [railway.app](https://railway.app) → New Project → Deploy from GitHub
3. Select your repo — Railway auto-detects Python via `nixpacks.toml`
4. The `nixpacks.toml` installs Stockfish for the bot
5. Railway sets `$PORT` automatically

No environment variables needed.

## Project Structure

```
swapchess/
├── main.py                    # FastAPI app + game logic + WebSocket handlers
├── ads.txt                    # AdSense seller declaration (served at /ads.txt)
├── static/
│   ├── index.html             # Game frontend (landing + board, single file)
│   ├── stylesheet.css         # Game styles
│   ├── content.css            # Styles for the static content pages
│   ├── ads.js                 # Ad unit initialiser (content pages only)
│   └── pages/
│       ├── how-to-play.html   # Full rules
│       ├── strategy.html      # SwapMove strategy article
│       ├── about.html         # About + contact
│       ├── privacy.html       # Privacy policy
│       └── terms.html         # Terms of use
├── requirements.txt
├── Procfile
├── railway.toml
└── nixpacks.toml              # Installs Stockfish on Railway
```

## Google AdSense

The site is set up to be reviewable by AdSense. A few rules are baked into the
code — breaking them is how you get an account suspended, so read this before
moving ad units around.

### Where ads may appear

Ads are served **only** on `/how-to-play`, `/strategy` and `/about`. The
`adsbygoogle.js` tag is loaded on those three pages and nowhere else.

`static/index.html` deliberately does not load it. That document contains the
board, the swap toggle and the result/promotion dialogs, and AdSense prohibits
ads placed beside interactive controls or inside a dialog. If Auto Ads were
enabled there, Google would inject units into exactly those positions, and into
the `display: none` screen containers — impressions that are served but never
visible, which is invalid-traffic territory.

`/privacy` and `/terms` carry no ads either. Nothing requires it, and legal
pages are better left clean.

**Also switch Auto Ads off in the AdSense dashboard** (Ads → By site → toggle
off), or add a page exclusion for `/`. Omitting the script is enough on its own,
but the dashboard setting is the belt to the code's braces.

### Activating the ad units

The `<ins class="adsbygoogle">` blocks on the content pages ship with an empty
`data-ad-slot`. Until a real slot id is filled in, `static/ads.js` removes the
whole reserved block rather than leaving a labelled empty gap.

To turn them on:

1. AdSense → **Ads → By ad unit → Display ads**, create a unit, copy its numeric
   slot id.
2. Paste it into the `data-ad-slot=""` attribute of the corresponding `<ins>`.
3. The publisher id (`ca-pub-…`) is set centrally in `static/ads.js` — the
   `<ins>` elements do not need it.

### Consent management — must be done in the dashboard

Since January 2024 Google requires a **certified CMP** for traffic from the EEA,
the UK and Switzerland. Without one, ad serving to those regions is blocked and
the account is in violation. This cannot be fixed in this repo:

> AdSense → **Privacy & messaging → European regulations** → create and publish
> the GDPR message. Do the same under **US states regulations** for CCPA.

The privacy policy already describes the consent flow, so publish the message
before pointing anyone at the policy.

### Pre-submission checklist

- [ ] `https://<your-domain>/ads.txt` returns the `pub-` line (not a 404)
- [ ] `/privacy` and `/terms` reachable from every page footer
- [ ] Contact email on `/about` is one you actually read
- [ ] GDPR consent message published (see above)
- [ ] Auto Ads off, or `/` excluded
- [ ] Site verified in Google Search Console and `/sitemap.xml` submitted
- [ ] Never click your own ads, and don't ask anyone else to

### Crawler endpoints

`/robots.txt` and `/sitemap.xml` are generated per request rather than served
from files, because both need absolute URLs and the deployed domain isn't known
at build time. `_base_url()` in `main.py` reads `X-Forwarded-Proto` /
`X-Forwarded-Host` so the URLs come out as `https://` behind Railway's proxy
instead of the `http://` that `request.base_url` would report.

## Author
Hayden Warfield 2026
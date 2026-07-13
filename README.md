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
├── main.py            # FastAPI app + game logic + WebSocket handlers
├── static/
│   └── index.html     # Full frontend (single file)
├── requirements.txt
├── Procfile
├── railway.toml
└── nixpacks.toml      # Installs Stockfish on Railway
```

## Author
Hayden Warfield 2026
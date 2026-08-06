import asyncio
import json
import random
import string
import time
from typing import Dict, Optional

import chess
import chess.engine
import chess.svg
from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import HTMLResponse, Response, FileResponse, PlainTextResponse
from fastapi.staticfiles import StaticFiles
import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

#THIS IS A COMMENT TO MAKE SURE EVERYTHING IS COMMITED

app = FastAPI(title="SwapChess")

# ---------------------------------------------------------------------------
# Game state
# ---------------------------------------------------------------------------

def generate_room_code() -> str:
    return "".join(random.choices(string.ascii_uppercase + string.digits, k=6))


class SwapChessGame:
    """Standard chess + the SwapMove rule.

    SwapMove: On your turn, instead of making a normal chess move you may
    swap one of your *non-pawn* pieces with one of your own *pawns*.
    The non-pawn piece teleports to the pawn's square; the pawn is captured
    (removed from the board).  The move consumes your whole turn.
    Swapping into/out of check is validated just like a normal move.
    """

    def __init__(self, mode: str = "bot", bot_level: int = 3):
        self.board = chess.Board()
        self.mode = mode          # "bot" | "multiplayer"
        self.bot_level = bot_level
        self.swap_log: list[str] = []  # human-readable swap history
        self.last_move_uci: Optional[str] = None
        self.last_swap: Optional[tuple[chess.Square, chess.Square]] = None

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _is_non_pawn(self, piece: chess.Piece) -> bool:
        return piece.piece_type != chess.PAWN

    def get_valid_swaps(self) -> list[dict]:
        """Return all legal swap moves for the side to move."""
        color = self.board.turn
        swaps = []
        non_pawns = [
            sq for sq in chess.SQUARES
            if (p := self.board.piece_at(sq)) and p.color == color and self._is_non_pawn(p)
        ]
        pawns = [
            sq for sq in chess.SQUARES
            if (p := self.board.piece_at(sq)) and p.color == color and p.piece_type == chess.PAWN
        ]
        for np_sq in non_pawns:
            for p_sq in pawns:
                # Simulate swap on a copy and check legality (not in check after)
                test = self.board.copy()
                piece = test.piece_at(np_sq)
                test.remove_piece_at(np_sq)
                test.remove_piece_at(p_sq)
                test.set_piece_at(p_sq, piece)
                # King cannot be the swapping piece if it lands in check,
                # and the side must not be in check after.
                if not test.is_check():  # it's still color's turn conceptually
                    swaps.append({
                        "from": chess.square_name(np_sq),
                        "to": chess.square_name(p_sq),
                        "piece": piece.symbol(),
                    })
        return swaps

    def apply_swap(self, from_sq_name: str, to_sq_name: str) -> dict:
        """Apply a swap move.  Returns result dict."""
        from_sq = chess.parse_square(from_sq_name)
        to_sq = chess.parse_square(to_sq_name)

        color = self.board.turn
        piece = self.board.piece_at(from_sq)
        pawn = self.board.piece_at(to_sq)

        # Validate
        if piece is None or piece.color != color or not self._is_non_pawn(piece):
            return {"ok": False, "error": "Invalid swap source"}
        if pawn is None or pawn.color != color or pawn.piece_type != chess.PAWN:
            return {"ok": False, "error": "Invalid swap target (must be own pawn)"}

        # Simulate
        test = self.board.copy()
        test.remove_piece_at(from_sq)
        test.remove_piece_at(to_sq)
        test.set_piece_at(to_sq, piece)
        if test.is_check():
            return {"ok": False, "error": "Swap leaves king in check"}

        # Apply
        self.board.remove_piece_at(from_sq)
        self.board.remove_piece_at(to_sq)
        self.board.set_piece_at(to_sq, piece)

        color_name = "White" if color == chess.WHITE else "Black"
        msg = f"{color_name} swapped {piece.symbol().upper()} ({from_sq_name}→{to_sq_name}), pawn captured"
        self.swap_log.append(msg)
        self.last_swap = (from_sq, to_sq)
        self.last_move_uci = None

        # Flip turn manually since we bypassed push()
        self.board.turn = not self.board.turn
        # Clear en-passant
        self.board.ep_square = None
        # Increment clocks
        self.board.halfmove_clock += 1
        if color == chess.BLACK:
            self.board.fullmove_number += 1

        return {"ok": True, "message": msg}

    def apply_move(self, uci: str) -> dict:
        try:
            move = chess.Move.from_uci(uci)
            if move not in self.board.legal_moves:
                return {"ok": False, "error": "Illegal move"}
            self.board.push(move)
            self.last_move_uci = uci
            self.last_swap = None
            return {"ok": True}
        except Exception as e:
            return {"ok": False, "error": str(e)}

    def get_legal_moves_for_square(self, sq_name: str) -> list[str]:
        sq = chess.parse_square(sq_name)
        return [m.uci() for m in self.board.legal_moves if m.from_square == sq]

    def state(self) -> dict:
        board = self.board
        result = None
        if board.is_checkmate():
            result = "checkmate"
        elif board.is_stalemate():
            result = "stalemate"
        elif board.is_insufficient_material():
            result = "draw_material"
        elif board.is_seventyfive_moves():
            result = "draw_75"
        elif board.is_fivefold_repetition():
            result = "draw_repetition"

        pieces = {}
        for sq in chess.SQUARES:
            p = board.piece_at(sq)
            if p:
                pieces[chess.square_name(sq)] = {
                    "type": chess.piece_name(p.piece_type),
                    "color": "white" if p.color == chess.WHITE else "black",
                    "symbol": p.symbol(),
                }

        return {
            "fen": board.fen(),
            "turn": "white" if board.turn == chess.WHITE else "black",
            "pieces": pieces,
            "in_check": board.is_check(),
            "result": result,
            "last_move_uci": self.last_move_uci,
            "last_swap": (
                [chess.square_name(self.last_swap[0]), chess.square_name(self.last_swap[1])]
                if self.last_swap else None
            ),
            "valid_swaps": self.get_valid_swaps(),
            "fullmove": board.fullmove_number,
        }


# ---------------------------------------------------------------------------
# Bot engine (uses stockfish if available, else random legal move)
# ---------------------------------------------------------------------------

STOCKFISH_PATH = os.environ.get("STOCKFISH_PATH", "/usr/games/stockfish")
# apt installs stockfish to /usr/games/stockfish on Debian/Ubuntu
# Fall back to checking common locations
for _sf_path in ["/usr/games/stockfish", "/usr/bin/stockfish", "/usr/local/bin/stockfish"]:
    if os.path.exists(_sf_path):
        STOCKFISH_PATH = _sf_path
        break

async def get_bot_move(game: SwapChessGame) -> Optional[str]:
    """Return UCI string for the bot's chosen move."""
    board = game.board
    if not board.legal_moves:
        return None

    # 20% chance bot considers a swap (if available) — makes it interesting
    swaps = game.get_valid_swaps()
    if swaps and random.random() < 0.15:
        s = random.choice(swaps)
        return f"SWAP:{s['from']}:{s['to']}"

    # Try stockfish
    if os.path.exists(STOCKFISH_PATH):
        try:
            transport, engine = await chess.engine.popen_uci(STOCKFISH_PATH)
            limit = chess.engine.Limit(time=0.5, depth=game.bot_level * 3)
            result = await engine.play(board, limit)
            await engine.quit()
            return result.move.uci()
        except Exception:
            pass

    # Fallback: random move weighted toward captures
    moves = list(board.legal_moves)
    captures = [m for m in moves if board.is_capture(m)]
    pool = captures if captures and random.random() < 0.6 else moves
    return random.choice(pool).uci()


# ---------------------------------------------------------------------------
# Room management
# ---------------------------------------------------------------------------

class Room:
    def __init__(self, code: str, mode: str, bot_level: int = 3):
        self.code = code
        self.mode = mode  # "bot" | "multiplayer"
        self.bot_level = bot_level
        self.game = SwapChessGame(mode=mode, bot_level=bot_level)
        self.players: Dict[str, WebSocket] = {}   # color -> websocket
        self.player_names: Dict[str, str] = {}
        self.created_at = time.time()

    def is_full(self) -> bool:
        if self.mode == "bot":
            return "white" in self.players
        return len(self.players) >= 2

    def assign_color(self) -> Optional[str]:
        if "white" not in self.players:
            return "white"
        if "black" not in self.players and self.mode == "multiplayer":
            return "black"
        return None


rooms: Dict[str, Room] = {}


# ---------------------------------------------------------------------------
# WebSocket handler
# ---------------------------------------------------------------------------

async def broadcast(room: Room, message: dict):
    dead = []
    for color, ws in room.players.items():
        try:
            await ws.send_json(message)
        except Exception:
            dead.append(color)
    for c in dead:
        del room.players[c]


async def send_game_state(room: Room):
    state = room.game.state()
    state["type"] = "state"
    state["player_names"] = room.player_names
    state["mode"] = room.mode
    await broadcast(room, state)


@app.websocket("/ws/{room_code}")
async def websocket_endpoint(websocket: WebSocket, room_code: str):
    await websocket.accept()
    room_code = room_code.upper()

    if room_code not in rooms:
        await websocket.send_json({"type": "error", "message": "Room not found"})
        await websocket.close()
        return

    room = rooms[room_code]
    color = room.assign_color()
    if color is None:
        await websocket.send_json({"type": "error", "message": "Room is full"})
        await websocket.close()
        return

    room.players[color] = websocket

    # Send welcome
    await websocket.send_json({
        "type": "welcome",
        "color": color,
        "room_code": room_code,
        "mode": room.mode,
    })

    # If multiplayer, notify when both joined
    if room.mode == "multiplayer" and len(room.players) == 2:
        await broadcast(room, {"type": "opponent_joined"})

    await send_game_state(room)

    try:
        while True:
            data = await websocket.receive_json()
            msg_type = data.get("type")

            if msg_type == "set_name":
                room.player_names[color] = data.get("name", color.capitalize())[:20]
                await send_game_state(room)

            elif msg_type == "move":
                # Validate it's this player's turn
                game = room.game
                if game.board.is_game_over():
                    continue
                expected = "white" if game.board.turn == chess.WHITE else "black"
                if color != expected:
                    await websocket.send_json({"type": "error", "message": "Not your turn"})
                    continue

                uci = data.get("uci", "")
                result = game.apply_move(uci)
                if not result["ok"]:
                    await websocket.send_json({"type": "error", "message": result["error"]})
                    continue

                await send_game_state(room)

                # Bot response
                if room.mode == "bot" and not game.board.is_game_over():
                    await asyncio.sleep(0.4)
                    bot_move = await get_bot_move(game)
                    if bot_move:
                        if bot_move.startswith("SWAP:"):
                            _, fr, to = bot_move.split(":")
                            game.apply_swap(fr, to)
                        else:
                            game.apply_move(bot_move)
                        await send_game_state(room)

            elif msg_type == "swap":
                game = room.game
                if game.board.is_game_over():
                    continue
                expected = "white" if game.board.turn == chess.WHITE else "black"
                if color != expected:
                    await websocket.send_json({"type": "error", "message": "Not your turn"})
                    continue

                fr = data.get("from", "")
                to = data.get("to", "")
                result = game.apply_swap(fr, to)
                if not result["ok"]:
                    await websocket.send_json({"type": "error", "message": result["error"]})
                    continue

                await send_game_state(room)

                # Bot response after swap
                if room.mode == "bot" and not game.board.is_game_over():
                    await asyncio.sleep(0.4)
                    bot_move = await get_bot_move(game)
                    if bot_move:
                        if bot_move.startswith("SWAP:"):
                            _, fr2, to2 = bot_move.split(":")
                            game.apply_swap(fr2, to2)
                        else:
                            game.apply_move(bot_move)
                        await send_game_state(room)

            elif msg_type == "get_moves":
                sq = data.get("square", "")
                moves = room.game.get_legal_moves_for_square(sq)
                await websocket.send_json({"type": "legal_moves", "square": sq, "moves": moves})

            elif msg_type == "resign":
                winner = "black" if color == "white" else "white"
                await broadcast(room, {
                    "type": "resigned",
                    "loser": color,
                    "winner": winner,
                })

    except WebSocketDisconnect:
        del room.players[color]
        if room.mode == "multiplayer":
            await broadcast(room, {"type": "opponent_left"})


# ---------------------------------------------------------------------------
# HTTP endpoints
# ---------------------------------------------------------------------------

@app.post("/api/create-room")
async def create_room(data: dict):
    mode = data.get("mode", "bot")
    bot_level = int(data.get("bot_level", 3))
    code = generate_room_code()
    while code in rooms:
        code = generate_room_code()
    rooms[code] = Room(code, mode, bot_level)
    return {"room_code": code}


@app.get("/api/room/{room_code}")
async def get_room_info(room_code: str):
    code = room_code.upper()
    if code not in rooms:
        return {"exists": False}
    room = rooms[code]
    return {
        "exists": True,
        "mode": room.mode,
        "full": room.is_full(),
        "players": list(room.players.keys()),
    }


@app.get("/api/piece/{color}/{piece_type}", response_class=Response)
async def get_piece_svg(color: str, piece_type: str):
    """Serve a piece SVG using chess.svg library."""
    color_map = {"white": chess.WHITE, "black": chess.BLACK}
    piece_map = {
        "king": chess.KING, "queen": chess.QUEEN, "rook": chess.ROOK,
        "bishop": chess.BISHOP, "knight": chess.KNIGHT, "pawn": chess.PAWN,
    }
    if color not in color_map or piece_type not in piece_map:
        return Response("Not found", status_code=404)
    piece = chess.Piece(piece_map[piece_type], color_map[color])
    svg = chess.svg.piece(piece, size=60)
    return Response(content=svg, media_type="image/svg+xml",
                    headers={"Cache-Control": "public, max-age=86400"})


@app.get("/", response_class=HTMLResponse)
async def index():
    # Always decode as UTF-8 — the file contains non-ASCII characters, and the
    # platform default encoding (e.g. cp1252 on Windows, ascii under a bare C
    # locale on Railway) would raise UnicodeDecodeError and 500 the healthcheck.
    with open(os.path.join(BASE_DIR, "static", "index.html"), encoding="utf-8") as f:
        return f.read()


# ── PWA / root assets ──────────────────────────────────────────────────────
# The manifest, service worker and registration script are referenced from the
# site root, so they need explicit routes (StaticFiles is only mounted at
# /static). A service worker must be served from the root to control the whole
# origin scope.
@app.get("/manifest.json")
async def manifest():
    return FileResponse(os.path.join(BASE_DIR, "manifest.json"),
                        media_type="application/manifest+json")


@app.get("/sw.js")
async def service_worker():
    return FileResponse(os.path.join(BASE_DIR, "sw.js"),
                        media_type="application/javascript",
                        headers={"Cache-Control": "no-cache"})


@app.get("/script.js")
async def script_js():
    return FileResponse(os.path.join(BASE_DIR, "script.js"),
                        media_type="application/javascript")


# ── Content pages ──────────────────────────────────────────────────────────
# Static articles served at clean top-level URLs.  These carry the site's
# written content and are the only pages that load the AdSense script — the
# game screen deliberately does not (see the comment in static/index.html).

PAGES = {
    "how-to-play": "how-to-play.html",
    "strategy": "strategy.html",
    "about": "about.html",
    "privacy": "privacy.html",
    "terms": "terms.html",
}


def _content_page(slug: str) -> FileResponse:
    return FileResponse(
        os.path.join(BASE_DIR, "static", "pages", PAGES[slug]),
        media_type="text/html",
    )


@app.get("/how-to-play", response_class=HTMLResponse)
async def page_how_to_play():
    return _content_page("how-to-play")


@app.get("/strategy", response_class=HTMLResponse)
async def page_strategy():
    return _content_page("strategy")


@app.get("/about", response_class=HTMLResponse)
async def page_about():
    return _content_page("about")


@app.get("/privacy", response_class=HTMLResponse)
async def page_privacy():
    return _content_page("privacy")


@app.get("/terms", response_class=HTMLResponse)
async def page_terms():
    return _content_page("terms")


# ── Crawler / ad-network files ─────────────────────────────────────────────

def _base_url(request: Request) -> str:
    """Absolute origin for this request, honouring the deployment proxy.

    Railway terminates TLS at its edge and forwards plain HTTP, so
    request.base_url reports "http://" unless the forwarded headers are
    trusted. A sitemap advertising http:// URLs for an https:// site gets
    rejected by Search Console, so read the headers directly rather than
    depending on uvicorn's --proxy-headers configuration.
    """
    proto = request.headers.get("x-forwarded-proto", request.url.scheme).split(",")[0].strip()
    host = request.headers.get("x-forwarded-host") or request.headers.get("host")
    if not host:
        return str(request.base_url).rstrip("/")
    return f"{proto}://{host.split(',')[0].strip()}"


# ads.txt MUST be reachable at the site root or AdSense reports "Earnings at
# risk — you need to fix ads.txt file issues" and unauthorised-seller filtering
# suppresses bids.  The file lives in the repo root, which StaticFiles (mounted
# at /static) does not serve, so it needs an explicit route.
@app.get("/ads.txt", response_class=PlainTextResponse)
async def ads_txt():
    return FileResponse(os.path.join(BASE_DIR, "ads.txt"), media_type="text/plain")


@app.get("/robots.txt", response_class=PlainTextResponse)
async def robots_txt(request: Request):
    # Generated rather than served from a file because the Sitemap directive
    # must be an absolute URL, and the deployed domain isn't known at build
    # time. Mediapartners-Google and AdsBot-Google are named explicitly: the
    # AdSense crawler has to read a page to match ads to its content, and
    # blocking it yields irrelevant ads.
    base = _base_url(request)
    return (
        "User-agent: *\n"
        "Allow: /\n"
        "Disallow: /api/\n"
        "\n"
        "User-agent: Mediapartners-Google\n"
        "Allow: /\n"
        "\n"
        "User-agent: AdsBot-Google\n"
        "Allow: /\n"
        "\n"
        f"Sitemap: {base}/sitemap.xml\n"
    )


@app.get("/sitemap.xml")
async def sitemap(request: Request):
    """Built from the live request host so it stays correct on any domain."""
    base = _base_url(request)
    paths = ["/", "/how-to-play", "/strategy", "/about", "/privacy", "/terms"]
    urls = "".join(f"<url><loc>{base}{p}</loc></url>" for p in paths)
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        f"{urls}</urlset>"
    )
    return Response(content=xml, media_type="application/xml")


app.mount("/static", StaticFiles(directory=os.path.join(BASE_DIR, "static")), name="static")

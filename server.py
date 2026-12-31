"""Télécommande PC : serveur à lancer sur le PC (Python 3.9+, aucune installation)."""
import json
import os
import secrets
import socket
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import pc
import steam
from spotify import Spotify, SpotifyError

BASE = Path(__file__).resolve().parent
CONFIG_FILE = BASE / "config.json"


def load_config():
    cfg = {"port": 8765, "pin": "", "spotify_client_id": "", "steam_path": "", "contacts": []}
    if CONFIG_FILE.exists():
        cfg.update(json.loads(CONFIG_FILE.read_text(encoding="utf-8-sig")))
    if not cfg["pin"]:
        cfg["pin"] = f"{secrets.randbelow(10**6):06d}"
    CONFIG_FILE.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
    return cfg


CFG = load_config()
SPOTIFY = Spotify(CFG["spotify_client_id"], CFG["port"], BASE / "spotify_token.json")
APPS = {}
FAILS = {}  # ip -> (nombre d'échecs, heure du dernier)
STEAM = steam.find_steam(CFG["steam_path"])
ART = secrets.token_urlsafe(16)  # les balises <img> ne peuvent pas envoyer le PIN
DEMO_GAMES = [] if pc.WINDOWS or STEAM else [
    {"id": str(i), "name": n, "last": int(time.time()) - i * 200000, "minutes": 9000 // i,
     "minutes2w": 960 // i if i < 3 else 0, "update": i == 4, "percent": 42 if i == 4 else None}
    for i, n in enumerate(["Jeu de démonstration", "Course de nuit", "Donjon pixel", "Station orbitale"], 1)]
CACHE = {"time": 0, "games": []}


def get_games():
    if time.time() - CACHE["time"] > 5:
        CACHE.update(time=time.time(), games=DEMO_GAMES or steam.games(STEAM))
    return CACHE["games"]


def contacts():
    """Contacts Discord de config.json ; l'identifiant de salon doit être numérique."""
    return [c for c in CFG["contacts"] if str(c.get("channel", "")).isdigit() and c.get("name")]


def refresh_apps():
    APPS.clear()
    APPS.update({a["id"]: a["name"] for a in pc.list_apps()})


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *args):
        pass

    def send(self, code, body, ctype="application/json"):
        if ctype == "application/json":
            body = json.dumps(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype if ctype.startswith("image") else ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def is_local(self):
        # La connexion Spotify se fait uniquement depuis le PC lui-même.
        host = self.headers.get("Host", "").split(":")[0]
        return self.client_address[0] == "127.0.0.1" and host == "127.0.0.1"

    def authorized(self):
        ip = self.client_address[0]
        count, last = FAILS.get(ip, (0, 0))
        if count >= 5 and time.time() - last < 60:
            self.send(429, {"error": "Trop d'essais, attends une minute."})
            return False
        given = self.headers.get("X-Pin", "")
        if secrets.compare_digest(given.encode(), str(CFG["pin"]).encode()):
            FAILS.pop(ip, None)
            return True
        FAILS[ip] = (count + 1, time.time())
        self.send(401, {"error": "Code PIN incorrect"})
        return False

    def art(self, appid="", kind=""):
        if not appid.isdigit() or kind not in ("hero", "header") or DEMO_GAMES:
            return self.send(404, {"error": "Introuvable"})
        path = steam.local_art(STEAM, appid, kind)
        if path:
            return self.send(200, path.read_bytes(), "image/jpeg")
        name = "library_hero.jpg" if kind == "hero" else "header.jpg"
        self.send_response(302)  # sinon, image officielle sur les serveurs de Steam
        self.send_header("Location", f"https://cdn.cloudflare.steamstatic.com/steam/apps/{appid}/{name}")
        self.end_headers()

    def do_GET(self):
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        try:
            if url.path == "/":
                page = (BASE / "web" / "index.html").read_bytes()
                return self.send(200, page, "text/html")
            if url.path == "/spotify/login" and self.is_local():
                self.send_response(302)
                self.send_header("Location", SPOTIFY.login_url())
                self.end_headers()
                return
            if url.path == "/callback" and self.is_local():
                SPOTIFY.finish_login(query.get("code"), query.get("state"))
                return self.send(200, "<h1>Spotify connecté. Tu peux fermer cette page.</h1>".encode(), "text/html")
            if url.path.startswith(f"/art/{ART}/"):
                return self.art(*url.path.split("/")[3:])
            if not url.path.startswith("/api/") or not self.authorized():
                if not url.path.startswith("/api/"):
                    self.send(404, {"error": "Introuvable"})
                return
            if url.path == "/api/home":
                return self.send(200, {
                    "games": get_games(), "art": f"/art/{ART}/", "demo": bool(DEMO_GAMES),
                    "audio": pc.audio(), "stats": pc.stats(), "ping": pc.ping(),
                    "contacts": [c["name"] for c in contacts()]})
            if url.path == "/api/apps":
                if query.get("refresh") or not APPS:
                    refresh_apps()
                return self.send(200, [{"id": i, "name": n} for i, n in APPS.items()])
            if url.path == "/api/spotify":
                return self.send(200, SPOTIFY.state())
            if url.path == "/api/spotify/playlists":
                return self.send(200, SPOTIFY.playlists())
            if url.path == "/api/spotify/search":
                return self.send(200, SPOTIFY.search(query.get("q", "")))
            self.send(404, {"error": "Introuvable"})
        except SpotifyError as e:
            self.send(502, {"error": str(e)})
        except Exception as e:
            print("Erreur :", e, file=sys.stderr)
            self.send(500, {"error": "Erreur sur le PC (voir la fenêtre du serveur)."})

    def do_POST(self):
        if not self.authorized():
            return
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 <= size <= 4096:
                return self.send(400, {"error": "Requête invalide"})
            data = json.loads(self.rfile.read(size) or b"{}")
            if self.path == "/api/launch":
                app_id = data.get("id")
                if app_id not in APPS:  # seules les applis de la liste sont lançables
                    return self.send(404, {"error": "Application inconnue"})
                pc.launch(app_id)
            elif self.path in ("/api/play", "/api/details"):
                game = str(data.get("id"))
                if game not in [g["id"] for g in get_games()]:
                    return self.send(404, {"error": "Jeu inconnu"})
                prefix = "steam://rungameid/" if self.path == "/api/play" else "steam://nav/games/details/"
                pc.open_url(prefix + game)
            elif self.path == "/api/call":
                index = int(data["index"])
                if not 0 <= index < len(contacts()):
                    return self.send(404, {"error": "Contact inconnu"})
                pc.open_url(f"discord://-/channels/@me/{contacts()[index]['channel']}")
            elif self.path == "/api/audio":
                pc.set_audio(data.get("what"), data.get("value"))
            elif self.path == "/api/key":
                pc.press(data.get("key"))
            elif self.path == "/api/lock":
                pc.lock()
            elif self.path == "/api/spotify":
                SPOTIFY.command(data.get("action"), data.get("value"))
            else:
                return self.send(404, {"error": "Introuvable"})
            self.send(200, {"ok": True})
        except SpotifyError as e:
            self.send(502, {"error": str(e)})
        except (ValueError, KeyError, AttributeError, TypeError):
            self.send(400, {"error": "Requête invalide"})
        except Exception as e:
            print("Erreur :", e, file=sys.stderr)
            self.send(500, {"error": "Erreur sur le PC (voir la fenêtre du serveur)."})


def local_ip():
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("10.255.255.255", 1))
        return s.getsockname()[0]
    except OSError:
        return "127.0.0.1"
    finally:
        s.close()


if __name__ == "__main__":
    refresh_apps()
    server = ThreadingHTTPServer(("0.0.0.0", CFG["port"]), Handler)
    print("=" * 52)
    print(f"  Sur le téléphone :  http://{local_ip()}:{CFG['port']}")
    print(f"  Code PIN         :  {CFG['pin']}")
    print(f"  Applications     :  {len(APPS)}")
    if CFG["spotify_client_id"]:
        print(f"  Spotify (sur PC) :  http://127.0.0.1:{CFG['port']}/spotify/login")
    print("=" * 52)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass

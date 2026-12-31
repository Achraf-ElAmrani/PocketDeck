"""Client minimal de l'API Spotify (connexion OAuth avec PKCE, sans secret)."""
import base64
import hashlib
import json
import secrets
import time
import urllib.error
import urllib.request
from urllib.parse import urlencode

API = "https://api.spotify.com/v1"
TOKEN_URL = "https://accounts.spotify.com/api/token"
SCOPES = "user-read-playback-state user-modify-playback-state playlist-read-private"


class SpotifyError(Exception):
    pass


class Spotify:
    def __init__(self, client_id, port, token_file):
        self.client_id = client_id
        self.redirect = f"http://127.0.0.1:{port}/callback"
        self.file = token_file
        self.token = json.loads(token_file.read_text()) if token_file.exists() else None
        self.verifier = self.oauth_state = None

    def login_url(self):
        if not self.client_id:
            raise SpotifyError("Ajoute spotify_client_id dans config.json.")
        self.verifier = secrets.token_urlsafe(64)
        self.oauth_state = secrets.token_urlsafe(16)
        digest = hashlib.sha256(self.verifier.encode()).digest()
        challenge = base64.urlsafe_b64encode(digest).decode().rstrip("=")
        return "https://accounts.spotify.com/authorize?" + urlencode({
            "client_id": self.client_id, "response_type": "code",
            "redirect_uri": self.redirect, "scope": SCOPES, "state": self.oauth_state,
            "code_challenge_method": "S256", "code_challenge": challenge})

    def finish_login(self, code, state):
        if not code or not self.oauth_state or state != self.oauth_state:
            raise SpotifyError("Connexion refusée ou expirée, recommence.")
        self._get_token({"grant_type": "authorization_code", "code": code,
                         "redirect_uri": self.redirect, "code_verifier": self.verifier})
        self.oauth_state = None

    def _get_token(self, form):
        form["client_id"] = self.client_id
        try:
            with urllib.request.urlopen(TOKEN_URL, urlencode(form).encode(), timeout=10) as r:
                new = json.load(r)
        except urllib.error.HTTPError as e:
            if e.code == 400:  # jeton expiré ou révoqué
                self.token = None
                self.file.unlink(missing_ok=True)
            raise SpotifyError("Reconnecte Spotify depuis le PC.")
        except OSError:
            raise SpotifyError("Spotify injoignable (connexion Internet ?).")
        new.setdefault("refresh_token", (self.token or {}).get("refresh_token"))
        new["expires_at"] = time.time() + new["expires_in"] - 60
        self.token = new
        self.file.write_text(json.dumps(new))

    def call(self, method, path, body=None, **params):
        if not self.token:
            raise SpotifyError("Spotify n'est pas connecté.")
        if time.time() > self.token["expires_at"]:
            self._get_token({"grant_type": "refresh_token", "refresh_token": self.token["refresh_token"]})
        url = API + path + ("?" + urlencode(params) if params else "")
        data = json.dumps(body).encode() if body is not None else (b"" if method != "GET" else None)
        req = urllib.request.Request(url, data, method=method, headers={
            "Authorization": "Bearer " + self.token["access_token"], "Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=10) as r:
                raw = r.read()
        except urllib.error.HTTPError as e:
            messages = {403: "Action refusée par Spotify (Premium requis ?).",
                        404: "Ouvre Spotify sur le PC puis réessaie.",
                        429: "Trop de requêtes, patiente un peu."}
            raise SpotifyError(messages.get(e.code, f"Erreur Spotify {e.code}"))
        except OSError:
            raise SpotifyError("Spotify injoignable (connexion Internet ?).")
        try:
            return json.loads(raw) if raw else {}
        except ValueError:
            return {}

    def state(self):
        if not self.token:
            return {"connected": False}
        p = self.call("GET", "/me/player")
        item = p.get("item") or {}
        images = (item.get("album") or {}).get("images") or []
        return {"connected": True, "playing": p.get("is_playing", False),
                "title": item.get("name"),
                "artist": ", ".join(a["name"] for a in item.get("artists", [])),
                "cover": images[0]["url"] if images else None,
                "progress": p.get("progress_ms") or 0, "duration": item.get("duration_ms") or 0,
                "shuffle": p.get("shuffle_state", False)}

    def playlists(self):
        items = self.call("GET", "/me/playlists", limit=30).get("items", [])
        return [{"uri": p["uri"], "name": p["name"]} for p in items if p]

    def search(self, q):
        if not q.strip():
            return []
        items = self.call("GET", "/search", q=q, type="track", limit=8)["tracks"]["items"]
        return [{"uri": t["uri"], "name": t["name"] + " · " + t["artists"][0]["name"]} for t in items]

    def _device(self):
        """Appareil actif, sinon le premier ordinateur disponible."""
        devices = self.call("GET", "/me/player/devices").get("devices", [])
        if not devices:
            raise SpotifyError("Ouvre Spotify sur le PC puis réessaie.")
        best = sorted(devices, key=lambda d: (not d["is_active"], d["type"] != "Computer"))[0]
        return {"device_id": best["id"]}

    def command(self, action, value=None):
        if action == "play":
            body = None
            if value:
                body = {"uris": [value]} if value.startswith("spotify:track:") else {"context_uri": value}
            self.call("PUT", "/me/player/play", body, **self._device())
        elif action == "pause":
            self.call("PUT", "/me/player/pause")
        elif action in ("next", "previous"):
            self.call("POST", "/me/player/" + action)
        elif action == "shuffle":
            self.call("PUT", "/me/player/shuffle", state="true" if value else "false")
        elif action == "seek":
            self.call("PUT", "/me/player/seek", position_ms=int(value))
        else:
            raise SpotifyError("Commande inconnue")

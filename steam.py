"""Lit la bibliothèque Steam installée sur le PC (fichiers locaux, aucune clé API)."""
import os
import re
from pathlib import Path

HIDDEN = ("redistributable", "proton", "steam linux runtime", "steamvr")


def parse_vdf(text):
    """Format texte de Valve : "clé" "valeur" ou "clé" { ... }. Clés mises en minuscules."""
    tokens = re.findall(r'"((?:\\.|[^"\\])*)"|([{}])', text)
    root, stack, key = {}, [], None
    node = root
    for string, brace in tokens:
        if brace == "{":
            stack.append(node)
            node = node.setdefault(key, {})
            key = None
        elif brace == "}":
            node = stack.pop() if stack else root
            key = None
        else:
            value = string.replace('\\\\', '\\').replace('\\"', '"')
            if key is None:
                key = value.lower()
            else:
                node[key] = value
                key = None
    return root


def read(path):
    try:
        return parse_vdf(path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return {}


def find_steam(configured=""):
    if configured:
        return Path(configured)
    if os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as key:
                return Path(winreg.QueryValueEx(key, "SteamPath")[0])
        except OSError:
            pass
    return None


def playtimes(root):
    """Temps de jeu du dernier compte utilisé sur ce PC."""
    files = list(root.glob("userdata/*/config/localconfig.vdf"))
    if not files:
        return {}
    data = read(max(files, key=lambda f: f.stat().st_mtime))
    for k in ("userlocalconfigstore", "software", "valve", "steam", "apps"):
        data = data.get(k, {})
    return data


def number(value):
    try:
        return int(value)
    except (TypeError, ValueError):
        return 0


def games(root):
    """Jeux installés, le plus récemment joué en premier."""
    if not root or not root.exists():
        return []
    libraries = {root}
    for entry in read(root / "steamapps" / "libraryfolders.vdf").get("libraryfolders", {}).values():
        if isinstance(entry, dict) and entry.get("path"):
            libraries.add(Path(entry["path"]))
    stats, found = playtimes(root), {}
    for library in libraries:
        for manifest in library.glob("steamapps/appmanifest_*.acf"):
            app = read(manifest).get("appstate", {})
            appid, name = app.get("appid", ""), app.get("name", "")
            if not appid.isdigit() or not name or any(w in name.lower() for w in HIDDEN):
                continue
            s = stats.get(appid, {})
            flags = number(app.get("stateflags"))
            total = number(app.get("bytestodownload"))
            found[appid] = {
                "id": appid, "name": name,
                "last": number(s.get("lastplayed")) or number(app.get("lastplayed")),
                "minutes": number(s.get("playtime")), "minutes2w": number(s.get("playtime2wks")),
                "update": bool(flags & (2 | 1024)),
                "percent": round(100 * number(app.get("bytesdownloaded")) / total) if total else None}
    return sorted(found.values(), key=lambda g: (-g["last"], g["name"].lower()))


def local_art(root, appid, kind):
    """Image déjà téléchargée par Steam (l'organisation du cache varie selon les versions)."""
    if not root:
        return None
    cache = root / "appcache" / "librarycache"
    name = {"hero": "library_hero.jpg", "header": "header.jpg"}[kind]
    for path in [cache / f"{appid}_{name}", *(cache / appid).glob(f"**/{name}")]:
        if path.is_file():
            return path
    return None

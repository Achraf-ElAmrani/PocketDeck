"""Actions sur le PC (Windows). Sur un autre système : mode démo, rien n'est exécuté."""
import json
import os
import subprocess

WINDOWS = os.name == "nt"
KEYS = {"playpause": 0xB3, "next": 0xB0, "prev": 0xB1,
        "volup": 0xAF, "voldown": 0xAE, "mute": 0xAD}
IGNORE = ("uninstall", "désinstall", "readme", "documentation", "help", "aide", "website")


def list_apps():
    if not WINDOWS:
        names = ["Calculatrice", "Discord", "Google Chrome", "Spotify", "Steam", "Visual Studio Code", "Arduino IDE", "VLC"]
        return [{"id": "demo:" + n, "name": n} for n in names]
    # Get-StartApps = tout le menu Démarrer (programmes classiques et Microsoft Store).
    script = "[Console]::OutputEncoding=[Text.Encoding]::UTF8; Get-StartApps | ConvertTo-Json"
    out = subprocess.run(["powershell", "-NoProfile", "-Command", script],
                         capture_output=True, encoding="utf-8", timeout=60, check=True).stdout
    items = json.loads(out)
    if isinstance(items, dict):
        items = [items]
    apps = [{"id": a["AppID"], "name": a["Name"]} for a in items
            if not a["AppID"].lower().startswith("http")
            and not any(word in a["Name"].lower() for word in IGNORE)]
    return sorted(apps, key=lambda a: a["name"].lower())


def launch(app_id):
    if WINDOWS:
        subprocess.Popen(["explorer.exe", "shell:AppsFolder\\" + app_id])
    else:
        print("[démo] lancement :", app_id)


def press(key):
    code = KEYS[key]
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.keybd_event(code, 0, 1, 0)  # appui
        ctypes.windll.user32.keybd_event(code, 0, 3, 0)  # relâchement
    else:
        print("[démo] touche :", key)


def lock():
    if WINDOWS:
        import ctypes
        ctypes.windll.user32.LockWorkStation()
    else:
        print("[démo] verrouillage")


# ---------- Son (nécessite pycaw : installé par demarrer.bat) ----------

def _with_audio(action):
    """Exécute une action audio ; COM doit être initialisé dans chaque fil d'exécution."""
    import gc
    import comtypes
    comtypes.CoInitialize()
    try:
        return action()
    finally:
        gc.collect()  # libère les objets COM avant de fermer COM
        comtypes.CoUninitialize()


def _microphone():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.CreateDevice(AudioUtilities.GetMicrophone())


def _outputs():
    from pycaw.pycaw import AudioUtilities
    return AudioUtilities.GetAllDevices(data_flow=0, device_state=1)  # sorties actives


_demo = {"mic": True, "output": "demo1", "volume": 60}


def audio():
    if not WINDOWS:
        return {"mic": _demo["mic"], "volume": _demo["volume"], "output": _demo["output"],
                "outputs": [{"id": "demo1", "name": "Casque"}, {"id": "demo2", "name": "Haut-parleurs"}]}

    def read():
        from pycaw.pycaw import AudioUtilities
        speakers = AudioUtilities.GetSpeakers()
        result = {"output": speakers.id,
                  "volume": round(speakers.EndpointVolume.GetMasterVolumeLevelScalar() * 100),
                  "outputs": [{"id": d.id, "name": d.FriendlyName} for d in _outputs()]}
        try:
            result["mic"] = not _microphone().EndpointVolume.GetMute()
        except Exception:
            result["mic"] = None  # aucun micro branché
        return result
    try:
        return _with_audio(read)
    except Exception as e:
        print("Son indisponible :", e)
        return None


def set_audio(what, value):
    if what == "volume":
        value = max(0, min(100, int(value)))
    elif what == "output":
        if value not in [o["id"] for o in audio()["outputs"]]:
            raise ValueError("sortie inconnue")
    elif what != "mic":
        raise ValueError("réglage inconnu")
    if not WINDOWS:
        _demo[what] = bool(value) if what == "mic" else value
        return

    def write():
        from pycaw.pycaw import AudioUtilities
        if what == "mic":
            _microphone().EndpointVolume.SetMute(0 if value else 1, None)
        elif what == "volume":
            AudioUtilities.GetSpeakers().EndpointVolume.SetMasterVolumeLevelScalar(value / 100, None)
        else:
            from pycaw.constants import ERole
            AudioUtilities.SetDefaultDevice(value, roles=list(ERole)[:3])
    _with_audio(write)


# ---------- État du PC ----------

_last_cpu = (0, 0)


def stats():
    """Charge processeur et mémoire en %."""
    global _last_cpu
    if not WINDOWS:
        return {"cpu": 23, "ram": 58}
    import ctypes
    idle, kernel, user = (ctypes.c_ulonglong() for _ in range(3))
    ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user))
    total, rest = kernel.value + user.value, idle.value
    d_total, d_idle = total - _last_cpu[0], rest - _last_cpu[1]
    _last_cpu = (total, rest)

    class Memory(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong)] + \
                   [(n, ctypes.c_ulonglong) for n in ("a", "b", "c", "d", "e", "f", "g")]
    memory = Memory()
    memory.length = ctypes.sizeof(memory)
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memory))
    return {"cpu": round(100 * (1 - d_idle / d_total)) if d_total else 0, "ram": memory.load}


def ping():
    """Temps de connexion à Internet en millisecondes, ou None."""
    import socket
    import time
    start = time.perf_counter()
    try:
        socket.create_connection(("1.1.1.1", 443), timeout=1.5).close()
    except OSError:
        return None
    return round((time.perf_counter() - start) * 1000)


def open_url(url):
    if WINDOWS:
        os.startfile(url)
    else:
        print("[démo] ouverture :", url)

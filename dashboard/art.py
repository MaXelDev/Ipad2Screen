"""Affiches, fonds et logos des jeux. Dans l'ordre : tes images, celles de SKlauncher s'il est installé, celles de Steam.
Tes images : dossier images des réglages (%APPDATA%\\ipad-screen ou ~/.config/ipad2screen), <nom>-affiche, <nom>-fond ou <nom>-logo (.jpg, .png, .webp), par exemple roblox-fond.jpg.
Celles de Steam suivent les mises à jour du jeu : vérifiées au lancement puis toutes les 12 h, retéléchargées seulement si elles ont changé.
Les images trouvées en ligne restent dans le cache de ce PC ; "online_images": false dans config.json l'interdit."""
import glob, io, json, os, re, struct, threading, time, urllib.parse, urllib.request
import providers

MINE, CACHE = os.path.join(providers.DATA, "images"), os.path.join(providers.DATA, "cache")
CDN = "https://cdn.cloudflare.steamstatic.com/steam/apps/%s/%s"
STORE = "https://api.steampowered.com/IStoreBrowseService/GetItems/v1/?input_json="      # images du moment ; CDN = adresse fixe, parfois restée sur une vieille version
ASSETS = "https://shared.akamai.steamstatic.com/store_item_assets/"
FILES = {"affiche": "library_600x900.jpg", "fond": "library_hero.jpg", "logo": "logo.png"}
SAME = {"plutonium": "callofdutyblackopsii"}                  # jeu dont le nom sur Steam est différent
SEARCH = {"plutonium": "Call of Duty Black Ops II"}
ASAR = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "sklauncher", "resources", "app.asar")
changed = lambda: None
_asked, _next, _lock = set(), {}, threading.Lock()


def plain(s): return re.sub(r"[^a-z0-9]", "", s.lower())


def _get(url):
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "ipad2screen"}), timeout=10) as r: return r.read(12000000)


def _save(name, data):
    from PIL import Image
    Image.open(io.BytesIO(data)).verify()
    os.makedirs(CACHE, exist_ok=True)
    tmp = os.path.join(CACHE, "tmp-" + name)
    with open(tmp, "wb") as f: f.write(data)
    os.replace(tmp, os.path.join(CACHE, name))


def _steam_id(name):
    key = plain(name); want = SAME.get(key, key)
    q = urllib.parse.urlencode({"term": SEARCH.get(key, name), "l": "english", "cc": "US"})
    items = json.loads(_get("https://store.steampowered.com/api/storesearch/?" + q)).get("items", [])
    return next((i["id"] for i in items if plain(i["name"]) == want), None)


def _current(appid):
    """{affiche, fond} -> adresse des images publiées en ce moment sur Steam."""
    q = {"ids": [{"appid": int(appid)}], "context": {"language": "english", "country_code": "US"}, "data_request": {"include_assets": True}}
    a = json.loads(_get(STORE + urllib.parse.quote(json.dumps(q))))["response"]["store_items"][0].get("assets") or {}
    return {k: ASSETS + a["asset_url_format"].replace("${FILENAME}", a[n]) for k, n in (("affiche", "library_capsule"), ("fond", "library_hero")) if a.get(n)}


def _steam_logo(appid):
    """Logo gardé par Steam sur ce PC : absent de la liste en ligne, mais à jour ici."""
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Software\Valve\Steam") as k: root = winreg.QueryValueEx(k, "SteamPath")[0]
    except (ImportError, OSError): return None
    d = os.path.join(glob.escape(root), "appcache", "librarycache", str(appid))
    return max(glob.glob(os.path.join(d, "logo.png")) + glob.glob(os.path.join(d, "*", "logo.png")), key=os.path.getmtime, default=None)


def _download(slug, name, appid):
    """Prend les images absentes ou changées depuis la dernière fois (adresses notées dans steam.json)."""
    note = os.path.join(CACHE, "steam.json"); new = False
    with _lock:                                              # un jeu à la fois : steam.json est commun
        try:
            with open(note, encoding="utf-8") as f: seen = json.load(f)
        except (OSError, ValueError): seen = {}
        had = seen.setdefault(slug, {})
        try:
            appid = appid or had.get("appid") or _steam_id(name)
            if not appid: return
            now = _current(appid)
        except Exception as e:                               # pas de réseau au démarrage du PC : nouvel essai dans 10 min
            print("images de", name, ":", type(e).__name__); _next[slug] = time.monotonic() + 600; return
        had["appid"] = appid; logo = _steam_logo(appid)
        for kind, f in FILES.items():
            file = "%s-%s%s" % (slug, kind, f[-4:]); have = os.path.exists(os.path.join(CACHE, file))
            url = now.get(kind) or CDN % (appid, f)
            mark = "%s %d" % (logo, os.path.getmtime(logo)) if kind == "logo" and logo else url.split("?")[0] if re.search(r"/[0-9a-f]{40}/", url) else url
            if have and (had.get(kind) == mark or (kind == "logo" and not logo)): continue
            try:
                if kind == "logo" and logo:
                    with open(logo, "rb") as g: data = g.read()
                else: data = _get(url)
                _save(file, data); had[kind] = mark; new = True
            except Exception: pass                           # Steam n'a pas toutes les images de tous les jeux
        os.makedirs(CACHE, exist_ok=True)
        with open(note + ".tmp", "w", encoding="utf-8") as f: json.dump(seen, f)
        os.replace(note + ".tmp", note)
    if new: changed()


def _sklauncher(slug):
    """Fond du lanceur lui-même, lu dans son archive (l'image la plus riche)."""
    try:
        with open(ASAR, "rb") as f:
            a = struct.unpack("<IIII", f.read(16)); files, todo = [], [("", json.loads(f.read(a[3])))]
            while todo:
                p, n = todo.pop()
                for k, v in n["files"].items():
                    if "files" in v: todo.append((p + "/" + k, v))
                    elif re.fullmatch(r"background-.*\.(webp|png|jpg)", k) and "offset" in v: files.append((v["size"], int(v["offset"]), k))
            size, at, k = max(files); f.seek(8 + a[1] + at); _save(slug + "-fond" + os.path.splitext(k)[1], f.read(size))
        changed()
    except Exception as e: print("fond de SKlauncher :", type(e).__name__)


def find(slug, name, appid=None, launcher=""):
    """{affiche, fond, logo} -> chemins connus. Cherche le reste en arrière-plan, une fois par lancement."""
    out = {}
    for kind in FILES:
        out[kind] = next((f for d in (MINE, CACHE) for f in glob.glob(os.path.join(glob.escape(d), "%s-%s.*" % (slug, kind)))), None)
    old = launcher == "SKlauncher" and out["fond"] and out["fond"].startswith(CACHE) and os.path.exists(ASAR) and os.path.getmtime(ASAR) > os.path.getmtime(out["fond"])
    if launcher == "SKlauncher":
        if slug not in _asked and (old or not out["fond"]):   # SKlauncher change de fond selon la saison
            _asked.add(slug); threading.Thread(target=_sklauncher, args=(slug,), daemon=True).start()
    elif slug not in ("minecraft", "minecraft-rust", "roblox") and providers.CFG.get("online_images", True) and time.monotonic() >= _next.get(slug, 0):
        _next[slug] = time.monotonic() + 12 * 3600
        threading.Thread(target=_download, args=(slug, name, appid), daemon=True).start()
    return out

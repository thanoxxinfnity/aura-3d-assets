#!/usr/bin/env python3
"""Aura 3D Asset Vault - resumable bulk uploader to GitHub Releases (stdlib only).

  python3 aura_uploader.py audio                 # Part 1: Kenney CC0 audio -> bulk-audio-cc0-v1
  python3 aura_uploader.py anime  [--max-seconds N]   # anime-catalog idx 78..2999 -> bulk-anime-v1
  python3 aura_uploader.py models [--max-seconds N]   # catalog idx 0..2999     -> bulk-models-v1
  python3 aura_uploader.py report

Tokens come from env: GITHUB_TOKEN, SKETCHFAB_TOKEN (never printed).
Progress lives in state.json next to this script; rerun the same command to resume.
"""
import json, os, sys, time, zipfile, shutil, urllib.request, urllib.error, urllib.parse, re

REPO = "thanoxxinfnity/aura-3d-assets"
SITE = "https://aura-3d-vault.vercel.app"
HERE = os.path.dirname(os.path.abspath(__file__))
STATE = os.path.join(HERE, "state.json")
WORK = os.environ.get("AURA_WORK", os.path.join(HERE, "staging"))
PART_LIMIT = int(1.9 * 1024**3)
MODEL_MAX = 500 * 1024**2
UA = "aura-uploader/1.0"

KENNEY = ["casino-audio", "digital-audio", "impact-sounds", "interface-sounds", "music-jingles",
          "rpg-audio", "sci-fi-sounds", "ui-audio", "voiceover-pack", "voiceover-pack-fighter"]

JOBS = {
    "anime":  dict(catalog="anime-catalog.json", tag="bulk-anime-v1",  prefix="aura-anime-hark-part",  start=78, end=2999),
    "models": dict(catalog="catalog.json",       tag="bulk-models-v1", prefix="aura-models-hark-part", start=0,  end=2999),
}

def log(*a):
    print(time.strftime("%H:%M:%S"), *a, flush=True)

# ---------------- state ----------------
STATE_TAG = "uploader-state"

def pull_state():
    """Fetch state.json from the uploader-state release (for fresh runners)."""
    s, rel = gh(f"/repos/{REPO}/releases/tags/{STATE_TAG}")
    if s != 200:
        return
    for a in rel.get("assets", []):
        if a["name"] == "state.json":
            with req(a["url"], headers=gh_headers({"Accept": "application/octet-stream"})) as r:
                open(STATE, "wb").write(r.read())
            log("pulled state.json from release")

def push_state():
    if not os.path.exists(STATE):
        return
    rel = get_release(STATE_TAG)
    for a in rel.get("assets", []) or release_assets(rel).values():
        if a["name"] == "state.json":
            gh(f"/repos/{REPO}/releases/assets/{a['id']}", "DELETE")
    url = f"https://uploads.github.com/repos/{REPO}/releases/{rel['id']}/assets?name=state.json"
    data = open(STATE, "rb").read()
    with req(url, "POST", gh_headers({"Content-Type": "application/json"}), data) as r:
        r.read()

def load_state():
    if os.path.exists(STATE):
        return json.load(open(STATE))
    return {}

def save_state(st):
    tmp = STATE + ".tmp"
    json.dump(st, open(tmp, "w"), indent=1)
    os.replace(tmp, STATE)

# ---------------- http ----------------
def req(url, method="GET", headers=None, data=None, timeout=120):
    h = {"User-Agent": UA}
    h.update(headers or {})
    r = urllib.request.Request(url, method=method, headers=h, data=data)
    return urllib.request.urlopen(r, timeout=timeout)

def gh_headers(extra=None):
    h = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
    tok = os.environ.get("GITHUB_TOKEN") or os.environ.get("GH_TOKEN")
    if tok:
        h["Authorization"] = "Bearer " + tok
    h.update(extra or {})
    return h

def gh(path, method="GET", body=None):
    data = json.dumps(body).encode() if body is not None else None
    hd = gh_headers({"Content-Type": "application/json"} if data else None)
    try:
        with req("https://api.github.com" + path, method, hd, data) as r:
            return r.status, json.loads(r.read() or b"null")
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read() or b"null")

def get_release(tag):
    s, d = gh(f"/repos/{REPO}/releases/tags/{tag}")
    if s == 200:
        return d
    s, d = gh(f"/repos/{REPO}/releases", "POST",
              {"tag_name": tag, "target_commitish": "main", "name": tag,
               "body": "Aura 3D Asset Vault bulk pack. See ATTRIBUTION.txt inside each part."})
    if s not in (200, 201):
        raise SystemExit(f"cannot create release {tag}: HTTP {s} {d.get('message') if d else ''}")
    log("created release", tag)
    return d

def release_assets(rel):
    out, page = {}, 1
    while True:
        s, d = gh(f"/repos/{REPO}/releases/{rel['id']}/assets?per_page=100&page={page}")
        if s != 200 or not d:
            return out
        for a in d:
            out[a["name"]] = a
        page += 1

def upload_asset(rel, path, name):
    size = os.path.getsize(path)
    have = release_assets(rel).get(name)
    if have and have.get("state") == "uploaded" and have["size"] == size:
        log("already on release:", name)
        return have["browser_download_url"]
    if have:  # broken/partial asset -> delete
        gh(f"/repos/{REPO}/releases/assets/{have['id']}", "DELETE")
    url = f"https://uploads.github.com/repos/{REPO}/releases/{rel['id']}/assets?name={urllib.parse.quote(name)}"
    for attempt in range(5):
        try:
            with open(path, "rb") as f:
                hd = gh_headers({"Content-Type": "application/zip", "Content-Length": str(size)})
                with req(url, "POST", hd, f, timeout=3600) as r:
                    d = json.loads(r.read())
                    log(f"uploaded {name} ({size/1e6:.1f} MB)")
                    return d["browser_download_url"]
        except Exception as e:
            log(f"upload failed ({e}); retry {attempt+1}/5")
            stale = release_assets(rel).get(name)
            if stale:
                gh(f"/repos/{REPO}/releases/assets/{stale['id']}", "DELETE")
            time.sleep(min(30 * 2**attempt, 180))
    raise SystemExit(f"upload of {name} failed 5 times")

def download(url, dest, headers=None, max_bytes=None):
    with req(url, headers=headers, timeout=600) as r, open(dest + ".part", "wb") as f:
        n = 0
        while True:
            b = r.read(1 << 20)
            if not b:
                break
            n += len(b)
            if max_bytes and n > max_bytes:
                raise ValueError("too big")
            f.write(b)
    os.replace(dest + ".part", dest)
    return n

# ---------------- Part 1: Kenney audio ----------------
def run_audio():
    st = load_state()
    au = st.setdefault("audio", {"uploaded_parts": []})
    name = "aura-cc0-audio-kenney-part-001.zip"
    rel = get_release("bulk-audio-cc0-v1")
    if any(p["name"] == name for p in au["uploaded_parts"]):
        log("audio already done")
        return
    d = os.path.join(WORK, "audio")
    os.makedirs(d, exist_ok=True)
    for slug in KENNEY:
        dest = os.path.join(d, f"kenney-{slug}.zip")
        if os.path.exists(dest):
            continue
        hexid = ("assets/" + slug).encode().hex()
        with req(f"https://kenney.nl/download-link/{hexid}",
                 headers={"Referer": f"https://kenney.nl/assets/{slug}", "Accept": "application/json"}) as r:
            link = json.loads(r.read())["url"]
        n = download(link, dest, headers={"Referer": f"https://kenney.nl/assets/{slug}"})
        log(f"kenney {slug}: {n/1e6:.1f} MB")
    zp = os.path.join(WORK, name)
    with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED) as z:
        for slug in KENNEY:
            z.write(os.path.join(d, f"kenney-{slug}.zip"), f"kenney-{slug}.zip")
        z.writestr("LICENSE.txt", "All packs by Kenney (www.kenney.nl), licensed CC0 1.0 Universal "
                   "(https://creativecommons.org/publicdomain/zero/1.0/).\nSources:\n" +
                   "\n".join(f"https://kenney.nl/assets/{s}" for s in KENNEY) + "\n")
    url = upload_asset(rel, zp, name)
    au["uploaded_parts"].append({"name": name, "url": url, "packs": len(KENNEY)})
    save_state(st)
    shutil.rmtree(d, ignore_errors=True)
    os.remove(zp)

# ---------------- Part 2: Sketchfab models ----------------
def uid_of(m):
    if m.get("uid"):
        return m["uid"]
    mm = re.search(r"([0-9a-f]{32})", m.get("source_url", "") + m.get("viewerUrl", ""))
    return mm.group(1) if mm else None

def sf_download_info(uid):
    tok = os.environ.get("SKETCHFAB_TOKEN")
    hd = {"Authorization": "Token " + tok} if tok else {}
    delays = [30, 60, 120, 180, 180, 180]
    for i in range(len(delays) + 1):
        try:
            with req(f"https://api.sketchfab.com/v3/models/{uid}/download", headers=hd, timeout=60) as r:
                return json.loads(r.read())
        except urllib.error.HTTPError as e:
            if e.code == 429 and i < len(delays):
                log(f"429 rate limit, sleeping {delays[i]}s")
                time.sleep(delays[i])
                continue
            if e.code in (401, 403) and not tok:
                raise SystemExit("Sketchfab needs SKETCHFAB_TOKEN")
            return {"_error": e.code}
        except Exception as e:
            return {"_error": str(e)}
    return {"_error": 429}

def safe(s):
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", s).strip("-")[:60] or "model"

def run_models(kind, max_seconds):
    t0 = time.time()
    cfg = JOBS[kind]
    cat = json.loads(req(f"{SITE}/{cfg['catalog']}").read())["models"]
    st = load_state()
    js = st.setdefault(kind, {"next_idx": cfg["start"], "done_uids": [], "uploaded_parts": [],
                              "skipped": [], "staged": [], "staged_bytes": 0})
    rel = get_release(cfg["tag"])
    stage = os.path.join(WORK, kind)
    os.makedirs(stage, exist_ok=True)
    done = set(js["done_uids"])

    # resume: drop staged entries whose files vanished (they get re-fetched)
    keep = [s for s in js["staged"] if os.path.exists(os.path.join(stage, s["file"]))]
    lost = [s for s in js["staged"] if s not in keep]
    js["staged"] = keep
    js["staged_bytes"] = sum(s["bytes"] for s in keep)
    if lost:
        js["next_idx"] = min(js["next_idx"], min(s["idx"] for s in lost))
        log(f"{len(lost)} staged files missing, re-fetching from idx {js['next_idx']}")
    staged_uids = {s["uid"] for s in keep}

    def flush_part():
        if not js["staged"]:
            return
        n = len(js["uploaded_parts"]) + 1
        name = f"{cfg['prefix']}-{n:03d}.zip"
        zp = os.path.join(WORK, name)
        with zipfile.ZipFile(zp, "w", zipfile.ZIP_STORED, allowZip64=True) as z:
            lines = []
            for s in js["staged"]:
                z.write(os.path.join(stage, s["file"]), s["file"])
                lines.append(f"{s['file']}\n  \"{s['name']}\" by {s['author']}\n  {s['source_url']}\n"
                             f"  License: CC BY 4.0 (https://creativecommons.org/licenses/by/4.0/)\n")
            z.writestr("ATTRIBUTION.txt", "\n".join(lines))
            z.writestr("manifest.json", json.dumps(js["staged"], indent=1))
        url = upload_asset(rel, zp, name)
        js["uploaded_parts"].append({"name": name, "url": url, "models": len(js["staged"]),
                                     "bytes": os.path.getsize(zp)})
        js["done_uids"].extend(s["uid"] for s in js["staged"])
        done.update(s["uid"] for s in js["staged"])
        for s in js["staged"]:
            try: os.remove(os.path.join(stage, s["file"]))
            except FileNotFoundError: pass
        os.remove(zp)
        js["staged"], js["staged_bytes"] = [], 0
        save_state(st)
        push_state()

    counter = 0
    while js["next_idx"] <= min(cfg["end"], len(cat) - 1):
        if max_seconds and time.time() - t0 > max_seconds:
            log("time budget reached; flushing staged models and saving state")
            flush_part()
            save_state(st)
            push_state()
            return
        idx = js["next_idx"]
        m = cat[idx]
        uid = uid_of(m)
        if not uid or uid in done or uid in staged_uids:
            js["next_idx"] += 1
            continue
        info = sf_download_info(uid)
        pick = info.get("glb") or info.get("gltf")
        if not pick:
            js["skipped"].append({"idx": idx, "uid": uid, "why": f"no download ({info.get('_error')})"})
        elif (pick.get("size") or 0) > MODEL_MAX:
            js["skipped"].append({"idx": idx, "uid": uid, "why": "over 500 MB"})
        else:
            ext = ".glb" if info.get("glb") else ".gltf.zip"
            fn = f"{idx:04d}-{safe(m.get('name',''))}-{uid[:8]}{ext}"
            if js["staged_bytes"] + (pick.get("size") or 0) > PART_LIMIT:
                flush_part()
            try:
                n = download(pick["url"], os.path.join(stage, fn), max_bytes=MODEL_MAX)
                js["staged"].append({"idx": idx, "uid": uid, "file": fn, "bytes": n, "name": m.get("name", ""),
                                     "author": m.get("author", ""), "source_url": m.get("source_url", "")})
                js["staged_bytes"] += n
                staged_uids.add(uid)
                log(f"[{kind} {idx}] {fn} {n/1e6:.1f} MB (part buffer {js['staged_bytes']/1e9:.2f} GB)")
            except Exception as e:
                js["skipped"].append({"idx": idx, "uid": uid, "why": f"download: {e}"})
        js["next_idx"] += 1
        counter += 1
        if counter % 10 == 0:
            save_state(st)
    flush_part()
    save_state(st)
    push_state()
    log(f"{kind} complete")

def report():
    st = load_state()
    for k, v in st.items():
        parts = v.get("uploaded_parts", [])
        print(f"== {k}: {len(parts)} parts, {sum(p.get('models',0) for p in parts)} models, "
              f"next_idx={v.get('next_idx','-')}, skipped={len(v.get('skipped',[]))}, staged={len(v.get('staged',[]))}")
        for p in parts:
            print("  ", p["url"])

if __name__ == "__main__":
    a = sys.argv[1:] or ["report"]
    ms = int(a[a.index("--max-seconds") + 1]) if "--max-seconds" in a else 0
    if "--pull-state" in a:
        pull_state()
    if a[0] == "push-state":
        push_state()
    elif a[0] == "audio":
        run_audio()
    elif a[0] in JOBS:
        run_models(a[0], ms)
    report()

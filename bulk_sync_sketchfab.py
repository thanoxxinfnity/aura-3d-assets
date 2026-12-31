#!/usr/bin/env python3
"""
Aura AI — Realistic PBR Sketchfab-Only Bulk Sync (Hark / Local)
Usage:
  export SKETCHFAB_TOKEN="your_token"
  python3 bulk_sync_sketchfab.py --query "monster" --category enemies-monsters --limit 30
"""
import os, re, sys, json, time, argparse, subprocess, urllib.parse

UA = "Mozilla/5.0 (compatible; AuraAI-PBRSync/2.0)"
BAD = ["low poly", "lowpoly", "low-poly", "voxel", "minecraft", "roblox", "blocky", "cartoon", "chibi", "pixel", "stylized", "cute", "toy", "lego"]

def curl_json(url, token):
    cmd = ["curl", "-sSL", "--retry", "2", "--max-time", "30", "-A", UA, "-H", f"Authorization: Token {token}", url]
    return json.loads(subprocess.check_output(cmd, timeout=35).decode("utf-8", errors="replace"))

def main():
    p = argparse.ArgumentParser()
    p.add_argument("--query", required=True)
    p.add_argument("--category", default="small-props")
    p.add_argument("--limit", type=int, default=25)
    p.add_argument("--delay", type=float, default=3.5)
    args = p.parse_args()
    token = os.environ.get("SKETCHFAB_TOKEN", "").strip().lower()
    if not token:
        sys.exit("Set SKETCHFAB_TOKEN env var first!")
    os.makedirs(f"models/{args.category}", exist_ok=True)
    os.makedirs("thumbs", exist_ok=True)
    data = json.load(open("catalog.json"))
    seen = {m.get("source_url") for m in data["models"]}
    params = urllib.parse.urlencode({"type": "models", "q": args.query, "downloadable": "true", "pbr_type": "metalness", "sort_by": "-likeCount", "count": 24})
    next_url = f"https://api.sketchfab.com/v3/search?{params}"
    added = 0
    while next_url and added < args.limit:
        res = curl_json(next_url, token)
        for item in res.get("results", []):
            if added >= args.limit: break
            uid, name = item.get("uid", ""), item.get("name", "")
            vurl = item.get("viewerUrl", "")
            if not uid or vurl in seen or any(b in name.lower() for b in BAD): continue
            if (item.get("faceCount") or 0) < 2000: continue
            try:
                dl = curl_json(f"https://api.sketchfab.com/v3/models/{uid}/download", token)
            except Exception:
                time.sleep(20); continue
            glb = dl.get("glb")
            if not glb or not glb.get("url") or glb.get("size", 0) > 25*1024*1024: continue
            safe = re.sub(r"[^a-z0-9\-]+", "-", name.lower()).strip("-")[:42] or uid[:8]
            dst = f"models/{args.category}/{safe}-{uid[:6]}.glb"
            r = subprocess.run(["curl", "-sSL", "--retry", "3", "-A", UA, "-o", dst, glb["url"]])
            if r.returncode == 0 and os.path.getsize(dst) > 5000:
                sz = os.path.getsize(dst)
                data["models"].append({
                    "id": f"sf-{uid[:8]}", "name": name, "category": args.category,
                    "faces": item.get("faceCount", 0), "pbr": True, "source": "Sketchfab",
                    "author": (item.get("user") or {}).get("displayName", "Creator"),
                    "license": (item.get("license") or {}).get("label", "CC Attribution"),
                    "source_url": vurl, "size_kb": round(sz/1024, 1), "size_mb": round(sz/(1024*1024), 2),
                    "path": dst, "raw_url": f"https://raw.githubusercontent.com/thanoxxinfnity/aura-3d-assets/main/{dst}"
                })
                seen.add(vurl); added += 1
                print(f"[{added}/{args.limit}] {dst} ({sz//1024} KB)")
                time.sleep(args.delay)
        next_url = res.get("next")
    data["total_models"] = len(data["models"])
    json.dump(data, open("catalog.json", "w"), indent=2)
    print(f"Done! Added {added} realistic PBR Sketchfab models.")

if __name__ == "__main__":
    main()

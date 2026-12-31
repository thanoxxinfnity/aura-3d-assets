#!/usr/bin/env python3
"""
Aura 3D Asset Vault — Read-Only MCP Server (Zero External Dependencies)
Connects any MCP-compatible AI coding agent to the live Aura 3D Asset Vault JSON API.

Tools exposed:
  - vault_stats(): Returns live counts for all datasets.
  - search_models(query, style="realistic", category="all", limit=10): Search 3D PBR & Anime models.
  - search_prompts(query, category="all", tier="all", limit=10): Search game improvement prompts.
  - get_skill(query, category="all", verified_only=False, limit=10): Search game-dev agent skills.
  - get_toolkit_or_fix(query, category="all", limit=10): Search animations, audio/SFX, environments, VFX, systems, UI & Godot 4 fixes.

Run via MCP client config:
  { "command": "python3", "args": ["/path/to/aura_mcp_server.py"] }
"""

import json
import sys
import urllib.request

BASE_URL = "https://aura-3d-vault.vercel.app"
FALLBACK_RAW = "https://raw.githubusercontent.com/thanoxxinfnity/aura-3d-assets/main"
_CACHE = {}

def _fetch_json(filename):
    if filename in _CACHE:
        return _CACHE[filename]
    for base in (BASE_URL, FALLBACK_RAW):
        try:
            req = urllib.request.Request(
                f"{base}/{filename}",
                headers={"User-Agent": "AuraVaultMCP/1.0"}
            )
            with urllib.request.urlopen(req, timeout=20) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                _CACHE[filename] = data
                return data
        except Exception:
            continue
    return {}

def _match(item, query):
    if not query:
        return True
    q = query.lower().strip()
    hay = json.dumps(item, ensure_ascii=False).lower()
    return all(tok in hay for tok in q.split())

def tool_vault_stats():
    cat = _fetch_json("catalog.json").get("models", [])
    an = _fetch_json("anime-catalog.json").get("models", [])
    pr = _fetch_json("prompts.json").get("items", [])
    sk = _fetch_json("skills.json").get("items", [])
    tk = _fetch_json("toolkit.json").get("items", [])
    return {
        "live_site": BASE_URL,
        "realistic_3d_models": len(cat),
        "anime_3d_models": len(an),
        "game_prompts": len(pr),
        "agent_skills": len(sk),
        "toolkit_and_fixes": len(tk),
        "total_items": len(cat) + len(an) + len(pr) + len(sk) + len(tk)
    }

def tool_search_models(args):
    q = args.get("query", "")
    style = str(args.get("style", "realistic")).lower()
    cat = str(args.get("category", "all")).lower()
    limit = min(int(args.get("limit", 10)), 30)
    fn = "anime-catalog.json" if style == "anime" else "catalog.json"
    models = _fetch_json(fn).get("models", [])
    res = []
    for m in models:
        if cat != "all" and str(m.get("category", "")).lower() != cat:
            continue
        if _match(m, q):
            res.append({
                "name": m.get("name"),
                "category": m.get("category"),
                "faces": m.get("faces", m.get("faceCount")),
                "pbr": m.get("pbr"),
                "animated": m.get("animated"),
                "author": m.get("author"),
                "license": m.get("license"),
                "download_url": m.get("raw_url") or m.get("source_url"),
                "viewer_url": m.get("viewerUrl") or m.get("source_url"),
                "thumbnail": m.get("thumbnail")
            })
            if len(res) >= limit:
                break
    return {"style": style, "count": len(res), "models": res}

def tool_search_prompts(args):
    q = args.get("query", "")
    cat = str(args.get("category", "all")).lower()
    tier = str(args.get("tier", "all")).lower()
    limit = min(int(args.get("limit", 10)), 30)
    items = _fetch_json("prompts.json").get("items", [])
    res = []
    for p in items:
        if cat != "all" and str(p.get("cat", "")).lower() != cat:
            continue
        if tier != "all" and str(p.get("tier", "")).lower() != tier:
            continue
        if _match(p, q):
            res.append(p)
            if len(res) >= limit:
                break
    return {"count": len(res), "prompts": res}

def tool_get_skill(args):
    q = args.get("query", "")
    cat = str(args.get("category", "all")).lower()
    verified_only = bool(args.get("verified_only", False))
    limit = min(int(args.get("limit", 10)), 30)
    items = _fetch_json("skills.json").get("items", [])
    res = []
    for s in items:
        if verified_only and not s.get("verified"):
            continue
        if cat != "all" and str(s.get("cat", "")).lower() != cat:
            continue
        if _match(s, q):
            res.append(s)
            if len(res) >= limit:
                break
    return {"count": len(res), "skills": res}

def tool_get_toolkit_or_fix(args):
    q = args.get("query", "")
    cat = str(args.get("category", "all")).lower()
    limit = min(int(args.get("limit", 10)), 30)
    items = _fetch_json("toolkit.json").get("items", [])
    res = []
    for t in items:
        if cat != "all" and str(t.get("cat", "")).lower() != cat:
            continue
        if _match(t, q):
            res.append(t)
            if len(res) >= limit:
                break
    return {"count": len(res), "items": res}

TOOLS_SCHEMA = [
    {
        "name": "vault_stats",
        "description": "Get live item counts across all Aura 3D Asset Vault datasets.",
        "inputSchema": {"type": "object", "properties": {}}
    },
    {
        "name": "search_models",
        "description": "Search CC-BY realistic PBR or anime 3D models with download and viewer URLs.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "style": {"type": "string", "enum": ["realistic", "anime"]},
                "category": {"type": "string"},
                "limit": {"type": "integer"}
            }
        }
    },
    {
        "name": "search_prompts",
        "description": "Search copy-ready game visual and gameplay improvement prompts.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "category": {"type": "string"},
                "tier": {"type": "string", "enum": ["all", "low", "mid", "high"]},
                "limit": {"type": "integer"}
            }
        }
    },
    {
        "name": "get_skill",
        "description": "Search game-dev AI agent skills across Godot, Unity, Unreal, Three.js, and Blender.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "category": {"type": "string"},
                "verified_only": {"type": "boolean"},
                "limit": {"type": "integer"}
            }
        }
    },
    {
        "name": "get_toolkit_or_fix",
        "description": "Search animations, audio/SFX packs (including itch.io & PopPop AI), environments, VFX, game parts, UI kits, and Godot 4 bug fixes.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string"},
                "category": {"type": "string"},
                "limit": {"type": "integer"}
            }
        }
    }
]

def handle_request(req):
    method = req.get("method")
    req_id = req.get("id")
    if method == "initialize":
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "serverInfo": {"name": "aura-3d-asset-vault", "version": "5.1.0"},
                "capabilities": {"tools": {}}
            }
        }
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": TOOLS_SCHEMA}}
    if method == "tools/call":
        params = req.get("params") or {}
        name = params.get("name")
        args = params.get("arguments") or {}
        if name == "vault_stats":
            out = tool_vault_stats()
        elif name == "search_models":
            out = tool_search_models(args)
        elif name == "search_prompts":
            out = tool_search_prompts(args)
        elif name == "get_skill":
            out = tool_get_skill(args)
        elif name == "get_toolkit_or_fix":
            out = tool_get_toolkit_or_fix(args)
        else:
            return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": f"Unknown tool: {name}"}}
        return {
            "jsonrpc": "2.0", "id": req_id,
            "result": {"content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False, indent=2)}]}
        }
    if req_id is not None:
        return {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Method not found"}}
    return None

def main():
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
            resp = handle_request(req)
            if resp is not None:
                sys.stdout.write(json.dumps(resp) + "\n")
                sys.stdout.flush()
        except Exception as e:
            sys.stderr.write(f"MCP error: {e}\n")
            sys.stderr.flush()

if __name__ == "__main__":
    main()

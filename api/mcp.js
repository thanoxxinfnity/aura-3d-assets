// Aura 3D Asset Vault — Live Remote HTTP MCP Server (Vercel Serverless Function)
// Endpoint: https://aura-3d-vault.vercel.app/api/mcp
// Protocol: JSON-RPC 2.0 (MCP 2024-11-05)

const BASE_URL = "https://aura-3d-vault.vercel.app";
const CACHE = new Map();

async function fetchDataset(file) {
  const cached = CACHE.get(file);
  if (cached && (Date.now() - cached.ts) < 5 * 60 * 1000) {
    return cached.data;
  }
  const resp = await fetch(`${BASE_URL}/${file}`, {
    headers: { "User-Agent": "AuraVaultMCP/5.3" }
  });
  if (!resp.ok) throw new Error(`Failed to fetch ${file}: HTTP ${resp.status}`);
  const data = await resp.json();
  CACHE.set(file, { ts: Date.now(), data });
  return data;
}

function matchesQuery(item, query) {
  if (!query) return true;
  const tokens = String(query).toLowerCase().trim().split(/\s+/).filter(Boolean);
  if (!tokens.length) return true;
  const hay = (
    (item.name || "") + " " +
    (item.title || "") + " " +
    (item.summary || "") + " " +
    (item.desc || "") + " " +
    (item.prompt || "") + " " +
    (item.scope || "") + " " +
    (item.tags || "") + " " +
    (item.category || item.cat || "") + " " +
    (item.source || "")
  ).toLowerCase();
  return tokens.every(t => hay.includes(t));
}

const TOOLS = [
  {
    name: "list_downloads",
    description: "List downloadable ZIP bundles (3D models and CC0 audio) on GitHub Releases, live, with direct download URLs and upload progress.",
    inputSchema: {
      type: "object",
      properties: {
        release: { type: "string", enum: ["all", "bulk-anime-v1", "bulk-models-v1", "bulk-audio-cc0-v1"] }
      }
    }
  },
  {
    name: "vault_stats",
    description: "Get live counts across all Aura 3D Asset Vault datasets.",
    inputSchema: { type: "object", properties: {} }
  },
  {
    name: "search_models",
    description: "Search CC-BY realistic PBR or anime 3D models with download and viewer URLs.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string" },
        style: { type: "string", enum: ["realistic", "anime"] },
        category: { type: "string" },
        limit: { type: "integer" }
      }
    }
  },
  {
    name: "search_prompts",
    description: "Search English game visual and gameplay improvement prompts (30,000+).",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string" },
        category: { type: "string" },
        tier: { type: "string", enum: ["all", "low", "mid", "high"] },
        limit: { type: "integer" }
      }
    }
  },
  {
    name: "get_skill",
    description: "Search game-dev AI agent skills (4,000+) across Godot, Unity, Unreal, Three.js, and Blender.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string" },
        category: { type: "string" },
        verified_only: { type: "boolean" },
        limit: { type: "integer" }
      }
    }
  },
  {
    name: "get_toolkit_or_fix",
    description: "Search animations, audio/SFX packs, environments, VFX, game parts, UI kits, and Godot 4 fixes.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string" },
        category: { type: "string" },
        limit: { type: "integer" }
      }
    }
  }
];

async function liveDownloads() {
  const cached = CACHE.get("__downloads");
  if (cached && (Date.now() - cached.ts) < 5 * 60 * 1000) return cached.data;
  let data;
  try {
    const resp = await fetch("https://api.github.com/repos/thanoxxinfnity/aura-3d-assets/releases?per_page=50", {
      headers: { "User-Agent": "AuraVaultMCP/5.3", "Accept": "application/vnd.github+json" }
    });
    if (!resp.ok) throw new Error("HTTP " + resp.status);
    const rels = await resp.json();
    const files = [];
    for (const r of rels) {
      if (r.tag_name === "uploader-state") continue;
      for (const a of (r.assets || [])) {
        files.push({ release: r.tag_name, file: a.name, size_mb: Math.round(a.size / 104857.6) / 10, download_url: a.browser_download_url, uploaded_at: a.updated_at });
      }
    }
    let progress = null;
    try { progress = (await fetchDataset("downloads.json")).progress; } catch (e) {}
    data = { source: "github-live", total_files: files.length, files, progress_snapshot: progress };
  } catch (e) {
    const snap = await fetchDataset("downloads.json");
    data = Object.assign({ source: "snapshot" }, snap);
  }
  CACHE.set("__downloads", { ts: Date.now(), data });
  return data;
}

async function runTool(name, args = {}) {
  const limit = Math.min(Math.max(parseInt(args.limit || 10, 10) || 10, 1), 30);

  if (name === "list_downloads") {
    const d = await liveDownloads();
    const rel = String(args.release || "all");
    const files = rel === "all" ? d.files : d.files.filter(f => f.release === rel);
    return Object.assign({}, d, { files, total_files: files.length });
  }

  if (name === "vault_stats") {
    const [cat, an, pr, sk, tk] = await Promise.all([
      fetchDataset("catalog.json"),
      fetchDataset("anime-catalog.json"),
      fetchDataset("prompts.json"),
      fetchDataset("skills.json"),
      fetchDataset("toolkit.json")
    ]);
    return {
      live_site: BASE_URL,
      mcp_url: `${BASE_URL}/api/mcp`,
      realistic_3d_models: (cat.models || []).length,
      anime_3d_models: (an.models || []).length,
      game_prompts: (pr.items || []).length,
      agent_skills: (sk.items || []).length,
      toolkit_and_fixes: (tk.items || []).length,
      total_items: (cat.models || []).length + (an.models || []).length + (pr.items || []).length + (sk.items || []).length + (tk.items || []).length
    };
  }

  if (name === "search_models") {
    const style = String(args.style || "realistic").toLowerCase();
    const cat = String(args.category || "all").toLowerCase();
    const data = await fetchDataset(style === "anime" ? "anime-catalog.json" : "catalog.json");
    const out = [];
    for (const m of (data.models || [])) {
      if (cat !== "all" && String(m.category || "").toLowerCase() !== cat) continue;
      if (matchesQuery(m, args.query)) {
        out.push({
          name: m.name,
          category: m.category,
          faces: m.faces || m.faceCount || 0,
          pbr: Boolean(m.pbr),
          animated: Boolean(m.animated),
          author: m.author,
          license: m.license,
          download_url: m.raw_url || m.source_url,
          viewer_url: m.viewerUrl || m.source_url,
          thumbnail: m.thumbnail
        });
        if (out.length >= limit) break;
      }
    }
    return { style, count: out.length, models: out };
  }

  if (name === "search_prompts") {
    const cat = String(args.category || "all").toLowerCase();
    const tier = String(args.tier || "all").toLowerCase();
    const data = await fetchDataset("prompts.json");
    const out = [];
    for (const p of (data.items || [])) {
      if (cat !== "all" && String(p.cat || "").toLowerCase() !== cat) continue;
      if (tier !== "all" && String(p.tier || "").toLowerCase() !== tier) continue;
      if (matchesQuery(p, args.query)) {
        out.push(p);
        if (out.length >= limit) break;
      }
    }
    return { count: out.length, prompts: out };
  }

  if (name === "get_skill") {
    const cat = String(args.category || "all").toLowerCase();
    const verifiedOnly = Boolean(args.verified_only);
    const data = await fetchDataset("skills.json");
    const out = [];
    for (const s of (data.items || [])) {
      if (verifiedOnly && !s.verified) continue;
      if (cat !== "all" && String(s.cat || "").toLowerCase() !== cat) continue;
      if (matchesQuery(s, args.query)) {
        out.push(s);
        if (out.length >= limit) break;
      }
    }
    return { count: out.length, skills: out };
  }

  if (name === "get_toolkit_or_fix") {
    const cat = String(args.category || "all").toLowerCase();
    const data = await fetchDataset("toolkit.json");
    const out = [];
    for (const t of (data.items || [])) {
      if (cat !== "all" && String(t.cat || "").toLowerCase() !== cat) continue;
      if (matchesQuery(t, args.query)) {
        out.push(t);
        if (out.length >= limit) break;
      }
    }
    return { count: out.length, items: out };
  }

  throw new Error(`Unknown tool: ${name}`);
}

export default async function handler(req, res) {
  res.setHeader("Access-Control-Allow-Origin", "*");
  res.setHeader("Access-Control-Allow-Methods", "GET, POST, OPTIONS");
  res.setHeader("Access-Control-Allow-Headers", "Content-Type");

  if (req.method === "OPTIONS") {
    return res.status(204).end();
  }

  if (req.method === "GET") {
    return res.status(200).json({
      name: "Aura 3D Asset Vault MCP Server",
      version: "5.3.0",
      protocol: "JSON-RPC 2.0 (MCP 2024-11-05)",
      endpoint: `${BASE_URL}/api/mcp`,
      tools: TOOLS.map(t => t.name)
    });
  }

  if (req.method !== "POST") {
    return res.status(405).json({ error: "Method not allowed" });
  }

  const body = typeof req.body === "string" ? JSON.parse(req.body || "{}") : (req.body || {});
  const { id = null, method, params = {} } = body;

  try {
    if (method === "initialize") {
      return res.status(200).json({
        jsonrpc: "2.0",
        id,
        result: {
          protocolVersion: "2024-11-05",
          serverInfo: { name: "aura-3d-asset-vault", version: "5.3.0" },
          capabilities: { tools: {} }
        }
      });
    }
    if (method === "tools/list") {
      return res.status(200).json({
        jsonrpc: "2.0",
        id,
        result: { tools: TOOLS }
      });
    }
    if (method === "tools/call") {
      const result = await runTool(params.name, params.arguments || {});
      return res.status(200).json({
        jsonrpc: "2.0",
        id,
        result: { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] }
      });
    }
    return res.status(200).json({
      jsonrpc: "2.0",
      id,
      error: { code: -32601, message: `Method not found: ${method}` }
    });
  } catch (err) {
    return res.status(200).json({
      jsonrpc: "2.0",
      id,
      error: { code: -32000, message: String(err && err.message ? err.message : err) }
    });
  }
}

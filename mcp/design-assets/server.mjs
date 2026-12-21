#!/usr/bin/env node
/**
 * Zero-dependency MCP stdio server for:
 *  - 3dicons (120 CC0 icons from realvjy/3dicons via official CDN)
 *  - Open Peeps (hand-drawn SVG characters via DiceBear v9 Open Peeps API)
 *  - Live shadcn-compatible UI registries (Aceternity UI, Motion Primitives, Magic UI)
 */

import { readFileSync, realpathSync, writeFileSync } from "node:fs";
import { basename, dirname, extname, isAbsolute, relative, resolve, sep } from "node:path";
import { fileURLToPath } from "node:url";
import { startStdioMcpServer } from "../agent-bridge/common.mjs";

const HERE = dirname(fileURLToPath(import.meta.url));
const CATALOG_3D_PATH = resolve(HERE, "catalog-3dicons.json");
const CATALOG_3D = JSON.parse(readFileSync(CATALOG_3D_PATH, "utf8"));

const ANGLES_3D = ["dynamic", "iso", "front"];
const STYLES_3D = ["color", "clay", "gradient", "premium"];
const CDN_3D = "https://3dicons.sgp1.cdn.digitaloceanspaces.com/v1";

const REGISTRIES = {
  aceternity: {
    name: "Aceternity UI",
    indexUrl: "https://ui.aceternity.com/registry/registry.json",
    itemUrl: (name) => `https://ui.aceternity.com/registry/${encodeURIComponent(name)}.json`,
    installCmd: (name) => `npx shadcn@latest add @aceternity/${name}`
  },
  "motion-primitives": {
    name: "Motion Primitives",
    indexUrl: "https://motion-primitives.com/c/registry.json",
    itemUrl: (name) => `https://motion-primitives.com/c/${encodeURIComponent(name)}.json`,
    installCmd: (name) => `npx shadcn@latest add @motion-primitives/${name}`
  },
  magicui: {
    name: "Magic UI",
    indexUrl: "https://magicui.design/r/registry.json",
    itemUrl: (name) => `https://magicui.design/r/${encodeURIComponent(name)}.json`,
    installCmd: (name) => `npx shadcn@latest add @magicui/${name}`
  }
};

const OPEN_PEEPS_OPTIONS = {
  apiBase: "https://api.dicebear.com/9.x/open-peeps/svg",
  npmPackages: ["@dicebear/core", "@dicebear/open-peeps"],
  params: {
    seed: "Deterministic string seed (e.g. 'kathi-nail-artist')",
    face: [
      "angryWithFang", "awe", "blank", "calm", "cheeky", "concerned",
      "concernedFear", "contempt", "cute", "cyclops", "driven", "eatingHappy",
      "explaining", "eyesClosed", "fear", "hectic", "lovingGrin1", "lovingGrin2",
      "monster", "old", "rage", "serious", "smile", "smileBig", "smileLOL",
      "smileTeethGap", "solemn", "suspicious", "tired", "veryAngry"
    ],
    head: [
      "afro", "bangs", "bangs2", "bantuKnots", "bear", "bun", "bun2", "buns",
      "cornrows", "cornrows2", "dreads1", "dreads2", "flatTop", "flatTopLong",
      "grayBun", "grayMedium", "grayShort", "hatBeanie", "hatHip", "hijab",
      "long", "longAfro", "longBangs", "longCurly", "medium1", "medium2",
      "medium3", "mediumBangs", "mediumBangs2", "mediumBangs3", "mediumStraight",
      "mohawk", "mohawk2", "noHair1", "noHair2", "noHair3", "pomp", "shaved1",
      "shaved2", "shaved3", "short1", "short2", "short3", "short4", "short5",
      "turban", "twists", "twists2"
    ],
    accessories: ["eyepatch", "glasses", "glasses2", "glasses3", "glasses4", "glasses5", "sunglasses", "sunglasses2"],
    skinColor: "Hex without # (e.g. 'f8d9ce', 'e5b887', 'd08b5b', 'ae5d29')",
    clothingColor: "Hex without # (e.g. 'f4a6b8', 'e29578', '8f5c73', '1f1f1f')",
    backgroundColor: "Hex without # or 'transparent' (e.g. 'fff5f7')",
    flip: "Boolean ('true' or 'false')",
    scale: "Number 50-150 (default 100)"
  }
};

const registryCache = new Map();

async function fetchPublic(url) {
  const res = await fetch(url, { signal: AbortSignal.timeout(12000), headers: { "User-Agent": "design-assets-mcp/1.1" } });
  if (!res.ok) throw new Error(`HTTP ${res.status} fetching ${url}`);
  return res;
}

async function getRegistryIndex(key) {
  const cached = registryCache.get(key);
  if (cached && Date.now() - cached.at < 15 * 60 * 1000) return cached.data;
  if (!Object.hasOwn(REGISTRIES, key)) throw new Error(`Unknown registry '${key}'`);
  const reg = REGISTRIES[key];
  const data = await (await fetchPublic(reg.indexUrl)).json();
  const items = Array.isArray(data) ? data : (data.items || []);
  registryCache.set(key, { at: Date.now(), data: items });
  return items;
}

function build3dUrl(slug, angle = "dynamic", style = "color") {
  const a = ANGLES_3D.includes(angle) ? angle : "dynamic";
  const s = STYLES_3D.includes(style) ? style : "color";
  return `${CDN_3D}/${a}/${s}/${slug}-${a}-${s}.png`;
}

function saveAsset(destination, extension, content) {
  const requested = resolve(destination);
  if (extname(requested).toLowerCase() !== extension) throw new Error(`Expected a ${extension} output path`);
  const parent = realpathSync(dirname(requested));
  const location = relative(realpathSync(process.cwd()), parent);
  if (location === ".." || location.startsWith(`..${sep}`) || isAbsolute(location)) {
    throw new Error("Choose an existing output folder inside the MCP workspace");
  }
  const target = resolve(parent, basename(requested));
  writeFileSync(target, content, { flag: "wx" });
  return target;
}

const TOOLS = [
  {
    name: "search_3dicons",
    description: "Search the 120 official 3dicons (3dicons.co / realvjy/3dicons) by keyword. Returns slugs and default dynamic-color CDN URLs.",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Search term (e.g. 'heart', 'brush', 'star', 'gift', 'calendar', 'phone'). Empty returns first N icons." },
        limit: { type: "integer", description: "Max results (default 25, max 120)." }
      }
    }
  },
  {
    name: "get_3dicon",
    description: "Get verified 3dicons.co CDN PNG URLs for a slug across angles (dynamic, iso, front) and styles (color, clay, gradient, premium). Optionally downloads the chosen PNG to save_to_path.",
    inputSchema: {
      type: "object",
      properties: {
        slug: { type: "string", description: "Icon slug from search_3dicons (e.g. 'brush', 'heart', 'star')." },
        angle: { type: "string", enum: ANGLES_3D, description: "Camera angle (default 'dynamic')." },
        style: { type: "string", enum: STYLES_3D, description: "Material style (default 'color')." },
        save_to_path: { type: "string", description: "Optional new PNG file in an existing workspace folder." }
      },
      required: ["slug"]
    }
  },
  {
    name: "openpeeps_options",
    description: "List supported customization options (face, head, accessories, colors) for Open Peeps hand-drawn SVG illustrations.",
    inputSchema: { type: "object", properties: {} }
  },
  {
    name: "openpeeps_generate",
    description: "Generate and fetch a customized Open Peeps hand-drawn SVG illustration via DiceBear v9 Open Peeps API. Optionally saves the SVG to save_to_path.",
    inputSchema: {
      type: "object",
      properties: {
        seed: { type: "string", description: "Deterministic seed string (e.g. 'kathi-welcome')." },
        face: { type: "string", description: "Optional expression (e.g. 'smile', 'lovingGrin1', 'calm', 'cute')." },
        head: { type: "string", description: "Optional hairstyle (e.g. 'long', 'longCurly', 'bun', 'mediumBangs')." },
        accessories: { type: "string", description: "Optional eyewear (e.g. 'glasses', 'sunglasses')." },
        skinColor: { type: "string", description: "Optional hex color without # (e.g. 'f8d9ce')." },
        clothingColor: { type: "string", description: "Optional hex color without # (e.g. 'f4a6b8')." },
        backgroundColor: { type: "string", description: "Optional hex color without # or 'transparent'." },
        flip: { type: "boolean", description: "Mirror horizontally." },
        scale: { type: "integer", description: "Scale percentage 50-150." },
        save_to_path: { type: "string", description: "Optional new SVG file in an existing workspace folder." },
        return_svg: { type: "boolean", description: "Include raw SVG markup in response (default true unless save_to_path is provided)." }
      },
      required: ["seed"]
    }
  },
  {
    name: "search_ui_registry",
    description: "Search live official shadcn-compatible component registries for Aceternity UI (325+ items), Motion Primitives (33 items), and Magic UI (258+ items).",
    inputSchema: {
      type: "object",
      properties: {
        query: { type: "string", description: "Component search keyword (e.g. 'marquee', 'carousel', 'text', 'card', 'spotlight', 'dock')." },
        registry: { type: "string", enum: ["all", "aceternity", "motion-primitives", "magicui"], description: "Registry to search (default 'all')." },
        limit: { type: "integer", description: "Max results per registry (default 20, max 100)." }
      }
    }
  },
  {
    name: "get_ui_registry_component",
    description: "Fetch the full live registry JSON (dependencies, files, source code, and shadcn install command) for a component from Aceternity UI, Motion Primitives, or Magic UI.",
    inputSchema: {
      type: "object",
      properties: {
        registry: { type: "string", enum: ["aceternity", "motion-primitives", "magicui"], description: "Target registry." },
        name: { type: "string", description: "Exact component name from search_ui_registry." }
      },
      required: ["registry", "name"]
    }
  }
];

async function handleTool(name, args = {}) {
  if (name === "search_3dicons") {
    const q = String(args.query || "").trim().toLowerCase();
    const limit = Math.min(Math.max(Number(args.limit || 25), 1), 120);
    const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
    const matches = CATALOG_3D.filter((item) => {
      if (!tokens.length) return true;
      const hay = `${item.slug} ${item.title}`.toLowerCase();
      return tokens.every((t) => hay.includes(t));
    }).slice(0, limit);
    return {
      total_catalog: CATALOG_3D.length,
      count: matches.length,
      results: matches.map((m) => ({
        slug: m.slug,
        title: m.title,
        default_url: build3dUrl(m.slug, "dynamic", "color")
      }))
    };
  }

  if (name === "get_3dicon") {
    const slug = String(args.slug || "").trim().toLowerCase();
    const item = CATALOG_3D.find((x) => x.slug === slug);
    if (!item) {
      const suggestions = CATALOG_3D.filter((x) => x.slug.includes(slug) || slug.includes(x.slug)).slice(0, 8).map((x) => x.slug);
      throw new Error(`Unknown 3dicons slug '${slug}'. Suggestions: ${suggestions.join(", ") || "call search_3dicons"}`);
    }
    const angle = ANGLES_3D.includes(args.angle) ? args.angle : "dynamic";
    const style = STYLES_3D.includes(args.style) ? args.style : "color";
    const selectedUrl = build3dUrl(slug, angle, style);
    const variants = {};
    for (const a of ANGLES_3D) {
      variants[a] = {};
      for (const s of STYLES_3D) variants[a][s] = build3dUrl(slug, a, s);
    }
    const out = { slug, title: item.title, angle, style, selected_url: selectedUrl, variants };
    if (args.save_to_path) {
      const res = await fetchPublic(selectedUrl);
      if (!res.headers.get("content-type")?.startsWith("image/png")) throw new Error("Expected PNG from 3dicons");
      const buf = Buffer.from(await res.arrayBuffer());
      out.saved_to = saveAsset(args.save_to_path, ".png", buf);
      out.bytes = buf.length;
    }
    return out;
  }

  if (name === "openpeeps_options") {
    return OPEN_PEEPS_OPTIONS;
  }

  if (name === "openpeeps_generate") {
    const params = new URLSearchParams();
    params.set("seed", String(args.seed || "default"));
    if (args.face) params.set("face", String(args.face));
    if (args.head) params.set("head", String(args.head));
    if (args.accessories) {
      params.set("accessories", String(args.accessories));
      params.set("accessoriesProbability", "100");
    }
    if (args.skinColor) params.set("skinColor", String(args.skinColor).replace(/^#/, ""));
    if (args.clothingColor) params.set("clothingColor", String(args.clothingColor).replace(/^#/, ""));
    if (args.backgroundColor && args.backgroundColor !== "transparent") {
      params.set("backgroundColor", String(args.backgroundColor).replace(/^#/, ""));
    }
    if (typeof args.flip === "boolean") params.set("flip", String(args.flip));
    if (args.scale) params.set("scale", String(args.scale));

    const url = `${OPEN_PEEPS_OPTIONS.apiBase}?${params.toString()}`;
    const res = await fetchPublic(url);
    if (!res.headers.get("content-type")?.startsWith("image/svg+xml")) throw new Error("Expected SVG from DiceBear");
    const svg = await res.text();
    const out = { url, bytes: Buffer.byteLength(svg, "utf8") };
    if (args.save_to_path) {
      out.saved_to = saveAsset(args.save_to_path, ".svg", svg);
    }
    const includeSvg = args.return_svg !== undefined ? Boolean(args.return_svg) : !args.save_to_path;
    if (includeSvg) out.svg = svg;
    return out;
  }

  if (name === "search_ui_registry") {
    const target = args.registry || "all";
    const keys = target === "all" ? Object.keys(REGISTRIES) : [target];
    const q = String(args.query || "").trim().toLowerCase();
    const tokens = q ? q.split(/\s+/).filter(Boolean) : [];
    const limit = Math.min(Math.max(Number(args.limit || 20), 1), 100);
    const matches = await Promise.allSettled(keys.map(async (k) => {
      const items = (await getRegistryIndex(k)).filter((item) => /^[a-z0-9][a-z0-9-]*$/i.test(item.name));
      const filtered = items.filter((item) => {
        if (!tokens.length) return true;
        const hay = `${item.name || ""} ${item.title || ""} ${item.description || ""} ${(item.categories || []).join(" ")}`.toLowerCase();
        return tokens.every((t) => hay.includes(t));
      }).slice(0, limit);
      return {
        total: items.length,
        matched: filtered.length,
        items: filtered.map((item) => ({
          name: item.name,
          title: item.title || item.name,
          type: item.type,
          description: item.description || "",
          install: REGISTRIES[k].installCmd(item.name)
        }))
      };
    }));
    if (matches.every((item) => item.status === "rejected")) throw matches[0].reason;
    return Object.fromEntries(keys.map((key, index) => {
      const match = matches[index];
      return [key, match.status === "fulfilled" ? match.value : { error: match.reason.message }];
    }));
  }

  if (name === "get_ui_registry_component") {
    if (!Object.hasOwn(REGISTRIES, args.registry)) throw new Error(`Unknown registry '${args.registry}'`);
    const reg = REGISTRIES[args.registry];
    const itemName = String(args.name || "").trim();
    if (!/^[a-z0-9][a-z0-9-]*$/i.test(itemName)) throw new Error("Use an item name from the registry search");
    const url = reg.itemUrl(itemName);
    const data = await (await fetchPublic(url)).json();
    return {
      registry: args.registry,
      registry_url: url,
      install_command: reg.installCmd(itemName),
      component: data
    };
  }

  throw new Error(`Unknown tool: ${name}`);
}

startStdioMcpServer({
  name: "design-assets",
  version: "1.1.0",
  instructions: "Search 3dicons, generate Open Peeps SVGs, and discover UI components in public shadcn registries.",
  tools: TOOLS,
  onCall: handleTool
});

#!/usr/bin/env node
/**
 * MCP Server: gemini-bridge
 * Allows Codex to delegate tasks to the local authenticated Antigravity (Gemini / Claude) CLI
 * with explicit model, reasoning effort, execution mode, quota inspection, and session resume.
 */

import {
  assertDepthAllowed,
  resolveAgyExe,
  runProcess,
  startStdioMcpServer
} from "./common.mjs";

const EFFORTS = ["low", "medium", "high", "xhigh", "max"];
const MODES = ["plan", "accept-edits"];

function parseAgyJson(stdout) {
  const trimmed = stdout.trim();
  if (!trimmed) return { response: "" };
  try {
    return JSON.parse(trimmed);
  } catch {
    const lines = trimmed.split(/\r?\n/).reverse();
    for (const line of lines) {
      if (line.trim().startsWith("{")) {
        try {
          return JSON.parse(line.trim());
        } catch {}
      }
    }
    return { response: trimmed };
  }
}

const TOOLS = [
  {
    name: "gemini_models",
    description: "List available Antigravity models (Gemini Neon/Carbon/Helium/Hydrogen, Orchestrator, Claude Sonnet/Opus) and recommended effort routing.",
    annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false },
    inputSchema: { type: "object", properties: {} }
  },
  {
    name: "gemini_usage",
    description: "Check real-time remaining 5-hour and weekly quota percentages for Antigravity Gemini and Claude/GPT pools before delegating heavy tasks.",
    annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false },
    inputSchema: { type: "object", properties: {} }
  },
  {
    name: "gemini_delegate",
    description: "Delegate a task to the local authenticated Antigravity CLI (Gemini or Claude models) with selectable model, effort, execution mode, and workspace directory. Returns conversation_id (for gemini_resume), response, and usage.",
    inputSchema: {
      type: "object",
      properties: {
        prompt: { type: "string", description: "Clear self-contained task prompt for Antigravity/Gemini." },
        model: { type: "string", description: "Model ID from gemini_models. When omitted, Antigravity selects its default." },
        effort: { type: "string", enum: EFFORTS, description: "Optional reasoning effort override ('low', 'medium', 'high', 'xhigh', 'max')." },
        mode: { type: "string", enum: MODES, description: "Execution mode: 'plan' (analysis, default) or 'accept-edits' (file edits). Terminal sandboxing applies to both." },
        cwd: { type: "string", description: "Absolute working directory for Antigravity." },
        add_dirs: { type: "array", items: { type: "string" }, description: "Optional extra directories to expose to the session." },
        timeout_seconds: { type: "integer", description: "Max execution seconds (default 240, max 900)." }
      },
      required: ["prompt"]
    }
  },
  {
    name: "gemini_resume",
    description: "Continue an existing Antigravity conversation by conversation_id (returned from gemini_delegate).",
    inputSchema: {
      type: "object",
      properties: {
        conversation_id: { type: "string", description: "Conversation ID returned by gemini_delegate." },
        prompt: { type: "string", description: "Follow-up instruction." },
        model: { type: "string", description: "Optional model override." },
        effort: { type: "string", enum: EFFORTS, description: "Optional reasoning effort override." },
        mode: { type: "string", enum: MODES, description: "Execution mode (default 'plan')." },
        cwd: { type: "string", description: "Working directory." },
        timeout_seconds: { type: "integer", description: "Max execution seconds (default 240, max 900)." }
      },
      required: ["conversation_id", "prompt"]
    }
  }
];

async function handleCall(name, args) {
  const agyExe = resolveAgyExe();

  if (name === "gemini_models") {
    const res = await runProcess(agyExe, ["models"], { timeoutMs: 30000 });
    if (res.code !== 0) throw new Error(`Antigravity models failed (exit ${res.code})`);
    const models = res.stdout
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.includes("\t"))
      .map((l) => {
        const [id, label] = l.split("\t");
        return { id: id.trim(), label: (label || "").trim() };
      });
    return { models };
  }

  if (name === "gemini_usage") {
    const res = await runProcess(agyExe, ["usage"], { timeoutMs: 30000 });
    if (res.code !== 0) throw new Error(`Antigravity usage failed (exit ${res.code})`);
    const quotas = res.stdout
      .split(/\r?\n/)
      .map((l) => l.trim())
      .filter((l) => l.includes("\t"))
      .map((l) => {
        const [pool, windowName, remaining, resetsAt] = l.split("\t");
        return {
          pool: (pool || "").trim(),
          window: (windowName || "").trim(),
          remaining: (remaining || "").trim(),
          resets_at: (resetsAt || "").trim() || undefined
        };
      });
    return { quotas, raw: quotas.length ? undefined : res.stdout.trim() };
  }

  if (name === "gemini_delegate" || name === "gemini_resume") {
    assertDepthAllowed("gemini");
    if (typeof args.prompt !== "string" || !args.prompt.trim()) throw new Error("A prompt is required");
    const mode = args.mode ?? "plan";
    if (!MODES.includes(mode)) throw new Error("Choose plan or accept-edits");
    const timeoutSec = Math.min(Math.max(Number(args.timeout_seconds || 240), 15), 900);
    const cliArgs = ["--output-format", "json", "--sandbox", "--mode", mode, "--print-timeout", `${timeoutSec}s`];

    if (name === "gemini_resume") {
      if (typeof args.conversation_id !== "string" || !args.conversation_id.trim()) throw new Error("A conversation ID is required");
      cliArgs.push(`--conversation=${args.conversation_id}`);
    }
    const model = args.model;
    if (model) cliArgs.push(`--model=${model}`);
    if (args.effort && EFFORTS.includes(args.effort)) {
      cliArgs.push("--effort", args.effort);
    }
    if (Array.isArray(args.add_dirs)) {
      for (const d of args.add_dirs) {
        if (d) cliArgs.push(`--add-dir=${d}`);
      }
    }
    cliArgs.push(`--print=${args.prompt}`);

    const res = await runProcess(agyExe, cliArgs, {
      cwd: args.cwd,
      timeoutMs: (timeoutSec + 30) * 1000
    });
    const parsed = parseAgyJson(res.stdout);
    if (res.code !== 0 && !parsed.response) {
      throw new Error(`Antigravity request failed (exit ${res.code}); check CLI login, model, and workspace`);
    }
    return {
      exit_code: res.code,
      model: model || "session-default",
      effort: args.effort || "model-default",
      mode,
      ...parsed
    };
  }

  throw new Error(`Unknown tool: ${name}`);
}

startStdioMcpServer({
  name: "gemini-bridge",
  version: "1.0.0",
  instructions: "Bridge from Codex to local authenticated Antigravity CLI (Gemini & Claude models) with model/effort routing, live quota checks, and conversation resume.",
  tools: TOOLS,
  onCall: handleCall
});

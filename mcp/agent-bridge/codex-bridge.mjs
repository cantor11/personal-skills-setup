#!/usr/bin/env node
/**
 * MCP Server: codex-bridge
 * Allows Antigravity / Gemini to delegate tasks to the local authenticated Codex CLI
 * with explicit model, reasoning effort, sandbox mode, and session continuity.
 */

import { existsSync, readFileSync } from "node:fs";
import { join } from "node:path";
import { homedir } from "node:os";
import {
  assertDepthAllowed,
  resolveCodexExe,
  runProcess,
  startStdioMcpServer
} from "./common.mjs";

const EFFORTS = ["low", "medium", "high", "xhigh", "max"];
const SANDBOXES = ["read-only", "workspace-write"];

function parseCodexJsonl(stdout) {
  let threadId = null;
  const messages = [];
  const warnings = [];
  let usage = null;

  for (const rawLine of stdout.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || !line.startsWith("{")) continue;
    let ev;
    try {
      ev = JSON.parse(line);
    } catch {
      continue;
    }
    if (ev.type === "thread.started" && ev.thread_id) {
      threadId = ev.thread_id;
    } else if (ev.type === "item.completed" && ev.item) {
      if (ev.item.type === "agent_message" && typeof ev.item.text === "string") {
        messages.push(ev.item.text);
      } else if (ev.item.type === "error" && ev.item.message) {
        warnings.push(ev.item.message);
      }
    } else if (ev.type === "turn.completed" && ev.usage) {
      usage = ev.usage;
    }
  }

  return {
    thread_id: threadId,
    response: messages.join("\n\n").trim(),
    usage,
    warnings: warnings.length ? warnings : undefined
  };
}

const TOOLS = [
  {
    name: "codex_models",
    description: "List available local Codex models, default reasoning levels, supported effort tiers, and resolved CLI path.",
    annotations: { readOnlyHint: true, idempotentHint: true, openWorldHint: false },
    inputSchema: { type: "object", properties: {} }
  },
  {
    name: "codex_delegate",
    description: "Delegate a task to the local authenticated Codex CLI with selectable model, reasoning effort, sandbox, and workspace directory. Returns response, thread_id (for codex_resume), and token usage.",
    inputSchema: {
      type: "object",
      properties: {
        prompt: { type: "string", description: "Clear self-contained task prompt for Codex." },
        model: { type: "string", description: "Codex model ID. When omitted, Codex uses its configured model." },
        effort: { type: "string", enum: EFFORTS, description: "Reasoning effort tier (default: 'medium'). Use 'low' for scaffolding/simple edits, 'medium' for standard coding, 'high'/'xhigh' for complex debugging or architecture." },
        sandbox: { type: "string", enum: SANDBOXES, description: "Sandbox policy: 'read-only' (analysis/review, default) or 'workspace-write' (file edits/builds)." },
        cwd: { type: "string", description: "Absolute working directory for Codex (defaults to current workspace)." },
        images: { type: "array", items: { type: "string" }, description: "Optional image file paths to attach to the prompt." },
        ephemeral: { type: "boolean", description: "If true, do not persist thread state (cannot be resumed). Default: false." },
        timeout_seconds: { type: "integer", description: "Max execution seconds (default 240, max 900)." }
      },
      required: ["prompt"]
    }
  },
  {
    name: "codex_resume",
    description: "Continue an existing Codex thread by thread_id (returned from codex_delegate) to preserve context without re-sending files.",
    inputSchema: {
      type: "object",
      properties: {
        thread_id: { type: "string", description: "Thread ID returned by a previous codex_delegate call." },
        prompt: { type: "string", description: "Follow-up instruction for Codex." },
        model: { type: "string", description: "Optional model override for this turn." },
        effort: { type: "string", enum: EFFORTS, description: "Optional reasoning effort override for this turn." },
        cwd: { type: "string", description: "Working directory." },
        timeout_seconds: { type: "integer", description: "Max execution seconds (default 240, max 900)." }
      },
      required: ["thread_id", "prompt"]
    }
  },
  {
    name: "codex_review",
    description: "Run an independent non-interactive Codex code review against uncommitted changes, a base branch, or a specific commit.",
    inputSchema: {
      type: "object",
      properties: {
        cwd: { type: "string", description: "Git repository path to review." },
        uncommitted: { type: "boolean", description: "Review staged, unstaged, and untracked changes (default true if base/commit omitted)." },
        base: { type: "string", description: "Base branch to diff against (e.g. 'main')." },
        commit: { type: "string", description: "Specific commit SHA to review." },
        prompt: { type: "string", description: "Optional custom review focus instructions." },
        model: { type: "string", description: "Optional Codex model ID." },
        effort: { type: "string", enum: EFFORTS, description: "Reasoning effort (default: 'medium')." },
        timeout_seconds: { type: "integer", description: "Max execution seconds (default 240, max 900)." }
      }
    }
  }
];

async function handleCall(name, args) {
  const codexExe = resolveCodexExe();

  if (name === "codex_models") {
    const cachePath = join(process.env.CODEX_HOME || join(homedir(), ".codex"), "models_cache.json");
    let models = [];
    if (existsSync(cachePath)) {
      const parsed = JSON.parse(readFileSync(cachePath, "utf8"));
      models = (parsed.models || []).map((m) => ({
        slug: m.slug,
        display_name: m.display_name,
        default_reasoning_level: m.default_reasoning_level,
        supported_efforts: (m.supported_reasoning_levels || []).map((r) => r.effort)
      }));
    }
    return { models };
  }

  if (name === "codex_delegate") {
    assertDepthAllowed("codex");
    if (typeof args.prompt !== "string" || !args.prompt.trim()) throw new Error("A prompt is required");
    const model = args.model;
    const effort = EFFORTS.includes(args.effort) ? args.effort : "medium";
    const sandbox = SANDBOXES.includes(args.sandbox) ? args.sandbox : "read-only";
    const timeoutMs = Math.min(Math.max(Number(args.timeout_seconds || 240), 15), 900) * 1000;

    const cliArgs = [
      "-a", "never",
      "exec",
      "--json",
      "--skip-git-repo-check",
      "-c", `model_reasoning_effort="${effort}"`,
      "-s", sandbox
    ];
    if (model) cliArgs.push(`--model=${model}`);
    if (args.ephemeral) cliArgs.push("--ephemeral");
    if (args.cwd) cliArgs.push("-C", args.cwd);
    if (Array.isArray(args.images)) {
      for (const img of args.images) {
        if (img) cliArgs.push("-i", String(img));
      }
    }
    cliArgs.push("-");

    const res = await runProcess(codexExe, cliArgs, {
      cwd: args.cwd,
      input: String(args.prompt),
      timeoutMs
    });
    const parsed = parseCodexJsonl(res.stdout);
    if (res.code !== 0 && !parsed.response) {
      throw new Error(`Codex request failed (exit ${res.code}); check CLI login, model, and workspace`);
    }
    return {
      exit_code: res.code,
      model: model || "cli-default",
      effort,
      sandbox,
      ...parsed
    };
  }

  if (name === "codex_resume") {
    assertDepthAllowed("codex");
    if (typeof args.prompt !== "string" || !args.prompt.trim()) throw new Error("A prompt is required");
    if (typeof args.thread_id !== "string" || !/^[a-z0-9][a-z0-9-]*$/i.test(args.thread_id)) throw new Error("Use a Codex thread ID returned by delegation");
    const timeoutMs = Math.min(Math.max(Number(args.timeout_seconds || 240), 15), 900) * 1000;
    const cliArgs = ["-a", "never", "exec", "-s", "read-only", "resume", "--json", "--skip-git-repo-check"];
    if (args.model) cliArgs.push(`--model=${args.model}`);
    if (args.effort && EFFORTS.includes(args.effort)) {
      cliArgs.push("-c", `model_reasoning_effort="${args.effort}"`);
    }
    cliArgs.push(String(args.thread_id), "-");

    const res = await runProcess(codexExe, cliArgs, {
      cwd: args.cwd,
      input: String(args.prompt),
      timeoutMs
    });
    const parsed = parseCodexJsonl(res.stdout);
    if (res.code !== 0 && !parsed.response) {
      throw new Error(`Codex resume failed (exit ${res.code}); check CLI login and thread ID`);
    }
    return {
      exit_code: res.code,
      ...parsed
    };
  }

  if (name === "codex_review") {
    assertDepthAllowed("codex");
    const model = args.model;
    const effort = EFFORTS.includes(args.effort) ? args.effort : "medium";
    const timeoutMs = Math.min(Math.max(Number(args.timeout_seconds || 240), 15), 900) * 1000;

    const cliArgs = [
      "-a", "never", "exec", "-s", "read-only", "review",
      "--json",
      "-c", `model_reasoning_effort="${effort}"`
    ];
    if (model) cliArgs.push(`--model=${model}`);
    if (args.commit) {
      cliArgs.push(`--commit=${args.commit}`);
    } else if (args.base) {
      cliArgs.push(`--base=${args.base}`);
    } else if (args.uncommitted !== false) {
      cliArgs.push("--uncommitted");
    }
    if (args.prompt) cliArgs.push("-");

    const res = await runProcess(codexExe, cliArgs, {
      cwd: args.cwd,
      input: args.prompt ? String(args.prompt) : "",
      timeoutMs
    });
    const parsed = parseCodexJsonl(res.stdout);
    if (res.code !== 0 && !parsed.response) {
      throw new Error(`Codex review failed (exit ${res.code}); check CLI login and Git review target`);
    }
    return {
      exit_code: res.code,
      model,
      effort,
      ...parsed
    };
  }

  throw new Error(`Unknown tool: ${name}`);
}

startStdioMcpServer({
  name: "codex-bridge",
  version: "1.0.0",
  instructions: "Bridge from Antigravity/Gemini to local authenticated Codex CLI with model & effort routing, session resume, and code review.",
  tools: TOOLS,
  onCall: handleCall
});

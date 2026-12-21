import { spawn } from "node:child_process";
import { existsSync, readdirSync, statSync } from "node:fs";
import { join, resolve } from "node:path";
import { homedir } from "node:os";
import { createInterface } from "node:readline";

const configuredDepth = Number(process.env.AGENT_BRIDGE_MAX_DEPTH || 2);
const MAX_DEPTH = Number.isInteger(configuredDepth) && configuredDepth >= 1 && configuredDepth <= 4 ? configuredDepth : 2;
const depth = Number(process.env.AGENT_BRIDGE_DEPTH || 0);
const CURRENT_DEPTH = Number.isInteger(depth) && depth >= 0 ? depth : MAX_DEPTH;

export function assertDepthAllowed(targetName) {
  if (CURRENT_DEPTH >= MAX_DEPTH) {
    throw new Error(
      `Delegation depth limit reached (depth=${CURRENT_DEPTH}, max=${MAX_DEPTH}) while attempting to call ${targetName}. Complete the task locally to prevent recursive loops.`
    );
  }
}

export function childEnv(extra = {}) {
  return {
    ...process.env,
    AGENT_BRIDGE_DEPTH: String(CURRENT_DEPTH + 1),
    AGENT_BRIDGE_MAX_DEPTH: String(MAX_DEPTH),
    ...extra
  };
}

export function resolveCodexExe() {
  if (process.env.CODEX_CLI_PATH && existsSync(process.env.CODEX_CLI_PATH)) {
    return process.env.CODEX_CLI_PATH;
  }
  if (process.platform !== "win32") return "codex";
  const localAppData = process.env.LOCALAPPDATA || join(homedir(), "AppData", "Local");
  const binRoot = join(localAppData, "OpenAI", "Codex", "bin");
  if (existsSync(binRoot)) {
    const candidates = readdirSync(binRoot)
      .map((entry) => join(binRoot, entry, "codex.exe"))
      .filter((p) => existsSync(p))
      .sort((a, b) => statSync(b).mtimeMs - statSync(a).mtimeMs);
    if (candidates.length > 0) return candidates[0];
  }
  return "codex";
}

export function resolveAgyExe() {
  if (process.env.AGY_CLI_PATH && existsSync(process.env.AGY_CLI_PATH)) {
    return process.env.AGY_CLI_PATH;
  }
  const home = process.env.USERPROFILE || homedir();
  const executable = process.platform === "win32" ? "agy.exe" : "agy";
  const candidates = [
    join(home, ".gemini", "bin", executable),
    join(home, ".gemini", "antigravity", "bin", executable)
  ];
  for (const p of candidates) {
    if (existsSync(p)) return p;
  }
  return "agy";
}

export function runProcess(exe, args, { cwd, input = "", timeoutMs = 300000, env } = {}) {
  return new Promise((resolvePromise, rejectPromise) => {
    const child = spawn(exe, args, {
      cwd: cwd ? resolve(cwd) : process.cwd(),
      env: env || childEnv(),
      stdio: ["pipe", "pipe", "pipe"],
      windowsHide: true
    });

    let stdout = "";
    let stderr = "";
    let settled = false;

    const timer = setTimeout(() => {
      if (!settled) {
        settled = true;
        try { child.kill("SIGKILL"); } catch {}
        rejectPromise(new Error(`Process timed out after ${Math.round(timeoutMs / 1000)}s: ${exe}`));
      }
    }, timeoutMs);

    child.stdout.setEncoding("utf8");
    child.stderr.setEncoding("utf8");
    child.stdout.on("data", (d) => { stdout += d; });
    child.stderr.on("data", (d) => { stderr += d; });

    child.on("error", (err) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        rejectPromise(err);
      }
    });

    child.on("close", (code) => {
      if (!settled) {
        settled = true;
        clearTimeout(timer);
        resolvePromise({ code: code ?? -1, stdout, stderr });
      }
    });

    child.stdin.on("error", () => {});
    if (input) {
      child.stdin.write(input, "utf8");
    }
    child.stdin.end();
  });
}

export function startStdioMcpServer({ name, version, instructions, tools, onCall }) {
  function send(msg) {
    process.stdout.write(JSON.stringify(msg) + "\n");
  }

  const input = createInterface({ input: process.stdin, crlfDelay: Infinity });
  input.on("line", async (line) => {
      let req;
      try { req = JSON.parse(line); } catch { return; }
      if (!req || typeof req !== "object") return;
      const { id, method, params } = req;
      try {
        if (method === "initialize") {
          send({
            jsonrpc: "2.0",
            id,
            result: {
              protocolVersion: params?.protocolVersion || "2024-11-05",
              capabilities: { tools: {} },
              serverInfo: { name, version },
              instructions
            }
          });
        } else if (method === "notifications/initialized") {
          // notification
        } else if (method === "ping") {
          send({ jsonrpc: "2.0", id, result: {} });
        } else if (method === "tools/list") {
          send({ jsonrpc: "2.0", id, result: { tools } });
        } else if (method === "tools/call") {
          const result = await onCall(params?.name, params?.arguments || {});
          send({
            jsonrpc: "2.0",
            id,
            result: { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] }
          });
        } else if (id !== undefined) {
          send({ jsonrpc: "2.0", id, error: { code: -32601, message: `Method not found: ${method}` } });
        }
      } catch (err) {
        if (id !== undefined) {
          send({
            jsonrpc: "2.0",
            id,
            result: {
              content: [{ type: "text", text: JSON.stringify({ error: err.message || String(err) }) }],
              isError: true
            }
          });
        }
      }
  });
}

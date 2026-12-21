#!/usr/bin/env python3
"""Install the shared stdio MCP servers and register the selected clients."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tomllib

from configure_obsidian import original_bytes
from setup import PROJECT, atomic_write, file_present, profile_lock, redirected


ENTRYPOINTS = {
    "gemini-bridge": "agent-bridge/gemini-bridge.mjs",
    "codex-bridge": "agent-bridge/codex-bridge.mjs",
    "design-assets": "design-assets/server.mjs",
}
FILES = (*ENTRYPOINTS.values(), "agent-bridge/common.mjs", "design-assets/catalog-3dicons.json")
CLIENTS = {
    "codex": ("gemini-bridge", "design-assets"),
    "antigravity": ("codex-bridge", "design-assets"),
    "gemini": ("codex-bridge", "design-assets"),
    "claude": tuple(ENTRYPOINTS),
    "opencode": tuple(ENTRYPOINTS),
}
FRONTEND_PACKAGES = {
    "shadcn": ("shadcn", "shadcn@4.24.1", "mcp"),
    "magicui": ("@magicuidesign/mcp", "@magicuidesign/mcp@2.1.2"),
    "undraw": ("@saastemly/undraw-mcp", "@saastemly/undraw-mcp@1.0.0"),
}
MOTION = "https://mcp.motion.dev"


def frontend_entries(node, previous):
    if os.name == "nt":
        npx = Path(node).parent / "node_modules" / "npm" / "bin" / "npx-cli.js"
        if not npx.is_file():
            raise ValueError("Install Node.js with npm to enable the frontend MCPs on Windows")
        command = node
        prefix = [str(npx), "-y"]
    else:
        command = shutil.which("npx")
        if not command:
            raise ValueError("Install npm and expose npx on PATH to enable the frontend MCPs")
        prefix = ["-y"]
    motion = previous.get("motion", {})
    entries = {"motion": motion if (motion.get("url") or motion.get("serverUrl")) == MOTION else {"url": MOTION}}
    for name, (package, version, *suffix) in FRONTEND_PACKAGES.items():
        current = previous.get(name, {})
        args = current.get("args", [])
        matches = [arg for arg in args if arg == package or arg.startswith(package + "@")]
        if matches and all(arg in args for arg in suffix):
            entries[name] = current
        else:
            entries[name] = {"command": command, "args": [*prefix, version, *suffix]}
    return entries


def managed_entry(entry, name, installed, legacy):
    if not isinstance(entry, dict):
        return False
    args = entry.get("args", entry.get("command", []))
    if not isinstance(args, list):
        return False
    relative = ENTRYPOINTS[name]
    locations = {(root / relative).resolve() for root in (installed, legacy)}
    return any(isinstance(arg, str) and Path(arg).is_absolute() and Path(arg).resolve() in locations for arg in args)


def replace_allowed(previous, name, desired, owned, config):
    if previous is not None and previous != desired and not owned(previous, name):
        raise ValueError(f"Custom {name} configuration kept in {config}; review it before migrating")


def json_entries(original, path, key, entries, owned):
    data = json.loads(original.decode("utf-8-sig")) if original else {}
    servers = data.setdefault(key, {})
    if all(servers.get(name) == value for name, value in entries.items()):
        return original
    for name, value in entries.items():
        replace_allowed(servers.get(name), name, value, owned, path)
        servers[name] = value
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def toml_entries(original, path, entries, owned):
    text = original.decode("utf-8-sig") if original else ""
    servers = tomllib.loads(text).get("mcp_servers", {})
    if all(servers.get(name) == value for name, value in entries.items()):
        return original
    for name, value in entries.items():
        previous = servers.get(name)
        if previous == value:
            continue
        replace_allowed(previous, name, value, owned, path)
        if previous is not None:
            section = rf"(?m)^\[mcp_servers\.{re.escape(name)}(?:\.[^\]\n]+)?\][^\n]*\n[\s\S]*?(?=^\[|\Z)"
            text, matches = re.subn(section, "", text)
            if not matches or name in tomllib.loads(text).get("mcp_servers", {}):
                raise ValueError(f"Review the nonstandard TOML entry for {name} in {path}")
        lines = "\n".join(f"{key} = {json.dumps(item, ensure_ascii=False)}" for key, item in value.items())
        text = (text.rstrip() + f"\n\n[mcp_servers.{name}]\n{lines}\n").lstrip("\n")
    assert all(tomllib.loads(text)["mcp_servers"][name] == value for name, value in entries.items())
    return text.encode()


def configuration(home, clients, node, installed, use_environment, frontend):
    def root(variable, default):
        return Path(os.environ.get(variable, default)).expanduser() if use_environment else default

    def owned(entry, name):
        return managed_entry(entry, name, installed, home / ".agents" / "mcp-servers")

    codex_file = root("CODEX_HOME", home / ".codex") / "config.toml"
    open_home = root("XDG_CONFIG_HOME", home / ".config") / "opencode"
    open_files = [path for path in (open_home / "opencode.json", open_home / "opencode.jsonc") if path.is_file()]
    plans = {}
    for client in clients:
        names = CLIENTS[client]
        commands = {name: {"command": node, "args": [str(installed / ENTRYPOINTS[name])]} for name in names}
        if client == "codex":
            commands["gemini-bridge"]["tool_timeout_sec"] = 945
            old = original_bytes(codex_file)
            if frontend:
                previous = tomllib.loads(old.decode("utf-8-sig")).get("mcp_servers", {}) if old else {}
                commands.update(frontend_entries(node, previous))
            plans[codex_file] = toml_entries(old, codex_file, commands, owned)
        elif client == "opencode":
            files = open_files or [open_home / "opencode.json"]
            commands = {name: {"type": "local", "command": [node, *value["args"]], "enabled": True}
                        for name, value in commands.items()}
            for path in files:
                old = original_bytes(path)
                existing = json.loads(old.decode("utf-8-sig")).get("mcp", {}) if old else {}
                entries = commands if path == files[-1] else {n: v for n, v in commands.items() if n in existing}
                if entries:
                    plans[path] = json_entries(old, path, "mcp", entries, owned)
        else:
            path = {
                "claude": home / ".claude.json",
                "antigravity": home / ".gemini" / "config" / "mcp_config.json",
                "gemini": home / ".gemini" / "settings.json",
            }[client]
            if client == "claude":
                commands = {name: {"type": "stdio", **value} for name, value in commands.items()}
            old = original_bytes(path)
            if frontend and client == "antigravity":
                previous = json.loads(old.decode("utf-8-sig")).get("mcpServers", {}) if old else {}
                commands.update(frontend_entries(node, previous))
            plans[path] = json_entries(old, path, "mcpServers", commands, owned)
    return plans


def install(home, clients, node, use_environment, check, frontend=False):
    store = home / ".agents" / ".personal-skills-setup"
    installed = store / "mcp"
    for path in (store.parent, store, installed, installed / "agent-bridge", installed / "design-assets"):
        if file_present(path) and (redirected(path) or not path.is_dir()):
            raise ValueError(f"Expected a regular MCP installation directory: {path}")

    def update():
        changes = {installed / part: (PROJECT / "mcp" / part).read_bytes() for part in FILES}
        changes.update(configuration(home, clients, node, installed, use_environment, frontend))
        originals = {path: original_bytes(path) for path in changes}
        pending = [path for path, content in changes.items() if originals[path] != content]
        if not check:
            applied = []
            try:
                for path in pending:
                    atomic_write(path, changes[path])
                    applied.append(path)
            except OSError:
                for path in reversed(applied):
                    if originals[path] is None:
                        path.unlink()
                    else:
                        atomic_write(path, originals[path])
                raise
        verb = "to change" if check else "changed"
        print(f"MCP clients: {', '.join(clients)}; {len(pending)} file(s) {verb}")

    if check:
        update()
    else:
        store.mkdir(parents=True, exist_ok=True)
        with profile_lock(store):
            update()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path)
    parser.add_argument("--client", action="append", choices=(*CLIENTS, "all"))
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--frontend", action="store_true", help="Register the additional frontend MCPs in Codex and Antigravity")
    args = parser.parse_args()
    home = (args.home or Path.home()).expanduser().resolve()
    clients = tuple(CLIENTS) if "all" in (args.client or []) else tuple(dict.fromkeys(args.client or ["codex", "antigravity"]))
    node = shutil.which("node")
    if not node:
        parser.error("Install Node.js 22 or later and expose node on PATH")
    version = subprocess.check_output([node, "--version"], text=True).strip()
    if int(version.lstrip("v").split(".")[0]) < 22:
        parser.error("Node.js 22 or later is required")
    install(home, clients, node, args.home is None, args.check, args.frontend)


if __name__ == "__main__":
    try:
        main()
    except json.JSONDecodeError:
        sys.exit("An existing client config is not strict JSON. Merge the MCP entries manually using MCP.md.")
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        sys.exit(f"MCP installation: {exc}")

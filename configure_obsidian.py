#!/usr/bin/env python3
"""Connect the global agent MCP configurations to the local Obsidian plugin."""

import argparse
import json
import os
from pathlib import Path
import re
import sys
import tomllib

from obsidian_stdio import Obsidian, plugin_path, probe
from setup import atomic_write, file_present, redirected


def original_bytes(path):
    if not file_present(path):
        return None
    if redirected(path) or not path.is_file():
        raise ValueError(f"Expected a regular file at {path}")
    return path.read_bytes()


def replaceable(entry):
    if not entry:
        return True
    for key in ("url", "httpUrl", "serverUrl"):
        if re.fullmatch(r"https://(?:127\.0\.0\.1|localhost):\d+/mcp/?", entry.get(key, "")):
            return True
    args = entry.get("args", entry.get("command", []))
    return isinstance(args, list) and any(Path(arg).name == "obsidian_stdio.py" for arg in args)


def json_config(path, section, entry):
    original = original_bytes(path)
    data = json.loads(original.decode("utf-8-sig")) if original else {}
    servers = data.setdefault(section, {})
    if servers.get("obsidian") == entry:
        return original
    if not replaceable(servers.get("obsidian")):
        raise ValueError(f"Review the existing Obsidian server in {path} before migrating")
    servers["obsidian"] = entry
    return (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode()


def codex_config(path, entry):
    original = original_bytes(path)
    old = original.decode("utf-8-sig") if original else ""
    existing = tomllib.loads(old).get("mcp_servers", {}).get("obsidian")
    if existing == entry:
        return original
    if not replaceable(existing):
        raise ValueError(f"Review the existing Obsidian server in {path} before migrating")
    if existing:
        pattern = re.compile(r"(?m)^\[mcp_servers\.obsidian(?:\.[^\]\n]+)?\][^\n]*\n[\s\S]*?(?=^\[|\Z)")
        old, removed = pattern.subn("", old)
        if removed == 0 or "obsidian" in tomllib.loads(old).get("mcp_servers", {}):
            raise ValueError(f"Obsidian uses a custom TOML layout in {path}")
    block = "\n".join(f"{k} = {json.dumps(v, ensure_ascii=False)}" for k, v in entry.items())
    result = old.rstrip() + "\n\n[mcp_servers.obsidian]\n" + block + "\n"
    assert tomllib.loads(result)["mcp_servers"]["obsidian"] == entry
    return result.lstrip("\n").encode()


def configure(home, use_environment, plugin_override):
    def root(variable, fallback):
        return Path(os.environ.get(variable, fallback)).expanduser().resolve() if use_environment else fallback

    payload = Path(__file__).with_name("obsidian_stdio.py").read_bytes()
    store = home / ".agents" / ".personal-skills-setup"
    for directory in (store.parent, store):
        if file_present(directory) and redirected(directory):
            raise ValueError(f"Expected a real directory at {directory}")
    launcher = store / "obsidian_stdio.py"
    command = {"command": sys.executable, "args": [str(launcher)]}
    if plugin_override:
        command["args"] += ["--plugin-config", str(plugin_override)]
    codex = root("CODEX_HOME", home / ".codex") / "config.toml"
    open_root = root("XDG_CONFIG_HOME", home / ".config") / "opencode"
    open_configs = [p for p in (open_root / "opencode.json", open_root / "opencode.jsonc") if p.is_file()]
    if not open_configs:
        open_configs = [open_root / "opencode.json"]
    # Read and validate every destination before writing any of them.
    changes = {launcher: payload, codex: codex_config(codex, command)}
    claude = home / ".claude.json"
    changes[claude] = json_config(claude, "mcpServers", {"type": "stdio", **command})
    for p in (home / ".gemini" / "settings.json", home / ".gemini" / "config" / "mcp_config.json"):
        changes[p] = json_config(p, "mcpServers", command)
    for p in open_configs:
        entry = {"type": "local", "command": [command["command"], *command["args"]], "enabled": True}
        # Keep unrelated OpenCode configuration files intact.
        if len(open_configs) > 1 and not json.loads(p.read_text(encoding="utf-8-sig")).get("mcp", {}).get("obsidian") and p != open_configs[-1]:
            continue
        changes[p] = json_config(p, "mcp", entry)
    originals = {path: original_bytes(path) for path in changes}
    changed = []
    try:
        for path, contents in changes.items():
            if contents != originals[path]:
                atomic_write(path, contents)
                changed.append(path)
    except OSError:
        for path in reversed(changed):
            if originals[path] is None:
                path.unlink()
            else:
                atomic_write(path, originals[path])
        raise
    print(f"Obsidian MCP configured for 5 agent surfaces; {len(changed)} file(s) changed")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, help="Use an isolated profile for the agent configurations")
    parser.add_argument("--plugin-config", type=Path, help="Select a specific Obsidian plugin data.json")
    parser.add_argument("--if-ready", action="store_true", help="Defer setup when the local plugin is unavailable")
    args = parser.parse_args()
    home = (args.home or Path.home()).expanduser().resolve()
    override = args.plugin_config.expanduser().resolve() if args.plugin_config else None
    try:
        probe(Obsidian(override or plugin_path()))
    except (FileNotFoundError, ConnectionRefusedError, TimeoutError):
        if not args.if_ready or override:
            raise
        print("Obsidian pending: open a vault with Local REST API enabled, then rerun setup")
        return
    configure(home, args.home is None, override)


if __name__ == "__main__":
    try:
        main()
    except json.JSONDecodeError:
        sys.exit("An agent config is not strict JSON. Use the examples in MCP.md to merge the server manually.")
    except (OSError, ValueError, KeyError) as exc:
        sys.exit(str(exc) if type(exc) is ValueError else f"Obsidian configuration failed ({type(exc).__name__})")

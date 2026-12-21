#!/usr/bin/env python3
"""Expose Obsidian Local REST API's MCP tools over stdio on this device."""

import argparse
import http.client
import json
import os
from pathlib import Path
import ssl
import sys


def plugin_path():
    if sys.platform == "win32":
        config = Path(os.environ["APPDATA"])
    elif sys.platform == "darwin":
        config = Path.home() / "Library" / "Application Support"
    else:
        config = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    data = json.loads((config / "obsidian" / "obsidian.json").read_text(encoding="utf-8-sig"))
    suffix = Path(".obsidian/plugins/obsidian-local-rest-api/data.json")
    paths = [(Path(v["path"]) / suffix, v.get("open")) for v in data["vaults"].values()]
    existing = [p for p, _ in paths if p.is_file()]
    active = [p for p, opened in paths if opened and p.is_file()]
    if len(active) == 1:
        return active[0]
    if len(existing) == 1:
        return existing[0]
    if not existing:
        raise FileNotFoundError("Local REST API is not configured for an Obsidian vault")
    raise ValueError("Select one Local REST API vault using --plugin-config")


class Obsidian:
    def __init__(self, settings):
        config = json.loads(settings.read_text(encoding="utf-8-sig"))
        self.port = int(config["port"])
        self.key = config["apiKey"]
        if not 1 <= self.port <= 65535 or not self.key or any(c in self.key for c in "\r\n"):
            raise ValueError("Invalid Obsidian Local REST API settings")
        self.context = ssl.create_default_context(cadata=config["crypto"]["cert"])
        self.session = None
        self.version = None

    def request(self, message, emit):
        headers = {
            "Authorization": "Bearer " + self.key,
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self.session:
            headers["Mcp-Session-Id"] = self.session
        if self.version:
            headers["MCP-Protocol-Version"] = self.version
        client = http.client.HTTPSConnection("127.0.0.1", self.port, timeout=45, context=self.context)
        try:
            client.request("POST", "/mcp", body=json.dumps(message).encode(), headers=headers)
            response = client.getresponse()
            if response.status not in (200, 202):
                raise ValueError(f"Obsidian returned HTTP {response.status}")
            self.session = response.getheader("Mcp-Session-Id", self.session)
            if response.status == 202:
                return
            if "text/event-stream" in response.getheader("Content-Type", ""):
                parts = []
                for line in response:
                    line = line.decode("utf-8").rstrip("\r\n")
                    if line.startswith("data:"):
                        parts.append(line[5:].lstrip(" "))
                    elif not line and parts:
                        event = json.loads("\n".join(parts))
                        parts.clear()
                        emit(event)
                        if "id" in message and event.get("id") == message["id"] and ("result" in event or "error" in event):
                            return
            else:
                emit(json.load(response))
        finally:
            client.close()

    def exchange(self, message, emit):
        def forward(event):
            if message.get("method") == "initialize" and event.get("id") == message.get("id"):
                self.version = event.get("result", {}).get("protocolVersion")
            emit(event)

        self.request(message, forward)


def probe(server):
    results = []
    server.exchange({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {
        "protocolVersion": "2025-03-26", "capabilities": {},
        "clientInfo": {"name": "personal-skills-setup", "version": "1"},
    }}, results.append)
    if not server.version:
        raise ValueError("Obsidian did not confirm MCP initialization")
    server.exchange({"jsonrpc": "2.0", "method": "notifications/initialized"}, results.append)
    server.exchange({"jsonrpc": "2.0", "id": 2, "method": "tools/list"}, results.append)
    listing = next((x.get("result", {}).get("tools", []) for x in results if x.get("id") == 2), [])
    if not listing:
        raise ValueError("Obsidian did not advertise any MCP tools")
    print(f"Obsidian MCP TLS and initialization verified, {len(listing)} tools available")
    # This call lists directory entries without reading or editing any note.
    readable = next((t for t in listing if t["name"] in {"vault_list", "obsidian_list_files_in_dir"}), None)
    if readable is None:
        return
    properties = readable.get("inputSchema", {}).get("properties", {})
    argument = next((key for key in ("dirpath", "path", "directory") if key in properties), None)
    if argument is None:
        return
    server.exchange({"jsonrpc": "2.0", "id": 3, "method": "tools/call", "params": {
        "name": readable["name"], "arguments": {argument: "/"},
    }}, results.append)
    call = next((x for x in results if x.get("id") == 3), {})
    if "result" not in call or call["result"].get("isError"):
        raise ValueError("Obsidian read-only tool call failed")
    print("Read-only MCP call verified")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--plugin-config", type=Path)
    parser.add_argument("--probe", action="store_true")
    args = parser.parse_args()
    server = Obsidian(args.plugin_config or plugin_path())
    if args.probe:
        probe(server)
        return
    for line in sys.stdin:
        message = json.loads(line)
        try:
            server.exchange(message, lambda response: print(json.dumps(response), flush=True))
        except (OSError, ValueError, http.client.HTTPException) as exc:
            # A transport error must not expose credentials, paths or response bodies.
            print(f"Obsidian MCP transport error ({type(exc).__name__})", file=sys.stderr)
            if "id" in message:
                print(json.dumps({"jsonrpc": "2.0", "id": message["id"], "error": {
                    "code": -32000, "message": "Obsidian MCP request failed; check Local REST API and its certificate",
                }}), flush=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, KeyError, ValueError, http.client.HTTPException) as exc:
        # Avoid printing parser errors from files that hold private plugin settings.
        sys.exit(f"Obsidian MCP setup failed ({type(exc).__name__}): check the local plugin settings and certificate")

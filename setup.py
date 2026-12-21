#!/usr/bin/env python3
"""Install the pinned skill catalog and connect the user-level agent paths."""

import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import subprocess
import sys
import tarfile
import tempfile
import time


PROJECT = Path(__file__).resolve().parent
MANIFEST = PROJECT / "skills.lock.json"
MASTER_RULES = PROJECT / "AGENTS.md"
SKILL_ID = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*\Z")
REPO = re.compile(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+\Z")
REVISION = re.compile(r"[a-f0-9]{40}\Z")
RULES_BRIDGE = "<!-- personal-skills-setup: reference -->\n"
EXCLUDED = {".git", ".venv", "node_modules", "__pycache__"}


def redirected(path):
    info = path.lstat()
    return stat.S_ISLNK(info.st_mode) or bool(
        getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT
    )


def read_metadata(path):
    text = path.read_text(encoding="utf-8-sig")
    front = re.match(r"^---\s*\n(.*?)\n---\s*\n", text, re.S)
    if not front:
        raise ValueError(f"Missing frontmatter in {path}")
    fields = front[1]
    name = re.search(r"^name:\s*['\"]?([a-z0-9-]+)['\"]?\s*$", fields, re.M)
    desc = re.search(r"^description:[ \t]*(.*(?:\n[ \t]+[^\n]+)*)", fields, re.M)
    if not name or not SKILL_ID.fullmatch(name[1]) or not desc or not desc[1].strip():
        raise ValueError(f"Missing or invalid name/description in {path}")
    description = " ".join(re.findall(r"\w+", desc[1].casefold()))
    body = " ".join(re.findall(r"\w+", text[front.end():].casefold()))
    return name[1], description, body


def catalog():
    data = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if data["schema"] != 1:
        raise ValueError("Unsupported catalog schema")
    seen = set()
    for source in data["sources"]:
        repo, revision = source["repo"], source["rev"]
        if not REPO.fullmatch(repo) or not REVISION.fullmatch(revision):
            raise ValueError(f"Public GitHub repository and full SHA required: {repo}")
        selected = set()
        for name, directory in source["skills"].items():
            path = PurePosixPath(directory)
            if (
                not SKILL_ID.fullmatch(name) or name in seen or directory in selected
                or path.is_absolute() or ".." in path.parts or "\\" in directory
                or any(part.startswith("-") or ":" in part for part in path.parts)
            ):
                raise ValueError(f"Invalid or duplicate catalog entry: {repo}/{directory} ({name})")
            seen.add(name)
            selected.add(directory)
        if "." in selected and len(selected) != 1:
            raise ValueError(f"A root skill must be the only entry in {repo}")
    sources = data["sources"]
    for folder in sorted((PROJECT / "bundled").glob("*/")):
        name, _, _ = read_metadata(folder / "SKILL.md")
        if name != folder.name or name in seen:
            raise ValueError(f"Invalid or duplicate bundled skill: {folder.name}")
        seen.add(name)
        sources.append({
            "repo": "cantor11/personal-skills-setup", "rev": directory_digest(folder),
            "skills": {name: name}, "bundled": True,
        })
    return sources


def git(*args, cwd, output=None):
    return subprocess.run(
        ["git", "-c", "protocol.file.allow=never", *args], cwd=cwd, check=True,
        stdout=output if output is not None else subprocess.PIPE, stderr=subprocess.PIPE,
    ).stdout


def extract_skill(archive, members, folder):
    for member, relative in members:
        path = PurePosixPath(relative)
        if (
            path.is_absolute() or ".." in path.parts
            or any("\\" in part or ":" in part or part in EXCLUDED for part in path.parts)
        ):
            raise ValueError(f"Unsafe path in pinned skill: {member.name}")
        dest = folder.joinpath(*path.parts)
        if member.isdir():
            dest.mkdir(parents=True, exist_ok=True)
        elif member.isfile():
            dest.parent.mkdir(parents=True, exist_ok=True)
            with archive.extractfile(member) as src, dest.open("xb") as out:
                shutil.copyfileobj(src, out)
            if os.name != "nt" and member.mode & 0o111:
                dest.chmod(0o755)
        else:
            raise ValueError(f"Unsupported linked file in pinned skill: {member.name}")


def fetch_source(source, selection, stage):
    repo, rev = source["repo"], source["rev"]
    print(f"Fetching {repo} @ {rev[:12]}", flush=True)
    with tempfile.TemporaryDirectory(prefix="git-", dir=stage) as path:
        checkout = Path(path)
        git("init", "-q", cwd=checkout)
        git("fetch", "-q", "--depth=1", "--no-tags", f"https://github.com/{repo}.git", rev, cwd=checkout)
        if git("rev-parse", "FETCH_HEAD", cwd=checkout).decode().strip() != rev:
            raise ValueError(f"Commit mismatch for {repo}")
        folders = [source["skills"][name] for name in selection]
        archive_path = checkout / "skills.tar"
        args = [] if folders == ["."] else sorted(folders)
        with archive_path.open("wb") as out:
            git("archive", "--format=tar", rev, "--", *args, cwd=checkout, output=out)
        with tarfile.open(archive_path) as archive:
            all_members = archive.getmembers()
            for name in selection:
                prefix = source["skills"][name]
                members = (
                    [(m, m.name) for m in all_members]
                    if prefix == "." else
                    [(m, m.name[len(prefix) + 1:]) for m in all_members if m.name.startswith(prefix + "/")]
                )
                folder = stage / name
                extract_skill(archive, members, folder)
                actual = read_metadata(folder / "SKILL.md")[0]
                if actual != name:
                    raise ValueError(f"Catalog ID {name} differs from declared name {actual} in {repo}/{prefix}")


def files(folder):
    for root, dirs, names in os.walk(folder):
        parent = Path(root)
        for directory in dirs:
            if redirected(parent / directory):
                raise ValueError(f"Linked directory in managed skill: {parent / directory}")
        for name in names:
            path = parent / name
            if redirected(path) or not path.is_file():
                raise ValueError(f"Unexpected file in managed skill: {path}")
            yield path


def directory_digest(folder):
    if not folder.is_dir() or redirected(folder):
        raise ValueError(f"Expected a real directory: {folder}")
    digest = hashlib.sha256()
    for path in sorted(files(folder)):
        digest.update(path.relative_to(folder).as_posix().encode())
        digest.update(b"\0")
        if os.name != "nt":
            digest.update(b"x" if path.stat().st_mode & 0o111 else b"-")
        content = hashlib.sha256()
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1024 * 1024), b""):
                content.update(block)
        digest.update(content.digest())
    return digest.hexdigest()


def digest_bytes(contents):
    return hashlib.sha256(contents).hexdigest()


def atomic_write(path, contents):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        stream.write(contents)
    try:
        for attempt in range(6):
            try:
                os.replace(temporary, path)
                break
            except PermissionError as exc:
                if getattr(exc, "winerror", None) not in (5, 32, 33) or attempt == 5:
                    raise
                time.sleep(0.05 * (2 ** attempt))
    finally:
        temporary.unlink(missing_ok=True)


def inventory(master):
    found = {}
    for root, dirs, names in os.walk(master, followlinks=False):
        parent = Path(root)
        visible = [d for d in dirs if d not in EXCLUDED and not d.startswith(".")]
        dirs[:] = [d for d in visible if not redirected(parent / d)]
        candidates = [parent / d for d in visible if d not in dirs and (parent / d / "SKILL.md").is_file()]
        if "SKILL.md" in names:
            candidates.append(parent)
        for folder in candidates:
            try:
                name = read_metadata(folder / "SKILL.md")[0]
            except (OSError, UnicodeError, ValueError):
                continue
            found.setdefault(name, []).append(folder)
    return found


def validate_duplicates(folders):
    descriptions, bodies = {}, {}
    for folder in folders:
        name, description, body = read_metadata(folder / "SKILL.md")
        for value, seen in [(description, descriptions), (body, bodies)]:
            if not value:
                continue
            if value in seen:
                raise ValueError(f"Identical description or body: {seen[value]} and {name}")
            seen[value] = name


def file_present(path):
    return os.path.lexists(path)


def same_file(first, second):
    return first.exists() and second.exists() and first.samefile(second)


def global_paths(home, real_home):
    def config(var, default):
        return Path(os.environ.get(var, default)).expanduser().resolve() if real_home else default

    codex = config("CODEX_HOME", home / ".codex")
    claude = config("CLAUDE_CONFIG_DIR", home / ".claude")
    gemini = home / ".gemini"
    opencode = config("XDG_CONFIG_HOME", home / ".config") / "opencode"
    return (
        [codex / "AGENTS.md", claude / "CLAUDE.md", gemini / "GEMINI.md", opencode / "AGENTS.md"],
        [claude / "skills", opencode / "skills", gemini / "skills", gemini / "config" / "skills"],
    )


def connect_directory(path, master):
    if same_file(path, master):
        return
    if file_present(path):
        print(f"Existing skills directory kept: {path}", file=sys.stderr)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    if os.name == "nt":
        env = {**os.environ, "SKILLS_SETUP_LINK": str(path), "SKILLS_SETUP_TARGET": str(master)}
        subprocess.run(
            ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
             "$ErrorActionPreference='Stop'; New-Item -ItemType Junction "
             "-Path $env:SKILLS_SETUP_LINK -Target $env:SKILLS_SETUP_TARGET | Out-Null"],
            env=env, check=True,
        )
    else:
        path.symlink_to(master, target_is_directory=True)
    print(f"Linked {path}")


def connect_rules(path, master, backups, adopt):
    if same_file(path, master):
        return
    bridge = (RULES_BRIDGE + f"Lee `{master.as_posix()}` ahora y aplica sus instrucciones globales.\n").encode()
    if file_present(path):
        if redirected(path) or not path.is_file():
            print(f"Existing rule link kept: {path}", file=sys.stderr)
            return
        previous = path.read_bytes()
        if previous == bridge:
            return
        if not adopt:
            print(f"Existing rules kept: {path}", file=sys.stderr)
            return
        backup = backups / f"{path.name}.{digest_bytes(previous)}.bak"
        if not backup.exists():
            atomic_write(backup, previous)
        path.unlink()
    else:
        previous = None
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        try:
            if os.name == "nt":
                os.link(master, path)
            else:
                path.symlink_to(master)
        except OSError:
            with path.open("xb") as stream:
                stream.write(bridge)
    except OSError:
        if previous is not None and not file_present(path):
            atomic_write(path, previous)
        raise
    print(f"Connected rules {path}")


def install_rules(home, real_home, master, state, store, adopt):
    path = home / ".agents" / "AGENTS.md"
    wanted = MASTER_RULES.read_bytes()
    wanted_digest = digest_bytes(wanted)
    original = path.read_bytes() if path.is_file() else None
    if file_present(path) and (redirected(path) or original is None):
        raise ValueError(f"Expected regular master instructions at {path}")
    if original != wanted:
        managed = original is not None and digest_bytes(original) == state.get("rules_digest")
        if original is None or managed or adopt:
            if original is not None and not managed:
                backup = store / "backups" / f"master.{digest_bytes(original)}.bak"
                if not backup.exists():
                    atomic_write(backup, original)
            # Keep the inode when Windows agent paths are hardlinks to this file.
            if original is not None and os.name == "nt" and path.stat().st_nlink > 1:
                path.write_bytes(wanted)
            else:
                atomic_write(path, wanted)
            state["rules_digest"] = wanted_digest
            print(f"Installed master rules {path}")
        else:
            print(f"Existing master rules kept: {path}", file=sys.stderr)
    elif "rules_digest" not in state:
        state["rules_digest"] = wanted_digest
    rules, aliases = global_paths(home, real_home)
    for alias in aliases:
        connect_directory(alias, master)
    for rule in rules:
        connect_rules(rule, path, store / "backups", adopt)
    if rules[0].with_name("AGENTS.override.md").is_file():
        print("Codex AGENTS.override.md takes precedence over the linked master.", file=sys.stderr)


def fetch_groups(sources, selected, stage):
    jobs = []
    with ThreadPoolExecutor(max_workers=4) as pool:
        for source in sources:
            names = source["skills"].keys() & selected
            if source.get("bundled"):
                for name in names:
                    shutil.copytree(PROJECT / "bundled" / name, stage / name)
            elif names:
                jobs.append(pool.submit(fetch_source, source, sorted(names), stage))
        for job in jobs:
            job.result()


@contextmanager
def profile_lock(store):
    path = store / "install.lock"
    if file_present(path) and redirected(path):
        raise ValueError(f"Unexpected installation lock link: {path}")
    with path.open("a+b") as lock:
        try:
            lock.seek(0)
            if os.name == "nt":
                import msvcrt
                msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            raise RuntimeError("Another setup is already using this profile") from exc
        yield


def save_state(path, state):
    data = (json.dumps(state, indent=2, sort_keys=True) + "\n").encode()
    if not path.exists() or path.read_bytes() != data:
        atomic_write(path, data)


def install(args, sources):
    home = (args.home or Path.home()).expanduser().resolve()
    agent_root = home / ".agents"
    master = agent_root / "skills"
    store = agent_root / ".personal-skills-setup"
    state_path = store / "state.json"
    for path in (agent_root, master, store, state_path):
        if file_present(path) and redirected(path):
            raise ValueError(f"Expected a real path for the shared installation: {path}")
    if args.check:
        install_profile(args, sources, home, master, store, state_path)
    else:
        store.mkdir(parents=True, exist_ok=True)
        with profile_lock(store):
            install_profile(args, sources, home, master, store, state_path)


def install_profile(args, sources, home, master, store, state_path):
    state = json.loads(state_path.read_bytes()) if state_path.exists() else {"skills": {}}
    known = state["skills"]
    desired = {
        name: {"repo": s["repo"], "rev": s["rev"], "path": path}
        for s in sources for name, path in s["skills"].items()
    }
    found = inventory(master)
    changed, keep = set(), set()
    owned = set()
    for name, record in known.items():
        if not SKILL_ID.fullmatch(name):
            raise ValueError(f"Invalid installed ID: {name}")
        path = master / name
        if not file_present(path):
            continue
        try:
            if directory_digest(path) == record["digest"]:
                owned.add(name)
        except (OSError, ValueError):
            pass
    for name, target in desired.items():
        path = master / name
        other = [p for p in found.get(name, ()) if p != path]
        if other or (file_present(path) and name not in owned):
            print(f"Existing skill kept: {name} ({', '.join(str(p) for p in other or [path])})")
            keep.add(name)
        elif name not in owned or any(known[name].get(key) != value for key, value in target.items()):
            changed.add(name)
    retired = owned - desired.keys()
    print(f"Catalog: {len(desired)}; to install/update: {len(changed)}; existing local: {len(keep)}; to retire: {len(retired)}")
    for name, locations in sorted(found.items()):
        if len(locations) > 1:
            print(f"Existing duplicate ID: {name} ({len(locations)} paths)", file=sys.stderr)
    if args.check:
        return

    master.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="stage-", dir=store) as workspace:
        stage = Path(workspace)
        fetch_groups(sources, changed, stage)
        managed_folders = [master / name for name in (owned & desired.keys()) - changed - keep]
        validate_duplicates([*(stage / name for name in sorted(changed)), *managed_folders])
        previous = stage / ".previous"
        previous.mkdir()
        for name in sorted(changed):
            path = master / name
            candidate = stage / name
            record = {**desired[name], "digest": directory_digest(candidate)}
            if file_present(path):
                if name not in owned or directory_digest(path) != known[name]["digest"]:
                    raise ValueError(f"Skill changed during setup; preserved {path}")
                backup = previous / name
                path.rename(backup)
            else:
                backup = None
            moved = False
            try:
                candidate.rename(path)
                moved = True
                known[name] = record
                save_state(state_path, state)
            except OSError:
                if moved:
                    path.rename(candidate)
                if backup is not None:
                    backup.rename(path)
                raise
            print(f"Installed {name}")
        for name in sorted(retired):
            path = master / name
            if directory_digest(path) != known[name]["digest"]:
                continue
            backup = store / "retired" / f"{name}-{known[name]['digest']}"
            if backup.exists():
                backup = backup.with_name(f"{backup.name}-{os.getpid()}")
            backup.parent.mkdir(parents=True, exist_ok=True)
            path.rename(backup)
            del known[name]
            try:
                save_state(state_path, state)
            except OSError:
                backup.rename(path)
                raise
            print(f"Retired {name} to {backup}")
    install_rules(home, args.home is None, master, state, store, args.adopt_rules)
    save_state(state_path, state)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, help="Use an isolated profile instead of the real home")
    parser.add_argument("--adopt-rules", action="store_true", help="Back up and replace existing global Markdown files")
    parser.add_argument("--mcp", action="store_true", help="Also install the Gemini, Codex and design MCP servers")
    parser.add_argument("--mcp-client", action="append", metavar="CLIENT", help="Select a client for --mcp, repeatable")
    parser.add_argument("--full", action="store_true", help="Install the shared skills, MCPs for all clients, and Obsidian when ready")
    parser.add_argument("--obsidian-plugin-config", type=Path, help="Select the local Obsidian vault for --full")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--check", action="store_true", help="Show install operations without writes or downloads")
    modes.add_argument("--verify-catalog", action="store_true", help="Fetch all pinned skills and check content without an install")
    args = parser.parse_args()
    if (args.mcp or args.full) and sys.version_info < (3, 11):
        parser.error("Python 3.11 or later is required for MCP configuration")
    if args.full and (args.mcp or args.mcp_client or args.verify_catalog):
        parser.error("--full already selects the MCPs and cannot be combined with --verify-catalog")
    if args.obsidian_plugin_config and not args.full:
        parser.error("--obsidian-plugin-config requires --full")
    if args.mcp_client and not args.mcp:
        parser.error("--mcp-client requires --mcp")
    if args.mcp and args.verify_catalog:
        parser.error("Use --mcp with an installation or --check")
    sources = catalog()
    if args.verify_catalog:
        with tempfile.TemporaryDirectory(prefix="personal-skills-") as workspace:
            stage = Path(workspace)
            names = {name for source in sources for name in source["skills"]}
            fetch_groups(sources, names, stage)
            validate_duplicates(stage / name for name in sorted(names))
            remote_count = sum(not source.get("bundled", False) for source in sources)
            print(f"Verified {len(names)} skills from {remote_count} pinned upstreams and the bundled guides")
    else:
        install(args, sources)
        profile = ["--home", str(args.home)] if args.home else []
        if args.mcp or args.full:
            command = [sys.executable, str(PROJECT / "configure_mcp.py"), *profile]
            if args.check:
                command.append("--check")
            if args.full:
                command.extend(["--client", "all", "--frontend"])
            else:
                for client in args.mcp_client or ():
                    command.extend(["--client", client])
            subprocess.run(command, check=True)
        if args.full and not args.check:
            command = [sys.executable, str(PROJECT / "configure_obsidian.py"), *profile, "--if-ready"]
            if args.obsidian_plugin_config:
                command.extend(["--plugin-config", str(args.obsidian_plugin_config)])
            subprocess.run(command, check=True)


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as exc:
        details = getattr(exc, "stderr", None)
        if details:
            print(details.decode(errors="replace") if isinstance(details, bytes) else details, file=sys.stderr)
        print(f"Setup: {exc}", file=sys.stderr)
        sys.exit(1)

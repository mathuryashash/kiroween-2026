#!/usr/bin/env python3
"""reporter_guard.py: PreToolUse allowlist guard for the GALVANI `reporter` agent.

Default deny. The reporter may:
  * read (and list) files under runs/, routines/ and fortran/ only;
  * call tools of the read-only `galvani` MCP server (mcp/galvani_mcp.py);
  * write only .md files directly inside .kiro/specs/cold-heal-remaining-flaws/upstream/.
Everything else is blocked: any shell, any other tool name, any path outside the workspace,
any `..` that leaves the allowed folders, a tool_input that is not a dict or has no path.

Kiro 1.4.154/CLI 3.5: only exit code 2 blocks a PreToolUse (stderr goes to the agent as the
reason). Any exception exits 2 (fail closed). One file per decision under runs/guard_log/
(git-ignored), or $GALVANI_GUARD_LOG, so parallel hooks do not lose lines.
Lives in mcp/ (not tools/) so the frozen exam set (harness oracle tests fortran tools) stays byte-identical.
"""
import json
import os
import re
import sys
import time
import uuid

READ_DIRS = ("runs", "routines", "fortran")
WRITE_DIR = ".kiro/specs/cold-heal-remaining-flaws/upstream"
READ_TOOLS = {"read", "read_file", "fs_read", "list_directory", "ls", "grep", "grep_search",
              "glob", "find_file", "search_files", "file_search"}
WRITE_TOOLS = {"write", "fs_write", "fs_append", "str_replace"}
PATH_KEYS = {"path", "file_path", "filepath", "paths", "directory", "dir", "root", "folder", "target", "file",
             "includepattern"}   # grep_search's scope argument (seen in the second dpsi run)
NAME_OK = re.compile(r"^[a-z0-9_][a-z0-9_.-]*\.md$")


def _log(entry: dict) -> None:
    try:
        d = os.environ.get("GALVANI_GUARD_LOG") or os.path.join(os.path.dirname(__file__), "..", "runs", "guard_log")
        d = os.path.normpath(d)
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, f"{time.time_ns()}_{os.getpid()}_{uuid.uuid4().hex[:6]}_reporter.json"), "x",
                  encoding="utf-8") as fh:
            fh.write(json.dumps(dict(entry, t=time.time(), guard="reporter_guard")))
    except Exception:
        pass


def collect_paths(obj) -> list:
    """Every string stored under a path-like key, at any depth."""
    out = []
    if isinstance(obj, dict):
        for k, v in obj.items():
            if str(k).lower() in PATH_KEYS:
                if isinstance(v, str):
                    out.append(v)
                elif isinstance(v, list):
                    out.extend(x for x in v if isinstance(x, str))
            if isinstance(v, (dict, list)):
                out.extend(collect_paths(v))
    elif isinstance(obj, list):
        for v in obj:
            out.extend(collect_paths(v))
    return out


def rel_to_workspace(path: str, cwd: str):
    """Workspace-relative, lowercase, forward-slash path; None if outside or suspicious."""
    if "\x00" in path:
        return None
    if not os.path.isabs(path):
        path = os.path.join(cwd, path)
    p = os.path.normpath(path).replace("\\", "/")
    root = os.path.normpath(cwd).replace("\\", "/")
    p, root = p.lower(), root.lower().rstrip("/")
    if p == root:
        return ""
    if not p.startswith(root + "/"):
        return None
    rel = p[len(root) + 1:]
    if ":" in rel:          # alternate data streams, drive tricks
        return None
    return rel


def under(rel: str, folder: str) -> bool:
    return rel == folder or rel.startswith(folder + "/")


def decide(data: dict):
    """Return (allow: bool, reason: str)."""
    tool = data.get("tool_name", "")
    tin = data.get("tool_input")
    cwd = data.get("cwd") or os.getcwd()
    if not isinstance(tool, str) or not tool:
        return False, "no tool name"
    low = tool.lower()
    if "galvani" in low and not any(w in low for w in ("write", "exec", "shell", "delete")):
        return True, "galvani MCP tool (read-only server)"
    if not isinstance(tin, dict):
        return False, "tool_input is not a dict"
    if low == "tool_load":
        # Kiro loads MCP tools on demand (probe 1 saw tool_ids ["galvani::list_routines"]).
        ids = tin.get("tool_ids")
        if isinstance(ids, list) and ids and all(isinstance(i, str) and i.startswith("galvani::") for i in ids):
            return True, "tool_load of galvani MCP tools only"
        return False, "tool_load may only load galvani:: tools"
    paths = collect_paths(tin)
    if low in READ_TOOLS:
        if not paths:
            return False, f"'{tool}' without an explicit path would search the whole workspace; give a path inside runs/, routines/ or fortran/"
        for p in paths:
            rel = rel_to_workspace(p, cwd)
            if rel is None or not any(under(rel, d) for d in READ_DIRS):
                return False, f"read of '{p}' is outside runs/, routines/, fortran/"
        return True, "read inside allowlist"
    if low in WRITE_TOOLS:
        if len(paths) != 1:
            return False, "a write must name exactly one path"
        rel = rel_to_workspace(paths[0], cwd)
        if rel is None:
            return False, f"write to '{paths[0]}' is outside the workspace"
        folder, _, name = rel.rpartition("/")
        if folder != WRITE_DIR or not NAME_OK.match(name):
            return False, (f"write to '{paths[0]}' blocked: the reporter may only write <name>.md directly in "
                           f"{WRITE_DIR}/")
        return True, "write inside upstream/"
    return False, f"tool '{tool}' is not on the reporter's allowlist (read inside runs/routines/fortran, galvani MCP, write upstream/*.md)"


def main() -> None:
    try:
        raw = sys.stdin.read()
        if not raw.strip():
            raise ValueError("empty stdin")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("stdin is not an object")
        ok, reason = decide(data)
        _log({"decision": "allow" if ok else "block", "reason": reason, "tool": data.get("tool_name"),
              "input": data.get("tool_input") if not ok else None, "paths": collect_paths(data.get("tool_input") or {})})
        if ok:
            sys.exit(0)
        print(f"REPORTER GUARD: {reason}", file=sys.stderr)
        sys.exit(2)
    except SystemExit:
        raise
    except Exception as exc:  # fail closed
        print(f"REPORTER GUARD: error {exc!r}, blocked (fail-closed).", file=sys.stderr)
        _log({"decision": "block", "reason": f"exception {exc!r}"})
        sys.exit(2)


if __name__ == "__main__":
    main()

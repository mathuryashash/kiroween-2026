#!/usr/bin/env python3
"""GALVANI evidence server: a read-only MCP server (stdio, JSON-RPC 2.0, stdlib only).

It lets a second Kiro agent (.kiro/agents/reporter.json) look up the committed trial
evidence without being given file access to the exam. Tools:

  list_routines()              routines that have run files, ledgers or census rows
  get_trial_summary(routine)   the latest trial files per implementation, plus every run's headline numbers
  get_census()                 the census of all 36 originals (runs/census/), one line per routine
  get_ledger(run_id)           one repair-loop ledger (runs/ledger/<run_id>.json) and its NOTE.md if there is one
  get_autopsy(routine)         the newest saved precision autopsy for the routine, if one was saved
  get_ablation(routine)        saved ablation: which edit of the port the pass rate depends on
  find_lines(path, text)       line numbers in fortran/slatec/<name>.f or routines/<name>.py

It only reads files under runs/, plus fortran/slatec/*.f and routines/*.py for find_lines. There is no write tool and no shell. Every argument is
checked against a strict pattern before it touches a path. It does not run the harness.

Protocol: newline-delimited JSON-RPC on stdin/stdout (MCP stdio transport). The official
`mcp` package was not used on purpose: this file has no dependencies, so it starts under
any Python 3.9+ and the tests need nothing installed.
"""
from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path

ROOT = Path(os.environ.get("GALVANI_ROOT") or Path(__file__).resolve().parent.parent)
SERVER_INFO = {"name": "galvani-evidence", "version": "0.1.0"}
NAME_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}$")
RUN_RE = re.compile(r"^[a-z][a-z0-9_]{0,31}_\d{8}T\d{6}Z(?:\.NOTE)?$")
MAX_TEXT = 8000


class ToolError(Exception):
    pass


def _runs() -> Path:
    return ROOT / "runs"


def _name(routine) -> str:
    if not isinstance(routine, str) or not NAME_RE.match(routine):
        raise ToolError("routine must be a lowercase name such as 'dgamma'")
    return routine


def _load(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def _trial_files(routine: str):
    d = _runs() / routine
    return sorted(p for p in d.glob("*.json") if p.name != "latest.json"
                  and re.match(r"^(original|fixed_original|port|scipy)_\d{8}T\d{6}Z\.json$", p.name)) if d.is_dir() else []


def _headline(path: Path) -> dict:
    d = _load(path)
    spec = d.get("inputs_spec") or {}
    return {
        "file": f"runs/{path.parent.name}/{path.name}",
        "impl": d.get("impl"),
        "n_total": d.get("n_total"),
        "seed": spec.get("seed") if isinstance(spec, dict) else None,
        "git_commit": (d.get("git_commit") or "")[:7],
        "verdict": d.get("verdict"),
        "overall_pass_rate": d.get("overall_pass_rate"),
        "domains": {k: {"pass_rate": v.get("pass_rate"), "max_ulp": v.get("max_ulp"), "worst_x": v.get("worst_x")}
                    for k, v in (d.get("domain_stats") or {}).items()},
        "input_ranges": {k: {"n": v.get("n"), "lo": v.get("lo"), "hi": v.get("hi")}
                         for k, v in ((spec.get("domains") or {}) if isinstance(spec, dict) else {}).items()},
    }


def list_routines() -> dict:
    names = set()
    for d in _runs().iterdir() if _runs().is_dir() else []:
        if d.is_dir() and NAME_RE.match(d.name) and (d / "latest.json").exists():
            names.add(d.name)
    ledgers = {}
    for p in (_runs() / "ledger").glob("*.json"):
        m = re.match(r"^([a-z0-9]+)_(\d{8}T\d{6}Z)\.json$", p.name)
        if m:
            ledgers.setdefault(m.group(1), []).append(m.group(1) + "_" + m.group(2))
            names.add(m.group(1))
    out = []
    for n in sorted(names):
        row = {"routine": n, "ledgers": sorted(ledgers.get(n, []))}
        try:
            row["latest_files"] = _load(_runs() / n / "latest.json")
        except OSError:
            row["latest_files"] = None
        led = [_load(_runs() / "ledger" / f"{r}.json") for r in row["ledgers"]]
        row["ledger_results"] = [{"run_id": x.get("run_id"), "model": x.get("model"), "result": x.get("result"),
                                  "stop_reason": x.get("stop_reason"), "credits": x.get("total_credits")} for x in led]
        out.append(row)
    return {"routines": out}


def get_trial_summary(routine) -> dict:
    n = _name(routine)
    latest_path = _runs() / n / "latest.json"
    if not latest_path.exists():
        raise ToolError(f"no runs/{n}/latest.json")
    latest = {}
    for impl, fname in _load(latest_path).items():
        p = _runs() / n / fname
        if re.match(r"^[a-z_]+_\d{8}T\d{6}Z\.json$", fname) and p.exists():
            latest[impl] = _headline(p)
    return {"routine": n, "latest": latest,
            "all_runs": [_headline(p) for p in _trial_files(n)],
            "ledgers": sorted(p.stem for p in (_runs() / "ledger").glob(f"{n}_*.json"))}


def get_census() -> dict:
    files = sorted((_runs() / "census").glob("census_*.json"))
    if not files:
        raise ToolError("no census files")
    rows, source = {}, []
    for p in files:  # later files override earlier rows of the same routine (DGAMR was re-run alone)
        c = _load(p)
        source.append({"file": f"runs/census/{p.name}", "n": c.get("n"), "seed": c.get("seed"),
                       "exam_commit": c.get("exam_commit"), "rows": len(c.get("rows", []))})
        for r in c.get("rows", []):
            rows[r["name"]] = {
                "routine": r["name"], "original_overall_pass": r.get("original_overall"),
                "min_domain_pass": r.get("min_domain_pass"), "source": f"runs/census/{p.name}",
                "original_domains": {k: {"pass_rate": v.get("pass_rate"), "max_ulp": v.get("max_ulp"),
                                         "worst_x": v.get("worst_x")} for k, v in (r.get("original") or {}).items()},
                "scipy_domains": {k: {"pass_rate": v.get("pass_rate"), "max_ulp": v.get("max_ulp")}
                                  for k, v in (r.get("scipy") or {}).items()},
            }
    return {"files": source, "routines": [rows[k] for k in sorted(rows)]}


def get_ledger(run_id) -> dict:
    if not isinstance(run_id, str) or not RUN_RE.match(run_id):
        raise ToolError("run_id looks like 'dpsi_20261122T035153Z'")
    base = run_id[:-5] if run_id.endswith(".NOTE") else run_id
    out = {"run_id": base}
    jp, np_ = _runs() / "ledger" / f"{base}.json", _runs() / "ledger" / f"{base}.NOTE.md"
    if jp.exists():
        out["ledger"] = _load(jp)
        out["ledger_file"] = f"runs/ledger/{base}.json"
    if np_.exists():
        out["note"] = np_.read_text(encoding="utf-8")[:MAX_TEXT]
        out["note_file"] = f"runs/ledger/{base}.NOTE.md"
    if "ledger" not in out and "note" not in out:
        raise ToolError(f"no ledger or note for {base}")
    return out


def get_autopsy(routine) -> dict:
    n = _name(routine)
    files = sorted((_runs() / n).glob("autopsy_*.txt")) if (_runs() / n).is_dir() else []
    if not files:
        return {"routine": n, "autopsy": None,
                "note": "no precision autopsy was saved for this routine (the loop embeds it in runs/<routine>/loop/*/r*_prompt.txt)"}
    p = files[-1]
    return {"routine": n, "file": f"runs/{n}/{p.name}", "autopsy": p.read_text(encoding="utf-8")[:MAX_TEXT]}


FIND_RE = re.compile(r"^(fortran/slatec/[a-z0-9_]+\.f|routines/[a-z0-9_]+\.py)$")


def find_lines(path, text) -> dict:
    """Line numbers of every line containing `text` (case-insensitive) in one original Fortran file or one port."""
    if not isinstance(path, str) or not FIND_RE.match(path):
        raise ToolError("path must be fortran/slatec/<name>.f or routines/<name>.py")
    if not isinstance(text, str) or not (2 <= len(text) <= 80):
        raise ToolError("text must be 2 to 80 characters")
    f = ROOT / path
    if not f.is_file():
        raise ToolError(f"no such file {path}")
    hits = [{"line": i, "text": ln.rstrip()} for i, ln in enumerate(f.read_text(encoding="utf-8", errors="replace").splitlines(), 1)
            if text.lower() in ln.lower()]
    return {"path": path, "search": text, "matches": hits[:20], "total_matches": len(hits)}


def get_ablation(routine) -> dict:
    """Ablation results saved for a routine: which edit of the port the pass rate depends on."""
    n = _name(routine)
    files = sorted((_runs() / n).glob("ablat*.json")) if (_runs() / n).is_dir() else []
    if not files:
        return {"routine": n, "ablation": None, "note": "no ablation file saved for this routine"}
    out = []
    for p in files:
        d = _load(p)
        item = {"file": f"runs/{n}/{p.name}"}
        if "hunks" in d:
            item.update(before_rev=d.get("before_rev"), after_rev=d.get("after_rev"), n=d.get("n"), seed=d.get("seed"),
                        hunks=[{"hunk_id": h["hunk_id"], "diff": h["hunk_text"][:400],
                                "effect_when_removed": {k: v["effect"] for k, v in h["effects"].items()}}
                               for h in d["hunks"]])
        else:
            item["content"] = json.dumps(d)[:MAX_TEXT]
        out.append(item)
    return {"routine": n, "ablations": out}


def _schema(**props):
    return {"type": "object", "properties": {k: {"type": "string", "description": v} for k, v in props.items()},
            "required": list(props), "additionalProperties": False}


TOOLS = {
    "list_routines": (list_routines, "List the routines that have committed trial runs or loop ledgers, with ledger results.", _schema()),
    "get_trial_summary": (get_trial_summary, "Headline trial numbers for one routine: latest file per implementation and every run (pass rates and max ULP per sub-domain).", _schema(routine="routine name, e.g. dgamma")),
    "get_census": (get_census, "The census of the original SLATEC routines: pass rate and worst ULP per sub-domain, one row per routine.", _schema()),
    "get_ledger": (get_ledger, "One repair-loop ledger (and its NOTE.md if present) by run id.", _schema(run_id="e.g. dpsi_20261122T035153Z")),
    "find_lines": (find_lines, "Line numbers of lines containing a text in fortran/slatec/<name>.f or routines/<name>.py. Use it for every line number you quote.", _schema(path="e.g. fortran/slatec/dpsi.f", text="text to find, e.g. X+I-1")),
    "get_ablation": (get_ablation, "Saved ablation for a routine's port: what happens to each sub-domain when one edit is removed.", _schema(routine="routine name, e.g. dpsi")),
    "get_autopsy": (get_autopsy, "The newest saved precision autopsy for a routine, if one exists.", _schema(routine="routine name, e.g. dgamma")),
}


def call_tool(name: str, args: dict) -> dict:
    if name not in TOOLS:
        raise ToolError(f"unknown tool {name}")
    fn = TOOLS[name][0]
    try:
        res = fn(**(args or {}))
    except TypeError as exc:
        raise ToolError(f"bad arguments: {exc}")
    return {"content": [{"type": "text", "text": json.dumps(res, indent=1, ensure_ascii=False)}], "isError": False}


def handle(msg: dict):
    """Return a response dict, or None for notifications."""
    mid, method = msg.get("id"), msg.get("method")
    if method is None or mid is None and method.startswith("notifications/"):
        return None
    try:
        if method == "initialize":
            ver = (msg.get("params") or {}).get("protocolVersion") or "2024-11-05"
            result = {"protocolVersion": ver, "capabilities": {"tools": {}}, "serverInfo": SERVER_INFO}
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": [{"name": k, "description": d, "inputSchema": s,
                                 "annotations": {"readOnlyHint": True, "destructiveHint": False}}
                                for k, (_, d, s) in TOOLS.items()]}
        elif method == "tools/call":
            p = msg.get("params") or {}
            try:
                result = call_tool(p.get("name"), p.get("arguments") or {})
            except ToolError as exc:
                result = {"content": [{"type": "text", "text": f"error: {exc}"}], "isError": True}
        else:
            if mid is None:
                return None
            return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32601, "message": f"method not found: {method}"}}
    except Exception as exc:  # never crash the server on one bad request
        return {"jsonrpc": "2.0", "id": mid, "error": {"code": -32603, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": mid, "result": result}


def main() -> None:
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except ValueError:
            sys.stdout.write(json.dumps({"jsonrpc": "2.0", "id": None, "error": {"code": -32700, "message": "parse error"}}) + "\n")
            sys.stdout.flush()
            continue
        resp = handle(msg)
        if resp is not None:
            sys.stdout.write(json.dumps(resp) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()

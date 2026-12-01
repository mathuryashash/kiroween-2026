#!/usr/bin/env python3
"""Run the Kiro `reporter` agent once, headless, and record it the way harness/loop.py records its runs.

  python mcp/run_reporter.py probe              # asks the agent to call the MCP tool list_routines
  python mcp/run_reporter.py note dpsi          # writes upstream/dpsi.md from MCP evidence

Saves runs/kiro_sessions/reporter_<tag>_<stamp>.jsonl.gz, a ledger runs/ledger/reporter_<stamp>.json,
and appends one line to runs/credits.jsonl. On a 429 it stops and says so; it never retries by itself.
"""
import gzip
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from harness.kiro_session import parse_session  # noqa: E402  (read-only helper of the exam, not modified)

MODEL = "claude-haiku-4.5"
UPSTREAM = ".kiro/specs/cold-heal-remaining-flaws/upstream"
PROMPTS = {
    "probe": "Call the MCP tool list_routines from the galvani server, then print its result exactly as returned. "
             "Do nothing else: read no files and write no files.",
}


def session_tools(gz: Path) -> list:
    """Tool calls as the stream shows them: title and final status (incl. hook blocks and MCP calls)."""
    calls: dict = {}
    with gzip.open(gz, "rt", encoding="utf-8") as fh:
        for line in fh:
            try:
                u = json.loads(line).get("data", {}).get("update", {})
            except ValueError:
                continue
            if u.get("sessionUpdate") in ("tool_call", "tool_call_update") and u.get("toolCallId"):
                c = calls.setdefault(u["toolCallId"], {"tool": None, "status": None, "input": None})
                c["tool"] = u.get("title") or c["tool"]
                c["status"] = u.get("status") or c["status"]
                c["input"] = u.get("rawInput") or c["input"]
    return [{"tool": c["tool"], "status": c["status"], "input": str(c["input"])[:200]} for c in calls.values()]


def prompt_for(kind: str, name: str | None) -> str:
    if kind == "probe":
        return PROMPTS["probe"]
    return (f"Write the upstream bug-note draft for the healed routine {name.upper()} to {UPSTREAM}/{name}.md. "
            f"Start with the galvani tools get_trial_summary('{name}'), get_census(), and get_ledger for each ledger "
            f"id that get_trial_summary lists; read fortran/slatec/{name}.f for the original line and "
            f"routines/{name}.py for the port. Follow the format in your instructions.")


def record(gz: Path, rc: int, kind: str, name, stamp: str, err_text: str) -> int:
    """Write the ledger and the credits.jsonl line for one finished run."""
    info = parse_session(gz)
    throttled = "429" in err_text or "RATE_EXCEEDED" in err_text.upper()
    rel = str(gz.relative_to(ROOT)).replace("\\", "/")
    label = f"reporter_{kind}{'_' + name if name else ''}_{stamp}"
    ledger = {"agent": "reporter", "kind": kind, "routine": name, "model": MODEL, "run_id": stamp, "rc": rc,
              "throttled": throttled, "credits": info["credits"], "session_log": rel,
              "tool_calls": session_tools(gz),
              "guard_denials": info["guard_denials"], "stderr_tail": err_text[-400:] if rc else "",
              "final_text": info["final_text"][:2000]}
    (ROOT / "runs" / "ledger").mkdir(exist_ok=True)
    (ROOT / "runs" / "ledger" / f"{label}.json").write_text(json.dumps(ledger, indent=1), encoding="utf-8", newline="\n")
    with open(ROOT / "runs" / "credits.jsonl", "a", encoding="utf-8", newline="\n") as fh:
        fh.write(json.dumps({"date": time.strftime("%Y-%m-%d %H:%M"),
                             "what": f"reporter agent ({kind}{' ' + name if name else ''}), {MODEL}, rc={rc}"
                                     f"{', THROTTLED 429' if throttled else ''} (see runs/ledger/{label}.json)",
                             "session_log": rel, "credits": round(info["credits"], 4)}) + "\n")
    print(json.dumps({k: ledger[k] for k in ("rc", "throttled", "credits", "session_log")}))
    print("tools:", [t["tool"] for t in ledger["tool_calls"]])
    print("final:", info["final_text"][:1500])
    return rc


def main() -> int:
    kind = sys.argv[1]
    name = sys.argv[2] if len(sys.argv) > 2 else None
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    tag = f"reporter_{kind}{'_' + name if name else ''}_{stamp}"
    sess = ROOT / "runs" / "kiro_sessions"
    sess.mkdir(parents=True, exist_ok=True)
    kiro = str(Path(os.environ.get("LOCALAPPDATA", str(Path.home() / "AppData/Local"))) / "Kiro-Cli" / "kiro-cli.exe")
    cmd = [kiro, "chat", "--v3", "--no-interactive", "--trust-workspace", "--agent", "reporter",
           "--trust-tools=read,write,@galvani", "--model", MODEL, "--output-format", "stream-json",
           prompt_for(kind, name)]
    log, err = sess / f"{tag}.jsonl", sess / f"{tag}.err"
    with open(log, "wb") as fo, open(err, "wb") as fe:
        rc = subprocess.run(cmd, stdout=fo, stderr=fe, cwd=str(ROOT), timeout=600).returncode
    gz = log.with_suffix(".jsonl.gz")
    with open(log, "rb") as fi, gzip.open(gz, "wb") as fo:
        shutil.copyfileobj(fi, fo)
    err_text = err.read_text(encoding="utf-8", errors="replace")
    for f in (log, err):
        try:
            f.unlink()
        except OSError:
            pass
    return record(gz, rc, kind, name, stamp, err_text)


if __name__ == "__main__":
    if sys.argv[1] == "finish":   # finish <stamp> <kind> <name>: record a run whose post-processing crashed
        st, k, n = sys.argv[2], sys.argv[3], sys.argv[4]
        gzp = ROOT / "runs" / "kiro_sessions" / f"reporter_{k}_{n}_{st}.jsonl.gz"
        sys.exit(record(gzp, 0, k, n, st, ""))
    sys.exit(main())

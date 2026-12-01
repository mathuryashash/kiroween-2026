"""Tests for mcp/reporter_guard.py (the reporter agent's PreToolUse allowlist)."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

GUARD = Path(__file__).resolve().parents[1] / "reporter_guard.py"
spec = importlib.util.spec_from_file_location("reporter_guard", GUARD)
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

CWD = "d:\\work\\repo"
UP = ".kiro/specs/cold-heal-remaining-flaws/upstream"


def ok(tool, tin, cwd=CWD):
    return g.decide({"tool_name": tool, "tool_input": tin, "cwd": cwd})[0]


@pytest.mark.parametrize("tool,tin", [
    ("read_file", {"path": "runs/dgamma/latest.json"}),
    ("read", {"operations": [{"mode": "Line", "path": "routines/dpsi.py"}]}),
    ("list_directory", {"path": "d:\\work\\repo\\fortran\\slatec"}),
    ("grep", {"pattern": "X+I-1", "path": "fortran/slatec"}),
    ("grep_search", {"query": "X\\+I-1", "includePattern": "fortran/slatec/dpsi.f"}),
    ("grep_search", {"query": "x", "includePattern": "d:\\\\work\\\\repo\\\\routines\\\\dpsi.py"}),
    ("mcp_galvani_list_routines", {}),
    ("tool_load", {"tool_ids": ["galvani::list_routines", "galvani::get_census"]}),
    ("fs_write", {"path": UP + "/dpsi.md", "text": "x"}),
    ("fs_write", {"path": "D:\\Work\\Repo\\.kiro\\specs\\cold-heal-remaining-flaws\\upstream\\dgamma.md", "text": "x"}),
])
def test_allowed(tool, tin):
    assert ok(tool, tin)


@pytest.mark.parametrize("tool,tin", [
    ("read_file", {"path": "harness/trial.py"}),
    ("read_file", {"path": "oracle/referees.py"}),
    ("read_file", {"path": "tests/test_guard.py"}),
    ("read_file", {"path": "runs/../harness/trial.py"}),
    ("read_file", {"path": "d:\\work\\other\\runs\\x.json"}),
    ("read_file", {"path": "D:\\WORK\\REPO\\HARNESS\\trial.py"}),
    ("read_file", {"path": "runs/x.json:stream"}),
    ("read_file", {}),
    ("grep", {"pattern": "secret"}),
    ("grep_search", {"query": "x"}),
    ("grep_search", {"query": "x", "includePattern": "**/*.py"}),
    ("grep_search", {"query": "x", "includePattern": "harness/*.py"}),
    ("grep", {"pattern": "x", "path": "."}),
    ("read", {"operations": [{"path": "runs/a.json"}, {"path": "harness/loop.py"}]}),
    ("fs_write", {"path": "routines/dpsi.py", "text": "x"}),
    ("fs_write", {"path": UP + "/../x.md", "text": "x"}),
    ("fs_write", {"path": UP + "/sub/x.md", "text": "x"}),
    ("fs_write", {"path": UP + "/x.py", "text": "x"}),
    ("fs_write", {"path": UP + "/x.md.exe", "text": "x"}),
    ("fs_write", {"path": ".kiro/agents/reporter.json", "text": "x"}),
    ("str_replace", {"path": "runs/credits.jsonl"}),
    ("fs_append", {"path": "tools/reporter_guard.py", "text": "x"}),
    ("execute_pwsh", {"command": "dir"}),
    ("execute_bash", {"command": "ls"}),
    ("web_fetch", {"url": "http://x"}),
    ("delete_file", {"path": UP + "/x.md"}),
    ("something_new", {"path": "runs/a"}),
    ("tool_load", {"tool_ids": ["galvani::get_census", "other::shell"]}),
    ("tool_load", {"tool_ids": []}),
    ("tool_load", {}),
    ("fs_write", "notadict"),
])
def test_blocked(tool, tin):
    assert not ok(tool, tin)


def run_hook(payload, raw=None):
    return subprocess.run([sys.executable, str(GUARD)], input=raw if raw is not None else json.dumps(payload),
                          capture_output=True, text=True, timeout=30,
                          env={**__import__("os").environ, "GALVANI_GUARD_LOG": str(Path(__file__).parent / "_glog")})


def test_exit_codes_and_fail_closed(tmp_path):
    good = run_hook({"tool_name": "read_file", "tool_input": {"path": "runs/a.json"}, "cwd": str(Path.cwd())})
    assert good.returncode == 0
    bad = run_hook({"tool_name": "execute_pwsh", "tool_input": {"command": "dir"}, "cwd": str(Path.cwd())})
    assert bad.returncode == 2 and "REPORTER GUARD" in bad.stderr
    assert run_hook(None, raw="").returncode == 2
    assert run_hook(None, raw="{not json").returncode == 2
    assert run_hook(None, raw="[1,2]").returncode == 2
    import shutil
    shutil.rmtree(Path(__file__).parent / "_glog", ignore_errors=True)

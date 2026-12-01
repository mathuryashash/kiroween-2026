"""Tests for the read-only evidence server. They read the real committed runs/ files."""
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

SERVER = Path(__file__).resolve().parents[1] / "galvani_mcp.py"
spec = importlib.util.spec_from_file_location("galvani_mcp", SERVER)
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)


def call(name, **args):
    r = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": name, "arguments": args}})
    return r["result"]


def payload(name, **args):
    r = call(name, **args)
    assert not r["isError"], r
    return json.loads(r["content"][0]["text"])


def test_initialize_and_tools_list():
    r = srv.handle({"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {"protocolVersion": "2025-06-18"}})
    assert r["result"]["protocolVersion"] == "2025-06-18" and "tools" in r["result"]["capabilities"]
    tools = srv.handle({"jsonrpc": "2.0", "id": 2, "method": "tools/list"})["result"]["tools"]
    assert {t["name"] for t in tools} == {"list_routines", "get_trial_summary", "get_census", "get_ledger", "get_autopsy", "get_ablation", "find_lines"}
    assert all(t["annotations"]["readOnlyHint"] for t in tools)  # no write tool exists


def test_notification_gets_no_reply():
    assert srv.handle({"jsonrpc": "2.0", "method": "notifications/initialized"}) is None


def test_list_routines_has_healed_ones():
    names = {r["routine"] for r in payload("list_routines")["routines"]}
    assert {"dgamma", "dcot", "dpsi"} <= names


def test_trial_summary_matches_committed_file():
    s = payload("get_trial_summary", routine="dpsi")
    port = s["latest"]["port"]
    on_disk = json.loads((srv.ROOT / port["file"]).read_text(encoding="utf-8"))
    assert port["verdict"] == on_disk["verdict"] == "HEALED"
    assert port["n_total"] == on_disk["n_total"] == 10000
    assert port["overall_pass_rate"] == on_disk["overall_pass_rate"]


def test_dgamma_original_numbers():
    s = payload("get_trial_summary", routine="dgamma")
    orig = s["latest"]["original"]
    assert orig["verdict"] == "STILL DEAD" and orig["domains"]["tiny"]["pass_rate"] == 0.0


def test_census_has_36_rows_and_dgamma():
    c = payload("get_census")
    rows = {r["routine"]: r for r in c["routines"]}
    assert len(rows) == 36 and rows["dgamma"]["original_overall_pass"] == 64.7
    assert rows["dgamr"]["original_overall_pass"] == 52.2  # the later single-routine file overrides


def test_ledger_and_note():
    l = payload("get_ledger", run_id="dpsi_20261122T035153Z")
    assert l["ledger"]["result"] == "HEALED" and l["ledger"]["total_credits"] == 0.5598
    n = payload("get_ledger", run_id="dlngam_20261124T040948Z.NOTE")
    assert "DISQUALIFIED" in n["note"] and "ledger" not in n


def test_autopsy():
    assert payload("get_autopsy", routine="dgamma")["autopsy"].startswith("Precision autopsy")
    assert payload("get_autopsy", routine="dpsi")["autopsy"] is None


@pytest.mark.parametrize("bad", ["../harness", "dgamma/../../x", "DGAMMA", "", "a b", "dgamma.json", None, 5])
def test_bad_routine_rejected(bad):
    assert call("get_trial_summary", routine=bad)["isError"]
    assert call("get_autopsy", routine=bad)["isError"]


@pytest.mark.parametrize("bad", ["../../README", "dpsi", "dpsi_20261122T035153Z.json", "dpsi_20261122T035153Z/../x"])
def test_bad_run_id_rejected(bad):
    assert call("get_ledger", run_id=bad)["isError"]


def test_unknown_tool_and_method():
    assert call("run_shell", cmd="dir")["isError"]
    assert "error" in srv.handle({"jsonrpc": "2.0", "id": 3, "method": "resources/list"})


def test_server_never_writes(tmp_path):
    before = sorted(p.stat().st_mtime_ns for p in (srv.ROOT / "runs" / "ledger").iterdir())
    payload("list_routines"), payload("get_census"), payload("get_trial_summary", routine="dcot")
    assert before == sorted(p.stat().st_mtime_ns for p in (srv.ROOT / "runs" / "ledger").iterdir())


def test_stdio_round_trip():
    msgs = [{"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/call", "params": {"name": "list_routines", "arguments": {}}}]
    out = subprocess.run([sys.executable, str(SERVER)], input="\n".join(json.dumps(m) for m in msgs) + "\n",
                         capture_output=True, text=True, timeout=30, check=True).stdout.strip().splitlines()
    assert len(out) == 2 and json.loads(out[1])["id"] == 2


def test_find_lines_returns_real_line_numbers():
    r = payload("find_lines", path="fortran/slatec/dpsi.f", text="X+I-1")
    lines = (srv.ROOT / "fortran/slatec/dpsi.f").read_text(encoding="utf-8").splitlines()
    assert r["matches"] and all("X+I-1" in lines[m["line"] - 1] for m in r["matches"])
    assert any(m["line"] == 141 for m in r["matches"])


@pytest.mark.parametrize("path", ["harness/trial.py", "../x.f", "fortran/slatec/../../README.md", "runs/credits.jsonl",
                                  "fortran/variants/dgamma_fixed.f", "routines/../harness/loop.py", "/etc/passwd"])
def test_find_lines_cannot_read_the_exam(path):
    assert call("find_lines", path=path, text="import")["isError"]


def test_ablation_says_which_edit_matters():
    a = payload("get_ablation", routine="dpsi")["ablations"][0]
    effects = {h["hunk_id"]: h["effect_when_removed"] for h in a["hunks"]}
    assert effects[1]["small"].startswith("hurt") and effects[2]["negative"] == "neutral"
    assert payload("get_ablation", routine="dcot")["ablation"] is None


def test_input_ranges_in_summary():
    p = payload("get_trial_summary", routine="dpsi")["latest"]["port"]
    assert p["input_ranges"]["small"]["lo"] < 1.1e-10 and p["input_ranges"]["negative"]["hi"] < 0

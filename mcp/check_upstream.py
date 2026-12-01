#!/usr/bin/env python3
"""Mechanical check of an upstream note against the committed evidence (no model involved).

  python mcp/check_upstream.py dpsi [dgamma ...]

For each .kiro/specs/cold-heal-remaining-flaws/upstream/<name>.md it checks:
  1. every cited runs/..., routines/..., fortran/... path exists;
  2. every number written with a % sign, an exponent, 3+ digits as an integer or 4+ significant digits appears in the evidence for that
     routine (trial files, census row, ledgers, ablation), within the precision it is written with;
  3. every 7-character commit hash named in the note appears in the evidence;
  4. every 'line N' that is followed by a code block names a line whose text matches that block.
It cannot judge prose (mechanisms, 'why'). A person still reads the note. Exit code 1 if any check fails.
"""
import importlib.util
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("galvani_mcp", ROOT / "mcp" / "galvani_mcp.py")
srv = importlib.util.module_from_spec(spec)
spec.loader.exec_module(srv)
UP = ROOT / ".kiro" / "specs" / "cold-heal-remaining-flaws" / "upstream"
NUM = re.compile(r"(?<![\w.])-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?")


def numbers_in(obj, out):
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out.add(float(obj))
    elif isinstance(obj, str):
        for m in NUM.findall(obj):
            try:
                out.add(float(m))
            except ValueError:
                pass
    elif isinstance(obj, dict):
        for v in obj.values():
            numbers_in(v, out)
    elif isinstance(obj, list):
        for v in obj:
            numbers_in(v, out)


def evidence(name: str) -> set:
    nums: set = set()
    for fn, arg in ((srv.get_trial_summary, name), (srv.get_ablation, name)):
        try:
            numbers_in(fn(arg), nums)
        except srv.ToolError:
            pass
    numbers_in(srv.get_census(), nums)
    for run_id in srv.get_trial_summary(name)["ledgers"]:
        numbers_in(srv.get_ledger(run_id), nums)
    nums.update({1.0, 2.0, 5.0, 10.0, 50.0, 100.0, 1000.0})   # round numbers that carry no evidence
    return nums


def matches(x: float, text: str, nums: set) -> bool:
    """Is x (as written in `text`) equal to some evidence number, at the precision it is written with?"""
    digits = len(re.sub(r"[^0-9]", "", text.split("e")[0].split("E")[0].lstrip("0.").replace(".", ""))) or 1
    for e in nums:
        if e == x:
            return True
        if e and abs(x - e) <= abs(e) * 0.5 * 10 ** (1 - min(digits, 6)) * 1.0001:
            return True
        if abs(x) >= 1e3 and e and abs(x - e) <= abs(e) * 0.05 and "k" in text:   # '253 k'
            return True
    return False


def check(name: str) -> dict:
    f = UP / f"{name}.md"
    res = {"note": str(f.relative_to(ROOT)).replace("\\", "/"), "missing_paths": [], "unmatched_numbers": [], "bad_lines": [],
           "unknown_commits": []}
    if not f.exists():
        res["error"] = "no note"
        return res
    text = f.read_text(encoding="utf-8")
    for p in sorted(set(re.findall(r"\b((?:runs|routines|fortran)/[\w./-]+?\.(?:json|py|f|md|jsonl|gz|txt))", text))):
        if not (ROOT / p).exists():
            res["missing_paths"].append(p)
    nums = evidence(name)
    blob = json.dumps([srv.get_trial_summary(name), srv.get_ablation(name)] +
                      [srv.get_ledger(r) for r in srv.get_trial_summary(name)["ledgers"]])
    full = {h[:7] for h in re.findall(r"[0-9a-f]{40}", blob)} | set(re.findall(r'"git_commit": "([0-9a-f]{7})"', blob))         | set(re.findall(r'(?:before_rev|after_rev)": "([0-9a-f]{7,})"', blob))
    for h in sorted(set(re.findall(r"(?=[0-9a-f]*\d)(?=[0-9a-f]*[a-f])[0-9a-f]{7}", text))):
        if h not in full and not re.search(r"\d{8}T", h):
            res["unknown_commits"].append(h)
    prose = re.sub(r"```.*?```", "", text, flags=re.S)
    prose = re.sub(r"(?:runs|routines|fortran)/[\w./-]+|\b\d{8}T\d{6}Z\b|\b[0-9a-f]{7}\b|\bseed\s*\d+|\bn\s*=?\s*\d+|line \d+", "", prose)
    for m in NUM.finditer(prose):
        tok = m.group(0)
        after = prose[m.end():m.end() + 2]
        sig = len(re.sub(r"[^0-9]", "", tok.split("e")[0].lstrip("-0.")))
        if "%" in after or sig >= 4 or "e" in tok.lower() or (re.fullmatch(r"-?\d{3,}", tok) and sig >= 3):
            x = float(tok)
            if not matches(x, tok.lstrip("-"), nums | {abs(v) for v in nums}):
                res["unmatched_numbers"].append(tok + ("%" if "%" in after else ""))
    for m in re.finditer(r"([\w/.]*\.(?:f|py))?[^\n]{0,60}?\bline[s]? (\d+)[^\n`]{0,120}?(?:\n[^\n`]*){0,3}?```[a-z]*\n(.*?)```", text, flags=re.S | re.I):
        path, n, block = m.group(1), int(m.group(2)), m.group(3)
        cand = [c for c in re.findall(r"((?:fortran/slatec|routines)/\w+\.(?:f|py))", text[max(0, m.start() - 200):m.end()])]
        fpath = ROOT / (cand[-1] if cand else "")
        if not cand or not fpath.is_file():
            res["bad_lines"].append(f"line {n}: no cited file to check")
            continue
        lines = fpath.read_text(encoding="utf-8").splitlines()
        want = [b.strip() for b in block.splitlines() if b.strip()]
        window = [l.strip() for l in lines[max(0, n - 2):n + 1]]
        if not want or not any(w in window or any(w in x for x in window) for w in want):
            res["bad_lines"].append(f"{cand[-1]} line {n} is {lines[n - 1].strip()!r}, note quotes {want[:1]}" if n <= len(lines)
                                    else f"{cand[-1]} has no line {n}")
    res["ok"] = not (res["missing_paths"] or res["unmatched_numbers"] or res["bad_lines"] or res["unknown_commits"])
    return res


if __name__ == "__main__":
    out = [check(n) for n in sys.argv[1:]]
    print(json.dumps(out, indent=1))
    sys.exit(0 if all(r.get("ok") for r in out) else 1)

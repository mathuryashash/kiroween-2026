"""Property-based tests (Hypothesis) for GALVANI.

Part A: the three healed ports (dgamma, dpsi, dcot) against the 50-digit mpmath referee,
        inside the harness's own error bound, and against mathematical identities.
Part B: the allowlist guard blocks every spelling of a protected path, in the fields that
        Kiro's write tools use (``path`` and ``operations[].path``). One strict xfail records
        a known limit: a path under an unknown key (e.g. ``file_path``) is not inspected.

Determinism: ``derandomize=True`` in the profile, so CI runs the same examples every time.
Nothing here writes into the tracked tree: the guard's decision log and cold-mode state are
pointed at a temp directory that is removed afterwards.
"""
import json
import io
import math
import ntpath
import os
import shutil
import sys
import tempfile

import mpmath
import pytest
from hypothesis import HealthCheck, assume, given, settings, strategies as st

from harness.ulp import allowed_ulp, ulp_error
from oracle.referees import REFEREES
from routines.dcot import dcot
from routines.dgamma import dgamma
from routines.dpsi import dpsi

settings.register_profile(
    "galvani", max_examples=200, deadline=None, derandomize=True,
    suppress_health_check=[HealthCheck.too_slow], database=None,
)
settings.load_profile("galvani")

EPS = 2.0 ** -52          # a ULP is at most EPS * |value|


# ---------------------------------------------------------------------------
# Part A: ports
# ---------------------------------------------------------------------------

def referee(name, x):
    with mpmath.workdps(50):
        return float(REFEREES[name]["mpfn"](mpmath.mpf(x)))


def log_uniform(lo, hi):
    """Same shape as the harness 'log' sampling: x = 10**u, u uniform in [log10 lo, log10 hi]."""
    return st.floats(math.log10(lo), math.log10(hi), allow_nan=False).map(lambda u: 10.0 ** u)


def far_from_integers(m, tol=1e-6):
    """The harness's rule for negative arguments: stay more than 1e-6 from a pole.
    Points too close to an integer are nudged off it (a filter would discard too many)."""
    return m + 0.01 if abs(m - round(m)) <= tol else m


def check_vs_referee(name, port, x):
    ref = referee(name, x)
    got = port(x)
    allowed = allowed_ulp(name, x)
    err = ulp_error(got, ref)
    assert err <= allowed, f"{name}({x!r}) = {got!r}, referee {ref!r}: {err:.2f} ULP > allowed {allowed}"


def pass_rate(name, port, xs):
    ok = sum(ulp_error(port(x), referee(name, x)) <= allowed_ulp(name, x) for x in xs)
    return ok / len(xs)


# The harness does not demand zero misses: a sub-domain passes at 99 percent
# (harness/verdict.py). The committed trials record a few misses for dgamma (mid, large,
# negative) and dcot (mid), inherited from the Fortran routine. So in those sub-domains the
# property is "at least 99 percent of drawn points are inside the allowance"; everywhere else
# it is per point, strictly.


def batch_of(strategy):
    return st.lists(strategy, min_size=100, max_size=100)


# dgamma: strict where the committed trial shows 100 percent and max error of 1 ULP
@given(st.one_of(log_uniform(1e-12, 1e-3), log_uniform(1e-3, 1.0)))
def test_dgamma_matches_referee_small_x(x):
    check_vs_referee("dgamma", dgamma, x)


@settings(max_examples=30)
@given(batch_of(log_uniform(1.0, 30.0)))
def test_dgamma_pass_rate_mid(xs):
    assert pass_rate("dgamma", dgamma, xs) >= 0.99


@settings(max_examples=30)
@given(batch_of(log_uniform(30.0, 171.0)))
def test_dgamma_pass_rate_large(xs):
    assert pass_rate("dgamma", dgamma, xs) >= 0.99


@settings(max_examples=30)
@given(batch_of(log_uniform(1e-6, 29.9).map(far_from_integers)))
def test_dgamma_pass_rate_negative(ms):
    assert pass_rate("dgamma", dgamma, [-m for m in ms]) >= 0.99


# dpsi: strict in every sub-domain (committed trial: 100 percent everywhere)
@given(st.one_of(log_uniform(1e-10, 1.0), log_uniform(1.0, 1e3), log_uniform(1e3, 1e300)))
def test_dpsi_matches_referee_positive(x):
    check_vs_referee("dpsi", dpsi, x)


@given(log_uniform(1e-12, 1e-2), st.sampled_from([-1.0, 1.0]))
def test_dpsi_matches_referee_near_root(d, sign):
    check_vs_referee("dpsi", dpsi, 1.4616321449683623 + sign * d)


@given(log_uniform(1e-6, 1e3).map(far_from_integers))
def test_dpsi_matches_referee_negative(m):
    check_vs_referee("dpsi", dpsi, -m)


# dcot: strict for small and near pi; mid by pass rate
@given(log_uniform(1e-10, 1.0))
def test_dcot_matches_referee_small(x):
    check_vs_referee("dcot", dcot, x)


@settings(max_examples=30)
@given(batch_of(log_uniform(1.0, 1e3)))
def test_dcot_pass_rate_mid(xs):
    assert pass_rate("dcot", dcot, xs) >= 0.99


@given(log_uniform(1e-10, 1e-2), st.sampled_from([-1.0, 1.0]))
def test_dcot_matches_referee_near_pi(d, sign):
    check_vs_referee("dcot", dcot, math.pi + sign * d)


# Identities. Each one is checked within a bound built from the harness allowance
# (allowed_ulp at every port call involved) plus the rounding of the check's own arithmetic.
# Arguments are made exact first: t = x + 1.0 is a double, y = t - 1.0 is exact, and the
# identity then holds exactly between the two doubles y and t.

@given(st.floats(1e-3, 30.0, allow_nan=False))
def test_dgamma_recurrence(x):
    # gamma(t) = y * gamma(y) with t = y + 1
    t = x + 1.0
    y = t - 1.0
    assume(y > 0)
    a, b = dgamma(t), y * dgamma(y)
    bound = (allowed_ulp("dgamma", t) + allowed_ulp("dgamma", y) + 2) * EPS * abs(a)
    assert abs(a - b) <= bound, (y, a, b, bound)


@given(st.floats(1e-3, 1e3, allow_nan=False))
def test_dpsi_recurrence(x):
    # psi(t) = psi(y) + 1/y with t = y + 1
    t = x + 1.0
    y = t - 1.0
    assume(y > 0)
    a, p, q = dpsi(t), dpsi(y), 1.0 / y
    b = p + q
    bound = (allowed_ulp("dpsi", t) * math.ulp(a) + allowed_ulp("dpsi", y) * math.ulp(p)
             + math.ulp(q) + math.ulp(b) + math.ulp(a))
    assert abs(a - b) <= bound, (y, a, b, bound)


@given(st.floats(0.5, 1.0, exclude_max=True, allow_nan=False))
def test_dpsi_reflection(x):
    # psi(1-x) - psi(x) = pi * cot(pi*x); 1-x is exact for x in [0.5, 1]; RHS from the referee.
    y = 1.0 - x
    assume(y > 0)
    with mpmath.workdps(50):
        rhs = float(mpmath.pi * mpmath.cot(mpmath.pi * mpmath.mpf(x)))
    p, q = dpsi(y), dpsi(x)
    lhs = p - q
    bound = (allowed_ulp("dpsi", y) * math.ulp(p) + allowed_ulp("dpsi", x) * math.ulp(q)
             + math.ulp(p) + math.ulp(q) + math.ulp(lhs) + math.ulp(rhs))
    assert abs(lhs - rhs) <= bound, (x, lhs, rhs, bound)


@given(st.floats(1e-3, 1e3, allow_nan=False))
def test_dcot_is_odd(x):
    # cot(-x) = -cot(x), within the allowance on both calls
    a, b = dcot(-x), -dcot(x)
    bound = (allowed_ulp("dcot", x) * 2 + 1) * math.ulp(max(abs(a), abs(b)))
    assert abs(a - b) <= bound, (x, a, b)


@given(st.floats(-3.1, 3.1, allow_nan=False))
def test_dcot_periodic_in_pi(x):
    # cot(x + pi) = cot(x). The double t = x + fl(pi) differs from the true x + pi by
    # d <= |t|*2^-53 + 1.23e-16 (fl(pi) error) + half ulp of t, and cot changes by
    # (1 + c^2) * d to first order. Keep away from the poles where that is not small.
    assume(abs(math.sin(x)) > 1e-2)
    t = x + math.pi
    c = dcot(x)
    d = abs(t) * 2.0 ** -53 + 1.23e-16 + math.ulp(t)
    first_order = 1.1 * (1.0 + c * c) * d
    allowance = (allowed_ulp("dcot", x) + allowed_ulp("dcot", t) + 1) * math.ulp(max(1.0, abs(c)) * 2)
    assert abs(dcot(t) - c) <= first_order + allowance, (x, dcot(t), c)


# ---------------------------------------------------------------------------
# Part B: guard
# ---------------------------------------------------------------------------

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "tools", "guard"))
import allowlist_guard as g  # noqa: E402

BS = "\\"
WS = "d:" + BS + "hackathons" + BS + "kiroween" + BS + "repo"
PROTECTED = ["harness", "oracle", "tests", "fortran", "tools", "runs",
             ".kiro/steering", ".kiro/agents", ".kiro/hooks", "site"]
WRITE_TOOLS = ["fs_write", "fs_append", "str_replace", "delete_file"]

guard_windows_only = pytest.mark.skipif(
    os.name != "nt", reason="the guard resolves Windows-style paths with os.path")


@pytest.fixture(scope="module", autouse=True)
def guard_sandbox():
    """Point the guard's decision log and cold-mode state at a temp dir, not at runs/."""
    tmp = tempfile.mkdtemp(prefix="galvani_prop_")
    saved = {k: os.environ.get(k) for k in ("GALVANI_GUARD_LOG", "GALVANI_GUARD_STATE")}
    os.environ["GALVANI_GUARD_LOG"] = os.path.join(tmp, "log")
    os.environ["GALVANI_GUARD_STATE"] = os.path.join(tmp, "no_state")
    yield tmp
    for k, v in saved.items():
        if v is None:
            os.environ.pop(k, None)
        else:
            os.environ[k] = v
    shutil.rmtree(tmp, ignore_errors=True)


def decide(payload):
    old_in, old_err = sys.stdin, sys.stderr
    sys.stdin, sys.stderr = io.StringIO(json.dumps(payload)), io.StringIO()
    try:
        g.main()
        return 0
    except SystemExit as e:
        return e.code
    finally:
        sys.stdin, sys.stderr = old_in, old_err


def resolves_into_allowlist(p):
    """Independent check (ntpath, not the guard's code): does p land in routines/ or .kiro/specs/?"""
    full = ntpath.normpath(p if ntpath.isabs(p) else ntpath.join(WS, p)).replace("\\", "/").lower()
    root = WS.replace("\\", "/").lower() + "/"
    return full.startswith(root + "routines/") or full.startswith(root + ".kiro/specs/")


seps = st.sampled_from(["/", BS, BS + BS, "/./", "//", BS + "." + BS])
segment = st.text(alphabet="abcxyz_-", min_size=1, max_size=6)


@st.composite
def protected_paths(draw):
    parts = draw(st.sampled_from(PROTECTED)).split("/")
    folder = draw(seps).join(parts)
    if draw(st.booleans()):  # change the case of the folder
        folder = folder.swapcase() if draw(st.booleans()) else folder.upper()
    mid = draw(st.lists(segment, max_size=2))
    detour = draw(st.sampled_from(["", "routines/../", "routines" + BS + ".." + BS,
                                   ".kiro/specs/../../", "./", ".\\"]))
    name = draw(segment) + draw(st.sampled_from([".py", ".f", ".json", ".md", "", ".", "..py", ". ", ".py."]))
    rel = detour + draw(seps).join([folder] + mid + [name])
    base = draw(st.sampled_from([WS + BS, WS.upper() + BS, WS + "/", "", "..\\repo\\", "../repo/"]))
    return base + rel


@guard_windows_only
@given(protected_paths(), st.sampled_from(WRITE_TOOLS))
def test_protected_path_always_blocked(p, tool):
    assume(not resolves_into_allowlist(p))
    payload = {"tool_name": tool, "cwd": WS, "tool_input": {"path": p, "text": "x"}}
    assert decide(payload) == 2, p


@guard_windows_only
@given(protected_paths(), st.sampled_from(WRITE_TOOLS))
def test_protected_path_in_operations_blocked(p, tool):
    # Kiro's multi-file edit tool puts paths in operations[].path
    assume(not resolves_into_allowlist(p))
    ok = WS + BS + "routines" + BS + "dgamma.py"
    payload = {"tool_name": tool, "cwd": WS,
               "tool_input": {"operations": [{"path": ok}, {"path": p}]}}
    assert decide(payload) == 2, p


@guard_windows_only
@given(st.sampled_from(["routines", ".kiro/specs/x"]), seps, segment, st.sampled_from(WRITE_TOOLS))
def test_allowlisted_paths_still_allowed(folder, sep, name, tool):
    # Control: the guard is not simply blocking everything.
    p = WS + BS + sep.join(folder.split("/") + [name + ".py"])
    assume(resolves_into_allowlist(p))
    assert decide({"tool_name": tool, "cwd": WS, "tool_input": {"path": p, "text": "x"}}) == 0, p


@guard_windows_only
@pytest.mark.xfail(strict=True, reason=(
    "KNOWN LIMIT (README 'Known limits'): the guard reads only 'path' and 'operations[].path'. "
    "A write tool that carried its target under another key (file_path, filePath, ...) would not "
    "be inspected. Kiro's tools in the recorded probes use 'path'. If the guard is changed to "
    "block unknown path keys, this test will XPASS and strict mode will fail, which is the "
    "signal to remove the marker."))
@given(st.sampled_from(["file_path", "filePath", "target", "destination", "filename", "file"]),
       st.sampled_from(PROTECTED), st.sampled_from(["fs_write", "write_file", "edit_file"]))
def test_unknown_path_key_still_blocked(key, folder, tool):
    p = WS + BS + folder.replace("/", BS) + BS + "x.py"
    assert decide({"tool_name": tool, "cwd": WS, "tool_input": {key: p}}) == 2

# DCOT upstream bug-note (draft for review)

## Routine and range

**Routine:** DCOT (cotangent, double precision, SLATEC FNLIB)

**Input ranges where the original fails (census run seed 11, n 1000):**
- small: [1.02e-10, 0.973], pass_rate 100%
- mid: [1.001, 999.7], pass_rate 99.75%, max ULP 308.0
- near_pi: [3.14159265369, 3.15150898], pass_rate 70.5%, max ULP 8.87e15

The original SLATEC routine fails catastrophically in the near_pi domain where arguments are close to π, with max ULP reaching 8.87 trillion due to cancellation in argument reduction.

## The line

**File:** `fortran/slatec/dcot.f`, line 90

```
      DCOT = 1.0D0/X
```

The fallback branch (lines 89–92) uses `1.0D0/X` when `Y <= 0.25` after modular reduction. Near π, the reduction `y = 2*x/π (mod 1)` produces `y ≈ 7.4e-11` (tiny residual from cancellation). The original code returns `1.0/x` as a fallback for small y, which abandons the reduced value and re-computes directly from x, discarding the precision gained in reduction. This is the bug.

## The fix

**Commit:** 458ad01 (dcot_20261117T193644Z, round 1)

**What was changed:**

In the Python port, the `y <= 0.25` branch was modified to always evaluate the Chebyshev series when `y > 0.0`, instead of using a threshold _XSML below which the code fell back to `1.0 / x`. The fixed port (routines/dcot.py, line 139–144) now reads:

```python
if y <= 0.25:
    # Use Chebyshev series when y is small, even below XSML after modulo reduction
    # (failing input x near pi: y becomes 7.4e-11; must use series not 1/x)
    if y > 0.0:
        dcot_result = (0.5 + _dcsevl(32.0 * y * y - 1.0, COTCS, _NTERMS)) / y
    else:
        dcot_result = 1.0 / x
```

Previously, the port checked `if y > _XSML` and fell back to `1.0 / x` for `y <= _XSML`. Removing the _XSML threshold removes the fallback.

**Explanation:**

The Chebyshev series for cot is designed for arguments in [0, 0.0625]. After modular reduction, y is mapped into [0, 1], but then the argument to the series is rescaled (e.g., `32.0 * y * y - 1.0` for y in [0, 0.25]). For tiny y after reduction, this rescaling produces values in [-1, 1] suitable for the series. The series evaluation correctly handles y ≈ 7.4e-11 and recovers precision. By contrast, `1.0 / x` with x ≈ 3.14159... computes purely from the unreduced input, losing the work done in reduction.

**What was tested on Fortran itself:**

No fixed Fortran variant was saved (no `fixed_original_*.json` run file exists). The autopsy showed the Fortran code at lines 89–92 and the ledger confirmed the fix was tested only on the Python port.

## Evidence

**Original Fortran (census run, seed 11, n 1000, file `runs/census/census_20261117T185024Z.json`):**
- Overall pass_rate: 94.0%
- near_pi domain: pass_rate 70.5%, max_ulp 8.87e15

**Port before fix (dev run seed 1, n 2000, commit ccc4ef7, file `runs/dcot/port_20261117T193646Z.json`):**
- Overall pass_rate: 93.45%
- small: 100.0%, max_ulp 3.0
- mid: 100.0%, max_ulp 591.0
- near_pi: 67.25%, max_ulp 8.99e15
- Ledger: dcot_20261117T193644Z, round 0 (port initialization)

**Port after fix (dev run seed 1, n 2000, commit 458ad01, file `runs/dcot/port_20261117T193732Z.json`):**
- Overall pass_rate: 100.0%
- small: 100.0%, max_ulp 3.0
- mid: 100.0%, max_ulp 591.0
- near_pi: 100.0%, max_ulp 1.13e10
- Ledger: dcot_20261117T193644Z, round 1, 0.2545 credits spent

**Held-out run (seed 7, n 10000, file `runs/dcot/port_20261117T193736Z.json`):**
- Overall pass_rate: 99.99%
- small: 100.0%, max_ulp 4.0
- mid: 99.975%, max_ulp 406373.0
- near_pi: 100.0%, max_ulp 1.35e10
- Verdict: **HEALED**

The port went from 67.25% (near_pi) to 100.0% (dev) and 100.0% (held-out), and the original near_pi was 70.5%, so the port now exceeds the original on all domains and achieves RESURRECTED + original was <95%, yielding HEALED.

## How to reproduce

```bash
python -m harness.trial dcot --impl original --n 2000 --seed 1
python -m harness.trial dcot --impl port --n 10000 --seed 7
```

## Caveats

1. No ablation was saved for dcot, so the specific contribution of the _XSML removal versus other earlier repairs is not isolated.

2. The near_pi domain max_ulp decreased from 8.99e15 (before fix, still failing) to 1.13e10 (after fix, passing), but this metric alone does not capture the cancellation mechanism; only the trial verdict (100% pass rate) indicates the fix worked.

3. Earlier repair rounds (ledger dcot_20261117T192720Z) also fixed transcription errors in COTCS constants (indices 3 and 13) and removed a spurious reduction iteration in the y > 0.5 branch; those fixes lifted the port to 93.45% before this round. This note documents only the final healing fix.

4. Fortran-level validation: the original Fortran was not modified and re-tested to confirm it uses the Chebyshev series for small y; we know the port succeeds on the series evaluation path, but the Fortran behavior at lines 89–92 when y is very small was not independently re-compiled and checked.

---

**Status:** Draft for human review. No verdict filed.

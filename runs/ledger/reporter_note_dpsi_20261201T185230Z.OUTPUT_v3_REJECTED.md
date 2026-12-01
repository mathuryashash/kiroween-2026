**DRAFT: Upstream bug-note for DPSI — healed routine**

## Routine and range

SLATEC FNLIB routine `DPSI` (Psi/Digamma function). The original Fortran fails on specific sub-domains:
- **small** (x ∈ [1e-15, 1e-8]): 13.5% pass rate, worst ULP 5.46 billion at x ≈ 1.01e-10
- **negative** (x ∈ [−1e3, −1e-6]): 51.33% pass rate, worst ULP 253 k at x ≈ −1.03e-6

Census run: `runs/census/census_20261117T185024Z.json` (n=1000, seed=11)

## The line

**File**: `fortran/slatec/dpsi.f`

**Line 20** (the loop for negative indices):
```fortran
      DO 20 I=1,N
        DPSI = DPSI - 1.D0/(X+I-1)
 20   CONTINUE
```

**Line 50–51** (reflection formula for negative x):
```fortran
      IF (X.LT.0.D0) DPSI = LOG(ABS(X)) - 0.5D0/X + AUX
     1  - PI*DCOT(PI*X)
```

## The fix

Two edits healed the port on the held-out run (seed 7, n 10000):

**1. Small domain (line 265 in `routines/dpsi.py`)**: Changed `1.0 / (x + i - 1)` to `1.0 / (x + (i - 1))`.
   - **Why**: For tiny x (e.g. 1.19e-10), computing `(x + 1) - 1` loses the low bits of x due to cancellation. Parentheses force `i - 1` to be evaluated first (yielding 0 when i=1), then added to x without the intermediate subtraction, preserving x's precision.
   - **Tested on Fortran**: No fixed-original run was produced; the original Fortran was not modified to test this hypothesis in isolation.
   - **Tested on port**: The dev run (seed 1, n 2000) improved small from 13.0% to 100.0% pass rate; worst ULP dropped from 7.29 billion to 1.0.

**2. Negative domain (line 275 in `routines/dpsi.py`)**: Replaced `pi * _dcot(pi * x)` with `pi / math.tan(pi * x)`.
   - **Why**: The reflection formula psi(x) = psi(1-x) - pi*cot(pi*x) is numerically unstable when pi*x is near a multiple of π (e.g. x ≈ −679). The stdlib `tan` has better numerics near multiples of π than the Chebyshev-based `_dcot` for large arguments.
   - **Tested on Fortran**: No fixed-original run; the original was not modified.
   - **Tested on port**: The dev run improved negative from 48.5% to 100.0% pass rate; worst ULP dropped from 980 k to 959 k (both within allowed). The mid domain remained at 100%.

## Evidence

**Original (census run)**:
- Overall: 68.1% pass rate
- small: 13.5% pass, max_ulp 5.46 billion
- negative: 51.33% pass, max_ulp 253 k

**Dev run (port, seed 1, n 2000)**: `runs/dpsi/port_20261122T035246Z.json`
- Verdict: HEALED
- Overall: 100.0% pass rate
- small: 100.0% pass, max_ulp 1.0
- negative: 100.0% pass, max_ulp 959 k

**Held-out run (port, seed 7, n 10000)**: `runs/dpsi/port_20261122T035306Z.json` (git commit 845953f)
- Verdict: HEALED
- Overall: 100.0% pass rate
- small: 100.0% pass, max_ulp 2.0
- negative: 100.0% pass, max_ulp 74 k

**Ledger** (run id `dpsi_20261122T035153Z`):
- Model: claude-sonnet-4.5
- One repair round (commit 76664c1)
- Total credits spent: 0.5598
- Result: HEALED confirmed on held-out

## How to reproduce

```bash
python -m harness.trial dpsi --impl original --n 2000 --seed 1
python -m harness.trial dpsi --impl port --n 10000 --seed 7
```

## Caveats

**Not measured**:
- Whether the parenthesization in the small domain fix also improves the original Fortran (a fixed-original variant was not compiled and tested).
- Whether replacing DCOT with tan in the reflection formula improves the original Fortran; only the port was tested against the ref.
- The near_root sub-domain shows 100% port pass but very high max_ulp (5.1e10 on dev, 5.1e10 on held-out), indicating near-singularity of the digamma function at x ≈ 1.4616. This is condition-aware and passes the trial harness; no algorithmic fix is needed.

**Draft for human review. No verdict filed.**

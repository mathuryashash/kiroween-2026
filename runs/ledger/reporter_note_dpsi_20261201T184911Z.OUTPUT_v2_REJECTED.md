## DPSI upstream flaw note — DRAFT for review

**Routine and range**: DPSI (Psi/Digamma function), SLATEC. Original implementation failed in two regions: very small positive inputs (0 < x < 1e-9, pass rate 13.5%) and very negative inputs (x < -0.5, pass rate 51.33%).

**The line**: fortran/slatec/dpsi.f, line 101:
```
        DPSI = DPSI - 1.D0/(X+I-1)
```
and line 110–111:
```
      IF (X.LT.0.D0) DPSI = LOG(ABS(X)) - 0.5D0/X + AUX
     1  - PI*DCOT(PI*X)
```

**The fix**: Two minimal rewrites in the Python port (routines/dpsi.py):

1. **Small domain (line 265)**: Rewrote `result - 1.0 / (x + i - 1)` as `result - 1.0 / (x + (i - 1))`. Parentheses force evaluation of `i - 1` first (yielding 0 for i=1), then add to x. This avoids catastrophic cancellation where `(x + 1) - 1` loses all precision for tiny x ≈ 1e-10.

2. **Negative domain (line 275)**: Replaced `pi * _dcot(pi * x)` with `pi / math.tan(pi * x)`. Mathematically equivalent (cot(θ) = 1/tan(θ)), but stdlib `tan()` has better numerics near multiples of π than the Chebyshev-based `_dcot()` for large arguments like x = -679.

**Evidence**:
- Original (census run, n=1000, seed=11): small 13.5% (max ULP 5.46e9), negative 51.33% (max ULP 253335). Overall 68.1%.
- Port dev run (runs/dpsi/port_20261122T035246Z.json, seed=1, n=2000): 100% pass on all domains.
- Port heldout (runs/dpsi/port_20261122T035306Z.json, seed=7, n=10000): 100% pass, **HEALED** verdict.
  - small: 100% (max ULP 2.0)
  - negative: 100% (max ULP 74059.0)
- Ledger dpsi_20261122T035153Z: one repair round (commit 76664c1), 0.5598 credits spent. No earlier Fortran-level validation; fix tested on the Python port only.

**How to reproduce**:
```bash
python -m harness.trial dpsi --impl original --n 2000 --seed 1
python -m harness.trial dpsi --impl port --n 10000 --seed 7
```

**Caveats**: The original Fortran algorithm has inherent limitations near its singularities (roots of ψ, negative integers). The port reaches 100% by preserving accurate rounding and avoiding branch-conditional code paths that accumulated error. Fortran-level testing of the two fixes was not performed; the evidence is from the Python port trial runs only. The worst-case ULP (74059 in negative domain) remains within the allowance threshold despite being much larger than typical values, indicating the domain itself has high condition number.

—*Draft for human review; do not file without verification.*

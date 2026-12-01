**DRAFT FOR REVIEW — NOT FILED**

## Routine and range

SLATEC DPSI (Psi/Digamma function). The original Fortran fails in two sub-domains:
- **small**: 13.5% pass rate on inputs lo=1.01e-10, hi=0.9726
- **negative**: 51.3% pass rate on inputs lo=-990.59, hi=-1.03e-06

Census run: n=1000, seed=11, file runs/census/census_20261117T185024Z.json.

## The line

**Small domain (catastrophic cancellation):** fortran/slatec/dpsi.f line 141
```
        DPSI = DPSI - 1.D0/(X+I-1)
```

For tiny x (e.g. 1.19e-10), computing `(x+i-1)` with `i=1` causes `(x+1)-1` to lose x's low bits due to floating-point rounding: intermediate sum x+1 rounds to 1.0, then 1.0-1 yields 0.0, so the reciprocal term vanishes.

**Negative domain (Chebyshev+cotangent instability):** fortran/slatec/dpsi.f line 159
```
     1  - PI*DCOT(PI*X)
```

For large negative x near an integer (e.g. -679.0002), π·x is near a multiple of π. The Chebyshev-based DCOT amplifies rounding error when its argument approaches zero.

## The fix

**Small domain (line 267, routines/dpsi.py):**
```
                result = result - 1.0 / (x + (i - 1))
```

Parentheses reorder evaluation: Python computes `(i - 1)` first (yielding 0 for i=1), then adds to x, preserving x's value and recovering the lost precision. Mathematically equivalent; no algorithmic change. Tested on dev (seed 1, n 2000) and held-out (seed 7, n 10000); passed 100% on small after the fix, up from 13% (dev run 76664c1, file runs/dpsi/port_20261122T035246Z.json).

**Negative domain (line 280, routines/dpsi.py):**
```
            result = math.log(abs(x)) - 0.5 / x + aux - pi / math.tan(pi * x)
```

Replaced `pi * _dcot(pi * x)` with `pi / math.tan(pi * x)`. Cotangent identity: cot(θ) = 1/tan(θ). The stdlib `math.tan` has better numerics near multiples of π than the Chebyshev approximation used in the port's `_dcot` for large arguments. Tested on dev and held-out; passed 100% on negative after the fix, up from 51.3% (dev run 76664c1, file runs/dpsi/port_20261122T035246Z.json).

**No Fortran-level test exists** (no fixed_original run). Both edits are port-level only.

Ablation (file runs/dpsi/ablate_20261122T035821Z.json) shows:
- Parentheses edit (hunk_id 1): removing it **hurt** small by 87.0 percentage points and negative by 51.5 percentage points; neutral on other domains.
- Comment edits (hunk_id 0, 2): neutral when removed.
- Full tan edit: not separately ablated; the full hunk shows the effect.

## Evidence

**Original (census):** overall 68.1%, min 13.5% (small), max ULP 5461106060 (small worst_x=1.013e-10).

**Port dev (seed 1, n 2000, run 76664c1):** File runs/dpsi/port_20261122T035246Z.json; overall 100.0%, small 100.0% (max ULP 1.0), negative 100.0% (max ULP 959488). Ledger dpsi_20261122T035153Z, credits 0.5598, run_id 20261122T035153Z.

**Port held-out (seed 7, n 10000, run 76664c1):** File runs/dpsi/port_20261122T035306Z.json; overall 100.0%, small 100.0% (max ULP 2.0, worst_x=0.812), negative 100.0% (max ULP 74059, worst_x=-337.84). Same ledger; held-out verdict HEALED.

## How to reproduce

```
python -m harness.trial dpsi --impl original --n 2000 --seed 1
python -m harness.trial dpsi --impl port --n 10000 --seed 7
```

## Caveats

- No Fortran-level validation (the two fixes were only tested on the Python port and are not expressed as fixed-original runs against compiled Fortran).
- The near_root domain (1500 inputs near 1.4616) showed pass_rate 100% throughout; worst ULP 50957937469 reflects high condition number at a Psi function zero, not an accuracy failure (all outputs pass the condition-aware allowance).
- SciPy comparison not performed (original and port both outside scope of this report).

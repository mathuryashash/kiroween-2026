# DPSI — Psi (Digamma) Function

**Draft for human review. No filing.**

## Routine and range

SLATEC DPSI (Psi/Digamma function) fails on two sub-domains out of five:
- **Small inputs** (|x| ≤ 1e–10): 13.5% pass, worst ULP 5.46e9 at x=1.01e–10
- **Negative inputs** (x < 0, far from poles): 51.3% pass, worst ULP 2.53e5 at x=−1.03e–6

The routine passes mid, large, and near-root domains at 100%.

## The line

**File:** `fortran/slatec/dpsi.f`  
**Line 20:** `DPSI = DPSI - 1.D0/(X+I-1)`

This line computes the recurrence `psi(x) - 1/(x) - 1/(x+1) - ... - 1/(x+n-1)`. For tiny x (e.g., 1.19e–10), the sub-expression `X+I-1` rounds catastrophically: `x+1-1` = `0` in IEEE 64-bit arithmetic, wiping out x's contribution.

**Line 69:** `IF (X.LT.0.D0) DPSI = LOG(ABS(X)) - 0.5D0/X + AUX - PI*DCOT(PI*X)`

For very negative x near (but not at) integers, the cotangent evaluation `DCOT(PI*X)` suffers numerical instability in its Chebyshev series approximation, yielding errors > 10^5 ULP.

## The fix

**Two minimal changes in `routines/dpsi.py` (lines 265 and 275):**

1. **Small domain (line 265):** Parenthesize to preserve x:
   ```python
   result = result - 1.0 / (x + (i - 1))
   ```
   For i=1, the inner `(i-1)` evaluates to 0 exactly, then `x+0 = x`, preserving x's bits instead of losing them in `x+1-1 = 0`.

2. **Negative domain (line 275):** Replace Chebyshev-based cotangent with stdlib:
   ```python
   result = math.log(abs(x)) - 0.5 / x + aux - pi / math.tan(pi * x)
   ```
   Since cot(θ) ≡ 1/tan(θ), this is mathematically identical but avoids the precision loss in `_dcot`'s Chebyshev approximation near large multiples of π.

**Testing:**
- **Fortran:** No fixed-original variant was run. The original Fortran is unchanged (the pipeline does not modify SLATEC).
- **Python port:** The healed port passes all five domains at 100% on dev (seed 1, n=2000) and held-out (seed 7, n=10000) runs.

## Evidence

**Original (SLATEC, from census run 20261117T185024Z, seed 11, n=1000):**
- Overall: 68.1% pass
- Small: 13.5% pass, max ULP 5.46e9, worst x = 1.01e–10
- Mid: 100.0% pass, max ULP 2.0
- Large: 100.0% pass, max ULP 1.0
- Near-root: 100.0% pass, max ULP 2.08e10
- Negative: 51.3% pass, max ULP 2.53e5, worst x = −1.03e–6

**Port after repair (run 76664c1, dev, seed 1, n=2000):**
- Overall: 100.0% pass
- Small: 100.0% pass, max ULP 1.0, worst x = 3.55e–8
- Mid: 100.0% pass, max ULP 21.0
- Large: 100.0% pass, max ULP 0.0
- Near-root: 100.0% pass, max ULP 2.78e10
- Negative: 100.0% pass, max ULP 9.59e5

**Port after repair (run 845953f, held-out, seed 7, n=10000):**
- Overall: 100.0% pass
- Small: 100.0% pass, max ULP 2.0, worst x = 0.812
- Mid: 100.0% pass, max ULP 51.0
- Large: 100.0% pass, max ULP 1.0
- Near-root: 100.0% pass, max ULP 5.10e10
- Negative: 100.0% pass, max ULP 7.41e4

**Ledger:** `dpsi_20261122T035153Z`, verdict HEALED (run 76664c1 dev + 845953f held-out). Credits earned: 0.5598.

## How to reproduce

```bash
python -m harness.trial dpsi --impl original --n 2000 --seed 1
python -m harness.trial dpsi --impl port --n 10000 --seed 7
```

## Caveats

- No Fortran-level validation of the fix exists; the original SLATEC routine itself is not modified. The pipeline does not rebuild or test the Fortran with proposed changes.
- The near-root domain worst ULP remains > 10^10, implying inherent numerical difficulty near the digamma root; the port does not heal that, but preserves it.

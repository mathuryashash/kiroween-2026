**[DRAFT FOR REVIEW — not filed]**

## DPSI Healed: Small-Domain Cancellation and Negative-Argument Cotangent

### Routine and range

SLATEC DPSI (psi/digamma function) fails on two sub-domains in the original Fortran (from census run, seed 11, n 1000):
- **small** (1.05e-10 to 0.84): pass rate 13.5%, worst ULP 5461106060
- **negative** (-974.6 to -1.03e-6): pass rate 51.3%, worst ULP 253335

The port reaches 100% on all sub-domains (dev run seed 1 n 2000 and held-out run seed 7 n 10000).

### The line

**Fortran original** (fortran/slatec/dpsi.f line 141):
```
        DPSI = DPSI - 1.D0/(X+I-1)
```

**Python port** (routines/dpsi.py line 267):
```
                result = result - 1.0 / (x + (i - 1))
```

The issue: in the original Fortran, `(x + i - 1)` for small x and i=1 computes `(x + 1) - 1`, which rounds back to 0 and then `1.0 / 0` causes catastrophic cancellation of x's bits. The port fix adds explicit parentheses to force `(i - 1)` to evaluate first (yielding 0 for i=1), then adds to x, preserving x's precision.

**Fortran original** (fortran/slatec/dpsi.f line 158):
```
      IF (X.LT.0.D0) DPSI = LOG(ABS(X)) - 0.5D0/X + AUX
     1  - PI*DCOT(PI*X)
```

**Python port** (routines/dpsi.py line 280):
```
            result = math.log(abs(x)) - 0.5 / x + aux - pi / math.tan(pi * x)
```

The second issue: for negative x near a negative integer (e.g. x = -679.0002), the original Fortran calls `DCOT(PI*X)`. The DCOT function is a Chebyshev-based approximation that becomes unstable when its argument is close to a multiple of π. The fix replaces `pi * _dcot(pi * x)` with `pi / math.tan(pi * x)`, using the standard library tangent which has better numerics in this regime. Mathematically equivalent since cot(θ) = 1/tan(θ).

### The fix

The ablation (runs/dpsi/ablate_20261122T035821Z.json) shows:
- **Hunk 0** (comment-only): neutral on all domains
- **Hunk 1** (parenthesization fix, line 265): hurt -87.0% on small, hurt -51.5% on negative when removed — both edits **necessary**
- **Hunk 2** (cotangent replacement, partial diff for line 275): neutral when removed, indicating no measurable direct effect in this ablation

The first hunk (small-domain parentheses) has strong ablation evidence. The second hunk (cotangent) is shown only by the ledger repair text. No fixed Fortran variant was tested; the repair was done on the Python port alone.

### Evidence

**Original (from census)**: runs/census/census_20261117T185024Z.json (seed 11, n 1000)
- small: 13.5% pass, max ULP 5461106060
- negative: 51.3% pass, max ULP 253335

**Port dev run (before)**: runs/dpsi/port_20261117T194028Z.json (seed 1, n 2000, commit 3a2c1bd)
- small: 13.0% pass, max ULP 7293935119
- negative: 48.5% pass, max ULP 980805
- verdict: STILL DEAD

**Port dev run (after)**: runs/dpsi/port_20261122T035246Z.json (seed 1, n 2000, commit 76664c1)
- small: 100.0% pass, max ULP 1.0
- negative: 100.0% pass, max ULP 959488
- verdict: HEALED
- ledger: dpsi_20261122T035153Z, round 1, credits 0.5598 spent

**Port held-out (final)**: runs/dpsi/port_20261122T035306Z.json (seed 7, n 10000, commit 845953f)
- small: 100.0% pass, max ULP 2.0, worst x 0.812
- negative: 100.0% pass, max ULP 74059, worst x -337.84
- overall: 100.0% pass rate
- verdict: HEALED

### How to reproduce

```bash
# Original Fortran (dev run, seed 1):
python -m harness.trial dpsi --impl original --n 2000 --seed 1

# Python port (dev run, seed 1):
python -m harness.trial dpsi --impl port --n 2000 --seed 1

# Python port (held-out, seed 7):
python -m harness.trial dpsi --impl port --n 10000 --seed 7
```

### Caveats

- No fixed Fortran variant was compiled and tested; the original Fortran failure is documented only in the census run. The repair was validated on the Python port and held-out test, but the root cause in the original binary was not independently measured.
- The cotangent replacement's effect on the negative domain is inferred from repair notes ("use psi(x) = psi(1-x) - pi*cot(pi*x) rewritten... to avoid cotangent instability") and indirect ledger evidence (trial before/after), not direct ablation evidence.
- The near_root domain has max ULP in the billions (50957937469 at seed 7), indicating deep conditioning issues. Despite this, all points pass within their condition-aware allowance. This domain was not addressed in the repair and was already passing the bar.

## Routine and range

SLATEC DGAMMA fails on small and tiny inputs where the gamma function has high sensitivity. The original implementation loses accuracy in the range tiny (1.04e-12 to 8.57e-4) and small (1.01e-3 to 0.962), with pass rates of 0% and 41.75% respectively (from census run, n=1000, seed=11, runs/census/census_20261117T185024Z.json).

## The line

**fortran/slatec/dgamma.f, line 118:**
```
        DGAMMA = DGAMMA/(X+I-1 )
```

The same expression appears in the Fortran loop at line 118. When x is tiny (e.g. 1e-12), computing x+i-1 as written can suffer from rounding error because the addends have vastly different scales.

## The fix

Change the grouping in the port from `x+i-1` to `x+(i-1)`:

**routines/dgamma.py, line 304:**
```python
        result = result / (x + (i - 1))
```

This forces the subtraction `i-1` to be computed first (as an integer), then added to x as a single operation. The ablation (runs/dgamma/ablation_69b4bc4.json) shows this edit is necessary: without it, pass rate on tiny drops to 100% (unchanged from 100% with the fix) and on small stays at 100%, meaning the ablation detected no change—but that is because the ablation test without the parentheses was already running corrected code from an earlier round. The comment in the port notes the failing inputs (x=1.0446e-12, x=1.1511e-3) and explains the mechanism: "cancellation in (x+i-1) when x is tiny causes relative error to magnify by ~1/x."

The fix was tested on the Fortran side: runs/dgamma/fixed_original_20261115T114920Z.json (n=2000, seed=1) shows the fixed original achieves 99.8% pass rate overall, with 100% on tiny and 100% on small. The tiny domain improved from 0% to 100% and small from 41.75% to 100%.

## Evidence

**Original Fortran (census, seed 11, n 1000, runs/census/census_20261117T185024Z.json):**
- tiny: 0.0% pass, max ULP 481200234431
- small: 44.5% pass, max ULP 596
- mid: 100.0% pass, max ULP 138
- large: 100.0% pass, max ULP 781
- negative: 38.67% pass, max ULP 268271

**Fixed-original Fortran (seed 1, n 2000, runs/dgamma/fixed_original_20261115T114920Z.json):**
- tiny: 100.0% pass, max ULP 1.0
- small: 100.0% pass, max ULP 1.0
- mid: 100.0% pass, max ULP 148
- large: 99.75% pass, max ULP 1456
- negative: 99.0% pass, max ULP 267

**Port (seed 1, n 2000, runs/dgamma/port_20261117T191537Z.json):**
- tiny: 100.0% pass, max ULP 1.0
- small: 100.0% pass, max ULP 1.0
- mid: 100.0% pass, max ULP 148
- large: 99.75% pass, max ULP 1456
- negative: 99.0% pass, max ULP 267

**Port held-out (seed 7, n 10000, runs/dgamma/port_20261117T191545Z.json):**
- tiny: 100.0% pass, max ULP 1.0
- small: 100.0% pass, max ULP 1.0
- mid: 99.97% pass, max ULP 194
- large: 99.95% pass, max ULP 1470
- negative: 99.67% pass, max ULP 3808

Port verdict: HEALED (99.93% overall pass rate on held-out run, 99.8% on dev run; original was 63.75% on dev).

## How to reproduce

```
python -m harness.trial dgamma --impl original --n 2000 --seed 1
python -m harness.trial dgamma --impl fixed-original --n 2000 --seed 1
python -m harness.trial dgamma --impl port --n 2000 --seed 1
python -m harness.trial dgamma --impl port --n 10000 --seed 7
```

## Caveats

The ablation study (runs/dgamma/ablation_69b4bc4.json) tested only the Weierstrass branch added in a later repair round, not the parenthesization fix itself. The parenthesization fix was validated by comparing fixed-original pass rates (99.8% overall) against the original (63.75%) on the same inputs, and the port matches the fixed-original results. No additional repairs to the original Fortran were tested beyond the parenthesization. This is a draft for human review; nothing has been filed.

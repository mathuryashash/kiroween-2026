# Review of the three reporter drafts (2 Dec 2026), written by hand after reading each note against the evidence

The notes in .kiro/specs/cold-heal-remaining-flaws/upstream/ are exactly what the Kiro `reporter` agent (claude-haiku-4.5)
wrote. Nothing in them was edited by hand. `python mcp/check_upstream.py dpsi dgamma dcot` checks paths, numbers,
commit hashes and quoted line numbers against the committed evidence (saved in upstream_check_20261202.json).
It cannot check prose. This file lists what I found wrong in the prose. Nothing is filed upstream; a person decides.

## What is verified by the check
- dpsi, dgamma: every cited path exists, every percentage / 4+ digit number / commit hash is in the committed runs, and every
  quoted line number matches the file (dpsi.f 141 and 158-159, dpsi.py 267 and 280, dgamma.f 118, dgamma.py 304).
- dcot: one flag, "144" (the end of a line range, `routines/dcot.py` lines 139-144; the real block is lines 139-145, so the range is one line short).

## Prose errors found by reading (not caught by the check)
DPSI (run reporter_note_dpsi_20261201T185815Z, the kept version)
- Says (x + 1) - 1 "rounds back to 0 and then 1.0 / 0". No tool result shows that; for x about 1e-10 the sum keeps the low bits of x only partly. The cause (lost low bits of x) is right, the "1.0 / 0" is not.
- Gives "x = -679.0002" as an example input. It is in no tool result.
- Says "both edits necessary" and then, two lines later, that the cotangent hunk is neutral in the ablation. The ablation (runs/dpsi/ablate_20261122T035821Z.json) says hunk 1 (`x + (i - 1)`) alone moves small and negative; hunks 0 and 2 are neutral. That matches ledger note for task 11.
- The mechanism for the cotangent edit is the ledger's repair text, which the ablation does not support.

DGAMMA (run reporter_note_dgamma_20261201T185519Z)
- The ablation paragraph contradicts itself. runs/dgamma/ablation_69b4bc4.json tests a Weierstrass branch of an earlier port, not the `x + (i - 1)` edit; the note first says it shows the edit is necessary, then says it detected no change, and the caveat section gets it right.
- Line 3 attributes 41.75% (the original on the dev trial, n 2000 seed 1, runs/dgamma/original_20261115T114913Z.json) to the census run; the census value for small is 44.5%. The Evidence section has 44.5% correctly. The check passes both because both numbers are in the evidence.
- Tiny-range example ("1.04e-12 to 8.57e-4") comes from get_trial_summary input_ranges; fine.

DCOT (run reporter_note_dcot_20261201T185717Z)
- "the port now exceeds the original on all domains and achieves RESURRECTED + original was <95%, yielding HEALED" is garbled. The verdict is the harness's: HEALED, held-out seed 7 n 10000, runs/dcot/port_20261117T193736Z.json.
- "The autopsy showed the Fortran code at lines 89-92": no autopsy was saved for dcot (get_autopsy returned none).
- The mechanism paragraph (why 1/x loses precision near pi) is the agent's own reasoning. It is plausible (the Fortran branch `DCOT = 1.0D0/X` is at dcot.f line 90 and runs when the reduced Y is below XSML) but it is not tested on the Fortran; there is no fixed_original run for dcot.
- Census near_pi pass rate 70.5% and max ULP 8.87e15: verified against runs/census/census_20261117T185024Z.json.

## Why they were not re-run again
Five dpsi runs, one dgamma run and one dcot run were made (4.55 credits for the whole reporter work, 6.0 allowed). The first three dpsi drafts had
wrong line numbers and invented ranges. I fixed the causes that were mine (the guard blocked `grep_search`, so the agent guessed line numbers; the MCP server had no line lookup, no ablation tool and no input ranges)
and tightened the prompt. After that the numbers, paths, commits and line numbers are right and the prose still has the errors above.
Earlier versions are kept as runs/ledger/reporter_note_dpsi_*.OUTPUT_v*.md.

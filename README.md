# GALVANI: Kiro resurrects 1980s Fortran, then stands trial

Entry for [Kiroween 2026](https://kiroween.devpost.com/) by Yashash Mathur.

## For judges: start here

GALVANI has Kiro port 1980s SLATEC FNLIB Fortran special functions to Python, then makes every port stand trial against the compiled original and a 50-digit mpmath referee. The trial found that 6 of the 36 original routines are wrong in some input range.

**Result:** Kiro healed three of them (DGAMMA, DCOT, DPSI) on 10,000 held-out inputs. Two (DGAMR, DLNGAM) stayed dead with both Haiku and Sonnet. The sixth, DERF, is a known bug I did not attempt. About 40 Kiro credits in total, all in `runs/`.

**For:** people porting old numerical Fortran to Python or C, who need to know whether the port is right and whether the original was.

- Live site, no login: https://mathuryashash.github.io/kiroween-2026/ (try DGAMMA 1e-12 under "Re-run it yourself")
- Kiro files: `.kiro/agents/resurrector.json` and `reporter.json`, `.kiro/hooks/`, `.kiro/steering/` (5 files), `.kiro/specs/cold-heal-remaining-flaws/`
- Kiro use: Kiro CLI only, headless, with two custom agents and one read-only MCP server. No IDE, Web, Crew or powers in this repo. Other AI coding agents (Hermes Agent with Claude models) wrote much of the harness, site and tests; Kiro did every port and repair.

**Try it in 2 minutes** (Python 3.13, gfortran on PATH, `pip install -r requirements.txt`):

```bash
python -m harness.trial dgamma --impl original --n 2000 --seed 1   # the original fails the tiny range
python -m harness.trial dgamma --impl port --n 2000 --seed 1       # Kiro's port passes it
python -m harness.loop dgamr --dry-run                              # prints the prompt Kiro would get; no Kiro call
```

## The story

Old numerical Fortran still runs underneath a lot of science. When people rewrite it, by hand or with AI, they can fix real bugs, but they can also quietly break the maths. A faithful port of a wrong original is still wrong.

GALVANI is an experiment: let an AI agent translate routines from SLATEC FNLIB, a public-domain Fortran library of special functions from the 1980s, into plain Python. Then give every port a trial against the compiled original and an independent 50-digit referee (mpmath). Never trust the agent's work without evidence.

## Results

Three routines healed (DGAMMA, DCOT, DPSI). Two stayed dead (DGAMR, DLNGAM) even after the loop tried both Haiku and Sonnet with the agent running in a cold sandbox.

**Live demo:** https://mathuryashash.github.io/kiroween-2026/ (no login needed)

**Repository:** https://github.com/mathuryashash/kiroween-2026 (public, MIT license)

## What "healed" means

The trial runs a routine on thousands of seeded random inputs, split into ranges (tiny, small, mid, large, negative, near pi, etc.). Errors are measured in ULPs, units in the last place. Each routine gets a verdict:

- **RESURRECTED**: passes in every range
- **UNDEAD**: close, but not quite
- **STILL DEAD**: fails
- **HEALED**: the original Fortran itself fails a range, and Kiro's port fixes it while keeping everything else equal

## The heals

**DGAMMA (gamma function)**: healed.
The original fails 100% of tiny inputs. The loop `DGAMMA = DGAMMA/(X+I-1)` computes `(x + 1) - 1`, which throws away most of x's digits just before dividing by it. At x = 1e-12 the original is off by about 728 billion ULPs. Kiro's fix: `x + (i - 1)` (the integer part first). On 10,000 held-out inputs: tiny range 0% → 100%, max 1 ULP. ✓ [runs/dgamma/port_20261117T191545Z.json](runs/dgamma/port_20261117T191545Z.json)

**DCOT (cotangent)**: healed.
Near multiples of pi, the original fails 28% of the time (72% pass rate). The last loop run fixed it in one round, 0.25 credits. Near-pi range: 72% → 100%. The loop was tuned on DCOT (three earlier loop runs, 2.10 credits, ended STILL DEAD), so this is not a cold test. ✓ [runs/dcot/port_20261117T193736Z.json](runs/dcot/port_20261117T193736Z.json)

**DPSI (digamma)**: healed on the second try.
The original fails 87% for small x (13% pass rate). Cold run 1 (Haiku, frozen loop): Kiro tried two rounds, the first made two ranges worse and the loop undid it, and the second changed nothing useful. The autopsy had pointed at line 265, `x + i - 1`, the same flaw as DGAMMA, and Kiro didn't act on it. STILL DEAD. ✗ [runs/ledger/dpsi_20261117T193921Z.json](runs/ledger/dpsi_20261117T193921Z.json)

Cold run 2: Nothing in the exam changed, nothing in Kiro's prompt changed except the commit hash. Only the model changed, from Haiku to Sonnet (the plan from day one). Sonnet read only its own file and made two edits: the same `x + (i - 1)` fix for the small range, and `pi / math.tan(pi * x)` in place of the Chebyshev cotangent for the negative range. The held-out trial agreed. Small range 13.1% → 100%, negative range 51.6% → 100%, one round, 0.56 credits. ✓ [runs/ledger/dpsi_20261122T035153Z.json](runs/ledger/dpsi_20261122T035153Z.json) + ablation [runs/dpsi/ablate_20261122T035821Z.json](runs/dpsi/ablate_20261122T035821Z.json)

## The ones that stayed dead

**DGAMR (reciprocal gamma)** and **DLNGAM (log-gamma)** both build on DGAMMA. Under cold conditions (agent touches only its own port, sees no other ports or specs), neither healed.

**Haiku runs** (frozen loop, tag `loop-frozen-2`):
- DGAMR: 51% pass rate after 3 repair rounds, 1.26 credits total (0.9355 + 0.3289 in the two ledgers). The agent named the `x + i - 1` line every round but edited something else instead.
- DLNGAM: SyntaxError in the port (Fortran's spaces inside numbers were copied to Python as-is). Disqualified before any repair round could run. 0.55 credits.

**Sonnet runs** (same frozen loop, once each, same inputs):
- DGAMR: 38% pass rate after 4 repair rounds, 4.60 credits total. Sonnet found a real bug (AINT vs floor sign flip) but mistyped coefficients from the Fortran DATA tables account for the rest of the gap.
- DLNGAM: 54.65% pass rate after 2 repair rounds, 3.13 credits total. Three GAMCS coefficients were mistyped; the Python itself was valid.

The write-up is in [runs/COLD_TEST_HAIKU_VS_SONNET.md](runs/COLD_TEST_HAIKU_VS_SONNET.md).

Both models found the right line and both left it alone. Neither attempted the fix that worked in DGAMMA and DPSI. Part of that is the exam: no cold run reached the stage where the prompt says "now beat the original"; they all stayed stuck on "matches the original." That's honest feedback about what happens when you freeze the evidence after one failure.

## How I built it (and how I used Kiro)

**Kiro CLI, headless.** Every port and repair is a headless run on `claude-haiku-4.5` by default (Sonnet 4.5 for the routines Haiku couldn't fix). Full credit ledger in [runs/credits.jsonl](runs/credits.jsonl): about 40.3 credits total: 36.50 in that file (4.72 of it the reporter agent's runs on 2 Dec) plus 3.85 from the DCOT and DPSI loop ledgers in runs/ledger/.

**Custom agents.** The `resurrector` agent (.kiro/agents/resurrector.json) has no shell, only read and write tools, and permission rules that lock it into its own port files and `.kiro/specs/`. A second agent, `reporter` (.kiro/agents/reporter.json), writes drafts of upstream bug notes for the healed routines into `.kiro/specs/cold-heal-remaining-flaws/upstream/`. It reads the committed evidence through a small read-only MCP server (`mcp/galvani_mcp.py`: no write tool, no shell), and its own fail-closed hook (`mcp/reporter_guard.py`) lets it read only runs/, routines/ and fortran/ and write only those notes. The drafts have the right numbers and line numbers (checked by `mcp/check_upstream.py`) but some wrong explanations, listed in runs/ledger/upstream_review_20261202.md, so none has been filed. Eleven reporter runs on Haiku cost 4.72 credits.

**Guards and hooks.** On day 0 I tested whether the agent could cheat. A permission rule blocked the file write, but the same edit through PowerShell went straight through. So I added a fail-closed PreToolUse guard (tools/guard/allowlist_guard.py) that blocks any write outside the allowlist with exit code 2. Next cheat probe: all 4 forbidden attempts blocked, no shell to try. The exam stayed clean.

**Steering docs.** Five docs in .kiro/steering/ (all `inclusion: always`): Fortran translation rules, the exact ULP metric and pass rule, what GALVANI is, the toolchain, and project rules. Kiro and the judge read the same numbers.

**Spec-driven development.** The cold-test stage is a Kiro spec (.kiro/specs/cold-heal-remaining-flaws/). Requirements, design, and task list. Kiro wrote the first draft and a revision, both committed exactly as written. I checked it against the code; the draft marked done features that don't exist. The final spec only marks a task done when it names the commit that does it.

**Property-based testing.** The trial runs thousands of seeded random inputs per range. No range is shown to the agent in advance, so it can't memorise inputs. The held-out seed was never used for tuning. This caught things unit tests would have missed. On top of that, tests/test_properties.py has 18 Hypothesis property tests with a fixed seed (about 15 seconds): the healed DGAMMA, DPSI and DCOT ports against the 50-digit referee within the harness's ULP allowance, identities such as gamma(x+1) = x gamma(x), and the guard fuzzed with many spellings of protected paths. Putting the old DGAMMA line back makes two of them fail. One strict xfail records the guard's known limit (a path under an unknown key).

**The loop.** `python -m harness.loop <routine>` sends Kiro the trial report, a precision autopsy (the same code run in double and in 60 digits, showing where digits are lost), and a transcription check on copied constants. Each repair is split into separate edits, and each edit is tried on its own. A round that makes any range worse is undone. History is never rewritten.

**Model choice.** Auto model ran 9.2–9.4 credits per port. Haiku ran 0.22–0.50 and found the same fixes, so the loop defaults to haiku and moves up only when it gets stuck.

**What I didn't use:** the resurrector has no MCP server and no shell. Fewer tools was the point: a tool that runs the trial would let it see the answers. No IDE, Web, Crew or powers.

## Why this matters

- An AI agent can find real bugs in old code. On DGAMMA and DPSI, Kiro fixed a flaw in the original. On DCOT, the loop found and healed it in one round.
- An AI agent can't be trusted without a trial. The cold DGAMR and DLNGAM runs show the agent reading the right line and not acting on it. The evidence was not the problem (it named the line). On DPSI, changing only the model (Haiku to Sonnet) was enough. On DGAMR and DLNGAM it was not: Sonnet also failed. The lesson is about where to spend effort: no cold run reached the stage where the prompt says "now beat the original", so the agent kept treating the flaw as something to copy.
- A bigger model is expensive and not always better. Sonnet spent 4× as many credits as Haiku (7.73 against 1.81). On DGAMR it scored lower (38.05% against 51.00%); on DLNGAM Haiku's port did not parse and Sonnet's scored 54.65%. Its reasoning was better (it found a real bug Haiku never found), but it made more errors copying numbers. For porting legacy numeric code, constants need mechanical verification, not a smarter model.
- Every claim on this site links to its source. The goal is to be honest: some routines healed, some stayed dead, and the ones that stayed dead tell you something about the limits of the setup.

## Built with

- Kiro CLI (headless agent; 3.2.1 when installed on 12 Nov, it updates itself)
- Python 3.13 (port code, test harness)
- mpmath (50-digit referee)
- gfortran (GCC 16, original Fortran compilation)
- pytest (test suite)
- Pyodide (in-browser Python)
- GitHub Actions (site build)
- GitHub Pages (live site)

## Setup

Python 3.13, gfortran (GCC 16 used here) and `pip install -r requirements.txt` (mpmath, numpy, scipy, pytest). The harness finds gfortran on PATH, or set `GALVANI_FC` to the full path of the compiler. The repair loop also needs a Kiro CLI login; everything else runs without one.

The guard hooks in `.kiro/` call `py -3`, the Windows Python launcher. On Linux or macOS change that to `python3` before running the agent: Kiro blocks a tool call only when the hook exits with code 2, so a hook command that fails to start lets the call through.

## Testing

No login needed. Open https://mathuryashash.github.io/kiroween-2026/

1. **Flaw ledger**: the originals that fail and Kiro's pass rates on 10,000 held-out inputs.
2. **Each routine card**: original Fortran line next to Kiro's fix, spot checks computed at build time, links to run files.
3. **Re-run it yourself**: type a number, press "Run in my browser" (Pyodide loads ~10 MB once). Good test inputs: DGAMMA 1e-12, DCOT 3.14159265, DPSI 1e-7.
4. **Census**: all 36 originals tested, the 6 that fail, what happened to each.

**Local testing:**
```bash
pytest -q                    # 215 passed, 1 xfailed (the guard's known limit), about 5 minutes
python -m harness.trial dgamma --impl original --n 2000 --seed 1
python -m harness.trial dgamma --impl port --n 2000 --seed 1
python -m harness.loop dgamr --dry-run  # print the round-1 prompt without calling Kiro
```

## Open questions

- DLNGAM and DGAMR ports carry their own literal copy of DGAMMA (decided by hand, task 7 of the spec). Should a cold run be allowed to see a healed DGAMMA, or is healing it again from scratch the right test?
- Would the prompt change that says "now beat the original" earlier, before the port matches every sub-domain, unstick the agent? The prompt and exam stayed frozen, so this is untested.
- Could a different kind of test (not "match the original" but "beat the 50-digit referee") have unstuck the agent earlier?

## Third-party code and data

The SLATEC FNLIB Fortran sources in `fortran/slatec/` were downloaded from netlib on 15-17 Nov 2026 (URLs and SHA-256 hashes in `fortran/slatec/SOURCES.md`). They are public domain and were not written for this entry. The ports in `routines/` are new work. mpmath (50-digit referee), numpy, scipy, hypothesis and pytest are installed from PyPI, not copied in. The site loads Pyodide from the jsDelivr CDN at run time.

Much of the harness, site, tests and docs were written with other AI coding agents (Hermes Agent running Claude models) under my direction. Every port and repair that the trials judge was done by Kiro.

## Known limits

- The guard reads file paths only from the `path` and `operations[].path` fields that Kiro's file tools used when I checked them (Kiro 1.4.154). A tool that put its path in a differently named field would not be checked.
- The anti-cheat claim rests on the day-0 probes and the guard's unit tests, not on a long adversarial campaign.

## License

MIT. See [LICENSE](LICENSE).

## Built during Kiroween 2026

Everything in this repository was written between 30 Oct 2026 (hackathon start) and 4 Dec 2026 (deadline). First commit: 12 Nov 2026 23:29 IST.

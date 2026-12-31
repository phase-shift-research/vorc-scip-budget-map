# Joint Time and Certificate-Size Budget Maps for Vorc vs SCIP on MIPLIB 2017

**Author:** Kenji Sato (phase-shift-research (independent)) · X: [@ks_iq404](https://x.com/ks_iq404)  
**Date:** 2026-12-31  
**License:** MIT (code, see `LICENSE`), CC BY 4.0 (text, tables, and JSON results including 5 rescued-instance entries, see `LICENSE-DATA.txt`)  
**Upstream data:** Not redistributed here. Obtain `miplib_results.csv` from Zenodo `10.5281/zenodo.20057193` (MIT, 2026-05-06; `vorc-data-zenodo.tar.gz` SHA-256 `00e5b961a4c46680e14662fc19527f7e0ef4ba09d296d5734291a5bd001b93b4`, CSV SHA-256 `296939695a13a792c2d0c28ab655b25506c7024fda64d46a0f59c72c76b9d069`).

## Summary

On the 223 MIPLIB 2017 instances evaluated by Szeider (CP 2026, `LIPIcs.CP.2026.52`), SCIP's exact mode generates more proofs than Vorc (33 vs. 21; 28 vs. 21 passing the checker in the published log). We map certified pass counts across **joint** total time (solve + check) and certificate-size budgets:

1. **Under joint budgets, Vorc dominates a wide region.** At $T = 3{,}600$ s and size $\le 100$ MB, Vorc passes **20 vs. 9** (at 1 GB: **20 vs. 16**).
2. **Robust to the 5 rescued SCIP timeouts and zero checking time.** Even if the 5 `CHK_TIMEOUT` SCIP instances (`n5-3`, `neos-860300`, `ns1830653`, `piperout-08`, `piperout-27`, sizes **3.25–8.53 GB**) are rescued with SCIP checking time set to **0 seconds**, Vorc strictly beats SCIP at **every tested size boundary from 10 MB through 1.59 GB** at $T = 3{,}600$ s (and from **10 MB through 2.92 GB** at unlimited $T$; caps below the smallest passing certificate tie at `0:0`).
3. **Associated factor: a 159x median certificate-size gap.** Median passing certificate size (`statistics.median`) is **3.67 MB** (Vorc, `n = 21`) vs. **584.0 MB** (SCIP, `n = 28`, average of 14th and 15th values); maximum is **1.06 GB** vs. **9.36 GB**. (Note: these medians summarize different passing instance sets.)

## Selected Results ($T = 3{,}600$ s, Passing Count Vorc : SCIP)

| Scenario | 10MB | 50MB | 100MB | 500MB | 1GB | 5GB | Unlimited | Log-area share (Vorc : SCIP : Tie) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| Published log (`raw_1x`) | 16:4 | 20:6 | 20:9 | 20:14 | 20:16 | 20:21 | 20:21 | 61.1% : 3.2% : 35.7% |
| 5 rescued + 0s check (`rescued_0s_scip_chk_0.0x`) | 16:4 | 20:6 | 20:9 | 20:14 | 20:16 | 20:29 | 20:33 | 60.3% : 4.0% : 35.7% |

Log-area shares are computed on $[\min t, 3600\text{ s}] \times [\min s, 10\text{ GB}]$ (ties include `0:0` regions). All 6 scenarios agree in cell counts between brute-force scanning and a 2D integer prefix-sum implementation across **17,625 cells (0 mismatches)**.

## Reproduction

The script `code/analyze_vorc.py` uses **only the Python standard library**. After downloading and extracting `miplib_results.csv` from Zenodo `20057193`, verify its SHA-256 and run:

```bash
python3 code/analyze_vorc.py /path/to/miplib_results.csv
```

## Limitations

- Reanalysis of a single existing benchmark CSV (MIPLIB 2017, 223 instances); does not rerun SCIP with updated checker code (robustness is instead bounded via the 0-second checking-time lower bound).
- Both implementations reside in a single script file and share CSV loading; log-area shares and dominance boundaries are computed from implementation A only. `results/summary.json` contains aggregate results plus 5 rescued-instance summary records extracted from the MIT-licensed upstream CSV. Re-running does not auto-verify the input CSV SHA-256; verify it manually before running.

## Related Work

- Szeider, S. (2026). *VIPR Certificate Construction from Black-Box ILP Solvers* (`LIPIcs.CP.2026.52`, `doi:10.4230/LIPIcs.CP.2026.52`). Reports generation counts (21 vs. 33), 7 shared-instance size ratios, and the Zenodo `20057193` dataset with the September 2026 note on 5 `CHK_TIMEOUT` instances. Does not map the full joint (time, certificate-size) budget boundary.

## AI Assistance Disclosure

AI assistants (Antigravity Gemini Helium, OpenAI Codex, and Anthropic Claude) were used for literature search, code drafting, and independent pre-publication auditing. All aggregate numbers in `results/summary.json` are deterministically reproducible via `code/analyze_vorc.py`.

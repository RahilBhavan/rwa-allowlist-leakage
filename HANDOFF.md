# Reopened quality-loop handoff

Round five scored research commit `bbe322a` **8/10** ([record](docs/QUALITY.md)). This revision closes its agent-owned gaps: tests for every Flux guard and for the replay's log-window tiling, a corrected Flux draft (“owed by”), a ROADMAP that matches the repository, and a pinned depth ladder at $1m, $10m and $50m. The next step is the round-six independent review. Rahil chooses the public estimand, approves or declines the USDtb card and decides whether to post a draft. [Public repository](https://github.com/RahilBhavan/rwa-allowlist-leakage)

## DONE

- Reconstructed the floor, ceiling, exclusions and cutoff independently from the raw observations using Decimal arithmetic. The basket floor is **$4,907,248,681.91**, the cap is **$9,179,057,896.15** and their difference is **$4,271,809,214.24**. The BUIDL floor is **$975,383,966.17** and the USYC floor is **$2,375,813,697.24**. The original floor coverage remainder reproduces at **$1,350,866,876.34**. Crediting the verified Nest lots reduces it to **$1,347,050,929.41**. The direct upper share still rounds to **0.621997** at six decimal places and the custody-inclusive shortfall is zero. [Independent arithmetic check](tests/test_bound_reconstruction.py)
- Reapplied every concrete fault listed by the round-three reviewer. The prose says 24 survivors, but splitting the named behaviors into individual probes gives **25**. All 25 failed a behavioral assertion. The full test suite also covers old and new pin brackets, corrupted contract identities and periods, each replay comparison family, extra and missing logs, and a binding STBL net-deposit cap. [Mutation driver](tests/probe_round3.py)
- Pinned the two Nest share hooks, vault authority and Rooster market state. Both accepted simulated delivery of quoted shares to the test wallet. nTBILL is dust-only under the tested rule. nBASIS survived that filter. Direct backing is **$90.49m** or **$15.04m** after the dust filter. The direct range is **0.98%–62.20%**, leaving 5% unresolved. The companion lower bound is **6.78%** including Anchorage’s Solana and Aptos attestations or **2.67%** on pinned balances alone. [Nest evidence](docs/HOLDERS.md#plume-nest-access) · [Results](docs/RESULTS.md)
- Checked Flux’s five listed markets. Only fOUSG added borrowing power at the pin (92% collateral factor). The draft states one claim from the borrower read below. Reworked the threshold candidates around evidence and bridge or cross-fund overlap. Corrected the reach diagram’s Crypto Relief attribution. [Flux](docs/RESULTS.md#gated-collateral-and-open-lending) · [Candidates](docs/RESULTS.md#what-would-move-the-direct-verdict) · [Drafts](posts/DRAFTS.md)
- Preserved the public source URL, MIT license, card artifacts and existing quality records. The new public fixtures contain factual projections, hashes and publisher URLs. [Source register](docs/SOURCES.md) · [Checksums](evidence/SHA256SUMS)

- Read every fUSDC borrower at Ethereum block 26,093,737. 122 `Borrow` events from 16 accounts since fUSDC deployment; seven still owed **8,681,335.925905 USDC** (within 0.0022 USDC of `totalBorrows()`), and all seven had pledged only fOUSG, so **100%** of the debt sat with OUSG-pledging accounts. One account owed **97.6%**. This is attribution at the pin, not at origination. No published backing number changed. [Flux result](docs/RESULTS.md#gated-collateral-and-open-lending) · [Fixture](evidence/flux-borrowers-2026-09-30.json)
- Tested the Flux guards and the replay tiling. Corrupted copies now trip the code-before-first-block check, the code-type check, duplicate events, the `getAssetsIn` offset, snapshot and liquidity errors, 5 and 200 ppm debt gaps and a borrower in shortfall. The replay's ten groups must tile the scan with no hole, and an event on a group's last block must be compared. All 15 single-line mutants the round-five review described are killed (5 were). [Tests](tests/test_flux_borrowers.py)
- Quoted every priced route at $1m, $10m and $50m at the September pins (USD0, STBL USST, Nest nBASIS and nTBILL, plus the USDtb and frxUSD pools used for attribution). The USD0 pool reaches **$404k**, the STBL pool **$128k**, nBASIS **$894** and nTBILL **$60** at any of the three sizes. One trade reaches **$0.53m** of the **$15.04m** that survives the dust filter. No published backing number changed. Midas is not laddered (ETH input, no pinned ETH price). 34 read-only calls on Ethereum and Plume, and both block brackets, are in the replay. [Depth ladder](docs/RESULTS.md#depth-at-institutional-size) · [Fixture](evidence/depth-ladder-2026-09-30.json)
- Added a synthetic Nest boundary test: fee 99,999 against 100,000 pips, the highest fee over both quotes, and a quoted size worth $99.99 against $100. The two mutants round four found (`>=` to `>`, `max` to `min`) now fail. [Test](tests/test_kill_test.py)

## PARTLY DONE

- Compared November’s **1.325bn** Stellar trust-line units with **667.97m** September and **833.59m** October SEC shares. The top three addresses have no home domain and share a sponsor. The issuer list identifies neither those addresses nor the sponsor. **58.69%** describes a share of observed trust-line units only. The public evidence cannot resolve the transfer-agent accounting or allocate the September BENJI residual. [Stellar and SEC comparison](docs/HOLDERS.md#current-stellar-benji-and-solana-ustb)
- Identified the Crypto Relief donation wallet and confirmed control details for the Optimism BUIDL and Ethereum USYC Safes. Downstream backing remains open for all three, and the Optimism and USYC operators remain unidentified. [Safe evidence](docs/HOLDERS.md#pinned-safe-controls-and-operator-evidence)

## NOT DONE

- Complete September Stellar and Solana registers, beneficial-owner or fund-holder concentration, global bridge deduplication and pinned cross-asset look-through.
- Actual executed Nest swap volumes, a depth ladder for Midas, and Flux collateral at origination (not attempted; keyless archive reads could close it) and recovery value. The cited RPC calls are read-only quotes, balances, control reads and transfer simulations.
- Round six’s independent assessment. Rahil chooses the public estimand, approves or declines the USDtb card, and decides whether to post any draft.

## Reproduce the checks

Run from the project root. Use the workload gate described in the brief for the mutation batch, test matrix and live replay. Set `ROUND3_SCRATCH` to an existing task-owned disk directory for mutation copies and command outputs.

```sh
git diff --check
git diff --exit-code -- QUALITY.json docs/QUALITY.md LICENSE
sha256sum -c evidence/SHA256SUMS
TMPDIR="$ROUND3_SCRATCH" python3 -m unittest discover -s tests -v
TMPDIR="$ROUND3_SCRATCH" python3 tests/probe_round3.py --scratch "$ROUND3_SCRATCH"
python3 scripts/holder_audit.py
python3 scripts/kill_test.py
python3 scripts/flux_borrowers.py
python3 scripts/depth_ladder.py
python3 scripts/check_post_card.py
python3 scripts/verify_pdf_facts.py
python3 scripts/replay_evidence.py --workers 1
```

The final **78-test** offline suite passed on Python 3.10, 3.11, 3.12, 3.13 and 3.14. The 25 round-three mutation probes still all fail a behavioral assertion, and the 15 round-five mutants and 16 depth-ladder mutants are all killed. The public-tree check found 227 resolving relative links and no sensitive-text flags.

The full replay matched **1,099** distinct historical or source comparisons with no mismatch or error, including **251** in the market-controls fixture, **114** in the Flux borrower fixture (102 reads, two blocks and ten groups of 100 log windows) and **38** in the depth-ladder fixture (34 reads and four block checks). The source check verified **25** fixture hashes and **15** transcription comparisons against three hash-verified publisher PDFs. The original USDtb card checker also passed.

The narrowly scoped replay uses `--fixture pinned-market-controls-2026-09-30`. If a public RPC rate-limits a historical read, rerun the named read with `--read FIXTURE/LABEL`. The replay reports mismatches and errors separately. [Live replay and publisher verification](docs/METHOD.md#repair-fixtures-and-replay)

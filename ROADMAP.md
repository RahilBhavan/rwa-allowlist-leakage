# Roadmap: Allow-list leakage in tokenized Treasuries

Updated 2026-11-28 after the round-five repair. Planning only. Effort: S up to 3 days, M 1–2 weeks, L 3+ weeks.

**Current state.** A one-off snapshot at September 30, 2026 across five fund contracts. It finds $90.49M of fund units behind publicly quotable tokens ($15.04M without dust routes) and a direct range of 0.98%–62.20%, which leaves the 5% cutoff unresolved. Standard library only, with offline replay and checksums. Round 5 scored 8/10; its agent gaps are closed in the round-five repair (awaiting the round-six independent review): Flux attribution (all $8.68M owed by OUSG-pledging accounts at the pin), tests for the Flux guards and the replay tiling, the Nest dust boundary, the rounding wording, and a pinned depth ladder at $1m, $10m and $50m (one trade reaches about $0.53M of the $15.04M). Still open: Flux collateral at origination (not attempted; keyless archive reads could close it), complete September Stellar, Solana and Aptos registers, and Rahil's decisions.

**The bar.** RWA.xyz tracks 400+ tokenized assets across 70+ chains. Its data comes from 100+ issuers, it has an API, and it shows AUM, holders and yield ([platform overview](https://app.rwa.xyz/platform-overview), accessed 2026-11-28). It reports holders and supply, **not how much permissioned fund value reaches permissionless buyers through wrappers, vaults and DEX routes**. No public dataset found measures that over time.

## Single change that most raises the ceiling

Publish a **monthly leakage index**: the same method, re-run each month-end on every permissioned tokenized Treasury or money-market fund the keyless reads can cover, as a versioned CSV with a method version and a changelog. One number on one date becomes a time series others can cite, for example "leakage rose from X to Y after a new wrapper launched".

## Ranked features

| # | Feature | Impact | Effort | Needs |
|---|---|---|---|---|
| 1 | ~~Close Flux attribution, the dust-rule mutants and the rounding wording~~ Done (rounds 4 and 5). Open: Flux collateral at origination | 3 | S | No |
| 2 | Month-end re-run script, versioned dataset and changelog | 5 | M | Rahil approves any **scheduled** run (hub rule: no recurring automation unless requested) |
| 3 | Fund coverage: BENJI, USYC, WTGXX and other funds where keyless reads work | 4 | M | Some chains may need a paid archive RPC: flag before buying |
| 4 | ~~Institutional-size depth: quote ladders at $1M, $10M and $50M~~ Done for the September pin; extend to each new month | 4 | M | No |
| 5 | Static dashboard (time series, route map per fund) | 4 | S–M | Rahil approves publishing |
| 6 | Issuer right-of-reply log | 3 | S | Rahil sends any message |
| 7 | Dataset DOI for citation | 2 | S | Rahil's Zenodo account |

1. **Close review gaps (done).** Flux debt secured by OUSG is computed from the pinned reads, with boundary and guard tests and a replay that covers every log window. The README states the rounding direction. Origination attribution remains open.
2. **Month-end re-run.** *Build:* one command captures, pins block numbers, writes `data/index/YYYY-MM.csv` with hashes, and diffs against last month. *Proof:* re-running September from pins reproduces $90.49M exactly. Each new month's file verifies offline. The method version changes whenever a rule changes.
3. **Coverage.** *Proof:* every added fund lists its covered and uncovered chains. Coverage is shown as a share of each fund's supply, never hidden.
4. **Depth (September done).** `scripts/depth_ladder.py` reads pinned quotes at each size and reads "no fill" where a route cannot fill. The monthly index should carry the same ladder.
5. **Dashboard.** *Proof:* every chart value equals the CSV. The page makes zero third-party requests.
6. **Right of reply.** Send each issuer the result before publishing a new month that names it, and record replies verbatim.
7. **DOI.** One per release, so researchers can cite a fixed version.

## Non-goals

No legal opinion on securities or KYC status, no trading advice, and no claim about who actually holds the tokens beyond the addresses.

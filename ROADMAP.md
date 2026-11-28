# Roadmap: Allow-list leakage in tokenized Treasuries

Draft, 2026-11-28. Planning only; no repo edits. Effort: S up to 3 days, M 1–2 weeks, L 3+ weeks.

**Current state.** A one-off snapshot at September 30, 2026 across five fund contracts. It finds $90.49M of fund units behind publicly quotable tokens ($15.04M without dust routes) and a direct range of 0.98%–62.20%, which leaves the 5% cutoff unresolved. Standard library only, with offline replay and checksums. Independent review round 4 scored 9/10. Its open gaps: Flux borrower attribution (closable with keyless reads), two surviving mutants in the Nest dust rule, and lower bounds rounded down without saying so.

**The bar.** RWA.xyz tracks 400+ tokenized assets across 70+ chains. Its data comes from 100+ issuers, it has an API, and it shows AUM, holders and yield ([platform overview](https://app.rwa.xyz/platform-overview), accessed 2026-11-28). It reports holders and supply, **not how much permissioned fund value reaches permissionless buyers through wrappers, vaults and DEX routes**. No public dataset found measures that over time.

## Single change that most raises the ceiling

Publish a **monthly leakage index**: the same method, re-run each month-end on every permissioned tokenized Treasury or money-market fund the keyless reads can cover, as a versioned CSV with a method version and a changelog. One number on one date becomes a time series others can cite, for example "leakage rose from X to Y after a new wrapper launched".

## Ranked features

| # | Feature | Impact | Effort | Needs |
|---|---|---|---|---|
| 1 | Close Flux attribution, the dust-rule mutants and the rounding wording | 3 | S | No |
| 2 | Month-end re-run script, versioned dataset and changelog | 5 | M | Rahil approves any **scheduled** run (hub rule: no recurring automation unless requested) |
| 3 | Fund coverage: BENJI, USYC, WTGXX and other funds where keyless reads work | 4 | M | Some chains may need a paid archive RPC: flag before buying |
| 4 | Institutional-size depth: quote ladders at $1M, $10M and $50M | 4 | M | No |
| 5 | Static dashboard (time series, route map per fund) | 4 | S–M | Rahil approves publishing |
| 6 | Issuer right-of-reply log | 3 | S | Rahil sends any message |
| 7 | Dataset DOI for citation | 2 | S | Rahil's Zenodo account |

1. **Close review gaps.** *Proof:* Flux debt secured by OUSG is computed from the pinned Comptroller reads or explicitly bounded. New boundary tests kill both surviving mutants. The README states the rounding direction.
2. **Month-end re-run.** *Build:* one command captures, pins block numbers, writes `data/index/YYYY-MM.csv` with hashes, and diffs against last month. *Proof:* re-running September from pins reproduces $90.49M exactly. Each new month's file verifies offline. The method version changes whenever a rule changes.
3. **Coverage.** *Proof:* every added fund lists its covered and uncovered chains. Coverage is shown as a share of each fund's supply, never hidden.
4. **Depth.** *Proof:* pinned quotes at each size, with slippage. Where no route fills, the result reads "no fill", not zero leakage.
5. **Dashboard.** *Proof:* every chart value equals the CSV. The page makes zero third-party requests.
6. **Right of reply.** Send each issuer the result before publishing a new month that names it, and record replies verbatim.
7. **DOI.** One per release, so researchers can cite a fixed version.

## Non-goals

No legal opinion on securities or KYC status, no trading advice, and no claim about who actually holds the tokens beyond the addresses.

# Quality round 8 fixes

Addressed all 5 agent-owned gaps from the round-6 `QUALITY.json` review (`reviewed_head`: `d10c48efc1f65d328a904901912f209d05cb8e72`). Headline figures ($90.49m, $15.04m, 0.98%–62.20%, 6.78%, $0.53m) and `QUALITY.json` scores were not changed.

| Gap | Dimension | Owner | Commit | Summary |
| --- | --- | --- | --- | --- |
| 1 | code | agent | `31e5d42` | Asserted `inventory_reach_usd` to the cent for `usd0` ($404,392.57) and `stbl_usst` ($128,030.16) in `tests/test_depth_ladder.py`. Enforced Curve `coins(out_index)` output-token identity and `output_inventory` target/calldata checks in `scripts/depth_ladder.py` with corrupted-copy tests. Verified all 3 named mutants are killed. |
| 2 | answer | agent | `31e5d42` | Added the depth-ladder result clause ($0.53m reachable in one trade out of $15.04m surviving the dust filter) to the README lead sentence linking to `docs/RESULTS.md#depth-at-institutional-size`, and removed the duplicate sentence from the Reproduce paragraph. |
| 3 | completeness | agent | `31e5d42` | Pinned Chainlink ETH/USD at block 26,093,737 ($2,689.75076492) and laddered Midas mTBILL at $1m/$10m/$50m of ETH (all three revert with `NotEnoughLiquidity` -> `no fill`, $0 reach, PoolManager inventory $819 at the one-unit rate). Captured historical `getAssetsIn`, `getAccountSnapshot`, and `markets(address)` reads at all 12 Borrow blocks of the 7 accounts with debt at the pin: 11 of 12 borrows (99.9999% of originated principal and 99.9999% of pinned debt across 6 of 7 accounts) had `fOUSG` as sole pledged positive-factor market; only one $8.74 borrow at block 16,559,303 also held `fUSDC` while its collateral factor was 85%. Updated `evidence/SHA256SUMS`. |
| 4 | documentation | agent | `31e5d42` | Pinned USD0 Curve StableSwap-NG `fee()` (0.9 bps), `offpeg_fee_multiplier()` (5×, ceiling 4.5 bps), and `dynamic_fee(1, 0)` (1.04 bps) at block 26,093,737 and replaced "did not investigate why" in `docs/RESULTS.md` with the measured dynamic off-peg fee explanation. |
| 5 | post_kit | agent | `31e5d42` | Fixed subject-verb agreement in `posts/DRAFTS.md` Flux draft ("were owed" -> "was owed"). |

Non-agent gaps skipped: none (all 5 gaps in `QUALITY.json` were agent-owned).

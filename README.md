# Allow-list leakage in tokenized Treasuries

How much of five tokenized Treasury funds backed tokens buyers could acquire on public markets?

On September 30, 2026, five contracts held **$90.49 million** of fund units behind publicly quotable tokens. That puts the direct share between **0.98% and 62.20%** (lower bounds are rounded down), so the **5%** cutoff stays unresolved. It reaches at least **6.78%** only if USDtb’s bank reserves count, including Anchorage’s attested Solana and Aptos legs. [Direct test](docs/RESULTS.md#direct-contract-test) · [Custody sensitivity](docs/RESULTS.md#custody-inclusive-backing)

![Anchorage reported approximately $533 million of BlackRock’s BUIDL backing USDtb on September 30, 2026.](docs/figures/usdtb-buidl.png)

## Reproduce

Python 3.10 or newer, standard library only. The offline commands require no network or credentials.

```sh
sha256sum -c evidence/SHA256SUMS
python3 -m unittest discover -s tests -v
python3 scripts/holder_audit.py
python3 scripts/kill_test.py
python3 scripts/flux_borrowers.py
python3 scripts/depth_ladder.py
python3 scripts/check_post_card.py
```

The bounds measure economic backing under explicit supply and route assumptions. Fund ownership and primary redemption follow issuer terms. Incomplete registers and bridge mappings leave coverage open. Pinned quotes at $1m, $10m and $50m show the counted pools are shallow: one trade reaches about $0.53m of the $15.04m that survives the dust filter. [Depth ladder](docs/RESULTS.md#depth-at-institutional-size). [Method and live replay](docs/METHOD.md) · [Holder coverage](docs/HOLDERS.md) · [Redemption dependencies](docs/REACH.md) · [Sources and provenance](docs/SOURCES.md) · [Independent review history](docs/QUALITY.md)

Original code is [MIT-licensed](LICENSE). Third-party source material retains its own terms. [Public repository](https://github.com/RahilBhavan/rwa-allowlist-leakage)

## Roadmap

Where this study goes next and what each step needs: [ROADMAP.md](ROADMAP.md).

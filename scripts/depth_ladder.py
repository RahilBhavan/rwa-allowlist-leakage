"""Read the pinned quote ladder and state how much each priced route can deliver at size.

A route's reach at size S is its quoted output divided by its quoted output for one
unit of input: the input it would have cost at the one-unit price. That needs no
output decimals or NAV. A quote that reverts, returns zero or exceeds the pool's
own inventory is "no fill". Reach is capped by what the pool can deliver, so it
is an upper bound on what one trade of that size reaches, not a market price.
"""
from decimal import Decimal as D
import json
from pathlib import Path

if __package__:
    from .fetch_depth import LADDER_USD, OUTPUT, ROUTES, quote_call
    from .holder_audit import USUAL_TREASURY, pinned_read
    from .kill_test import load_revised_evidence
    from .review_evidence import MIDAS, NEST_ROUTES, STBL, abi_words, matching_pin
else:
    from fetch_depth import LADDER_USD, OUTPUT, ROUTES, quote_call
    from holder_audit import USUAL_TREASURY, pinned_read
    from kill_test import load_revised_evidence
    from review_evidence import MIDAS, NEST_ROUTES, STBL, abi_words, matching_pin

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = "pinned-market-controls-2026-09-30.json"
SMALL, *LARGE = LADDER_USD


def read_route(chain, name, route):
    """Return the validated ladder for one route: {usd: output_raw or None}, inventory_raw."""
    reads = chain["reads"]

    def word_of(label, index=0):
        row = reads[label]
        if "error" in row:
            return None
        return abi_words(pinned_read(chain, label, "eth_call", row["params"][0]))[index]

    outputs = {}
    for usd in LADDER_USD:
        label = f"{name}/quote_usd_{usd}"
        target, data = quote_call(route, usd)
        if reads[label]["params"][0] != {"to": target, "data": data}:
            raise ValueError(f"{label} is not the ladder quote for this route")
        output = word_of(label)
        outputs[usd] = output or None
    inventory = word_of(f"{name}/output_inventory")
    if outputs[SMALL] is None or inventory is None:
        raise ValueError(f"{name}: no one-unit quote or inventory")
    return outputs, inventory


def ladder(fixture, controls):
    ladders = {}
    for chain_name, chain in fixture["chains"].items():
        matching_pin(chain, controls[chain_name])
    for name, route in fixture["routes"].items():
        outputs, inventory = read_route(fixture["chains"][route["chain"]], name, route)
        rows = {}
        for usd in LARGE:
            output = outputs[usd]
            if output is not None and output > inventory:
                output = None  # the pool cannot deliver more than it holds
            reach = D(output) / D(outputs[SMALL]) if output is not None else None
            rows[usd] = {"output_raw": output, "reach_usd": reach,
                         "fill_ratio": reach / usd if reach is not None else None,
                         "status": "fill" if output is not None else "no fill"}
        reaches = [row["reach_usd"] for row in rows.values() if row["reach_usd"] is not None]
        ladders[name] = {"counted": route["counted"], "sizes": rows, "inventory_raw": inventory,
                         "best_reach_usd": max(reaches, default=D(0)),
                         "inventory_reach_usd": D(inventory) / D(outputs[SMALL])}
    return ladders


def load(directory=ROOT / "evidence"):
    fixture = json.loads((directory / OUTPUT).read_text())
    controls = json.loads((directory / CONTROLS).read_text())["chains"]
    return ladder(fixture, controls)


def depth_limited(ladders, positions, nest_shares, usd0_holder, stbl_holder):
    """Cap each laddered position at the most any single ladder quote reaches."""
    routes = {("USYC", "ethereum", usd0_holder.lower()): "usd0",
              ("OUSG", "ethereum", stbl_holder.lower()): "stbl_usst",
              **{("USTB", "plume", share.lower()): name for name, share in nest_shares.items()}}
    rows = []
    for position in positions:
        name = routes.get((position.fund, position.chain, position.holder.lower()))
        if name is None:
            continue
        reach = ladders[name]["best_reach_usd"]
        rows.append({"route": name, "position_usd": position.usd, "reach_usd": reach,
                     "capped_usd": min(position.usd, reach), "dust_only": position.dust_only})
    return rows


def summarize(rows):
    """Totals over laddered positions, all and without the dust-only routes."""
    kept = [row for row in rows if not row["dust_only"]]
    return {
        "laddered_position_usd": sum(row["position_usd"] for row in rows),
        "depth_limited_usd": sum(row["capped_usd"] for row in rows),
        "non_dust_laddered_position_usd": sum(row["position_usd"] for row in kept),
        "non_dust_depth_limited_usd": sum(row["capped_usd"] for row in kept),
    }


def main():
    ladders = load()
    _, positions, _ = load_revised_evidence(ROOT / "evidence")
    rows = depth_limited(ladders, positions, {name: route[0] for name, route in NEST_ROUTES.items()},
                         USUAL_TREASURY, STBL)
    print(json.dumps({
        "ladders": ladders, "depth_limited": rows, **summarize(rows),
        "not_laddered": {"midas_ethereum_usd": next(p.usd for p in positions if p.holder.lower() == MIDAS)},
    }, indent=2, default=str))


if __name__ == "__main__":
    main()

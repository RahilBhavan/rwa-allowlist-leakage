"""Read the pinned quote ladder and state how much each priced route can deliver at size.

A route's reach at size S is its quoted output divided by its quoted output for one
unit of input: the input it would have cost at the one-unit price. That needs no
output decimals or NAV. A quote that reverts, returns zero or exceeds the pool's
own inventory is "no fill". Reach is capped by what the pool can deliver, so it
is an upper bound on what one trade of that size reaches, not a market price.
"""
from decimal import Decimal as D
from ast import literal_eval
import json
import re
from pathlib import Path

if __package__:
    from .fetch_depth import ETH_USD_FEED, LADDER_USD, OUTPUT, ROUTES, decode_eth_usd, quote_call
    from .fetch_evm import word
    from .holder_audit import USUAL_TREASURY, pinned_read
    from .kill_test import load_revised_evidence
    from .review_evidence import MIDAS, NEST_ROUTES, STBL, abi_words, matching_pin
else:
    from fetch_depth import ETH_USD_FEED, LADDER_USD, OUTPUT, ROUTES, decode_eth_usd, quote_call
    from fetch_evm import word
    from holder_audit import USUAL_TREASURY, pinned_read
    from kill_test import load_revised_evidence
    from review_evidence import MIDAS, NEST_ROUTES, STBL, abi_words, matching_pin

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = "pinned-market-controls-2026-09-30.json"
SMALL, *LARGE = LADDER_USD


def read_eth_usd(chain):
    """Return validated Chainlink ETH/USD (answer, decimals) at the Ethereum pin."""
    decimals_raw = pinned_read(chain, "eth_usd/decimals", "eth_call",
                               {"to": ETH_USD_FEED, "data": "0x313ce567"})
    round_raw = pinned_read(chain, "eth_usd/latestRoundData", "eth_call",
                            {"to": ETH_USD_FEED, "data": "0xfeaf968c"})
    return decode_eth_usd(decimals_raw, round_raw, int(chain["block"]["timestamp"], 16))


def midas_liquidity_revert(error):
    """Extract the wrapped Uniswap v4 liquidity revert from a saved or live RPC error."""
    if isinstance(error, str):
        try:
            error = literal_eval(error)
        except (ValueError, SyntaxError):
            return None
    if not isinstance(error, dict):
        return None
    data = error.get("data")
    if not isinstance(data, str) or not re.fullmatch(r"0x6190b2b0(?:[0-9a-f]{64}){4}", data, re.I):
        return None
    data = data.lower()
    offset, length = int(data[10:74], 16), int(data[74:138], 16)
    if (offset, length) == (32, 36) and data[138:146] == "7a5ed734":
        return data
    return None


def read_usd0_dynamic_fee(chain, route):
    """Return USD0 Curve StableSwap-NG fee parameters pinned at the Ethereum block."""
    pool = route["pool"]
    fee_raw = pinned_read(chain, "usd0/fee", "eth_call", {"to": pool, "data": "0xddca3f43"})
    mult_raw = pinned_read(chain, "usd0/offpeg_fee_multiplier", "eth_call", {"to": pool, "data": "0x8edfdd5f"})
    dyn_raw = pinned_read(chain, "usd0/dynamic_fee_1_0", "eth_call",
                          {"to": pool, "data": "0x76a9cd3e" + word(1) + word(0)})
    if None in (fee_raw, mult_raw, dyn_raw):
        return None
    fee, mult, dyn = int(fee_raw, 16), int(mult_raw, 16), int(dyn_raw, 16)
    return {
        "base_fee_bps": D(fee) / D(10**6),
        "offpeg_fee_multiplier": D(mult) / D(10**10),
        "pin_dynamic_fee_bps": D(dyn) / D(10**6),
        "max_offpeg_fee_bps": D(fee) * D(mult) / D(10**16),
    }


def read_route(chain, name, route, eth_usd=None):
    """Return the validated ladder for one route: {usd: output_raw or None}, inventory_raw."""
    reads = chain["reads"]

    def word_of(label, *, quote_size=None):
        row = reads[label]
        if "error" in row:
            if quote_size is None or quote_size == SMALL:
                raise ValueError(f"{name}: no one-unit quote or inventory ({label})")
            pinned = (row["method"] == "eth_call"
                      and row["params"] == [row["params"][0], chain["block"]["number"]])
            expected_revert = (midas_liquidity_revert(row["error"]) if name == "midas_mtbill"
                               else row["error"] == "execution reverted")
            if pinned and expected_revert:
                return None
            raise ValueError(f"{label}: unexpected error or unpinned liquidity revert")
        return abi_words(pinned_read(chain, label, "eth_call", row["params"][0]))[0]

    expected_token = (route["share"] if route["kind"] == "rooster" else route["output_token"]).lower()
    if route["kind"] == "curve":
        token_label = f"{name}/output_token"
        token_raw = pinned_read(
            chain, token_label, "eth_call",
            {"to": route["pool"], "data": "0xc6610657" + word(route["out_index"])},
        )
        if token_raw is None:
            raise ValueError(f"{token_label} is missing")
        actual_token = f"0x{abi_words(token_raw)[0]:040x}"
        if actual_token != expected_token:
            raise ValueError(f"{token_label} returned {actual_token}, expected {expected_token}")

    outputs = {}
    for usd in LADDER_USD:
        label = f"{name}/quote_usd_{usd}"
        target, data = quote_call(route, usd, eth_usd=eth_usd)
        if reads[label]["params"][0] != {"to": target, "data": data}:
            raise ValueError(f"{label} is not the ladder quote for this route")
        output = word_of(label, quote_size=usd)
        outputs[usd] = output or None

    inv_label = f"{name}/output_inventory"
    expected_inv_call = {"to": expected_token, "data": "0x70a08231" + word(int(route["pool"], 16))}
    inv_row = reads[inv_label]
    if inv_row["params"][0] != expected_inv_call:
        raise ValueError(f"{inv_label} does not target the expected output token or pool")
    inventory = word_of(inv_label)
    if outputs[SMALL] is None or inventory is None:
        raise ValueError(f"{name}: no one-unit quote or inventory")
    return outputs, inventory


def ladder(fixture, controls):
    ladders = {}
    for chain_name, chain in fixture["chains"].items():
        matching_pin(chain, controls[chain_name])
    eth_usd = read_eth_usd(fixture["chains"]["ethereum"]) if any(
        r["kind"] == "uniswap_v4" for r in fixture["routes"].values()
    ) else None
    for name, route in fixture["routes"].items():
        chain = fixture["chains"][route["chain"]]
        outputs, inventory = read_route(chain, name, route, eth_usd=eth_usd)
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
        entry = {"counted": route["counted"], "sizes": rows, "inventory_raw": inventory,
                 "best_reach_usd": max(reaches, default=D(0)),
                 "inventory_reach_usd": D(inventory) / D(outputs[SMALL])}
        if name == "usd0":
            fee_info = read_usd0_dynamic_fee(chain, route)
            if fee_info is not None:
                entry["dynamic_fee"] = fee_info
        if route["kind"] == "uniswap_v4" and eth_usd is not None:
            entry["eth_usd_price"] = D(eth_usd[0]).scaleb(-eth_usd[1])
        ladders[name] = entry
    return ladders


def load(directory=ROOT / "evidence"):
    fixture = json.loads((directory / OUTPUT).read_text())
    controls = json.loads((directory / CONTROLS).read_text())["chains"]
    return ladder(fixture, controls)


def depth_limited(ladders, positions, nest_shares, usd0_holder, stbl_holder):
    """Cap each laddered position at the most any single ladder quote reaches."""
    routes = {("USYC", "ethereum", usd0_holder.lower()): "usd0",
              ("OUSG", "ethereum", stbl_holder.lower()): "stbl_usst",
              ("USTB", "ethereum", MIDAS): "midas_mtbill",
              **{("USTB", "plume", share.lower()): name for name, share in nest_shares.items()}}
    rows = []
    for position in positions:
        name = routes.get((position.fund, position.chain, position.holder.lower()))
        if name is None or name not in ladders:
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
    }, indent=2, default=str))


if __name__ == "__main__":
    main()

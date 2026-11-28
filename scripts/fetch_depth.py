"""Capture a pinned quote ladder ($1, $1m, $10m, $50m of input) for every priced route, keylessly.

Reuses the September Ethereum and Plume block brackets from the market-controls
fixture. Each read is a read-only `eth_call` at the pin. A quote that reverts is
recorded as an error and counts as "no fill". Writes a fixture that
`replay_evidence.py` compares with the live archive.
"""
import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

if __package__:
    from .fetch_evm import CURVE, FRXUSD_POOL, read, word
    from .fetch_flux_borrowers import retry
else:
    from fetch_evm import CURVE, FRXUSD_POOL, read, word
    from fetch_flux_borrowers import retry

ROOT = Path(__file__).resolve().parents[1]
CONTROLS = "pinned-market-controls-2026-09-30.json"
OUTPUT = "depth-ladder-2026-09-30.json"
LADDER_USD = (1, 1_000_000, 10_000_000, 50_000_000)
QUOTER = "0x00ca9d7420f7a3b72dcdc131f98f9d75b4fa3c46"
URLS = {"ethereum": ["https://eth.drpc.org", "https://rpc.mevblocker.io"], "plume": ["https://rpc.plume.org"]}
# kind "curve": pool.get_dy(in, out, dx). kind "rooster": quoter.calculateSwap(stable, share, 0, dx, 0).
# `counted` says how the main study uses the route. Midas is not laddered: its input is ETH.
ROUTES = {
    "usd0": {"chain": "ethereum", "kind": "curve", "pool": "0x14100f81e33c33ecc7cdac70181fb45b6e78569f",
             "in_index": 1, "out_index": 0, "input_decimals": 6, "counted": "USD0 backing (USYC treasury)"},
    "stbl_usst": {"chain": "ethereum", "kind": "curve", "pool": "0x2877ece562057ee8b0a711bffa10987c3d6398e7",
                  "in_index": 1, "out_index": 0, "input_decimals": 6, "counted": "STBL USST backing (OUSG)"},
    "nTBILL": {"chain": "plume", "kind": "rooster", "pool": "0x0aa5e0458d48cc7911381a66b9f227c64983b2c4",
               "stable": "0x78add880a697070c1e765ac44d65323a0dcce913",
               "share": "0xe72fe64840f4ef80e3ec73a1c749491b5c938cb9", "input_decimals": 6,
               "counted": "Nest nTBILL (dust-only)"},
    "nBASIS": {"chain": "plume", "kind": "rooster", "pool": "0x0a3951519c8c3b15a65e42562ac8ab5071b7a5ac",
               "stable": "0xdddd73f5df1f0dc31373357beac77545dc5a6f3f",
               "share": "0x11113ff3a60c2450f4b22515cb760417259ee94b", "input_decimals": 6,
               "counted": "Nest nBASIS (dust-only)"},
    "usdtb": {"chain": "ethereum", "kind": "curve", "pool": CURVE, "in_index": 0, "out_index": 1,
              "input_decimals": 6, "counted": "reserve attribution only"},
    "frxusd": {"chain": "ethereum", "kind": "curve", "pool": FRXUSD_POOL, "in_index": 1, "out_index": 0,
               "input_decimals": 18, "counted": "reserve attribution only"},
}


def amount(route, usd):
    return usd * 10 ** route["input_decimals"]


def quote_call(route, usd):
    """Return (target, calldata) for one ladder size."""
    dx = amount(route, usd)
    if route["kind"] == "curve":
        return route["pool"], "0x5e0d443f" + word(route["in_index"]) + word(route["out_index"]) + word(dx)
    return QUOTER, "0x57028211" + "".join(map(word, (int(route["stable"], 16), int(route["share"], 16), 0, dx, 0)))


def capture():
    controls = json.loads((ROOT / "evidence" / CONTROLS).read_text())["chains"]
    chains = {}
    for chain, urls in URLS.items():
        block_hex = controls[chain]["block"]["number"]
        reads = {}

        def record(label, method, params):
            last = None
            for url in urls:
                try:
                    result = retry(lambda: read(url, method, params), attempts=3)
                    reads[label] = {"url": url, "method": method, "params": params, "result": result}
                    return result
                except (OSError, ValueError) as error:
                    last = str(error)
                    reads[label] = {"url": url, "method": method, "params": params, "error": last}
            return None

        for name, route in ROUTES.items():
            if route["chain"] != chain:
                continue
            if route["kind"] == "curve":
                coin = record(f"{name}/output_token", "eth_call",
                              [{"to": route["pool"], "data": "0xc6610657" + word(route["out_index"])}, block_hex])
                token = "0x" + coin[-40:]
            else:
                token = route["share"]
            record(f"{name}/output_inventory", "eth_call",
                   [{"to": token, "data": "0x70a08231" + word(int(route["pool"], 16))}, block_hex])
            for usd in LADDER_USD:
                target, data = quote_call(route, usd)
                record(f"{name}/quote_usd_{usd}", "eth_call", [{"to": target, "data": data}, block_hex])
        chains[chain] = {"block": controls[chain]["block"], "successor": controls[chain]["successor"], "reads": reads}
    return {
        "accessed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "ladder_usd": list(LADDER_USD),
        "routes": ROUTES,
        "chains": chains,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, nargs="?", default=ROOT / "evidence" / OUTPUT)
    args = parser.parse_args()
    args.output.write_text(json.dumps(capture(), indent=1) + "\n")


if __name__ == "__main__":
    main()

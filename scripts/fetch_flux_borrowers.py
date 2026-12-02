"""Capture every Flux fUSDC borrower and each one's position at the Ethereum pin, keylessly.

Scans fUSDC Borrow events from the first block with contract code to the pin in
10,000-block windows (the public log limit), then reads each borrower's debt,
entered markets, market balances and liquidity at the pin. Writes a fixture that
`replay_evidence.py` can compare against the live archive.
"""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
from time import sleep

if __package__:
    from .fetch_evm import read, word
    from .holder_audit import holder_type
    from .review_evidence import FLUX, abi_words
else:
    from fetch_evm import read, word
    from holder_audit import holder_type
    from review_evidence import FLUX, abi_words

FUSDC = "0x465a5a630482f3abd6d3b84b39b29b07214d19e5"
FOUSG = "0x1dd7950c266fb1be96180a8fdb0591f70200e018"
BORROW_TOPIC = "0x13ed6866d4e1ee6da46f845c46d7e54120883d75c5ea9a2dacc1c4ca8984ab80"  # Borrow(address,uint256,uint256,uint256)
LOG_URL = "https://rpc.mevblocker.io"
READ_URLS = ["https://eth.drpc.org", "https://rpc.mevblocker.io"]
PIN = 26093737
WINDOW = 10_000
LOG_FIELDS = ("blockNumber", "logIndex", "transactionHash", "data")


def retry(function, attempts=8):
    for attempt in range(attempts):
        try:
            return function()
        except (OSError, ValueError):
            if attempt == attempts - 1:
                raise
            sleep(min(2 ** attempt, 30))


def first_code_block(url, low, high):
    """Smallest block whose fUSDC address has code, by bisection on eth_getCode."""
    while high - low > 1:
        middle = (low + high) // 2
        code = retry(lambda: read(url, "eth_getCode", [FUSDC, hex(middle)]))
        low, high = (low, middle) if code != "0x" else (middle, high)
    return high


def windows(start, end):
    return [(first, min(first + WINDOW - 1, end)) for first in range(start, end + 1, WINDOW)]


def scan_window(url, bounds):
    first, last = bounds
    query = {"address": FUSDC, "topics": [BORROW_TOPIC], "fromBlock": hex(first), "toBlock": hex(last)}
    logs = retry(lambda: read(url, "eth_getLogs", [query]))
    return [{key: log[key] for key in LOG_FIELDS} for log in logs if not log["removed"]]


def scan(url, start, end, workers):
    with ThreadPoolExecutor(max_workers=workers) as pool:
        batches = list(pool.map(lambda bounds: scan_window(url, bounds), windows(start, end)))
    events = [log for batch in batches for log in batch]
    return sorted(events, key=lambda log: (int(log["blockNumber"], 16), int(log["logIndex"], 16)))


def borrower_of(log):
    return "0x" + log["data"][26:66]


def capture(workers):
    block_hex = hex(PIN)
    url = READ_URLS[0]
    headers = [retry(lambda: read(url, "eth_getBlockByNumber", [hex(height), False])) for height in (PIN, PIN + 1)]
    keys = ("number", "timestamp", "hash", "parentHash")
    block, successor = [{key: header[key] for key in keys} for header in headers]
    reads = {}

    def record(label, method, params, **extra):
        for candidate in READ_URLS:
            try:
                result = retry(lambda: read(candidate, method, params), attempts=4)
                reads[label] = {"url": candidate, "method": method, "params": params, **extra, "result": result}
                return result
            except (OSError, ValueError):
                continue
        raise ValueError(f"no endpoint answered {label}")

    def call(label, target, data):
        return record(label, "eth_call", [{"to": target, "data": data}, block_hex])

    deployed = first_code_block(LOG_URL, 15_000_000, PIN)
    before = record("fusdc/code_before_first_block", "eth_getCode", [FUSDC, hex(deployed - 1)])
    code = retry(lambda: read(READ_URLS[0], "eth_getCode", [FUSDC, hex(deployed)]))
    reads["fusdc/code_at_first_block"] = {
        "url": READ_URLS[0], "method": "eth_getCode", "params": [FUSDC, hex(deployed)],
        "code_type": holder_type(code), "sha256": sha256(bytes.fromhex(code[2:])).hexdigest(),
    }
    if before != "0x":
        raise ValueError("fUSDC code bracket is inconsistent")
    events = scan(LOG_URL, deployed, PIN, workers)
    borrowers = sorted({borrower_of(log) for log in events})

    call("fusdc/totalBorrows()", FUSDC, "0x47bd3718")
    call("comptroller/getAllMarkets()", FLUX, "0xb0772d0b")
    with_debt = set()
    for borrower in borrowers:
        padded = word(int(borrower, 16))
        debt_raw = call(f"borrower/{borrower}/fusdc/borrowBalanceStored", FUSDC, "0x95dd9193" + padded)
        if int(debt_raw, 16) > 0:
            with_debt.add(borrower)
        entered = abi_words(call(f"borrower/{borrower}/comptroller/getAssetsIn", FLUX, "0xabfceffc" + padded))
        markets = {f"0x{market:040x}" for market in entered[2:]} | {FOUSG, FUSDC}
        for market in sorted(markets):
            call(f"borrower/{borrower}/snapshot/{market}", market, "0xc37f68e2" + padded)
        call(f"borrower/{borrower}/comptroller/getAccountLiquidity", FLUX, "0x5ec88c79" + padded)
    seen_markets = set()
    for log in events:
        borrower = borrower_of(log)
        if borrower not in with_debt:
            continue
        bhex = log["blockNumber"]
        bnum = int(bhex, 16)
        padded = word(int(borrower, 16))
        entered = abi_words(record(
            f"origination/{bnum}/{borrower}/comptroller/getAssetsIn",
            "eth_call", [{"to": FLUX, "data": "0xabfceffc" + padded}, bhex],
        ))
        for market in sorted({f"0x{m:040x}" for m in entered[2:]}):
            record(
                f"origination/{bnum}/{borrower}/snapshot/{market}",
                "eth_call", [{"to": market, "data": "0xc37f68e2" + padded}, bhex],
            )
            if (bnum, market) not in seen_markets:
                record(
                    f"origination/{bnum}/comptroller/markets/{market}",
                    "eth_call", [{"to": FLUX, "data": "0x8e8f294b" + word(int(market, 16))}, bhex],
                )
                seen_markets.add((bnum, market))
    return {
        "accessed_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "block": block, "successor": successor,
        "scan": {"url": LOG_URL, "address": FUSDC, "topic": BORROW_TOPIC, "window_blocks": WINDOW,
                 "from_block": deployed, "to_block": PIN, "events": events},
        "reads": reads,
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--workers", type=int, choices=range(1, 5), default=2)
    args = parser.parse_args()
    args.output.write_text(json.dumps(capture(args.workers), indent=1) + "\n")


if __name__ == "__main__":
    main()

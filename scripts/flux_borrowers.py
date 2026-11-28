"""Attribute the pinned Flux fUSDC debt to borrowers by the collateral each one held at the pin."""
from decimal import Decimal as D
import json
from pathlib import Path

if __package__:
    from .fetch_flux_borrowers import FOUSG, FUSDC
    from .holder_audit import pinned_read, validate_pin
    from .review_evidence import FLUX, abi_words, flux_collateral_settings, matching_pin
else:
    from fetch_flux_borrowers import FOUSG, FUSDC
    from holder_audit import pinned_read, validate_pin
    from review_evidence import FLUX, abi_words, flux_collateral_settings, matching_pin

ROOT = Path(__file__).resolve().parents[1]
FIXTURE = "flux-borrowers-2026-09-30.json"
USDC_UNIT = 10**6
RECONCILIATION_PPM = 10**6


def ratio(part, whole):
    return D(part) / D(whole) if whole else D(0)


def attribute(capture, factors, reference_total_raw):
    """Classify each borrower's debt at the pin.

    A borrower is secured by OUSG only if an entered market with a positive
    collateral factor holds a balance and that market is fOUSG. Debt of a borrower
    with no such pledged balance has no OUSG backing at the pin.
    """
    validate_pin(capture)
    pin_number = int(capture["block"]["number"], 16)
    scan = capture["scan"]
    if scan["to_block"] != pin_number or scan["from_block"] > scan["to_block"]:
        raise ValueError("Borrow scan does not end at the pin")
    before = capture["reads"]["fusdc/code_before_first_block"]
    first = capture["reads"]["fusdc/code_at_first_block"]
    if (before["result"] != "0x" or before["params"][1] != hex(scan["from_block"] - 1)
            or first["params"][1] != hex(scan["from_block"]) or first["code_type"] != "contract code"):
        raise ValueError("Borrow scan does not start at the first block with fUSDC code")
    events = scan["events"]
    keys = [(int(log["blockNumber"], 16), int(log["logIndex"], 16)) for log in events]
    if keys != sorted(set(keys)) or any(not scan["from_block"] <= block <= pin_number for block, _ in keys):
        raise ValueError("Borrow events are unordered, duplicated or outside the scanned range")
    borrowers = sorted({"0x" + log["data"][26:66] for log in events})

    def call(label, target, data):
        value = pinned_read(capture, label, "eth_call", {"to": target, "data": data})
        if value is None:
            raise ValueError(f"missing Flux borrower read: {label}")
        return abi_words(value)

    (total_raw,) = call("fusdc/totalBorrows()", FUSDC, "0x47bd3718")
    if total_raw != reference_total_raw:
        raise ValueError("fUSDC totalBorrows differs from the holder snapshot")
    positive = {market for market, factor in factors.items() if factor > 0}
    rows = []
    for borrower in borrowers:
        padded = f"{int(borrower, 16):064x}"
        (debt,) = call(f"borrower/{borrower}/fusdc/borrowBalanceStored", FUSDC, "0x95dd9193" + padded)
        offset, count, *entered = call(f"borrower/{borrower}/comptroller/getAssetsIn", FLUX, "0xabfceffc" + padded)
        if offset != 32 or count != len(entered):
            raise ValueError(f"invalid entered-market list for {borrower}")
        entered = {f"0x{market:040x}" for market in entered}
        balances = {}
        for market in sorted(entered | {FOUSG, FUSDC}):
            error, balance, _, rate = call(f"borrower/{borrower}/snapshot/{market}", market, "0xc37f68e2" + padded)
            if error:
                raise ValueError(f"market snapshot failed for {borrower}")
            balances[market] = (balance, rate)
        error, liquidity, shortfall = call(f"borrower/{borrower}/comptroller/getAccountLiquidity", FLUX, "0x5ec88c79" + padded)
        if error:
            raise ValueError(f"account liquidity failed for {borrower}")
        pledged = {market for market in entered & positive if balances[market][0]}
        fousg_balance, fousg_rate = balances[FOUSG]
        rows.append({
            "borrower": borrower, "debt_raw": debt, "entered_markets": sorted(entered),
            "pledged_positive_factor_markets": sorted(pledged),
            "fousg_entered": FOUSG in entered, "fousg_balance_raw": fousg_balance,
            "ousg_underlying_raw": fousg_balance * fousg_rate // 10**18,
            "secured_by_fousg_only": bool(debt) and pledged == {FOUSG},
            "no_pledged_collateral": bool(debt) and not pledged,
            "shortfall": bool(shortfall), "liquidity": liquidity,
        })
    if any(row["debt_raw"] and not (row["secured_by_fousg_only"] or row["no_pledged_collateral"]) for row in rows):
        raise ValueError("a borrower is secured by a market other than fOUSG")
    summed = sum(row["debt_raw"] for row in rows)
    secured = sum(row["debt_raw"] for row in rows if row["secured_by_fousg_only"])
    unpledged = sum(row["debt_raw"] for row in rows if row["no_pledged_collateral"])
    # Account balances and the market total each round at every accrual and repayment, so they
    # differ by dust. Require agreement within one part per million.
    if abs(total_raw - summed) * RECONCILIATION_PPM > total_raw:
        raise ValueError("borrower debts do not reconcile to fUSDC totalBorrows")
    return {
        "block": pin_number, "borrow_events": len(events), "borrowers_ever": len(borrowers),
        "borrowers_with_debt": sum(1 for row in rows if row["debt_raw"]),
        "total_borrows_usdc": D(total_raw) / USDC_UNIT, "summed_debt_usdc": D(summed) / USDC_UNIT,
        "unreconciled_raw": total_raw - summed,
        "secured_by_fousg_only_usdc": D(secured) / USDC_UNIT, "secured_by_fousg_only_share": ratio(secured, summed),
        "secured_by_fousg_only_accounts": sum(1 for row in rows if row["secured_by_fousg_only"]),
        "no_pledged_collateral_usdc": D(unpledged) / USDC_UNIT,
        "no_pledged_collateral_share": ratio(unpledged, summed),
        "no_pledged_collateral_accounts": sum(1 for row in rows if row["no_pledged_collateral"]),
        "accounts_in_shortfall": sum(1 for row in rows if row["debt_raw"] and row["shortfall"]),
        "largest_borrower_usdc": D(max((row["debt_raw"] for row in rows), default=0)) / USDC_UNIT,
        "ousg_underlying_of_secured_accounts": D(sum(row["ousg_underlying_raw"] for row in rows
                                                     if row["secured_by_fousg_only"])) / 10**18,
        "rows": rows,
    }


def load(directory=ROOT / "evidence"):
    capture = json.loads((directory / FIXTURE).read_text())
    controls = json.loads((directory / "pinned-market-controls-2026-09-30.json").read_text())["chains"]["ethereum"]
    holders = json.loads((directory / "holders-2026-09-30.json").read_text())["targets"]["ousg/ethereum"]
    matching_pin(capture, controls)
    reference = pinned_read(holders, "flux_fusdc_borrows", "eth_call", {"to": FUSDC, "data": "0x47bd3718"})
    factors = flux_collateral_settings(controls, json.loads((directory / "review-ethereum-2026-09-30.json").read_text()))
    return attribute(capture, factors, int(reference, 16))


def main():
    report = load()
    print(json.dumps({key: str(value) if isinstance(value, D) else value for key, value in report.items()
                      if key != "rows"}, indent=2))


if __name__ == "__main__":
    main()

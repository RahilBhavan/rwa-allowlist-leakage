from copy import deepcopy
from decimal import Decimal as D
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import replay_evidence
from scripts.fetch_flux_borrowers import FOUSG, FUSDC
from scripts.flux_borrowers import FIXTURE, attribute, load

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"
FACTORS = {FOUSG: D("0.92"), FUSDC: D(0), "0x0000000000000000000000000000000000000001": D(0)}
TOTAL = 8_681_335_923_738


def capture():
    return json.loads((EVIDENCE / FIXTURE).read_text())


class FluxBorrowersTest(unittest.TestCase):
    def test_pinned_debt_is_all_secured_by_fousg_only(self):
        report = load()
        self.assertEqual(report["block"], 26093737)
        self.assertEqual((report["borrow_events"], report["borrowers_ever"], report["borrowers_with_debt"]),
                         (122, 16, 7))
        self.assertEqual(report["total_borrows_usdc"], D("8681335.923738"))
        self.assertEqual(report["summed_debt_usdc"], D("8681335.925905"))
        self.assertEqual(report["unreconciled_raw"], -2167)
        self.assertEqual(report["secured_by_fousg_only_usdc"], report["summed_debt_usdc"])
        self.assertEqual((report["secured_by_fousg_only_share"], report["secured_by_fousg_only_accounts"]), (1, 7))
        self.assertEqual((report["no_pledged_collateral_usdc"], report["no_pledged_collateral_accounts"]), (0, 0))
        self.assertEqual(report["accounts_in_shortfall"], 0)
        self.assertEqual(report["largest_borrower_usdc"], D("8475081.604076"))
        self.assertEqual(report["ousg_underlying_of_secured_accounts"], D("336339.541725865749858374"))
        orig = report["origination"]
        self.assertEqual((orig["borrow_events"], orig["fousg_only_events"], orig["multi_collateral_events"]), (12, 11, 1))
        self.assertEqual(orig["originated_principal_usdc"], D("7877991.622465"))
        self.assertEqual(orig["fousg_only_originated_usdc"], D("7877982.887099"))
        self.assertGreater(orig["fousg_only_originated_share"], D("0.999998"))
        self.assertEqual(orig["fousg_only_at_origination_accounts"], 6)
        self.assertEqual(orig["fousg_only_at_origination_pinned_debt_usdc"], D("8681325.527180"))

    def test_origination_reads_reject_wrong_block_or_missing_entry(self):
        data = capture()
        label = next(k for k in data["reads"] if k.startswith("origination/") and k.endswith("/getAssetsIn"))
        data["reads"][label]["params"][1] = hex(1)
        with self.assertRaisesRegex(ValueError, "does not match origination request"):
            attribute(data, FACTORS, TOTAL)
        data = capture()
        del data["reads"][label]
        with self.assertRaisesRegex(ValueError, "missing Flux origination read"):
            attribute(data, FACTORS, TOTAL)

    def test_debt_without_pledged_fousg_is_unsecured_and_changes_the_share(self):
        data = capture()
        borrower = "0x31c53b7f347659fda9714345789174ac2ff1dacd"
        snapshot = data["reads"][f"borrower/{borrower}/snapshot/{FOUSG}"]
        words = [int(snapshot["result"][i:i + 64], 16) for i in range(2, len(snapshot["result"]), 64)]
        words[1] = 0
        snapshot["result"] = "0x" + "".join(f"{value:064x}" for value in words)
        report = attribute(data, FACTORS, TOTAL)
        self.assertEqual(report["no_pledged_collateral_usdc"], D("206205.243616"))
        self.assertEqual(report["no_pledged_collateral_accounts"], 1)
        self.assertEqual(report["secured_by_fousg_only_accounts"], 6)
        self.assertEqual(report["secured_by_fousg_only_usdc"] + report["no_pledged_collateral_usdc"],
                         report["summed_debt_usdc"])
        self.assertLess(report["secured_by_fousg_only_share"], D("0.98"))

    def test_collateral_in_another_positive_factor_market_is_rejected(self):
        data = capture()
        borrower = "0x1ff91ca355b3001e1d0373a7c5c5d62b478b58c5"
        snapshot = data["reads"][f"borrower/{borrower}/snapshot/{FUSDC}"]
        snapshot["result"] = "0x" + f"{0:064x}{5:064x}{0:064x}{10**18:064x}"
        with self.assertRaisesRegex(ValueError, "other than fOUSG"):
            attribute(data, {**FACTORS, FUSDC: D("0.5")}, TOTAL)

    def test_scan_and_reconciliation_guards(self):
        cases = []
        data = capture()
        data["scan"]["to_block"] -= 1
        cases.append((data, TOTAL, "does not end at the pin"))
        data = capture()
        data["scan"]["from_block"] += 1
        cases.append((data, TOTAL, "first block with fUSDC code"))
        data = capture()
        data["scan"]["events"] = [data["scan"]["events"][1], data["scan"]["events"][0], *data["scan"]["events"][2:]]
        cases.append((data, TOTAL, "unordered"))
        data = capture()
        data["scan"]["events"] = [log for log in data["scan"]["events"] if "1f1d6bc2ef18658b54db5c5d09812816eee3f8" not in log["data"]]
        cases.append((data, TOTAL, "do not reconcile"))
        cases.append((capture(), TOTAL + 1, "differs from the holder snapshot"))
        data = capture()
        data["reads"]["fusdc/totalBorrows()"]["result"] = f"0x{TOTAL + 10**9:064x}"
        cases.append((data, TOTAL + 10**9, "do not reconcile"))
        for data, total, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(ValueError, message):
                    attribute(data, FACTORS, total)

    def test_replay_compares_scan_windows_with_saved_events(self):
        scan = capture()["scan"]
        first = 16558833 - 5000
        last = first + 9999
        saved = [log for log in scan["events"] if first <= int(log["blockNumber"], 16) <= last]
        self.assertTrue(saved)
        live = [{**log, "removed": False, "blockTimestamp": "0x1"} for log in saved]
        with patch.object(replay_evidence, "historical_read", return_value=live):
            self.assertTrue(replay_evidence.compare_borrow_scan(scan, first, last))
        with patch.object(replay_evidence, "historical_read", return_value=live[:-1]):
            self.assertFalse(replay_evidence.compare_borrow_scan(scan, first, last))
        extra = deepcopy(live) + [{**live[0], "logIndex": "0xfff"}]
        with patch.object(replay_evidence, "historical_read", return_value=extra):
            self.assertFalse(replay_evidence.compare_borrow_scan(scan, first, last))

    def test_replay_plan_covers_the_scan_in_groups_and_every_read(self):
        data = capture()
        plan = list(replay_evidence.jobs("flux-borrowers-2026-09-30", data))
        scans = [label for label, check, _ in plan if check == replay_evidence.compare_borrow_scan]
        self.assertEqual(len(scans), 10)
        self.assertTrue(scans[0].startswith(f"scan/{data['scan']['from_block']}-"))
        self.assertTrue(scans[-1].endswith(f"-{data['scan']['to_block']}"))
        self.assertEqual(len([1 for _, check, _ in plan if check == replay_evidence.compare_rpc]),
                         len(data["reads"]))

    def test_each_unchecked_flux_guard_rejects_a_corrupted_copy(self):
        borrower = "0x31c53b7f347659fda9714345789174ac2ff1dacd"

        def edit_word(data, label, index, value):
            row = data["reads"][f"borrower/{borrower}/{label}"]
            body = row["result"][2:]
            words = [body[i:i + 64] for i in range(0, len(body), 64)]
            words[index] = f"{value:064x}"
            row["result"] = "0x" + "".join(words)

        cases = []
        data = capture()
        data["reads"]["fusdc/code_before_first_block"]["result"] = "0x6080"
        cases.append(("code before the first block", data, TOTAL, "first block with fUSDC code"))
        data = capture()
        data["reads"]["fusdc/code_at_first_block"]["code_type"] = "eoa"
        cases.append(("code type", data, TOTAL, "first block with fUSDC code"))
        data = capture()
        data["scan"]["events"] = [data["scan"]["events"][0], *data["scan"]["events"]]
        cases.append(("duplicate event", data, TOTAL, "duplicated"))
        data = capture()
        edit_word(data, "comptroller/getAssetsIn", 0, 64)
        cases.append(("assets offset", data, TOTAL, "invalid entered-market list"))
        data = capture()
        edit_word(data, f"snapshot/{FOUSG}", 0, 1)
        cases.append(("snapshot error", data, TOTAL, "snapshot failed"))
        data = capture()
        edit_word(data, "comptroller/getAccountLiquidity", 0, 1)
        cases.append(("liquidity error", data, TOTAL, "liquidity failed"))
        for ppm in (5, 200):
            data = capture()
            skewed = TOTAL + TOTAL * ppm // 10**6
            data["reads"]["fusdc/totalBorrows()"]["result"] = f"0x{skewed:064x}"
            cases.append((f"{ppm} ppm gap", data, skewed, "do not reconcile"))
        for name, data, total, message in cases:
            with self.subTest(name=name):
                with self.assertRaisesRegex(ValueError, message):
                    attribute(data, FACTORS, total)

    def test_a_borrower_in_shortfall_is_counted(self):
        data = capture()
        borrower = "0x31c53b7f347659fda9714345789174ac2ff1dacd"
        row = data["reads"][f"borrower/{borrower}/comptroller/getAccountLiquidity"]
        body = row["result"][2:]
        row["result"] = "0x" + body[:128] + f"{1:064x}"
        self.assertEqual(attribute(data, FACTORS, TOTAL)["accounts_in_shortfall"], 1)

    def test_replay_groups_tile_the_scan_with_no_gap_or_overlap(self):
        data = capture()
        plan = list(replay_evidence.jobs("flux-borrowers-2026-09-30", data))
        spans = [tuple(int(part) for part in label.split("/")[1].split("-"))
                 for label, check, _ in plan if check == replay_evidence.compare_borrow_scan]
        self.assertEqual(spans[0][0], data["scan"]["from_block"])
        self.assertEqual(spans[-1][1], data["scan"]["to_block"])
        for (_, previous_last), (next_first, _) in zip(spans, spans[1:]):
            self.assertEqual(next_first, previous_last + 1)
        windows = [window for first, last in spans for window in replay_evidence.windows(first, last)]
        self.assertEqual(windows[0][0], data["scan"]["from_block"])
        self.assertEqual(windows[-1][1], data["scan"]["to_block"])
        for (_, previous_last), (next_first, _) in zip(windows, windows[1:]):
            self.assertEqual(next_first, previous_last + 1)
        self.assertEqual(len(windows), len(replay_evidence.windows(data["scan"]["from_block"], data["scan"]["to_block"])))

    def test_replay_includes_an_event_on_the_last_block_of_a_group(self):
        scan = capture()["scan"]
        event = scan["events"][5]
        last = int(event["blockNumber"], 16)
        first = last - 3000
        saved = [log for log in scan["events"] if first <= int(log["blockNumber"], 16) <= last]
        self.assertIn(event, saved)
        live = [{**log, "removed": False, "blockTimestamp": "0x1"} for log in saved]
        with patch.object(replay_evidence, "historical_read", return_value=live):
            self.assertTrue(replay_evidence.compare_borrow_scan(scan, first, last))
        with patch.object(replay_evidence, "historical_read", return_value=live[:-1]):
            self.assertFalse(replay_evidence.compare_borrow_scan(scan, first, last))


if __name__ == "__main__":
    unittest.main()

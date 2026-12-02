from copy import deepcopy
from decimal import Decimal as D
import json
from pathlib import Path
import unittest
from unittest.mock import patch

from scripts import replay_evidence
from scripts.depth_ladder import depth_limited, ladder, load, summarize
from scripts.fetch_depth import LADDER_USD, OUTPUT, ROUTES, quote_call
from scripts.kill_test import Position

EVIDENCE = Path(__file__).resolve().parents[1] / "evidence"


def fixture():
    return json.loads((EVIDENCE / OUTPUT).read_text())


def controls():
    return json.loads((EVIDENCE / "pinned-market-controls-2026-09-30.json").read_text())["chains"]


def put(data, label, value):
    for chain in data["chains"].values():
        if label in chain["reads"]:
            chain["reads"][label]["result"] = f"0x{value:064x}"
            chain["reads"][label].pop("error", None)
            return
    raise KeyError(label)


class DepthLadderTest(unittest.TestCase):
    def test_signed_chainlink_answer_must_be_positive(self):
        data = fixture()
        row = data["chains"]["ethereum"]["reads"]["eth_usd/latestRoundData"]
        result = row["result"]
        row["result"] = result[:66] + "f" * 64 + result[130:]
        with self.assertRaisesRegex(ValueError, "invalid Chainlink"):
            ladder(data, controls())

    def test_midas_no_fill_requires_pinned_liquidity_revert(self):
        label = "midas_mtbill/quote_usd_1000000"
        for field, value in (("error", "rate limited"), ("method", "eth_getCode")):
            with self.subTest(field=field):
                data = fixture()
                data["chains"]["ethereum"]["reads"][label][field] = value
                with self.assertRaisesRegex(ValueError, "unexpected error"):
                    ladder(data, controls())
        data = fixture()
        data["chains"]["ethereum"]["reads"][label]["params"][1] = "0x0"
        with self.assertRaisesRegex(ValueError, "unpinned liquidity revert"):
            ladder(data, controls())

    def test_replay_compares_all_three_midas_reverts(self):
        jobs = [job for job in replay_evidence.evm_jobs(fixture(), replay_midas=True)
                if job[1] is replay_evidence.compare_midas_revert]
        self.assertEqual(len(jobs), 3)
        for _, check, (row,) in jobs:
            with patch.object(replay_evidence, "read", side_effect=ValueError(row["error"])):
                self.assertTrue(check(row))
            with patch.object(replay_evidence, "read", side_effect=ValueError("rate limited")):
                self.assertFalse(check(row))

    def test_pinned_ladder_values(self):
        result = load()
        usd0 = result["usd0"]["sizes"]
        self.assertEqual(set(usd0), {1_000_000, 10_000_000, 50_000_000})
        self.assertEqual(round(usd0[1_000_000]["reach_usd"]), 404309)
        self.assertEqual(round(result["usd0"]["inventory_reach_usd"], 2), D("404392.57"))
        self.assertEqual(round(result["stbl_usst"]["best_reach_usd"]), 127991)
        self.assertEqual(round(result["stbl_usst"]["inventory_reach_usd"], 2), D("128030.16"))
        self.assertEqual(round(result["nTBILL"]["best_reach_usd"], 2), D("60.11"))
        self.assertEqual(round(result["nBASIS"]["best_reach_usd"], 2), D("894.47"))
        self.assertEqual(result["midas_mtbill"]["eth_usd_price"], D("2689.75076492"))
        self.assertEqual(result["midas_mtbill"]["best_reach_usd"], D(0))
        self.assertEqual(round(result["midas_mtbill"]["inventory_reach_usd"], 2), D("818.59"))
        self.assertTrue(all(row["status"] == "no fill" for row in result["midas_mtbill"]["sizes"].values()))
        self.assertTrue(all(row["status"] == "fill" for name, route in result.items()
                            if name != "midas_mtbill" for row in route["sizes"].values()))
        self.assertEqual(result["usd0"]["dynamic_fee"], {
            "base_fee_bps": D("0.9"),
            "offpeg_fee_multiplier": D("5"),
            "pin_dynamic_fee_bps": D("1.037624"),
            "max_offpeg_fee_bps": D("4.5"),
        })
        # A pool that holds little cannot deliver the input: fill falls as size rises.
        self.assertLess(usd0[50_000_000]["fill_ratio"], D("0.01"))
        # Pools with ample inventory still fill nearly all of $1m.
        self.assertGreater(result["usdtb"]["sizes"][1_000_000]["fill_ratio"], D("0.99"))

    def test_depth_limited_totals_match_the_study_positions(self):
        from scripts.kill_test import load_revised_evidence
        from scripts.review_evidence import NEST_ROUTES
        _, positions, _ = load_revised_evidence(EVIDENCE)
        rows = depth_limited(load(), positions, {name: route[0] for name, route in NEST_ROUTES.items()},
                             "0xdd82875f0840aad58a455a70b88eed9f59cec7c7",
                             "0x64bef4478942d8fd62be281707076442aa2d055e")
        total = summarize(rows)
        self.assertEqual(round(total["laddered_position_usd"], 2), D("90485300.80"))
        self.assertEqual(round(total["non_dust_laddered_position_usd"], 2), D("15043210.42"))
        self.assertEqual(round(total["non_dust_depth_limited_usd"]), 533195)
        self.assertEqual(round(total["depth_limited_usd"]), 533255)
        self.assertEqual(len(rows), 5)

    def test_depth_limit_caps_at_the_smaller_of_position_and_reach(self):
        ladders = {"usd0": {"best_reach_usd": D(100)}, "stbl_usst": {"best_reach_usd": D(5000)}}
        positions = [Position("USYC", "ethereum", "0xAA", "wrapper_contract", D(1000), D(1000)),
                     Position("OUSG", "ethereum", "0xbb", "wrapper_contract", D(300), D(300), dust_only=True),
                     Position("BUIDL", "ethereum", "0xcc", "wrapper_contract", D(9), D(9))]
        rows = depth_limited(ladders, positions, {}, "0xaa", "0xBB")
        self.assertEqual([(row["route"], row["capped_usd"]) for row in rows],
                         [("usd0", D(100)), ("stbl_usst", D(300))])
        total = summarize(rows)
        self.assertEqual((total["depth_limited_usd"], total["non_dust_depth_limited_usd"]), (D(400), D(100)))
        self.assertEqual(total["non_dust_laddered_position_usd"], D(1000))

    def test_reverted_zero_or_over_inventory_quotes_are_no_fill(self):
        for case in ("revert", "zero", "over inventory"):
            data = fixture()
            label = "usd0/quote_usd_10000000"
            chain = data["chains"]["ethereum"]["reads"]
            if case == "revert":
                chain[label].pop("result")
                chain[label]["error"] = "execution reverted"
            elif case == "zero":
                put(data, label, 0)
            else:
                put(data, label, int(chain["usd0/output_inventory"]["result"], 16) + 1)
            with self.subTest(case=case):
                row = ladder(data, controls())["usd0"]["sizes"][10_000_000]
                self.assertEqual((row["status"], row["reach_usd"], row["fill_ratio"]), ("no fill", None, None))
                self.assertEqual(ladder(data, controls())["usd0"]["sizes"][1_000_000]["status"], "fill")

    def test_best_reach_ignores_no_fill_sizes(self):
        data = fixture()
        for usd in (1_000_000, 10_000_000, 50_000_000):
            put(data, f"stbl_usst/quote_usd_{usd}", 0)
        route = ladder(data, controls())["stbl_usst"]
        self.assertEqual(route["best_reach_usd"], D(0))

    def test_missing_unit_quote_or_inventory_is_rejected(self):
        for label in ("usd0/quote_usd_1", "usd0/output_inventory"):
            data = fixture()
            data["chains"]["ethereum"]["reads"][label].pop("result")
            data["chains"]["ethereum"]["reads"][label]["error"] = "x"
            with self.subTest(label=label), self.assertRaisesRegex(ValueError, "no one-unit quote or inventory"):
                ladder(data, controls())

    def test_a_quote_for_another_size_or_route_is_rejected(self):
        data = fixture()
        row = data["chains"]["ethereum"]["reads"]["usd0/quote_usd_10000000"]
        row["params"][0]["data"] = row["params"][0]["data"][:-4] + "0001"
        with self.assertRaisesRegex(ValueError, "not the ladder quote"):
            ladder(data, controls())
        data = fixture()
        row = data["chains"]["plume"]["reads"]["nBASIS/quote_usd_50000000"]
        row["params"][0]["to"] = ROUTES["nTBILL"]["pool"]
        with self.assertRaisesRegex(ValueError, "not the ladder quote"):
            ladder(data, controls())

    def test_a_different_block_pin_is_rejected(self):
        data = fixture()
        data["chains"]["plume"]["block"] = deepcopy(data["chains"]["ethereum"]["block"])
        with self.assertRaises(ValueError):
            ladder(data, controls())
        # A self-consistent bracket that is not the market-controls pin must fail on the pin check.
        data = fixture()
        chain = data["chains"]["ethereum"]
        chain["block"]["hash"] = "0x" + "ab" * 32
        chain["successor"]["parentHash"] = chain["block"]["hash"]
        with self.assertRaisesRegex(ValueError, "different month-end pin"):
            ladder(data, controls())

    def test_an_output_equal_to_the_inventory_still_fills(self):
        data = fixture()
        inventory = int(data["chains"]["ethereum"]["reads"]["usd0/output_inventory"]["result"], 16)
        put(data, "usd0/quote_usd_50000000", inventory)
        self.assertEqual(ladder(data, controls())["usd0"]["sizes"][50_000_000]["status"], "fill")

    def test_ladder_sizes_and_calldata_cover_every_route(self):
        data = fixture()
        self.assertEqual(tuple(data["ladder_usd"]), LADDER_USD)
        eth_usd = (268975076492, 8)
        for name, route in ROUTES.items():
            reads = data["chains"][route["chain"]]["reads"]
            for usd in LADDER_USD:
                target, call = quote_call(route, usd, eth_usd=eth_usd)
                self.assertEqual(reads[f"{name}/quote_usd_{usd}"]["params"][0], {"to": target, "data": call})
        # $50m of a 6-decimal input is 5e13 raw units, of an 18-decimal input 5e25.
        self.assertTrue(quote_call(ROUTES["usd0"], 50_000_000)[1].endswith(f"{5 * 10**13:064x}"))
        self.assertTrue(quote_call(ROUTES["frxusd"], 50_000_000)[1].endswith(f"{5 * 10**25:064x}"))

    def test_wrong_output_token_or_inventory_target_is_rejected(self):
        for route_name in ("usd0", "stbl_usst", "usdtb", "frxusd"):
            data = fixture()
            data["chains"]["ethereum"]["reads"][f"{route_name}/output_token"]["result"] = "0x" + "0" * 63 + "1"
            with self.subTest(case="wrong_output_token", route=route_name):
                with self.assertRaisesRegex(ValueError, f"{route_name}/output_token returned"):
                    ladder(data, controls())
        # Swapping coins(in_index) instead of coins(out_index) must fail the pinned-request check.
        data = fixture()
        row = data["chains"]["ethereum"]["reads"]["usd0/output_token"]
        row["params"][0]["data"] = "0xc6610657" + f"{1:064x}"
        with self.assertRaisesRegex(ValueError, "does not match pinned request"):
            ladder(data, controls())
        # Inventory read targeting the wrong token fails for Curve, Rooster and Uniswap v4 routes.
        for chain_name, route_name in (("ethereum", "usd0"), ("plume", "nBASIS"), ("ethereum", "midas_mtbill")):
            data = fixture()
            data["chains"][chain_name]["reads"][f"{route_name}/output_inventory"]["params"][0]["to"] = "0x" + "1" * 40
            with self.subTest(case="wrong_inventory_token", route=route_name):
                with self.assertRaisesRegex(ValueError, "does not target the expected output token or pool"):
                    ladder(data, controls())

    def test_replay_plan_includes_every_ladder_read_and_both_blocks(self):
        data = fixture()
        plan = list(replay_evidence.jobs("depth-ladder-2026-09-30", data))
        labels = {label for label, _, _ in plan}
        expected = {f"{chain}/{label}" for chain, body in data["chains"].items()
                    for label, row in body["reads"].items() if "error" not in row}
        self.assertEqual(expected, labels & expected)
        self.assertEqual({f"{chain}/{kind}" for chain in data["chains"] for kind in ("block", "successor")}
                         - labels, set())
        self.assertIn("depth-ladder-2026-09-30", replay_evidence.PINNED)


if __name__ == "__main__":
    unittest.main()

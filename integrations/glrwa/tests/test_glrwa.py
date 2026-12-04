"""glrwa tests: pure parsers on real issuer payloads (captured 4 Dec 2026 through a studionet
contract, see fixtures/MANIFEST.json) and the ReserveCovenant example contract in genlayer-test
direct mode (GenVM v0.2.16 SDK), with the issuer endpoints mocked by those same payloads."""
import copy, gzip, json, re, types
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "reserve_covenant.py")
FIX = Path(__file__).resolve().parent / "fixtures"
NOW = "2026-12-04T12:00:00Z"            # settle cut-off for daily rows: 2026-12-02


def raw(name: str) -> str:
    return gzip.open(FIX / (name + ".gz")).read().decode("utf-8")


TETHER = raw("tether_pagedata.json")
USTB_NOV = raw("ustb_nav_2026-11.json")
USCC_NOV = raw("uscc_nav_2026-11.json")
USTB_HOLD = raw("ustb_holdings.json")
USCC_HOLD = raw("uscc_holdings.json")
USYC = raw("hashnote_usyc_rounds.json")
TUSD1 = raw("tusd_live_1.json")
TUSD2 = raw("tusd_live_2.json")           # 2 minutes later: new updatedAt, same totals
CF403 = raw("403_cloudflare_fdusd.html")  # what First Digital's transparency page served GenVM
V501 = raw("501_verinumus_fdusd.json")    # the attestation API for an account it does not carry
FRAX404 = raw("404_frax.json")


def _module():
    src = (ROOT / "contracts" / "reserve_covenant.py").read_text()
    head = src.split("class ReserveCovenant(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("glrwa")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError),
                                                    message_raw={"datetime": NOW})})
    exec(compile(head, "glrwa", "exec"), m.__dict__)
    return m


M = _module()
J = M.rw_json
URL = {k: v["url"] for k, v in M.RW_SOURCES.items()}


def mock(vm, url_regex, body, status=200, ctype="application/json"):
    vm.mock_web(url_regex, {"method": "GET", "response": {
        "status": status, "headers": {"content-type": ctype.encode()},
        "body": body if isinstance(body, bytes) else body.encode()}})


def mock_src(vm, source, body, status=200, ctype="application/json"):
    mock(vm, "^" + re.escape(URL[source]) + r"(\?.*)?$", body, status, ctype)


@pytest.fixture
def rc(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, NOW)
    return c


def edit(text, fn):
    d = json.loads(text)
    fn(d)
    return json.dumps(d)


def tether_text(d, name, value):
    for n in d["result"]["data"]["pageText"]["nodes"]:
        if n["name"] == name:
            n["content"]["raw"] = json.dumps({"nodeType": "document", "data": {}, "content": [
                {"nodeType": "paragraph", "data": {}, "content": [{"nodeType": "text", "value": value, "marks": [], "data": {}}]}]})


# ------------------------------------------------------------------ pure helpers

class TestNumbers:
    @pytest.mark.parametrize("text,scale,want", [
        ("191451091374", 6, 191_451_091_374_000_000), ("501928900.88", 6, 501_928_900_880_000),
        ("$7,222,238", 6, 7_222_238_000_000), ("-$17,906,100.00", 6, -17_906_100_000_000),
        ("1.145931253525024437", 18, 1_145_931_253_525_024_437), ("11.30172000", 6, 11_301_720),
        ("0.0000005", 6, 1), ("0.00000049", 6, 0), ("1.2E3", 6, 1_200_000_000), (12, 0, 12),
    ])
    def test_exact_scaling(self, text, scale, want):
        assert M.rw_dec(text, scale) == want

    @pytest.mark.parametrize("bad", ["", "NaN", "1,5", "12,34", "1.", ".5", None, True, 1.5, [], "--1", "$-1", "1,234,5"])
    def test_non_decimal_is_none(self, bad):
        assert M.rw_dec(bad, 6) is None

    def test_json_keeps_numbers_as_text(self):
        assert J('{"totalTrust": 501928900.88}') == {"totalTrust": "501928900.88"}
        assert J("<html>") is None

    @pytest.mark.parametrize("res,liab,want", [(10434, 10000, 10434), (670545907220000, 670545907220002, 10000),
                                               (1, 3, 3333), (2, 3, 6667), (0, 5, 0), (5, 0, None), (5, -1, None)])
    def test_coverage_half_up(self, res, liab, want):
        assert M.rw_coverage_bps(res, liab) == want

    @pytest.mark.parametrize("s,want", [("September 30, 2026", "2026-09-30"), ("30 September 2026", "2026-09-30"),
                                        ("May 01, 2024", "2024-05-01"), ("February 30, 2026", None),
                                        ("Sept 30, 2026", None), ("2026-09-30", None), (None, None)])
    def test_long_dates(self, s, want):
        assert M.rw_long_date(s) == want

    @pytest.mark.parametrize("s,want", [("11/30/2026", "2026-11-30"), ("02/30/2026", None), ("2026-11-30", None), ("1/2/2026", None)])
    def test_us_dates(self, s, want):
        assert M.rw_mdy(s) == want

    def test_epoch_day_is_utc(self):
        assert M.rw_epoch_day("1796391323") == "2026-12-04"
        assert M.rw_epoch_day("1796342399") == "2026-12-03"      # 23:59:59 UTC stays on its day
        assert M.rw_epoch_day(1796391323) is None and M.rw_epoch_day("12") is None

    def test_user_agent_declared_without_url(self):
        assert "info@foreignriches.com" in M.RW_UA and "http" not in M.RW_UA

    def test_sources_are_fixed_https_urls(self):
        for s, meta in M.RW_SOURCES.items():
            assert meta["url"].startswith("https://") and meta["unit"] == "USD" and meta["kind"]
        with pytest.raises(ValueError, match="source must be one of"):
            M.rw_source("https://evil.example/reserves.json")


class TestTether:
    def test_real_quarterly_report(self):
        f = M.rw_parse_tether(J(TETHER))
        assert f["report_date"] == "2026-09-30"
        assert f["reserves_micro"] == 191_451_091_374 * 10 ** 6
        assert f["liabilities_micro"] == 183_496_460_904 * 10 ** 6
        assert f["equity_micro"] == 7_954_630_470 * 10 ** 6
        assert f["coverage_bps"] == 10434
        assert f["attestor"] == "BDO Deutsche Warentreuhand"
        assert f["document"].endswith("Tether_International_Financial_Figure_30-09-2026.pdf")
        assert f["report_name"].startswith("Assurance Report According to ISAE 3000R")
        comp = dict(f["composition"])
        assert comp["Precious Metals"] == 19_084_651_736 * 10 ** 6
        assert comp["Bitcoins"] == 8_367_170_264 * 10 ** 6
        assert comp["Cash & Cash Equivalents & Other Short-Term Deposits / U.S. Treasury Bills"] == 122_839_738_995 * 10 ** 6
        assert sum(v for k, v in f["composition"] if " / " not in k) == f["reserves_micro"]
        assert f["supply_micro"] == 0                    # not on this page; liabilities are what Tether reports

    def test_composition_order_is_canonical(self):
        d = json.loads(TETHER)
        d["result"]["data"]["enBreakdown"]["nodes"].reverse()
        assert M.rw_parse_tether(d) == M.rw_parse_tether(J(TETHER))

    def test_unbalanced_sheet_is_unknown(self):
        assert M.rw_parse_tether(J(edit(TETHER, lambda d: tether_text(d, "ReportEquity", "7954630471")))) is None

    def test_categories_not_adding_up_is_unknown(self):
        def f(d):
            d["result"]["data"]["enBreakdown"]["nodes"][3]["value"] = 63881393     # Corporate Bonds + 1 USD
        assert M.rw_parse_tether(J(edit(TETHER, f))) is None

    def test_half_updated_page_is_unknown(self):
        # new quarter's date on the figures, but the report list has not caught up
        assert M.rw_parse_tether(J(edit(TETHER, lambda d: tether_text(d, "ReportDate", "31 December 2026")))) is None

    @pytest.mark.parametrize("mut", [
        lambda d: tether_text(d, "ReportAssets", "191,451,091,374.5x"),
        lambda d: tether_text(d, "ReportLiabilities", "0"),
        lambda d: d["result"]["data"].pop("enBreakdown"),
        lambda d: d["result"]["data"]["enBreakdown"]["nodes"].append(dict(d["result"]["data"]["enBreakdown"]["nodes"][5])),
        lambda d: d["result"]["data"]["enBreakdown"]["nodes"][0].update(value=None),
        lambda d: d["result"]["data"]["reports"]["nodes"][0]["reportFile"]["file"].update(url="https://x/y.html"),
        lambda d: d["result"]["data"]["reports"]["nodes"].append(dict(d["result"]["data"]["reports"]["nodes"][0])),
    ])
    def test_malformed_is_unknown(self, mut):
        assert M.rw_parse_tether(J(edit(TETHER, mut))) is None

    def test_attestor_from_logo_rule(self):
        assert M.rw_attestor_from_logo("//images.ctfassets.net/a/b/BDO_Deutsche_Warentreuhand_Logo.svg.png") == "BDO Deutsche Warentreuhand"
        assert M.rw_attestor_from_logo("//x/MHA_Cayman_logo.png") == "MHA Cayman"
        assert M.rw_attestor_from_logo("//x/logo.png") == "" and M.rw_attestor_from_logo("//x/Deltec.png") == ""
        assert M.rw_attestor_from_logo(None) == ""

    def test_report_index(self):
        reps = M.rw_tether_reports(J(TETHER))
        assert len(reps) == 27 and reps[0]["report_date"] == "2026-09-30"
        assert {r["attestor"] for r in reps if r["report_date"] >= "2022-06-30"} == {"BDO Deutsche Warentreuhand"}
        assert {r["attestor"] for r in reps if "2021-12-31" <= r["report_date"] <= "2022-03-31"} == {"MHA Cayman"}
        assert all(r["document"].startswith("https://assets.ctfassets.net/") and r["document"].endswith(".pdf") for r in reps)


class TestSuperstate:
    def test_real_nav_rows(self):
        rows = M.rw_parse_nav_rows(J(USTB_NOV), 1)
        assert len(rows) == 30 and min(rows) == "2026-11-01" and max(rows) == "2026-11-30"
        f = M.rw_nav_fact("superstate-ustb", "2026-11-30", rows["2026-11-30"])
        assert f["reserves_micro"] == 677_021_556_140_000 and f["supply_micro"] == 59_922_782_274_007
        assert f["nav_micro"] == 11_298_233 and f["coverage_bps"] == 10000
        assert f["liabilities_micro"] - f["reserves_micro"] == 1           # shares x NAV vs AUM: one micro-dollar

    def test_every_real_row_passes_its_own_arithmetic(self):
        for fund, src, body in ((1, "superstate-ustb", USTB_NOV), (2, "superstate-uscc", USCC_NOV)):
            rows = M.rw_parse_nav_rows(J(body), fund)
            assert all(M.rw_nav_fact(src, d, r) for d, r in rows.items())

    def test_aum_that_does_not_match_shares_times_nav_is_unknown(self):
        rows = M.rw_parse_nav_rows(J(USTB_NOV), 1)
        r = dict(rows["2026-11-30"], aum_micro=rows["2026-11-30"]["aum_micro"] + 2_000_000)   # +2 USD
        assert M.rw_nav_fact("superstate-ustb", "2026-11-30", r) is None
        r = dict(rows["2026-11-30"], aum_micro=rows["2026-11-30"]["aum_micro"] + 500_000)     # +0.50 USD: rounding
        assert M.rw_nav_fact("superstate-ustb", "2026-11-30", r) is not None

    def test_wrong_fund_or_duplicate_day_is_unknown(self):
        assert M.rw_parse_nav_rows(J(USTB_NOV), 2) is None
        d = json.loads(USTB_NOV)
        assert M.rw_parse_nav_rows(d + d[:1], 1) is None
        assert M.rw_parse_nav_rows({"error": "x"}, 1) is None

    def test_holdings_grouped_by_instrument(self):
        h = M.rw_parse_holdings(J(USTB_HOLD))
        assert h["as_of"] == "2026-11-30" and [k for k, _ in h["composition"]] == ["U.S. Treasury Bill"]
        assert h["composition"][0][1] == 677_925_982 * 10 ** 6      # 36 bills at cost, as published
        h2 = M.rw_parse_holdings(J(USCC_HOLD))
        comp = dict(h2["composition"])
        assert h2["as_of"] == "2026-12-03" and comp["Coinbase Bit Fut Dec26"] == -17_906_100 * 10 ** 6
        assert "Portfolio" not in comp and comp["USTB"] == 22_255_183_990_000


class TestHashnote:
    def test_real_rounds(self):
        rr = M.rw_parse_rounds(J(USYC))
        assert len(rr) == 45 and rr[0]["round"] == 567 and rr[-1]["round"] == 523
        f = M.rw_round_fact(rr[0])
        assert f["report_date"] == "2026-12-04" and f["coverage_bps"] == 10000
        assert f["reserves_micro"] == 2_233_189_399_100_407 and f["supply_micro"] == 1_948_798_754_053_390
        assert f["onchain_tx"].startswith("0x9515ed83")

    def test_every_real_round_passes_its_own_arithmetic(self):
        assert all(M.rw_round_fact(r) for r in M.rw_parse_rounds(J(USYC)))

    def test_round_far_off_its_price_is_unknown(self):
        r = dict(M.rw_parse_rounds(J(USYC))[0])
        r["balance_micro"] = r["balance_micro"] * 1002 // 1000
        assert M.rw_round_fact(r) is None

    @pytest.mark.parametrize("mut", [
        lambda d: d.update(entity="other"),
        lambda d: d["data"][0].update(price="0"),
        lambda d: d["data"][0].update(timestamp="17963x1323"),
        lambda d: d["data"][0].update(txhash="0xabc"),
        lambda d: d["data"].append(dict(d["data"][0])),
        lambda d: d["data"][1].update(totalSupply=None),
    ])
    def test_malformed_is_unknown(self, mut):
        assert M.rw_parse_rounds(J(edit(USYC, mut))) is None


class TestTrueUSD:
    def test_real_live_snapshot(self):
        f = M.rw_parse_trueusd(J(TUSD1))
        assert f["reserves_micro"] == 501_928_900_880_000 and f["supply_micro"] == 494_515_082_750_000
        assert f["coverage_bps"] == 10150 and f["ripcord"] is False and f["report_date"] == "2026-12-04"
        assert [k for k, _ in f["composition"]] == ["TUSD (AVAX)", "TUSD (BSC)", "TUSD (ETH)", "TUSD (TRON)"]

    def test_moving_timestamp_does_not_break_agreement(self):
        a, b = json.loads(TUSD1), json.loads(TUSD2)
        assert a["updatedAt"] != b["updatedAt"]
        assert M.rw_parse_trueusd(J(TUSD1)) == M.rw_parse_trueusd(J(TUSD2))

    def test_ripcord_is_kept(self):
        f = M.rw_parse_trueusd(J(edit(TUSD1, lambda d: d.update(ripcord=True, ripcordDetails=["balances"]))))
        assert f["ripcord"] is True and f["ripcord_details"] == ["balances"]

    @pytest.mark.parametrize("mut", [
        lambda d: d.update(accountName="Other"), lambda d: d.update(totalToken=0),
        lambda d: d.update(updatedAt="yesterday"), lambda d: d.update(ripcord="false"),
        lambda d: d["token"][0].update(totalTokenByChain=1),          # chains no longer add up
    ])
    def test_malformed_is_unknown(self, mut):
        assert M.rw_parse_trueusd(J(edit(TUSD1, mut))) is None


# ------------------------------------------------------------------ contract (direct mode)

def mock_all(vm, tusd=TUSD1):
    mock_src(vm, "tether-usdt", TETHER)
    mock_src(vm, "superstate-ustb", USTB_NOV)
    mock_src(vm, "superstate-uscc", USCC_NOV)
    mock_src(vm, "hashnote-usyc", USYC)
    mock_src(vm, "trueusd-tusd", tusd)
    mock(vm, "^" + re.escape(M.RW_SOURCES["superstate-ustb"]["holdings"]) + "$", USTB_HOLD)


class TestCovenantLatest:
    def test_tether_passes_and_is_readable(self, rc, direct_vm):
        mock_all(direct_vm)
        cid = rc.watch("tether-usdt", 10000, 120)
        r = rc.refresh(cid)
        assert r["state"] == "ok" and r["coverage_bps"] == 10434 and r["age_days"] == 65
        assert r["evidence"]["attestor"] == "BDO Deutsche Warentreuhand"
        assert rc.is_healthy(cid) is True and rc.status(cid) == "ok"
        assert rc.is_healthy_within(cid, "2026-12-10", 7) is True
        assert rc.is_healthy_within(cid, "2026-12-20", 7) is False

    def test_tether_fails_a_stricter_rule(self, rc, direct_vm):
        mock_all(direct_vm)
        cid = rc.watch("tether-usdt", 10500, 120)
        r = rc.refresh(cid)
        assert r["state"] == "under_collateralised" and r["under_collateralised"] and not r["stale"]
        assert rc.is_healthy(cid) is False

    def test_tether_stale(self, rc, direct_vm):
        mock_all(direct_vm)
        cid = rc.watch("tether-usdt", 10000, 60)
        r = rc.refresh(cid)
        assert r["state"] == "stale" and r["stale"] and not r["under_collateralised"]

    def test_under_beats_stale(self, rc, direct_vm):
        mock_all(direct_vm)
        r = rc.refresh(rc.watch("tether-usdt", 10500, 30))
        assert r["state"] == "under_collateralised" and r["stale"]

    def test_daily_fund_latest_respects_settle_window(self, rc, direct_vm):
        mock_all(direct_vm)
        set_tx_time(direct_vm, "2026-12-02T09:00:00Z")          # cut-off 2026-11-30
        r = rc.refresh(rc.watch("superstate-ustb", 10000, 3))
        assert r["report_date"] == "2026-11-30" and r["coverage_bps"] == 10000 and r["state"] == "ok"
        assert r["evidence"]["nav_micro"] == 11_298_233

    def test_hashnote_latest_skips_the_newest_rounds(self, rc, direct_vm):
        mock_all(direct_vm)
        r = rc.refresh(rc.watch("hashnote-usyc", 9990, 3))
        assert r["report_date"] == "2026-12-02" and r["evidence"]["round"] == 565 and r["state"] == "ok"

    def test_live_trueusd(self, rc, direct_vm):
        mock_all(direct_vm)
        ok = rc.refresh(rc.watch("trueusd-tusd", 10000, 1))
        bad = rc.refresh(rc.watch("trueusd-tusd", 10200, 1))
        assert ok["state"] == "ok" and ok["coverage_bps"] == 10150 and bad["state"] == "under_collateralised"

    def test_ripcord_flags_even_when_covered(self, rc, direct_vm):
        mock_all(direct_vm, tusd=edit(TUSD1, lambda d: d.update(ripcord=True)))
        assert rc.refresh(rc.watch("trueusd-tusd", 10000, 1))["state"] == "under_collateralised"

    def test_live_feed_stale_when_issuer_stops_updating(self, rc, direct_vm):
        mock_all(direct_vm, tusd=edit(TUSD1, lambda d: d.update(updatedAt="2026-11-20T00:00:00.000Z")))
        r = rc.refresh(rc.watch("trueusd-tusd", 10000, 3))
        assert r["state"] == "stale" and r["age_days"] == 14

    def test_refresh_overwrites_and_counts(self, rc, direct_vm):
        mock_all(direct_vm)
        cid = rc.watch("tether-usdt", 10000, 120)
        rc.refresh(cid)
        rc.refresh(cid)
        assert rc.covenant(cid)["checks"] == 2 and rc.covenant_count() == 1


OUTAGES = [
    (CF403, 403, "text/html"),            # Cloudflare bot wall (First Digital served this to GenVM)
    (V501, 501, "application/json"),      # attestation API: account not implemented
    (FRAX404, 404, "application/json"),   # a 404 is not "no report": unknown
    ("", 500, "text/plain"),
    ("<html>maintenance</html>", 200, "text/html"),
    ("{}", 200, "application/json"),
]


class TestUnknownNeverJudges:
    @pytest.mark.parametrize("body,status,ctype", OUTAGES)
    @pytest.mark.parametrize("source", ["tether-usdt", "hashnote-usyc", "trueusd-tusd", "superstate-ustb"])
    def test_outage_reverts_and_keeps_status(self, rc, direct_vm, source, body, status, ctype):
        mock_all(direct_vm)
        cid = rc.watch(source, 9000, 400)
        before = rc.refresh(cid)
        direct_vm.clear_mocks()
        mock_src(direct_vm, source, body, status, ctype)
        with direct_vm.expect_revert("no agreed answer"):
            rc.refresh(cid)
        assert rc.covenant(cid)["state"] == before["state"] and rc.covenant(cid)["checks"] == 1

    def test_inconsistent_page_reverts(self, rc, direct_vm):
        mock_src(direct_vm, "tether-usdt", edit(TETHER, lambda d: tether_text(d, "ReportEquity", "1")))
        with direct_vm.expect_revert("no agreed answer"):
            rc.refresh(rc.watch("tether-usdt", 10000, 120))

    def test_validator_seeing_other_totals_disagrees(self, rc, direct_vm):
        mock_all(direct_vm)
        rc.refresh(rc.watch("trueusd-tusd", 10000, 1))
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        mock_src(direct_vm, "trueusd-tusd", edit(TUSD1, lambda d: d.update(totalTrust=401928900.88)))
        assert direct_vm.run_validator() is False

    def test_validator_seeing_new_timestamp_same_totals_agrees(self, rc, direct_vm):
        mock_all(direct_vm)
        rc.refresh(rc.watch("trueusd-tusd", 10000, 1))
        direct_vm.clear_mocks()
        mock_src(direct_vm, "trueusd-tusd", TUSD2)
        assert direct_vm.run_validator() is True

    def test_refused_validator_cannot_confirm_a_breach(self, rc, direct_vm):
        mock_all(direct_vm)
        assert rc.refresh(rc.watch("tether-usdt", 10500, 120))["state"] == "under_collateralised"
        direct_vm.clear_mocks()
        mock_src(direct_vm, "tether-usdt", CF403, 403, "text/html")
        assert direct_vm.run_validator() is False

    def test_validator_seeing_next_quarter_disagrees(self, rc, direct_vm):
        mock_all(direct_vm)
        rc.refresh(rc.watch("tether-usdt", 10000, 120))
        direct_vm.clear_mocks()
        def nxt(d):
            tether_text(d, "ReportLiabilities", "183496460903")
            tether_text(d, "ReportEquity", "7954630471")
        mock_src(direct_vm, "tether-usdt", edit(TETHER, nxt))
        assert direct_vm.run_validator() is False

    def test_same_totals_new_timestamp_agree(self):
        assert M.rw_parse_trueusd(J(TUSD1)) == M.rw_parse_trueusd(J(TUSD2))


class TestAudit:
    def test_dated_fund_report_pass(self, rc, direct_vm):
        mock_all(direct_vm)
        cid = rc.watch("superstate-ustb", 10000, 7)
        a = rc.audit(cid, "2026-11-30")
        assert a["found"] and a["state"] == "ok" and a["age_days"] == 4
        assert rc.audit_of(cid, "2026-11-30")["coverage_bps"] == 10000

    def test_dated_fund_report_stale(self, rc, direct_vm):
        mock_all(direct_vm)
        a = rc.audit(rc.watch("superstate-uscc", 10000, 7), "2026-11-02")
        assert a["state"] == "stale" and a["age_days"] == 32

    def test_audit_is_stored_once(self, rc, direct_vm):
        mock_all(direct_vm)
        cid = rc.watch("superstate-ustb", 10000, 7)
        first = rc.audit(cid, "2026-11-30")
        direct_vm.clear_mocks()                              # no web needed the second time
        assert rc.audit(cid, "2026-11-30") == first

    def test_fresh_day_refused_without_reading(self, rc, direct_vm):
        cid = rc.watch("superstate-ustb", 10000, 7)
        with direct_vm.expect_revert("at least 2 days before"):
            rc.audit(cid, "2026-12-03")

    def test_hashnote_dated_round(self, rc, direct_vm):
        mock_all(direct_vm)
        cid = rc.watch("hashnote-usyc", 10000, 30)
        a = rc.audit(cid, "2026-11-16")
        assert a["found"] and a["evidence"]["round"] == 554 and a["report_date"] == "2026-11-16" and a["age_days"] == 18
        # no round is published on a US market holiday (Thanksgiving, 26 Nov 2026): a real "no report"
        assert rc.audit(cid, "2026-11-26") == {"found": False, "source": "hashnote-usyc", "report_date": "2026-11-26"}

    def test_hashnote_aged_out_is_unknown_not_missing(self, rc, direct_vm):
        mock_all(direct_vm)
        with direct_vm.expect_revert("no agreed answer"):
            rc.audit(rc.watch("hashnote-usyc", 10000, 30), "2026-09-01")

    def test_tether_current_quarter_and_past_quarter(self, rc, direct_vm):
        mock_all(direct_vm)
        cid = rc.watch("tether-usdt", 10000, 120)
        assert rc.audit(cid, "2026-09-30")["coverage_bps"] == 10434
        with direct_vm.expect_revert("no agreed answer"):    # figures for June 2026 are PDF-only
            rc.audit(cid, "2026-06-30")
        assert rc.audit(cid, "2026-12-31") == {"found": False, "source": "tether-usdt", "report_date": "2026-12-31"}

    def test_superstate_day_without_row(self, rc, direct_vm):
        mock_src(direct_vm, "superstate-ustb", "[]")
        assert rc.audit(rc.watch("superstate-ustb", 10000, 7), "2026-11-15")["found"] is False


class TestIndexAndInputs:
    def test_tether_attestation_index(self, rc, direct_vm):
        mock_all(direct_vm)
        r = rc.index_attestations("tether-usdt")
        assert r["found"] and len(r["reports"]) == 27 and r["reports"][0]["report_date"] == "2017-09-15"
        assert rc.attestation_index("tether-usdt")["reports"][-1]["attestor"] == "BDO Deutsche Warentreuhand"

    def test_index_not_offered_elsewhere(self, rc, direct_vm):
        assert rc.index_attestations("superstate-ustb") == {"found": False}
        assert rc.attestation_index("superstate-ustb") == {}

    @pytest.mark.parametrize("args,msg", [
        (("tether", 10000, 30), "source must be one of"), (("tether-usdt", 0, 30), "min_coverage_bps"),
        (("tether-usdt", 10000, -1), "max_age_days"), (("https://x.io/r.json", 10000, 30), "source must be one of"),
    ])
    def test_watch_inputs(self, rc, direct_vm, args, msg):
        with direct_vm.expect_revert(msg):
            rc.watch(*args)

    def test_unknown_covenant(self, rc, direct_vm):
        with direct_vm.expect_revert("no such covenant"):
            rc.refresh(7)
        assert rc.covenant(7) == {} and rc.status(7) == "" and rc.is_healthy(7) is False

    def test_bad_date(self, rc, direct_vm):
        cid = rc.watch("superstate-ustb", 10000, 7)
        with direct_vm.expect_revert("YYYY-MM-DD"):
            rc.audit(cid, "30/11/2026")
        with direct_vm.expect_revert("real calendar date"):
            rc.audit(cid, "2026-02-30")

    def test_unchecked_is_not_healthy(self, rc, direct_vm):
        cid = rc.watch("tether-usdt", 10000, 120)
        assert rc.status(cid) == "unchecked" and rc.is_healthy(cid) is False

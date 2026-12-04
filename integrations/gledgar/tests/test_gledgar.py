"""gledgar tests: pure parsers on real SEC EDGAR payloads (captured 4 Dec 2026 through a studionet
contract, see fixtures/MANIFEST.json) and the EdgarCovenants example contract in genlayer-test
direct mode (GenVM v0.2.16 SDK), with the SEC endpoints mocked by those same payloads."""
import copy, gzip, json, re, types
from pathlib import Path

import pytest

from conftest import set_tx_time

ROOT = Path(__file__).resolve().parents[1]
C = str(ROOT / "contracts" / "edgar_covenants.py")
FIX = Path(__file__).resolve().parent / "fixtures"
NOW = "2026-12-04T03:30:00Z"            # settle cut-off: 2026-12-02
BEN = "0x000000000000000000000000000000000000bEEF"


def raw(name: str) -> str:
    return gzip.open(FIX / (name + ".gz")).read().decode("utf-8")


AAPL = "0000320193"
RDI = "0000716634"                       # Reading International: real 10-K followed by 10-K/A amendments
SUB_AAPL = raw("submissions_CIK0000320193.json")
SUB_AAPL_001 = raw("submissions_CIK0000320193-submissions-001.json")
SUB_RDI = raw("submissions_CIK0000716634.json")
EPS_AAPL = raw("concept_CIK0000320193_EarningsPerShareDiluted.json")
REV_AAPL = raw("concept_CIK0000320193_RevenueFromContractWithCustomerExcludingAssessedTax.json")
REV_RDI = raw("concept_CIK0000716634_Revenues.json")
NF_CONCEPT = raw("404_concept.xml")       # S3 NoSuchKey for .../us-gaap/NoSuchConceptGledgar.json
NF_SUB = raw("404_submissions.xml")       # S3 NoSuchKey for submissions/CIK0000000001.json
REFUSED = raw("403_undeclared_tool.html")  # what SEC answered when the User-Agent contained a URL

REV = "RevenueFromContractWithCustomerExcludingAssessedTax"
FY26 = ("2025-09-28", "2026-09-26")
FY25 = ("2024-09-29", "2025-09-27")


def _module():
    src = (ROOT / "contracts" / "edgar_covenants.py").read_text()
    head = src.split("class EdgarCovenants(gl.Contract):")[0].replace("from genlayer import *", "")
    m = types.ModuleType("gledgar")
    m.__dict__.update({"gl": types.SimpleNamespace(vm=types.SimpleNamespace(UserError=ValueError),
                                                    message_raw={"datetime": NOW})})
    exec(compile(head, "gledgar", "exec"), m.__dict__)
    return m


M = _module()


def sub_url(cik):
    return f"https://data.sec.gov/submissions/CIK{cik}.json"


def page_url(name):
    return f"https://data.sec.gov/submissions/{name}"


def concept_url(cik, concept, tax="us-gaap"):
    return f"https://data.sec.gov/api/xbrl/companyconcept/CIK{cik}/{tax}/{concept}.json"


def mock(vm, url, body, status=200, ctype="application/json"):
    vm.mock_web("^" + re.escape(url) + "$", {"method": "GET", "response": {
        "status": status, "headers": {"content-type": ctype.encode()},
        "body": body if isinstance(body, bytes) else body.encode()}})


def mock_aapl(vm, with_page=True):
    mock(vm, sub_url(AAPL), SUB_AAPL)
    if with_page:
        mock(vm, page_url("CIK0000320193-submissions-001.json"), SUB_AAPL_001)


@pytest.fixture
def ec(direct_vm, direct_deploy, direct_alice):
    direct_vm.sender = direct_alice
    c = direct_deploy(C)
    set_tx_time(direct_vm, NOW)
    return c


def J(text):
    return M.ge_json(text)


# ------------------------------------------------------------------ pure helpers

class TestBasics:
    @pytest.mark.parametrize("text,scale,want", [
        ("8.98", 6, 8_980_000), ("7.46", 6, 7_460_000), ("478834000000", 6, 478_834_000_000_000_000),
        ("-0.0000005", 6, -1), ("0.0000005", 6, 1), ("0.00000049", 6, 0), ("1.2E3", 6, 1_200_000_000), (12, 0, 12),
    ])
    def test_exact_scaling(self, text, scale, want):
        assert M.ge_dec(text, scale) == want

    @pytest.mark.parametrize("bad", ["", "NaN", "1,5", "1.", ".5", None, True, 1.5, [], "--1"])
    def test_non_decimal_is_none(self, bad):
        assert M.ge_dec(bad, 6) is None

    def test_json_keeps_numbers_as_text(self):
        assert J('{"val": 8.98, "n": 478834000000}') == {"val": "8.98", "n": "478834000000"}
        assert J("<html>") is None

    def test_user_agent_is_declared_and_has_no_url(self):
        # SEC asks for a declared tool name and contact address; on 4 Dec 2026 it refused (403) every
        # User-Agent that contained a URL, so the repository is named, not linked.
        assert "info@foreignriches.com" in M.GE_UA and "gledgar" in M.GE_UA
        assert "http" not in M.GE_UA and "/" not in M.GE_UA.split(" ", 1)[1]

    @pytest.mark.parametrize("cik,want", [("320193", AAPL), (320193, AAPL), (" 0000320193 ", AAPL), ("716634", RDI)])
    def test_cik(self, cik, want):
        assert M.ge_cik(cik) == want

    @pytest.mark.parametrize("bad", ["AAPL", "", "0", "12345678901", "-1", None, True, "3201.93"])
    def test_bad_cik(self, bad):
        with pytest.raises(ValueError, match="CIK"):
            M.ge_cik(bad)

    @pytest.mark.parametrize("form,want", [("10-k", "10-K"), ("10-K/A", "10-K/A"), ("nt  10-k", "NT 10-K"),
                                           ("8-K", "8-K"), ("DEF 14A", "DEF 14A"), ("4", "4"), ("S-1/A", "S-1/A")])
    def test_form(self, form, want):
        assert M.ge_form(form) == want

    @pytest.mark.parametrize("bad", ["", "10-K;", "10_K", "-10K", "10-K/B", "X" * 21])
    def test_bad_form(self, bad):
        with pytest.raises(ValueError, match="form"):
            M.ge_form(bad)

    def test_accession(self):
        assert M.ge_accession("000032019326000026") == "0000320193-26-000026"
        for bad in ("0000320193-26-26", "320193-26-000026", "", "0000320193-26-000026x"):
            with pytest.raises(ValueError, match="accession"):
                M.ge_accession(bad)

    def test_classify(self):
        k = "api/xbrl/companyconcept/CIK0000320193/us-gaap/NoSuchConceptGledgar.json"
        assert M.ge_classify(200, b"{}", k) == "ok"
        assert M.ge_classify(404, NF_CONCEPT.encode(), k) == "missing"
        assert M.ge_classify(404, NF_SUB.encode(), "submissions/CIK0000000001.json") == "missing"
        assert M.ge_classify(404, NF_CONCEPT.encode(), "submissions/CIK0000000001.json") == "unknown"   # another key
        assert M.ge_classify(403, REFUSED.encode(), k) == "unknown"
        for status, body in ((404, b"<html>Not Found</html>"), (429, b""), (500, b""), (503, b"x"), (301, b""),
                             (404, NF_CONCEPT.encode() * 10)):
            assert M.ge_classify(status, body, k) == "unknown"


class TestSubmissionsParser:
    def test_real_recent_table(self):
        rows, pages = M.ge_parse_index(J(SUB_AAPL), AAPL)
        assert len(rows) == 1001
        assert pages == [("CIK0000320193-submissions-001.json", "1994-01-26", "2015-10-17")]
        ten_k = next(r for r in rows if r["accession"] == "0000320193-26-000026")
        assert ten_k == {"accession": "0000320193-26-000026", "filing_date": "2026-11-03", "report_date": "2026-09-26",
                         "accepted": "2026-11-03T13:05:15Z", "form": "10-K", "items": ""}

    def test_real_older_page(self):
        rows = M.ge_parse_rows(J(SUB_AAPL_001))
        assert len(rows) == 1287 and min(r["filing_date"] for r in rows) == "1994-01-26"

    def test_only_fixed_fields_are_kept(self):
        d = J(SUB_AAPL)
        base = M.ge_parse_index(d, AAPL)
        d2 = copy.deepcopy(d)
        d2["name"], d2["tickers"] = "Renamed Inc.", ["XYZ"]
        d2["filings"]["recent"]["isXBRLNumeric"] = [None] * 1001
        d2["filings"]["recent"]["primaryDocDescription"] = ["x"] * 1001
        assert M.ge_parse_index(d2, AAPL) == base

    def test_wrong_company_is_none(self):
        assert M.ge_parse_index(J(SUB_AAPL), RDI) is None

    @pytest.mark.parametrize("col,i,val", [
        ("accessionNumber", 3, "0001140361-26-046868"),    # duplicate accession
        ("accessionNumber", 0, "1140361-26-046868"),
        ("filingDate", 0, "12/03/2026"), ("reportDate", 0, "2026-13"), ("acceptanceDateTime", 0, "2026-12-03 21:00"),
        ("form", 0, ""), ("form", 0, 4), ("items", 0, "2.02,x"), ("items", 0, None),
    ])
    def test_malformed_rows_are_none(self, col, i, val):
        d = J(SUB_AAPL)
        d["filings"]["recent"][col][i] = val
        assert M.ge_parse_index(d, AAPL) is None

    def test_ragged_table_and_bad_pages_are_none(self):
        d = J(SUB_AAPL); d["filings"]["recent"]["form"].pop()
        assert M.ge_parse_index(d, AAPL) is None
        d = J(SUB_AAPL); d["filings"]["files"][0]["name"] = "../../x.json"
        assert M.ge_parse_index(d, AAPL) is None
        d = J(SUB_AAPL); d["filings"]["files"][0]["filingFrom"] = "2016-01-01"
        assert M.ge_parse_index(d, AAPL) is None
        for junk in (None, [], "x", {"cik": AAPL}):
            assert M.ge_parse_index(junk, AAPL) is None


class TestConceptParser:
    def fact(self, text, cik, concept, unit, start, end, as_of):
        return M.ge_parse_concept(J(text), cik, "us-gaap", concept, unit, start, end, as_of)

    def test_real_revenue(self):
        r = self.fact(REV_AAPL, AAPL, REV, "USD", *FY26, "2026-11-30")
        assert r["found"] and r["filings"] == 1
        assert r["first"] == r["latest"] == {"value_micro": 478_834_000_000_000_000, "accession": "0000320193-26-000026",
                                             "form": "10-K", "filed": "2026-11-03"}

    def test_real_eps_repeated_in_later_10k(self):
        r = self.fact(EPS_AAPL, AAPL, "EarningsPerShareDiluted", "USD/shares", *FY25, "2026-11-30")
        assert r["filings"] == 2 and r["first"]["value_micro"] == r["latest"]["value_micro"] == 7_460_000
        assert (r["first"]["accession"], r["latest"]["accession"]) == ("0000320193-25-000079", "0000320193-26-000026")
        early = self.fact(EPS_AAPL, AAPL, "EarningsPerShareDiluted", "USD/shares", *FY25, "2026-11-02")
        assert early["filings"] == 1 and early["latest"] == early["first"]

    def test_real_restatement_first_vs_latest(self):
        r = self.fact(REV_RDI, RDI, "Revenues", "USD", "2011-01-01", "2011-12-31", "2026-11-30")
        assert r["filings"] == 4
        assert (r["first"]["value_micro"], r["first"]["filed"]) == (245_805_000_000_000, "2012-03-15")
        assert (r["latest"]["value_micro"], r["latest"]["filed"]) == (254_430_000_000_000, "2015-03-17")
        mid = self.fact(REV_RDI, RDI, "Revenues", "USD", "2011-01-01", "2011-12-31", "2014-12-31")
        assert mid["latest"]["value_micro"] == 244_979_000_000_000 and mid["filings"] == 3

    def test_real_amended_quarter(self):
        r = self.fact(REV_RDI, RDI, "Revenues", "USD", "2010-01-01", "2010-06-30", "2026-11-30")
        assert r["first"]["form"] == "10-Q/A" and r["first"]["value_micro"] == 115_021_000_000_000

    def test_not_reported(self):
        assert self.fact(REV_AAPL, AAPL, REV, "EUR", *FY26, "2026-11-30") == {"found": False}           # unit
        assert self.fact(REV_AAPL, AAPL, REV, "USD", "2025-09-28", "2026-09-27", "2026-11-30") == {"found": False}
        assert self.fact(REV_AAPL, AAPL, REV, "USD", *FY26, "2026-11-02") == {"found": False}          # before the 10-K
        assert self.fact(REV_AAPL, AAPL, REV, "USD", "", FY26[1], "2026-11-30") == {"found": False}    # instant vs duration

    def test_moving_frame_and_extra_fields_do_not_matter(self):
        d = J(REV_AAPL)
        base = M.ge_parse_concept(d, AAPL, "us-gaap", REV, "USD", *FY26, "2026-11-30")
        for e in d["units"]["USD"]:
            e.pop("frame", None); e["fy"] = "1999"
        d["entityName"] = "Renamed"
        assert M.ge_parse_concept(d, AAPL, "us-gaap", REV, "USD", *FY26, "2026-11-30") == base

    def test_non_periodic_forms_are_ignored(self):
        d = J(REV_AAPL)
        d["units"]["USD"].append({"start": FY26[0], "end": FY26[1], "val": "1", "accn": "0000000000-26-000001",
                                  "fy": "2026", "fp": "FY", "form": "S-1", "filed": "2026-10-01"})
        r = M.ge_parse_concept(d, AAPL, "us-gaap", REV, "USD", *FY26, "2026-11-30")
        assert r["first"]["accession"] == "0000320193-26-000026" and r["filings"] == 1

    def test_inconsistent_payloads_are_none(self):
        d = J(REV_AAPL)
        assert M.ge_parse_concept(d, RDI, "us-gaap", REV, "USD", *FY26, "2026-11-30") is None
        assert M.ge_parse_concept(d, AAPL, "us-gaap", "Revenues", "USD", *FY26, "2026-11-30") is None
        assert M.ge_parse_concept(d, AAPL, "ifrs-full", REV, "USD", *FY26, "2026-11-30") is None
        two = J(REV_AAPL)
        e = next(x for x in two["units"]["USD"] if x["end"] == FY26[1] and x.get("start") == FY26[0])
        two["units"]["USD"].append(dict(e, val="1"))                          # same filing, other value
        assert M.ge_parse_concept(two, AAPL, "us-gaap", REV, "USD", *FY26, "2026-11-30") is None
        for field, val in (("val", "NaN"), ("val", 4.7e11), ("accn", "x"), ("filed", "2026/11/03")):
            bad = J(REV_AAPL)
            next(x for x in bad["units"]["USD"] if x["end"] == FY26[1] and x.get("start") == FY26[0])[field] = val
            assert M.ge_parse_concept(bad, AAPL, "us-gaap", REV, "USD", *FY26, "2026-11-30") is None
        for junk in (None, [], "x", {"cik": "320193"}):
            assert M.ge_parse_concept(junk, AAPL, "us-gaap", REV, "USD", *FY26, "2026-11-30") is None


# ------------------------------------------------------------------ contract: filing covenants

def add_filing(ec, cik, form, lo, hi, item=""):
    return ec.add_filing_covenant(cik, form, lo, hi, item, BEN)


class TestFilingCovenant:
    def test_10k_filed_by_deadline_is_met(self, ec, direct_vm):
        mock_aapl(direct_vm)
        i = add_filing(ec, "320193", "10-K", "2026-09-27", "2026-11-25")
        c = ec.settle(i)
        assert (c["status"], c["outcome"]) == ("met", "release")
        assert c["evidence"] == {"accession": "0000320193-26-000026", "filing_date": "2026-11-03",
                                 "accepted": "2026-11-03T13:05:15Z", "form": "10-K", "items": "", "count": 1}
        assert direct_vm.run_validator() is True
        assert ec.covenant(i) == c

    def test_8k_item(self, ec, direct_vm):
        mock_aapl(direct_vm)
        c = ec.settle(add_filing(ec, "320193", "8-K", "2026-10-01", "2026-11-30", "2.02"))
        assert c["evidence"]["accession"] == "0000320193-26-000024" and c["evidence"]["items"] == "2.02,9.01"
        c = ec.settle(add_filing(ec, "320193", "8-K", "2026-10-01", "2026-11-30", "1.01"))
        assert c["status"] == "breached"

    def test_amendment_does_not_count_as_original(self, ec, direct_vm):
        mock_aapl(direct_vm)
        assert ec.settle(add_filing(ec, "320193", "10-K/A", "2026-01-01", "2026-11-30"))["status"] == "breached"
        # Apple filed an 8-K/A with item 5.02 on 2026-09-01; it is not an 8-K
        assert ec.settle(add_filing(ec, "320193", "8-K", "2026-08-15", "2026-09-30", "5.02"))["status"] == "breached"
        assert ec.settle(add_filing(ec, "320193", "8-K/A", "2026-08-15", "2026-09-30", "5.02"))["status"] == "met"

    def test_real_late_filer_and_its_amendments(self, ec, direct_vm):
        mock(direct_vm, sub_url(RDI), SUB_RDI)
        late = ec.settle(add_filing(ec, "716634", "10-K", "2026-01-01", "2026-03-16"))
        assert (late["status"], late["outcome"], late["evidence"]) == ("breached", "refund", {})
        ok = ec.settle(add_filing(ec, "716634", "10-K", "2026-01-01", "2026-04-15"))
        assert ok["evidence"]["accession"] == "0000716634-26-000005" and ok["evidence"]["filing_date"] == "2026-03-31"
        amend = ec.settle(add_filing(ec, "716634", "10-K/A", "2026-01-01", "2026-06-30"))
        assert amend["evidence"]["accession"] == "0000716634-26-000010" and amend["evidence"]["count"] == 2

    def test_old_window_reads_the_older_page(self, ec, direct_vm):
        mock_aapl(direct_vm)
        c = ec.settle(add_filing(ec, "320193", "10-K", "2014-10-01", "2014-12-31"))
        assert c["evidence"]["accession"] == "0001193125-14-383437"
        assert direct_vm.run_validator() is True

    def test_pre_2004_item_numbers(self, ec, direct_vm):
        mock_aapl(direct_vm)
        c = ec.settle(add_filing(ec, "320193", "8-K", "2004-01-01", "2004-06-30", "12"))
        assert (c["evidence"]["accession"], c["evidence"]["items"], c["evidence"]["count"]) == ("0001104659-04-000896", "12,7", 2)

    def test_older_page_down_is_unknown(self, ec, direct_vm):
        mock(direct_vm, sub_url(AAPL), SUB_AAPL)
        mock(direct_vm, page_url("CIK0000320193-submissions-001.json"), "busy", status=503)
        i = add_filing(ec, "320193", "10-K", "2014-10-01", "2014-12-31")
        with direct_vm.expect_revert("no agreed answer"):
            ec.settle(i)
        assert ec.covenant(i)["status"] == "open"

    def test_recent_window_does_not_touch_the_older_page(self, ec, direct_vm):
        mock(direct_vm, sub_url(AAPL), SUB_AAPL)
        mock(direct_vm, page_url("CIK0000320193-submissions-001.json"), "busy", status=503)
        assert ec.settle(add_filing(ec, "320193", "10-K", "2026-09-27", "2026-11-25"))["status"] == "met"

    def test_too_many_pages_is_unknown(self, ec, direct_vm):
        d = json.loads(SUB_AAPL)
        d["filings"]["files"] = [{"name": f"CIK0000320193-submissions-00{n}.json", "filingCount": 1,
                                  "filingFrom": "2000-01-01", "filingTo": "2015-10-17"} for n in range(1, 5)]
        mock(direct_vm, sub_url(AAPL), json.dumps(d))
        with direct_vm.expect_revert("no agreed answer"):
            ec.settle(add_filing(ec, "320193", "10-K", "2014-10-01", "2014-12-31"))

    def test_unknown_cik_has_no_filings(self, ec, direct_vm):
        mock(direct_vm, sub_url("0000000001"), NF_SUB, status=404, ctype="application/xml")
        assert ec.settle(add_filing(ec, "1", "10-K", "2026-01-01", "2026-11-30"))["status"] == "breached"

    @pytest.mark.parametrize("body,status", [(REFUSED, 403), ("", 429), ("upstream", 502), ("<html>404</html>", 404),
                                             ("{not json", 200), ('{"cik":"0000716634","filings":{}}', 200)])
    def test_outage_or_refusal_reverts_and_stays_open(self, ec, direct_vm, body, status):
        mock(direct_vm, sub_url(AAPL), body, status=status)
        i = add_filing(ec, "320193", "10-K", "2026-09-27", "2026-11-25")
        with direct_vm.expect_revert("no agreed answer"):
            ec.settle(i)
        assert ec.covenant(i)["status"] == "open"

    def test_refused_validator_does_not_confirm_a_breach(self, ec, direct_vm):
        mock_aapl(direct_vm)
        ec.settle(add_filing(ec, "320193", "10-K/A", "2026-01-01", "2026-11-30"))      # leader: breached
        direct_vm.clear_mocks()
        mock(direct_vm, sub_url(AAPL), REFUSED, status=403)
        assert direct_vm.run_validator() is False

    def test_validator_that_sees_another_index_rejects(self, ec, direct_vm):
        mock_aapl(direct_vm)
        ec.settle(add_filing(ec, "320193", "10-K", "2026-09-27", "2026-11-25"))
        direct_vm.clear_mocks()
        d = json.loads(SUB_AAPL)
        i = d["filings"]["recent"]["accessionNumber"].index("0000320193-26-000026")
        d["filings"]["recent"]["filingDate"][i] = "2026-11-26"                           # filed after the deadline
        mock(direct_vm, sub_url(AAPL), json.dumps(d))
        assert direct_vm.run_validator() is False

    def test_settled_is_final(self, ec, direct_vm):
        mock_aapl(direct_vm)
        i = add_filing(ec, "320193", "10-K", "2026-09-27", "2026-11-25")
        c = ec.settle(i)
        direct_vm.clear_mocks()
        assert ec.settle(i) == c

    def test_too_early(self, ec, direct_vm):
        i = add_filing(ec, "320193", "10-K", "2026-09-27", "2026-12-03")
        with direct_vm.expect_revert("from 2026-12-05"):
            ec.settle(i)
        assert ec.covenant(i)["status"] == "open" and ec.covenant_count() == 1

    @pytest.mark.parametrize("args,msg", [
        (("AAPL", "10-K", "2026-01-01", "2026-03-01", "", BEN), "CIK"),
        (("320193", "10-K;", "2026-01-01", "2026-03-01", "", BEN), "form"),
        (("320193", "8-K", "2026-01-01", "2026-03-01", "2.2", BEN), "item"),
        (("320193", "8-K", "2026-01-01", "2026-03-01", "2.02,9.01", BEN), "item"),
        (("320193", "10-K", "2026-03-02", "2026-03-01", "", BEN), "not be after"),
        (("320193", "10-K", "2026-02-30", "2026-03-01", "", BEN), "real calendar date"),
        (("320193", "10-K", "2026-01-01", "03/01/2026", "", BEN), "YYYY-MM-DD"),
        (("320193", "10-K", "2026-01-01", "2026-03-01", "", "alice"), "beneficiary"),
    ])
    def test_bad_inputs(self, ec, direct_vm, args, msg):
        with direct_vm.expect_revert(msg):
            ec.add_filing_covenant(*args)


# ------------------------------------------------------------------ contract: metric covenants

def add_metric(ec, cik, concept, unit, period, as_of, op, thr, basis):
    return ec.add_metric_covenant(cik, "us-gaap", concept, unit, period[0], period[1], as_of, op, thr, basis, BEN)


class TestMetricCovenant:
    def test_revenue_threshold_met(self, ec, direct_vm):
        mock(direct_vm, concept_url(AAPL, REV), REV_AAPL)
        c = ec.settle(add_metric(ec, "320193", REV, "USD", FY26, "2026-11-30", ">=", 450_000_000_000 * 10 ** 6, "first"))
        assert (c["status"], c["outcome"]) == ("met", "release")
        assert c["evidence"]["value_micro"] == 478_834_000_000_000_000
        assert c["evidence"]["accession"] == "0000320193-26-000026"
        assert direct_vm.run_validator() is True

    def test_eps_threshold_breached(self, ec, direct_vm):
        mock(direct_vm, concept_url(AAPL, "EarningsPerShareDiluted"), EPS_AAPL)
        c = ec.settle(add_metric(ec, "320193", "EarningsPerShareDiluted", "USD/shares", FY25, "2026-11-30", ">=", 8_000_000, "first"))
        assert (c["status"], c["evidence"]["value_micro"]) == ("breached", 7_460_000)
        c = ec.settle(add_metric(ec, "320193", "EarningsPerShareDiluted", "USD/shares", FY25, "2026-11-30", "<=", 8_000_000, "first"))
        assert c["status"] == "met"

    def test_restated_figure_basis_decides(self, ec, direct_vm):
        mock(direct_vm, concept_url(RDI, "Revenues"), REV_RDI)
        p = ("2011-01-01", "2011-12-31")
        first = ec.settle(add_metric(ec, "716634", "Revenues", "USD", p, "2026-11-30", ">=", 250_000_000 * 10 ** 6, "first"))
        latest = ec.settle(add_metric(ec, "716634", "Revenues", "USD", p, "2026-11-30", ">=", 250_000_000 * 10 ** 6, "latest"))
        assert (first["status"], first["evidence"]["value_micro"]) == ("breached", 245_805_000_000_000)
        assert (latest["status"], latest["evidence"]["value_micro"]) == ("met", 254_430_000_000_000)
        assert latest["evidence"]["filings"] == 4 and latest["evidence"]["first_value_micro"] == 245_805_000_000_000

    def test_concept_never_reported_is_breached(self, ec, direct_vm):
        mock(direct_vm, concept_url(AAPL, "NoSuchConceptGledgar"), NF_CONCEPT, status=404, ctype="application/xml")
        c = ec.settle(add_metric(ec, "320193", "NoSuchConceptGledgar", "USD", FY26, "2026-11-30", ">=", 1, "first"))
        assert (c["status"], c["evidence"]) == ("breached", {"reported": False})

    def test_not_reported_by_as_of_is_breached(self, ec, direct_vm):
        mock(direct_vm, concept_url(AAPL, REV), REV_AAPL)
        c = ec.settle(add_metric(ec, "320193", REV, "USD", FY26, "2026-11-02", ">=", 1, "first"))
        assert c["status"] == "breached"

    @pytest.mark.parametrize("body,status", [(REFUSED, 403), ("", 500), ("[]", 200)])
    def test_outage_reverts(self, ec, direct_vm, body, status):
        mock(direct_vm, concept_url(AAPL, REV), body, status=status)
        i = add_metric(ec, "320193", REV, "USD", FY26, "2026-11-30", ">=", 1, "first")
        with direct_vm.expect_revert("no agreed answer"):
            ec.settle(i)
        assert ec.covenant(i)["status"] == "open"

    def test_validator_seeing_a_restatement_rejects(self, ec, direct_vm):
        mock(direct_vm, concept_url(AAPL, REV), REV_AAPL)
        ec.settle(add_metric(ec, "320193", REV, "USD", FY26, "2026-11-30", ">=", 1, "latest"))
        direct_vm.clear_mocks()
        mock(direct_vm, concept_url(AAPL, REV), REV_AAPL.replace("478834000000", "478833000000"))
        assert direct_vm.run_validator() is False

    @pytest.mark.parametrize("over,msg", [
        ({"taxonomy": "gaap"}, "taxonomy"), ({"concept": "Revenues.json"}, "concept"), ({"unit": "US D"}, "unit"),
        ({"start": "2026-09-26"}, "start must be before end"), ({"as_of": "2026-09-01"}, "as_of must not be before"),
        ({"op": ">"}, "op must be"), ({"basis": "average"}, "basis must be"),
    ])
    def test_bad_inputs(self, ec, direct_vm, over, msg):
        a = {"cik": "320193", "taxonomy": "us-gaap", "concept": REV, "unit": "USD", "start": FY26[0], "end": FY26[1],
             "as_of": "2026-11-30", "op": ">=", "threshold_micro": 1, "basis": "first", "beneficiary": BEN}
        a.update(over)
        with direct_vm.expect_revert(msg):
            ec.add_metric_covenant(*a.values())

    def test_as_of_too_recent(self, ec, direct_vm):
        i = add_metric(ec, "320193", REV, "USD", FY26, "2026-12-03", ">=", 1, "first")
        with direct_vm.expect_revert("too early"):
            ec.settle(i)


# ------------------------------------------------------------------ contract: verify_filing

class TestVerifyFiling:
    def test_found_stored_and_served_from_storage(self, ec, direct_vm):
        mock_aapl(direct_vm, with_page=False)
        r = ec.verify_filing("320193", "0000320193-26-000026")
        assert r == {"found": True, "cik": AAPL, "accession": "0000320193-26-000026", "form": "10-K",
                     "filing_date": "2026-11-03", "report_date": "2026-09-26", "accepted": "2026-11-03T13:05:15Z", "items": ""}
        assert direct_vm.run_validator() is True
        direct_vm.clear_mocks()
        assert ec.verify_filing("320193", "000032019326000026") == r == ec.filing("320193", "0000320193-26-000026")

    def test_filing_by_an_agent_prefix(self, ec, direct_vm):
        mock_aapl(direct_vm, with_page=False)
        assert ec.verify_filing("320193", "0001140361-26-042798")["items"] == "8.01,9.01"

    def test_old_accession_reads_the_older_page(self, ec, direct_vm):
        mock_aapl(direct_vm)
        assert ec.verify_filing("320193", "0001193125-14-383437")["filing_date"] == "2014-10-27"

    def test_not_found_is_not_stored(self, ec, direct_vm):
        mock_aapl(direct_vm)
        assert ec.verify_filing("320193", "0000320193-26-999999") == {"found": False}
        assert ec.filing("320193", "0000320193-26-999999") == {}
        # an RDI filing is not in Apple's index
        assert ec.verify_filing("320193", "0000716634-26-000005") == {"found": False}

    def test_filing_inside_the_settle_window_is_unknown(self, ec, direct_vm):
        mock_aapl(direct_vm, with_page=False)
        with direct_vm.expect_revert("no agreed answer"):
            ec.verify_filing("320193", "0001140361-26-046868")              # filed 2026-12-03

    def test_refused_reverts(self, ec, direct_vm):
        mock(direct_vm, sub_url(AAPL), REFUSED, status=403)
        with direct_vm.expect_revert("no agreed answer"):
            ec.verify_filing("320193", "0000320193-26-000026")

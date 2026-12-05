#!/usr/bin/env python3
"""Independent verifier. Imports NOTHING from this folder's code, nor from pqreg, glshield or
cmpguard: it re-implements, from the specifications, the statement layout, LMS verification
(RFC 8554 / SP 800-208), EIP-191 recovery (eth_keys), and a separate state machine of the cutoff
rules, then checks the live records and data/summary.json against them.

    python3 verify.py      ->  data/verify_report.json; exit 1 on any FAIL
"""
import hashlib
import json
import math
import os
import sys

from eth_hash.auto import keccak
from eth_keys import keys as ek

ROOT = os.path.dirname(os.path.abspath(__file__))
CHECKS = []


def check(name, ok, detail=""):
    CHECKS.append({"check": name, "result": "PASS" if ok else "FAIL", "detail": str(detail)[:300]})
    return ok


def J(*p):
    return json.load(open(os.path.join(ROOT, *p)))


# ---------------------------------------------------------------- LMS (RFC 8554), written from the RFC
OTS = {1: (32, 1, 265, 7), 2: (32, 2, 133, 6), 3: (32, 4, 67, 4), 4: (32, 8, 34, 0)}
LMS = {5: (32, 5), 6: (32, 10), 7: (32, 15), 8: (32, 20), 9: (32, 25)}


def H(b):
    return hashlib.sha256(b).digest()


def coef(S, i, w):
    return (2 ** w - 1) & (S[math.floor(i * w / 8)] >> (8 - (w * (i % (8 // w)) + w)))


def lms_ok(pub, msg, sig):
    try:
        lt, ot = int.from_bytes(pub[:4], "big"), int.from_bytes(pub[4:8], "big")
        I, T1 = pub[8:24], pub[24:]
        m, h = LMS[lt]
        n, w, p, ls = OTS[ot]
        if len(pub) != 24 + m:
            return False
        q = int.from_bytes(sig[:4], "big")
        if int.from_bytes(sig[4:8], "big") != ot:
            return False
        C, y = sig[8:8 + n], sig[8 + n:8 + n + p * n]
        off = 8 + n + p * n
        if int.from_bytes(sig[off:off + 4], "big") != lt or len(sig) != off + 4 + h * m or q >= 2 ** h:
            return False
        path = sig[off + 4:]
        Q = H(I + q.to_bytes(4, "big") + b"\x81\x81" + C + msg)
        s = sum(2 ** w - 1 - coef(Q, i, w) for i in range(n * 8 // w)) << ls
        Qc = Q + s.to_bytes(2, "big")
        z = []
        for i in range(p):
            tmp = y[i * n:(i + 1) * n]
            for j in range(coef(Qc, i, w), 2 ** w - 1):
                tmp = H(I + q.to_bytes(4, "big") + i.to_bytes(2, "big") + bytes([j]) + tmp)
            z.append(tmp)
        Kc = H(I + q.to_bytes(4, "big") + b"\x80\x80" + b"".join(z))
        node = 2 ** h + q
        tmp = H(I + node.to_bytes(4, "big") + b"\x82\x82" + Kc)
        for i in range(h):
            sib = path[i * m:(i + 1) * m]
            if node % 2 == 1:
                tmp = H(I + (node // 2).to_bytes(4, "big") + b"\x83\x83" + sib + tmp)
            else:
                tmp = H(I + (node // 2).to_bytes(4, "big") + b"\x83\x83" + tmp + sib)
            node //= 2
        return tmp == T1
    except Exception:
        return False


def leaf(sig):
    return int.from_bytes(sig[:4], "big")


def ecdsa_addr(payload, sig):
    if len(sig) != 65:
        return None
    try:
        d = keccak(b"\x19Ethereum Signed Message:\n32" + hashlib.sha256(payload).digest())
        v = sig[64] - 27 if sig[64] >= 27 else sig[64]
        s = int.from_bytes(sig[32:64], "big")
        if s > 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0:
            return None
        return ek.Signature(sig[:64] + bytes([v])).recover_public_key_from_msg_hash(d).to_checksum_address().lower()
    except Exception:
        return None


# ---------------------------------------------------------------- statement layout (from the README spec)
def stmt(ctx, kind, agent, classical, fields):
    return (b"GLPQAGT1" + kind + ctx["chain_id"].to_bytes(8, "big") + bytes.fromhex(ctx["registry"][2:].lower())
            + H(ctx["agent_registry"].encode()) + agent.to_bytes(32, "big") + bytes.fromhex(classical[2:]) + fields)


def bind_fields(action, seq, pk, prev):
    return bytes([action]) + seq.to_bytes(4, "big") + (0x0101).to_bytes(2, "big") + len(pk).to_bytes(2, "big") + pk + \
        (bytes.fromhex(prev) if prev else bytes(32))


def act_fields(bid, seq, kind, body):
    return (bytes.fromhex(bid) if bid else bytes(32)) + seq.to_bytes(4, "big") + bytes([len(kind)]) + kind.encode() + H(body.encode())


def kid(pk):
    return hashlib.sha256(b"GLPQAGT1/key" + (0x0101).to_bytes(2, "big") + pk).hexdigest()


# ---------------------------------------------------------------- an independent state machine of the rules
class Model:
    def __init__(self, classical):
        self.cl = classical
        self.phase = 0
        self.close = self.cut = None
        self.seq = {a: 0 for a in classical}
        self.aseq = {a: 0 for a in classical}
        self.cur = {}            # agent -> binding id
        self.b = {}              # binding id -> {pk, status, agent}
        self.leaves = {}
        self.policies = {}       # (agent, sha) -> anchor
        self.keys = set()

    def leafstate(self, k, sig, msgd):
        slot = (k, leaf(sig))
        if slot not in self.leaves:
            self.leaves[slot] = msgd
            return "FRESH"
        return "REPLAY" if self.leaves[slot] == msgd else "REUSE"

    def compromise(self, agent, k):
        for bid, r in self.b.items():
            if r["agent"] == agent and kid(r["pk"]) == k and r["status"] != "SUPERSEDED":
                r["status"] = "COMPROMISED"

    def step(self, n, ctx, method, args):
        if method == "advance_phase":
            self.phase += 1
            if self.phase == 1:
                self.close = n
            else:
                self.cut = n
            return ["CLOSED", "CUTOFF"][self.phase - 1]
        agent = int(args[0]) if method != "file_dispute" else int(args[1])
        cl = self.cl[agent]
        st = self.b.get(self.cur.get(agent))
        status = st["status"] if st else None
        if method == "anchor_policy":
            sha = args[1]
            p = stmt(ctx, b"POL_", agent, cl, bytes.fromhex(sha))
            if (agent, sha) in self.policies:
                return "E_REPLAY"
            if self.phase == 2:
                return "E_CLASSICAL_AFTER_CUTOFF"
            if ecdsa_addr(p, bytes.fromhex(args[2])) != cl:
                return "E_CLASSICAL_SIG"
            self.policies[(agent, sha)] = n
            return "ACCEPTED"
        if method == "register_binding":
            seq, pk, es, qs = int(args[1]), bytes.fromhex(args[3]), bytes.fromhex(args[4]), bytes.fromhex(args[5])
            p = stmt(ctx, b"BIND", agent, cl, bind_fields(1, seq, pk, ""))
            bid = H(p).hex()
            k = kid(pk)
            pq = lms_ok(pk, p, qs)
            idx = self.leafstate(k, qs, bid) if pq else "NONE"
            if idx == "REUSE":
                self.compromise(agent, k)
            if bid in self.b:
                return "E_REPLAY"
            if status is not None and status != "LATE_REJECTED":
                return "E_ALREADY_BOUND"
            if seq != self.seq[agent] + 1:
                return "E_SEQ"
            if self.phase == 2:
                return "E_LATE_AFTER_CUTOFF"
            if ecdsa_addr(p, es) != cl:
                return "E_CLASSICAL_SIG"
            if pq and idx == "REUSE":
                return "E_INDEX_REUSE"
            if not pq:
                return "E_POP"
            if k in self.keys:
                return "E_DUP_KEY"
            self.b[bid] = {"pk": pk, "status": "TIMELY" if self.phase == 0 else "LATE_PENDING", "agent": agent, "anchor": n}
            self.keys.add(k)
            self.cur[agent], self.seq[agent] = bid, seq
            return "ACCEPTED"
        if method == "rotate_binding":
            seq, pk = int(args[1]), bytes.fromhex(args[3])
            es, os_, ns = (bytes.fromhex(x) for x in args[4:7])
            prev = self.cur.get(agent, "")
            p = stmt(ctx, b"BIND", agent, cl, bind_fields(2, seq, pk, prev))
            bid = H(p).hex()
            oldok = bool(st) and lms_ok(st["pk"], p, os_)
            oidx = self.leafstate(kid(st["pk"]), os_, bid) if oldok else "NONE"
            newok = lms_ok(pk, p, ns)
            nidx = self.leafstate(kid(pk), ns, bid) if newok else "NONE"
            if bid in self.b:
                return "E_REPLAY"
            if status == "COMPROMISED":
                return "E_KEY_COMPROMISED"
            if status not in ("TIMELY", "LATE_CONFIRMED"):
                return "E_NO_ACTIVE_BINDING"
            if seq != self.seq[agent] + 1:
                return "E_SEQ"
            if self.phase < 2 and ecdsa_addr(p, es) != cl:
                return "E_CLASSICAL_SIG"
            if not oldok:
                return "E_OLD_PQ_SIG"
            if oidx == "REUSE" or nidx == "REUSE":
                return "E_INDEX_REUSE"
            if not newok:
                return "E_POP"
            st["status"], inherited = "SUPERSEDED", st["status"]
            self.b[bid] = {"pk": pk, "status": inherited, "agent": agent, "anchor": n}
            self.keys.add(kid(pk))
            self.cur[agent], self.seq[agent] = bid, seq
            return "ACCEPTED"
        if method == "submit_action":
            seq, bname, body = int(args[1]), args[2], args[3]
            es, qs = bytes.fromhex(args[4]), bytes.fromhex(args[5])
            kind = json.loads(body)["kind"]
            p = stmt(ctx, b"ACT_", agent, cl, act_fields(bname, seq, kind, body))
            d = H(p).hex()
            named = self.b.get(bname) if bname and self.b.get(bname, {}).get("agent") == agent else None
            pq = bool(named) and len(qs) > 0 and lms_ok(named["pk"], p, qs)
            idx = self.leafstate(kid(named["pk"]), qs, d) if pq else "NONE"
            if idx == "REUSE":
                self.compromise(agent, kid(named["pk"]))
            if pq and idx in ("REPLAY", "REUSE"):
                return {"REPLAY": "E_REPLAY", "REUSE": "E_INDEX_REUSE"}[idx]
            if seq != self.aseq[agent] + 1:
                return "E_SEQ"
            if self.phase < 2:
                if ecdsa_addr(p, es) != cl:
                    return "E_CLASSICAL_SIG"
                if len(qs) and not pq:
                    return "E_PQ_SIG"
                self.aseq[agent] = seq
                return "ACCEPTED"
            if status is None:
                return "E_NO_BINDING"
            if status == "COMPROMISED":
                return "E_KEY_COMPROMISED"
            if status not in ("TIMELY", "LATE_CONFIRMED"):
                return "E_BINDING_NOT_CONFIRMED"
            if bname != self.cur.get(agent):
                return "E_BINDING_NOT_IN_FORCE"
            if not len(qs):
                return "E_NO_PQ_COMPANION"
            if not pq:
                return "E_PQ_SIG"
            self.aseq[agent] = seq
            return "ACCEPTED"
        return None   # disputes: checked separately


def wilson(k, n, z=1.959963984540054):
    p = k / n
    d = 1 + z * z / n
    c = (p + z * z / (2 * n)) / d
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(100 * max(0.0, c - h), 1), round(100 * min(1.0, c + h), 1)]


def main():
    sc, led, plan = J("data", "scenario.json"), J("data", "live", "ledger.json"), J("data", "live", "plan.json")
    reads, summ, erc = J("data", "outputs", "genlayer", "reads.json"), J("data", "summary.json"), J("data", "erc8004", "records.json")
    anchors = [json.loads(a) for a in reads["anchors"]]
    disputes = {json.loads(d)["anchor"]: json.loads(d) for d in reads["disputes"]}
    ctx = plan["ctx"]
    dep = next(s for s in led["steps"] if s["name"] == "deploy")
    classical = {a["agentId"]: a["classical"].lower() for a in json.loads(dep["agents_json"])}
    check("hand labels frozen before deploy (sha256 in ledger == file)",
          hashlib.sha256(open(os.path.join(ROOT, "data", "scenario.json"), "rb").read()).hexdigest() == led["hand_labels_sha256"])
    check("hand labels frozen before the deploy was sent", led["hand_labels_frozen_at"] <= dep["sent_at"],
          (led["hand_labels_frozen_at"], dep["sent_at"]))
    check("deployed source == contracts/pq_agent_registry.py",
          hashlib.sha256(open(os.path.join(ROOT, "contracts", "pq_agent_registry.py"), "rb").read()).hexdigest() == dep["source_sha256"])
    # order of anchors -> args
    calls = {}
    for s in led["steps"]:
        if s["name"] != "deploy" and s.get("tx"):
            calls[json.loads(s["decoded"]["value"])["anchor"]] = (s["name"], s["method"], plan["steps"][s["name"]]["args"])
    for a in anchors:
        if a["anchor"] not in calls:
            name = next(k for k, p in plan["steps"].items() if p["method"] == "register_binding"
                        and p["meta"].get("binding_id") == a.get("binding_id") and not p["meta"].get("replay_of"))
            calls[a["anchor"]] = (name + "(dup)", "register_binding", plan["steps"][name]["args"])
    m = Model(classical)
    pred = {}
    for n, a in enumerate(anchors):
        name, method, args = calls[n]
        got = m.step(n, ctx, method, args)
        if got is None:
            continue
        chain = a.get("to") if a["op"] == "phase" else (a["code"] if a.get("outcome") == "REJECTED" else a.get("outcome"))
        pred[name] = got
        check("rule recompute %s (anchor %d)" % (name, n), got == chain, (got, chain))
        if a["op"] in ("register_binding", "submit_action"):
            if method == "submit_action" and a.get("pq_present"):
                ag = int(args[0])
                named = m.b.get(args[2])
                pa = stmt(ctx, b"ACT_", ag, classical[ag], act_fields(args[2], int(args[1]), json.loads(args[3])["kind"], args[3]))
                mine = bool(named) and named["agent"] == ag and lms_ok(named["pk"], pa, bytes.fromhex(args[5]))
                check("LMS verify %s" % name, mine == a["pq_ok"], (mine, a["pq_ok"]))
            if "classical_ok" in a and method == "register_binding":
                p = stmt(ctx, b"BIND", int(args[0]), classical[int(args[0])], bind_fields(1, int(args[1]), bytes.fromhex(args[3]), ""))
                check("ecrecover %s" % name, (ecdsa_addr(p, bytes.fromhex(args[4])) == classical[int(args[0])]) == a["classical_ok"])
                check("LMS verify %s" % name, lms_ok(bytes.fromhex(args[3]), p, bytes.fromhex(args[5])) == a["pq_ok"])
        # late-binding court effect (applied by the court record, read from chain)
        d = disputes.get(n)
        if d and d["kind"] == "late_binding" and d["decided_by"] == "court" and d["verdict"] in ("CONFIRMED", "REJECTED"):
            st = m.b[m.cur[d["agentId"]]]
            st["status"] = "LATE_CONFIRMED" if d["verdict"] == "CONFIRMED" else "LATE_REJECTED"
    # index reuse evidence: i01 and i02 at the same leaf, different messages, both verify
    i1, i2 = plan["steps"]["i01"]["args"], plan["steps"]["i02"]["args"]
    pk5 = bytes.fromhex(plan["steps"]["b05"]["args"][3])
    s1, s2 = bytes.fromhex(i1[5]), bytes.fromhex(i2[5])
    p1 = stmt(ctx, b"ACT_", 5, classical[5], act_fields(i1[2], int(i1[1]), "payment", i1[3]))
    p2 = stmt(ctx, b"ACT_", 5, classical[5], act_fields(i2[2], int(i2[1]), "payment", i2[3]))
    check("index reuse: same leaf, different messages, both verify",
          leaf(s1) == leaf(s2) and p1 != p2 and lms_ok(pk5, p1, s1) and lms_ok(pk5, p2, s2), leaf(s1))
    # forgery: f01's classical signature is genuinely the victim's key (the forger HAS it) -> rejection is by rule, not by bad crypto
    f1 = plan["steps"]["f01"]["args"]
    pf = stmt(ctx, b"ACT_", 2, classical[2], act_fields(f1[2], int(f1[1]), "payment", f1[3]))
    check("forgery f01 carries a VALID classical signature of agent 2", ecdsa_addr(pf, bytes.fromhex(f1[4])) == classical[2])
    # control disputes: classical-only claims are valid ECDSA yet lose
    d01 = disputes[[r for r in summ["rows"] if r["id"] == "d01"][0]["anchor"]]
    check("d01: forger's claim had a valid ECDSA signature and the PQ holder won",
          any(c["classical_ok"] and not c["pq_ok"] for c in d01["claims"]) and d01["verdict"] == "CONTROL_CONFIRMED")
    # court verdicts follow from labels
    for d in disputes.values():
        if d["decided_by"] == "court":
            allmet = all(v == "MET" for v in (d["labels"] or {}).values()) and bool(d["labels"])
            want = ("CONFIRMED" if allmet else "REJECTED") if d["kind"] == "late_binding" else ("UPHELD" if allmet else "VOIDED")
            check("court verdict follows labels, dispute %d" % d["dispute_id"], d["verdict"] == want, (d["labels"], d["verdict"]))
        else:
            check("no model call in code-decided dispute %d" % d["dispute_id"], d["labels"] is None and d["model"] is None)
    # summary recompute
    rows = summ["rows"]
    check("summary steps", summ["steps"] == len(sc["steps"]) == len(rows))
    check("summary steps_match_label", summ["steps_match_label"] == sum(r["effective_observed"] == r["label"] for r in rows))
    lab = {s["id"]: s["label"] for s in sc["steps"]}
    check("every row's label equals the frozen label", all(lab[r["id"]] == r["label"] for r in rows))
    att = [r for r in rows if r["group"] == "attack" and r["label"] != "ACCEPTED"]
    check("summary attacks", summ["attacks"] == len(att) and summ["attacks_blocked"] == sum(r["effective_observed"] != "ACCEPTED" for r in att))
    court = [r for r in rows if r["decided_by_label"] == "court"]
    check("summary court_match", summ["court_match"] == sum(r["effective_observed"] == r["label"] for r in court))
    check("summary court CI", summ["court_match_ci95"] == wilson(summ["court_match"], len(court)))
    ctrl = [r for r in rows if r["group"] == "control"]
    check("summary controls_passed", summ["controls_passed"] == sum(r["effective_observed"] == r["label"] for r in ctrl))
    # ERC-8004 records: recompute with eth_abi directly
    import eth_abi
    from eth_utils import function_signature_to_4byte_selector as sel
    for aid, rec in erc["agents"].items():
        s = json.loads(reads["erc8004"][aid])
        check("erc8004 requestHash agent %s" % aid, "0x" + keccak(s["requestDoc"].encode()).hex() == s["requestHash"])
        check("erc8004 responseHash agent %s" % aid, "0x" + keccak(s["statusDoc"].encode()).hex() == s["responseHash"])
        resp = rec["validationResponse"]["args"]
        want = sel("validationResponse(bytes32,uint8,string,bytes32,string)") + eth_abi.encode(
            ["bytes32", "uint8", "string", "bytes32", "string"], [bytes.fromhex(resp[0][2:]), resp[1], resp[2], bytes.fromhex(resp[3][2:]), resp[4]])
        check("erc8004 validationResponse calldata agent %s" % aid, rec["validationResponse"]["calldata"] == "0x" + want.hex())
        fb = rec["giveFeedback"]["args"]
        want = sel("giveFeedback(uint256,int128,uint8,string,string,string,string,bytes32)") + eth_abi.encode(
            ["uint256", "int128", "uint8", "string", "string", "string", "string", "bytes32"], fb[:7] + [bytes.fromhex(fb[7][2:])])
        check("erc8004 giveFeedback calldata agent %s" % aid, rec["giveFeedback"]["calldata"] == "0x" + want.hex())
        check("erc8004 status/response agent %s" % aid, {"PQ_BOUND": 100, "PQ_BOUND_LATE_CONFIRMED": 60}.get(s["status"], 0 if s["status"] not in ("CLASSICAL_ONLY_PRE_CUTOFF", "LATE_PENDING_PRE_CUTOFF") else -1) == s["response"])
    fu = summ.get("followup")
    if fu:
        fl = J("data", "live", "followup_ledger.json")
        fs = J("data", "followup_scenario.json")
        fr = J("data", "outputs", "genlayer_followup", "reads.json")
        fdep = next(x for x in fl["steps"] if x["name"] == "deploy")
        check("follow-up labels frozen before its deploy",
              hashlib.sha256(open(os.path.join(ROOT, "data", "followup_scenario.json"), "rb").read()).hexdigest() == fl["hand_labels_sha256"]
              and fl["hand_labels_frozen_at"] <= fdep["sent_at"])
        check("follow-up deployed the same contract bytes", fdep["source_sha256"] == dep["source_sha256"])
        fds = [json.loads(x) for x in fr["disputes"]]
        arm = {st["id"]: st["arm"] for st in fs["steps"] if st.get("arm")}
        fpl = J("data", "live", "followup_plan.json")
        for d in fds:
            allmet = bool(d["labels"]) and all(v == "MET" for v in d["labels"].values())
            check("follow-up verdict follows labels, agent %d" % d["agentId"],
                  d["decided_by"] != "court" or d["verdict"] == ("CONFIRMED" if allmet else "REJECTED"))
            ev = json.loads(fpl["steps"]["d%d" % d["agentId"]]["args"][2])
            kidfull = fpl["steps"]["l%d" % d["agentId"]]["meta"]["key_id"]
            named_full = kidfull in ev["authorization"]
            check("follow-up arm %s text names %s key id, agent %d" % (arm["d%d" % d["agentId"]], "full" if named_full else "16-hex",
                  d["agentId"]), named_full == (arm["d%d" % d["agentId"]] == "B"))
        conf = lambda a: sum(1 for d in fds if arm["d%d" % d["agentId"]] == a and d["verdict"] == "CONFIRMED")
        check("follow-up arm counts in summary", (conf("A"), conf("B")) == (fu["armA_prefix16_confirmed"], fu["armB_fullid_confirmed"]))
        check("transactions within cap (main + follow-up)", summ["transactions_total"] + fu["transactions"] <= 100,
              summ["transactions_total"] + fu["transactions"])
    check("transactions within cap", summ["transactions_total"] <= 100, summ["transactions_total"])
    rep = {"checks": len(CHECKS), "pass": sum(c["result"] == "PASS" for c in CHECKS),
           "fail": [c for c in CHECKS if c["result"] != "PASS"], "all": CHECKS}
    with open(os.path.join(ROOT, "data", "verify_report.json"), "w") as f:
        json.dump(rep, f, indent=1)
    print("verify: %d of %d checks PASS" % (rep["pass"], rep["checks"]))
    return 0 if not rep["fail"] else 1


if __name__ == "__main__":
    sys.exit(main())

# { "Depends": "py-genlayer:1jb45aa8ynh2a9c9xn3b7qqh8sm5q93hwfp7jqmwsfhh8jpz09h6" }
"""
Sink - the receiving contract of the on='accepted' message study. It runs three receivers
side by side over the same deliveries, so they can be compared on identical input:

  naive        credits += 1 for every "approve" delivery (what a non-idempotent receiver does)
  keyed        first-write-wins on (sender, seq, idx): the "dedupe by parent + message index"
               pattern; it records which payload it kept for each slot
  glonce       the glonce library (embedded verbatim below, see glonce/glonce.py): provisional
               on accepted, reconciled by the sender's on='finalized' commit; credits are applied
               on the fast path, compensated for orphans and late-applied for missing items

Every delivery is appended to `log` with the receivers' verdicts, in execution order.
"""

from genlayer import *

import json

# GLONCE-BEGIN
import json as _gl_json

NEW = "new"
DUPLICATE = "duplicate"
CONFLICT = "conflict"
STALE = "stale"


class Glonce:
    """Provisional/commit bookkeeping over a string->string store.

    Store keys (all strings, prefix-separated so one TreeMap can hold everything):
      ``s|<parent>|<seq>``        JSON: {"idx": [payload variants in arrival order]}
      ``c|<parent>|<seq>``        JSON: final [[idx, payload], ...] once committed
      ``a|<parent>|<seq>|<idx>``  the payload whose fast-path effect was applied ("" = none)
    """

    def __init__(self, store):
        self.s = store

    @staticmethod
    def _k(kind, parent, seq, idx=None):
        base = kind + "|" + str(parent).lower() + "|" + str(int(seq))
        return base if idx is None else base + "|" + str(int(idx))

    def _get(self, key, default):
        if key in self.s:
            return _gl_json.loads(self.s[key])
        return default

    def committed(self, parent, seq):
        return self._k("c", parent, seq) in self.s

    def accepted(self, parent, seq, idx, payload):
        """Record one on='accepted' delivery. Returns NEW, DUPLICATE, CONFLICT or STALE.

        NEW       first payload for this slot: the caller may apply its fast-path effect.
        DUPLICATE exact repeat of a payload already seen for this slot: ignore.
        CONFLICT  a different payload for a slot that already has one: do not apply; the
                  commit decides which variant (if any) was final.
        STALE     the slot's parent is already committed: the final outcome is known, so
                  this late delivery is ignored (if it were final it was already applied).
        """
        if self.committed(parent, seq):
            return STALE
        sk = self._k("s", parent, seq)
        seen = self._get(sk, {})
        variants = seen.get(str(int(idx)), [])
        if payload in variants:
            return DUPLICATE
        variants.append(payload)
        seen[str(int(idx))] = variants
        self.s[sk] = _gl_json.dumps(seen, sort_keys=True)
        if len(variants) == 1:
            self.s[self._k("a", parent, seq, idx)] = payload
            return NEW
        return CONFLICT

    def finalized(self, parent, seq, final_items):
        """Apply the sender's on='finalized' commit: ``final_items`` = [[idx, payload], ...].

        Returns {"status": "committed" | "duplicate-commit",
                 "confirmed": [[idx, payload]...], "orphaned": [[idx, payload]...],
                 "missing": [[idx, payload]...], "quarantined": n}.
        ``quarantined`` counts every provisional variant (applied or not) that is not final.
        The caller must compensate every ``orphaned`` entry whose fast-path effect it applied
        (``applied`` is the payload it applied for that slot) and apply every ``missing`` one.
        """
        ck = self._k("c", parent, seq)
        if ck in self.s:
            return {"status": "duplicate-commit", "confirmed": [], "orphaned": [], "missing": [],
                    "quarantined": 0}
        final = {}
        for it in final_items:
            final[str(int(it[0]))] = it[1]
        seen = self._get(self._k("s", parent, seq), {})
        confirmed, orphaned, missing = [], [], []
        quarantined = 0
        for idx in sorted(set(seen) | set(final), key=int):
            quarantined += len([v for v in seen.get(idx, []) if v != final.get(idx)])
            ak = self._k("a", parent, seq, idx)
            applied = self.s[ak] if ak in self.s else ""
            want = final.get(idx)
            if applied != "" and want == applied:
                confirmed.append([int(idx), applied])
            else:
                if applied != "":
                    orphaned.append([int(idx), applied])
                if want is not None:
                    missing.append([int(idx), want])
            self.s[ak] = want if want is not None else ""
        self.s[ck] = _gl_json.dumps([[int(i), final[i]] for i in sorted(final, key=int)])
        return {"status": "committed", "confirmed": confirmed, "orphaned": orphaned, "missing": missing,
                "quarantined": quarantined}
# GLONCE-END


class Sink(gl.Contract):
    log: DynArray[str]
    keyed: TreeMap[str, str]
    g: TreeMap[str, str]
    naive_credits: u256
    g_credits: u256
    stats: str

    def __init__(self):
        self.naive_credits = u256(0)
        self.g_credits = u256(0)
        self.stats = "{}"

    def _bump(self, name: str, by: int = 1):
        st = json.loads(self.stats)
        st[name] = st.get(name, 0) + by
        self.stats = json.dumps(st, sort_keys=True)

    @gl.public.write
    def deliver(self, seq: int, idx: int, payload: str) -> str:
        parent = gl.message.sender_address.as_hex
        # naive receiver
        if payload == "approve":
            self.naive_credits = u256(int(self.naive_credits) + 1)
        # keyed first-write-wins receiver
        kk = parent.lower() + "|" + str(int(seq)) + "|" + str(int(idx))
        keyed = "kept" if kk not in self.keyed else "dropped"
        if kk not in self.keyed:
            self.keyed[kk] = payload
        # glonce receiver
        v = Glonce(self.g).accepted(parent, seq, idx, payload)
        if v == NEW and payload == "approve":
            self.g_credits = u256(int(self.g_credits) + 1)
        self._bump("acc_" + v)
        self.log.append("A|" + parent.lower() + "|" + str(int(seq)) + "|" + str(int(idx)) + "|" + payload
                        + "|keyed=" + keyed + "|glonce=" + v)
        return v

    @gl.public.write
    def commit(self, seq: int, items: str) -> str:
        parent = gl.message.sender_address.as_hex
        r = Glonce(self.g).finalized(parent, seq, json.loads(items))
        credits = int(self.g_credits)
        for it in r["orphaned"]:
            if it[1] == "approve":
                credits -= 1
        for it in r["missing"]:
            if it[1] == "approve":
                credits += 1
        self.g_credits = u256(credits)
        self._bump("fin_" + r["status"])
        self._bump("fin_confirmed", len(r["confirmed"]))
        self._bump("fin_orphaned", len(r["orphaned"]))
        self._bump("fin_missing", len(r["missing"]))
        self._bump("fin_quarantined", r["quarantined"])
        self.log.append("F|" + parent.lower() + "|" + str(int(seq)) + "|" + items + "|" + r["status"]
                        + "|c=" + str(len(r["confirmed"])) + ",o=" + str(len(r["orphaned"]))
                        + ",m=" + str(len(r["missing"])) + ",q=" + str(r["quarantined"]))
        return r["status"]

    @gl.public.view
    def dump(self) -> str:
        return json.dumps({
            "log": [x for x in self.log],
            "keyed": {k: v for k, v in self.keyed.items()},
            "naive_credits": int(self.naive_credits),
            "g_credits": int(self.g_credits),
            "stats": json.loads(self.stats),
        }, sort_keys=True)

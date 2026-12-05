"""glonce - exactly-once handling of GenLayer messages sent with on='accepted'.

A message emitted with ``emit(on='accepted')`` is created when the sending transaction is
accepted, before its appeal window closes. An appeal can make the network deliver it again
(the same message, once per extra acceptance) or overturn the transaction so that the message
"should not have been sent" (an orphan). glonce lets a receiving contract cope with both:

* Every accepted message carries an id that the SENDER builds from its own state:
  ``(seq, idx)``, where ``seq`` is a counter the sender bumps in the emitting method and
  ``idx`` is the message's position in that call. An appeal re-execution starts from the
  same pre-state, so it re-creates the same ``seq``. The receiver adds the sender address
  (``gl.message.sender_address``), which a caller cannot forge.
* ``accepted(...)`` records each delivery as PROVISIONAL and tells the caller whether it is
  new (apply the fast-path effect), a duplicate (ignore it) or a conflicting variant (the same
  slot with a different payload: a re-execution that came out differently; do not apply).
* The sender also emits ONE ``on='finalized'`` commit carrying the final ``[(idx, payload)]``
  list. ``finalized(...)`` compares it with what was provisionally seen and returns
  three lists: ``confirmed`` (already applied, nothing to do), ``orphaned`` (applied or seen,
  but not in the final outcome: compensate / quarantine) and ``missing`` (in the final outcome
  but never applied on the fast path: apply now). So nothing legitimate is lost and nothing
  overturned survives once the commit has arrived.

Keying only by ``(parent, idx)`` is NOT enough: after an overturned appeal the slot can be
re-used by a different payload (see the study's README, flipped arm), and first-write-wins
keeps the wrong one. glonce keys by slot and keeps every payload variant.

The module is pure Python (``json`` only) and works on any mutable string->string mapping,
so the same code runs in tests and inside a contract over ``TreeMap[str, str]``.
It is embedded verbatim in ``contracts/sink.py`` between the GLONCE-BEGIN/END markers.
"""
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

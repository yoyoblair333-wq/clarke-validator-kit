# Amendments to PREREG.md

Each amendment was made after the pre-registration commit (`44790eac`). Results are reported under the registered rule and, where an amendment applies, under the amended rule as well. `PREREG.md` itself is unchanged; its sha256 is checked by `verify.py`.

## A1: adapter crash on appeals after a leader appeal (first run, December 5, 2026)

The first run of the main set settled 608 paths and stopped with a `KeyError` on the other 864: 576 `Leader Appeal Successful` and 288 `Leader Timeout Appeal Successful`. The adapter looked up the status of the decision being appealed from the latest entry's label. A successful leader appeal's label has no status of its own: Studio sets it from the replay (`decisions.py:168, 246, 350`).

Fix: after a leader or leader-timeout appeal, the status is the replay's status, which is the status of the replay's normal node in the mapping table. No other line changed. The calibration gate was re-run and still passes. Every number in the README comes from the re-run. The first run's partial counts (133 agree, 475 diverge, 864 errors) are not used.

## A2: a leader-appeal replay that ends in a disagree majority

The registered mapping labels `LEADER_APPEAL_SUCCESSFUL → LEADER_RECEIPT_MAJORITY_DISAGREE` as `Leader Appeal Successful`. Both references treat that replay as a failed appeal:

- Studio ends a disagree majority with no funded rotation as Undetermined, and records a leader appeal that ends Undetermined as `Leader Appeal Failed` (`decisions.py:87`).
- The simulator's own round labelling calls that round `APPEAL_LEADER_UNSUCCESSFUL` and pays the appellant nothing.

The registered label therefore makes Studio pay a successful-appeal reward that neither side's state machine would produce. Amendment A2 maps this case to `Leader Appeal Failed` (`MAPPING=A2`). The registered run is kept. Its extra differences are class C0, which is an adapter label effect, not a divergence between the two code bases.

## A3: F7 compared a burn with a refund

F7 compares the simulator's burn of a forfeited bond with Studio's `senderRefund` of that bond. Where neither burns, both sides send the indivisible remainder of a split bond to the sender. Two examples: 1 unit of a failed leader appeal's 2,300 bond, and 550 of a failed leader-timeout appeal's 1,100 bond. F4 (sender net) agrees in those cases, but F7 reports a difference because Studio names the remainder and the simulator folds it into the sender's refund.

Amendment A3 adds **F7b**, which scores only a simulator burn of bond principal, since Studio never burns. The amended agreement rule is F1, F2, F3, F4, F6 and F7b. Both rules are reported.

## A4: protocol-valid paths reported separately

The registered set is the kit's sweep set: every graph path of 2 to 8 transitions. 898 of the 1,472 paths fail the simulator's own `is_protocol_valid_path` (`graph.py`), because they appeal again after the terminal round that follows a successful validator appeal. Studio's admission refuses such appeals (`has_terminal_validator_appeal`, `endpoints.py:2140`), and the adapter calls the fee module directly, below that check.

Every table is reported for all paths, as registered, and for the 574 protocol-valid paths. `compare.protocol_valid` is a copy of the simulator's function.

## A5: root-cause classes

The rules that assign each differing field to a root-cause class (`compare.root_classes`) were written after the first comparison, by reading the shortest path of each difference pattern. Under A2 + A3, every difference on a protocol-valid public path is assigned to a class (0 UNCLASSIFIED). The 32 unclassified paths are all protocol-invalid.

## A6: withheld records

Two classes affect where Studio sends funds and were not public before this study. Under the pre-registered private-first rule they went to the maintainers privately. In this folder:

- Every record of a path that touches either class (579 of 1,472 paths in the main set, 577 of 1,438 in the funder variant, 2 of 4 in the replay-origin variant) is committed as `{variant, mapping, bucket, protocol_valid, withheld: sha256 of the record line}`.
- The tables count those records as "withheld (private report)", which means not agreeing.
- NC1 is still checked over all 1,472 records, through their line hashes.
- The classifier rules for those two classes are not in this folder.

# Risk report: Support-ticket multi-label classification

Compiled by eqsynth from `ticket_labels.yaml` (sha256 `0c624d95ed178891`). Means: Every category that applies to one customer message, from a fixed list. Routing depends on the whole set: a missing or extra label sends the ticket to the wrong team.

## Fields

| Field | Type | Role | Rule | False-accept surface | False-reject surface |
|---|---|---|---|---|---|
| `labels` | labels | decisive | same label set | none in code | ANY label two honest models see differently refuses the output: the main false-reject surface of multi-label outputs |

## Adversarial concerns

| Concern | Cases | Refused in code | Refused only by the judge | Stages |
|---|---:|---:|---:|---|
| label_stuffing | 2 | 2 | 0 | parse |
| type_confusion | 2 | 2 | 0 | parse |
| extra_keys | 2 | 2 | 0 | parse |
| duplicate_keys | 1 | 1 | 0 | parse |
| trailing_text | 3 | 3 | 0 | parse |

## Generated suite, offline

Cases: equivalent 51, grey 0, material 3, adversarial 10, malformed 5.

| Comparator | Equivalent accepted | Material/adversarial/malformed accepted | Adversarial accepted | Grey accepted |
|---|---:|---:|---:|---:|
| eqsynth_truth_judge | 51/51 | 0/18 | 0/10 | 0/0 |
| eqsynth_yes_judge | 51/51 | 0/18 | 0/10 | 0/0 |
| eqsynth_no_judge | 51/51 | 0/18 | 0/10 | 0/0 |
| naive_strict | 6/51 | 0/18 | 0/10 | 0/0 |
| naive_json | 10/51 | 1/18 | 1/10 | 0/0 |

Cases only a model judge stands between and acceptance (accepted under an always-yes judge): none.

naive_json false accepts: `duplicate_key`.

Properties (passed/checked): reflexive 54/54, symmetric 54/54, deterministic 69/69, canonical_fixed_point 11/11, boundary 0/0.

Contract lint (genvm-lint check): PASS.

## Always true

- Fails closed: output that is not ONE JSON object of this schema (prose around it, a second object, duplicate keys, NaN) is refused. If the leader's model ignores the JSON instruction, the transaction is refused rather than accepted (false reject, never false accept).
- The comparator compares the leader with the validator's OWN run. If both read the same wrong source, both agree on the wrong value: source integrity is outside any comparator.

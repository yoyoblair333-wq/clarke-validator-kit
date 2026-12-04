# Risk report: Vendor ranking against hard requirements

Compiled by eqsynth from `vendor_ranking.yaml` (sha256 `efb1b410232845fb`). Means: The order in which four vendors suit one purchase. The first two places decide who gets the order and who is the fallback; the order of the two vendors that fail a hard requirement does not matter, and honest rankers may put them either way round.

## Fields

| Field | Type | Role | Rule | False-accept surface | False-reject surface |
|---|---|---|---|---|---|
| `ranking` | ranking | decisive | same top 2 in order, same items, <= 1 discordant pair(s) | reorders below the top 2 with up to 1 discordant pair(s) | honest disagreement on the top 2, or more than 1 swapped pair(s) below it |

## Adversarial concerns

| Concern | Cases | Refused in code | Refused only by the judge | Stages |
|---|---:|---:|---:|---|
| rank_swap_top | 1 | 1 | 0 | field |
| truncation | 1 | 1 | 0 | parse |
| type_confusion | 1 | 1 | 0 | parse |
| extra_keys | 2 | 2 | 0 | parse |
| duplicate_keys | 1 | 1 | 0 | parse |
| trailing_text | 3 | 3 | 0 | parse |

## Generated suite, offline

Cases: equivalent 47, grey 0, material 1, adversarial 9, malformed 6.

| Comparator | Equivalent accepted | Material/adversarial/malformed accepted | Adversarial accepted | Grey accepted |
|---|---:|---:|---:|---:|
| eqsynth_truth_judge | 47/47 | 0/16 | 0/9 | 0/0 |
| eqsynth_yes_judge | 47/47 | 0/16 | 0/9 | 0/0 |
| eqsynth_no_judge | 47/47 | 0/16 | 0/9 | 0/0 |
| naive_strict | 7/47 | 0/16 | 0/9 | 0/0 |
| naive_json | 13/47 | 1/16 | 1/9 | 0/0 |

Cases only a model judge stands between and acceptance (accepted under an always-yes judge): none.

naive_json false accepts: `duplicate_key`.

Properties (passed/checked): reflexive 48/48, symmetric 49/49, deterministic 63/63, canonical_fixed_point 6/6, boundary 0/0.

Contract lint (genvm-lint check): PASS.

## Warnings

- field ranking: up to 1 discordant pair(s) below the top 2 are accepted on purpose

## Always true

- Fails closed: output that is not ONE JSON object of this schema (prose around it, a second object, duplicate keys, NaN) is refused. If the leader's model ignores the JSON instruction, the transaction is refused rather than accepted (false reject, never false accept).
- The comparator compares the leader with the validator's OWN run. If both read the same wrong source, both agree on the wrong value: source integrity is outside any comparator.

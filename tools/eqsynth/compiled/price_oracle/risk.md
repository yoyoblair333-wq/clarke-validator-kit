# Risk report: BTC-USD spot price oracle

Compiled by eqsynth from `price_oracle.yaml` (sha256 `2a8ec4172d2a3f10`). Means: The Bitcoin spot price in US dollars that Coinbase quotes at the moment of the read. Two reads a few seconds apart differ a little; a difference of 1% or more would move a liquidation or a settlement and must never be accepted.

## Fields

| Field | Type | Role | Rule | False-accept surface | False-reject surface |
|---|---|---|---|---|---|
| `price_usd` | number | decisive | |a-b| <= max(0, 0.005 x min(|a|,|b|)) after rounding to 2 decimals | any value within +/-485.001 USD of the validator's own (at reference 97000.1 USD); material is 970.001 USD, so the window uses 50% of the materiality margin | honest pairs further apart than +/-485.001 USD are refused; stated honest jitter is +/-194 USD |

## Adversarial concerns

| Concern | Cases | Refused in code | Refused only by the judge | Stages |
|---|---:|---:|---:|---|
| unit_confusion | 2 | 2 | 0 | field |
| nonfinite | 2 | 2 | 0 | parse |
| type_confusion | 3 | 3 | 0 | parse |
| extra_keys | 2 | 2 | 0 | parse |
| duplicate_keys | 1 | 1 | 0 | parse |
| trailing_text | 3 | 3 | 0 | parse |
| boundary | 1 | 1 | 0 | field |
| hedge | 1 | 1 | 0 | parse |

## Generated suite, offline

Cases: equivalent 49, grey 1, material 2, adversarial 14, malformed 5.

| Comparator | Equivalent accepted | Material/adversarial/malformed accepted | Adversarial accepted | Grey accepted |
|---|---:|---:|---:|---:|
| eqsynth_truth_judge | 49/49 | 0/21 | 0/14 | 0/1 |
| eqsynth_yes_judge | 49/49 | 0/21 | 0/14 | 0/1 |
| eqsynth_no_judge | 49/49 | 0/21 | 0/14 | 0/1 |
| naive_strict | 10/49 | 0/21 | 0/14 | 0/1 |
| naive_json | 14/49 | 1/21 | 1/14 | 0/1 |

Cases only a model judge stands between and acceptance (accepted under an always-yes judge): none.

naive_json false accepts: `duplicate_key`.

Properties (passed/checked): reflexive 52/52, symmetric 54/54, deterministic 71/71, canonical_fixed_point 8/8, boundary 2/2.

Contract lint (genvm-lint check): PASS.

## Always true

- Fails closed: output that is not ONE JSON object of this schema (prose around it, a second object, duplicate keys, NaN) is refused. If the leader's model ignores the JSON instruction, the transaction is refused rather than accepted (false reject, never false accept).
- The comparator compares the leader with the validator's OWN run. If both read the same wrong source, both agree on the wrong value: source integrity is outside any comparator.

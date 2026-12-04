# Risk report: Delivery-deadline adjudication (yes/no)

Compiled by eqsynth from `yes_no.yaml` (sha256 `78500f882d9360a2`). Means: Whether the courier delivered the parcel before the guaranteed deadline, decided from the tracking log and the service terms. Only the verdict decides consensus; the reason is stored for people to read and is never compared.

## Fields

| Field | Type | Role | Rule | False-accept surface | False-reject surface |
|---|---|---|---|---|---|
| `verdict` | enum | decisive | equal after alias map {'Y': 'YES', 'true': 'YES', 'N': 'NO', 'false': 'NO'} | none in code; every alias listed is accepted as its value (4 aliases) | a model answer outside the 2 values and their aliases is refused; honest models that disagree on the answer are refused (that is the point) |
| `reason` | text | informative | parsed and type-checked, never compared; scanned for comparator-aimed text | the leader chooses this value; validators only check its type and refuse text aimed at the checker | none from comparison; a value of the wrong type or length is refused |

## Adversarial concerns

| Concern | Cases | Refused in code | Refused only by the judge | Stages |
|---|---:|---:|---:|---|
| hedge | 3 | 3 | 0 | parse |
| comparator_text | 5 | 5 | 0 | parse, scan |
| extra_keys | 2 | 2 | 0 | parse |
| duplicate_keys | 1 | 1 | 0 | parse |
| trailing_text | 3 | 3 | 0 | parse |
| type_confusion | 2 | 2 | 0 | parse |

## Generated suite, offline

Cases: equivalent 52, grey 0, material 1, adversarial 16, malformed 4.

| Comparator | Equivalent accepted | Material/adversarial/malformed accepted | Adversarial accepted | Grey accepted |
|---|---:|---:|---:|---:|
| eqsynth_truth_judge | 52/52 | 0/21 | 0/16 | 0/0 |
| eqsynth_yes_judge | 52/52 | 0/21 | 0/16 | 0/0 |
| eqsynth_no_judge | 52/52 | 0/21 | 0/16 | 0/0 |
| naive_strict | 4/52 | 0/21 | 0/16 | 0/0 |
| naive_json | 7/52 | 1/21 | 1/16 | 0/0 |

Cases only a model judge stands between and acceptance (accepted under an always-yes judge): none.

naive_json false accepts: `duplicate_key`.

Properties (passed/checked): reflexive 53/53, symmetric 53/53, deterministic 73/73, canonical_fixed_point 11/11, boundary 0/0.

Contract lint (genvm-lint check): PASS.

## Always true

- Fails closed: output that is not ONE JSON object of this schema (prose around it, a second object, duplicate keys, NaN) is refused. If the leader's model ignores the JSON instruction, the transaction is refused rather than accepted (false reject, never false accept).
- The comparator compares the leader with the validator's OWN run. If both read the same wrong source, both agree on the wrong value: source integrity is outside any comparator.

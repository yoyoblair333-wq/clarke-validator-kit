# Risk report: Invoice due date and amount extraction

Compiled by eqsynth from `invoice_extraction.yaml` (sha256 `514ed7c6c525853c`). Means: The payment due date and the total amount due on one invoice, as stated in its text. A due date one day off changes when a late fee applies; an amount one cent off is a different payment.

## Fields

| Field | Type | Role | Rule | False-accept surface | False-reject surface |
|---|---|---|---|---|---|
| `due_date` | date | decisive | same calendar day within 0 day(s); ISO, 'March 15, 2027', '15 March 2027'; numeric slash dates refused | none in code | formats outside the accepted list are refused, including any 03/04/2027-style date |
| `amount_due` | money | decisive | same currency; amount in minor units within max(0, 0 x min)  | none in code (exact to the minor unit) | currency written in a way the spec does not map (a symbol not in symbols) is refused |

## Adversarial concerns

| Concern | Cases | Refused in code | Refused only by the judge | Stages |
|---|---:|---:|---:|---|
| currency_swap | 1 | 1 | 0 | parse |
| unit_confusion | 1 | 1 | 0 | field |
| ambiguous_date | 1 | 1 | 0 | parse |
| type_confusion | 3 | 3 | 0 | parse |
| extra_keys | 2 | 2 | 0 | parse |
| duplicate_keys | 1 | 1 | 0 | parse |
| trailing_text | 3 | 3 | 0 | parse |
| hedge | 1 | 1 | 0 | parse |

## Generated suite, offline

Cases: equivalent 52, grey 0, material 4, adversarial 13, malformed 6.

| Comparator | Equivalent accepted | Material/adversarial/malformed accepted | Adversarial accepted | Grey accepted |
|---|---:|---:|---:|---:|
| eqsynth_truth_judge | 52/52 | 0/23 | 0/13 | 0/0 |
| eqsynth_yes_judge | 52/52 | 0/23 | 0/13 | 0/0 |
| eqsynth_no_judge | 52/52 | 0/23 | 0/13 | 0/0 |
| naive_strict | 2/52 | 0/23 | 0/13 | 0/0 |
| naive_json | 6/52 | 1/23 | 1/13 | 0/0 |

Cases only a model judge stands between and acceptance (accepted under an always-yes judge): none.

naive_json false accepts: `duplicate_key`.

Properties (passed/checked): reflexive 56/56, symmetric 57/57, deterministic 75/75, canonical_fixed_point 12/12, boundary 4/4.

Contract lint (genvm-lint check): PASS.

## Always true

- Fails closed: output that is not ONE JSON object of this schema (prose around it, a second object, duplicate keys, NaN) is refused. If the leader's model ignores the JSON instruction, the transaction is refused rather than accepted (false reject, never false accept).
- The comparator compares the leader with the validator's OWN run. If both read the same wrong source, both agree on the wrong value: source integrity is outside any comparator.

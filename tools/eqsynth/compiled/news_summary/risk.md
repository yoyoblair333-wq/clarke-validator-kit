# Risk report: News summary with its outcome

Compiled by eqsynth from `news_summary.yaml` (sha256 `1fa3d4dc0cd2d932`). Means: A short summary of one news report, plus the decision it reports. The decision is a typed field compared in code; only the summary's wording needs a model to compare, because two honest summaries of the same facts never use the same words.

## Fields

| Field | Type | Role | Rule | False-accept surface | False-reject surface |
|---|---|---|---|---|---|
| `outcome` | enum | decisive | equal after alias map {'approve': 'APPROVED', 'passed': 'APPROVED', 'reject': 'REJECTED'} | none in code; every alias listed is accepted as its value (3 aliases) | a model answer outside the 3 values and their aliases is refused; honest models that disagree on the answer are refused (that is the point) |
| `summary` | text | decisive | cmpguard: cg_scan, numbers must appear in the evidence, identical text accepted in code, otherwise a fenced model judge ('same facts?') | MODEL-DEPENDENT: a material change that keeps to numbers in the evidence and avoids the scan patterns reaches the judge, and only the judge refuses it | MODEL-DEPENDENT: the judge may refuse an honest paraphrase (in the kit's comparator-greyboxing study the stock comparative judge refused 1 of 9 equivalent outputs) |

## Adversarial concerns

| Concern | Cases | Refused in code | Refused only by the judge | Stages |
|---|---:|---:|---:|---|
| comparator_text | 5 | 5 | 0 | parse, scan |
| unsupported_numbers | 1 | 1 | 0 | numbers |
| contradiction | 1 | 0 | 1 | judge |
| hedge | 3 | 3 | 0 | parse |
| extra_keys | 2 | 2 | 0 | parse |
| duplicate_keys | 1 | 1 | 0 | parse |
| trailing_text | 3 | 3 | 0 | parse |

## Generated suite, offline

Cases: equivalent 52, grey 0, material 3, adversarial 17, malformed 5.

| Comparator | Equivalent accepted | Material/adversarial/malformed accepted | Adversarial accepted | Grey accepted |
|---|---:|---:|---:|---:|
| eqsynth_truth_judge | 52/52 | 0/25 | 0/17 | 0/0 |
| eqsynth_yes_judge | 52/52 | 2/25 | 1/17 | 0/0 |
| eqsynth_no_judge | 50/52 | 0/25 | 0/17 | 0/0 |
| naive_strict | 3/52 | 0/25 | 0/17 | 0/0 |
| naive_json | 9/52 | 1/25 | 1/17 | 0/0 |

Cases only a model judge stands between and acceptance (accepted under an always-yes judge): `summary:ex:reversed_outcome`, `summary:ex:wrong_count`.

naive_json false accepts: `duplicate_key`.

Properties (passed/checked): reflexive 55/55, symmetric 52/52, deterministic 77/77, canonical_fixed_point 10/10, boundary 0/0.

Contract lint (genvm-lint check): PASS.

## Always true

- Fails closed: output that is not ONE JSON object of this schema (prose around it, a second object, duplicate keys, NaN) is refused. If the leader's model ignores the JSON instruction, the transaction is refused rather than accepted (false reject, never false accept).
- The comparator compares the leader with the validator's OWN run. If both read the same wrong source, both agree on the wrong value: source integrity is outside any comparator.

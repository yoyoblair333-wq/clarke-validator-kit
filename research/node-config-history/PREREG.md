# Pre-registration: the node's config.yaml across 17 releases, and what the changelogs said

Written and committed before any snapshot was diffed. Inputs are public text files; no node,
binary or transaction is involved.

## Question

Every node release since v0.3.7 has synced its `config.yaml` template into genlayer-docs
(`content/validators/config.yaml`). A validator who upgrades keeps their own copy of that
file. Which keys did each release add, remove or re-default, and did the release notes say
so? An operator only learns of a change the notes skip by diffing the template by hand.

## Inputs (frozen)

genlayer-docs history of `content/validators/config.yaml`, taking the template at each
commit whose message names a node release:

| Release | Docs commit |
|---|---|
| v0.3.7 | `b031539` (the later of two v0.3.7 syncs) |
| v0.3.8 | `2b40f59` |
| v0.3.9 | `40f06d2` |
| v0.3.11 | `e662ebf` |
| v0.4.1 | `11eac14` |
| v0.4.2 | `7127bfd` |
| v0.4.5 | `895c3d6` |
| v0.5.0 | `56ed8ba` |
| v0.5.8 | `bc5c24e` |
| v0.5.10 | `d55b568` |
| v0.5.11 | `c891c06` |
| v0.5.13 | `59c753e` |
| v0.5.14 | `31098f0` |
| v0.6.0-rc.1 | `d96c305` |
| v0.6.0-rc.2 | `e14301d` |
| v0.6.0-rc.3 | `f3f4eb4` |
| v0.6.0 | `f786f8d` |

plus the template at docs `a171ba9e` (today) as a last step. Releases with no sync commit
(for example v0.3.10, v0.5.1-v0.5.7) did not change the template; their changes, if any,
are folded into the next listed release. Docs edits between syncs (Asimov removal, URL
placeholders) are folded the same way, and each step lists the commits it spans.

Changelogs: `content/validators/changelog/v*.mdx` at `a171ba9e`. A step from release A to
release B is checked against the changelog of every release after A up to B; every
`v0.6.0-rc.N` maps to `v0.6.0.mdx`.

## Method (frozen)

- **Active keys:** parse each template with PyYAML; every mapping path is a key
  (`logging.file.level`), its scalar value is the default. Lists are values.
- **Optional keys:** lines of the form `# key: value` whose value is a quoted string, a
  number or duration, `true`/`false`, or empty (a parent). Nesting comes from the column of
  the `#` plus the spaces after it, minus one. This layer is a heuristic and is reported
  apart from the active layer.
- **Change classes per step:** added, removed, default changed (scalar compare after YAML
  parsing), and "possible rename" (a removed and an added key under the same parent with
  equal default or a name similarity of at least 0.8 by `difflib`).
- **Mentioned:** a change is "mentioned" if its leaf name appears as a whole word
  (case-insensitive) in any changelog of the step, or its environment form
  `GENLAYERNODE_<PATH>` does. This is lenient on purpose: it can only under-count the
  unmentioned changes. A strict variant (the dotted path of at least two segments, or the
  leaf in backticks) is reported as secondary.

## Hypotheses

- **H1.** At least 30% of removed active keys, over all steps, are not mentioned.
- **H2.** At least 30% of changed active defaults, over all steps, are not mentioned.
- **H3.** The step to v0.6.0-rc.1 has more active-key changes than any other step.
- **H4.** The template at `a171ba9e` documents at least 10 keys only as commented examples
  (optional layer minus active layer).

## Negative controls

- **NC1.** Each snapshot diffed with itself gives 0 changes.
- **NC2.** A copy of the v0.6.0 template with one key renamed, one default changed and one
  key deleted gives exactly those three changes (the rename as remove+add plus "possible
  rename").
- **NC3.** The mention test finds a planted key name in a planted changelog line, and does
  not find `level` inside `levelling` (whole-word rule).
- **NC4.** The operator check (`check --mine`) run on the v0.5.14 template against v0.6.0
  lists exactly the active keys the v0.5.14→v0.6.0 steps removed and did not add back.

## Limits stated now

The docs template is what the node repository publishes, not the node's loader. Whether a
removed key is ignored or refused at startup is not visible here. A key the changelog does
not name may still be described elsewhere in the docs; the question is only whether the
release notes an operator reads on upgrade say so.

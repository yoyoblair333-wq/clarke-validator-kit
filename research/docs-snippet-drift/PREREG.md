# Pre-registration: do the config blocks on the validator docs pages match the files the node ships?

Written and committed before any block was compared. Inputs are public text files from
genlayer-docs at commit `a171ba9e`; no node, binary or transaction is involved.

## Question

The validator pages show YAML and Alloy blocks "for reference" (compose services, the Alloy
config, `config.yaml` sections, network overlays). The same repository also holds the files
those blocks come from, synced from the node release (`content/validators/`). An operator who
copies from the page gets the page's version. Do the two agree?

## Inputs (frozen)

- **Shipped files:** `content/validators/` `docker-compose.yaml`,
  `docker-compose-monitoring.yaml`, `alloy-config.river`, `config.yaml`, `clarke.yaml`,
  `bradbury.yaml`.
- **Pages:** every `.mdx`/`.md` under `pages/validators/` and
  `pages/api-references/genlayer-node/`.
- **Blocks:** fenced code blocks whose info string is `yaml`, `yml`, `river`, `hcl` or
  `alloy`, plus unlabelled blocks of 3 or more lines whose first non-comment line parses as
  a YAML mapping key.

## Method (frozen)

- **Matching.** Lines are compared after stripping trailing whitespace; blank lines and
  lines that are only a comment are dropped on both sides. A block's *home* is the shipped
  file containing the largest share of its lines; a block whose best share is below 50% is
  *unrelated* (an example of its own) and is not judged.
- **Classes.** *Exact*: every kept line of the block appears in the home file in the same
  order. *Drifted*: the home holds at least 50% but not all of the block's lines, or all of
  them in another order. Each drifted block is reported with its differing lines.
- **Image pins.** Every `image:` value in blocks and shipped files is split into name, tag
  and digest. An image name seen with two different tags or digests anywhere is a pin
  conflict.
- **Config keys.** For each block whose home is `config.yaml`, `clarke.yaml` or
  `bradbury.yaml` and that parses as YAML, every key path is checked against the
  `config.yaml` template's active and commented keys (the parser of
  `research/node-config-history`, `optional_keys` as amended there).

## Hypotheses (all blind: no block had been compared when this was written)

- **H1.** At least one block whose home is a shipped file is drifted.
- **H2.** At least one image name appears with two different tags or digests.
- **H3.** At least one config block on a page sets a key path that the current
  `config.yaml` template does not have, active or commented.

## Negative controls

- **NC1.** Each shipped file, cut into its own 10-line windows, classifies every window as
  exact with that file as home.
- **NC2.** One such window with one value changed classifies as drifted, and the reported
  difference is that line.
- **NC3.** A planted YAML block of keys that occur in no shipped file classifies as
  unrelated.

## Limits stated now

The shipped files here are the docs repository's copies; whether they equal the release
tarball byte for byte is not checked (the tarball host was not reachable from this machine
on 5 Dec). A drifted block may be a deliberate simplification; each one is listed so a
reader can judge.

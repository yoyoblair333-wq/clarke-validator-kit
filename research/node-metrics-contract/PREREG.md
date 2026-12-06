# Pre-registration: the node metrics reference as a contract

Written and committed before the lint was run on any corpus. Nothing here needs a node,
a transaction or a running binary: every input is a public text file.

## Question

GenLayer's docs publish a reference of the metrics a node exports on `:9153/metrics`
(name, type, labels). Operators build alerts and dashboards on those names. Do the alerts
and dashboards people actually use agree with that reference, and does the reference agree
with itself?

## Inputs (frozen)

| Input | Where | Pin |
|---|---|---|
| Metrics reference | genlayer-docs `pages/api-references/genlayer-node/ops/metrics.mdx` | commit `a171ba9e`, sha256 `4b0fe986…fee28` |
| Monitoring guide (Alloy config) | genlayer-docs `pages/validators/monitoring.mdx` | commit `a171ba9e`, sha256 `7a0a9e86…de35b` |
| Other docs pages that name a metric | genlayer-docs, every `.md`/`.mdx` | commit `a171ba9e` |
| Foundation alerts and dashboards (corpus F) | `github.com/genlayer-foundation/monitoring`, all `*.json` with a query | commit `3f8ec090` (26 Nov 2026) |
| This kit's monitoring pack (corpus K) | `tools/monitoring-pack/prometheus/rules/*.yml`, `grafana/genlayer-validator.json` | kit commit `0a95a802` |
| The docs' own PromQL examples (corpus D) | ```` ```promql ```` blocks and inline queries in the two docs pages above | as above |

The Foundation repository has no licence file, so only the extracted query strings (with
file, panel title and the source file's sha256) are committed, not the files. The docs are
CC-BY-4.0 (text) and MIT (snippets) and are copied with attribution.

## Catalogue rules (frozen)

The parser reads three shapes from `metrics.mdx`: a bold metric header followed by
`**Type:**` and a `**Labels:**` list; a bullet `` `name{l1,l2}` ``; and a table row
`` | `name` | … | `` whose section text states the type ("All are gauges labelled with
`node`"). Standard Go, process and promhttp names listed on the page count as documented
(`go_memstats_*` as a prefix). A label's documented values are the backticked tokens in its
bullet that are not metric names and contain no `.`, `=` or space. A histogram name is
documented if its base name is (`_bucket`, `_sum`, `_count`).

Labels any target may carry, never flagged: `instance`, `job`, `network`, `validator_name`,
`__name__`, plus `node` on every `genlayer_node_*` metric (the page puts it on nearly all).

## Lint rules (frozen)

| Rule | Flags |
|---|---|
| L1 unknown name | a `genlayer_*` name not in the catalogue |
| L2 counter function on a gauge | `rate`, `irate`, `increase` or `resets` applied to a metric the catalogue types Gauge |
| L3 raw counter (info) | a Counter used outside `rate`/`irate`/`increase`/`resets` |
| L4 unknown label | a matcher on a label the catalogue does not list for that metric |
| L5 undocumented value | an `=` matcher value not among the documented values of an enumerated label |
| L6 docs self-consistency | a Gauge whose name ends `_total`, or a Counter whose name does not |
| L7 Alloy keep rule | which documented and which used names the guide's "recommended" `genlayer_node_.*` keep rule drops |

LogQL queries (log selectors with a `|=`, `|~`, `| json` or `| logfmt` stage, or a Loki
datasource) are counted and excluded. Grafana variables (`$__rate_interval`, `$node`) are
accepted wherever PromQL takes a value.

## What I already knew when writing this

I had read the metrics page, the Foundation alerts README and the kit pack's `metrics.json`
before writing. So H1, H3 and H4 below are recorded expectations, not blind tests. H2 and
H5 are blind: I had not looked at the Foundation dashboards' queries or run anything on the
kit's rules.

## Hypotheses

- **H1.** At least 5 of the 15 `genlayer_*` names the kit pack took from the Foundation repo
  are absent from the docs catalogue.
- **H2 (blind).** At least 10% of the distinct `genlayer_*` names used across corpus F are
  absent from the docs catalogue.
- **H3.** The guide's "recommended" keep rule drops at least one metric that corpus F uses.
- **H4.** The catalogue has at least one L6 inconsistency.
- **H5 (blind).** The kit's own pack (corpus K) has at least one L2, L4 or L5 finding.

## Negative controls

- **NC1.** A planted corpus with one defect for each of L1, L2, L3, L4 and L5 and two clean
  look-alikes (a histogram `_bucket` of a documented histogram name and a documented label
  value) must give exactly the five planted findings.
- **NC2.** An independent regex count of names in header, bullet and table position must
  equal the parser's catalogue size.
- **NC3.** Corpus D, the docs' own examples, should give 0 L1, L4 and L5 findings. If it
  does not, each finding is checked by hand and reported either as a docs error or as a
  parser false positive.

## Reporting

Every finding is listed with file, panel or rule name and the query. "Absent from the
docs" is not the same as "not exported": the node may export names the page omits. That
question needs a live scrape, which the tool supports (`--scrape`) and which this study does
not claim.

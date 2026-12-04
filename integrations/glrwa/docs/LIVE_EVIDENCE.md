# glrwa live evidence: ReserveCovenant on GenLayer studionet

Network: GenLayer studionet. Contract (ReserveCovenant): [`0xDC7136bdB41badEAC8F73254D8fF3E1df10238dc`](https://explorer-studio.genlayer.com/address/0xDC7136bdB41badEAC8F73254D8fF3E1df10238dc). Sender: `0x589CBE09a4eC9223B55070d670600c980110cFc2`.
Run on 2026-12-04 (UTC) with `scripts/live_run.py`, first transaction at 2026-12-04T19:02:25Z, last at 2026-12-04T19:21:58Z. Raw record: [live/run.json](live/run.json).
SHA-256 of the deployed source: `ac29e4af62c2eb8dfb63b82d5d0fade40d84830627e5a969d62bb0ebff75dc67` (the current `contracts/reserve_covenant.py` hashes to `ac29e4af62c2eb8dfb63b82d5d0fade40d84830627e5a969d62bb0ebff75dc67`, identical).

25 transactions. 25 were decided `MAJORITY_AGREE`; validators cast 0 `disagree` votes in total. 23 executed successfully and 2 rolled back; every roll-back is one the run asked for (see the table).
During these transactions each validator fetched the issuers' public endpoints itself; nothing was mocked. Amounts are in the issuer's own unit (USD here) as published, x1e6 in the raw record.

## Transactions

| # | What was asked | Method and arguments | Consensus | Outcome | Transaction |
|---|---|---|---|---|---|
| 1 | Deploy `contracts/reserve_covenant.py` | deploy | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | deployed | [`0x42e6df29…`](https://explorer-studio.genlayer.com/tx/0x42e6df29f99ccce383886753290ec82c9231373920c84ad370de15123feb1523) |
| 2 | Tether USDT: reserves >= liabilities (10000 bps), report <= 120 days old | `watch("tether-usdt", 10000, 120)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `0` | [`0x06e45b06…`](https://explorer-studio.genlayer.com/tx/0x06e45b063ccb625df9dace634f5a426776d397d01c0d3f770d02e18f72f4f09f) |
| 3 | Read Tether's current quarterly figures and judge rule 1 (expected: ok) | `refresh(0)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state **ok**, coverage 10434 bps, report 2026-09-30, age 65 d, attestor BDO Deutsche Warentreuhand | [`0xc958449b…`](https://explorer-studio.genlayer.com/tx/0xc958449b7ab7b6837f283b56b621009465dc1b38c1a70ac3c48563a1f1e2831e) |
| 4 | Tether USDT: a stricter rule, 10500 bps | `watch("tether-usdt", 10500, 120)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `1` | [`0x332c9d71…`](https://explorer-studio.genlayer.com/tx/0x332c9d719d6e441e52c06e18d2f88bec8de85a58e8f818e19331a2dd7e8e347c) |
| 5 | Same report, judged against 10500 bps (expected: under_collateralised) | `refresh(1)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state **under_collateralised**, coverage 10434 bps, report 2026-09-30, age 65 d, attestor BDO Deutsche Warentreuhand | [`0x74856911…`](https://explorer-studio.genlayer.com/tx/0x74856911a365499879e367f30c210c15de54739679836cf9226862d5c2a630b9) |
| 6 | Tether USDT: 10000 bps, report <= 60 days old | `watch("tether-usdt", 10000, 60)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `2` | [`0x25ca9c2d…`](https://explorer-studio.genlayer.com/tx/0x25ca9c2d1f6742d58ee397624851dc5dbd6de853e0e33b2b1d4177e516fc0728) |
| 7 | Same report, judged on age (expected: stale, 30 Sep is 65 days back) | `refresh(2)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | state **stale**, coverage 10434 bps, report 2026-09-30, age 65 d, attestor BDO Deutsche Warentreuhand | [`0x5b1508ac…`](https://explorer-studio.genlayer.com/tx/0x5b1508acd2675a3277b013904b0dd4dfb2fb370e62357e9b193f5dd08499eeb6) |
| 8 | Store Tether's own index of signed attestation reports | `index_attestations("tether-usdt")` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | 27 reports stored, 2017-09-15 to 2026-09-30 | [`0x961b80a1…`](https://explorer-studio.genlayer.com/tx/0x961b80a1fcb9e61ec145643312eeeb03450ed9277df490ffb09c9786eed75062) |
| 9 | Audit the 30 Sep 2026 quarter by date (it is the quarter on the page) | `audit(0, "2026-09-30")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state **ok**, coverage 10434 bps, report 2026-09-30, age 65 d, attestor BDO Deutsche Warentreuhand | [`0x1214b0ea…`](https://explorer-studio.genlayer.com/tx/0x1214b0ea698a91f52c0d4b32574baf476176de904c127c5fc20859520b720e43) |
| 10 | Audit the 30 Jun 2026 quarter (figures exist only in an encrypted PDF: expected to revert, nothing stored) | `audit(0, "2026-06-30")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | rolled back: `[EXPECTED] the reserve source gave validators no agreed answer (outage, bot wall, inconsistent page or disagreement); status unchanged, try again later` | [`0xab349038…`](https://explorer-studio.genlayer.com/tx/0xab349038786928af3f58d8765d6a673f523f74073ec6d26b10776a2839274069) |
| 11 | Superstate USTB: AUM >= shares x NAV, row <= 3 days old | `watch("superstate-ustb", 10000, 3)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `3` | [`0xc7424990…`](https://explorer-studio.genlayer.com/tx/0xc7424990341763b2c0d9a5ac0aeeec2dc737de0db642eee2d976d955599f4920) |
| 12 | Read the newest settled daily NAV row (expected: ok) | `refresh(3)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | state **ok**, coverage 10000 bps, report 2026-12-02, age 2 d | [`0xb6217874…`](https://explorer-studio.genlayer.com/tx/0xb621787456f2c2f8ebb25bd4bdddc1b2411e44e7a855deacf8b4de6a1b703836) |
| 13 | Audit USTB's 30 Nov 2026 row (4 days old: stale under this 3-day rule) | `audit(3, "2026-11-30")` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | state **stale**, coverage 10000 bps, report 2026-11-30, age 4 d | [`0x1d160fdd…`](https://explorer-studio.genlayer.com/tx/0x1d160fddc9e42b1927aac84ffbfe8dc0a0746c8fdef17b9787728cbdc716bc9a) |
| 14 | Audit USTB's 31 Dec 2025 row (a year back: expected stale under the 3-day rule) | `audit(3, "2025-12-31")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state **stale**, coverage 10000 bps, report 2025-12-31, age 338 d | [`0xef5c04f1…`](https://explorer-studio.genlayer.com/tx/0xef5c04f15bde76cf43cb309c87333f0f154864436467add50d33bb71e4ecfba9) |
| 15 | Superstate USCC: AUM >= shares x NAV, row <= 7 days old | `watch("superstate-uscc", 10000, 7)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `4` | [`0xc65970f7…`](https://explorer-studio.genlayer.com/tx/0xc65970f738fbafe445f194418f758663e540be0494c28ea4bf752406d4722082) |
| 16 | Read USCC's newest settled row (expected: ok) | `refresh(4)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | state **ok**, coverage 10000 bps, report 2026-12-02, age 2 d | [`0x3aeb27c5…`](https://explorer-studio.genlayer.com/tx/0x3aeb27c58d7260f96e8d9b76c00c3cd3cc0b3eb495e36a89cbb73a8b0d778b02) |
| 17 | Hashnote USYC: balance >= 99.9% of supply x price, round <= 3 days old | `watch("hashnote-usyc", 9990, 3)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `5` | [`0x7f0f42f3…`](https://explorer-studio.genlayer.com/tx/0x7f0f42f34c064a74cfb16359292c665ee15402ccd1b6a18223afffb86e32d641) |
| 18 | Read the newest settled round (expected: ok) | `refresh(5)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state **ok**, coverage 10000 bps, report 2026-12-02, age 2 d, round 565 | [`0x8f538760…`](https://explorer-studio.genlayer.com/tx/0x8f538760f3f0b1cbadac28250d1e2a2193ed0b8b18b3b22ece336cc043dae842) |
| 19 | Audit USYC's round of 16 Nov 2026 (18 days old: stale under this 3-day rule) | `audit(5, "2026-11-16")` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | state **stale**, coverage 10000 bps, report 2026-11-16, age 18 d, round 554 | [`0xff685cf4…`](https://explorer-studio.genlayer.com/tx/0xff685cf41fc8d3480e9828f39ad4525cbe32ff7ee31876483251dbbc97aae006) |
| 20 | Audit 26 Nov 2026, US Thanksgiving: no round was published (expected: found False, not stored) | `audit(5, "2026-11-26")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"found": false, "report_date": "2026-11-26", "source": "hashnote-usyc"}` | [`0xacc26583…`](https://explorer-studio.genlayer.com/tx/0xacc265830ea5ed96bfd581ebbdb4c2cfd8643f770a827629abcaf73a7cae7c00) |
| 21 | Audit 1 Sep 2026, older than the feed's rolling window (expected to revert: unknown, never 'no report') | `audit(5, "2026-09-01")` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | rolled back: `[EXPECTED] the reserve source gave validators no agreed answer (outage, bot wall, inconsistent page or disagreement); status unchanged, try again later` | [`0x66e3a893…`](https://explorer-studio.genlayer.com/tx/0x66e3a89378ec5fb61f6db89a9f7c991933b32435a569bde398c503da841eb302) |
| 22 | TrueUSD live attestation: reserves >= supply, snapshot <= 1 day old | `watch("trueusd-tusd", 10000, 1)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `6` | [`0x035f3cc5…`](https://explorer-studio.genlayer.com/tx/0x035f3cc5e8ded2f3230ceaf7cdd934c534c8a18d38408a986e869f14bbd98416) |
| 23 | Read the live snapshot (expected: ok) | `refresh(6)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state **ok**, coverage 10150 bps, report 2026-12-04, age 0 d | [`0xe3260694…`](https://explorer-studio.genlayer.com/tx/0xe32606944b1204769105146ed73b20dffd242b71ee8f10b6729a6756422117f7) |
| 24 | TrueUSD: a stricter rule, 10200 bps | `watch("trueusd-tusd", 10200, 1)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `7` | [`0x86edfd7e…`](https://explorer-studio.genlayer.com/tx/0x86edfd7e3895b4b9a2045f3c61eed5f0122dab1580fc4b1c7afb07e7cde3e484) |
| 25 | Same feed against 10200 bps (expected: under_collateralised) | `refresh(7)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state **under_collateralised**, coverage 10150 bps, report 2026-12-04, age 0 d | [`0x69b33665…`](https://explorer-studio.genlayer.com/tx/0x69b3366544d8e797ae643663e6fc04743c464f3747af64634e5a73881d13f6e2) |

"Idle" is the vote label the network reported for the remaining validators; we read it as "had not voted when the transaction was decided", which is our interpretation and not something the receipt states.

## Reads after the writes

| Read | Value |
|---|---|
| `covenant(0)` | `{"state": "ok", "coverage_bps": 10434, "report_date": "2026-09-30", "age_days": 65, "checked_at": "2026-12-04T19:03:38Z", "reserves_micro": 191451091374000000, "liabilities_micro": 183496460904000000, "supply_micro": 0, "attestor": "BDO Deutsche Warentreuhand"}` |
| `is_healthy(0)` | `true` |
| `covenant(1)` | `{"state": "under_collateralised", "coverage_bps": 10434, "report_date": "2026-09-30", "age_days": 65, "checked_at": "2026-12-04T19:05:08Z", "reserves_micro": 191451091374000000, "liabilities_micro": 183496460904000000, "supply_micro": 0, "attestor": "BDO Deutsche Warentreuhand"}` |
| `is_healthy(1)` | `false` |
| `covenant(2)` | `{"state": "stale", "coverage_bps": 10434, "report_date": "2026-09-30", "age_days": 65, "checked_at": "2026-12-04T19:06:17Z", "reserves_micro": 191451091374000000, "liabilities_micro": 183496460904000000, "supply_micro": 0, "attestor": "BDO Deutsche Warentreuhand"}` |
| `is_healthy(2)` | `false` |
| `attestation_index("tether-usdt")` | `{"found": true, "reports": 27, "newest": {"attestor": "BDO Deutsche Warentreuhand", "document": "https://assets.ctfassets.net/vyse88cgwfbl/7nQYtcoP9GxIUFSyro2dGK/8d0521470b9e99c8c0831019cabea4ee/ISAE_3000R_-_Opinion_Tether_International_Financial_Figure_30-09-2026.pdf", "report_date": "2026-09-30", "report_name": "Assurance Report According to ISAE 3000R on the Financials Figures and Reserves Repo` |
| `covenant(3)` | `{"state": "ok", "coverage_bps": 10000, "report_date": "2026-12-02", "age_days": 2, "checked_at": "2026-12-04T19:11:25Z", "reserves_micro": 659362543440000, "liabilities_micro": 659362543439999, "supply_micro": 58347832785823, "attestor": ""}` |
| `is_healthy(3)` | `true` |
| `covenant(4)` | `{"state": "ok", "coverage_bps": 10000, "report_date": "2026-12-02", "age_days": 2, "checked_at": "2026-12-04T19:15:05Z", "reserves_micro": 89070892110000, "liabilities_micro": 89070892110000, "supply_micro": 7526136489305, "attestor": ""}` |
| `is_healthy(4)` | `true` |
| `covenant(5)` | `{"state": "ok", "coverage_bps": 10000, "report_date": "2026-12-02", "age_days": 2, "checked_at": "2026-12-04T19:16:20Z", "reserves_micro": 2233211844692611, "liabilities_micro": 2233211844692611, "supply_micro": 1949352561149032, "attestor": ""}` |
| `is_healthy(5)` | `true` |
| `covenant(6)` | `{"state": "ok", "coverage_bps": 10150, "report_date": "2026-12-04", "age_days": 0, "checked_at": "2026-12-04T19:20:19Z", "reserves_micro": 501928900880000, "liabilities_micro": 494515082750000, "supply_micro": 494515082750000, "attestor": ""}` |
| `is_healthy(6)` | `true` |
| `covenant(7)` | `{"state": "under_collateralised", "coverage_bps": 10150, "report_date": "2026-12-04", "age_days": 0, "checked_at": "2026-12-04T19:21:30Z", "reserves_micro": 501928900880000, "liabilities_micro": 494515082750000, "supply_micro": 494515082750000, "attestor": ""}` |
| `is_healthy(7)` | `false` |
| `covenant_count()` | `8` |

## What this run shows, and what it does not

* **Pass, fail and stale on one attested report.** The same Tether figures (30 Sep 2026: assets 191,451,091,374 USD, liabilities 183,496,460,904 USD, 10,434 bps) were judged `ok` under 10000 bps / 120 days, `under_collateralised` under 10500 bps and `stale` under a 60-day limit (the report is 65 days old). Other contracts read the three verdicts as `is_healthy` true, false, false.
* **The figures match the signed report.** BDO's 30 Sep 2026 PDF, fetched through GenVM in a separate probe (`docs/live/pdf_probe.json`) and decrypted offline, states reserves of US$ 191,451,091,374 and liabilities of US$ 183,496,460,904.
* **The fund figures match the captured feeds.** USTB's agreed 2 Dec 2026 row (AUM 659,362,543.44 USD) and USYC's round 565 (balance 2,233,211,844.692611 USD) are the values in the payloads captured earlier the same day through GenVM (`tests/fixtures/`).
* **Unknown is never "no".** Asking for Tether's 30 Jun 2026 quarter (PDF-only) and for USYC on 1 Sep 2026 (out of the feed's 45-round window) both rolled back, with every validator agreeing, and nothing was stored. US Thanksgiving (26 Nov 2026), a day inside the window with no round, came back as a real `found: false`.
* **Live feed, moving timestamp.** TrueUSD's feed rewrites `updatedAt` every couple of minutes; the two TrueUSD refreshes, about a minute apart, both agreed on the same totals (501,928,900.88 USD of reserves for 494,515,082.75 TUSD, 10,150 bps).
* **Not shown live:** a half-updated or inconsistent issuer page, a bot wall during a refresh, and validators that see different totals. No source misbehaved during the run, so those paths are covered by the unit tests only (`tests/test_glrwa.py`, with real payloads edited by one figure).
* Earlier in the day, two probe transactions captured the payloads used by the tests ([live/probe.json](live/probe.json), results without bodies in [live/probe_results.json](live/probe_results.json)), and one PDF probe transaction fetched two Tether reports ([live/pdf_probe.json](live/pdf_probe.json)).
* Studionet is a test network run by GenLayer. This is not a mainnet or Bradbury/Asimov testnet deployment. Figures are reported as each issuer published them; nothing here is investment advice.

## Full transaction hashes

1. `0x42e6df29f99ccce383886753290ec82c9231373920c84ad370de15123feb1523`
2. `0x06e45b063ccb625df9dace634f5a426776d397d01c0d3f770d02e18f72f4f09f`
3. `0xc958449b7ab7b6837f283b56b621009465dc1b38c1a70ac3c48563a1f1e2831e`
4. `0x332c9d719d6e441e52c06e18d2f88bec8de85a58e8f818e19331a2dd7e8e347c`
5. `0x74856911a365499879e367f30c210c15de54739679836cf9226862d5c2a630b9`
6. `0x25ca9c2d1f6742d58ee397624851dc5dbd6de853e0e33b2b1d4177e516fc0728`
7. `0x5b1508acd2675a3277b013904b0dd4dfb2fb370e62357e9b193f5dd08499eeb6`
8. `0x961b80a1fcb9e61ec145643312eeeb03450ed9277df490ffb09c9786eed75062`
9. `0x1214b0ea698a91f52c0d4b32574baf476176de904c127c5fc20859520b720e43`
10. `0xab349038786928af3f58d8765d6a673f523f74073ec6d26b10776a2839274069`
11. `0xc7424990341763b2c0d9a5ac0aeeec2dc737de0db642eee2d976d955599f4920`
12. `0xb621787456f2c2f8ebb25bd4bdddc1b2411e44e7a855deacf8b4de6a1b703836`
13. `0x1d160fddc9e42b1927aac84ffbfe8dc0a0746c8fdef17b9787728cbdc716bc9a`
14. `0xef5c04f15bde76cf43cb309c87333f0f154864436467add50d33bb71e4ecfba9`
15. `0xc65970f738fbafe445f194418f758663e540be0494c28ea4bf752406d4722082`
16. `0x3aeb27c58d7260f96e8d9b76c00c3cd3cc0b3eb495e36a89cbb73a8b0d778b02`
17. `0x7f0f42f34c064a74cfb16359292c665ee15402ccd1b6a18223afffb86e32d641`
18. `0x8f538760f3f0b1cbadac28250d1e2a2193ed0b8b18b3b22ece336cc043dae842`
19. `0xff685cf41fc8d3480e9828f39ad4525cbe32ff7ee31876483251dbbc97aae006`
20. `0xacc265830ea5ed96bfd581ebbdb4c2cfd8643f770a827629abcaf73a7cae7c00`
21. `0x66e3a89378ec5fb61f6db89a9f7c991933b32435a569bde398c503da841eb302`
22. `0x035f3cc5e8ded2f3230ceaf7cdd934c534c8a18d38408a986e869f14bbd98416`
23. `0xe32606944b1204769105146ed73b20dffd242b71ee8f10b6729a6756422117f7`
24. `0x86edfd7e3895b4b9a2045f3c61eed5f0122dab1580fc4b1c7afb07e7cde3e484`
25. `0x69b3366544d8e797ae643663e6fc04743c464f3747af64634e5a73881d13f6e2`

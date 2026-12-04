# glsat live evidence: ParametricCropInsurance on GenLayer studionet

Network: GenLayer studionet. Contract (ParametricCropInsurance): [`0x5B011E4A6b71A040E9b6c848De92C9e9834E1d76`](https://explorer-studio.genlayer.com/address/0x5B011E4A6b71A040E9b6c848De92C9e9834E1d76).
Insurer: `0xF94ef3072eF5F4d943892BC143Bd63D863907AF8`. Insured: `0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41` (two throw-away accounts).
Run on 2026-12-04 (UTC) with `scripts/live_run.py`, first transaction at 2026-12-04T04:39:33Z, last at 2026-12-04T05:10:23Z. Raw record: [live/run.json](live/run.json).
SHA-256 of the deployed source, equal to `contracts/crop_insurance.py` in this folder: `40ef44fb47f73cbf7046ae13a1def8078587bd759b7e334da5a7c70adc740cd5`.

**33 transactions. Every one was decided `MAJORITY_AGREE`, with no disagreeing vote.** 30 executed successfully and 3 rolled back with the contract's own `[EXPECTED]` error, which is the intended result for those 3 (#23, #26, #27).
During these transactions each validator fetched NASA POWER, the Open-Meteo ERA5 archive, the ORNL DAAC MODIS service and NOAA NCEI itself; nothing was mocked.

## What happened, in one paragraph

Eight real seasons were sold as policies (1 GEN cover, 0.1 GEN premium each) and settled. The four
documented disasters paid the insured: Illinois 2012 drought, Zambia 2024 drought, Kenya Oct-Dec 2022
drought, Sindh August 2022 flood. The three normal seasons (Illinois 2014, Zambia 2023, Sindh 2021)
returned cover and premium to the insurer. Kenya Oct-Dec 2021, where NASA POWER recorded 218.91 mm and
ERA5 47.60 mm, on both sides of the 85 mm trigger and 78% apart, was refused by consensus (#23), stayed
active, and was voided after its `void_after` time (#33): premium back to the insured, cover back to
the insurer. Kenya 2019 is in the tests, not the live run.

## Transactions

| # | What was asked | From | Method and arguments | Consensus | Outcome | Transaction |
|---|---|---|---|---|---|---|
| 1 | Deploy `contracts/crop_insurance.py` | insurer | deploy | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `null` | [`0xa687d7c8…`](https://explorer-studio.genlayer.com/tx/0xa687d7c8853f5f8a916903c82ce644eb6cd72fc1edf53c243ac1273ee019cc9b) |
| 2 | Illinois 2012 (drought): insurer creates the policy, locks 1 GEN cover | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "drought", 397000, -893000, "2012-06-01", "2012-07-31", 11000, 5000, 100000000000000000, "2026-12-31T00:00:00Z", "2027-06-30T00:00:00Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `1` | [`0xe3c2013a…`](https://explorer-studio.genlayer.com/tx/0xe3c2013afdeaca35e59e2c6335c93050aa2489df2ad4b3a5b59e3bdbef52a50f) |
| 3 | Illinois 2012 (drought): insured pays the 0.1 GEN premium | insured | `pay_premium(1)` with value 100000000000000000 (0.1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `active` | [`0x014cb419…`](https://explorer-studio.genlayer.com/tx/0x014cb4195388a5fe27f54c2ad2672781adb3778e34a583f15692e0eb91097ec7) |
| 4 | Illinois 2014 (normal): insurer creates the policy, locks 1 GEN cover | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "drought", 397000, -893000, "2014-06-01", "2014-07-31", 11000, 5000, 100000000000000000, "2026-12-31T00:00:00Z", "2027-06-30T00:00:00Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `2` | [`0x1d1e7dea…`](https://explorer-studio.genlayer.com/tx/0x1d1e7deae95ab974df7a1315a9860aa44a9ce435f107cfbb044f62f7ea42fcbe) |
| 5 | Illinois 2014 (normal): insured pays the 0.1 GEN premium | insured | `pay_premium(2)` with value 100000000000000000 (0.1 GEN) | MAJORITY_AGREE (5 agree, 0 disagree, 0 idle) | state `active` | [`0x747bba89…`](https://explorer-studio.genlayer.com/tx/0x747bba8926667c22b71de527e2904dd7cfeb5816b674a19287da3f4ede24692d) |
| 6 | Zambia 2024 (drought): insurer creates the policy, locks 1 GEN cover | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "drought", -168000, 269500, "2024-01-15", "2024-03-15", 18500, 5000, 100000000000000000, "2026-12-31T00:00:00Z", "2027-06-30T00:00:00Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `3` | [`0xa44ec2f7…`](https://explorer-studio.genlayer.com/tx/0xa44ec2f7a26c01551b4ca092e440f33e0800c11fe56ed97d95426c22c79bf089) |
| 7 | Zambia 2024 (drought): insured pays the 0.1 GEN premium | insured | `pay_premium(3)` with value 100000000000000000 (0.1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `active` | [`0xb4ebbc3f…`](https://explorer-studio.genlayer.com/tx/0xb4ebbc3fae220c2e995ba8ae0d5ce9d41d1c6ad31ff2cae0c9786a868e6d709e) |
| 8 | Zambia 2023 (normal): insurer creates the policy, locks 1 GEN cover | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "drought", -168000, 269500, "2023-01-15", "2023-03-15", 18500, 5000, 100000000000000000, "2026-12-31T00:00:00Z", "2027-06-30T00:00:00Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `4` | [`0x9ea4a3ae…`](https://explorer-studio.genlayer.com/tx/0x9ea4a3ae4d536af5f91cfd08c31e34c75661451e0581c3e07d0e0264a3fffe68) |
| 9 | Zambia 2023 (normal): insured pays the 0.1 GEN premium | insured | `pay_premium(4)` with value 100000000000000000 (0.1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `active` | [`0xe5ab034b…`](https://explorer-studio.genlayer.com/tx/0xe5ab034be76aa14aa2874380661f4f7f011a2a25655168f8b0748203ee6906fe) |
| 10 | Kenya 2022 (drought): insurer creates the policy, locks 1 GEN cover | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "drought", 23300, 379900, "2022-10-01", "2022-12-31", 8500, 5000, 100000000000000000, "2026-12-31T00:00:00Z", "2027-06-30T00:00:00Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `5` | [`0xeacee4d6…`](https://explorer-studio.genlayer.com/tx/0xeacee4d67b3dc1e3b8e8de68162f57e161142683cbc868ebc8592d4468af2224) |
| 11 | Kenya 2022 (drought): insured pays the 0.1 GEN premium | insured | `pay_premium(5)` with value 100000000000000000 (0.1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `active` | [`0x01cac77c…`](https://explorer-studio.genlayer.com/tx/0x01cac77c0a9e07ad2096c9f1100d88c3362bb125543fa27b995fdf47e233fa49) |
| 12 | Kenya 2021 (sources disagree): insurer creates the policy, locks 1 GEN cover | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "drought", 23300, 379900, "2021-10-01", "2021-12-31", 8500, 5000, 100000000000000000, "2026-12-04T04:54:35Z", "2026-12-04T05:09:35Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `6` | [`0xa6a81c2b…`](https://explorer-studio.genlayer.com/tx/0xa6a81c2b5d330fc7fa30693f088e8521d2b017f358768b4d2dc62bfd10fd2610) |
| 13 | Kenya 2021 (sources disagree): insured pays the 0.1 GEN premium | insured | `pay_premium(6)` with value 100000000000000000 (0.1 GEN) | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | state `active` | [`0x0d503585…`](https://explorer-studio.genlayer.com/tx/0x0d5035853792b4f5f8ba8a82c5b43bcaa2d028d94e6760f1f9cf71296b9a4298) |
| 14 | Sindh 2022 (flood): insurer creates the policy, locks 1 GEN cover | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "flood", 267300, 677800, "2022-08-01", "2022-08-31", 24500, 5000, 100000000000000000, "2026-12-31T00:00:00Z", "2027-06-30T00:00:00Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | returned `7` | [`0xe31fc0b3…`](https://explorer-studio.genlayer.com/tx/0xe31fc0b37a18e9f79e33277b7d4335d8b32cc81313e1d50d31f483d6f4316c69) |
| 15 | Sindh 2022 (flood): insured pays the 0.1 GEN premium | insured | `pay_premium(7)` with value 100000000000000000 (0.1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `active` | [`0x5902795f…`](https://explorer-studio.genlayer.com/tx/0x5902795f2d645736682bcbd5691edcc9df0d9650ae26276ea49f1763a5c95773) |
| 16 | Sindh 2021 (normal): insurer creates the policy, locks 1 GEN cover | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "flood", 267300, 677800, "2021-08-01", "2021-08-31", 24500, 5000, 100000000000000000, "2026-12-31T00:00:00Z", "2027-06-30T00:00:00Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `8` | [`0x8e055a04…`](https://explorer-studio.genlayer.com/tx/0x8e055a042ddeb5559f014b71d5593565af06d5532560fdd9a16bbb46d57cd53f) |
| 17 | Sindh 2021 (normal): insured pays the 0.1 GEN premium | insured | `pay_premium(8)` with value 100000000000000000 (0.1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `active` | [`0xb4e4ef51…`](https://explorer-studio.genlayer.com/tx/0xb4e4ef516c0e982b810c7f0b42c39a74a9512496344447d6e87eef1397c5c915) |
| 18 | Illinois 2012 (drought): settle | insurer | `settle(1)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | state `paid`, outcome `yes`, reading `{"days": 61, "era5_mm_x100": 3350, "index_mm_x100": 3731, "power_mm_x100": 4113, "spread_bps": 1855}` | [`0xc88d48a9…`](https://explorer-studio.genlayer.com/tx/0xc88d48a9cee3ddcc120a988b401baf56abce4a5052a8dd0d76a96d6c71c97ee7) |
| 19 | Illinois 2014 (normal): settle | insurer | `settle(2)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `no_claim`, outcome `no`, reading `{"days": 61, "era5_mm_x100": 22090, "index_mm_x100": 21679, "power_mm_x100": 21269, "spread_bps": 371}` | [`0x56b6ac2e…`](https://explorer-studio.genlayer.com/tx/0x56b6ac2ea127282178c4766350be4972f76280d664e0051143865856397cef4c) |
| 20 | Zambia 2024 (drought): settle | insurer | `settle(3)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `paid`, outcome `yes`, reading `{"days": 61, "era5_mm_x100": 10650, "index_mm_x100": 14219, "power_mm_x100": 17788, "spread_bps": 4012}` | [`0x5b52703e…`](https://explorer-studio.genlayer.com/tx/0x5b52703e01ccefffedf39386dc8cf1274e237ad6ce20be8a4ace918f250e9160) |
| 21 | Zambia 2023 (normal): settle | insurer | `settle(4)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `no_claim`, outcome `no`, reading `{"days": 60, "era5_mm_x100": 53940, "index_mm_x100": 45721, "power_mm_x100": 37503, "spread_bps": 3047}` | [`0x2a6d2a4a…`](https://explorer-studio.genlayer.com/tx/0x2a6d2a4a10768029a4975ff763afb2ca8cff53d0f44c0962784ac59ba729736a) |
| 22 | Kenya 2022 (drought): settle | insurer | `settle(5)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `paid`, outcome `yes`, reading `{"days": 92, "era5_mm_x100": 5490, "index_mm_x100": 6836, "power_mm_x100": 8183, "spread_bps": 3290}` | [`0x5bd36788…`](https://explorer-studio.genlayer.com/tx/0x5bd3678882650e3ecc07a54a4acc5876186384e049d89c9b1ce02ca7b3c42cf9) |
| 23 | Kenya 2021 (sources disagree): settle | insurer | `settle(6)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | rolled back: `[EXPECTED] the two sources disagree at the threshold (NASA POWER 21891, ERA5 4760 mm x100, 7825 bps apart, limit 5000); nothing changed. If it is never settled, void() returns the premium after 2026-12-04T05:09:35Z` | [`0x10d783f6…`](https://explorer-studio.genlayer.com/tx/0x10d783f63327ee0745e12198da883d0dcb795493d13303008e608b9c86806f1c) |
| 24 | Sindh 2022 (flood): settle | insurer | `settle(7)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `paid`, outcome `yes`, reading `{"days": 31, "era5_mm_x100": 36510, "index_mm_x100": 60925, "power_mm_x100": 85341, "spread_bps": 5721}` | [`0xef44bb42…`](https://explorer-studio.genlayer.com/tx/0xef44bb42b44f5f1546047236e1d28e8b325e5a2d559c64b65eb6e4b93c69846a) |
| 25 | Sindh 2021 (normal): settle | insurer | `settle(8)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | state `no_claim`, outcome `no`, reading `{"days": 31, "era5_mm_x100": 170, "index_mm_x100": 185, "power_mm_x100": 201, "spread_bps": 1542}` | [`0x4de3d6e6…`](https://explorer-studio.genlayer.com/tx/0x4de3d6e64120feb6f6e659333c494cf05ae222bf2a8e06cc91004570ef3d50f5) |
| 26 | Settle the paid Illinois 2012 policy again. Must be refused | insurer | `settle(1)` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | rolled back: `[EXPECTED] policy is paid` | [`0xa2f87331…`](https://explorer-studio.genlayer.com/tx/0xa2f87331fc4da9c6db9c07bda435cc6a0007080da6acfd98070e1fe8a75ec46b) |
| 27 | Record rain for Jul-Aug 2026 (not final yet). Must be refused before any request | insurer | `record_rain(397000, -893000, "2026-07-01", "2026-08-31")` | MAJORITY_AGREE (4 agree, 0 disagree, 1 idle) | rolled back: `[EXPECTED] data for a window ending 2026-08-31 is final from 2026-12-29 (120 days later)` | [`0xda67f007…`](https://explorer-studio.genlayer.com/tx/0xda67f007d0e7d8cd2fb0acb8ac46c3a8b89b43cd175930a5fd2d568badb72ac0) |
| 28 | Insurer offers a policy for summer 2027 (locks 1 GEN) | insurer | `create_policy("0x2B95ED85bD880B9AB9A67b17F61f5c70969e4e41", "drought", 397000, -893000, "2027-06-01", "2027-07-31", 11000, 5000, 100000000000000000, "2027-05-31T00:00:00Z", "2028-06-30T00:00:00Z")` with value 1000000000000000000 (1 GEN) | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `9` | [`0x07147ec3…`](https://explorer-studio.genlayer.com/tx/0x07147ec354a562eea5c93008ea317cc1636002463690d83dfd2b86309b60ac8c) |
| 29 | Insurer withdraws that unpaid offer (1 GEN back) | insurer | `cancel(9)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `cancelled` | [`0x5eb6dfea…`](https://explorer-studio.genlayer.com/tx/0x5eb6dfea906bfdc2a445966bbe0fdffd2ad7379088b2be7a1e8bc1964adb2c8c) |
| 30 | MODIS NDVI at the Illinois point, Jul-Aug 2012 | insurer | `record_ndvi(397000, -893000, "2012-07-01", "2012-08-31")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"composites": [["2012-07-11", 7434, 81, 81, "2021212101439"], ["2012-07-27", 6721, 81, 81, "2021213104203"], ["2012-08-12", 6242, 81, 81, "2021214064934"], ["2012-08-28", 5292, 81, 81, "2021215101557"]], "end": "2012-08-31", "lat_e4": 397000, "lon_e4": -893000, "mean_ndvi_e4": 6422, "product": "MOD13Q1", "start": "2012-07-01"}` | [`0x7ccc3f14…`](https://explorer-studio.genlayer.com/tx/0x7ccc3f14de042f882920c233a1da47828e4570539e85f3bf3d649815b9585c63) |
| 31 | MODIS NDVI at the Illinois point, Jul-Aug 2014 | insurer | `record_ndvi(397000, -893000, "2014-07-01", "2014-08-31")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"composites": [["2014-07-12", 9035, 81, 81, "2021259105222"], ["2014-07-28", 9109, 81, 81, "2021260025638"], ["2014-08-13", 8834, 81, 81, "2021261005131"], ["2014-08-29", 6845, 81, 81, "2021261235137"]], "end": "2014-08-31", "lat_e4": 397000, "lon_e4": -893000, "mean_ndvi_e4": 8455, "product": "MOD13Q1", "start": "2014-07-01"}` | [`0xcf9fa40a…`](https://explorer-studio.genlayer.com/tx/0xcf9fa40ade2db125583842659d1e72214a94cab40d972e49cdb2278691043155) |
| 32 | NOAA GHCN-Daily gauge USW00093822 (Springfield, IL airport), Jun-Jul 2012 | insurer | `record_station("USW00093822", "2012-06-01", "2012-07-31")` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | returned `{"days": 61, "days_reported": 61, "end": "2012-07-31", "max_day_mm_x10": 97, "start": "2012-06-01", "station": "USW00093822", "total_mm_x10": 327}` | [`0xf77e329c…`](https://explorer-studio.genlayer.com/tx/0xf77e329c6e75fcc3266429ae2335680ba78ca77f680afbe78d86f80055b2895a) |
| 33 | Void the unsettleable Kenya 2021 policy after `void_after`: premium back to the insured, cover back to the insurer | insurer | `void(6)` | MAJORITY_AGREE (3 agree, 0 disagree, 2 idle) | state `void` | [`0xad8f4feb…`](https://explorer-studio.genlayer.com/tx/0xad8f4feb73a6637b8bdd5aa6f80fe24aa766eba743c617a55b1d2fa71deb4fd3) |

"Idle" is the vote label the network reported for the remaining validators; we read it as "had not voted when the transaction was decided", which is our interpretation and not something the receipt states. Policy ids: 1 Illinois 2012, 2 Illinois 2014, 3 Zambia 2024, 4 Zambia 2023, 5 Kenya 2022, 6 Kenya 2021, 7 Sindh 2022, 8 Sindh 2021, 9 the cancelled 2027 offer.

## The GEN moved

Balances read with `genlayer-py` `get_balance` during the run. Both accounts were funded with 100 GEN by studionet's faucet call at the start.

| When | At (UTC) | Insurer (wei) | Insured (wei) |
|---|---|---|---|
| while premiums were being paid | 2026-12-04T04:40:42Z | 98899921371999988590 (98.899921 GEN) | 99799999999999989648 (99.800000 GEN) |
| after the eight settle transactions were decided | 2026-12-04T04:52:37Z | 94398314563999954013 (94.398315 GEN) | 103199370975999992710 (103.199371 GEN) |
| end | 2026-12-04T05:12:46Z | 96697585689999978015 (96.697586 GEN) | 103299370975999992710 (103.299371 GEN) |

Expected from the contract's rules, before fees: insured 100 - 8 x 0.1 (premiums) + 4 x 1 (four payouts) + 0.1 (Kenya 2021 premium returned by `void`) = **103.3 GEN**; insurer 100 - 9 x 1 (covers locked) + 1 (cancelled offer) + 4 x 0.1 (premiums of paid policies) + 3 x 1.1 (no-claim policies) + 1 (Kenya 2021 cover returned by `void`) = **96.7 GEN**. Observed: 103.299371 and 96.697586 GEN. The remaining differences (0.000629 and 0.002414 GEN) are consistent with transaction fees; they were not itemised. The middle snapshot was taken right after the settle transactions were decided; transfer messages execute when a transaction is finalized, so some had not landed yet. Unlike [glevm](../../glevm/docs/LIVE_EVIDENCE.md), the credit of the paid-out GEN was observed here.

## The readings agree with the independent probe

Every rain total the contract stored equals what the studionet probe contract had captured from the same URLs a few minutes earlier (`tests/captured.json`, probe transactions below), to the hundredth of a millimetre: for example Illinois 2012, NASA POWER 4113 and ERA5 3350 (mm x100), in both. The MODIS composites (medians 7434, 6721, 6242, 5292 for 2012; 9035, 9109, 8834, 6845 for 2014, with the same NASA processing dates) and the Springfield gauge total (32.7 mm over 61 reported days) are equal too. The Springfield airport gauge recorded 32.7 mm for June-July 2012 against 289.8 mm for June-July 2014, which agrees with the two models' picture of the drought; the 2014 gauge figure comes from the probe only.

## Reads after the writes

| Read | Value |
|---|---|
| `policy(1)` | `{"cover": 1000000000000000000, "end": "2012-07-31", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": 397000, "lon_e4": -893000, "max_spread_bps": 5000, "outcome": "yes", "peril": "drought", "premium": 100000000000000000, "reading": {"days": 61, "era5_mm_x100": 3350, "index_mm_x100": 3731, "power_mm_x100": 4113, "spread_bps": 1855}, "sale_ends": "2026-12-31T00:00:00Z", "settles_from": "2012-11-28", "start": "2012-06-01", "state": "paid", "threshold_mm_x100": 11000, "void_after": "2027-06-30T00:00:00Z"}` |
| `policy(2)` | `{"cover": 1000000000000000000, "end": "2014-07-31", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": 397000, "lon_e4": -893000, "max_spread_bps": 5000, "outcome": "no", "peril": "drought", "premium": 100000000000000000, "reading": {"days": 61, "era5_mm_x100": 22090, "index_mm_x100": 21679, "power_mm_x100": 21269, "spread_bps": 371}, "sale_ends": "2026-12-31T00:00:00Z", "settles_from": "2014-11-28", "start": "2014-06-01", "state": "no_claim", "threshold_mm_x100": 11000, "void_after": "2027-06-30T00:00:00Z"}` |
| `policy(3)` | `{"cover": 1000000000000000000, "end": "2024-03-15", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": -168000, "lon_e4": 269500, "max_spread_bps": 5000, "outcome": "yes", "peril": "drought", "premium": 100000000000000000, "reading": {"days": 61, "era5_mm_x100": 10650, "index_mm_x100": 14219, "power_mm_x100": 17788, "spread_bps": 4012}, "sale_ends": "2026-12-31T00:00:00Z", "settles_from": "2024-07-13", "start": "2024-01-15", "state": "paid", "threshold_mm_x100": 18500, "void_after": "2027-06-30T00:00:00Z"}` |
| `policy(4)` | `{"cover": 1000000000000000000, "end": "2023-03-15", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": -168000, "lon_e4": 269500, "max_spread_bps": 5000, "outcome": "no", "peril": "drought", "premium": 100000000000000000, "reading": {"days": 60, "era5_mm_x100": 53940, "index_mm_x100": 45721, "power_mm_x100": 37503, "spread_bps": 3047}, "sale_ends": "2026-12-31T00:00:00Z", "settles_from": "2023-07-13", "start": "2023-01-15", "state": "no_claim", "threshold_mm_x100": 18500, "void_after": "2027-06-30T00:00:00Z"}` |
| `policy(5)` | `{"cover": 1000000000000000000, "end": "2022-12-31", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": 23300, "lon_e4": 379900, "max_spread_bps": 5000, "outcome": "yes", "peril": "drought", "premium": 100000000000000000, "reading": {"days": 92, "era5_mm_x100": 5490, "index_mm_x100": 6836, "power_mm_x100": 8183, "spread_bps": 3290}, "sale_ends": "2026-12-31T00:00:00Z", "settles_from": "2023-04-30", "start": "2022-10-01", "state": "paid", "threshold_mm_x100": 8500, "void_after": "2027-06-30T00:00:00Z"}` |
| `policy(6)` | `{"cover": 1000000000000000000, "end": "2021-12-31", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": 23300, "lon_e4": 379900, "max_spread_bps": 5000, "peril": "drought", "premium": 100000000000000000, "sale_ends": "2026-12-04T04:54:35Z", "settles_from": "2022-04-30", "start": "2021-10-01", "state": "active", "threshold_mm_x100": 8500, "void_after": "2026-12-04T05:09:35Z"}` |
| `policy(7)` | `{"cover": 1000000000000000000, "end": "2022-08-31", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": 267300, "lon_e4": 677800, "max_spread_bps": 5000, "outcome": "yes", "peril": "flood", "premium": 100000000000000000, "reading": {"days": 31, "era5_mm_x100": 36510, "index_mm_x100": 60925, "power_mm_x100": 85341, "spread_bps": 5721}, "sale_ends": "2026-12-31T00:00:00Z", "settles_from": "2022-12-29", "start": "2022-08-01", "state": "paid", "threshold_mm_x100": 24500, "void_after": "2027-06-30T00:00:00Z"}` |
| `policy(8)` | `{"cover": 1000000000000000000, "end": "2021-08-31", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": 267300, "lon_e4": 677800, "max_spread_bps": 5000, "outcome": "no", "peril": "flood", "premium": 100000000000000000, "reading": {"days": 31, "era5_mm_x100": 170, "index_mm_x100": 185, "power_mm_x100": 201, "spread_bps": 1542}, "sale_ends": "2026-12-31T00:00:00Z", "settles_from": "2021-12-29", "start": "2021-08-01", "state": "no_claim", "threshold_mm_x100": 24500, "void_after": "2027-06-30T00:00:00Z"}` |
| `reading("rain|397000|-893000|2012-06-01|2012-07-31")` | `{"days": 61, "end": "2012-07-31", "era5_cell_e4": [397500, -892500], "era5_max_day_mm_x100": 990, "era5_mm_x100": 3350, "index_mm_x100": 3731, "lat_e4": 397000, "lon_e4": -893000, "power_max_day_mm_x100": 1417, "power_mm_x100": 4113, "spread_bps": 1855, "start": "2012-06-01"}` |
| `reading("ndvi|397000|-893000|2012-07-01|2012-08-31")` | `{"composites": [["2012-07-11", 7434, 81, 81, "2021212101439"], ["2012-07-27", 6721, 81, 81, "2021213104203"], ["2012-08-12", 6242, 81, 81, "2021214064934"], ["2012-08-28", 5292, 81, 81, "2021215101557"]], "end": "2012-08-31", "lat_e4": 397000, "lon_e4": -893000, "mean_ndvi_e4": 6422, "product": "MOD13Q1", "start": "2012-07-01"}` |
| `reading("ndvi|397000|-893000|2014-07-01|2014-08-31")` | `{"composites": [["2014-07-12", 9035, 81, 81, "2021259105222"], ["2014-07-28", 9109, 81, 81, "2021260025638"], ["2014-08-13", 8834, 81, 81, "2021261005131"], ["2014-08-29", 6845, 81, 81, "2021261235137"]], "end": "2014-08-31", "lat_e4": 397000, "lon_e4": -893000, "mean_ndvi_e4": 8455, "product": "MOD13Q1", "start": "2014-07-01"}` |
| `reading("station|USW00093822|2012-06-01|2012-07-31")` | `{"days": 61, "days_reported": 61, "end": "2012-07-31", "max_day_mm_x10": 97, "start": "2012-06-01", "station": "USW00093822", "total_mm_x10": 327}` |
| `reading("rain|23300|379900|2021-10-01|2021-12-31")` | `{}` |
| `policy(6)` | `{"cover": 1000000000000000000, "end": "2021-12-31", "insured": "0x2b95ed85bd880b9ab9a67b17f61f5c70969e4e41", "insurer": "0xf94ef3072ef5f4d943892bc143bd63d863907af8", "lat_e4": 23300, "lon_e4": 379900, "max_spread_bps": 5000, "peril": "drought", "premium": 100000000000000000, "sale_ends": "2026-12-04T04:54:35Z", "settles_from": "2022-04-30", "start": "2021-10-01", "state": "void", "threshold_mm_x100": 8500, "void_after": "2026-12-04T05:09:35Z"}` |
| `policy_count()` | `9` |

`reading("rain|23300|379900|2021-10-01|2021-12-31")` is `{}`: the Kenya 2021 reading was never stored, because the transaction that read it rolled back.

## Probe transactions (source reachability and the test data)

The probe contract [`0x7e514061F897DC987AEA23647383A6f1CFF53d40`](https://explorer-studio.genlayer.com/address/0x7e514061F897DC987AEA23647383A6f1CFF53d40) (deploy `0x58ed12cba76e9242b95db1876571e13492786e5b79547778c3da7e96832fc785`, source `docs/live/probe_contract.py`) fetched every candidate source with `gl.nondet.web.get`:

| Batch | Transaction | Captured at (UTC) |
|---|---|---|
| b1 | `0xb00c89de0b1909cfa9cf91ae9ddd8b4d513728804818d4cb82e84a78a4371ff5` | 2026-12-04T04:21:38.736518Z |
| b3 | `0xcf4b8f6148aa4cb2e925d5f85c6dddb70a02256a38c1633e71c7dc46d3ad67f2` | 2026-12-04T04:24:04.658837Z |
| b4 | `0xdb0274474cffe468e88026ba1fea3b9b42c32acca7b6ec74a0987354091d0b14` | 2026-12-04T04:24:44.350372Z |
| b5 | `0x4ba2f9a7f6cd64a2e06f2df45224cfbf6c47acaac6d1bf07d16dd39fcaf03208` | 2026-12-04T04:25:19.548807Z |
| b6 | `0x03958f34608edd627db98c35e6ed2dbc71943b5fb374e0a839533cc7fbd1bd4a` | 2026-12-04T04:28:17.772597Z |
| b7 | `0x4336a151e6bfec5f159770fcdce9fb3a88f8997d18ec5640b93a0675c268fb6f` | 2026-12-04T04:29:41.628823Z |
| b8 | `0xdec4f4ad8bf4e833b5409cc8267ade4addcc33df57002ffc0946b7da3e09f02d` | 2026-12-04T04:32:55.528885Z |
An earlier batch captured the Illinois climatology at 39.80 N 89.65 W (downtown Springfield); the point was moved to farmland at 39.70 N 89.30 W after the MODIS probe showed urban NDVI there, and that batch is not used. A first probe deployment failed with `invalid_contract runner malformed` because comment lines followed the `Depends` header line; the comments were turned into a docstring.

## Full transaction hashes

| # | Hash |
|---|---|
| 1 | `0xa687d7c8853f5f8a916903c82ce644eb6cd72fc1edf53c243ac1273ee019cc9b` |
| 2 | `0xe3c2013afdeaca35e59e2c6335c93050aa2489df2ad4b3a5b59e3bdbef52a50f` |
| 3 | `0x014cb4195388a5fe27f54c2ad2672781adb3778e34a583f15692e0eb91097ec7` |
| 4 | `0x1d1e7deae95ab974df7a1315a9860aa44a9ce435f107cfbb044f62f7ea42fcbe` |
| 5 | `0x747bba8926667c22b71de527e2904dd7cfeb5816b674a19287da3f4ede24692d` |
| 6 | `0xa44ec2f7a26c01551b4ca092e440f33e0800c11fe56ed97d95426c22c79bf089` |
| 7 | `0xb4ebbc3fae220c2e995ba8ae0d5ce9d41d1c6ad31ff2cae0c9786a868e6d709e` |
| 8 | `0x9ea4a3ae4d536af5f91cfd08c31e34c75661451e0581c3e07d0e0264a3fffe68` |
| 9 | `0xe5ab034be76aa14aa2874380661f4f7f011a2a25655168f8b0748203ee6906fe` |
| 10 | `0xeacee4d67b3dc1e3b8e8de68162f57e161142683cbc868ebc8592d4468af2224` |
| 11 | `0x01cac77c0a9e07ad2096c9f1100d88c3362bb125543fa27b995fdf47e233fa49` |
| 12 | `0xa6a81c2b5d330fc7fa30693f088e8521d2b017f358768b4d2dc62bfd10fd2610` |
| 13 | `0x0d5035853792b4f5f8ba8a82c5b43bcaa2d028d94e6760f1f9cf71296b9a4298` |
| 14 | `0xe31fc0b37a18e9f79e33277b7d4335d8b32cc81313e1d50d31f483d6f4316c69` |
| 15 | `0x5902795f2d645736682bcbd5691edcc9df0d9650ae26276ea49f1763a5c95773` |
| 16 | `0x8e055a042ddeb5559f014b71d5593565af06d5532560fdd9a16bbb46d57cd53f` |
| 17 | `0xb4e4ef516c0e982b810c7f0b42c39a74a9512496344447d6e87eef1397c5c915` |
| 18 | `0xc88d48a9cee3ddcc120a988b401baf56abce4a5052a8dd0d76a96d6c71c97ee7` |
| 19 | `0x56b6ac2ea127282178c4766350be4972f76280d664e0051143865856397cef4c` |
| 20 | `0x5b52703e01ccefffedf39386dc8cf1274e237ad6ce20be8a4ace918f250e9160` |
| 21 | `0x2a6d2a4a10768029a4975ff763afb2ca8cff53d0f44c0962784ac59ba729736a` |
| 22 | `0x5bd3678882650e3ecc07a54a4acc5876186384e049d89c9b1ce02ca7b3c42cf9` |
| 23 | `0x10d783f63327ee0745e12198da883d0dcb795493d13303008e608b9c86806f1c` |
| 24 | `0xef44bb42b44f5f1546047236e1d28e8b325e5a2d559c64b65eb6e4b93c69846a` |
| 25 | `0x4de3d6e64120feb6f6e659333c494cf05ae222bf2a8e06cc91004570ef3d50f5` |
| 26 | `0xa2f87331fc4da9c6db9c07bda435cc6a0007080da6acfd98070e1fe8a75ec46b` |
| 27 | `0xda67f007d0e7d8cd2fb0acb8ac46c3a8b89b43cd175930a5fd2d568badb72ac0` |
| 28 | `0x07147ec354a562eea5c93008ea317cc1636002463690d83dfd2b86309b60ac8c` |
| 29 | `0x5eb6dfea906bfdc2a445966bbe0fdffd2ad7379088b2be7a1e8bc1964adb2c8c` |
| 30 | `0x7ccc3f14de042f882920c233a1da47828e4570539e85f3bf3d649815b9585c63` |
| 31 | `0xcf9fa40ade2db125583842659d1e72214a94cab40d972e49cdb2278691043155` |
| 32 | `0xf77e329c6e75fcc3266429ae2335680ba78ca77f680afbe78d86f80055b2895a` |
| 33 | `0xad8f4feb73a6637b8bdd5aa6f80fe24aa766eba743c617a55b1d2fa71deb4fd3` |

## Notes

* Studionet is a test network run by GenLayer. This is not a mainnet or Bradbury/Asimov testnet deployment.
* The policies replay past seasons, so they were sold after the season. A real policy is sold before it.
* Not observed live: source outages, a disagreeing validator, a leader returning `{}`. Those paths are covered by the unit tests only. Which source each validator reached and when was not recorded.

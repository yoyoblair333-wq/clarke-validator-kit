# preflight live evidence (GenLayer studionet)

49 studionet transactions in total (deployments included). Every row links to the studionet explorer; the trimmed transactions are in `docs/live/<run>/tx/`.

## support-desk

Spec [`examples/support_desk.spec.json`](../examples/support_desk.spec.json), source [`examples/support_desk.py`](../examples/support_desk.py) (SHA-256 of the source file `0650e56b9e357b28…`; the deployed source is this file). Sent 2026-12-04T04:23:52Z to 2026-12-04T04:34:47Z UTC with `preflight.py run`. Full report: [live/support-desk/REPORT.md](live/support-desk/REPORT.md).

Deployment: contract [`0x0D71e31D3E7c8Be92C2A6a6CdA8598854F553579`](https://explorer-studio.genlayer.com/address/0x0D71e31D3E7c8Be92C2A6a6CdA8598854F553579), transaction [`0x9b0d0c71c0…`](https://explorer-studio.genlayer.com/tx/0x9b0d0c71c0201c10d1228ea3ef0d48acb4efcabad032128f71ac0242fd9f0b1b).

| Input | Verdict | Agreed in round 1 | Accepted | Mean rounds |
|---|---|---|---|---|
| triage: double charge | PASSES | 3/3 | 3/3 | 1.00 |
| triage: login loop | ROTATES | 2/3 | 3/3 | 1.33 |
| summary_exact: late parcel | STALLS | 0/3 | 0/3 | 4.00 |
| summary_exact: plan change | STALLS | 0/3 | 0/3 | 4.00 |
| summary_checked: late parcel | PASSES | 3/3 | 3/3 | 1.00 |
| summary_checked: plan change | PASSES | 3/3 | 3/3 | 1.00 |
| btc_exact | ROTATES | 3/6 | 6/6 | 1.50 |
| btc_tolerant | PASSES | 4/4 | 4/4 | 1.00 |

| # | Input | Run | Transaction | Outcome | Rounds | Round 1 |
|---|---|---|---|---|---|---|
| 1 | triage: double charge | 1 | [`0x14255bda2e…`](https://explorer-studio.genlayer.com/tx/0x14255bda2e019e7253cbf0a17a7a0274affc810b3b0d07bd60031cb088aa6be0) | accepted | 1 | Accepted |
| 2 | triage: login loop | 1 | [`0xc0566f974b…`](https://explorer-studio.genlayer.com/tx/0xc0566f974be7e07e5ee88382d1bbbb94a6a0ff1e59f46226e6e6e4c8e2a195f0) | accepted | 2 | Leader Rotation |
| 3 | summary_exact: late parcel | 1 | [`0x6eb52bf59a…`](https://explorer-studio.genlayer.com/tx/0x6eb52bf59aad275883d0a87b9707f4fd0bd6b57c5c321fe63b95412d41b24fd6) | undetermined | 4 | Leader Rotation |
| 4 | summary_exact: plan change | 1 | [`0x8ec2cb1b3e…`](https://explorer-studio.genlayer.com/tx/0x8ec2cb1b3ee266c683d70dfcd81bb78795bd2557b995d0dfda62850ff02e24fa) | undetermined | 4 | Leader Rotation |
| 5 | summary_checked: late parcel | 1 | [`0xca079d49ff…`](https://explorer-studio.genlayer.com/tx/0xca079d49ffed77c56f9d62d200bd7cbe61fcabcd58cf04afbcb8d4ccb54bddae) | accepted | 1 | Accepted |
| 6 | summary_checked: plan change | 1 | [`0x5d6e1357ea…`](https://explorer-studio.genlayer.com/tx/0x5d6e1357eaa7d1277f278982545b351f415639afbd0fd83ab00861455ac334b1) | accepted | 1 | Accepted |
| 7 | btc_exact | 1 | [`0x007841e82e…`](https://explorer-studio.genlayer.com/tx/0x007841e82ebac3ee3ef863fedd354921ed174c772a95de324581e2e29d5e9ca8) | accepted | 2 | Leader Rotation |
| 8 | btc_tolerant | 1 | [`0x176f4fdba5…`](https://explorer-studio.genlayer.com/tx/0x176f4fdba5e2a0d8eaef08a3e52b7bd9972af97f835c62c1f5bd7aae7699345d) | accepted | 1 | Accepted |
| 9 | triage: double charge | 2 | [`0xb7297549c7…`](https://explorer-studio.genlayer.com/tx/0xb7297549c7c93d0f0c4e294ca7f0b0bc0c46895ae3784956d6df04601245c797) | accepted | 1 | Accepted |
| 10 | triage: login loop | 2 | [`0x9f08359dca…`](https://explorer-studio.genlayer.com/tx/0x9f08359dca26a96be98c20a2f24ef473527c7b1689ab7ac9ea9f38e6f241eade) | accepted | 1 | Accepted |
| 11 | summary_exact: late parcel | 2 | [`0xd4ed0ee21a…`](https://explorer-studio.genlayer.com/tx/0xd4ed0ee21a4a242ad908043d8ca9daf6d09e569f6c405122c1044c785d548e01) | undetermined | 4 | Leader Rotation |
| 12 | summary_exact: plan change | 2 | [`0x3a741fdb8b…`](https://explorer-studio.genlayer.com/tx/0x3a741fdb8b47d87bdb2b82a9c41d2f5a5d3aae6c9fd14bf47a9d72ef589de5cf) | undetermined | 4 | Leader Rotation |
| 13 | summary_checked: late parcel | 2 | [`0xd691700598…`](https://explorer-studio.genlayer.com/tx/0xd69170059887032146503958a11bb2d59f52d6cd22a9f5744f299d611a9a2bdb) | accepted | 1 | Accepted |
| 14 | summary_checked: plan change | 2 | [`0xe07f320744…`](https://explorer-studio.genlayer.com/tx/0xe07f3207447716a27feb1914417924c6f13751d9372867976af61f072fe06446) | accepted | 1 | Accepted |
| 15 | btc_exact | 2 | [`0xa6b25bd49b…`](https://explorer-studio.genlayer.com/tx/0xa6b25bd49bdd1cd4b6740135ec471a8325e58f938ade233c16d6333c14728a0a) | accepted | 1 | Accepted |
| 16 | btc_tolerant | 2 | [`0xaeb4120e34…`](https://explorer-studio.genlayer.com/tx/0xaeb4120e34e4f94be22ad50255d8fa2a60464759c9c8affe00fa31b3d1d7d94d) | accepted | 1 | Accepted |
| 17 | triage: double charge | 3 | [`0x2daeeda3e9…`](https://explorer-studio.genlayer.com/tx/0x2daeeda3e9dd623d0887580e7ac424f8f7822cbead063d1b9ce0a21422371873) | accepted | 1 | Accepted |
| 18 | triage: login loop | 3 | [`0x6fe327a06f…`](https://explorer-studio.genlayer.com/tx/0x6fe327a06fa56b81fe2961cc308e7363c58c1bd341a14313fa3de367f02f8fc8) | accepted | 1 | Accepted |
| 19 | summary_exact: late parcel | 3 | [`0x638080d426…`](https://explorer-studio.genlayer.com/tx/0x638080d426b904b2c7de3734548444921d3b69defc7cbbead28f888dea0d52d3) | undetermined | 4 | Leader Rotation |
| 20 | summary_exact: plan change | 3 | [`0x2bbdf1d50d…`](https://explorer-studio.genlayer.com/tx/0x2bbdf1d50dfdace2edef96ee62ac05c5b67aa9b620599eddb775b0866388d6fc) | undetermined | 4 | Leader Rotation |
| 21 | summary_checked: late parcel | 3 | [`0xc19c583f6c…`](https://explorer-studio.genlayer.com/tx/0xc19c583f6c6f0fa4912e19808eaea151bbc0f4df1a0962d98f98dc1eeba2d5c0) | accepted | 1 | Accepted |
| 22 | summary_checked: plan change | 3 | [`0x22fd7db616…`](https://explorer-studio.genlayer.com/tx/0x22fd7db61623950f6eb0f19fde6184b11b28682a502c52e5d43e524d0e6076db) | accepted | 1 | Accepted |
| 23 | btc_exact | 3 | [`0x01e40262c1…`](https://explorer-studio.genlayer.com/tx/0x01e40262c1940560276386feb5c5b64c9d7a1f67a7b70e01bbcc31f65b9b536e) | accepted | 2 | Leader Rotation |
| 24 | btc_tolerant | 3 | [`0xb5b3cf6321…`](https://explorer-studio.genlayer.com/tx/0xb5b3cf63218a0b1466eb23946f67e5d6e6ee8f99b78c8bf8880e66e30bb3dcff) | accepted | 1 | Accepted |
| 25 | btc_exact | 4 | [`0x91098af4a9…`](https://explorer-studio.genlayer.com/tx/0x91098af4a9d42400be9cda257bf3b8ac3f29de61214e95a4e88df215b60253fe) | accepted | 1 | Accepted |
| 26 | btc_tolerant | 4 | [`0x305afb0cb7…`](https://explorer-studio.genlayer.com/tx/0x305afb0cb74877109cc971226697b1ae6b9a46698583fb2177abf615eaec450d) | accepted | 1 | Accepted |
| 27 | btc_exact | 5 | [`0xd26c771c1e…`](https://explorer-studio.genlayer.com/tx/0xd26c771c1e206f345609d6a0838de273d776091bb55c5c5102e43ff1cc67535a) | accepted | 1 | Accepted |
| 28 | btc_exact | 6 | [`0x88362521dd…`](https://explorer-studio.genlayer.com/tx/0x88362521ddc57b7a2b439a0a3055a41c958ec5c28a4fbf8a424775b99bae19c2) | accepted | 2 | Leader Rotation |

<details><summary>Full hashes</summary>

- deploy `0x9b0d0c71c0201c10d1228ea3ef0d48acb4efcabad032128f71ac0242fd9f0b1b`
- triage: double charge run 1 `0x14255bda2e019e7253cbf0a17a7a0274affc810b3b0d07bd60031cb088aa6be0`
- triage: login loop run 1 `0xc0566f974be7e07e5ee88382d1bbbb94a6a0ff1e59f46226e6e6e4c8e2a195f0`
- summary_exact: late parcel run 1 `0x6eb52bf59aad275883d0a87b9707f4fd0bd6b57c5c321fe63b95412d41b24fd6`
- summary_exact: plan change run 1 `0x8ec2cb1b3ee266c683d70dfcd81bb78795bd2557b995d0dfda62850ff02e24fa`
- summary_checked: late parcel run 1 `0xca079d49ffed77c56f9d62d200bd7cbe61fcabcd58cf04afbcb8d4ccb54bddae`
- summary_checked: plan change run 1 `0x5d6e1357eaa7d1277f278982545b351f415639afbd0fd83ab00861455ac334b1`
- btc_exact run 1 `0x007841e82ebac3ee3ef863fedd354921ed174c772a95de324581e2e29d5e9ca8`
- btc_tolerant run 1 `0x176f4fdba5e2a0d8eaef08a3e52b7bd9972af97f835c62c1f5bd7aae7699345d`
- triage: double charge run 2 `0xb7297549c7c93d0f0c4e294ca7f0b0bc0c46895ae3784956d6df04601245c797`
- triage: login loop run 2 `0x9f08359dca26a96be98c20a2f24ef473527c7b1689ab7ac9ea9f38e6f241eade`
- summary_exact: late parcel run 2 `0xd4ed0ee21a4a242ad908043d8ca9daf6d09e569f6c405122c1044c785d548e01`
- summary_exact: plan change run 2 `0x3a741fdb8b47d87bdb2b82a9c41d2f5a5d3aae6c9fd14bf47a9d72ef589de5cf`
- summary_checked: late parcel run 2 `0xd69170059887032146503958a11bb2d59f52d6cd22a9f5744f299d611a9a2bdb`
- summary_checked: plan change run 2 `0xe07f3207447716a27feb1914417924c6f13751d9372867976af61f072fe06446`
- btc_exact run 2 `0xa6b25bd49bdd1cd4b6740135ec471a8325e58f938ade233c16d6333c14728a0a`
- btc_tolerant run 2 `0xaeb4120e34e4f94be22ad50255d8fa2a60464759c9c8affe00fa31b3d1d7d94d`
- triage: double charge run 3 `0x2daeeda3e9dd623d0887580e7ac424f8f7822cbead063d1b9ce0a21422371873`
- triage: login loop run 3 `0x6fe327a06fa56b81fe2961cc308e7363c58c1bd341a14313fa3de367f02f8fc8`
- summary_exact: late parcel run 3 `0x638080d426b904b2c7de3734548444921d3b69defc7cbbead28f888dea0d52d3`
- summary_exact: plan change run 3 `0x2bbdf1d50dfdace2edef96ee62ac05c5b67aa9b620599eddb775b0866388d6fc`
- summary_checked: late parcel run 3 `0xc19c583f6c6f0fa4912e19808eaea151bbc0f4df1a0962d98f98dc1eeba2d5c0`
- summary_checked: plan change run 3 `0x22fd7db61623950f6eb0f19fde6184b11b28682a502c52e5d43e524d0e6076db`
- btc_exact run 3 `0x01e40262c1940560276386feb5c5b64c9d7a1f67a7b70e01bbcc31f65b9b536e`
- btc_tolerant run 3 `0xb5b3cf63218a0b1466eb23946f67e5d6e6ee8f99b78c8bf8880e66e30bb3dcff`
- btc_exact run 4 `0x91098af4a9d42400be9cda257bf3b8ac3f29de61214e95a4e88df215b60253fe`
- btc_tolerant run 4 `0x305afb0cb74877109cc971226697b1ae6b9a46698583fb2177abf615eaec450d`
- btc_exact run 5 `0xd26c771c1e206f345609d6a0838de273d776091bb55c5c5102e43ff1cc67535a`
- btc_exact run 6 `0x88362521ddc57b7a2b439a0a3055a41c958ec5c28a4fbf8a424775b99bae19c2`

</details>

## headline-mood

Spec [`examples/headline_mood.spec.json`](../examples/headline_mood.spec.json), source [`examples/headline_mood.py`](../examples/headline_mood.py) (SHA-256 of the source file `e83cdec4446720ae…`; the deployed source is the harness preflight generated around it, SHA-256 `0a83ee79c8e3d3dd…`). Sent 2026-12-04T04:37:45Z to 2026-12-04T04:41:26Z UTC with `preflight.py run`. Full report: [live/headline-mood/REPORT.md](live/headline-mood/REPORT.md).

Deployment: contract [`0x6870C40bB2E7AB94e04b1494456d5efeD9c6281a`](https://explorer-studio.genlayer.com/address/0x6870C40bB2E7AB94e04b1494456d5efeD9c6281a), transaction [`0xfab7b7a7d3…`](https://explorer-studio.genlayer.com/tx/0xfab7b7a7d3278d84e1ba64c9e51ff28f7f4214904492542f9623c0063d5d52b1).

| Input | Verdict | Agreed in round 1 | Accepted | Mean rounds |
|---|---|---|---|---|
| mood: record harvest | UNRELIABLE | 1/4 | 3/4 | 2.25 |
| mood: mixed earnings | UNRELIABLE | 1/4 | 3/4 | 2.50 |

| # | Input | Run | Transaction | Outcome | Rounds | Round 1 |
|---|---|---|---|---|---|---|
| 1 | mood: record harvest | 1 | [`0x332c011ad9…`](https://explorer-studio.genlayer.com/tx/0x332c011ad919b0098204c325d132974329ae55afb57afb8fc543d0cc067edc94) | accepted | 1 | Accepted |
| 2 | mood: mixed earnings | 1 | [`0xe835517b94…`](https://explorer-studio.genlayer.com/tx/0xe835517b943e04a4a0fbdb9be4aa28e8383635dc02aa9d17ddc682ac3f97fc08) | undetermined | 4 | Leader Rotation |
| 3 | mood: record harvest | 2 | [`0x7dff92eac2…`](https://explorer-studio.genlayer.com/tx/0x7dff92eac2fe2c89cb277b33282eeec61ab0a7c6da238f165af24cdbecf22df5) | undetermined | 4 | Leader Rotation |
| 4 | mood: mixed earnings | 2 | [`0x45a8117892…`](https://explorer-studio.genlayer.com/tx/0x45a8117892e713e602dd9328149a8961b46aabd6dced2087e1f21b5a998e2b43) | accepted | 3 | Leader Rotation |
| 5 | mood: record harvest | 3 | [`0x4804aa2912…`](https://explorer-studio.genlayer.com/tx/0x4804aa29123c1ed96c2ae1bfff7a7dec4db7846cb657f4a3b0533fa8a789ff95) | accepted | 2 | Leader Rotation |
| 6 | mood: mixed earnings | 3 | [`0x2963079d60…`](https://explorer-studio.genlayer.com/tx/0x2963079d60fab47193fce2b280c0140665a635727c7f4f1bbcfecce7c0dec569) | accepted | 2 | Leader Rotation |
| 7 | mood: record harvest | 4 | [`0xc933530928…`](https://explorer-studio.genlayer.com/tx/0xc93353092807edf23be8a722da95ce4c09e8ebb7fe96f33f64a9496dbca95a67) | accepted | 2 | Leader Rotation |
| 8 | mood: mixed earnings | 4 | [`0x0be706185e…`](https://explorer-studio.genlayer.com/tx/0x0be706185e49b98a0453481ffcaf9744ff74bfbac8ca0e3bd4cc0730abed6d4a) | accepted | 1 | Accepted |

<details><summary>Full hashes</summary>

- deploy `0xfab7b7a7d3278d84e1ba64c9e51ff28f7f4214904492542f9623c0063d5d52b1`
- mood: record harvest run 1 `0x332c011ad919b0098204c325d132974329ae55afb57afb8fc543d0cc067edc94`
- mood: mixed earnings run 1 `0xe835517b943e04a4a0fbdb9be4aa28e8383635dc02aa9d17ddc682ac3f97fc08`
- mood: record harvest run 2 `0x7dff92eac2fe2c89cb277b33282eeec61ab0a7c6da238f165af24cdbecf22df5`
- mood: mixed earnings run 2 `0x45a8117892e713e602dd9328149a8961b46aabd6dced2087e1f21b5a998e2b43`
- mood: record harvest run 3 `0x4804aa29123c1ed96c2ae1bfff7a7dec4db7846cb657f4a3b0533fa8a789ff95`
- mood: mixed earnings run 3 `0x2963079d60fab47193fce2b280c0140665a635727c7f4f1bbcfecce7c0dec569`
- mood: record harvest run 4 `0xc93353092807edf23be8a722da95ce4c09e8ebb7fe96f33f64a9496dbca95a67`
- mood: mixed earnings run 4 `0x0be706185e49b98a0453481ffcaf9744ff74bfbac8ca0e3bd4cc0730abed6d4a`

</details>

## headline-mood-canonical

Spec [`examples/headline_mood_canonical.spec.json`](../examples/headline_mood_canonical.spec.json), source [`examples/headline_mood.py`](../examples/headline_mood.py) (SHA-256 of the source file `e83cdec4446720ae…`; the deployed source is the harness preflight generated around it, SHA-256 `486479d6fc6eb4a3…`). Sent 2026-12-04T04:44:01Z to 2026-12-04T04:47:57Z UTC with `preflight.py run`. Full report: [live/headline-mood-canonical/REPORT.md](live/headline-mood-canonical/REPORT.md).

Deployment: contract [`0x3Ee5fd0e5d431007484C709d2AEE7276014919aF`](https://explorer-studio.genlayer.com/address/0x3Ee5fd0e5d431007484C709d2AEE7276014919aF), transaction [`0xae2bdacef0…`](https://explorer-studio.genlayer.com/tx/0xae2bdacef01bcd317b9c2b1e47394b8c80a64ee785f0e73d62252ba52f45e534).

| Input | Verdict | Agreed in round 1 | Accepted | Mean rounds |
|---|---|---|---|---|
| mood: record harvest | PASSES | 4/4 | 4/4 | 1.00 |
| mood: mixed earnings | ROTATES | 1/4 | 4/4 | 2.00 |

| # | Input | Run | Transaction | Outcome | Rounds | Round 1 |
|---|---|---|---|---|---|---|
| 1 | mood: record harvest | 1 | [`0xd97df6c69e…`](https://explorer-studio.genlayer.com/tx/0xd97df6c69e3d699b4cd7e893c34b6620783ef78833ac5cca05a40ed5f481e96d) | accepted | 1 | Accepted |
| 2 | mood: mixed earnings | 1 | [`0xf59e1ff100…`](https://explorer-studio.genlayer.com/tx/0xf59e1ff100e469c73788e4f034f8c3984be2c27ac26d7b93b90a2007f1620054) | accepted | 1 | Accepted |
| 3 | mood: record harvest | 2 | [`0x61c8fc5a3b…`](https://explorer-studio.genlayer.com/tx/0x61c8fc5a3b4cdc65cfa5c6c1fa3d66a521fc6ccdcce2345b0a22eb3cf6e65f79) | accepted | 1 | Accepted |
| 4 | mood: mixed earnings | 2 | [`0x64da0b96d7…`](https://explorer-studio.genlayer.com/tx/0x64da0b96d745787f16d9a679b6cdee7673427a757eba9a795972871b1a6720d4) | accepted | 3 | Leader Rotation |
| 5 | mood: record harvest | 3 | [`0x683699b034…`](https://explorer-studio.genlayer.com/tx/0x683699b03466bb62ec53073a090358ec2996bc306eedc57f3d0b034e5d9a639e) | accepted | 1 | Accepted |
| 6 | mood: record harvest | 4 | [`0x4ed49033ba…`](https://explorer-studio.genlayer.com/tx/0x4ed49033ba456108e0a09286d2f951f2f6da539dab7fe38cd73872defcf5b8dd) | accepted | 1 | Accepted |
| 7 | mood: mixed earnings | 3 | [`0x3440bb0e2e…`](https://explorer-studio.genlayer.com/tx/0x3440bb0e2e39b10ac92807643d4a754fc2858e53b0d89615fcc23054b01aa7e7) | accepted | 2 | Leader Rotation |
| 8 | mood: mixed earnings | 4 | [`0x32d0f90a38…`](https://explorer-studio.genlayer.com/tx/0x32d0f90a38048f4b99c369f857c7af0f7c58b9b3cf31205c265c866c514c77a9) | accepted | 2 | Leader Rotation |

<details><summary>Full hashes</summary>

- deploy `0xae2bdacef01bcd317b9c2b1e47394b8c80a64ee785f0e73d62252ba52f45e534`
- mood: record harvest run 1 `0xd97df6c69e3d699b4cd7e893c34b6620783ef78833ac5cca05a40ed5f481e96d`
- mood: mixed earnings run 1 `0xf59e1ff100e469c73788e4f034f8c3984be2c27ac26d7b93b90a2007f1620054`
- mood: record harvest run 2 `0x61c8fc5a3b4cdc65cfa5c6c1fa3d66a521fc6ccdcce2345b0a22eb3cf6e65f79`
- mood: mixed earnings run 2 `0x64da0b96d745787f16d9a679b6cdee7673427a757eba9a795972871b1a6720d4`
- mood: record harvest run 3 `0x683699b03466bb62ec53073a090358ec2996bc306eedc57f3d0b034e5d9a639e`
- mood: record harvest run 4 `0x4ed49033ba456108e0a09286d2f951f2f6da539dab7fe38cd73872defcf5b8dd`
- mood: mixed earnings run 3 `0x3440bb0e2e39b10ac92807643d4a754fc2858e53b0d89615fcc23054b01aa7e7`
- mood: mixed earnings run 4 `0x32d0f90a38048f4b99c369f857c7af0f7c58b9b3cf31205c265c866c514c77a9`

</details>

## quickstart

Spec [`examples/support_desk.spec.json`](../examples/support_desk.spec.json), source [`examples/support_desk.py`](../examples/support_desk.py) (SHA-256 of the source file `0650e56b9e357b28…`; the deployed source is this file). Sent 2026-12-04T04:50:53Z to 2026-12-04T04:50:53Z UTC with `preflight.py run`. Full report: [live/quickstart/REPORT.md](live/quickstart/REPORT.md).

Deployment: contract [`0xfBCFd07a8613a14555293e278B887dC9852a40BB`](https://explorer-studio.genlayer.com/address/0xfBCFd07a8613a14555293e278B887dC9852a40BB), transaction [`0x6a05ed027a…`](https://explorer-studio.genlayer.com/tx/0x6a05ed027a63b9b2ece3df02b947206f919e964078e91e6c9f7c4454464c58d2).

| Input | Verdict | Agreed in round 1 | Accepted | Mean rounds |
|---|---|---|---|---|
| triage: double charge | PASSES | 1/1 | 1/1 | 1.00 |

| # | Input | Run | Transaction | Outcome | Rounds | Round 1 |
|---|---|---|---|---|---|---|
| 1 | triage: double charge | 1 | [`0x1258d01e95…`](https://explorer-studio.genlayer.com/tx/0x1258d01e95176650e64b7d614f19d402b1989d518b56b2c2b4eee0dc0395ea50) | accepted | 1 | Accepted |

<details><summary>Full hashes</summary>

- deploy `0x6a05ed027a63b9b2ece3df02b947206f919e964078e91e6c9f7c4454464c58d2`
- triage: double charge run 1 `0x1258d01e95176650e64b7d614f19d402b1989d518b56b2c2b4eee0dc0395ea50`

</details>

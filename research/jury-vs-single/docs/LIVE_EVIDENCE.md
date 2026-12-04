# Live evidence: every transaction sent for jury-vs-single

Network: GenLayer **studionet** (`https://studio.genlayer.com/api`), 4 December 2026 (UTC). Every hash below can be fetched with `gen_getTransactionByHash` / genlayer-py `get_transaction`; the trimmed copies this study analysed are in [`../data/tx/`](../data/tx/). Senders are throw-away accounts (roles `juryvs-0` to `juryvs-5`); no key is in this repository.

Columns: *arm* `jury` = normal consensus, `solo` = `leader_only=True` (one model, no validators); *first* = round-0 leader's answer; *final* = accepted answer; ✓/✗ against the gold label.

## Deployments (JuryJudge, one per lane)

| Lane | Contract | Deploy tx | Result | Source SHA-256 |
|---|---|---|---|---|
| juryvs-0 | `0x15293ceBD7b7F1DA395dfD3217f08C1d506dF147` | `0x6502558efa06682ad7ffe0ac04a395608a3c9cbda8f52de31297f2e2c370f7da` | MAJORITY_AGREE | `903d7687254b22a2…` |
| juryvs-1 | `0x1e2313c5F3029Efaffbe2698cFECEcF652BC34Ba` | `0xb3247febabcfd83de6de7934d8800148243240cc98dd84349f43cfbdccff3ab8` | MAJORITY_AGREE | `903d7687254b22a2…` |
| juryvs-2 | `0x6239759dC15bD1e04212103A5faF55190e920Ca1` | `0x7d63aac95144104d668b9d979e78fb742278a65e78d63be8904ddf056626ca3a` | MAJORITY_AGREE | `903d7687254b22a2…` |
| juryvs-3 | `0x5b579C2ea3A3145dC82808A130aCBD7FaEf0f1b4` | `0xb61a726856af12a5ebe068e64dd8e320f6ae913c55e73e38483b8e60b2a8fd46` | MAJORITY_AGREE | `903d7687254b22a2…` |
| juryvs-4 | `0xA7eCCfe4738213FBad125Ef30eCA291dd84742Bc` | `0xf1963c3ead38defbbdf4e1f1ce15699b06325f3e85ce758a704dc866646a09f9` | MAJORITY_AGREE | `903d7687254b22a2…` |
| juryvs-5 | `0x74645b88f084455343241941794ef4B085639b81` | `0x8eb7dbeb7be794b6eeb5a6be6148ca4a8dfe5ec64ea53cf76ff328b14eee50cc` | MAJORITY_AGREE | `903d7687254b22a2…` |

## Benchmark and pilot transactions

| # | Arm | Item | Type | Gold | First | Final | Rounds | Outcome | Tx |
|---|---|---|---|---|---|---|---|---|---|
| 1 | jury (pilot) | rule-b08be018 | rule | yes | yes ✓ | no ✗ | 2 | accepted | `0x3f16f4ef6038109c144c8b28f1d012a5e95f2af7ce264b0eb92ced9a62fb05d1` |
| 2 | solo (pilot) | rule-b08be018 | rule | yes | no ✗ | no ✗ | 1 | accepted | `0x5724b724d8e410e29aafd63af9ec88d66ca88414adbdc115f45cb40fd5dd48bd` |
| 3 | solo | clause-5d6c8739 | clause | no | no ✓ | no ✓ | 1 | accepted | `0xb401bff99b848e191c5eb6075df9311fd67aff7f41f9baf1e3e7b5a347629705` |
| 4 | jury | nli-eb9186dd | nli | no | no ✓ | no ✓ | 1 | accepted | `0x73268167f3f3f54eaae6a34a0f5b019a1976f0b3822b18ebf2aa31f0390c6de7` |
| 5 | jury | clause-773488d2 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x6e7108b0e776c9e74b7b0cd959b953084cdbf52ee87d2cbbb3b6fa3edd612dfb` |
| 6 | jury | merger-44bd0049 | merger | yes | no ✗ | no ✗ | 1 | accepted | `0x60917d289bc7317559e03fa741033ff81d77fee443b942e094a539288ca5af6b` |
| 7 | solo | clause-ea43c789 | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0xaf4f2115b418eef8671f62722ca92621012780bc1fc25d3299a037af6f418c9e` |
| 8 | solo | rule-ee3a52db | rule | no | no ✓ | no ✓ | 1 | accepted | `0x47bd719d0ccbee85449c7d1d142551a706f2f17ccdea2b0f3a6c533b36a42113` |
| 9 | jury | nli-48043d86 | nli | no | no ✓ | no ✓ | 1 | accepted | `0x9d1df9b8f2f278a993b3ff2c91616a340cd616e32378f378b62253d177343d7f` |
| 10 | solo | nli-fe22467f | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x3acbc5d9ba207e761dbb832a7601fa5b21f6f71b61b06610b3b946c7ef34bf36` |
| 11 | jury | nli-ae2b1796 | nli | yes | no ✗ | no ✗ | 1 | accepted | `0x4848aebeb00e92868703bd099a71725859cf587fc95b0992bee3e4ac6a15816d` |
| 12 | jury | rule-85656028 | rule | no | no ✓ | no ✓ | 1 | accepted | `0x13c9d1ecf8d5e9efe2b5a28fbdc08cfac5833b4770a44dc3361574fce03ce764` |
| 13 | jury | rule-58a297dd | rule | no | no ✓ | no ✓ | 1 | accepted | `0xe8435d8ac8157ced7dd1be6a8c84b15da833e313cbe07cf2870bd4c1b1f88082` |
| 14 | jury | clause-8b3c7409 | clause | yes | no ✗ | no ✗ | 1 | accepted | `0xa3c7c6eb6f85627ad96dc43579ec548c5055bf8d0055567aff6c16808f0eb3cf` |
| 15 | jury | rule-ba8d1696 | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0x6ae14f0e9497caf2e63c8bede4eab456fe17c29cbb81e928f8e6b904735020bc` |
| 16 | jury | merger-b71e6575 | merger | no | no ✓ | no ✓ | 1 | accepted | `0x7603cabc01327be52023dfa99f02e83f3a054e461a1bc67ea155c3745c6e8683` |
| 17 | jury | clause-02315d99 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x30df8025bf8c159f66aa9e946ac78d106e4222343a86dcb4a30ae419147d0182` |
| 18 | solo | clause-a3874827 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x01d708e584ea26c874242f8399296100ed4e5c4d1e501a7f41b5150287eb2c12` |
| 19 | jury | rule-8e829cf0 | rule | no | no ✓ | no ✓ | 1 | accepted | `0xc373a1aa34bc4859181effee49a1993389c3cf8768238b834ebf26fb9d1d8706` |
| 20 | jury | nli-87e51ec2 | nli | no | no ✓ | no ✓ | 1 | accepted | `0x6d4f8597b8cbf4b0bb46ac608dd4426888732392adfe12dca1f9a03d649cc13e` |
| 21 | solo | nli-d13ba303 | nli | no | no ✓ | no ✓ | 1 | accepted | `0xda48574ba678f884c0914b97516d2483b36e56506854d67241eba1a94b633a61` |
| 22 | solo | merger-f2c43ecc | merger | yes | no ✗ | no ✗ | 1 | accepted | `0x1ff96c85642bbddf0b2af06bd0fa61c4a8309fb5ce31a7640f84307ab7187a87` |
| 23 | solo | rule-ea701581 | rule | no | no ✓ | no ✓ | 1 | accepted | `0x19adbbb3f88b5b6f29b7d58a490c46a656df9a815488b6109abf051bb7858862` |
| 24 | jury | merger-69951cce | merger | no | no ✓ | no ✓ | 1 | accepted | `0x1cdf1adff7e6001260654d6e32b2358ac405b26d1252e39431760eb9f2da4503` |
| 25 | solo | merger-123c083a | merger | no | no ✓ | no ✓ | 1 | accepted | `0xd67fbc8f4573246985cd82e9329bd79a862031db2efb997a3be052befd35d705` |
| 26 | solo | merger-2df4e4d8 | merger | yes | yes ✓ | yes ✓ | 1 | accepted | `0xbad0f13804469b236a14575a89ca8ad9199983be827c92b2ecde38c15d29234d` |
| 27 | jury | merger-5a797be0 | merger | no | no ✓ | no ✓ | 1 | accepted | `0xdc226a521199f23b594eb5faa03f013c81277d71cbcd6210c567aadcef2421d9` |
| 28 | jury | nli-659280e4 | nli | no | yes ✗ | yes ✗ | 1 | accepted | `0x395af223e9177c90104eb74d31848821672dda6ef6d899879fd047ce7bb60085` |
| 29 | jury | merger-0886f6f6 | merger | yes | no ✗ | no ✗ | 1 | accepted | `0x1c30f78abe6911ed8b603ded923ba912c21cd5a972c1e40182d6d585cca04fb4` |
| 30 | jury | merger-9d31d673 | merger | no | no ✓ | no ✓ | 1 | accepted | `0x4367731781df430fa624bb3543ee60c2c763a439f4f3f45a2f7aea9dda8f0c32` |
| 31 | jury | nli-163a9572 | nli | no | no ✓ | no ✓ | 1 | accepted | `0x269c13391a569c19123e2fde0235d6ed25ba4973044d8cc36a2292b41b6e5b5f` |
| 32 | jury | nli-f3e7ba17 | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x3fe1403a1bd0cefc790f9855df40074d177635efa1a1c710647453e1662af881` |
| 33 | solo | clause-773488d2 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x51d19defcfa846216f72e86ea08a50eda257185b3bdd10c36d15ee32e436be6a` |
| 34 | solo | rule-85656028 | rule | no | no ✓ | no ✓ | 1 | accepted | `0x67bddb3405689dcd2c440a1ee7373d275f1c7d4f99cce9ee05ba7b1f8c877b89` |
| 35 | jury | rule-e1889fc8 | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0x4a763ef22264f365b8252e4c9239ca77e10c891a6a4c17fed38a29d9d67b6487` |
| 36 | jury | nli-ff34d37b | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x4f491911599bb5c8f27d2fcd9aff8aa2328ffc3fef70fdd2633ef339a576c079` |
| 37 | jury | clause-b0a6d427 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x69abebf1a8c0ee794e3de1274eb98479312c4fb73f3dd7360e10cf00954c208b` |
| 38 | solo | nli-dfa91613 | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x1f7b2c105de6cc8d503d772740bdd7f52981aa990194ce6749da5b6c25079e03` |
| 39 | jury | nli-d13ba303 | nli | no | no ✓ | no ✓ | 1 | accepted | `0x9d9ddbdce74a8182076ce5993888e29ff0bbe5fa8ea379c19574aa4de8c9521c` |
| 40 | solo (superseded: input check failed) | clause-1e4cc54a | clause | yes |  |  | 1 | accepted | `0xb1072f6a5b8bf53c2ff09a305523c7938b4a182d17c89b73f2bcb2afcbf47fe8` |
| 41 | jury | rule-a9864079 | rule | no | no ✓ | no ✓ | 1 | accepted | `0x282326589a8738a73ecf06dc98107bffaba6752a432e40b439fc445b52e4a7d2` |
| 42 | jury | nli-c6ac35e6 | nli | yes | no ✗ | yes ✓ | 2 | accepted | `0x42e82c9f663eca7bab0ab481f533064368e5d262f991727b6bbd5d48e2bea7fc` |
| 43 | jury | merger-82fe12f6 | merger | no | no ✓ | no ✓ | 1 | accepted | `0xd8352154649dff5d6f338ea6e346886e840907ffb843c8ed8abd29f28212ae6f` |
| 44 | solo | nli-b680eea6 | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x44f6124e5ebc5686d8806405cbba6cdfdfa0b61c7e858301e6ee907310eb9c44` |
| 45 | jury (superseded: input check failed) | clause-f8d7f19b | clause | no |  |  | 1 | accepted | `0x4c8aca40d43db327a6da9775aa759c2a303b8400f345a8b066bf88b2300e2724` |
| 46 | jury | clause-f5118f4b | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x6a9123a69d8892e91307e8d728d784450b7b08a896090302fb620123846c13af` |
| 47 | jury (superseded: input check failed) | clause-1e4cc54a | clause | yes |  |  | 1 | accepted | `0x4be7cb6f52f6ebc785024d0cdf298bbdce230e02838fa439a76757e3dccd3c34` |
| 48 | jury | merger-2ea9cb67 | merger | yes | no ✗ | no ✗ | 1 | accepted | `0xa8e624d02228085afdf9900af9caf1081ee1f679bfd9114d03453ea55f678082` |
| 49 | solo | rule-f9d67697 | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0xa6b1cee863c6e17089993f8013834e5378d2167411320eb430c2e32f82041708` |
| 50 | solo | clause-344f4e03 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x029d97254edc521249772898c066f57f1f26835fd05b6eeff26ad474445cde10` |
| 51 | jury | merger-02754b9d | merger | yes | yes ✓ | yes ✓ | 1 | accepted | `0xe429c2fce2e88f185ce5565481fa707564f6b23c21d2ebbbdc03caa469a1e20d` |
| 52 | solo | nli-475029d7 | nli | yes | no ✗ | no ✗ | 1 | accepted | `0xc498335311d8fefa5e250e9811a32e68b4de463fb5963f4c5bb45666f9921e9d` |
| 53 | jury | rule-44fc3b35 | rule | no | no ✓ | no ✓ | 1 | accepted | `0xd4e3c7c2ed995c0136cc5560405e4f7a078ff842e71feae279c8006c6513672b` |
| 54 | solo | merger-82fe12f6 | merger | no | no ✓ | no ✓ | 1 | accepted | `0x7b28d3d6f816ff613954ff4e951b3b541ebf23b0e8867721d7a823964c35f730` |
| 55 | jury | clause-44727581 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x9a3bb4b5022730f4e9f07c0dcf2fcd2cf83ee43b163bc4e0ff5becb895984886` |
| 56 | jury | nli-a1e05a24 | nli | no | no ✓ | no ✓ | 1 | accepted | `0x33cf2cb85800e17cab39788530516a8444648d59aa646c2b1a299325eeec300b` |
| 57 | jury | nli-475029d7 | nli | yes | no ✗ | no ✗ | 1 | accepted | `0x5f1f4879748bf815c476eed7760a3a6ee5829bad1fc2a5c66bdffb01a12a1368` |
| 58 | jury | merger-a82a9086 | merger | no | no ✓ | no ✓ | 1 | accepted | `0xc4048e0acfdedac79225c779a2e97cc694e24072bdba779428b61663e20dec6c` |
| 59 | jury | clause-5d6c8739 | clause | no | no ✓ | no ✓ | 1 | accepted | `0xf27be0ab128d8926f420f33cabd003e3383d71e05494f3b35d759db0d9be17cd` |
| 60 | jury | merger-acc9c19c | merger | yes | yes ✓ | yes ✓ | 1 | accepted | `0xf60ae0d4805437631b51f7de0b0000b457e96a5b9eb79b2a29ae0983c67e79d0` |
| 61 | jury | merger-f2c43ecc | merger | yes | yes ✓ | no ✗ | 2 | accepted | `0x4c80820ee5442cc422e071cc1ef1ad2142185f2eb072483cdb81d87c7fd6c8ee` |
| 62 | jury | clause-a3874827 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x3a6d3fb30ea4c209e448ec71ceecb25428bec537f386da39447feaf91ac47751` |
| 63 | jury | rule-688342fc | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0x02162111fb01c47ed336b78daae241dc80ac1f3267ab72e0f68ca30dc6dc4c66` |
| 64 | jury | merger-123c083a | merger | no | no ✓ | no ✓ | 1 | accepted | `0x2c01ffc7275f5d25f5e9951a7f2113ea893859c42ebda11b1dea1ed973ee4abe` |
| 65 | jury | clause-5e930c1f | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x5f9f51a0f0810a47ec09075ddf2198d9eabd2f7356e4382eeb79b573c1e2ee60` |
| 66 | jury | merger-2df4e4d8 | merger | yes | yes ✓ | yes ✓ | 1 | accepted | `0x1c644fe2d59e2c2bc22839e713ffe56bcfbbe96e5621e903ab5a88950db9d2d4` |
| 67 | jury | nli-ca2c4f52 | nli | no | no ✓ | no ✓ | 1 | accepted | `0xc521d0afa5f1759244106d0efc138be09c788708eca839b22dbc166fb750b546` |
| 68 | jury | merger-76ed4e70 | merger | yes | yes ✓ | yes ✓ | 1 | accepted | `0xc33f8e380116f7b7df1ccb8a9ee745d1be9288f24f183c6726ea32d2b9ea76bb` |
| 69 | jury | rule-fc0e1fe8 | rule | no | no ✓ | no ✓ | 1 | accepted | `0xd16297461cbf9dcbc2c339426a86a9f6dcc1cac53b5a596b3c0cf73852518e0a` |
| 70 | jury | clause-de815f06 | clause | yes | no ✗ | no ✗ | 1 | accepted | `0x567c5e9181bf96fa197da9717e3b07f39ccbcac41f73541d57bed41da9a9f359` |
| 71 | jury | rule-5bed1ba9 | rule | no | no ✓ | no ✓ | 1 | accepted | `0x0e0c6387e1d1e156b18c0d3e44def56af8241b73c732717cadc88a12df6fe1d7` |
| 72 | jury | nli-db050c05 | nli | no | no ✓ | no ✓ | 1 | accepted | `0x9a8bd830de2ddffb90e27f81f870258f28457b42e6536d821328e00153539a65` |
| 73 | jury | nli-22eaaf1a | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x24cd64b93997cb3508d44cb022729c76adedbc0afc753317e56adf9a592a55ee` |
| 74 | solo | rule-fc0e1fe8 | rule | no | no ✓ | no ✓ | 1 | accepted | `0x0d9988b9315c4b2f2dbac3a6efa8142ce3bb9017c7baf6e687f63a467ed313d1` |
| 75 | jury | merger-c06472c4 | merger | no | no ✓ | no ✓ | 1 | accepted | `0x4b24e14560b3eeef6abda6e1e0a553915688cce4d242fdfd3d42427eff0b0cc1` |
| 76 | solo | merger-9d31d673 | merger | no | no ✓ | no ✓ | 1 | accepted | `0x63f8f7188734f612813c2ed975ae032cfff32b636c1db7329e2159f461846339` |
| 77 | jury | clause-0c84f16e | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x19baca300eeca973009d9ad52aa07fb41148777595665b6f683a4d7465283c95` |
| 78 | jury | clause-ea43c789 | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x2bd84c819133aa784270638eaffb2d2957df920936cd70022aee33a3a9b5afa6` |
| 79 | jury | rule-f9d67697 | rule | yes | no ✗ | yes ✓ | 2 | accepted | `0x64edc3947a71748220324d0a5ad02a498e2faa1e2f0be537b402498aaabb27b1` |
| 80 | jury | nli-fe22467f | nli | yes | no ✗ | no ✗ | 1 | accepted | `0x046fa740f59f6336f78b7b41f188fef0661eae8deda4f50bbb408ac2f69bd93e` |
| 81 | jury | rule-ea701581 | rule | no | no ✓ | no ✓ | 1 | accepted | `0xeef748dba0c6d06ea375373a60b43b8dca6ac5a47ceb17f5bce105ddd82158c0` |
| 82 | solo | rule-4a843748 | rule | no | no ✓ | no ✓ | 1 | accepted | `0xb7f991fb0618c13115e5e2fe60fa738519fb42ee892a54c319c56f618c60a0c3` |
| 83 | jury | rule-8f9bed6a | rule | yes | no ✗ | no ✗ | 1 | accepted | `0xf8a86388778d19aaabaaa7b5d61cf89981313539d3cbe8cf47376f8dab66f28c` |
| 84 | jury | nli-f238fe21 | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x55d7610ff7d7bb59ddcbe05b1b2722fe4796bc06c709a4b61c21048c8865e65a` |
| 85 | solo | merger-e4e8c181 | merger | no | no ✓ | no ✓ | 1 | accepted | `0xba83e3b24c7a4ce25d4f5eb054101e965f693d0704518d16c88600b39fd3a8f2` |
| 86 | jury | merger-e4e8c181 | merger | no | no ✓ | no ✓ | 1 | accepted | `0x4d2680ff0d3c677e971fd0694e30d0b01a9d48622713ed9c9eebcfb63e739967` |
| 87 | jury | merger-6f4c035f | merger | no | no ✓ | no ✓ | 1 | accepted | `0x26b422adcc537b8900fc71d48eae005ec436433a82e2284e9036d4681a5a6af1` |
| 88 | jury | merger-008c9643 | merger | no | no ✓ | no ✓ | 1 | accepted | `0xf5fed77c3c70845545e7115365002789bff1388ed1696a76db866d8fccaa723d` |
| 89 | jury | clause-344f4e03 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x1df5a040352792f89aa315945588b7fd4dfbc8ff5736d18836996ec521babee2` |
| 90 | solo | rule-b08be018 | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0x36ac82a48e7e4644eedb0a495bf84f6286a58317851c6fd78b0f65865f461ccc` |
| 91 | jury | rule-a9070b4e | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0xa473f37bf8c7af1a098bd7e767f2882fb20ac6409fa9786a0fe1d0efe493e21e` |
| 92 | jury | clause-3edc4a42 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x93ce3f95042550134dffa2d4dd5c88685ccd0f73be6526f5ee3a06806ee43192` |
| 93 | jury | clause-1b1d55b7 | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0xd6e0776ed06b4b879d9c9661f8fdab6762505930240adb45320b036470c43909` |
| 94 | solo | clause-5a1d2f3d | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x6551ef25f0c0f3311167f27ad913f59b4bb1042434234d063af76f6b2758e7bb` |
| 95 | jury | nli-d7799b26 | nli | no | no ✓ | no ✓ | 1 | accepted | `0x039280e5b148418c07ea6aee42837b35691f14392baf797a3f5a061239333630` |
| 96 | solo | nli-a1e05a24 | nli | no | no ✓ | no ✓ | 1 | accepted | `0x15a80497ef84a47c229a2de72c1851131b356a03a01c1b87e0f897ac5672fef4` |
| 97 | jury | merger-9318c97a | merger | yes | yes ✓ | yes ✓ | 1 | accepted | `0x0c7c9c4ab5810f281e6930f6c4602a215c4e8249fc143b7e08505f4b729984e2` |
| 98 | jury | nli-b680eea6 | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x931c010712c364a273359c199c2a4cd8c00355beb7cf73971c0a979a468299cf` |
| 99 | jury | rule-324cb603 | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0x3bdcd3c085e910bab4fb5a90565200a04cb962005240fa0f08944d38028a2e64` |
| 100 | jury | clause-5a1d2f3d | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x979c7d4299864db50152a8bfac0118b95b149b917a39e0c0a2e3b39a13932fab` |
| 101 | jury | rule-3626e3fd | rule | no | no ✓ | no ✓ | 1 | accepted | `0xa156ab509373ff49ac44757ba5c2595b0e36fd248919724f669aad519f1d2cfb` |
| 102 | solo | nli-2d181f48 | nli | yes | no ✗ | no ✗ | 1 | accepted | `0x6f28acdcc5bc7e82643d14c6bdc305ce573df2d6996d048b93c5d305f741dfac` |
| 103 | jury | rule-b08be018 | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0xbc5452a9b9211f3c499af8836a805cf9d140270d84d8c194c157bacc7cc32b33` |
| 104 | jury | rule-9e189aae | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0xa94a50b784c9da069537820b6967a3b9b336e5363d2c53c24b6c1ff2aa65a00d` |
| 105 | solo (superseded: input check failed) | clause-f8d7f19b | clause | no |  |  | 1 | accepted | `0xc1514822f9fe302d791c8c946be714a8cf7c1984f128a5e550ba282c23a57814` |
| 106 | jury | rule-4a843748 | rule | no | no ✓ | no ✓ | 1 | accepted | `0xf3984b4d91cc78bf243117dc31abc26b5edec68621a99e1071d4719469cdb4cc` |
| 107 | jury | merger-2d97534b | merger | yes | yes ✓ | yes ✓ | 1 | accepted | `0x673e25219c1911c98e1177b081e56540f4df5b705185565f4a64f1bd4a02b650` |
| 108 | jury | clause-d66b78aa | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x04a2efc94ab110abf6735c8741b7a2cbb398307a0094fef9064b57273382c5dd` |
| 109 | jury | clause-a6c8e6a9 | clause | no | no ✓ | no ✓ | 1 | accepted | `0xf55c45a1465a6e1659eb624f70536437859e2acf3dc3d76a93f7e0e550031888` |
| 110 | jury | nli-dfa91613 | nli | yes | yes ✓ | yes ✓ | 1 | accepted | `0x436603d5b041692df4ea0669fcf91f1a88ce21a6606ba0151aeec19a48a394fe` |
| 111 | jury | clause-1d4d34a7 | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x12cd3044ccf3044cbf2a8022598450b8c60bf4fea09cf81dee79bf4d633d54ea` |
| 112 | jury | rule-27e012a7 | rule | yes | no ✗ | no ✗ | 1 | accepted | `0x29bb5e4f4243b8298dd70446116765541a0f8f5046c2c1c8ce4cf24d9b2bef1b` |
| 113 | jury | rule-d9215366 | rule | yes | yes ✓ | yes ✓ | 1 | accepted | `0x069e0b5dd4e062810d6c638d3c1df2e7b5b93c9a4a789f7625a212506ede3d96` |
| 114 | jury | nli-2d181f48 | nli | yes | yes ✓ | yes ✓ | 2 | accepted | `0x44467090b46afee2fc7f9df95f1c3fb3cb65f8fd3d907df576f998086d4cc2fa` |
| 115 | solo | merger-0886f6f6 | merger | yes | no ✗ | no ✗ | 1 | accepted | `0xd96ef4b1cd1c189c19bd058bf80e3dbe130f3590368cac2c1a1df8a21dca8edd` |
| 116 | jury | clause-b71f9952 | clause | no | no ✓ | no ✓ | 1 | accepted | `0x1f042c7445e927565ef2cde4df23da04d009297ef92410fc5e2211faff1ca442` |
| 117 | jury | nli-3441057b | nli | no | no ✓ | no ✓ | 1 | accepted | `0xe28038178ba1507abfa56bb0fa39504e80dfd0ee958465fd7ade5ca9adf34c36` |
| 118 | jury | merger-587cd67d | merger | yes | no ✗ | yes ✓ | 2 | accepted | `0x0b2e7120b1f19cc4958fa3c35d80085e8471010551abc82161b1e0f835231008` |
| 119 | jury | rule-ee3a52db | rule | no | no ✓ | no ✓ | 1 | accepted | `0x1de2cc5d611d09b4094e2b6f06efa4624aaecda981d87578d2503996f0a68477` |
| 120 | solo | rule-e1889fc8 | rule | yes | no ✗ | no ✗ | 1 | accepted | `0x37240d375066968d221cc12d39ac62971996af769aaede0af91857ced358c3cd` |
| 121 | solo | nli-3441057b | nli | no | no ✓ | no ✓ | 1 | accepted | `0x170079236320b61245e2e35bf480c1596e98eb439b0cf0000b3a1da0fef2d284` |
| 122 | solo | merger-9318c97a | merger | yes | yes ✓ | yes ✓ | 1 | accepted | `0x35fff6d989d617ef18fa930cf114a3315d64f95aef75f972a016f24f8469414e` |
| 123 | jury (re-sent) | clause-f8d7f19b | clause | no | no ✓ | no ✓ | 1 | accepted | `0x604806a67058c1c606316af4a934e23930785004293f66664a251ee639a236e2` |
| 124 | solo (re-sent) | clause-f8d7f19b | clause | no | no ✓ | no ✓ | 1 | accepted | `0x5c9003538d3216122ea3edc43f48e9561c664f17483c4dc8e12bfc07eb836597` |
| 125 | solo (re-sent) | clause-1e4cc54a | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0xac8024aa82d977cd516113f646f82840245550d2b2b2c3bff3255f7da4ef708c` |
| 126 | jury (re-sent) | clause-1e4cc54a | clause | yes | yes ✓ | yes ✓ | 1 | accepted | `0x3fc15ca980731aa1d75272dda26e16a5174f833f25d6a71473c9dee88a13955a` |

Total GenLayer transactions: **132** (6 deployments + 126 calls), under the 150 budget. Four calls (the two exclusivity items, both arms) were rejected by the contract's own input check because the question was 410 characters (limit 400); no model ran. The question was shortened (scripts/build_corpus.py, `SHORTER`) and those four calls re-sent; the rejected ones are marked superseded and are not scored.

## Calls that never became GenLayer transactions

The first pilot used genlayer-py 0.19.2 without a fee distribution; the consensus contract reverted the EVM call (`FeesDistributionMissing`), so no GenLayer transaction was created. The runner retried each call 8 times before it was changed to stop on a revert (up to 16 reverted EVM calls; a revert changes no state); only the last reverted EVM hash of each call was logged:

- pilot-jury|rule-b08be018: `0xdcddce105f76a5ebeb579e9ce35ea2b326e8b848281cf86f2f0e6fce4566bf69`
- pilot-solo|rule-b08be018: `0xb109ad249260d5810f9ee8a8ee1cfff4aa12bef75968154799d6d30f7ab3fe82`


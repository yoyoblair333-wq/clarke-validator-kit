# Live evidence: every transaction of the execution benchmark

Network: GenLayer studionet (`https://studio.genlayer.com/api`, chain 61999). 132 transactions sent by this benchmark (0 send failures), plus 3 child transactions created by emitted messages. Sent 2026-12-04T18:29:28.009Z to 2026-12-04T18:51:51.690Z (UTC).

Any row can be re-fetched with `eth_getTransactionByHash` (no key needed); the trimmed records are in [`../data/transactions.jsonl.gz`](../data/transactions.jsonl.gz). Fees are studionet base units ×10⁹ (`primary_fee_spent`; `message_fee_consumed` listed separately). Time is PENDING → ACCEPTED from the node's own monitoring timestamps.

## Contracts

| Lane | Contract | Deploy tx | Source SHA-256 |
|---|---|---|---|
| `xbench-fat` | `0x115F1CBE358d224A0559663287D3294FE607E185` | `0xc7dbe8f10df765bf378105b254daa86f112e41006f8614592fe946986c6cc086` | `bcaf5aa48a30340b…` |
| `xbench-main0` | `0x80B544C7ca1adC223A7b82D5aE300Bae642F1d35` | `0xc3e2d0750baba5a399fc666c4b657b685e00f0cca6449739ddaa5a846555f74f` | `bcaf5aa48a30340b…` |
| `xbench-main1` | `0x54d6176cff2fC72aC3832538b7cb5aC26450395b` | `0x40f6024743d5ed027c195c8c61aec0e2056411a00785cab13e87e09541ae50b0` | `bcaf5aa48a30340b…` |
| `xbench-main2` | `0x0D04468946238ad605452C36ED6F464EE137F12A` | `0xf77a0bcf9188e21e43d1ef9fc2720ca515e83f31c9985e4eb9fc53d7513d9d98` | `bcaf5aa48a30340b…` |
| `xbench-main3` | `0x04Ef68D204C02690b70E1faD59672a6587c1CE86` | `0xacce4e1536e7a942df1c80d35748c53223512d4489e310217bc66653ab5496de` | `bcaf5aa48a30340b…` |

## Transactions

| # | Job | Lane | Tx hash | Result | Rounds | Seats (idle) | Decided (s) | Fee ×10⁹ | Message fee ×10⁹ | Child tx |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `deploy_base\|main0` | main0 | `0xc3e2d0750baba5a399fc666c4b657b685e00f0cca6449739ddaa5a846555f74f` | MAJORITY_AGREE | 1 | 5 (1) | 1.982 | 78,628.000 | 0 |  |
| 2 | `deploy_base\|main1` | main1 | `0x40f6024743d5ed027c195c8c61aec0e2056411a00785cab13e87e09541ae50b0` | MAJORITY_AGREE | 1 | 5 (2) | 2.655 | 78,628.000 | 0 |  |
| 3 | `deploy_base\|main2` | main2 | `0xf77a0bcf9188e21e43d1ef9fc2720ca515e83f31c9985e4eb9fc53d7513d9d98` | MAJORITY_AGREE | 1 | 5 (1) | 1.87 | 78,628.000 | 0 |  |
| 4 | `deploy_base\|main3` | main3 | `0xacce4e1536e7a942df1c80d35748c53223512d4489e310217bc66653ab5496de` | MAJORITY_AGREE | 1 | 5 (1) | 3.603 | 78,628.000 | 0 |  |
| 5 | `deploy_base\|fat` | fat | `0xc7dbe8f10df765bf378105b254daa86f112e41006f8614592fe946986c6cc086` | MAJORITY_AGREE | 1 | 5 (2) | 3.461 | 78,628.000 | 0 |  |
| 6 | `web_3\|0` | main1 | `0x3bc94c6e9ba9e52aeeb47a5f0b7d1b6b1f331b427cda6f80ff5c36d90c2d5f15` | MAJORITY_AGREE | 1 | 5 (2) | 4.998 | 78,748.000 | 0 |  |
| 7 | `calldata_64k\|0` | main0 | `0xd662712212e60c9a3fa98bbbb94d60958ea83a33f14861679bf13ac5edaf1edf` | MAJORITY_AGREE | 1 | 5 (2) | 3.972 | 78,628.000 | 0 |  |
| 8 | `emit_1\|0` | main2 | `0xff825f94a21d59398058ba5451459974c8411c2e390efe4743995ef4b6fca205` | MAJORITY_AGREE | 1 | 5 (1) | 2.643 | 130,656.000 | 120,000,000 | `0x833f46f966446b06d9c53292794ed7e8b4b7b14a1b124e347e1299cae3ec83f4` |
| 9 | `calldata_1k\|0` | main3 | `0xd30604ff387d3b2955755ce98e69367f602fb7798ec340d07099fa6f999b8859` | MAJORITY_AGREE | 1 | 5 (1) | 3.065 | 78,628.000 | 0 |  |
| 10 | `arr_push_200\|0` | main1 | `0xbb52cc91970edd9fc1c8e7fb3300a03accfd1f7ae1cf7dddeaa15fc915ed82c3` | MAJORITY_AGREE | 1 | 5 (2) | 3.085 | 78,628.000 | 0 |  |
| 11 | `burn_100k\|0` | main0 | `0x7156953566d2ecfbb6924a4128464831698c860c242b2a98d6a8738d2d7d640e` | MAJORITY_AGREE | 1 | 5 (2) | 3.225 | 78,628.000 | 0 |  |
| 12 | `fat_fill` | fat | `0x9aa368b44b27b8c3f1770a2912bdfcfad2d696037d499b1713fc918ca9ca6c2b` | MAJORITY_AGREE | 1 | 5 (2) | 11.254 | 78,628.000 | 0 |  |
| 13 | `tm_put_200\|0` | main3 | `0x6ee8530e5a69b9185f5afdc4e6b73ea93588616ceb73b37db5d4805e29ec9bfa` | MAJORITY_AGREE | 1 | 5 (2) | 4.388 | 78,628.000 | 0 |  |
| 14 | `web_2\|0` | main2 | `0x87c05ac12e80961c522e6def7c75e7e14816c3726db0e28ccfe61914a6ba50ed` | MAJORITY_AGREE | 1 | 5 (1) | 3.963 | 78,708.000 | 0 |  |
| 15 | `deploy_pad64k\|0` | fat | `0x5edb9310ba3b56a046d55b2b8531ca0ea3c3ed992c3e6506be5067fc5e81dde2` | MAJORITY_AGREE | 1 | 5 (2) | 1.879 | 78,628.000 | 0 |  |
| 16 | `calldata_16k\|0` | main1 | `0xfc001378f3d6c2f5e0951ad62c613ec0df703cd79b4e242781e19cb0fcbdc082` | MAJORITY_AGREE | 1 | 5 (2) | 3.662 | 78,628.000 | 0 |  |
| 17 | `web_1_out4k\|0` | main0 | `0x298d7570c1baeea30f87fabc2f933f7cdc9b08cb96ddce75575f264afc58e903` | MAJORITY_AGREE | 1 | 5 (1) | 3.379 | 95,080.000 | 0 |  |
| 18 | `blob_64k\|0` | main2 | `0x2122734e797b2a56aee1c6eb6f1459e1d3205636660eb293fa76dd6b8ea3d315` | MAJORITY_AGREE | 1 | 5 (2) | 2.89 | 78,628.000 | 0 |  |
| 19 | `tm_put_10\|0` | main1 | `0x15e0579348351ad6f2778f84e3c5a1a8a46480b6a42bc5f23a824a7e7198be18` | MAJORITY_AGREE | 1 | 5 (2) | 2.524 | 78,628.000 | 0 |  |
| 20 | `both_1\|0` | main3 | `0xabd483b86447124e5ad4a2e3260c0c8d3edfa792844774ff13aec73662041ab9` | MAJORITY_AGREE | 1 | 5 (2) | 11.689 | 78,684.000 | 0 |  |
| 21 | `fat_noop\|0` | fat | `0x1465fd5a55cd62d6568bbf9c6dbd394a01c1cfca4d9207d32055c538b6d9f9df` | MAJORITY_AGREE | 1 | 5 (1) | 2.165 | 78,628.000 | 0 |  |
| 22 | `web_1\|0` | main0 | `0xbf1438fde1d4d7cd6654605795f64b1e1bbe07f8422afd10a49963e2cb24d014` | MAJORITY_AGREE | 1 | 5 (0) | 2.848 | 78,668.000 | 0 |  |
| 23 | `burn_1m\|0` | main2 | `0x9995cac25dccb985be15436adf4b46169b0e50dec4b099f5ae4c7174b5ac5863` | MAJORITY_AGREE | 1 | 5 (2) | 5.523 | 78,628.000 | 0 |  |
| 24 | `base\|0` | main3 | `0x4aa5b50ff8225ea7168b8486b5f4d1b3441621de56a85d9dac446625db9d2753` | MAJORITY_AGREE | 1 | 5 (1) | 1.815 | 78,628.000 | 0 |  |
| 25 | `llm_1\|0` | main0 | `0x3f6ab496f1356920c3a917fd74af94a356be5872976c861f826a6b73070cfdec` | MAJORITY_AGREE | 1 | 5 (2) | 4.936 | 78,652.000 | 0 |  |
| 26 | `fat_scan\|0` | fat | `0xfe6c8ea828bb207e9403a2a9423cea2cad6fc6a08fd301078d795532ebd05706` | MAJORITY_AGREE | 1 | 5 (2) | 24.358 | 78,628.000 | 0 |  |
| 27 | `web_3\|1` | main1 | `0x574c96c76ff53aae4aeb3a6f3cdb29aed3dbb9e7f309ef24c72e8ac6490fb557` | MAJORITY_AGREE | 1 | 5 (2) | 6.473 | 78,748.000 | 0 |  |
| 28 | `tm_put_10\|1` | main2 | `0xd014b9c6c4f91904e8fe709998e545642178983721e11586b2ed9785aad4f5f3` | MAJORITY_AGREE | 1 | 5 (1) | 3.803 | 78,628.000 | 0 |  |
| 29 | `web_1_out4k\|1` | main0 | `0x2bd7265e6387d6eb166f391e65fe42926f8b5bc484c50540b40bc3f682a2074a` | MAJORITY_AGREE | 1 | 5 (1) | 4.246 | 95,080.000 | 0 |  |
| 30 | `calldata_64k\|1` | main3 | `0x7e553c0e4c16127cf9c0b70578c30e811c45bb111d3dbdd325400bb74173beed` | MAJORITY_AGREE | 1 | 5 (1) | 4.244 | 78,628.000 | 0 |  |
| 31 | `deploy_pad64k\|1` | fat | `0x4c8e4e01730c7cf1ba4fea2a6a1f4612985dda3bd180822e915736699e6081f3` | MAJORITY_AGREE | 1 | 5 (2) | 4.282 | 78,628.000 | 0 |  |
| 32 | `blob_64k\|1` | main1 | `0x7b4d73794c4f4863dc67579189dd31d4a303860f6c92c80ac97af9a081066d26` | MAJORITY_AGREE | 1 | 5 (2) | 4.386 | 78,628.000 | 0 |  |
| 33 | `both_1\|1` | main2 | `0x5d1bad667c032bacde5fd678c1dc2e52582879fa5262ca425bd12714e77b9727` | MAJORITY_AGREE | 1 | 5 (1) | 7.656 | 78,684.000 | 0 |  |
| 34 | `burn_100k\|1` | main0 | `0x3808ef72ff908bb1cac8eb38a92c80c73856fb0af87fb83f2f428c7a3869840f` | MAJORITY_AGREE | 1 | 5 (1) | 4.431 | 78,628.000 | 0 |  |
| 35 | `arr_push_200\|1` | main3 | `0x2660c16f52b4cf102b35123660108e92a48104932b2aecb6508acd44fdc833bb` | MAJORITY_AGREE | 1 | 5 (1) | 3.624 | 78,628.000 | 0 |  |
| 36 | `tm_put_200\|1` | main1 | `0x7bb31f0a0d5e4ea729b8a7d0084c74ba7790ded6dcce0d7d7da9ff307ee55a82` | MAJORITY_AGREE | 1 | 5 (1) | 4.777 | 78,628.000 | 0 |  |
| 37 | `web_2\|1` | main2 | `0xb44b272a45c392026144acd2c663ab9146a8a7be7a67d708e1cce235d338f739` | MAJORITY_AGREE | 1 | 5 (0) | 4.76 | 78,708.000 | 0 |  |
| 38 | `fat_scan\|1` | fat | `0x9ea2a74b965f0c1fb680e50b37e6f8bce046c43e2fa0ba12f430b7b53c80554d` | MAJORITY_AGREE | 1 | 5 (2) | 25.918 | 78,628.000 | 0 |  |
| 39 | `base\|1` | main1 | `0x849ddf41ca2b2269e80c2fbf659aaf1c3f2939646c32f6b4244f1fe278ee3141` | MAJORITY_AGREE | 1 | 5 (2) | 3.874 | 78,628.000 | 0 |  |
| 40 | `web_1\|1` | main2 | `0x9df6d27aeb0f3185e88f7dc107a5a90f4d49338ea6268f15664e91cccbfd2540` | MAJORITY_AGREE | 1 | 5 (0) | 4.373 | 78,668.000 | 0 |  |
| 41 | `llm_1\|1` | main0 | `0xd5456b4766c14a1cece8fd21b3a9df7c4b2d29f0187798d0001e51b9754adc38` | MAJORITY_AGREE | 1 | 5 (2) | 8.023 | 78,652.000 | 0 |  |
| 42 | `calldata_16k\|1` | main3 | `0x3b051f19e953cdbad6b0bb1ffe8929eb2d4e4f3c32bf42a7de6e67b96ff688cc` | MAJORITY_AGREE | 1 | 5 (1) | 3.507 | 78,628.000 | 0 |  |
| 43 | `fat_noop\|1` | fat | `0xa21051a2fece585f7cd7d74e816ddcc7ba222058f85637dc8ec6eaccfc4a6f0a` | MAJORITY_AGREE | 1 | 5 (1) | 4.061 | 78,628.000 | 0 |  |
| 44 | `calldata_1k\|2` | main1 | `0xae17a9b9d61f65c88a0a2f1817a96070e773f13fb807c309a409f19eb7fc90d6` | MAJORITY_AGREE | 1 | 5 (2) | 4.427 | 78,628.000 | 0 |  |
| 45 | `calldata_1k\|1` | main0 | `0xb218071b62e46821d0c96bb2175cb5eedd73a9501c0c196e1e2fe5966330c2c6` | MAJORITY_AGREE | 1 | 5 (1) | 3.888 | 78,628.000 | 0 |  |
| 46 | `burn_1m\|1` | main3 | `0x561fe1d10e3e6fa3a36be16be4f8719a28bd74484badb610da989f5030d34d99` | MAJORITY_AGREE | 1 | 5 (2) | 6.194 | 78,628.000 | 0 |  |
| 47 | `arr_push_200\|2` | main2 | `0x14e38bb82a149fa907e8f7aaf6d7172b00a039dbdb843cd123ed9875bdb6097c` | MAJORITY_AGREE | 1 | 5 (1) | 3.589 | 78,628.000 | 0 |  |
| 48 | `llm_1\|2` | main1 | `0x69fd406f795d3029aeb999c65ba96d5a95072ebf864ddf0370aa5d68cc612646` | MAJORITY_AGREE | 1 | 5 (2) | 5.882 | 78,652.000 | 0 |  |
| 49 | `fat_noop\|2` | fat | `0xd19f5901d4b707059a9a29945b8d2d443cd0ed88e1767d0f3463a712b6179a3b` | MAJORITY_AGREE | 1 | 5 (1) | 3.371 | 78,628.000 | 0 |  |
| 50 | `emit_1\|1` | main0 | `0xf93e7fb616313bf35379dc27fff570b0e7e8feb9530840192fb41e37cd47278b` | MAJORITY_AGREE | 1 | 5 (2) | 4.079 | 130,656.000 | 120,000,000 | `0xcba4f803bbb6d315a5915e2de0290f70ebc23a2e65fee81a8565ed46230a8186` |
| 51 | `burn_100k\|2` | main3 | `0xa7b99a9669c21cd78e45f0e3ac9d2918e8a4da17aef632f191f6fe13fbef89c6` | MAJORITY_AGREE | 1 | 5 (2) | 3.797 | 78,628.000 | 0 |  |
| 52 | `burn_1m\|2` | main2 | `0xf141672f89ccd5a22ebdc7543c724e08994f5ab76655559416bcf19c8d493166` | MAJORITY_AGREE | 1 | 5 (2) | 4.768 | 78,628.000 | 0 |  |
| 53 | `deploy_pad64k\|2` | fat | `0x81d0f98a92a86ceaf0e4d5bdc8b00ada628666a0d2d77426fb65e704403ea6ab` | MAJORITY_AGREE | 1 | 5 (1) | 3.967 | 78,628.000 | 0 |  |
| 54 | `emit_1\|2` | main1 | `0x6f19819d2502ed0ef2827dd437cc19d2ada745ace95b7a08415fa87e53753f79` | MAJORITY_AGREE | 1 | 5 (2) | 4.423 | 130,656.000 | 120,000,000 | `0xd04cab9bd5e8d8f349da0b4194f4f93a69907d0cea1ee8b6df0b9caa77c863f2` |
| 55 | `both_1\|2` | main0 | `0x1132ddad095861ca0d7f08d56175996c18a3f159279e1cbbd5f496c7bd5d7fd0` | MAJORITY_AGREE | 1 | 5 (1) | 7.551 | 78,684.000 | 0 |  |
| 56 | `web_2\|2` | main3 | `0x190b07eef03c4195f04f2878709450bfd6e0278ae3e2c5f6b04f2919ed537ca6` | MAJORITY_AGREE | 1 | 5 (2) | 4.879 | 78,708.000 | 0 |  |
| 57 | `web_3\|2` | main2 | `0xe1c6a436c47e721a4d7acaf53586f2d24697f864315f016783afe87b65c9d96e` | MAJORITY_AGREE | 1 | 5 (2) | 7.253 | 78,748.000 | 0 |  |
| 58 | `tm_put_200\|2` | main1 | `0x38656502435ef69231d453a10547734740f1154edb8b72b5888cb821e13e80f8` | MAJORITY_AGREE | 1 | 5 (1) | 5.739 | 78,628.000 | 0 |  |
| 59 | `blob_64k\|2` | main0 | `0xaf058eb03f4f01d0f5dabb95d3c07be3e375ad842d7e2b7437afc3452c9831f7` | MAJORITY_AGREE | 1 | 5 (1) | 3.996 | 78,628.000 | 0 |  |
| 60 | `fat_scan\|2` | fat | `0x71f049289c7d91831106192286d4e831cdc31e1d72ec0a45046bd02505659a45` | MAJORITY_AGREE | 1 | 5 (2) | 24.508 | 78,628.000 | 0 |  |
| 61 | `web_1\|2` | main2 | `0x6514eb118aa51928b689b42c09d99e52de60a3bcbc6ea48ba3f57723492a170f` | MAJORITY_AGREE | 1 | 5 (2) | 4.094 | 78,668.000 | 0 |  |
| 62 | `web_1_out4k\|2` | main3 | `0xa127b7681dc270b492091482043db5d1031f924f46bd77d7f5d75b721a350e48` | MAJORITY_AGREE | 1 | 5 (2) | 4.638 | 95,080.000 | 0 |  |
| 63 | `tm_put_10\|2` | main1 | `0x44cd491e3a428fd39eb4f9117d2fba4704052add0d51cb28c6121c98cc18bffa` | MAJORITY_AGREE | 1 | 5 (2) | 3.924 | 78,628.000 | 0 |  |
| 64 | `calldata_64k\|2` | main0 | `0x4bacf260dcf4b64ef9f417c3e290072c2ecc399dc61632619a28b3b52d8341f2` | MAJORITY_AGREE | 1 | 5 (1) | 3.954 | 78,628.000 | 0 |  |
| 65 | `calldata_16k\|2` | main3 | `0x40e06d5a78d94ffee02f4790597b04190c03a88f30f0a0423400e4cbe1e4a78b` | MAJORITY_AGREE | 1 | 5 (2) | 3.849 | 78,628.000 | 0 |  |
| 66 | `web_1_out4k\|3` | main1 | `0x3afdec9f650134cc077d26a75084d945707f66801e5b53097bf07b8cbcbd7d5a` | MAJORITY_AGREE | 1 | 5 (1) | 5.138 | 95,080.000 | 0 |  |
| 67 | `web_1\|3` | main2 | `0x41f3cf95c712b2e8ce7821099015b07df4d349c824a1e13aab52a9d708ef81ee` | MAJORITY_AGREE | 1 | 5 (2) | 4.819 | 78,668.000 | 0 |  |
| 68 | `fat_scan\|3` | fat | `0x17d83b8b434fa9eeeb5dbbb1cbbc59270281cdc6d82d018751c3853d7bae191c` | MAJORITY_AGREE | 1 | 5 (2) | 23.813 | 78,628.000 | 0 |  |
| 69 | `base\|2` | main0 | `0x61532461d9dc34d0662fbce925006405c72a88522c6fca1254d79c672a98d9b6` | MAJORITY_AGREE | 1 | 5 (1) | 3.866 | 78,628.000 | 0 |  |
| 70 | `calldata_1k\|3` | main3 | `0xec3087a201cb9c88bb173606aa95948876f23a5d24d87165c152a9d9077aa27b` | MAJORITY_AGREE | 1 | 5 (2) | 4.233 | 78,628.000 | 0 |  |
| 71 | `web_2\|3` | main1 | `0x1f61a1fc41d6af2342ede419ae5c23c3a090d4b5baa0e77c67e812a74701e610` | MAJORITY_AGREE | 1 | 5 (2) | 3.816 | 78,708.000 | 0 |  |
| 72 | `calldata_64k\|3` | main2 | `0xb91e2aa8c2acbd76b98f9079c0b3202fb9793a4227201a57e6fb3dd012ef41e1` | MAJORITY_AGREE | 1 | 5 (2) | 4.295 | 78,628.000 | 0 |  |
| 73 | `blob_64k\|3` | main3 | `0x4b802169f2a513a346de0fb7472c91f7e50ec2bc56a782a298876163b0ece931` | MAJORITY_AGREE | 1 | 5 (2) | 3.276 | 78,628.000 | 0 |  |
| 74 | `arr_push_200\|3` | main0 | `0x080d60fc4a73a58777c898a26ffda0981aa94a77bcaef06419529542bc3e75c2` | MAJORITY_AGREE | 1 | 5 (2) | 3.436 | 78,628.000 | 0 |  |
| 75 | `fat_noop\|3` | fat | `0x310c3009cdfc09b6214fac11cc2b39c3a9159eb414434d1285fd146bb52b08eb` | MAJORITY_AGREE | 1 | 5 (2) | 3.028 | 78,628.000 | 0 |  |
| 76 | `tm_put_200\|3` | main1 | `0x7b52174e1f61efccdcb6ac58f37a1ce1a5a0eba22254d8e0bb9eee8fc330691c` | MAJORITY_AGREE | 1 | 5 (2) | 4.656 | 78,628.000 | 0 |  |
| 77 | `burn_100k\|3` | main0 | `0x3471b926afe2c99a46881acf0f05dbe30089a13ae28370ffaf09c8ad77e3b536` | MAJORITY_AGREE | 1 | 5 (2) | 3.272 | 78,628.000 | 0 |  |
| 78 | `tm_put_10\|3` | main3 | `0xa6bd78063935170b26a82bace1a61ef6a2bbe02b46bcaa09d318791dab50f6dc` | MAJORITY_AGREE | 1 | 5 (1) | 3.921 | 78,628.000 | 0 |  |
| 79 | `calldata_16k\|3` | main2 | `0xe6cd62223090f54a17256f10406e9818dfd349b3368f3fcb343eb3de1e709600` | MAJORITY_AGREE | 1 | 5 (2) | 4.333 | 78,628.000 | 0 |  |
| 80 | `fat_scan\|4` | fat | `0xd33b30fe68a3521f964429c45cb0d8a362316adfec8384722ab4f0fcd46c0f73` | MAJORITY_AGREE | 1 | 5 (2) | 26.034 | 78,628.000 | 0 |  |
| 81 | `llm_1\|3` | main1 | `0xb3d5641f5462be2050877259882d6523c683e3288ec61eedea080655f57fbbbd` | MAJORITY_AGREE | 1 | 5 (2) | 9.589 | 78,652.000 | 0 |  |
| 82 | `both_1\|3` | main0 | `0x85ffed417cb2a182c9ee080d416bba96dd82ec2f52df02a32f4a3ca7edccba7e` | MAJORITY_AGREE | 1 | 5 (2) | 7.899 | 78,684.000 | 0 |  |
| 83 | `web_3\|3` | main3 | `0x23a662ee3407cc97f573e782e5acb1b25b1c0b00d9745a79b255f953b0a7224d` | MAJORITY_AGREE | 1 | 5 (2) | 6.685 | 78,748.000 | 0 |  |
| 84 | `burn_1m\|3` | main2 | `0x23283c63267a92e01d1b4d7f68243f3e93d5d286d933e676530b92608ee70ced` | MAJORITY_AGREE | 1 | 5 (2) | 3.775 | 78,628.000 | 0 |  |
| 85 | `fat_noop\|4` | fat | `0x9dbaaa6df3c60deefa2c5d2cd46b4c3d2cb025bee2f6e876f5e38d7fb8b8b727` | MAJORITY_AGREE | 1 | 5 (2) | 3.453 | 78,628.000 | 0 |  |
| 86 | `tm_put_10\|4` | main1 | `0x4a91061177e379143a3d04d1c74a01c9a261939f770e51b095314041afdc3033` | MAJORITY_AGREE | 1 | 5 (2) | 3.628 | 78,628.000 | 0 |  |
| 87 | `base\|3` | main0 | `0x9ed0d5d94d885600a92078d08dc22e465de880bb7adee2ce4003cc259c61c843` | MAJORITY_AGREE | 1 | 5 (1) | 3.992 | 78,628.000 | 0 |  |
| 88 | `web_3\|4` | main2 | `0xaaf68622bb56ec8119e0602fb6e32e9b7b1762c7aa023a344fa9e09a53fcc9c3` | MAJORITY_AGREE | 1 | 5 (1) | 5.613 | 78,748.000 | 0 |  |
| 89 | `web_2\|4` | main3 | `0xdf2591444c372b4c733cb2cb9cd46f03bf64fae8a4e375a835581176bd5c857f` | MAJORITY_AGREE | 1 | 5 (2) | 4.725 | 78,708.000 | 0 |  |
| 90 | `base\|4` | main2 | `0x8d38f300b7124e33ec787ccfeccd1a6ad3279ac8a9c1dff9f8e2dfb4f8420974` | MAJORITY_AGREE | 1 | 5 (2) | 4.484 | 78,628.000 | 0 |  |
| 91 | `calldata_16k\|4` | main1 | `0x6a6660d797a294d0e478820c22c1bb056b60b5a1615a341058c75e0b3fe9a81b` | MAJORITY_AGREE | 1 | 5 (1) | 5.025 | 78,628.000 | 0 |  |
| 92 | `tm_put_200\|4` | main3 | `0x9f162a0b5a365f6ac2a7579b93149a838529054936d8acc344be14df62b03a1a` | MAJORITY_AGREE | 1 | 5 (2) | 4.71 | 78,628.000 | 0 |  |
| 93 | `llm_1\|4` | main0 | `0x994f872272b9b714bd1abd1aa9eacb5a3bfe190c685a8102055b3f8504f32a65` | MAJORITY_AGREE | 1 | 5 (2) | 13.529 | 78,652.000 | 0 |  |
| 94 | `burn_100k\|4` | main2 | `0x47984ead52a8654645ecec085becaa16cd904d8ddff590d06b6fba849190e2bc` | MAJORITY_AGREE | 1 | 5 (2) | 3.912 | 78,628.000 | 0 |  |
| 95 | `web_1\|4` | main0 | `0xb6bda3ca7edfd0e6fb8708a079121c9174dd2a2af3eaf4b394d4fa12ffa30062` | MAJORITY_AGREE | 1 | 5 (2) | 4.504 | 78,668.000 | 0 |  |
| 96 | `calldata_1k\|4` | main2 | `0xbee40e2f3db472018de1682f2be69baaa2da2a6fe706f7fecd8cc608bc8b4e80` | MAJORITY_AGREE | 1 | 5 (2) | 2.909 | 78,628.000 | 0 |  |
| 97 | `web_1_out4k\|4` | main0 | `0x563cf64b1fa61e8ff4a85f2b5a42557937412f586f370efd5cf1075f6661b4a5` | MAJORITY_AGREE | 1 | 5 (2) | 3.28 | 95,080.000 | 0 |  |
| 98 | `base\|5` | main2 | `0x4e20acbb31d21bf538fe78f8bc9579ed7e12006d05665cbefcd072a182e04065` | MAJORITY_AGREE | 1 | 5 (1) | 3.813 | 78,628.000 | 0 |  |
| 99 | `arr_push_200\|4` | main0 | `0x88fb9ec56621a66e333c3c37bd142c07a0102c2bcc0a4e3f3a637f0cd3294565` | MAJORITY_AGREE | 1 | 5 (2) | 3.328 | 78,628.000 | 0 |  |
| 100 | `web_3\|5` | main0 | `0x746eea0ba7d30858e5e85f93dd96c1b88a758d7a4d6b146fa968bc60751d651a` | MAJORITY_AGREE | 1 | 5 (1) | 5.226 | 78,748.000 | 0 |  |
| 101 | `both_1\|5` | main2 | `0x29db72db0887eaf80c792825616f3ec1ed3857739840dcaac31294f56b4194b0` | MAJORITY_AGREE | 1 | 5 (2) | 6.436 | 78,684.000 | 0 |  |
| 102 | `both_1\|4` | main1 | `0xc9a7929060c8b528150b828481517f851afc95edc4d7e2bbde8ceae46a30cc2b` | MAJORITY_AGREE | 1 | 5 (2) | 7.451 | 78,684.000 | 0 |  |
| 103 | `calldata_64k\|4` | main3 | `0xaba83bd2b5e1e18536f5ea172532719533c255e8f89fc82f5fb94a283cd5bded` | MAJORITY_AGREE | 1 | 5 (0) | 4.241 | 78,628.000 | 0 |  |
| 104 | `web_2\|6` | main0 | `0x0032039bf437c9fca4789a1b73d58bbf330a800f03116a6999187c1e83847976` | MAJORITY_AGREE | 1 | 5 (2) | 4.585 | 78,708.000 | 0 |  |
| 105 | `base\|6` | main2 | `0x50388ba84c7b1d60d24f9efb4c250175072c32b835a4ccbc474faad474c72054` | MAJORITY_AGREE | 1 | 5 (1) | 4.219 | 78,628.000 | 0 |  |
| 106 | `blob_64k\|4` | main3 | `0x0f375e32d6d508db284b979c849412dc7c43373483f1c2ec43ca95a2cc3ce3b7` | MAJORITY_AGREE | 1 | 5 (1) | 4.299 | 78,628.000 | 0 |  |
| 107 | `burn_1m\|4` | main1 | `0xe941dfa4e30df75daec7f4a707e0c26bf51ea233c9e083a1d854500ca8b7f1d0` | MAJORITY_AGREE | 1 | 5 (2) | 5.466 | 78,628.000 | 0 |  |
| 108 | `both_1\|6` | main0 | `0x5743bb1386a10e5441ca62018e3567791b07f3da3d0cc7f0a164938e97cf70f0` | MAJORITY_AGREE | 1 | 5 (2) | 8.544 | 78,684.000 | 0 |  |
| 109 | `web_1\|5` | main1 | `0x5eef3d896f9d29bcbd7304ce79488f13edc17b7d091b0449bdf5f8d4a34222a5` | MAJORITY_AGREE | 1 | 5 (2) | 4.723 | 78,668.000 | 0 |  |
| 110 | `both_1\|7` | main2 | `0x1094c09481c3c3d0e434a3eb2a69ffecd4a2f09125079a65142a25b599ea9fd8` | MAJORITY_AGREE | 1 | 5 (2) | 7.776 | 78,684.000 | 0 |  |
| 111 | `web_2\|5` | main3 | `0x2d6b92df66916138c8d548a1ad736d48010629c214e72ca738735fc7b51510ff` | MAJORITY_AGREE | 1 | 5 (2) | 5.262 | 78,708.000 | 0 |  |
| 112 | `web_1\|7` | main0 | `0x483770895f58be9060ac0c17e209e9abd4a297485f6d619b7309128e49ec515e` | MAJORITY_AGREE | 1 | 5 (2) | 4.652 | 78,668.000 | 0 |  |
| 113 | `llm_1\|7` | main2 | `0xf945680c20c58530606f39a974c25f8937b9af2b0a0bcbc896153d05090976a9` | MAJORITY_AGREE | 1 | 5 (2) | 7.389 | 78,652.000 | 0 |  |
| 114 | `web_3\|6` | main1 | `0x83f2452e249d5eae96fdc4054fd0584c2a1f7419636cc35aa5603ae6e17cf07e` | MAJORITY_AGREE | 1 | 5 (2) | 5.748 | 78,748.000 | 0 |  |
| 115 | `llm_1\|5` | main3 | `0xf6bc8c6db2dfc9b0903e6c81c2dd4f43c3cf0102e84c62f0426d3cea501a9780` | MAJORITY_AGREE | 1 | 5 (2) | 6.124 | 78,652.000 | 0 |  |
| 116 | `web_1\|6` | main1 | `0x152c8b93d6c9dbb6bb35ca79360a9db6562d2b84bc2a644f7be72ce7acb472bc` | MAJORITY_AGREE | 1 | 5 (2) | 4.369 | 78,668.000 | 0 |  |
| 117 | `both_1\|8` | main2 | `0xe514ec70b9f4824d270890db6e766a05df22cdce5db07ba3b164b5b9e6a43cd1` | MAJORITY_AGREE | 1 | 5 (2) | 11.32 | 78,684.000 | 0 |  |
| 118 | `web_1\|8` | main0 | `0xc2c3f497d77e29290731653e99c90b2876cfaa1cd3ef907b9efd4bc898d90349` | MAJORITY_AGREE | 1 | 5 (2) | 3.632 | 78,668.000 | 0 |  |
| 119 | `llm_1\|6` | main3 | `0x5f08e2f50c6fa5874bd70ae6e0bd24dcd8f8e89985551c6bd544ad9a7da4cb61` | MAJORITY_AGREE | 1 | 5 (2) | 9.466 | 78,652.000 | 0 |  |
| 120 | `web_3\|8` | main0 | `0xb230e169e031b886a5285dfce8d7d4a1730e532176cd005228810575bcfdcc1d` | MAJORITY_AGREE | 1 | 5 (2) | 3.826 | 78,748.000 | 0 |  |
| 121 | `web_3\|7` | main1 | `0x21069780125ef4a0f3c20de7761d12620f9c4f5a286a2075e43cf04c4617397a` | MAJORITY_AGREE | 1 | 5 (2) | 5.355 | 78,748.000 | 0 |  |
| 122 | `base\|9` | main2 | `0xa101b879b44f5ee8ca1da145f3af14c19b39f58c0f5d98d0d551ebef5cc49984` | MAJORITY_AGREE | 1 | 5 (1) | 3.234 | 78,628.000 | 0 |  |
| 123 | `web_2\|7` | main3 | `0xb7665582eac866445a88b706b0e4a156ad2cc7977c44fc0e25ee114126c32063` | MAJORITY_AGREE | 1 | 5 (2) | 3.941 | 78,708.000 | 0 |  |
| 124 | `llm_1\|8` | main1 | `0x88563a0fa7fe31bfbd7ef3236cbf5592a679245126e75fd3be78c971b522705f` | MAJORITY_AGREE | 1 | 5 (2) | 7.294 | 78,652.000 | 0 |  |
| 125 | `web_2\|9` | main0 | `0x66a385d09bfb04734c001f1c4ed1bc804f615703253344aafbdc4838624acbde` | MAJORITY_AGREE | 1 | 5 (2) | 4.342 | 78,708.000 | 0 |  |
| 126 | `web_3\|9` | main2 | `0x76b63647fa89fa01afb3cae641505024dd9b99d14270bd600ae947b3c79fbbe8` | MAJORITY_AGREE | 1 | 5 (1) | 5.8 | 78,748.000 | 0 |  |
| 127 | `base\|7` | main3 | `0x3615b91615f64d87a2a153abe09a2084fdf52528017c0d37a47b1ab2a419d885` | MAJORITY_AGREE | 1 | 5 (2) | 4.466 | 78,628.000 | 0 |  |
| 128 | `web_2\|8` | main1 | `0xa7b6fab33ddf861f9f759473f04fd6bb455660191c1767b0f010fcad6cad7799` | MAJORITY_AGREE | 1 | 5 (2) | 4.814 | 78,708.000 | 0 |  |
| 129 | `base\|8` | main3 | `0x023419b9cf432e105b0054bd4e40b04fbed525c55ccdfa63f7f6b481b4d52812` | MAJORITY_AGREE | 1 | 5 (2) | 3.231 | 78,628.000 | 0 |  |
| 130 | `web_1\|9` | main3 | `0x962d55e41b09156e01061147d6ce1ecba1efc8299552c9134fb14303da7d051f` | MAJORITY_AGREE | 1 | 5 (2) | 3.435 | 78,668.000 | 0 |  |
| 131 | `both_1\|9` | main1 | `0xa10afed93e39b9b3a9a6edf0b186d532c3a5bc97533d2d2d20e9ca4238ac412c` | MAJORITY_AGREE | 1 | 5 (2) | 6.914 | 78,684.000 | 0 |  |
| 132 | `llm_1\|9` | main3 | `0x57d94014096b58475f991e5dc2b8a8a6f099d52fa9054c6dfb1f788f4ac2caf9` | MAJORITY_AGREE | 1 | 5 (2) | 7.929 | 78,652.000 | 0 |  |

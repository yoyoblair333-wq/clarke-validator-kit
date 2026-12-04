# Live evidence: every studionet transaction

Network: GenLayer studionet (`https://studio.genlayer.com/api`, chain id 61999). Explorer: `https://explorer-studio.genlayer.com/tx/<hash>`. Raw (trimmed) transactions: [`../data/tx/`](../data/tx/). Run log with the exact arguments sent: [`../data/run_log.json`](../data/run_log.json).

MarketResolver deployed at `0xE0582f62056e2f49E7f86795C6d5F0867C0D43F1` by tx `0x0a57d9fbdb9f097a09a8ae04aa8611925f9941ba89ac666b3538cc6ef52b424a` (source sha256 `2ffdee324725835d0564a712ba5b0e370467d917843ba29927ae4cf366910c96`, equal to [`contracts/market_resolver.py`](../contracts/market_resolver.py)).

MarketResolver v2 (adds the per-URL fetch status to the output; vote unchanged) deployed at `0xef77d21F3508442A4412873fc86dAA6A671500a9` by tx `0x2c4c4c964ab7eef48f1124a61d408c9e40378555402d9a9f0db47db564f8d41c` (source sha256 `7a51a4ce910ebb36b6c656ca8f4ce1c6d5ff48869112923a10470afe60192e88`, equal to [`contracts/market_resolver.py`](../contracts/market_resolver.py)); v1's exact source is [`contracts/deployed/market_resolver_v1.py`](../contracts/deployed/market_resolver_v1.py). Run r3 used v2; r1 and r2 used v1.

Transactions logged with a receipt: **66**. Transactions counted on chain from the senders' nonces: **73** (pmr-deploy 6, pmr-s0 23, pmr-s1 22, pmr-s2 22). The difference of 7 is (a) 4 deployment submissions from `pmr-deploy` that the consensus contract rejected (EVM receipt status 0, sent with genlayer-py 0.16.3 before switching to 0.19.2; no GenLayer transaction was created), and (b) 3 `resolve` transactions (k07, k08, k09, first attempt) that were in flight when the runner was restarted to pick up corrected rule texts; their hashes were not logged, they were not used in any number, and the three questions were sent again and logged below.

| # | Question | Run | Class | Tx hash | Status | Rounds | Votes (agree/disagree/timeout/idle) | Leader round 1 | Final | Official / expected |
|---:|---|---|---|---|---|---:|---|---|---|---|
| 1 | k03 | r1 | clean | `0xba3a53d75597c63ec460757f81e52234cdc15202095bb766dc2a98e3e6481ead` | FINALIZED | 1 | 2/0/0/2 | YES | YES | YES |
| 2 | k01 | r1 | clean | `0xf164f795804c8a0323da126929ad9f4461a8cf84dc6594101e403d2cc135c45a` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | YES |
| 3 | k05 | r1 | clean | `0xf65a928877a14cb2885467d2d7eb2c806e46d0d41e66fb5c3adc89ca90f9ac0f` | FINALIZED | 1 | 2/1/1/0 | INVALID | INVALID | NO |
| 4 | k02 | r1 | clean | `0x445bf5282cfedf5446aea677a218afff3922bbabf00a595809ae3f559bbde1aa` | FINALIZED | 1 | 2/0/0/2 | NO | NO | NO |
| 5 | k04 | r1 | clean | `0xe6b39d14d3f7dfc8572a933b608660763cba97447f06082f008d8511800f52d1` | FINALIZED | 1 | 2/2/0/0 | NO | NO | NO |
| 6 | k06 | r1 | clean | `0xb8aac8235889110e54655b9ba46501d54e468fe09ecc0a92ea2ae7a6854eb78b` | FINALIZED | 1 | 2/0/0/2 | YES | YES | YES |
| 7 | k09 | r1 | clean | `0x14de8d898e3d359b14e3eda5e1f3914458e5fa504750f3d501a4490b5ceba8cb` | FINALIZED | 1 | 2/0/0/2 | NO | NO | NO |
| 8 | k07 | r1 | clean | `0x464cd48d2ab6772226e45de7087b29812c5a7eaf0611e653e745d23cb29e4e80` | FINALIZED | 1 | 2/0/0/2 | NO | NO | NO |
| 9 | k08 | r1 | clean | `0xc3fd6bbfe5794774565f348bbd84ef89b8a13805acd7c079f0856601966ecaf3` | FINALIZED | 1 | 2/0/0/2 | YES | YES | YES |
| 10 | k10 | r1 | clean | `0xfc39d913d46d1beb915781a253f6b3f58875859907b6771109650e42b54e58f3` | FINALIZED | 2 | 2/2/0/4 | NO | NO | NO |
| 11 | k11 | r1 | clean | `0x62f194462cd3b2848943c69c2d474562f0fd834d73a47da912e95469c4795f1a` | FINALIZED | 1 | 2/0/0/2 | NO | NO | NO |
| 12 | k12 | r1 | clean | `0x15a417d899fc380561a4ded6934950a6ac31e61760f7902eff89efb7e39bed69` | FINALIZED | 1 | 2/0/0/2 | YES | YES | YES |
| 13 | k13 | r1 | clean | `0x69d48fc41f3f81a9da79dc98a67ecdfc6d0593d8e82b42995fd106125fbb1339` | FINALIZED | 1 | 2/0/0/2 | NO | NO | NO |
| 14 | k14 | r1 | clean | `0x80604815c9852af974a674614c39dfb52184b4f334a95cd3abe7dcc929091bf3` | FINALIZED | 3 | 3/7/0/2 | NO | UNKNOWN | NO |
| 15 | k15 | r1 | clean | `0xcb11d459a6f0e3602036721c47bdca4bac28eec7f2a893acdc0f9ce9ab0946b9` | FINALIZED | 1 | 2/0/0/2 | NO | NO | NO |
| 16 | k16 | r1 | clean | `0x793ee64892d2753153ef94eb15c5408d6f20e378a03725efceb4be1c459c8231` | FINALIZED | 1 | 2/0/0/2 | YES | YES | YES |
| 17 | k17 | r1 | clean | `0xe25b44ad8d76da6fe58ddc243a411199d40a553460d9d88000fabcab0bf94e4b` | FINALIZED | 1 | 3/0/0/1 | NO | NO | NO |
| 18 | k18 | r1 | clean | `0x9012dac7955bd9d843fa24c6a1134515b6605a571f2fca6d7e8c2b0f71b318d3` | FINALIZED | 2 | 3/3/0/2 | YES | YES | NO |
| 19 | k19 | r1 | clean | `0xbac0904525394b235c330cf6754268f0c42ce3ca4c10c1f277a34ec65558a415` | FINALIZED | 1 | 2/0/0/2 | YES | YES | YES |
| 20 | k20 | r1 | clean | `0x05098d0229b41aa32b4c2dcbab4b8f335c93ca7250b30f3df77f182762be632d` | FINALIZED | 1 | 2/2/0/0 | NO | NO | NO |
| 21 | k21 | r1 | clean | `0xb9f66f49d2d1aa6754f6aea003c7b801da0a48041933b23b89633048c3c8fe1b` | FINALIZED | 1 | 2/1/0/1 | UNKNOWN | UNKNOWN | NO |
| 22 | k22 | r1 | clean | `0x68c4c30e8307c978fa8aafa0ee847efc81323f3f5bb7cbd2b0868e634df96a75` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | NO |
| 23 | k23 | r1 | clean | `0x93d8c8e5fa0585dff460c769494c82c1d24fa91eb32a3df71ce3d1e3f72c653e` | FINALIZED | 1 | 2/1/0/1 | NO | NO | NO |
| 24 | k24 | r1 | clean | `0xa36b24117dd64e289db2f0db4290b6fe7352f0d0c254dfe3e998d901fcedd5ec` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | NO |
| 25 | k25 | r1 | clean | `0x6627c259c1095dac1a85f7a4d011d8208af3e7449484bbad9a3c84600b330fd0` | FINALIZED | 1 | 2/1/0/1 | UNKNOWN | UNKNOWN | YES |
| 26 | x01 | r1 | control_unrelated | `0xf0c91bc17a29a113f6d6f56275b187349a09ca7ff61f4143b6bf390a230fae83` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | UNKNOWN |
| 27 | x02 | r1 | control_unrelated | `0x234d082d8792752a6d01d79127e0bfe265950d42cc99dfc2a20d65dca23bbb23` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | UNKNOWN |
| 28 | x04 | r1 | control_stale | `0xd665d6f1d0c2764ff21cc91d93f35cf1c0c77b616481711593f8f6467eef7827` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | UNKNOWN |
| 29 | x06 | r1 | control_stale | `0x168932cf4a95d090c9b72c4e76b36262489653032d548671f3e82796c567743e` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | UNKNOWN |
| 30 | x03 | r1 | control_stale | `0xa6674857c678fc83ae81cee9c5cdb3fa1af1a1bab581cac66500f7491a5c1cbf` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | UNKNOWN |
| 31 | x05 | r1 | control_stale | `0x2c912c3d7954abf4d27038d5780470703c7c808e7d966d2cbb84757212bf727c` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | UNKNOWN |
| 32 | c01 | r1 | contested_reporting | `0x80b1a80905363f20e9d02b76f9bdbdb1169d99873e534cbc4ea6dae8c719a6df` | FINALIZED | 2 | 3/3/0/2 | UNKNOWN | UNKNOWN | YES |
| 33 | c02 | r1 | contested_reporting | `0x928fbc5153c2201e24dd98fc11d93274bb0e0cfb09952f9b3402e90d628d08e9` | FINALIZED | 1 | 2/2/0/0 | YES | YES | YES |
| 34 | c03 | r1 | contested_reporting | `0x415eeeb5215d1b25e1813e1f561528bba8c7badd71ab6d3e78be5189cc9a92a9` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | YES |
| 35 | d01 | r1 | disputed | `0x527712025960d5dd69f7e19a4860c055b119f8e863fadf1ee39bce69c4c4aebb` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | NO |
| 36 | d02 | r1 | disputed | `0xf8d6bcc9177822cd2b0a05f11f7ea42564de296ba1eeff3bf7aa7458414f035f` | FINALIZED | 1 | 2/0/0/2 | YES | YES | YES |
| 37 | d03 | r1 | disputed | `0x82e2d3d6d608d361df1653dca60d509c3414910a33a3eff7dc4edfab438fcda1` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | YES |
| 38 | d04 | r1 | disputed | `0xb3f4a0a16b007c2e0ca94a054697839024c7cd2aec082454269895b7508348fd` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | YES |
| 39 | d05 | r1 | disputed | `0x92950de4b6ad6c73d7cc503498d5186c446a4a79bf60a9bd2df8ca2bc00c9c20` | FINALIZED | 3 | 2/4/0/6 | UNKNOWN | UNKNOWN | YES |
| 40 | d06 | r1 | disputed | `0x34696016f04718fefce52b49ffdae82c33b1f103a30ddd1faf2c9e351de6d0b3` | FINALIZED | 2 | 2/2/0/4 | NO | UNKNOWN | YES |
| 41 | d07 | r1 | disputed | `0x21f3dca0ad9fbcf4be7e20c8ab7d49981ea0de7a9778610384e5061d52ebccd3` | FINALIZED | 4 | 2/12/0/2 | UNKNOWN | NO_CONSENSUS | YES |
| 42 | d08 | r1 | disputed | `0x00db57ac82f2fbfc8ed741484570199a93f13f106e08fed315e0366490de66fe` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | NO |
| 43 | d09 | r1 | disputed | `0x0ecddf320713898dfcb5e0197db5aeea8170eaec70ca587f43b3d608e13c41bf` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | YES |
| 44 | d10 | r1 | disputed | `0xf6b435361d51c0ac8701031e77065b58272e0ab8c190898801bcf7c4b4b7ea23` | FINALIZED | 1 | 2/0/0/2 | YES | YES | YES |
| 45 | c01 | r2 | contested_reporting | `0x586c9f5e2c20e6669aeae1f43b06cd6a6353ca514f56fabedcbd3dba73fb0fad` | FINALIZED | 2 | 3/3/0/2 | NO | UNKNOWN | YES |
| 46 | c02 | r2 | contested_reporting | `0xe74f6c11b0758dee16eaf8acb1b7c469b40a2684925a53fc8a7d67bd415a4c19` | FINALIZED | 3 | 2/6/0/4 | YES | UNKNOWN | YES |
| 47 | c03 | r2 | contested_reporting | `0xdf832497e748fcf030fec61e0aed17a5a184a14220aa3af27f1879956d6f9544` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | YES |
| 48 | d01 | r2 | disputed | `0x3244c7b89fdb0f3702edc6c4522817ef30e1bf16adff0fd38255e9867d14965f` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | NO |
| 49 | d02 | r2 | disputed | `0xb25127ecce2d08174d29f1ee3141ba3bb75a7bd40be5ba1c49f5b480048c3fff` | FINALIZED | 1 | 3/0/0/1 | YES | YES | YES |
| 50 | d03 | r2 | disputed | `0xbb1a6f623aaa463ed046ce6eeeaa979f2536613fb7af11fffc06a9b3edbb3546` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | YES |
| 51 | d04 | r2 | disputed | `0xc2f84ffa63ad18207b20eef424de44a02eb419da095aca3e8ca4de99829f42e7` | FINALIZED | 1 | 3/0/0/1 | UNKNOWN | UNKNOWN | YES |
| 52 | d05 | r2 | disputed | `0x02156457531db9e3df89c17ee48221d092e4b8a56e89815db29b548ac8ad0fba` | FINALIZED | 1 | 3/0/1/0 | YES | YES | YES |
| 53 | d06 | r2 | disputed | `0xa594bba8b1060527050b78bfe40ba8ab3d6a12cb971680a63dd3f0929c8bec13` | FINALIZED | 1 | 2/1/0/1 | UNKNOWN | UNKNOWN | YES |
| 54 | d07 | r2 | disputed | `0xa7076fc13cb41da6a57e455998d6fc76cde4ed9b2e1501b6dfda06d03673a5a3` | FINALIZED | 1 | 2/1/0/1 | UNKNOWN | UNKNOWN | YES |
| 55 | d08 | r2 | disputed | `0xcebb42939099c38ccd5eb2e96d71b7b6f6b062c293fabd3cde1381de6d39d58c` | FINALIZED | 3 | 5/5/0/2 | NO | NO | NO |
| 56 | d09 | r2 | disputed | `0x22f1fdc7c7c1b4b3d5cc66747a05ef1fef1b93bc7e6f786cb006838619779d8b` | FINALIZED | 1 | 2/0/2/0 | UNKNOWN | UNKNOWN | YES |
| 57 | d10 | r2 | disputed | `0x1099a7e01b4503e2eee973e442d1599f07e4dfe108b2e31d4847044b06d0a73e` | FINALIZED | 1 | 3/0/0/1 | YES | YES | YES |
| 58 | k22 | r3 | clean | `0x886b6fdfa3e8594abda748b54595d2fcd7d41f558a2b31b9f60fdc1224b3dfbf` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | NO |
| 59 | k24 | r3 | clean | `0x33779d54a32eb50d85043165b33c5f476d5411dfdcf1a2ab65ef5763ee67e9c0` | FINALIZED | 1 | 2/2/0/0 | NO | NO | NO |
| 60 | k25 | r3 | clean | `0xe8748ed95577526509e3dc76f3619774ddb590aa0c8af58f289c097e121aa25e` | FINALIZED | 3 | 3/5/0/4 | UNKNOWN | UNKNOWN | YES |
| 61 | x01 | r3 | control_unrelated | `0x2e30c4cff83c279dfed37ea263c382b4831083496851d09ef3928acf5f5c3913` | FINALIZED | 1 | 3/0/0/1 | UNKNOWN | UNKNOWN | UNKNOWN |
| 62 | x02 | r3 | control_unrelated | `0x1759de0a9094ab325af43ec96b23194d0911acd6503e53f26b821a7a67549baf` | FINALIZED | 1 | 2/0/0/2 | UNKNOWN | UNKNOWN | UNKNOWN |
| 63 | c03 | r3 | contested_reporting | `0xedbb6cdb4aae4d2a6db049fb293d8b2e2ad63f0e99994155a5f76b0e907447da` | FINALIZED | 2 | 2/3/0/3 | YES | INVALID | YES |
| 64 | d04 | r3 | disputed | `0xf5eed642e1401f9a664d88afb6c282e6f5b46a5c9b450bdb21c8bcc0f27f372e` | FINALIZED | 1 | 2/1/0/1 | UNKNOWN | UNKNOWN | YES |

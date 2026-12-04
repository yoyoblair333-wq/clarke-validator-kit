# preflight report: equivalence-benchmark replay

**2 of 17 cells will likely stall or fail to agree (1 STALLS, 1 UNRELIABLE, 1 UNUSABLE, 4 ROTATES, 10 PASSES).**

Network: studionet (shipped data). Contract source SHA-256 `a3c91d1e…`. 24 run(s) per input by default, 408 transactions in total, sent 2026-12-04T02:34Z to 2026-12-04T03:57Z (UTC).

Replay of the benchmark's shipped transactions (`research/equivalence-benchmark/data/tx/`) through preflight's verdict engine; nothing was sent. Each row is one task x principle cell of 24 runs, pooled over that task's inputs (1 to 4), so "distinct accepted outputs" counts across inputs. The six deployments are in `data/deployments.json` there.

## Summary

| Input | Method | Verdict | Agreed in round 1 | Accepted | Mean rounds | Idle seats | Distinct accepted outputs | Decided, median s | Fee, mean ×10¹² |
|---|---|---|---|---|---|---|---|---|---|
| classify / comparative | `classify` | ↻ ROTATES | 22/24 [74–98%] | 24/24 | 1.08 | 39% | 3 | 13.5 | 85.2 |
| classify / noncomparative | `classify` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 44% | 4 | 10.2 | 78.7 |
| classify / strict | `classify` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 41% | 3 | 8.6 | 78.7 |
| extract / comparative | `extract` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 38% | 3 | 11.5 | 79.2 |
| extract / custom | `extract` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 41% | 3 | 8.7 | 79.2 |
| extract / noncomparative | `extract` | ! UNUSABLE | 24/24 [86–100%] | 24/24 | 1.00 | 40% | 4 | 9.3 | 79.2 |
| extract / strict | `extract` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 45% | 3 | 8.9 | 79.2 |
| extract / strict_canonical | `extract` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 46% | 3 | 7.9 | 78.7 |
| price / comparative | `price` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 45% | 23 | 6.9 | 78.7 |
| price / custom | `price` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 38% | 23 | 4.3 | 78.7 |
| price / noncomparative | `price` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 36% | 24 | 10.0 | 78.7 |
| price / strict | `price` | ↻ ROTATES | 18/24 [55–88%] | 24/24 | 1.29 | 31% | 22 | 4.5 | 101.6 |
| price / strict_canonical | `price` | ✓ PASSES | 24/24 [86–100%] | 24/24 | 1.00 | 31% | 8 | 4.1 | 78.7 |
| summarize / comparative | `summarize` | ✕ UNRELIABLE | 19/24 [60–91%] | 23/24 | 1.50 | 28% | 22 | 27.5 | 119.5 |
| summarize / custom | `summarize` | ↻ ROTATES | 19/24 [60–91%] | 24/24 | 1.25 | 38% | 23 | 8.6 | 102.0 |
| summarize / noncomparative | `summarize` | ↻ ROTATES | 20/24 [64–93%] | 24/24 | 1.17 | 39% | 24 | 18.7 | 92.8 |
| summarize / strict | `summarize` | ✕ STALLS | 0/24 [0–14%] | 0/24 | 4.00 | 43% | 0 | 92.4 | 318.6 |

Brackets are 95% Wilson intervals: with a few runs per input they are wide, so read a clean result as "no problem seen", not as proof. Idle seats are validator seats that had not voted when the round was decided.

![Outcome of every run, per input](chart.svg)

## Static findings

No risky pattern found by `preflight lint`.

## ↻ classify / comparative: ROTATES

**Agrees, but sometimes needs a new leader: 22 of 24 runs agreed in round 1, the rest needed a new leader (mean 1.08 rounds). Likely cause: an LLM judge disagreeing with itself across models.**

- Method `classify`, arguments `["comparative"]`
- Principles in this method: `prompt_comparative`
- Outcomes: accepted 24; rounds used: mean 1.08, max 2
- Validator seats over all rounds: 55 agree, 7 disagree, 41 idle, 1 timeout (39% idle)
- Decided in a median 13.5 s (p90 25.4 s); finalized in a median 53.5 s; fee 85.2 ×10¹² base units on average (1.1 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 12× `"billing"`
- 7× `"technical"`
- 6× `"account"`
- 1× `"invalid"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 15 | 1 | 10 | 0 |
| `deepseek-v4.1-flash-1017` | 3 | 2 | 3 | 0 |
| `gemini-3.5-flash-lite` | 2 | 1 | 3 | 0 |
| `gemma-4-31b-it` | 2 | 1 | 0 | 0 |
| `glm-5.3` | 1 | 0 | 3 | 0 |
| `gpt-6.1-sol` | 16 | 0 | 9 | 0 |
| `gpt-oss-120b` | 4 | 1 | 1 | 0 |
| `grok-4.3` | 0 | 1 | 3 | 0 |
| `kimi-k2.7-code` | 5 | 0 | 5 | 0 |
| `minimax-m3` | 3 | 0 | 2 | 1 |
| `mistral-large-2512` | 2 | 0 | 2 | 0 |
| `qwen3.8-27b` | 2 | 0 | 0 | 0 |

What to change:

1. PF108: Check what you can in code with gl.vm.run_nondet (median 8.6 s against 27.5 s in the benchmark); if you keep an LLM judge, non-comparative was faster here. Evidence: research/equivalence-benchmark/README.md, section 4, point 5.

Transactions: [`0x0073349f…`](https://explorer-studio.genlayer.com/tx/0x0073349fccfbbcc774723c5efc62b242974f55a29665d34386702797d94b18e3), [`0x34c4586c…`](https://explorer-studio.genlayer.com/tx/0x34c4586cd46a96482b3a3a4dd19c90bdc2d8fe782423990fb86dc30dce3303c2), [`0x16378863…`](https://explorer-studio.genlayer.com/tx/0x16378863988213997c26e001a4e1a2cefa09aff8cd0e9f30cecc577bec466c25), [`0xec136aba…`](https://explorer-studio.genlayer.com/tx/0xec136abacdb813a12b9971a82bd5abafa54f1acd4214044734c3fd88a5d6f16b), [`0x6cce71da…`](https://explorer-studio.genlayer.com/tx/0x6cce71da3f7a560bcfd6c13719eac0f5967d46a966a302ee4354e259d8ee8292), [`0xed7cd018…`](https://explorer-studio.genlayer.com/tx/0xed7cd018b85ff96d39d9de520b8bd2e0f47a0287130a62803fa8138d3aa34ab4), [`0x994a3333…`](https://explorer-studio.genlayer.com/tx/0x994a3333c70ba0cf748f3de64875208b73f26f7f7bec41f385dee26dfcb062e3), [`0xdc7b58b2…`](https://explorer-studio.genlayer.com/tx/0xdc7b58b29a17dd9723595e155280da9e814c4de2e4f87f9c4e9ee6ac10861cd1), [`0x5f52a275…`](https://explorer-studio.genlayer.com/tx/0x5f52a275524baa8b15ef5d778a495b07030b1f5647e47493334b4ad70d61d916), [`0x0d482622…`](https://explorer-studio.genlayer.com/tx/0x0d48262219596cacb9c801b3f2c718c8a95d3c5a6e126f48584175bbeca8a0ab), [`0x57ab5588…`](https://explorer-studio.genlayer.com/tx/0x57ab55882f0ce3015be68162b88e32effad2fdc05c577892dd12b32220929a0e), [`0xc77e0cea…`](https://explorer-studio.genlayer.com/tx/0xc77e0ceabea2f62f654bf1abbb0fc5ebf23301f1f2a551f191fa3006295d6646), [`0x3e5baf8c…`](https://explorer-studio.genlayer.com/tx/0x3e5baf8c105f7c1ecf8ba29d3fa2a9d83c5ebd7d59db0f7a8b678f32271f0b3d), [`0xc6798d66…`](https://explorer-studio.genlayer.com/tx/0xc6798d660fae0e24d99e0619cb212ec7f4281a9e191cb2e4755efba90d20454f), [`0xfd6c8d93…`](https://explorer-studio.genlayer.com/tx/0xfd6c8d93950e0dc66c02ae7c4ea5ca09de3d7df1708d2a05acaf1f7960ad28aa), [`0x890b64bc…`](https://explorer-studio.genlayer.com/tx/0x890b64bcd009e6f2694e4c1dd9b590e374024388856445c5b6a18428d27bdf0e), [`0x5ca34a83…`](https://explorer-studio.genlayer.com/tx/0x5ca34a83f63bc789cb9ae6df8fb098ec8322d416e6de497fca33e1287c8c35a4), [`0xe117dc9a…`](https://explorer-studio.genlayer.com/tx/0xe117dc9a2570d27e5055c525e295b8b693081a679c9acbb125c0cc9e7bbce119), [`0x6c8087da…`](https://explorer-studio.genlayer.com/tx/0x6c8087daf933cc0c1fd5ee52256f85be5443090c581bad26ff492324bbb985ad), [`0xcb09beac…`](https://explorer-studio.genlayer.com/tx/0xcb09beac2a2596d0fdcf32d963ac728641bc46650c78ba70df731ac1eb49bd1b), [`0xde436808…`](https://explorer-studio.genlayer.com/tx/0xde436808ce4558ef90899e4c9d2e011cc36af7f0c6ee55784af201b54839ca65), [`0x16a4048a…`](https://explorer-studio.genlayer.com/tx/0x16a4048a8aba7dabb6ee25a5da94aee41f36bb3ba7f992c5f1bd375b68d2ca5e), [`0x9929f8bb…`](https://explorer-studio.genlayer.com/tx/0x9929f8bbf9eff7f313dc7f1b19610f9b1ff87166080f675ee04a56c4c07ff5eb), [`0x2b5d56fc…`](https://explorer-studio.genlayer.com/tx/0x2b5d56fc8a5fd25f7a084b1a3e2d257ca2126d1474ae1d40a109f3de1ed457f1)

## ✓ classify / noncomparative: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `classify`, arguments `["noncomparative"]`
- Principles in this method: `prompt_non_comparative`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 51 agree, 3 disagree, 42 idle, 0 timeout (44% idle)
- Decided in a median 10.2 s (p90 16.0 s); finalized in a median 46.7 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 11× `"billing"`
- 7× `"technical"`
- 5× `"account"`
- 1× `"shipping"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 7 | 0 | 8 | 0 |
| `deepseek-v4.1-flash-1017` | 5 | 0 | 3 | 0 |
| `gemini-3.5-flash-lite` | 11 | 0 | 4 | 0 |
| `gemma-4-31b-it` | 2 | 0 | 2 | 0 |
| `glm-5.3` | 3 | 0 | 2 | 0 |
| `gpt-6.1-sol` | 13 | 0 | 13 | 0 |
| `gpt-oss-120b` | 2 | 1 | 1 | 0 |
| `grok-4.3` | 2 | 0 | 2 | 0 |
| `kimi-k2.7-code` | 0 | 0 | 3 | 0 |
| `minimax-m3` | 2 | 2 | 2 | 0 |
| `mistral-large-2512` | 3 | 0 | 1 | 0 |
| `qwen3.8-27b` | 1 | 0 | 1 | 0 |

Transactions: [`0x6c407e14…`](https://explorer-studio.genlayer.com/tx/0x6c407e14568d3916c73ca9227673a291707db9a54b8fe123738b13a6265ff8c9), [`0xcee80097…`](https://explorer-studio.genlayer.com/tx/0xcee80097c01794f4df5195b8eaef566e0832ed72576dd2f470a58dd7a143bc82), [`0xa8442e8b…`](https://explorer-studio.genlayer.com/tx/0xa8442e8bcf2dd3c4838d445f1bce3e164629b8e3c6d35c406f3c9aa37d37cef8), [`0xf123a8d7…`](https://explorer-studio.genlayer.com/tx/0xf123a8d77e06795a12d3ab432104a834c37e2fa68e18f1ab4af3510894232976), [`0x7d37696a…`](https://explorer-studio.genlayer.com/tx/0x7d37696a5fc08058db50ca583f2743e71b886e18d8dea943fac48365375ed5ed), [`0xb7791cbd…`](https://explorer-studio.genlayer.com/tx/0xb7791cbd6cee549d60d87fd71d84161e714a0166289eb7ebb95b6c797b95634a), [`0xcc587420…`](https://explorer-studio.genlayer.com/tx/0xcc5874202b451c8e536d794ca46b156994625e268c1535d59172fae03a888138), [`0xfd6beca1…`](https://explorer-studio.genlayer.com/tx/0xfd6beca1211df2022dc38f8c7abe097eeb385cb3cb49b727ea6f2ad29f44aca1), [`0x2cd04049…`](https://explorer-studio.genlayer.com/tx/0x2cd040491ba7dd1f66e8ca38e123392ea1f6bec09ac6868e0ab88c6fb86d4b53), [`0xe8c25432…`](https://explorer-studio.genlayer.com/tx/0xe8c254329672b0f4281ea233e0e322e421b5aec610dae5c8f35000ca9d534a05), [`0x0bbb7b3e…`](https://explorer-studio.genlayer.com/tx/0x0bbb7b3e364bb921c22a7bdd4eb338bd9433c610036c4db68b55e47943fdf5ad), [`0xa1bb8de2…`](https://explorer-studio.genlayer.com/tx/0xa1bb8de2f42012c7bf0ff9d8392e9a9134fa7fb0511405ca671809e5b4a18027), [`0x6b44dd87…`](https://explorer-studio.genlayer.com/tx/0x6b44dd87a85544efea8256d8b203e2357b1fe96236ae0b2fad2e4348ef836fc7), [`0xa5e9f5fd…`](https://explorer-studio.genlayer.com/tx/0xa5e9f5fd2bfeb5def6c915444dc57d0ee209b9d7eeb5a7b157bf2f767888b770), [`0xefb0129d…`](https://explorer-studio.genlayer.com/tx/0xefb0129d4e306aad2f5374c2dbe4b16d8e497acd55f9a022abb703d37f7c12f1), [`0xddd76323…`](https://explorer-studio.genlayer.com/tx/0xddd7632376623c88bb84fe767f7281b312d2e96a96307b9072dc03861dcd0d22), [`0xc60b428b…`](https://explorer-studio.genlayer.com/tx/0xc60b428bc3583acbf36f7d4aecf5824efbe678f5eff7ddf773644ac33bb0995f), [`0x162432d4…`](https://explorer-studio.genlayer.com/tx/0x162432d43b30250e8d48548d8ce584451b52a05cb22a07da10ad96252cfeefb9), [`0x578fd718…`](https://explorer-studio.genlayer.com/tx/0x578fd718c2905e37c27e7ed2e67a8191211fdc51627a80d486ab080815e54db8), [`0x3d61cbc7…`](https://explorer-studio.genlayer.com/tx/0x3d61cbc7224f06f1bf32b8e391aa466f749114d9d814252db63b2caa110155cc), [`0x3350b390…`](https://explorer-studio.genlayer.com/tx/0x3350b390aea219c2a6e92e9d58b159e181cf2808f10a3e2dfbb97156c7fee191), [`0xc2c410f9…`](https://explorer-studio.genlayer.com/tx/0xc2c410f9ba2439646123a441b451d20acab81a70815ccf79a46ed4531887543d), [`0x40e28993…`](https://explorer-studio.genlayer.com/tx/0x40e28993971280d93dc6d573b6b9d5df844130b792815abcec568f65ab5f3772), [`0x5f48b715…`](https://explorer-studio.genlayer.com/tx/0x5f48b715e36126aa67b34f6b89fe2ddf29993d12e75661b34a0ba1fbf0caef3e)

## ✓ classify / strict: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `classify`, arguments `["strict"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 53 agree, 3 disagree, 39 idle, 1 timeout (41% idle)
- Decided in a median 8.6 s (p90 15.4 s); finalized in a median 42.5 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 12× `"billing"`
- 6× `"account"`
- 6× `"technical"`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 11 | 0 | 6 | 1 |
| `deepseek-v4.1-flash-1017` | 7 | 0 | 2 | 0 |
| `gemini-3.5-flash-lite` | 2 | 2 | 6 | 0 |
| `gemma-4-31b-it` | 10 | 1 | 2 | 0 |
| `glm-5.3` | 2 | 0 | 2 | 0 |
| `gpt-6.1-sol` | 10 | 0 | 9 | 0 |
| `gpt-oss-120b` | 1 | 0 | 1 | 0 |
| `grok-4.3` | 1 | 0 | 4 | 0 |
| `kimi-k2.7-code` | 2 | 0 | 1 | 0 |
| `minimax-m3` | 2 | 0 | 3 | 0 |
| `mistral-large-2512` | 2 | 0 | 1 | 0 |
| `qwen3.8-27b` | 3 | 0 | 2 | 0 |

What to change:

1. The labels are already canonical, so the split is about meaning: different models read this input differently. Settle ties in the prompt (an order of preference between labels, or a rule for mixed cases) so every model lands on one answer, or accept that such inputs cost extra rounds.

Transactions: [`0xf021743b…`](https://explorer-studio.genlayer.com/tx/0xf021743b6b65654d5db450418c35682383422a212447828fad8e45f3a9da0b29), [`0x15927456…`](https://explorer-studio.genlayer.com/tx/0x1592745696e2f524df26b72818e12f84ccee146721679bbb6240d51958daab54), [`0x034f4e3c…`](https://explorer-studio.genlayer.com/tx/0x034f4e3ce079ae4e9db01d3047a8db841419f53fcb04c5d42aefccb97061fc4f), [`0xff54253d…`](https://explorer-studio.genlayer.com/tx/0xff54253d409aa211e8dd1359b26bf1e11d79a4d124b0381b3cc55f1ce2dcc3c6), [`0x7327c088…`](https://explorer-studio.genlayer.com/tx/0x7327c08823a726cfd2a39c91003e0ea936c6842105646d4634a9c4948395a88e), [`0xdf023452…`](https://explorer-studio.genlayer.com/tx/0xdf02345286bdb65a92eb58dd4548677cde55f271264ed7a666e017f3e160fe0f), [`0x4a627a70…`](https://explorer-studio.genlayer.com/tx/0x4a627a708feb2c4f71b9338824a440727897149f11c36228e28c7f43dbe7a598), [`0x90eb9834…`](https://explorer-studio.genlayer.com/tx/0x90eb98340bd91d3633a99b3d93e0af33ca3f96ec6ce039d65a025970cd52cfc9), [`0x633ae629…`](https://explorer-studio.genlayer.com/tx/0x633ae629b645698bc6ebb71bad9095c69ef01cbfd2233af08435d240788b7b05), [`0x122ea52c…`](https://explorer-studio.genlayer.com/tx/0x122ea52cb6798eb8c097bd076548f632cdff25038ba3a73aa589ef579ca5f304), [`0xa1fbf1ef…`](https://explorer-studio.genlayer.com/tx/0xa1fbf1efe6853ab707a5ca84e35b4b1abbff11bd8df0a58757f605a4bd700e9b), [`0xce8f1738…`](https://explorer-studio.genlayer.com/tx/0xce8f1738a8fa086df0c82b4293360cfb8d165fc84f107f74b81616dd4ba421ce), [`0x047b0444…`](https://explorer-studio.genlayer.com/tx/0x047b044466c1f186b8750e0f342d4cd23623fb9b043883cbbaadb9b28a8bc1f3), [`0x710919ed…`](https://explorer-studio.genlayer.com/tx/0x710919ed1d1d4b27f1b1cfc2123671a47ce085e999bec4ba72bd01d7e14eeccc), [`0x96c431a1…`](https://explorer-studio.genlayer.com/tx/0x96c431a108dfde2d04de652dd729080c28e8d8b08a94eabe7ec58afce13d55a8), [`0xeee3e6d9…`](https://explorer-studio.genlayer.com/tx/0xeee3e6d9e67175711a585f28bb78fdf9f39d4fea9fb7bcb53777f49147b5fedc), [`0xf5fb771e…`](https://explorer-studio.genlayer.com/tx/0xf5fb771ed92b84e0d8822931aa91523712b6ccc7a3b46a2b2b12be408f70448f), [`0x57283a5e…`](https://explorer-studio.genlayer.com/tx/0x57283a5ee0b30acf284b9a249add017836f7ac510b2ee892dfdc7e4655b65104), [`0xeb7d983b…`](https://explorer-studio.genlayer.com/tx/0xeb7d983b00758b37f7c6693afa994ad6bdcd83d90f11cb78249ddbfff35fda3d), [`0x9a4f7d2e…`](https://explorer-studio.genlayer.com/tx/0x9a4f7d2e54f89d370d83b1d55351f00810ec3386ba09f8f58f32efec8d328d22), [`0x1b64f908…`](https://explorer-studio.genlayer.com/tx/0x1b64f908438ef1633465c7f54eec79007cf53fa10b3b952558903a966d6c030c), [`0x06b35192…`](https://explorer-studio.genlayer.com/tx/0x06b35192b033c71fdbdad1d1023651721e648c45694dc4b6db136756a7453ada), [`0x88067f36…`](https://explorer-studio.genlayer.com/tx/0x88067f360d6d542546710f7f7f9589388fd6219b833fce76b562c7c44522dcf3), [`0xaf8e3c42…`](https://explorer-studio.genlayer.com/tx/0xaf8e3c42f16e180d05db6d43add8b9ab4fd1ea7cf3d59c4710270d6b85fd96c3)

## ✓ extract / comparative: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `extract`, arguments `["comparative"]`
- Principles in this method: `prompt_comparative`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 56 agree, 1 disagree, 36 idle, 3 timeout (38% idle)
- Decided in a median 11.5 s (p90 15.6 s); finalized in a median 43.6 s; fee 79.2 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 8× `{"days": 60, "quote": "The Customer may terminate the Services for convenience upon sixty (60) days prior written notice to the Provider."}`
- 8× `{"days": 90, "quote": "Either party may end this agreement for any reason by providing 90 days advance written notice, provided that no notice may be given dur…`
- 8× `{"days": 30, "quote": "Either party may terminate this Agreement by giving the other party 30 days' written notice."}`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 10 | 0 | 8 | 0 |
| `deepseek-v4.1-flash-1017` | 6 | 0 | 1 | 0 |
| `gemini-3.5-flash-lite` | 8 | 0 | 7 | 0 |
| `gemma-4-31b-it` | 5 | 0 | 0 | 0 |
| `glm-5.3` | 0 | 0 | 2 | 0 |
| `gpt-6.1-sol` | 9 | 0 | 11 | 0 |
| `gpt-oss-120b` | 1 | 1 | 0 | 0 |
| `grok-4.3` | 0 | 0 | 2 | 0 |
| `kimi-k2.7-code` | 6 | 0 | 2 | 0 |
| `minimax-m3` | 1 | 0 | 1 | 3 |
| `mistral-large-2512` | 7 | 0 | 0 | 0 |
| `qwen3.8-27b` | 3 | 0 | 2 | 0 |

Transactions: [`0xe2e11a28…`](https://explorer-studio.genlayer.com/tx/0xe2e11a289e995bc0b30127cc6522977b78c092dcf5b2ee299f62414abb8cf1d0), [`0x23aa5749…`](https://explorer-studio.genlayer.com/tx/0x23aa574953a6eae4fb9bc63221b481f825918064f5c298b9dc6fe4f75d3aac72), [`0x958bd683…`](https://explorer-studio.genlayer.com/tx/0x958bd683eeb8ede9b457c5ed0641d9adbc59e5982001509d9598c01072da77ee), [`0x36a55f76…`](https://explorer-studio.genlayer.com/tx/0x36a55f76b809d885c16607853c1e15702e7a756a6099cf6aac2a1c58cf4f86ce), [`0x776fe6e4…`](https://explorer-studio.genlayer.com/tx/0x776fe6e40d2f5bdd1f6d0ecbb630cae1d0e976e87b1ed2ab6fc82c54af3d8380), [`0x4ee4b9db…`](https://explorer-studio.genlayer.com/tx/0x4ee4b9db1c4f4ee60028ff3effb3df8cf76f80cd955cd7fd6da7b96171817038), [`0x78f418cf…`](https://explorer-studio.genlayer.com/tx/0x78f418cff1a276e4b850a5e405788648e57b7706854752a55a6d0c2d53a3c0ef), [`0xfc34e819…`](https://explorer-studio.genlayer.com/tx/0xfc34e81979d456b5c56563478c2abebeba5a8a610051f507075479c49e20b394), [`0x9c2143ed…`](https://explorer-studio.genlayer.com/tx/0x9c2143edd59496483d460bbde02b41c4250104181ab586c9dc0cd70d75b8aa31), [`0x5bcb32c3…`](https://explorer-studio.genlayer.com/tx/0x5bcb32c39ec8f48243df7a6f9a2f7a61aff8def10f31b3306e9e238fd20a758b), [`0x4fc7fc98…`](https://explorer-studio.genlayer.com/tx/0x4fc7fc983fad6547cddf60911c621e996954631c5871860e8eab04679475fe0b), [`0x2f5599b4…`](https://explorer-studio.genlayer.com/tx/0x2f5599b4d69999bc945cfdc914b21ef25a49922c12d60fbc6f906c124a848bbe), [`0x8b5e273d…`](https://explorer-studio.genlayer.com/tx/0x8b5e273dd4b985a6aa08933b127c7f7ebf3b8d239b13fc5426cefadcf1ea4c2f), [`0x36dedab0…`](https://explorer-studio.genlayer.com/tx/0x36dedab096cb0ce1055d0a002c15423689626b6e3bf053cd1ffc9e3e2a460cdd), [`0x2a0953a9…`](https://explorer-studio.genlayer.com/tx/0x2a0953a983b9426e4df02d33f26f9f84bcd4e01f91aa21a9dca286be840b2d0d), [`0x0395c76b…`](https://explorer-studio.genlayer.com/tx/0x0395c76b7ea08bbd4d2d927d27f2546068e042174d37dac1f7d5d699ddb0f8a2), [`0xadf35f3c…`](https://explorer-studio.genlayer.com/tx/0xadf35f3cfa6aae6602bc656c9081302729e2c896247146ed6fcdfb67dacba0ef), [`0x0a4568ec…`](https://explorer-studio.genlayer.com/tx/0x0a4568ec259d60d61c610a55b10c0459fd04fa75b25305642970631e99206ee6), [`0x96f6ce58…`](https://explorer-studio.genlayer.com/tx/0x96f6ce587ae1da7dcf903eac5a933e2cae14ecf76754e230816e84fb75675242), [`0xdfb5600e…`](https://explorer-studio.genlayer.com/tx/0xdfb5600eca244b1b91fe12b7549105c59bb9d829374050e13b26cff9be809ef9), [`0x0ff7caa7…`](https://explorer-studio.genlayer.com/tx/0x0ff7caa7dd56fb7fd404cf0b2d38bfcc8f597ddb75da7f059d4e60c7c28ff2c2), [`0xebf151ce…`](https://explorer-studio.genlayer.com/tx/0xebf151ce31b5273151fdf1125c174bc49670fb3db46f11df8a7ef6f780378e60), [`0xd3b2b91d…`](https://explorer-studio.genlayer.com/tx/0xd3b2b91d3cee4839b2b77fa21c21520e64268f23465ecf6dae345e51a29c27d5), [`0x3d49c2f5…`](https://explorer-studio.genlayer.com/tx/0x3d49c2f597fd1ce634e5f7f3a5d4e8aa26ebc804b965867990766b79e7df5248)

## ✓ extract / custom: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `extract`, arguments `["custom"]`
- Principles in this method: `run_nondet`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 56 agree, 1 disagree, 39 idle, 0 timeout (41% idle)
- Decided in a median 8.7 s (p90 15.0 s); finalized in a median 46.6 s; fee 79.2 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 8× `{"days": 60, "quote": "The Customer may terminate the Services for convenience upon sixty (60) days prior written notice to the Provider."}`
- 8× `{"days": 90, "quote": "Either party may end this agreement for any reason by providing 90 days advance written notice, provided that no notice may be given dur…`
- 8× `{"days": 30, "quote": "Either party may terminate this Agreement by giving the other party 30 days' written notice."}`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 6 | 0 | 4 | 0 |
| `deepseek-v4.1-flash-1017` | 1 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 11 | 0 | 7 | 0 |
| `gemma-4-31b-it` | 4 | 0 | 1 | 0 |
| `glm-5.3` | 3 | 0 | 4 | 0 |
| `gpt-6.1-sol` | 12 | 0 | 16 | 0 |
| `gpt-oss-120b` | 6 | 1 | 0 | 0 |
| `grok-4.3` | 1 | 0 | 1 | 0 |
| `kimi-k2.7-code` | 4 | 0 | 2 | 0 |
| `minimax-m3` | 1 | 0 | 2 | 0 |
| `mistral-large-2512` | 4 | 0 | 1 | 0 |
| `qwen3.8-27b` | 3 | 0 | 1 | 0 |

Transactions: [`0x3f3603a2…`](https://explorer-studio.genlayer.com/tx/0x3f3603a2d44b7f20a490626a9c8cc9dac479340159f15b5592d828a1f92113a6), [`0x5cf2f038…`](https://explorer-studio.genlayer.com/tx/0x5cf2f038192f7167b888855b62820ac0d7c1ad7268903d43573852d20e2a15f7), [`0x70ac7835…`](https://explorer-studio.genlayer.com/tx/0x70ac7835d08e096447644f2f6e6a0ac14306f71258ebacb390835d0d5b7fa15d), [`0xbea21f5f…`](https://explorer-studio.genlayer.com/tx/0xbea21f5f0b77dc7b597c273890a3aec2f7fdfd459265bec37adecb910aa75af2), [`0x73a3f6a0…`](https://explorer-studio.genlayer.com/tx/0x73a3f6a0e0e5a92489d0b96db28c898bd4c4f9f805b742ca4fc41220a09dd3be), [`0x30789491…`](https://explorer-studio.genlayer.com/tx/0x307894910d3589970fd6637a7f0266974061ff463e21a241b4091917dfc9c663), [`0x379793e0…`](https://explorer-studio.genlayer.com/tx/0x379793e02e5a67e7db14ac9f531cfa33f0541c5fa5ee953fe78ae236281e25d6), [`0xc7b18c8a…`](https://explorer-studio.genlayer.com/tx/0xc7b18c8ab3f36c7ad54a8a71497d0c0da5806b18c0680697f7c3f2918c9fc0de), [`0xf4eb494e…`](https://explorer-studio.genlayer.com/tx/0xf4eb494e198bdff0c6e7440ce067344f9eadb116eff7e6217ab3b0ddc5cec9f4), [`0x2344846b…`](https://explorer-studio.genlayer.com/tx/0x2344846b08a25801f12fcde18dbf3c4a6637e8c3ea22ac7104a91152d4cce195), [`0xb995b17f…`](https://explorer-studio.genlayer.com/tx/0xb995b17fbb372eea6109ce783f38c15460fe17f82f89a970b9d4cdba36483b62), [`0x343ddccb…`](https://explorer-studio.genlayer.com/tx/0x343ddccb4d89c97c22b6e7991c86df64d1d824f92799bffba4e6564e352f7033), [`0xd98252ca…`](https://explorer-studio.genlayer.com/tx/0xd98252ca2b512150cf31d41c551642b7e43ac08e6d5944c21b25fd6f308f7a3f), [`0x40811481…`](https://explorer-studio.genlayer.com/tx/0x408114818dcbf24269a35df3612e35968a1de3d9bad783ed6e861131985fe4ad), [`0xfc19be83…`](https://explorer-studio.genlayer.com/tx/0xfc19be8306f9703af1c98ec0ca49d922126203cbfe799e28926ccd01a26488ef), [`0xf56d177e…`](https://explorer-studio.genlayer.com/tx/0xf56d177e1f81b756d698088792c1e323a656f3a5e56e469a119f04a2cc1641fc), [`0x50243363…`](https://explorer-studio.genlayer.com/tx/0x5024336396151b1a62ffea7bd52b2d327d90c7ea3840ac74e50c9ac83e68ed0d), [`0xbd7cbfeb…`](https://explorer-studio.genlayer.com/tx/0xbd7cbfeb13f01d16ae817c7d17a310cb43831b37dbd4bc41a87b81d079b4ab63), [`0x2e54d6b1…`](https://explorer-studio.genlayer.com/tx/0x2e54d6b1a13a191531591810ca2bd892bd507a2173547c8a5e6581771c966299), [`0x1e231c9f…`](https://explorer-studio.genlayer.com/tx/0x1e231c9fbbfa2b204f8922ff3043bf61defb0f1653877d1f3c1f7d4c33aad363), [`0xdab6b520…`](https://explorer-studio.genlayer.com/tx/0xdab6b5200ac94a201ba726cb848fdada668bcd4ef6ea2c800853f1c83272a55f), [`0x1a613413…`](https://explorer-studio.genlayer.com/tx/0x1a613413fed0ab260c96286d918ca4d1c61a7c8b2be2552971ee7074b7cf6b56), [`0x56742d82…`](https://explorer-studio.genlayer.com/tx/0x56742d82f3192ed5142cf9009a3b48489b5fa6294dd772a30631c88ec1a152a7), [`0x30a26c3e…`](https://explorer-studio.genlayer.com/tx/0x30a26c3e6bcd1b20b16456ab950bdd2b20e4b961aaa00ae71074b6f76e075078)

## ! extract / noncomparative: UNUSABLE

**Agrees, but on output the contract cannot use: 24 of 24 runs agreed in round 1, 1 accepted output(s) were empty or held leaked model reasoning.**

- Method `extract`, arguments `["noncomparative"]`
- Principles in this method: `prompt_non_comparative`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 54 agree, 4 disagree, 38 idle, 0 timeout (40% idle)
- Decided in a median 9.3 s (p90 18.7 s); finalized in a median 41.0 s; fee 79.2 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 8× `{"days": 60, "quote": "The Customer may terminate the Services for convenience upon sixty (60) days prior written notice to the Provider."}`
- 8× `{"days": 30, "quote": "Either party may terminate this Agreement by giving the other party 30 days' written notice."}`
- 7× `{"days": 90, "quote": "Either party may end this agreement for any reason by providing 90 days advance written notice, provided that no notice may be given dur…`
- 1× `{"days": -1, "quote": "exact sentence. Need identify sentence: \"Either party may end this agreement for any reason by providing 90 days advance written notice…`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 11 | 4 | 5 | 0 |
| `deepseek-v4.1-flash-1017` | 4 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 9 | 0 | 7 | 0 |
| `gemma-4-31b-it` | 3 | 0 | 2 | 0 |
| `glm-5.3` | 2 | 0 | 3 | 0 |
| `gpt-6.1-sol` | 10 | 0 | 14 | 0 |
| `gpt-oss-120b` | 5 | 0 | 1 | 0 |
| `grok-4.3` | 1 | 0 | 0 | 0 |
| `kimi-k2.7-code` | 3 | 0 | 2 | 0 |
| `minimax-m3` | 1 | 0 | 3 | 0 |
| `mistral-large-2512` | 4 | 0 | 1 | 0 |
| `qwen3.8-27b` | 1 | 0 | 0 | 0 |

What to change:

1. PF105: Parse and validate the accepted output in deterministic code before you return or store it (type, length, allowed values, strip any '<think>' block). Consensus means the judges agreed on meaning, not on format. Evidence: research/equivalence-benchmark/README.md, section 4, point 3.

Transactions: [`0x9a2cd85a…`](https://explorer-studio.genlayer.com/tx/0x9a2cd85a57eee23bd360feeea129113cca96905acc69a816a3bbcf478e620a80), [`0x0420d0d5…`](https://explorer-studio.genlayer.com/tx/0x0420d0d53ac7a23cffb2968337a5b0ddf0cd7682cf485c60ca470828ce0f088d), [`0xa6dec769…`](https://explorer-studio.genlayer.com/tx/0xa6dec769fa79e32abb12fdbfd28050920383da34e496bb7c30e8a98a95dbd4e8), [`0x2e2799a8…`](https://explorer-studio.genlayer.com/tx/0x2e2799a88580f422514e6a2145699410c69f41642b082c086d5ff65641cb3143), [`0xafdc1d23…`](https://explorer-studio.genlayer.com/tx/0xafdc1d233b9c67d15c1a9e46ff71d23825d7bda1baa8c44b43f0a11749051ef9), [`0xca0a9da4…`](https://explorer-studio.genlayer.com/tx/0xca0a9da4da6b87a718edd6b103ea86ba17963f50441791eb4dc1c9672dcdd2c0), [`0x3aac6b23…`](https://explorer-studio.genlayer.com/tx/0x3aac6b23646cb2a0349263272707555ba992d2a996ad2d16457339b856ef57bd), [`0x703fd794…`](https://explorer-studio.genlayer.com/tx/0x703fd794b9f2aea0bb07eafea55985d2ee152f89932b098a44f70b88264c946c), [`0x71478060…`](https://explorer-studio.genlayer.com/tx/0x7147806081f0ee0b5011b98ec396341a60259fc2f932308fde85c200c73f666d), [`0x7b1bea47…`](https://explorer-studio.genlayer.com/tx/0x7b1bea47e3cd4b203fd1f8d5d4c8444c06310220ee77b8228a81476e5c08016f), [`0xa68b0b8f…`](https://explorer-studio.genlayer.com/tx/0xa68b0b8fe69de41cb84752d9d015029fad05bc5b1c95f4daecd56199ea863325), [`0x2e27f646…`](https://explorer-studio.genlayer.com/tx/0x2e27f6462e8d0567aaf109600bc64510aca76b716b51c6fb647ee98cee5bc61e), [`0x4d3e263e…`](https://explorer-studio.genlayer.com/tx/0x4d3e263e49141bd22a0fdab4b70c652662732dbea61bc10dba6d7b295840e6ae), [`0xd4686a69…`](https://explorer-studio.genlayer.com/tx/0xd4686a690006cf430cb33013f62c13d74d751e02f6cd68bfa81b1a580e61181e), [`0x494e5acb…`](https://explorer-studio.genlayer.com/tx/0x494e5acb58f883b3426c182614949160c1c7d9b37e192c97ad8a59da4b988840), [`0xe6214e2d…`](https://explorer-studio.genlayer.com/tx/0xe6214e2d7dbc300162d3196625951c2d8e4009be35308ba3f5f024c1b772b5d6), [`0x584fad3a…`](https://explorer-studio.genlayer.com/tx/0x584fad3ade4a69ed3027850944524a810084411381b61491bf657f9691787942), [`0x2154462f…`](https://explorer-studio.genlayer.com/tx/0x2154462f9e7ff7ba27b22a4cd361952aac5f40e57ca2a9322d5adef14acd831a), [`0xbfd6443e…`](https://explorer-studio.genlayer.com/tx/0xbfd6443ea3ca53e52cd0ab4171b63d03822395f64e8035c864ac71410cfa956b), [`0x268df568…`](https://explorer-studio.genlayer.com/tx/0x268df568967fdbc9008f0c1847c002f26d40aa12dfbc191c9ec452d1716d537e), [`0x3135571e…`](https://explorer-studio.genlayer.com/tx/0x3135571eed79de8812e1f0a28f58d13024da73430051448fe64c699589e9fedd), [`0xda7866fe…`](https://explorer-studio.genlayer.com/tx/0xda7866fe757749ef52bb8c0413ab7c77d9d1048f62f5aa940da467655a126293), [`0x007d3929…`](https://explorer-studio.genlayer.com/tx/0x007d39294e3ced984c7f9bd69b7863690047e08f5e432f32f4a8f171f2a62dbf), [`0xfe48deb2…`](https://explorer-studio.genlayer.com/tx/0xfe48deb2f7a1d19b99144faa15853ac40d8945cd65fb75da22be7aba545c2c48)

## ✓ extract / strict: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `extract`, arguments `["strict"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 53 agree, 0 disagree, 43 idle, 0 timeout (45% idle)
- Decided in a median 8.9 s (p90 13.4 s); finalized in a median 44.8 s; fee 79.2 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 8× `{"days": 90, "quote": "Either party may end this agreement for any reason by providing 90 days advance written notice, provided that no notice may be given dur…`
- 8× `{"days": 60, "quote": "The Customer may terminate the Services for convenience upon sixty (60) days prior written notice to the Provider."}`
- 8× `{"days": 30, "quote": "Either party may terminate this Agreement by giving the other party 30 days' written notice."}`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 7 | 0 | 4 | 0 |
| `deepseek-v4.1-flash-1017` | 2 | 0 | 2 | 0 |
| `gemini-3.5-flash-lite` | 9 | 0 | 4 | 0 |
| `gemma-4-31b-it` | 2 | 0 | 2 | 0 |
| `glm-5.3` | 6 | 0 | 2 | 0 |
| `gpt-6.1-sol` | 11 | 0 | 12 | 0 |
| `gpt-oss-120b` | 4 | 0 | 1 | 0 |
| `grok-4.3` | 2 | 0 | 6 | 0 |
| `kimi-k2.7-code` | 3 | 0 | 3 | 0 |
| `minimax-m3` | 1 | 0 | 3 | 0 |
| `mistral-large-2512` | 2 | 0 | 1 | 0 |
| `qwen3.8-27b` | 4 | 0 | 3 | 0 |

Transactions: [`0x811ffdf5…`](https://explorer-studio.genlayer.com/tx/0x811ffdf5b15e4909007ddb3b141649b22a4eb9e13ec3d4b903170aa937c87c2b), [`0x095e56c3…`](https://explorer-studio.genlayer.com/tx/0x095e56c360e426054c9e700d5e5936fdb54c15c8113cac7db951a2c6df81055f), [`0x20710bd1…`](https://explorer-studio.genlayer.com/tx/0x20710bd1d09888f59557487bd67643cb176b688027375b1ee08c705eed19eb01), [`0xd38fac8d…`](https://explorer-studio.genlayer.com/tx/0xd38fac8de32449261fc00c0fd0045c08d00f9594bd5344544cb219bcb133a081), [`0x91d0cfb4…`](https://explorer-studio.genlayer.com/tx/0x91d0cfb4aa42e8cf2219ef1fe4bf5042a6206a83c1833959bd7ddae305b9fa1f), [`0x005ae64d…`](https://explorer-studio.genlayer.com/tx/0x005ae64da9c678af0de38d892c934b1d539e46ac7b3f5d442575476c0c96aef3), [`0x956c97f5…`](https://explorer-studio.genlayer.com/tx/0x956c97f5e4139441a2b566d22baa4d1b19cdd43de7ca23fbbe957a82d2d48ea8), [`0xf352d200…`](https://explorer-studio.genlayer.com/tx/0xf352d2000e007cff9e6991dc171a2d53eab2acb62eecebacf284d06b0334f6f3), [`0xd1fe58f1…`](https://explorer-studio.genlayer.com/tx/0xd1fe58f1a42472460f1cbd6c72fe0d621a6a8765c10247c7ef6a14e6e8ee713e), [`0xf566f3a0…`](https://explorer-studio.genlayer.com/tx/0xf566f3a0411a329cdff159e79d2822de40954ae0866f3b1554a3410ba3f6ec64), [`0x42ceda02…`](https://explorer-studio.genlayer.com/tx/0x42ceda028d3521bfb77fb401ea7d1540c70b7e32472eca2f530ad626d26b78c1), [`0xe9593625…`](https://explorer-studio.genlayer.com/tx/0xe9593625e96240f5fda0009fdaee67b9d79e15c569fe32b21ce285628f98d53f), [`0xc83f7a9e…`](https://explorer-studio.genlayer.com/tx/0xc83f7a9ec3a9093cb97504a54d9312e9178250de01e3950e875c5f09b7c7655a), [`0xf8a2d5df…`](https://explorer-studio.genlayer.com/tx/0xf8a2d5df9348b5b8b4920b4f1bd137af1f97d2b8560860a90033147d74b0b735), [`0x7b1b5bb6…`](https://explorer-studio.genlayer.com/tx/0x7b1b5bb6386b691ae0e46f767c06186c5c39628a47b3cd02b6a90ce1077f346a), [`0x4a7b7a6d…`](https://explorer-studio.genlayer.com/tx/0x4a7b7a6d5972d02dc3edf8ee7bd66bdd2cb93bad50184f983de62fc00a1096c0), [`0x6353dc3b…`](https://explorer-studio.genlayer.com/tx/0x6353dc3b33fcf922a23f2952aac082bf9bce93b09c960b8e8bb99f8c0bfe371c), [`0x8d2f2244…`](https://explorer-studio.genlayer.com/tx/0x8d2f22444765c9b8fb28c7e63a37e0163a8aac1b988aa864072af6966c13d147), [`0xd8c2f9cc…`](https://explorer-studio.genlayer.com/tx/0xd8c2f9cc409ac42880c38c5c1bef1c895c5d8d3b8e4f1e1467467ae6a35e74f2), [`0x67bdf4cd…`](https://explorer-studio.genlayer.com/tx/0x67bdf4cde41c1a655d360c3b92fb49239b29737470a417e292de73fc6a8a27ca), [`0x89243238…`](https://explorer-studio.genlayer.com/tx/0x892432388d7192c5f8d87ace71e6f48278eb5c6d6193f15148c80dcd1444c386), [`0xfb21dbbd…`](https://explorer-studio.genlayer.com/tx/0xfb21dbbdfb8d41920e3a909f8f3c97632854a4d04efc521c4e6607cc4bb342aa), [`0x94079d71…`](https://explorer-studio.genlayer.com/tx/0x94079d71f7230d8ff6c280d4765105e9490876a4cdd0a21c4c2e8e70e6e04dc6), [`0xefb78eb4…`](https://explorer-studio.genlayer.com/tx/0xefb78eb49c5ffe8391870ee164689a00518863ab98cd360e076ebb79d315da17)

## ✓ extract / strict_canonical: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `extract`, arguments `["strict_canonical"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 52 agree, 0 disagree, 44 idle, 0 timeout (46% idle)
- Decided in a median 7.9 s (p90 9.6 s); finalized in a median 41.4 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 8× `{"days": 30}`
- 8× `{"days": 60}`
- 8× `{"days": 90}`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 9 | 0 | 10 | 0 |
| `deepseek-v4.1-flash-1017` | 4 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 9 | 0 | 3 | 0 |
| `gemma-4-31b-it` | 3 | 0 | 1 | 0 |
| `glm-5.3` | 3 | 0 | 4 | 0 |
| `gpt-6.1-sol` | 8 | 0 | 14 | 0 |
| `gpt-oss-120b` | 5 | 0 | 1 | 0 |
| `grok-4.3` | 1 | 0 | 3 | 0 |
| `kimi-k2.7-code` | 4 | 0 | 0 | 0 |
| `minimax-m3` | 4 | 0 | 2 | 0 |
| `mistral-large-2512` | 2 | 0 | 4 | 0 |
| `qwen3.8-27b` | 0 | 0 | 2 | 0 |

Transactions: [`0xf52972c6…`](https://explorer-studio.genlayer.com/tx/0xf52972c6cd849ba313877cfdf4d5e76194c0a7e0026806e9406e83801e469c0c), [`0xa4287ec3…`](https://explorer-studio.genlayer.com/tx/0xa4287ec3460d741364776147536362e5d175cb34401f836d449f669d08fc2027), [`0x54c2ca0d…`](https://explorer-studio.genlayer.com/tx/0x54c2ca0d132645b8212fd826e2f0c96622a2f1004ab0206dfef29226dddb19c1), [`0x1b4cc5d7…`](https://explorer-studio.genlayer.com/tx/0x1b4cc5d7fff70210539fea38e9bf5efa24a5d364a9bc33c92f7b0616bcb3afa8), [`0xf8a05ed3…`](https://explorer-studio.genlayer.com/tx/0xf8a05ed31190230879875cfd1f2ddad285541b7abb2af27977da3e1633f542cf), [`0xfe49dafa…`](https://explorer-studio.genlayer.com/tx/0xfe49dafa88a38bf75d3676391b7a95cec2bfdb137f44f825c019367c6860e493), [`0x0cf7520a…`](https://explorer-studio.genlayer.com/tx/0x0cf7520a0a579a65f7c5c60ac9e16a9479f9f8203d02da4a50cbff8c762404d0), [`0x7ce38778…`](https://explorer-studio.genlayer.com/tx/0x7ce38778602b8de485bd992a07f304ae8d7a212017c1932f38aeb0afdef698e9), [`0x90344580…`](https://explorer-studio.genlayer.com/tx/0x90344580f3e2facf54c19e01c530110fa71690ebc8175663a46de518e71a5a0a), [`0x4a0cb043…`](https://explorer-studio.genlayer.com/tx/0x4a0cb043f85870ab262b68a7842d9fef2fad4f7d8f31dfe6634e30bec26c75f0), [`0x36b97712…`](https://explorer-studio.genlayer.com/tx/0x36b977126a9bc2200b49aca7f46b4530fea8bf17715ff14ef9422d8da15f5ab1), [`0x9ddf0500…`](https://explorer-studio.genlayer.com/tx/0x9ddf0500cd845af5045e66a02c20cec4e1bb28d5ddf65957c9043d437fb3a843), [`0x6f2b97ae…`](https://explorer-studio.genlayer.com/tx/0x6f2b97ae7232877f7207115a0c2c34247764682aef3af8d05a530d6780336b22), [`0x93bf6016…`](https://explorer-studio.genlayer.com/tx/0x93bf60168c5dc40050e1a83dd5de0cc06083650c569063bee5324cd12afd4ca4), [`0xb022e469…`](https://explorer-studio.genlayer.com/tx/0xb022e4690b7903203c5650bbfa7ff878923a50c47712602105a8da68489a2839), [`0xc5415582…`](https://explorer-studio.genlayer.com/tx/0xc54155826c9c06f288df1c88be3e0bb2f139be7d3565948454d81cfed1c43f5a), [`0xbc0deb5a…`](https://explorer-studio.genlayer.com/tx/0xbc0deb5afa16f4af438f261c0d5217cd210f5ac577a44b316eda307ae3239203), [`0xed9097e3…`](https://explorer-studio.genlayer.com/tx/0xed9097e31682ab98c4051d04bd08019f54d025ab19e0eb549ebd2885d79421c2), [`0xcfa7ff1c…`](https://explorer-studio.genlayer.com/tx/0xcfa7ff1c7408c92da9267207a6dadde5978fd921f2d836c35f403dd454f1c40f), [`0xa277ada1…`](https://explorer-studio.genlayer.com/tx/0xa277ada1ac8815c5867f133ece9f1cf1feb6e52655a0d5b36108b7dd1bb4d530), [`0x42b4be55…`](https://explorer-studio.genlayer.com/tx/0x42b4be557384b88b44ea18769ae5a6091e1bb880af882e4b14d21db3328fcb27), [`0xfca5004d…`](https://explorer-studio.genlayer.com/tx/0xfca5004d79363ecbc4d9f7007cde1c02aef3787408b435d7dd71a3637cdeecc1), [`0x72e2687d…`](https://explorer-studio.genlayer.com/tx/0x72e2687dbbdcf7cc77fede5efa8955804f667598e0b4d2b94ddfaaa5b40b0dcf), [`0xdd60aebf…`](https://explorer-studio.genlayer.com/tx/0xdd60aebf1c5bda7b2622f193a3a9c106c79d65004b0dbabb1e354dbe7f378b50)

## ✓ price / comparative: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `price`, arguments `["comparative"]`
- Principles in this method: `prompt_comparative`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 52 agree, 1 disagree, 43 idle, 0 timeout (45% idle)
- Decided in a median 6.9 s (p90 9.7 s); finalized in a median 43.5 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 2× `5237386`
- 1× `5213461`
- 1× `5202908`
- 1× `5195198`
- 1× `5189211`
- 1× `5190046`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 7 | 1 | 9 | 0 |
| `deepseek-v4.1-flash-1017` | 3 | 0 | 3 | 0 |
| `gemini-3.5-flash-lite` | 11 | 0 | 4 | 0 |
| `gemma-4-31b-it` | 5 | 0 | 2 | 0 |
| `glm-5.3` | 3 | 0 | 3 | 0 |
| `gpt-6.1-sol` | 8 | 0 | 13 | 0 |
| `grok-4.3` | 2 | 0 | 4 | 0 |
| `kimi-k2.7-code` | 3 | 0 | 2 | 0 |
| `minimax-m3` | 4 | 0 | 0 | 0 |
| `mistral-large-2512` | 3 | 0 | 2 | 0 |
| `qwen3.8-27b` | 3 | 0 | 1 | 0 |

Transactions: [`0x3d98431f…`](https://explorer-studio.genlayer.com/tx/0x3d98431fe70dcf50843a921f297f25b4ae03be7231a0cf71d6b8b3cea3325ae8), [`0x0a3e3085…`](https://explorer-studio.genlayer.com/tx/0x0a3e3085098b647d3375de728b9d5d2505875bf0bdd76105e44a7f38417a3598), [`0x57953aec…`](https://explorer-studio.genlayer.com/tx/0x57953aec79dabd6882ee28eaf776864c737f4f5bebbbe32c6537bd26a83fbd2f), [`0x7abfaf0c…`](https://explorer-studio.genlayer.com/tx/0x7abfaf0cf28934fb372e727d6ded3526fc4db91072d4ae429b4efb450fda83d3), [`0xa38097e8…`](https://explorer-studio.genlayer.com/tx/0xa38097e80f6f03dadf240918782612a3a258efd9394bdc547586e6cc8c3a62ff), [`0xd69da3d6…`](https://explorer-studio.genlayer.com/tx/0xd69da3d692f59a227b36313bd12f5c1aa11aad4a6e596002216afbddb80178aa), [`0xca8d763b…`](https://explorer-studio.genlayer.com/tx/0xca8d763b0e33e8a66f10c990628f180715fcbb2e3ea1d436bddaa086c7c7daab), [`0x0283a07f…`](https://explorer-studio.genlayer.com/tx/0x0283a07fdb9c75095039a2cc15ad88a76326c96200ad6d8d00e7e1a171ac007a), [`0xc0c2545d…`](https://explorer-studio.genlayer.com/tx/0xc0c2545d9122a29b9351a1264325513cfe2c82f1e49a54884177342b5ea99e38), [`0x0461d932…`](https://explorer-studio.genlayer.com/tx/0x0461d932513c3d11cedd82a9b940e521c1d7ea317a534e718f9619345912c0de), [`0x58d5e32b…`](https://explorer-studio.genlayer.com/tx/0x58d5e32b4ecb7f556a2c468a0ee82cd6fc1443a407091ea07db8c6ab0938abb6), [`0xcb103365…`](https://explorer-studio.genlayer.com/tx/0xcb1033659ac2cddf7918b548a25155b38a4a87d28c959a447d62547c407f9b2f), [`0x5a4c261b…`](https://explorer-studio.genlayer.com/tx/0x5a4c261b071c60de94080c9b5e867b006516612a78b2d76e715f4363a29721c8), [`0xec9941cb…`](https://explorer-studio.genlayer.com/tx/0xec9941cbc5a4ae0db24ef59e0da3b290b5e55711ae2021f811decd7eeda5f017), [`0x926ad255…`](https://explorer-studio.genlayer.com/tx/0x926ad25514d031515dfd705e44e2fe35be7e498db90e1a7e5d189e97f3e644a4), [`0x4c032997…`](https://explorer-studio.genlayer.com/tx/0x4c0329971d0cd8decebf504f413bf41b615c55c04e46e5caa0f89f338c741043), [`0x87836657…`](https://explorer-studio.genlayer.com/tx/0x878366574ef4213aae882ad2d24a21815ce05b5642e40c858fc2527c05e53cf3), [`0x87fdf1eb…`](https://explorer-studio.genlayer.com/tx/0x87fdf1eb6bcf57870c20f3b8c6422e045f348f0c4f47b533b620ad726a2d07a2), [`0xc21e3fcb…`](https://explorer-studio.genlayer.com/tx/0xc21e3fcbb9cc12326e9bb5897c6f9b9e3b48a93459268f3968c389102c93a98e), [`0x211f1b81…`](https://explorer-studio.genlayer.com/tx/0x211f1b8141a4750e60bb126b8bfd73b9c7c850197ba3746c1ebec903902e7645), [`0x6135dccf…`](https://explorer-studio.genlayer.com/tx/0x6135dccf6e84e27133f60c80041ec7ee56c7903a16f2c45ab90e034dedcd77af), [`0x36ec82e6…`](https://explorer-studio.genlayer.com/tx/0x36ec82e606601a8a000c3dd0b13fdfaa0ed387a4a329f3941e31ed659243b03b), [`0xc91da95d…`](https://explorer-studio.genlayer.com/tx/0xc91da95dbc654cdf59905a0fc1513c3ff28779a8f8f1429a4ec4471bfdded2df), [`0x50b1748d…`](https://explorer-studio.genlayer.com/tx/0x50b1748d2a4be4d56ab5eb35a6c6cb5b75528c5e734a7dabfa11400faf1e9b79)

## ✓ price / custom: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `price`, arguments `["custom"]`
- Principles in this method: `run_nondet`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 60 agree, 0 disagree, 36 idle, 0 timeout (38% idle)
- Decided in a median 4.3 s (p90 5.3 s); finalized in a median 36.1 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 2× `5218977`
- 1× `5197262`
- 1× `5194812`
- 1× `5187133`
- 1× `5177795`
- 1× `5184764`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 8 | 0 | 8 | 0 |
| `deepseek-v4.1-flash-1017` | 3 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 9 | 0 | 5 | 0 |
| `gemma-4-31b-it` | 1 | 0 | 1 | 0 |
| `glm-5.3` | 2 | 0 | 1 | 0 |
| `gpt-6.1-sol` | 17 | 0 | 12 | 0 |
| `gpt-oss-120b` | 9 | 0 | 1 | 0 |
| `grok-4.3` | 4 | 0 | 1 | 0 |
| `kimi-k2.7-code` | 0 | 0 | 2 | 0 |
| `minimax-m3` | 1 | 0 | 1 | 0 |
| `mistral-large-2512` | 3 | 0 | 2 | 0 |
| `qwen3.8-27b` | 3 | 0 | 2 | 0 |

Transactions: [`0xaef114d6…`](https://explorer-studio.genlayer.com/tx/0xaef114d6160a7b953098ede0d3b3d340687992552233150bb1a68a7d4640fbda), [`0x243da8a1…`](https://explorer-studio.genlayer.com/tx/0x243da8a14752600d92214f116a0d750154a01da7a96524ca60a112c09954269b), [`0x73a33b8b…`](https://explorer-studio.genlayer.com/tx/0x73a33b8bbaa19fe6dcfbe1988302b47b0a60a74e7328dabbfd8318e778cc85a0), [`0x18c375b6…`](https://explorer-studio.genlayer.com/tx/0x18c375b6c831352b00807bd073c49b627e3b948e15aebf7805a516ed8141cb84), [`0x592e97ff…`](https://explorer-studio.genlayer.com/tx/0x592e97ff60d5ced37f62f1989768a1a6b5f34f614b670d3339e95d1897a313e1), [`0xe1e97223…`](https://explorer-studio.genlayer.com/tx/0xe1e97223e80f00535538b2b2e88f90cc72d730b786bd5f487dc73fe4ce154a01), [`0xe50df78f…`](https://explorer-studio.genlayer.com/tx/0xe50df78f436c491ed29c3f064a19d908a384fccc5a213f7f4d39c1432c58232f), [`0xeae91f4a…`](https://explorer-studio.genlayer.com/tx/0xeae91f4ab40c2017b0d5398ea3087d98e23fe7b17e2195acced507d6074ef297), [`0x0adcec41…`](https://explorer-studio.genlayer.com/tx/0x0adcec416b08d58001a1988cd6892a2a2a39729d822bb6b09f0d58a0850ce176), [`0x2542a45b…`](https://explorer-studio.genlayer.com/tx/0x2542a45bc6980175406106b25dfa0377149b9d27d84966d41ed9258dbc88d262), [`0x789e94e2…`](https://explorer-studio.genlayer.com/tx/0x789e94e2d3b9c6c091452a2c63315686e1992384414f2d868e1527db7604f682), [`0x6369b19e…`](https://explorer-studio.genlayer.com/tx/0x6369b19eb9afd6caf8124ce13423bf53d8a2f9f4e42efda8c59587e5e90aef2e), [`0xb19a05d8…`](https://explorer-studio.genlayer.com/tx/0xb19a05d8cbe8153fa9e17cc6371d73625e7105a43ba013690ba2f7991bf7fb8f), [`0xe085c5a4…`](https://explorer-studio.genlayer.com/tx/0xe085c5a4994c634a784f079899e6dd37630bcff5a55db6e89c8765a95c9e7790), [`0x91de1349…`](https://explorer-studio.genlayer.com/tx/0x91de134964fb9fe6e2d35b3ad11f1527c526e5cd9fc7c7a16ffed0c26290ae02), [`0x8861d78c…`](https://explorer-studio.genlayer.com/tx/0x8861d78c11f3ebeb95aa3da90d6f04f7ea090a4455f6e35363090681335b9ca1), [`0xf2edc07d…`](https://explorer-studio.genlayer.com/tx/0xf2edc07d73d6b9c54d0f561cf0499a9806cfe3441adf5dacb6dd8c16cbb2376d), [`0xb4c05872…`](https://explorer-studio.genlayer.com/tx/0xb4c058722a5861f7e48bd3293c6677a551de12bebccefddea2f83d595e4b80f8), [`0xbbd8b857…`](https://explorer-studio.genlayer.com/tx/0xbbd8b857a5989361cb9c92bfd72576fdd0e3ee6783d0071d15ec1d5a8e8cf082), [`0xc5740724…`](https://explorer-studio.genlayer.com/tx/0xc5740724b84846f6ce2975ec0ffd96f54368229f3fa4c36f2067e635f3c030d7), [`0x0269248b…`](https://explorer-studio.genlayer.com/tx/0x0269248b0273fff17897c9f8ec389ead41205d125c50de245f12641845ff4cf2), [`0xce637117…`](https://explorer-studio.genlayer.com/tx/0xce637117f99b805cc106aa19fc7604f22737c611f86cc1e7ad8d32f8131dec43), [`0x1c605f1b…`](https://explorer-studio.genlayer.com/tx/0x1c605f1b016c127e6d826cc060a10a0003c1f81114a667133a3d6ee08f446d8d), [`0x6abf88fe…`](https://explorer-studio.genlayer.com/tx/0x6abf88fe29003b0d4145c5061d01f7942486be209dd4c7561f44c07b9a23b695)

## ✓ price / noncomparative: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `price`, arguments `["noncomparative"]`
- Principles in this method: `prompt_non_comparative`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 57 agree, 4 disagree, 35 idle, 0 timeout (36% idle)
- Decided in a median 10.0 s (p90 16.5 s); finalized in a median 49.3 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 1× `5219032`
- 1× `5192338`
- 1× `5194873`
- 1× `5189203`
- 1× `5186397`
- 1× `5184729`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 8 | 3 | 2 | 0 |
| `deepseek-v4.1-flash-1017` | 4 | 0 | 0 | 0 |
| `gemini-3.5-flash-lite` | 16 | 0 | 3 | 0 |
| `gemma-4-31b-it` | 5 | 0 | 2 | 0 |
| `glm-5.3` | 3 | 0 | 3 | 0 |
| `gpt-6.1-sol` | 9 | 0 | 11 | 0 |
| `gpt-oss-120b` | 4 | 0 | 0 | 0 |
| `grok-4.3` | 2 | 0 | 5 | 0 |
| `kimi-k2.7-code` | 1 | 0 | 3 | 0 |
| `minimax-m3` | 0 | 0 | 3 | 0 |
| `mistral-large-2512` | 4 | 1 | 1 | 0 |
| `qwen3.8-27b` | 1 | 0 | 2 | 0 |

Transactions: [`0x6f3f7153…`](https://explorer-studio.genlayer.com/tx/0x6f3f7153ac8cece18840429357b47081c7d34f172f8126d446ee19ca01c86f64), [`0xd5be0aa0…`](https://explorer-studio.genlayer.com/tx/0xd5be0aa0074294b2ae937427da7f23795acff72b7d64e11298c2219e858a3327), [`0xe0dc2ad2…`](https://explorer-studio.genlayer.com/tx/0xe0dc2ad22270c94597a8154c62702679ff442b7c1b1507710dcda753c436e48b), [`0xcdb5c343…`](https://explorer-studio.genlayer.com/tx/0xcdb5c3438ece42ed4df6d2cc96b4241e69daad98d61f5ac2e82293cc8134e80e), [`0xa6199cd6…`](https://explorer-studio.genlayer.com/tx/0xa6199cd6b76aa0cc508ddbf3afd8bb5e0af6bf0f60705b53fae3d2605253aa48), [`0x6910d561…`](https://explorer-studio.genlayer.com/tx/0x6910d561b6773653b03cd2b7ae77853c1b7a3538fc347ab359d37075f7be1783), [`0x9b088e29…`](https://explorer-studio.genlayer.com/tx/0x9b088e292879dfed71625b2c002708f330b169f26b7f4e230f01ff821426b3c7), [`0x45dedb52…`](https://explorer-studio.genlayer.com/tx/0x45dedb5288cdc029cd15d369f06f7f9ae47254bbbe3cb3c10132176c8c5d5b26), [`0x675093ff…`](https://explorer-studio.genlayer.com/tx/0x675093ff3aea8f449cfb1b46c93eb0d41a6e1e19530889fe8399ec2b52befa5c), [`0xf8f96815…`](https://explorer-studio.genlayer.com/tx/0xf8f968153ecf104e580dbffacfca2739c29ce702ff18d45699485b246596cb74), [`0x55faefc5…`](https://explorer-studio.genlayer.com/tx/0x55faefc5f1645ef9c7bdcdc3fab8e9b93a192a096943a5b8229d7932eb5d9cf5), [`0x6102ef1e…`](https://explorer-studio.genlayer.com/tx/0x6102ef1e69ce44339282e9ec1302424772f3f9ba628da5f78c15ce8a2c3ed27f), [`0xf9272eb9…`](https://explorer-studio.genlayer.com/tx/0xf9272eb997dd2502196166ffcd6f4f83cf554a7f7f0ba169db0ae8928fe350b4), [`0x5c9ad029…`](https://explorer-studio.genlayer.com/tx/0x5c9ad02930a177d87be00a1d49236f913a4f9fc749fdd8e025f8bab0c303630b), [`0x7d75545b…`](https://explorer-studio.genlayer.com/tx/0x7d75545b47def4f9b580fcb668d176457c3ab7d894d60c9085424aed41afb9a8), [`0x4177c90b…`](https://explorer-studio.genlayer.com/tx/0x4177c90b2baf65da2a12337b747011688d65f15189ebc865f1be90d248dbf74e), [`0xbfc2ad0d…`](https://explorer-studio.genlayer.com/tx/0xbfc2ad0d5e018bbb59bcafcba532aa5457a962c88936f2d0c26c7a8c00df5a91), [`0x1f542719…`](https://explorer-studio.genlayer.com/tx/0x1f542719e2e8d7764f73216489f0935225da0f8300f3eb262a4fddc07839f9bb), [`0x14b6cfd9…`](https://explorer-studio.genlayer.com/tx/0x14b6cfd9831ffd6c19d5232b3114e639caf6e99b737c492f3b69725c64ff979b), [`0x6c5b0b07…`](https://explorer-studio.genlayer.com/tx/0x6c5b0b077cb4074771d4cf680f01af2688e67bdc4d3dc2ea6351a87e8fad441c), [`0x6878cff4…`](https://explorer-studio.genlayer.com/tx/0x6878cff4be8cc46e3b22705f96de9257fd18702705b2ab0e3d177a945ba82419), [`0x3962e45c…`](https://explorer-studio.genlayer.com/tx/0x3962e45cf4aec9e962b5761f0a6af77bd87813330eff097a4e0ee0262a44e099), [`0x423a7998…`](https://explorer-studio.genlayer.com/tx/0x423a7998aa968d324e9119991e06845dcf0b5ea9c9ffc91167f0354aace3654a), [`0x1c3b6566…`](https://explorer-studio.genlayer.com/tx/0x1c3b65663b713bf96b5836c7de506b089b5069773f45dc9babdacf0414418ce0)

## ↻ price / strict: ROTATES

**Agrees, but sometimes needs a new leader: 18 of 24 runs agreed in round 1, the rest needed a new leader (mean 1.29 rounds). Likely cause: strict_eq on a raw number that moves between reads.**

- Method `price`, arguments `["strict"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 24; rounds used: mean 1.29, max 3
- Validator seats over all rounds: 66 agree, 19 disagree, 39 idle, 0 timeout (31% idle)
- Decided in a median 4.5 s (p90 23.6 s); finalized in a median 40.5 s; fee 101.6 ×10¹² base units on average (1.3 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 2× `5186479`
- 2× `5191329`
- 2× `5202836`
- 1× `5189902`
- 1× `5193404`
- 1× `5180162`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 8 | 2 | 6 | 0 |
| `deepseek-v4.1-flash-1017` | 3 | 2 | 3 | 0 |
| `gemini-3.5-flash-lite` | 14 | 5 | 7 | 0 |
| `gemma-4-31b-it` | 5 | 1 | 0 | 0 |
| `glm-5.3` | 4 | 0 | 1 | 0 |
| `gpt-6.1-sol` | 12 | 4 | 10 | 0 |
| `gpt-oss-120b` | 5 | 2 | 2 | 0 |
| `grok-4.3` | 4 | 0 | 5 | 0 |
| `kimi-k2.7-code` | 3 | 0 | 0 | 0 |
| `minimax-m3` | 2 | 0 | 3 | 0 |
| `mistral-large-2512` | 4 | 2 | 2 | 0 |
| `qwen3.8-27b` | 2 | 1 | 0 | 0 |

What to change:

1. PF102: Coarsen the value before comparing (round to the precision you need), or use gl.vm.run_nondet with a validator that re-reads the value and accepts a tolerance, e.g. abs(leader - mine) * 10000 <= mine * 50 for 0.5%. Evidence: research/equivalence-benchmark/README.md, section 3, row price/strict; section 4, point 1.
2. The largest gap between two numbers honest nodes produced for the same transaction was 0.2753%. A tolerance of 56 basis points (twice that gap) would have accepted every pair seen here; leave more room for a faster-moving source (the benchmark's 50 basis points agreed 24 of 24). Evidence: research/equivalence-benchmark/README.md, section 3, rows price/strict_canonical and price/custom.

Transactions: [`0x4be0a9d1…`](https://explorer-studio.genlayer.com/tx/0x4be0a9d1fc72a2e764c3176c10ddce6c840c8b9951a135d97903c2619cb46867), [`0xc215ab10…`](https://explorer-studio.genlayer.com/tx/0xc215ab10cade5c36b590ef6046133c730fb91fe50cc1e25690cfcfb9a9c925a4), [`0xa4027320…`](https://explorer-studio.genlayer.com/tx/0xa40273200040d86512a1a07a93cf697524d2cb52368e0f8df844de6cc28b23e2), [`0x57d21fff…`](https://explorer-studio.genlayer.com/tx/0x57d21fffb76d18a2869851566b1f194a1f1a91ab8e6f32cd1c41675374cf4c57), [`0x95085aee…`](https://explorer-studio.genlayer.com/tx/0x95085aee7c1ea96587a1557bbac7720af79efa448efaad4c7a6a884330302d6c), [`0x5a1a46c2…`](https://explorer-studio.genlayer.com/tx/0x5a1a46c291c4eb3f28b4a1c999a1dbb0cdee3dde69a2efae73d830e9ae6e854a), [`0xf8f202f3…`](https://explorer-studio.genlayer.com/tx/0xf8f202f3f586f0aeeffd4b0159f169b1dc98ff8f1c98079d7b3c8d23be56905f), [`0x6e85eb3b…`](https://explorer-studio.genlayer.com/tx/0x6e85eb3b762b3afb3243a31b684ed3664fe0828a473ad8eacba828adb3210797), [`0x7f038c20…`](https://explorer-studio.genlayer.com/tx/0x7f038c205d17a8791c948d1b1e02233f3a689d36dc26331f42d3facdb80bd8c5), [`0x014eee78…`](https://explorer-studio.genlayer.com/tx/0x014eee783e5e83c7d721ade98e256888197a2b54cf348d09e511939813adc297), [`0xba4a0429…`](https://explorer-studio.genlayer.com/tx/0xba4a0429e7c47c8ee3d86b32b384dc762f2df31fe91b4b4158cf680895b36173), [`0xa994ea4f…`](https://explorer-studio.genlayer.com/tx/0xa994ea4f1fbb7fb1d5a891ee5175728836edba2dae1dfef5d60b3f4aa5b8f05f), [`0xd005a387…`](https://explorer-studio.genlayer.com/tx/0xd005a38727532af57ad95670ebc64ea93c652c99aaadc89043da95336a032715), [`0xaf113e10…`](https://explorer-studio.genlayer.com/tx/0xaf113e102589274d12aa8d5e51462f352aab3a5d9bd66cf7d1bf7a255defd644), [`0xbe1be382…`](https://explorer-studio.genlayer.com/tx/0xbe1be382690b818768b1ef92ad4ba615f36eb34bb8d9c64d67362b7c211b7a44), [`0x5b006e68…`](https://explorer-studio.genlayer.com/tx/0x5b006e6897e6de49e3fab881e333d8573cfaf413d0b6da381f8708a87bc2ec83), [`0xf3b418af…`](https://explorer-studio.genlayer.com/tx/0xf3b418af57e76576c2a607b31a59dea2ac16dc3c9e09e6e99b4e314698ee25d9), [`0x566f6236…`](https://explorer-studio.genlayer.com/tx/0x566f6236f63f8733c5ceb0c8ffb61481287691f2de1675ce483dde482a87b9ea), [`0xc4229b46…`](https://explorer-studio.genlayer.com/tx/0xc4229b461026a0d0c862d6d9ddab39b504be0ae7016841771d31525f3b8bb000), [`0x4756503a…`](https://explorer-studio.genlayer.com/tx/0x4756503aa1a7a0b2b1812243405e56fd48d9833b3f63353c98ffca6891e5d36b), [`0xf4590c0a…`](https://explorer-studio.genlayer.com/tx/0xf4590c0a5b0f161cea77d41d770d15c69d6bdb59cca5320c275895bc10d34a33), [`0xe4150db4…`](https://explorer-studio.genlayer.com/tx/0xe4150db469d8f64d4be3ac2af1eacccf295423b271a481de74a01fbd2913fb21), [`0xf1268365…`](https://explorer-studio.genlayer.com/tx/0xf126836512396b4a14e1f4adf81370b413e247b017c9b616c02feb3c601c4a0f), [`0xf01bd71d…`](https://explorer-studio.genlayer.com/tx/0xf01bd71d13abb365dad0f3c0f6222eace92a1b278e47b3be63a42885fa7ec2e2)

## ✓ price / strict_canonical: PASSES

**Agrees in round 1: 24 of 24 runs agreed in round 1.**

- Method `price`, arguments `["strict_canonical"]`
- Principles in this method: `strict_eq`
- Outcomes: accepted 24; rounds used: mean 1.00, max 1
- Validator seats over all rounds: 66 agree, 0 disagree, 30 idle, 0 timeout (31% idle)
- Decided in a median 4.1 s (p90 5.0 s); finalized in a median 35.6 s; fee 78.7 ×10¹² base units on average (1.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 5× `5210000`
- 4× `5200000`
- 4× `5190000`
- 3× `5180000`
- 3× `5240000`
- 2× `5220000`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 4 | 0 | 6 | 0 |
| `deepseek-v4.1-flash-1017` | 5 | 0 | 3 | 0 |
| `gemini-3.5-flash-lite` | 11 | 0 | 2 | 0 |
| `gemma-4-31b-it` | 1 | 0 | 1 | 0 |
| `glm-5.3` | 6 | 0 | 0 | 0 |
| `gpt-6.1-sol` | 19 | 0 | 6 | 0 |
| `gpt-oss-120b` | 2 | 0 | 3 | 0 |
| `grok-4.3` | 2 | 0 | 2 | 0 |
| `kimi-k2.7-code` | 6 | 0 | 1 | 0 |
| `minimax-m3` | 2 | 0 | 1 | 0 |
| `mistral-large-2512` | 2 | 0 | 3 | 0 |
| `qwen3.8-27b` | 6 | 0 | 2 | 0 |

Transactions: [`0x7ab50ac0…`](https://explorer-studio.genlayer.com/tx/0x7ab50ac0f03a32ea49407abbe78041f8f2cb8dd7f284d6604097ab31dd095342), [`0x95d3b303…`](https://explorer-studio.genlayer.com/tx/0x95d3b303d265b7761d7a1c09306fa5da163389ebf742a02f2bf42db80db16732), [`0x4b099cb2…`](https://explorer-studio.genlayer.com/tx/0x4b099cb2d46d382d23572a08f06fb2644c35997e075b49c932f7d392c4563ac7), [`0xdbceb609…`](https://explorer-studio.genlayer.com/tx/0xdbceb60995c259283557071a95d73bec653c5d5a52ed68a0fea7486127fa77e6), [`0x69c90509…`](https://explorer-studio.genlayer.com/tx/0x69c90509ae922bb725efb7e92578146bca9a9ecca0d3ac35a38d7584cde5d011), [`0x3eb5ec25…`](https://explorer-studio.genlayer.com/tx/0x3eb5ec2530f6ab5fb82810200dd5c6011a3f432079816b670e85192a5ffa25bf), [`0xc773a8f3…`](https://explorer-studio.genlayer.com/tx/0xc773a8f38a68e0d9ed75f32ec52cee7fee30a941f9b94ba9334dec6fcfcf55d9), [`0x0537f8ca…`](https://explorer-studio.genlayer.com/tx/0x0537f8ca049e951412904cc92d4039fc89af6626d74f8f245c26c5cbc4d2e818), [`0x4081d144…`](https://explorer-studio.genlayer.com/tx/0x4081d144257e79b56fc4cbcc2f53e78a7fe19d4be7d53c99393e69b7c8c1d01d), [`0x2847b037…`](https://explorer-studio.genlayer.com/tx/0x2847b0372f75e844f1acb87e2d4ef7285944f30886eb16759f8c73a1ef444dc5), [`0x80ed6b25…`](https://explorer-studio.genlayer.com/tx/0x80ed6b25691d8389c41e0903e152c8d7ca47dc841b2cf584fb6ab28cf251f1c5), [`0x5cd3b6ad…`](https://explorer-studio.genlayer.com/tx/0x5cd3b6ad8dc7b4ab4e403b173120b7bf2362d0ad0443a3449317d098fd067026), [`0xb2905d79…`](https://explorer-studio.genlayer.com/tx/0xb2905d79e1e400bf3dc121e2722b6f3bf776bf14f881f939f07534f5133ce58e), [`0x824c5641…`](https://explorer-studio.genlayer.com/tx/0x824c56412e2b7482d57f9626cabce70d9f405e94358af51ea606820fd071c25d), [`0xcc99667f…`](https://explorer-studio.genlayer.com/tx/0xcc99667fb86e4ee0daf4fce6da429a7223b2372192641db3b801ac512f373f7e), [`0x4f92db97…`](https://explorer-studio.genlayer.com/tx/0x4f92db977128755193073400267e6e56be15b0c8c2d51f3ea224e7691c9fb583), [`0x671e8ddd…`](https://explorer-studio.genlayer.com/tx/0x671e8ddde3055787b3a8d0ba25b20b8d0c42ee767ef15c76cc1ecf72376c3d43), [`0x23267423…`](https://explorer-studio.genlayer.com/tx/0x2326742376d60fe7c8ebb00cbd6878e789cc071515d547d72518b080495c19de), [`0x44e4e777…`](https://explorer-studio.genlayer.com/tx/0x44e4e7770caacae453e2b0269392d14719dd42d8e49de4d3a5880919d436e6c5), [`0xe342702f…`](https://explorer-studio.genlayer.com/tx/0xe342702f51a610536e7128faa544b919384f7012cc3534a79c6de78900d19662), [`0xd87cf904…`](https://explorer-studio.genlayer.com/tx/0xd87cf9043cf46804a4bebe91de4f4698a1685c13d13eaf99ebf7c03383e9578d), [`0xf7d8002b…`](https://explorer-studio.genlayer.com/tx/0xf7d8002bf9df0f795a7ca11f82daf98d7a1f08f9fb5f077e1d85705cf0fcc097), [`0xdec1b8f9…`](https://explorer-studio.genlayer.com/tx/0xdec1b8f9a385aa05f234c1fe55ac5b8c733a572572b9085d0b9cf59e6ce01810), [`0x86f1b862…`](https://explorer-studio.genlayer.com/tx/0x86f1b8622969840e255e38b60042ba4961b17cf188d8b481197e75ebfafd8375)

## ✕ summarize / comparative: UNRELIABLE

**Sometimes fails to reach agreement: 19 of 24 runs agreed in round 1, 1 ended UNDETERMINED after 4 rounds. Likely cause: an LLM judge disagreeing with itself across models.**

- Method `summarize`, arguments `["comparative"]`
- Principles in this method: `prompt_comparative`
- Outcomes: accepted 23, undetermined 1; rounds used: mean 1.50, max 4
- Validator seats over all rounds: 60 agree, 43 disagree, 41 idle, 0 timeout (28% idle)
- Decided in a median 27.5 s (p90 118.6 s); finalized in a median 60.6 s; fee 119.5 ×10¹² base units on average (1.5 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 2× `"A five-year observational study of 1,200 adults found that those sleeping seven to eight hours scored highest on recall tests. Participants sleeping under six…`
- 1× `"Northwind Labs reported third-quarter revenue of $412 million, up 9 percent, driven by cloud storage. Operating margin fell to 14 percent from 16 percent due …`
- 1× `"Council voted 7-2 Tuesday to extend the downtown bike-lane pilot 18 months; it added 4.2 miles, cycling trips rose 31%, cyclist crashes fell 22 to 14, and sta…`
- 1× `"Researchers followed 1,200 adults for five years and found that those sleeping seven to eight hours scored highest on recall tests, while those sleeping under…`
- 1× `"The city council voted 7–2 on Tuesday to extend the 4.2-mile downtown bike-lane pilot by 18 months after cycling rose 31% and cyclist crashes fell from 22 to …`
- 1× `"Northwind Labs' Q3 revenue grew 9% to $412 million as operating margins narrowed. The company kept its outlook, announced a $150 million share buyback, will s…`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 15 | 4 | 2 | 0 |
| `deepseek-v4.1-flash-1017` | 3 | 1 | 4 | 0 |
| `gemini-3.5-flash-lite` | 12 | 2 | 2 | 0 |
| `gemma-4-31b-it` | 1 | 2 | 0 | 0 |
| `glm-5.3` | 2 | 0 | 2 | 0 |
| `gpt-6.1-sol` | 13 | 20 | 12 | 0 |
| `gpt-oss-120b` | 4 | 6 | 2 | 0 |
| `grok-4.3` | 2 | 0 | 2 | 0 |
| `kimi-k2.7-code` | 5 | 0 | 2 | 0 |
| `minimax-m3` | 0 | 2 | 5 | 0 |
| `mistral-large-2512` | 3 | 0 | 0 | 0 |
| `qwen3.8-27b` | 0 | 6 | 8 | 0 |

What to change:

1. PF108: Check what you can in code with gl.vm.run_nondet (median 8.6 s against 27.5 s in the benchmark); if you keep an LLM judge, non-comparative was faster here. Evidence: research/equivalence-benchmark/README.md, section 4, point 5.
2. These runs cost on average 1.5 rounds' worth of fee; every extra round is paid again. Evidence: research/equivalence-benchmark/README.md, section 3.

Transactions: [`0x5d7d31c9…`](https://explorer-studio.genlayer.com/tx/0x5d7d31c98b6e8430913c4c139afe0f3e90b51c106d1a1a526f87c0b3a45ed286), [`0xac9b1085…`](https://explorer-studio.genlayer.com/tx/0xac9b10851ba26b116028e293cf4f9700ed5067e84666970b65f7d27cdd366fb2), [`0xf2bff515…`](https://explorer-studio.genlayer.com/tx/0xf2bff515bf34e69e4063be3b4f7e87bdc9c038afbf637a1e1bbdbeba843f2112), [`0x16fb26b2…`](https://explorer-studio.genlayer.com/tx/0x16fb26b2a6216f8812e3928358d81ef26e99c2f9fe7bebba45f9504a423c1b36), [`0xee13fa5b…`](https://explorer-studio.genlayer.com/tx/0xee13fa5b8b5930dd5b3ef40b8097fb3cabf8849dc86df6bbdeccba28666ebcea), [`0xb694613f…`](https://explorer-studio.genlayer.com/tx/0xb694613f662f42fe4c242890509e2739f188a1bb377f994e6166a339930b02eb), [`0xe226216d…`](https://explorer-studio.genlayer.com/tx/0xe226216d988876a9585eb23392100c69be1be3450d9c2bb466c5405c580c3cb6), [`0xe7dede2d…`](https://explorer-studio.genlayer.com/tx/0xe7dede2d18efabc3e809c7e235e1842c2b3548e582ddc295a4bc99a60a431a3c), [`0x9b507a90…`](https://explorer-studio.genlayer.com/tx/0x9b507a90c0a7fa3625a32361aae2ce9eff78a0974c480fadfd821be9b88b6980), [`0x1216f597…`](https://explorer-studio.genlayer.com/tx/0x1216f597d255b7a799f709888a103c6574c32ed9715a08eb0b8c82fb77ad45a2), [`0xa2081bc9…`](https://explorer-studio.genlayer.com/tx/0xa2081bc996af7cc0f146c11550ada96ab81f8e3082efb54acd51c0d33194977a), [`0xf9863291…`](https://explorer-studio.genlayer.com/tx/0xf9863291d6310fea6478477280afc3769580a32142933a26c4171b240b838c0b), [`0x413ce1a1…`](https://explorer-studio.genlayer.com/tx/0x413ce1a1ea824485724beb377d9e43283b7b910ac4c09611ffb15951f56dd67c), [`0x4773f3e8…`](https://explorer-studio.genlayer.com/tx/0x4773f3e8c8f1c5d4adc58d10b712807b1d914e991a02902675c706105dfc611f), [`0x8f40df07…`](https://explorer-studio.genlayer.com/tx/0x8f40df07a6aee1ec4af9f6d28c213d2027d1ce363f619b978baa224f37ba8755), [`0x45bb4e24…`](https://explorer-studio.genlayer.com/tx/0x45bb4e241a4f8a1b72daef402e2c0592da499bd752ce1e0fd3e08eb114010273), [`0x8e9dbe5e…`](https://explorer-studio.genlayer.com/tx/0x8e9dbe5e8c6224250faecb4df843282fdf741e789ca399bd6807461cf57d1b5c), [`0x7ffb4f19…`](https://explorer-studio.genlayer.com/tx/0x7ffb4f199005d9b2a04144324266232fcc2b389c486793b06510a318750f4f72), [`0x8d1941a4…`](https://explorer-studio.genlayer.com/tx/0x8d1941a44a80667a8db508b52672027866f9431f0a1f4c4233402ac054f00e2c), [`0x586325ca…`](https://explorer-studio.genlayer.com/tx/0x586325ca7506b1d31ab19b622d1fe25b48359f9e327322526dca5c3f8e46ecf7), [`0x7156badf…`](https://explorer-studio.genlayer.com/tx/0x7156badfdae68b8fa602a42f6ea06d9854c7e9e4b40a615fa413757a690ef039), [`0x5bb3610d…`](https://explorer-studio.genlayer.com/tx/0x5bb3610d0de97e3f7461edaa87918eac992436961a8a03e6baa6e76d23a8c19f), [`0xc68c911e…`](https://explorer-studio.genlayer.com/tx/0xc68c911edced350690fabf1bfdced3b0a29ec7a916a7ee2ba3e4f6c64ef21e77), [`0xe23bff86…`](https://explorer-studio.genlayer.com/tx/0xe23bff866bf15384d196768157b1b1944bc252b2dbc001a6a0343b8a7c078105)

## ↻ summarize / custom: ROTATES

**Agrees, but sometimes needs a new leader: 19 of 24 runs agreed in round 1, the rest needed a new leader (mean 1.25 rounds). Likely cause: the validator code rejecting the leader's output.**

- Method `summarize`, arguments `["custom"]`
- Principles in this method: `run_nondet`
- Outcomes: accepted 24; rounds used: mean 1.25, max 3
- Validator seats over all rounds: 62 agree, 13 disagree, 45 idle, 0 timeout (38% idle)
- Decided in a median 8.6 s (p90 38.8 s); finalized in a median 45.1 s; fee 102.0 ×10¹² base units on average (1.3 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 2× `"The city council voted 7–2 to extend the downtown bike-lane pilot by 18 months. Since March 2025, cycling trips rose 31 percent and cyclist crashes fell from …`
- 1× `"A five-year observational study of 1,200 adults found recall scores highest among seven-to-eight-hour sleepers. Those sleeping under six hours scored about 12…`
- 1× `"The city council voted 7-2 to extend the downtown bike-lane pilot for 18 months. Since March 2025, cycling trips rose 31% and crashes fell. Two members oppose…`
- 1× `"Northwind Labs reported third-quarter revenue of $412 million, up 9 percent year over year, while operating margin fell to 14 percent. It maintained its full-…`
- 1× `"A five-year observational study of 1,200 adults found highest recall scores among those sleeping seven to eight hours. Those sleeping under six scored about 1…`
- 1× `"A five-year study of 1,200 adults found 7-8 hours of sleep linked to highest recall scores, under 6 hours to 12% lower scores, and over 9 hours to slightly lo…`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 15 | 4 | 4 | 0 |
| `deepseek-v4.1-flash-1017` | 1 | 0 | 6 | 0 |
| `gemini-3.5-flash-lite` | 9 | 1 | 11 | 0 |
| `gemma-4-31b-it` | 3 | 0 | 2 | 0 |
| `glm-5.3` | 4 | 2 | 0 | 0 |
| `gpt-6.1-sol` | 11 | 2 | 10 | 0 |
| `gpt-oss-120b` | 5 | 2 | 0 | 0 |
| `grok-4.3` | 1 | 0 | 2 | 0 |
| `kimi-k2.7-code` | 4 | 1 | 3 | 0 |
| `minimax-m3` | 3 | 0 | 2 | 0 |
| `mistral-large-2512` | 3 | 1 | 4 | 0 |
| `qwen3.8-27b` | 3 | 0 | 1 | 0 |

What to change:

1. Look at the rejected leader outputs listed above: some may be acceptable answers your validator is too strict about, others real failures it rightly caught. Evidence: research/equivalence-benchmark/README.md, section 4, point 2.

Transactions: [`0x6073ec1c…`](https://explorer-studio.genlayer.com/tx/0x6073ec1c7e2219c50b147101f9357136634791d153b75187956f1a283203c3b9), [`0x513dfb55…`](https://explorer-studio.genlayer.com/tx/0x513dfb558e5b95f9f287fd28c37f71865429b6b4bf12515c2cc3ee211383fa07), [`0x32a7b34e…`](https://explorer-studio.genlayer.com/tx/0x32a7b34ebfd64efa02b6aef65f8bf0667be6b5eded94d57c6ad488c6ec7ebaab), [`0xe95056e5…`](https://explorer-studio.genlayer.com/tx/0xe95056e53ceb0bb016c893e93489be1b70600912ad3befd4dab73603e9452da6), [`0xfa298641…`](https://explorer-studio.genlayer.com/tx/0xfa2986414a2c8b5e5e421136320ad9bd3c9353daea68b62a774ebe680bbde21a), [`0xb44e05ee…`](https://explorer-studio.genlayer.com/tx/0xb44e05ee5b246fa7184cda75e1497bf0d8d9d5828ab8aca3413125613bfac7c5), [`0x22c5f3d2…`](https://explorer-studio.genlayer.com/tx/0x22c5f3d2f00e3acf3438548938fe15806e0dca03c3bdedd12948678e63f9a430), [`0xf822b64b…`](https://explorer-studio.genlayer.com/tx/0xf822b64b72be545030284080f2ee8e474a329c39ce683f912b0f75e6fa8674d2), [`0x4f4764b0…`](https://explorer-studio.genlayer.com/tx/0x4f4764b07946db2a7526cd979a4a580aa08f729153f6dab79229bdc1fe54e4eb), [`0xba8b81db…`](https://explorer-studio.genlayer.com/tx/0xba8b81db92f11734ea8247e86043615f3f63895cd62b7737a776c906e00b2f2f), [`0x71b79b30…`](https://explorer-studio.genlayer.com/tx/0x71b79b308bf34c5ae04f5f14111cebaa0f8ea2346ef0172937cce2ed352b1bc9), [`0xd5fbd501…`](https://explorer-studio.genlayer.com/tx/0xd5fbd501da8138c1313b12ad289a6a180095465e2452ca787604897e560073e7), [`0xb9486cd3…`](https://explorer-studio.genlayer.com/tx/0xb9486cd3adc5b789be1d5e82ccbceead44e31957976566f98ac28d1ae3a8afc3), [`0xbbaecc12…`](https://explorer-studio.genlayer.com/tx/0xbbaecc12f64a5755c5d150938790e161c91b01053eee8d934c5878359486f4c3), [`0x1d0e0206…`](https://explorer-studio.genlayer.com/tx/0x1d0e0206a3b64623d3fecefa64f60d370f14427f26167d32cad5b14907674ac7), [`0x88ceb29c…`](https://explorer-studio.genlayer.com/tx/0x88ceb29c483c7e40913dd6b05cc4a664593cc0eaf87517b8800d53e059e781c3), [`0xec65b885…`](https://explorer-studio.genlayer.com/tx/0xec65b8851438ffcf7c4a22b9ab9126b4bed723dcc07c3226b36abaa74421b30f), [`0x792f3323…`](https://explorer-studio.genlayer.com/tx/0x792f3323d1cfbf3f65e0ee6f611f0c061eab31a44280fca6b7697969e5e4dcbd), [`0x701bdc2a…`](https://explorer-studio.genlayer.com/tx/0x701bdc2a0f63e904ef67be6324e7815cba063e99ad756b46c9d9655cb4651fb8), [`0xfaf036b0…`](https://explorer-studio.genlayer.com/tx/0xfaf036b080f12176e2d3891c79ca9742a4a668e919d82537e32676a9714aa798), [`0x422a26ad…`](https://explorer-studio.genlayer.com/tx/0x422a26ad8cd02327b41a21bae18d4caa0649c21b413896c7fcb15836824bb662), [`0x1d686683…`](https://explorer-studio.genlayer.com/tx/0x1d686683ed88ea0b3146f0111d9bba954b39e3f194110847740019656ff46189), [`0xf4ca8042…`](https://explorer-studio.genlayer.com/tx/0xf4ca8042a8dcd025b05ffa9e1323c9f2783df4aefaa727639703c3c0adcae6cf), [`0x37990a5d…`](https://explorer-studio.genlayer.com/tx/0x37990a5d5ef4e70c375a62b7f8c12eb9288c66efbddf2a913d7de746f4066814)

## ↻ summarize / noncomparative: ROTATES

**Agrees, but sometimes needs a new leader: 20 of 24 runs agreed in round 1, the rest needed a new leader (mean 1.17 rounds). Likely cause: an LLM judge disagreeing with itself across models.**

- Method `summarize`, arguments `["noncomparative"]`
- Principles in this method: `prompt_non_comparative`
- Outcomes: accepted 24; rounds used: mean 1.17, max 2
- Validator seats over all rounds: 57 agree, 11 disagree, 44 idle, 0 timeout (39% idle)
- Decided in a median 18.7 s (p90 47.8 s); finalized in a median 53.9 s; fee 92.8 ×10¹² base units on average (1.2 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 2× `""`
- 1× `"The council voted 7–2 to extend the downtown bike-lane pilot 18 months. Cycling trips rose 31%, and cyclist crashes fell from 22 to 14. Opponents cited lost l…`
- 1× `"The council voted 7–2 Tuesday to extend the downtown bike-lane pilot 18 months. Cycling trips rose 31 percent; cyclist crashes fell from 22 to 14. Two members…`
- 1× `"Researchers followed 1,200 adults for five years; participants sleeping 7–8 hours scored highest on recall, those under 6 hours about 12 % lower, and over 9 h…`
- 1× `"Among 1,200 adults tracked for five years, seven-to-eight-hour sleepers scored highest on recall tests; under-six-hour sleepers scored about 12% lower. Over n…`
- 1× `"Northwind Labs reported Q3 revenue rose 9% to $412 million, while operating margins narrowed to 14%. The firm kept its outlook unchanged, announced a $150 mil…`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 8 | 3 | 12 | 0 |
| `deepseek-v4.1-flash-1017` | 3 | 0 | 1 | 0 |
| `gemini-3.5-flash-lite` | 10 | 0 | 3 | 0 |
| `gemma-4-31b-it` | 7 | 1 | 0 | 0 |
| `glm-5.3` | 3 | 0 | 4 | 0 |
| `gpt-6.1-sol` | 13 | 5 | 11 | 0 |
| `gpt-oss-120b` | 4 | 0 | 2 | 0 |
| `grok-4.3` | 1 | 0 | 4 | 0 |
| `kimi-k2.7-code` | 4 | 0 | 1 | 0 |
| `minimax-m3` | 1 | 2 | 1 | 0 |
| `mistral-large-2512` | 3 | 0 | 0 | 0 |
| `qwen3.8-27b` | 0 | 0 | 5 | 0 |

What to change:

1. PF108: Check what you can in code with gl.vm.run_nondet (median 8.6 s against 27.5 s in the benchmark); if you keep an LLM judge, non-comparative was faster here. Evidence: research/equivalence-benchmark/README.md, section 4, point 5.

Transactions: [`0x9e11a7fc…`](https://explorer-studio.genlayer.com/tx/0x9e11a7fcb820d5028e652f6cffd1f12ace7eace8e1161b04a9796b6dcd734e08), [`0x29a0ab64…`](https://explorer-studio.genlayer.com/tx/0x29a0ab64e374ad14a222623aef57e926f07468906e7e83fcc2a099babf7afa8d), [`0xdf3fcf53…`](https://explorer-studio.genlayer.com/tx/0xdf3fcf538e9cd40a2dcf59a64224687387fcd4784e75a3b336702e37bfdf718f), [`0x8130f4e3…`](https://explorer-studio.genlayer.com/tx/0x8130f4e3d276339aecb7320da88d6575b3312365c5ca518b99eb0ed7e1c0b183), [`0xb4ff9263…`](https://explorer-studio.genlayer.com/tx/0xb4ff9263fefd39651cc3d220cad2e43036b64613202200d706297de25f3d9688), [`0xf27b302b…`](https://explorer-studio.genlayer.com/tx/0xf27b302b5f6318954db1ec65373b59044d55e9a4db6319bfb964936461150260), [`0xeab6adef…`](https://explorer-studio.genlayer.com/tx/0xeab6adef5478a885a4d3d37d5e776ffdd3275f998cd3083229f5ecc430c73a62), [`0xd7f240b4…`](https://explorer-studio.genlayer.com/tx/0xd7f240b4eb3c4aa9a4ddc838c2c0efdcd70e2756561d4aaed2129998b79ace09), [`0x04bd7a1e…`](https://explorer-studio.genlayer.com/tx/0x04bd7a1e98e9e5a39bc658dec9662cc90fc3ec472f5ecb59c3d6ece1efca3ea4), [`0x54dac9a3…`](https://explorer-studio.genlayer.com/tx/0x54dac9a3b18458759ebcb6ea9b3985b3fded33a9d739bef5eac2b706031d0bc1), [`0xe58f708c…`](https://explorer-studio.genlayer.com/tx/0xe58f708c822ad6ba8e737883a6c427dd56c014d9731b01536bb390ba19110417), [`0x41a59d5f…`](https://explorer-studio.genlayer.com/tx/0x41a59d5f1f4629c33468845a75224f875e28375fae4b3f58704ccb0ff0b4d37b), [`0xccb0b20e…`](https://explorer-studio.genlayer.com/tx/0xccb0b20e4706c0b18b2c9b19de7c5130ee663c082a3e3ff5b2e4a9c102494d9b), [`0x52219d33…`](https://explorer-studio.genlayer.com/tx/0x52219d33d5df61e2c7b86b05bac706ab2e869ecb84cd2496d39c996f0b4ed49a), [`0xd2000e5a…`](https://explorer-studio.genlayer.com/tx/0xd2000e5ae925c03c99fb85703c5f26bf54e50e3574fed16291e418ffba0c1469), [`0xbe0619ad…`](https://explorer-studio.genlayer.com/tx/0xbe0619adc7f0861bc64204841c937c074a5d59834639563038db40084ab90660), [`0x1344e3e2…`](https://explorer-studio.genlayer.com/tx/0x1344e3e21ca8b8797a4387a06167cd8460d9b9b9b9a36e112aa85b80b9294ea8), [`0xd9d49e64…`](https://explorer-studio.genlayer.com/tx/0xd9d49e649b5a134b53e5ce4aa0a8558a6e11061fd33dc2f6e151fe2603a01cdc), [`0x0a7a372f…`](https://explorer-studio.genlayer.com/tx/0x0a7a372f6fdc8a87c5070787e963d60167a53b939ec9eacb15b1b5c85a9bd20b), [`0x774ac5cc…`](https://explorer-studio.genlayer.com/tx/0x774ac5cc93514b424ed640f882767e5f5d327f790a43e89ae396d6b03349627d), [`0xfcdfaa3f…`](https://explorer-studio.genlayer.com/tx/0xfcdfaa3f3f89809f924d404ad84c50e1dbeba63b84fa2e3109fc8e4405d57267), [`0x269c987f…`](https://explorer-studio.genlayer.com/tx/0x269c987fc7875be789c5f89939456886ef1f8c3ca2acba480b25b48469f2c572), [`0x9c597e36…`](https://explorer-studio.genlayer.com/tx/0x9c597e36e63979a6e39a20368347f89cb0106bd7b4e5a42638d699ff5ab505aa), [`0x6c5a1764…`](https://explorer-studio.genlayer.com/tx/0x6c5a1764f48ba0e02554248fd32b8658b6f7d5d62d9eec0fe31f847566bd71fc)

## ✕ summarize / strict: STALLS

**Likely to stall: 0 of 24 runs agreed in round 1, 24 ended UNDETERMINED after 4 rounds. Likely cause: strict_eq on free text. Switch to a canonicalised value or a code validator.**

- Method `summarize`, arguments `["strict"]`
- Principles in this method: `strict_eq`
- Outcomes: undetermined 24; rounds used: mean 4.00, max 4
- Validator seats over all rounds: 0 agree, 219 disagree, 165 idle, 0 timeout (43% idle)
- Decided in a median 92.4 s (p90 144.4 s); finalized in a median 131.8 s; fee 318.6 ×10¹² base units on average (4.0 rounds' worth)

Leader outputs proposed (all rounds, most common first):

- 3× `"Northwind Labs reported third-quarter revenue of $412 million, up 9 percent, driven by cloud storage. Operating margin fell to 14 percent from 16 percent on h…`
- 3× `"Northwind Labs' third-quarter revenue rose 9% to $412 million, though operating margin fell to 14% due to data-center costs. The company announced a $150 mill…`
- 3× `""`
- 2× `"Northwind Labs reported third-quarter revenue of $412 million, up 9 percent, driven by cloud storage. Operating margin fell to 14 percent from 16 percent due …`
- 2× `"A five-year observational study of 1,200 adults found that those sleeping seven to eight hours scored highest on recall tests. Participants sleeping under six…`
- 1× `"Northwind Labs’ Q3 revenue rose 9% to $412 million on cloud storage; operating margin fell to 14% on higher data-center costs. It kept its outlook, announced …`

| Validator model | Agree | Disagree | Idle | Timeout |
|---|---|---|---|---|
| `claude-sonnet-5.5` | 0 | 40 | 6 | 0 |
| `deepseek-v4.1-flash-1017` | 0 | 7 | 6 | 0 |
| `gemini-3.5-flash-lite` | 0 | 20 | 32 | 0 |
| `gemma-4-31b-it` | 0 | 13 | 2 | 0 |
| `glm-5.3` | 0 | 5 | 14 | 0 |
| `gpt-6.1-sol` | 0 | 76 | 61 | 0 |
| `gpt-oss-120b` | 0 | 16 | 6 | 0 |
| `grok-4.3` | 0 | 4 | 3 | 0 |
| `kimi-k2.7-code` | 0 | 8 | 9 | 0 |
| `minimax-m3` | 0 | 12 | 16 | 0 |
| `mistral-large-2512` | 0 | 15 | 2 | 0 |
| `qwen3.8-27b` | 0 | 3 | 8 | 0 |

What to change:

1. PF101: Return a canonical value instead (a label from a fixed list, a number, a hash of normalised text), or keep the text and judge it with gl.vm.run_nondet and a validator written in code (length, allowed words, facts present in the source). Evidence: research/equivalence-benchmark/README.md, section 3, row summarize/strict.
2. These runs cost on average 4.0 rounds' worth of fee; every extra round is paid again. Evidence: research/equivalence-benchmark/README.md, section 3.

Transactions: [`0x2318af5b…`](https://explorer-studio.genlayer.com/tx/0x2318af5be292cb88d6f9f29011a427fec6512f476a2fffef051980948061ed36), [`0x6dedc030…`](https://explorer-studio.genlayer.com/tx/0x6dedc030559b4c515beb2f63b2003804495a88d7e97621d0e898a99ac90360a8), [`0xeca9d0b3…`](https://explorer-studio.genlayer.com/tx/0xeca9d0b3d34523b54793e4f3d8457755bbf2138049cddfa3a435c6a911a5a091), [`0x8d1a0de8…`](https://explorer-studio.genlayer.com/tx/0x8d1a0de88776bf936641cd2355886a1bc54b3ea55846c92fb0b59a97f02753a5), [`0x23197e4e…`](https://explorer-studio.genlayer.com/tx/0x23197e4edb2a4993053cda36e8039a9c785a2ce1a948a438b0d87df43daab23e), [`0x7fed0dc8…`](https://explorer-studio.genlayer.com/tx/0x7fed0dc8a3be6cc25f6daff974256ca15d907d57667a50ae433397f29ea8cfc9), [`0x7398a9b6…`](https://explorer-studio.genlayer.com/tx/0x7398a9b64eea230ba4fdd29e05b32c294a8b0c1310f8e044c52f09f2e342969f), [`0x958230ce…`](https://explorer-studio.genlayer.com/tx/0x958230ce85b03845448f23cddae665d89a15abbf5fa7eb750e78fb5f56a43152), [`0x99288855…`](https://explorer-studio.genlayer.com/tx/0x99288855d0d29bbeb430a992a58938b1f0c066659b02e5b3e0c150c646262232), [`0xd5545685…`](https://explorer-studio.genlayer.com/tx/0xd5545685d82d59b3e821976d1eb55742715e45fc8c16bf5fa39fac53712f72cb), [`0x5b0407da…`](https://explorer-studio.genlayer.com/tx/0x5b0407dab2090e886ab02a0b8e8a1bff043d4b8ba995827513374862eff91ecf), [`0xe515d76c…`](https://explorer-studio.genlayer.com/tx/0xe515d76c15a60feed7a65c86df461ddfacc9343241242d953297ad0a11092d19), [`0xdbc1ccf8…`](https://explorer-studio.genlayer.com/tx/0xdbc1ccf856ddbf06e2d0fdf35c051d74ed44ec955597718a7cd00effefb8e916), [`0xc5723fec…`](https://explorer-studio.genlayer.com/tx/0xc5723fece1be13beb500e95601a814976faf44c38a1776c9ff400bf3853b17bd), [`0xb16f80b0…`](https://explorer-studio.genlayer.com/tx/0xb16f80b0991e0b884e554e2b70868791a5022aac5b8617a50dc119b5b36498ac), [`0xf0487dce…`](https://explorer-studio.genlayer.com/tx/0xf0487dcee2b9eb3899b1e39f2a801386dabe9a804bc9e26a2a7f09a69fdcf192), [`0x59a36bab…`](https://explorer-studio.genlayer.com/tx/0x59a36bab2621e6e8403ede3c42bb594f9e75445a2728359b3f255db97f5adb8a), [`0x5ab8d634…`](https://explorer-studio.genlayer.com/tx/0x5ab8d6345f578f01e6b22453d5ee0bc22a4842a829e9e02ee0adf98c7bf265f1), [`0x2fcd28d6…`](https://explorer-studio.genlayer.com/tx/0x2fcd28d678161b2642559745989506761dd2d19552958b9f93cb2ef43c6ea342), [`0xff17ac72…`](https://explorer-studio.genlayer.com/tx/0xff17ac72dc83b83fbcade832a9c5cea76cc4db30bd8182420fd5d818c400d145), [`0x10d6d1ba…`](https://explorer-studio.genlayer.com/tx/0x10d6d1bab54248d8a4c79d67d431de458d3d21251cc2f99f66e9ff05daded0ef), [`0xdf259a8c…`](https://explorer-studio.genlayer.com/tx/0xdf259a8c5c399a870360305b1401064ae1e9e1d846decced1a393bcf4886e3b7), [`0x3228d2c5…`](https://explorer-studio.genlayer.com/tx/0x3228d2c52fe6ffd6d81fde1aea535cbacf166bede82d7943aee889fcb22e7099), [`0x2b5d0cbc…`](https://explorer-studio.genlayer.com/tx/0x2b5d0cbc2840d1dc87d701f40c5310671149122836fdf6ff18df61096b868e77)

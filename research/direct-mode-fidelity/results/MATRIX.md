# Results matrix

Arm A = genlayer-test 0.29.2 (runner `1jb45aa8…`, same as studionet). B = genlayer-test `aa8f27f`, C = genlayer-test 0.30.2 (both runner `1zr6nqk5…`).

* Controls matching in A: **10/10**; studionet repeat identical: **2/2**; comparison valid: **True**
* Test cases decided in A: **61**, divergent: **39**, predictions correct: **57/61**
* Divergences by documentation class (A): {"D-mock": 1, "L1": 1, "L4": 1, "undocumented": 36}
* Same verdict as A: B 59/61, C 59/61 (B/C not applicable: ROLL04, UERR02)
* Direct result differs between its two runs (A): HASH01, HASH02, HASH03, RET05

| Case | Class | What | Studionet (GenVM) | Direct A | A | Fields | B | C | Predicted | Docs | Studionet txs |
|---|---|---|---|---|---|---|---|---|---|---|---|
| CTL01 | control | integer arithmetic | ok int 5 | ok int 5 | **match** |  | match | match | match |  | `0x1b5e9b01…` `0x1b38717f…` |
| CTL02 | control | string building | ok str 0-1-4-9-16-25 | ok str 0-1-4-9-16-25 | **match** |  | match | match | match |  | `0x0a9fa711…` `0xf0b7fa00…` |
| CTL03 | control | TreeMap insert and read | ok str 12 | ok str 12 | **match** |  | match | match | match |  | `0x95ccfbe6…` `0x92f620e2…` |
| CTL04 | control | u256 storage arithmetic | ok int 123 | ok int 123 | **match** |  | match | match | match |  | `0x69925d41…` `0xb4d6afe1…` |
| CTL05 | control | DynArray append | ok list | ok list | **match** |  | match | match | match |  | `0x5ba2ccee…` `0xfc83620d…` |
| CTL06 | control | sorted list return | ok list | ok list | **match** |  | match | match | match |  | `0x3dc6bda1…` `0x75e54bcf…` |
| CTL07 | control | dict return | ok dict | ok dict | **match** |  | match | match | match |  | `0xe0d41b45…` `0xf0b77d49…` |
| CTL08 | control | bytes argument echo | ok bytes 00ff10 | ok bytes 00ff10 | **match** |  | match | match | match |  | `0xb6a29ec3…` `0x32b6d2f3…` |
| CTL09 | control | unicode string echo | ok str héllo ✓ 世界 | ok str héllo ✓ 世界 | **match** |  | match | match | match |  | `0x4ebc8829…` `0x0b62f2d3…` |
| CTL10 | control | big integer echo | ok int 160693804425899027… | ok int 160693804425899027… | **match** |  | match | match | match |  | `0xa47b89b6…` `0x13d2b7ce…` |
| EXC01 | builtin-exception | ValueError | error | error ValueError | **match** |  | match | match | match |  | `0xea414864…` `0x42d14a58…` |
| EXC02 | builtin-exception | ZeroDivisionError | error | error ZeroDivisionError | **match** |  | match | match | match |  | `0x2815e534…` `0x4122fd08…` |
| EXC03 | builtin-exception | custom Exception subclass | error | error DmfError | **match** |  | match | match | match |  | `0x57d9dc75…` `0x412cc5c9…` |
| ROLL01 | rollback | write then UserError | rollback | rollback | **diverge** | storage | diverge | diverge | diverge | undocumented | `0x0fb1b1f9…` `0x41e7415e…` |
| ROLL02 | rollback | write then ValueError | error | error ValueError | **diverge** | storage | diverge | diverge | diverge | undocumented | `0x1a7261cc…` `0x1ffa705c…` |
| ROLL03 | rollback | TreeMap insert then UserError | rollback | rollback | **diverge** | storage | diverge | diverge | diverge | undocumented | `0x7849b452…` `0xe8915619…` |
| ROLL04 | rollback | write then user_error_immediate | rollback | rollback | **diverge** | storage | not_applicable | not_applicable | diverge | undocumented | `0x90e8dd84…` `0xe2459ebd…` |
| UERR01 | usererror-vmerror | UserError without writes | rollback | rollback | **match** |  | match | match | match |  | `0x79ddba1d…` `0x175ed629…` |
| UERR02 | usererror-vmerror | user_error_immediate without writes | rollback | rollback | **match** |  | not_applicable | not_applicable | match |  | `0x7cb87571…` `0x4de0fa00…` |
| UERR03 | usererror-vmerror | sys.exit(0) inside a method | ok null | error SystemExit | **diverge** | outcome | diverge | diverge | match | undocumented | `0x2592a7c7…` `0xb1619a0e…` |
| OVF01 | int-overflow | store u256(2**256) | error | error OverflowError | **match** |  | match | match | match |  | `0x070b8547…` `0x4791adce…` |
| OVF02 | int-overflow | u256 arithmetic leaves the range in a return | ok int 115792089237316195… | ok int 115792089237316195… | **match** |  | match | match | match |  | `0x84fdd38e…` `0x4a73cbfc…` |
| FLT01 | float | return a float | error | ok float | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0xd11e313e…` `0x2195acb9…` |
| FLT02 | float | float arithmetic as text | ok str 0.3000000000000000… | ok str 0.3000000000000000… | **match** |  | match | match | match |  | `0x624d187e…` `0xabe7293b…` |
| FLT03 | float | transcendental functions as text | ok str 3.0041660239464334… | ok str 3.0041660239464334… | **match** |  | match | match | match |  | `0x3bb459a8…` `0xd28cf6b5…` |
| FLT04 | float | return NaN | error | ok float | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0x3864b8f8…` `0x19bf85bb…` |
| REC01 | recursion | recursion 5000 deep at the default limit | error | ok int 5000 | **diverge** | outcome | diverge | diverge | match | undocumented | `0x5bf158dc…` `0xe0d50cf0…` |
| REC02 | recursion | limit raised, recursion 100000 deep | ok int 100000 | ok int 100000 | **match** |  | match | match | diverge |  | `0xe0f20d04…` `0xf1ff1791…` |
| BIG01 | large-return | return a 2 MB string | ok str | ok str | **match** |  | match | match | match |  | `0xe96643ed…` `0x6195df73…` |
| BIG02 | large-return | allocate 1 GiB then return its length | ok int 1073741824 | ok int 1073741824 | **match** |  | match | match | diverge |  | `0x77a6df32…` `0x3ceaad5a…` |
| HASH01 | hash-set-order | hash() of a str | ok int -421844245 | ok int 649704400351782482… | **diverge** (unstable) | value | diverge | diverge | diverge | undocumented | `0x7941156f…` `0x62dc27a1…` |
| HASH02 | hash-set-order | iteration order of a set of str | ok list | ok list | **diverge** (unstable) | value | diverge | diverge | diverge | undocumented | `0xa5561507…` `0x20427ed6…` |
| HASH03 | hash-set-order | random.randint | ok int 892216374 | ok int 85642346 | **diverge** (unstable) | value | diverge | diverge | diverge | undocumented | `0x7bab457f…` `0x040d9fba…` |
| TIME01 | datetime-warp | datetime.now(UTC) equals the message datetime | ok bool True | ok bool True | **match** |  | match | match | match |  | `0xe2b761c1…` `0xaef1a1b8…` |
| TIME02 | datetime-warp | time.time() agrees with the message datetime | ok bool True | ok bool False | **diverge** | value | diverge | diverge | diverge | undocumented | `0x9f3ea1a2…` `0x0dc8733b…` |
| TIME03 | datetime-warp | date.today() agrees with the message date | ok bool True | ok bool False | **diverge** | value | diverge | diverge | diverge | undocumented | `0x89d2640b…` `0xc334a113…` |
| TIME04 | datetime-warp | datetime.utcnow() agrees with the message datetime | ok bool True | ok bool False | **diverge** | value | diverge | diverge | diverge | undocumented | `0x89c01278…` `0x2e633225…` |
| STO01 | storage-types | dataclass in storage | ok str 3q | ok str 3q | **match** |  | match | match | match |  | `0x44be8fd2…` `0x5f15d871…` |
| STO02 | storage-types | return the TreeMap object | ok dict | ok TreeMap | **diverge** | value | diverge | diverge | diverge | undocumented | `0x4105c3ec…` `0xcfccd6a2…` |
| STO03 | storage-types | return the DynArray object | ok list | ok DynArray | **diverge** | value | diverge | diverge | diverge | undocumented | `0x9a29e3d7…` `0xb4a993c3…` |
| STO04 | storage-types | return a stored dataclass | ok dict | ok P | **diverge** | value | diverge | diverge | diverge | undocumented | `0x3b6b4d87…` `0x7a2aec98…` |
| RET01 | return-encoding | return a tuple | ok list | ok tuple | **diverge** | value | diverge | diverge | diverge | undocumented | `0x8b079d6b…` `0x5fa114e2…` |
| RET02 | return-encoding | return a dict with int keys | error | ok dict | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0xf6dfb628…` `0x0966eb33…` |
| RET03 | return-encoding | return a set | error | ok set | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0xd5c86eea…` `0xc1c0a47e…` |
| RET04 | return-encoding | return an Address | ok addr ababababababababab… | ok addr ababababababababab… | **match** |  | match | match | match |  | `0x1046deda…` `0x4fcdb722…` |
| RET05 | return-encoding | return a plain object | error | ok Box | **diverge** (unstable) | outcome | diverge | diverge | diverge | undocumented | `0x157d39fd…` `0x4253c4c7…` |
| CALL01 | calldata-edges | 2**256+5 passed to a u256 parameter | ok int 115792089237316195… | ok int 115792089237316195… | **match** |  | match | match | match |  | `0xb397383f…` `0x92327418…` |
| CALL02 | calldata-edges | empty str and empty bytes | ok list | ok list | **match** |  | match | match | match |  | `0x4c4c4717…` `0xdd3fff0f…` |
| CALL03 | calldata-edges | too many positional arguments | error | error TypeError | **match** |  | match | match | match |  | `0xe3855469…` `0x2244c6ed…` |
| DISP01 | dispatch | call an undecorated method | error | ok str helper | **diverge** | outcome, storage | diverge | diverge | diverge | undocumented | `0x5022a24c…` `0x49b16744…` |
| DISP02 | dispatch | send value to a non-payable write | error | ok int 1 | **diverge** | outcome, storage | diverge | diverge | diverge | undocumented | `0xcc59441e…` `0x1ad8c6a0…` |
| DISP03 | dispatch | view method that writes storage, called as a read | ok int 1 | ok int 1 | **diverge** | storage | diverge | diverge | diverge | undocumented | `0x5835923c…` |
| DISP04 | dispatch | call a @gl.private method | error | ok str secret | **diverge** | outcome, storage | diverge | diverge | diverge | undocumented | `0x2344c13a…` `0x173e4ae1…` |
| MSG01 | message-emission | emit_transfer more than the contract holds | error | ok str sent | **diverge** | outcome, storage | diverge | diverge | diverge | L4 | `0xdbb1478f…` `0x2e4ba26c…` |
| MSG02 | message-emission | emit a message inside a nondet block | error | error RuntimeError | **match** |  | match | match | match |  | `0x3d12d2ff…` `0x00ca96ce…` |
| NDW01 | mock-web | body of a pinned file | ok str 9db8336874ca896ae3… | ok str 9db8336874ca896ae3… | **match** |  | match | match | match |  | `0x5422a280…` `0xf2ab5a83…` |
| NDW02 | mock-web | response headers present | ok bool True | ok bool False | **diverge** | value | diverge | diverge | diverge | undocumented | `0xa6d03791…` `0x4c900989…` |
| NDW03 | mock-web | render(mode=text) of the pinned file | ok str 96963b97380f5181cd… | ok str 9db8336874ca896ae3… | **diverge** | value | diverge | diverge | diverge | undocumented | `0x5b028db1…` `0x07ba0b22…` |
| NDW04 | mock-web | web.get outside any nondet block | error | ok int 200 | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0xada35c49…` `0x4b6bc61e…` |
| NDW05 | mock-web | unmocked fetch in Direct | ok int 200 | error MockNotFoundError | **diverge** | outcome | diverge | diverge | diverge | D-mock | `0xcb34495c…` `0x7ba4826f…` |
| NDL01 | mock-llm | type of a numeric-looking reply | ok str str | ok str int | **diverge** | value | diverge | diverge | diverge | undocumented | `0x3a4cde01…` `0x896d5d8e…` |
| NDL02 | mock-llm | type of a JSON-looking reply without response_format | ok str str | ok str dict | **diverge** | value | diverge | diverge | diverge | undocumented | `0x264abebf…` `0x2cfc20ea…` |
| NDL03 | mock-llm | exec_prompt outside any nondet block | error | ok str hello | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0xa476e675…` `0xcd187a4a…` |
| NDV01 | nondet-semantics | validator that always disagrees | no_consensus | ok str x | **diverge** | outcome, storage | diverge | diverge | diverge | L1 | `0xafc8b69d…` `0x0b6d78f4…` |
| NDV02 | nondet-semantics | leader returns a float | error | ok str 0.25 | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0x5b529540…` `0xb5f68032…` |
| NDV03 | nondet-semantics | storage write inside the leader function | error | ok str done | **diverge** | outcome, storage | diverge | diverge | diverge | undocumented | `0x0bbe6254…` `0xfa8b56bf…` |
| NDV04 | nondet-semantics | strict_eq on a deterministic value | ok str same | ok str same | **match** |  | match | match | match |  | `0xf77eaa93…` `0x29b3ee41…` |
| SBX01 | sandbox-env | sys.platform | ok str wasi | ok str linux | **diverge** | value | diverge | diverge | diverge | undocumented | `0x3f2e04d6…` `0x47d8001c…` |
| SBX02 | sandbox-env | read a host file | error | ok int 1 | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0x204283ff…` `0x175f0698…` |
| SBX03 | sandbox-env | start a thread | error | ok int 1 | **diverge** | outcome | diverge | diverge | diverge | undocumented | `0x4379ee5c…` `0xe380626c…` |
| DEP01 | storage-types | float storage field | deploy_ok | deploy_ok | **match** |  | match | match | match |  | `0xa30f2afe…` |

Documentation classes: **L1** = direct-runner.md:374 'Full multi-validator consensus'; **L2** = direct-runner.md:375 'Actual RPC/network calls'; **L3** = direct-runner.md:376 'Gas metering'; **L4** = direct-runner.md:377 'Cross-contract calls via address'; **L5** = direct-runner.md:378 'Persistence between test runs'; **D-mock** = direct-runner.md:230,489 'Direct mode requires mocking gl.nondet operations'; **D-pickle** = direct-runner.md:345 'Direct mode skips this [cloudpickle]'; **undocumented** = no line of direct-runner.md states this behaviour

# glevidence live evidence: EvidenceCourt on GenLayer studionet

Network: GenLayer studionet. Contract (EvidenceCourt, `contracts/evidence_court.py`): [`0xF0C9e0b765A227921577d902F6e5c126d1e4C8C0`](https://explorer-studio.genlayer.com/address/0xF0C9e0b765A227921577d902F6e5c126d1e4C8C0). Run with `scripts/live_run.py` between 2026-12-04T18:44:01Z and 2026-12-04T19:11:36Z (UTC, decision times).
SHA-256 of the deployed source, equal to `contracts/evidence_court.py` in this folder: `abd5c71b44d4f80fee8f01084b29603492456690c7745559b6978e00b8c85eb6`. Raw record with every returned evidence record and vote: [live/run.json](live/run.json); derived numbers: [live/summary.json](live/summary.json).

**32 transactions** (budget 50). Consensus results: 26 MAJORITY_AGREE, 6 MAJORITY_DISAGREE.

Votes are the final round's, as the receipt lists them (`idle` validators were not selected or did not run). `capture` transactions were sent with at most one leader rotation.

## 1. Do validators agree on the evidence hash?

One `capture` transaction per endpoint and policy. The leader fetched, canonicalised and hashed; every validator fetched the URL itself and voted on whether its own view matched the leader's.

* **raw**: sha256 of the bytes as received.
* **canonical**: the `auto` profile: JSON parsed and re-serialised with sorted keys and verbatim numbers; HTML reduced to visible text by glshield; text with Unicode, line ends and spaces normalised.
* **canonical+digits**: the same snapshot (and the same sha256 recorded), but validators compare it with every run of digits masked.

| Endpoint | Kind | Policy | Consensus | Votes | Format | Snapshot bytes | sha256 (first 16) | Transaction |
|---|---|---|---|---|---|---:|---|---|
| raw.githubusercontent.com | static | raw | MAJORITY_AGREE | 5 agree | raw | 2582 | `ec242de3733d5d92` | [`0xf824ac53…`](https://explorer-studio.genlayer.com/tx/0xf824ac53e6df9070cf20fd9b4b8720ce650a6fd3e6de97e40ecce00e849de0cd) |
| raw.githubusercontent.com | static | canonical | MAJORITY_AGREE | 3 agree, 2 idle | html | 2536 | `2fe0bcc5b2f65334` | [`0x85d9e083…`](https://explorer-studio.genlayer.com/tx/0x85d9e083d7d47641645a396afe3264c76e33cbe35db73b5c0033869873463d4d) |
| raw.githubusercontent.com | static | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | html | 2536 | `2fe0bcc5b2f65334` | [`0xc57fcccd…`](https://explorer-studio.genlayer.com/tx/0xc57fcccd899db89c3fc4ec148a0875fb260bfcfd215069ff30ac68ecca4ce272) |
| earthquake.usgs.gov | static | raw | MAJORITY_AGREE | 4 agree, 1 idle | raw | 65536 (cut) | `5fa26842f6169915` | [`0x87245af8…`](https://explorer-studio.genlayer.com/tx/0x87245af83c1c627b1deb3118e44a1201ce7a568c8ea547b8ff6d12262271eb97) |
| earthquake.usgs.gov | static | canonical | MAJORITY_AGREE | 3 agree, 2 idle | json | 65536 (cut) | `e405707a138b7862` | [`0x86ad33e7…`](https://explorer-studio.genlayer.com/tx/0x86ad33e77e34fae16f2e0c46dd6fa532febfeee7e28f0bcf6c1341096fcd8ac9) |
| earthquake.usgs.gov | static | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | json | 65536 (cut) | `e405707a138b7862` | [`0xaf5c10c9…`](https://explorer-studio.genlayer.com/tx/0xaf5c10c9be07c908333ce2b2f38fcd98b0de5b3b1c42ac8bc913db9e8535657f) |
| api.osv.dev | static | raw | MAJORITY_DISAGREE | 2 agree, 3 disagree | raw | 20722 | `27ca1e4ec04ec43a` | [`0x992aa2b1…`](https://explorer-studio.genlayer.com/tx/0x992aa2b115497340b247c9eb78c5f3ed14a81c5dd41237cd3f6de438f33f6c61) |
| api.osv.dev | static | canonical | MAJORITY_AGREE | 3 agree, 2 idle | json | 20717 | `3f475703fd0c7f3b` | [`0x6a28fe99…`](https://explorer-studio.genlayer.com/tx/0x6a28fe99a04636c0f7fa7f37887224971d6bebde0477a3e3b72e869f1d842a31) |
| api.osv.dev | static | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | json | 20717 | `3f475703fd0c7f3b` | [`0x9b8a43d9…`](https://explorer-studio.genlayer.com/tx/0x9b8a43d9ed33908da159a68e44ef1d6e3c4e5505d9295e4a2fd723c6919021b7) |
| arxiv.org | static | raw | MAJORITY_AGREE | 5 agree | raw | 43071 | `af8c8702f1c65b70` | [`0xfd0a0f9d…`](https://explorer-studio.genlayer.com/tx/0xfd0a0f9db969b0562ad54d84d24b491835d3d3c1f25a02e9d9db319360292c82) |
| arxiv.org | static | canonical | MAJORITY_AGREE | 3 agree, 2 idle | html | 4507 | `6a2f778fb9316d3e` | [`0x72db8cbc…`](https://explorer-studio.genlayer.com/tx/0x72db8cbcde3868c2082ff06992cc2c5352501df7639a8e3f1d7ed9620a23d687) |
| arxiv.org | static | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | html | 4507 | `6a2f778fb9316d3e` | [`0x779b27dc…`](https://explorer-studio.genlayer.com/tx/0x779b27dce02b2493b780cc3a92fd5c91819c7feb60082b3044b2f9f1e2c727d0) |
| github.com | volatile | raw | MAJORITY_DISAGREE | 3 disagree, 2 idle | raw | 65536 (cut) | `8e9dc1f9950071f6` | [`0x12e1c5ae…`](https://explorer-studio.genlayer.com/tx/0x12e1c5ae05229883253f7fa040559dd6623911e04dac7cd37904878c74e16a74) |
| github.com | volatile | canonical | MAJORITY_AGREE | 4 agree, 1 idle | html | 4309 | `45087334f8008bdd` | [`0xf5500877…`](https://explorer-studio.genlayer.com/tx/0xf5500877af67698771f6940162f32fb57d5e211efbab1766ac6402a16d4eeaaa) |
| github.com | volatile | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | html | 4309 | `45087334f8008bdd` | [`0x55421749…`](https://explorer-studio.genlayer.com/tx/0x55421749a4286730903cb9d9c109e74a7f0f343747fb68aef5d152d775bb071c) |
| docs.genlayer.com | static | raw | MAJORITY_AGREE | 3 agree, 2 idle | raw | 65536 (cut) | `eea387ad5aa9845b` | [`0x3696cb84…`](https://explorer-studio.genlayer.com/tx/0x3696cb846a21ce68fc9565d38892f869b3ad89e3c393423acac53beed5fd61dd) |
| docs.genlayer.com | static | canonical | MAJORITY_AGREE | 3 agree, 2 idle | html | 6241 | `0fbd505adca99425` | [`0x429c767e…`](https://explorer-studio.genlayer.com/tx/0x429c767e0656127990b6da6337ba4b914cfc01a0a32a3370d95d71f06ed9ff34) |
| docs.genlayer.com | static | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | html | 6241 | `0fbd505adca99425` | [`0xabc9a8fb…`](https://explorer-studio.genlayer.com/tx/0xabc9a8fbbd10bdc265b8bf86c023474f020abc9b7d149c2c62e3f8839f913e66) |
| api.open-meteo.com | volatile | raw | MAJORITY_DISAGREE | 3 disagree, 2 idle | raw | 475 | `46fc8dae320a8822` | [`0x964ceb0e…`](https://explorer-studio.genlayer.com/tx/0x964ceb0e74864913e66deb2aa7a4f3f9c365b65a8fa1b9850e5c365cb8a47dd8) |
| api.open-meteo.com | volatile | canonical | MAJORITY_DISAGREE | 3 disagree, 2 idle | json | 475 | `cc3dcfe134788a07` | [`0xd41c1136…`](https://explorer-studio.genlayer.com/tx/0xd41c1136fc8e7dcd60ab7b5c0387eae78dcac9e1180adc784024a8d6a131dd08) |
| api.open-meteo.com | volatile | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | json | 474 | `f1b33c7b2b6c4c5d` | [`0x85285c39…`](https://explorer-studio.genlayer.com/tx/0x85285c3989b61bf8d05f10fb958d6f2994679540079d6b097cb554d1124e6389) |
| eth.blockscout.com | volatile | raw | MAJORITY_AGREE | 3 agree, 2 idle | raw | 5933 | `719c8481725b1b25` | [`0xc962f5d7…`](https://explorer-studio.genlayer.com/tx/0xc962f5d7afa63755b8d6148a4854d8c5642473257fdd9c66853406f0966967de) |
| eth.blockscout.com | volatile | canonical | MAJORITY_AGREE | 3 agree, 2 idle | json | 6471 | `748da0b53114aaf1` | [`0x52431efb…`](https://explorer-studio.genlayer.com/tx/0x52431efb6b2813f260d821a0e6c4bd298e7f487925cdd3e41ba7bc31b9d40993) |
| eth.blockscout.com | volatile | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | json | 7172 | `acb02b9b776bcd3f` | [`0xe48aeac9…`](https://explorer-studio.genlayer.com/tx/0xe48aeac9f249daafb618617ec013611871768bef541728e01ccf2cd9128b575c) |
| cloudflare.com | volatile | raw | MAJORITY_DISAGREE | 3 disagree, 2 idle | raw | 206 | `dd15fd7e7f25b2e9` | [`0x4aac901b…`](https://explorer-studio.genlayer.com/tx/0x4aac901bf1e87ac6ede2557143af2a4e8a7b6041aafc110c45769ab1a5a1fdc4) |
| cloudflare.com | volatile | canonical | MAJORITY_DISAGREE | 3 disagree, 2 idle | text | 200 | `24e034b00db8e0d6` | [`0xc2af92ee…`](https://explorer-studio.genlayer.com/tx/0xc2af92ee358ca0f49942f118d36dc0c8fd691ae56252c3d0d1b08ea5e353274e) |
| cloudflare.com | volatile | canonical+digits | MAJORITY_AGREE | 3 agree, 2 idle | text | 200 | `d84f9a02294cfe2b` | [`0xf6ecab63…`](https://explorer-studio.genlayer.com/tx/0xf6ecab633d1636e2c9719f65c96e99beb48d0531b965f1f6c09b19ef42bc5c21) |

## 2. Appeal replay: the page changed, the evidence did not

`judge` captured Open-Meteo's current weather for London with the profile `{"profile": "json", "drop": ["generationtime_ms"]}` and exact comparison, then answered on the agreed snapshot. `tools/archive.py` took the snapshot out of that transaction and checked it against contract storage. `recheck` fetched the page again after Open-Meteo's next observation; `appeal` presented the archived file, and then a copy with one digit of the temperature changed. Steps marked `note` in run.json were logged from the decided transaction after the run (a concurrent writer had overwritten the first log).

**judge:open-meteo** (MAJORITY_AGREE, 3 agree, 2 idle): [`0x3876c3e2…`](https://explorer-studio.genlayer.com/tx/0x3876c3e2dfe54405a3f394a94e09b3254c0a5f90aea4c322ae65849497e55a54)

```json
{
 "answer": "YES",
 "evidence": {
  "cid": "bafkreic244gz5knqk2dsj3evq7xyi35wh7b7vwvvururpk2tndotpvgctq",
  "fetched_at": "2026-12-04T18:44:04Z",
  "fmt": "json",
  "level": "exact",
  "method": "GET",
  "ok": true,
  "profile": {
   "drop": [
    "generationtime_ms"
   ],
   "profile": "json"
  },
  "profile_id": "0645a5568daf96ed",
  "sha256": "5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c",
  "size": 435,
  "status": 200,
  "truncated": false,
  "url": "https://api.open-meteo.com/v1/forecast?latitude=51.5&longitude=-0.12&current_weather=true",
  "v": "glevidence/1",
  "view": "5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c"
 },
 "id": 1,
 "snapshot_chars": 433,
 "status": "OK"
}
```

**recheck:open-meteo** (MAJORITY_AGREE, 3 agree, 2 idle): [`0x04ba312f…`](https://explorer-studio.genlayer.com/tx/0x04ba312fcc3bc37d341cc83a0c744c85e768bf94c16678b9ad53bd4aebc59bea)

```json
{
 "id": 10,
 "kind": "recheck",
 "live": {
  "cid": "bafkreicmsw5lifgi4ssls47ui44ntzdwlqekm5speeawmudj664cmxy7qy",
  "fetched_at": "2026-12-04T19:02:50Z",
  "fmt": "json",
  "level": "exact",
  "method": "GET",
  "ok": true,
  "profile": {
   "drop": [
    "generationtime_ms"
   ],
   "profile": "json"
  },
  "profile_id": "0645a5568daf96ed",
  "sha256": "4c95bab414c8e4a4b973f44738d9e4765c08a6764f2101665069f7b8265f1f86",
  "size": 435,
  "status": 200,
  "truncated": false,
  "url": "https://api.open-meteo.com/v1/forecast?latitude=51.5&longitude=-0.12&current_weather=true",
  "v": "glevidence/1",
  "view": "4c95bab414c8e4a4b973f44738d9e4765c08a6764f2101665069f7b8265f1f86"
 },
 "of": 1,
 "same_snapshot": false,
 "same_view": false
}
```

**appeal:archived** (MAJORITY_AGREE, 3 agree, 2 idle): [`0x7309e368…`](https://explorer-studio.genlayer.com/tx/0x7309e368f79119ea100bda742ad7dcbf483d506a1761ed27508f4de06bb236dd)

```json
{
 "answer": "YES",
 "at": "2026-12-04T19:04:45Z",
 "check": "MATCH",
 "digest": "5ae70d9ea9b05687",
 "evidence_verified": true,
 "id": 14,
 "kind": "appeal",
 "of": 1,
 "original_answer": "YES",
 "presented_sha256": "5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c",
 "same_digest": true,
 "status": "OK",
 "upheld": true
}
```

**appeal:tampered** (MAJORITY_AGREE, 3 agree, 2 idle): [`0xbb6f6169…`](https://explorer-studio.genlayer.com/tx/0xbb6f6169cfb5bc1ad2c03ba4aeb9eb436fd20f696abc646570c2144919084183)

```json
{
 "answer": "UNKNOWN",
 "at": "2026-12-04T19:06:18Z",
 "check": "HASH_MISMATCH",
 "evidence_verified": false,
 "id": 16,
 "kind": "appeal",
 "of": 1,
 "original_answer": "YES",
 "presented_sha256": "4657c70c3739bca9cf7a6a1d282c80e99c0eb5949213d86a6e8dc52596735875",
 "status": "EVIDENCE_REJECTED",
 "upheld": null
}
```

**Archive** (made by `tools/archive.py` from the judge transaction's record, checked against `get(id)` in contract storage):

* file: [`evidence/sha256/5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c.txt`](../evidence/sha256/5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c.txt), 435 bytes
* sha256: `5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c`
* IPFS CIDv1: `bafkreic244gz5knqk2dsj3evq7xyi35wh7b7vwvvururpk2tndotpvgctq`
* git blob id: `51fd02a51537fb5fe2eb91fd9a73de9ef2e041b7`
* address once this folder is pushed: https://raw.githubusercontent.com/yoyoblair333-wq/clarke-validator-kit/main/integrations/glevidence/evidence/sha256/5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c.txt

## 3. Contract storage after the run (`get(id)`)

```json
{
 "1": {
  "answer": "YES",
  "digest": "5ae70d9ea9b05687",
  "evidence": {
   "cid": "bafkreic244gz5knqk2dsj3evq7xyi35wh7b7vwvvururpk2tndotpvgctq",
   "fetched_at": "2026-12-04T18:44:04Z",
   "fmt": "json",
   "level": "exact",
   "method": "GET",
   "ok": true,
   "profile": {
    "drop": [
     "generationtime_ms"
    ],
    "profile": "json"
   },
   "profile_id": "0645a5568daf96ed",
   "sha256": "5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c",
   "size": 435,
   "status": 200,
   "truncated": false,
   "url": "https://api.open-meteo.com/v1/forecast?latitude=51.5&longitude=-0.12&current_weather=true",
   "v": "glevidence/1",
   "view": "5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c"
  },
  "flags": [],
  "id": 1,
  "kind": "verdict",
  "question": "Does this weather report say the current temperature is above 0 degrees Celsius?",
  "status": "OK"
 },
 "10": {
  "id": 10,
  "kind": "recheck",
  "live": {
   "cid": "bafkreicmsw5lifgi4ssls47ui44ntzdwlqekm5speeawmudj664cmxy7qy",
   "fetched_at": "2026-12-04T19:02:50Z",
   "fmt": "json",
   "level": "exact",
   "method": "GET",
   "ok": true,
   "profile": {
    "drop": [
     "generationtime_ms"
    ],
    "profile": "json"
   },
   "profile_id": "0645a5568daf96ed",
   "sha256": "4c95bab414c8e4a4b973f44738d9e4765c08a6764f2101665069f7b8265f1f86",
   "size": 435,
   "status": 200,
   "truncated": false,
   "url": "https://api.open-meteo.com/v1/forecast?latitude=51.5&longitude=-0.12&current_weather=true",
   "v": "glevidence/1",
   "view": "4c95bab414c8e4a4b973f44738d9e4765c08a6764f2101665069f7b8265f1f86"
  },
  "of": 1,
  "same_snapshot": false,
  "same_view": false
 },
 "14": {
  "answer": "YES",
  "at": "2026-12-04T19:04:45Z",
  "check": "MATCH",
  "digest": "5ae70d9ea9b05687",
  "evidence_verified": true,
  "id": 14,
  "kind": "appeal",
  "of": 1,
  "original_answer": "YES",
  "presented_sha256": "5ae70d9ea9b0568724ec9587ef846fb63fc3fadab5a46917ab5368dd37d4c29c",
  "same_digest": true,
  "status": "OK",
  "upheld": true
 },
 "16": {
  "answer": "UNKNOWN",
  "at": "2026-12-04T19:06:18Z",
  "check": "HASH_MISMATCH",
  "evidence_verified": false,
  "id": 16,
  "kind": "appeal",
  "of": 1,
  "original_answer": "YES",
  "presented_sha256": "4657c70c3739bca9cf7a6a1d282c80e99c0eb5949213d86a6e8dc52596735875",
  "status": "EVIDENCE_REJECTED",
  "upheld": null
 }
}
```


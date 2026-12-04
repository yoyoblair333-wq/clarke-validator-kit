# Source notes: ethresear.ch topic 25040

URL: https://ethresear.ch/t/exploring-the-design-space-for-a-post-quantum-public-key-registry-for-ethereum-validators/25040
Title: "Exploring the Design Space for a Post-Quantum Public Key Registry for Ethereum Validators"
Authors: Thomas Coratger, Tom Wambsgans, Ladislaus, Thomas Thiery, Justin Drake (Cryptography category).
Published: June 1, 2026. Read: December 4, 2026, through a web-fetch tool. The sandbox's own HTTP
client could not reach ethresear.ch (proxy refusal), so the raw page is not saved or hashed here.
Everything below is my paraphrase, with short quotes marked. Treat it as notes, not a copy.

## What the post proposes (paraphrase)

- Moving Ethereum's proof-of-stake signatures off BLS (broken by Shor's algorithm) is called a top
  priority. The move is phased: a Public Key Registry fork comes first, the signature switch
  "several forks later". The registry is framed as a low-pressure warm-up that lets validators
  generate PQ keys in cold storage long before the switch.
- Scheme: after surveying lattice, code, isogeny, multivariate and hash-based families, the post
  picks hash-based signatures, specifically stateful XMSS, because validators sign once per slot.
  It warns that signing twice with one one-time key leaks enough to forge. SPHINCS+ (stateless) is
  named as an alternative costing about 10x more hashes to verify.
- What is registered: a 52-byte key, a 32-byte Merkle root plus a 20-byte public parameter
  ("only 4 bytes larger" than the 48-byte BLS key). About 52 MiB for one million validators.
- Signature: 3,112 bytes. Tree of 2^32 leaves (about 1,632 years at 12-second slots), built as
  16 top and 16 bottom levels; 65,536-slot bottom trees (about 9 days), two cached.
- Proof of possession and binding: a new consensus operation (example name
  "PostQuantumRegistration") authorised by the withdrawal address (0x01/0x02 credentials) or by the
  active BLS key (0x00), plus "a single valid XMSS signature over the registration payload".
  The registration carries a sequence/version number so keys can rotate.
- Hash agility: either register under a tagged hash function and re-register if it breaks, or
  register two or three XMSS keys under different hashes at once (104-156 bytes). The post says
  the registry "must be hash-function-agile". Poseidon2 was the lead candidate; recent
  cryptanalysis (eprint 2026/306) reopened the choice.
- Rollout: a per-block cap (example MAX_PQ_REGISTRATIONS_PER_BLOCK = 16) to smooth state growth;
  carrots (queue priority, a temporary reward boost) and, near the deadline, sticks (gradual
  inactivity leak or forced exit for validators without a PQ key).
- No explicit expiry: a key that has used all its leaves simply cannot sign.
- Nine open questions, including how state should handle rotation and hash switches (Q2) and
  whether BLS and XMSS should run side by side during the transition (Q4).

## Replies used in this study (paraphrase)

- potuz (June 3): separates the registry, which he calls "a clear no brainer", from the choice of
  scheme; operators could register a PQ-safe key now and switch later.
- tcoratger (June 3): the registry needs no SNARK; its goals are an upfront quantum-safe identity
  and hash agility.
- uink45 (June 4): how would a smart-contract withdrawal address sign the registration?
- asn (June 5): avoid storing the per-validator public parameter.
- TMerlini (August 19): exhaustion covers end of life, not compromise; proposes an explicit
  "authority ended at time T" revocation record.
- chugarchugarr (September 7): the withdrawal authority should control the registry through
  monotonic generations; "the registered PQ key is a duty credential rather than the authority
  that controls its own successor."

## How this study uses it

The registry idea, the proof of possession over a payload, the sequence number, the revocation
record and the "authority controls the successor" point are taken from the post and its replies.
The GenLayer mapping (owner / operator / ValidatorWallet), the two-phase lock-in rule, the on-chain
index guard and the evidence-based compromise report are this study's own design.

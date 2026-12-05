# From Solidity to GenLayer: 30 patterns, side by side

You already know how to write a Solidity contract. This guide shows the same 30 everyday patterns
written as GenLayer Intelligent Contracts in Python, one pair at a time, and points out what will
surprise you. Nothing here is asserted from memory. Every GenLayer example is a file in
[`contracts/`](contracts/) that was executed, every Solidity example is a file in
[`solidity/`](solidity/) that compiles and whose behaviour [`forge`](solidity/test/Expectations.t.sol)
checks, and every "surprise" was observed in a test: in genlayer-test's Direct Mode where that mode
runs the same code as GenVM, and on studionet for everything else.

**What the tests found.** Of the 30 surprises I set out to show, **26 were confirmed** exactly as
predicted. Two could not be observed because studionet canceled every transaction that sent an
internal message (patterns 12 and 27), one was partly shown for the same reason (pattern 26), and
one prediction was wrong (pattern 20: sending value lowers the balance at once, as the docs say).
**11 of the confirmed surprises are not stated anywhere in the GenLayer docs**, against a
pre-registered threshold of 5. The four Direct Mode negative controls failed as they must, the
Solidity negative control did not compile, and `python3 verify.py` re-checks everything:
**35/35 checks pass** in this repository (two of the checks read git history and are skipped in a copy
without it; `S2G_SRC` adds one more, see [Reproduce](#reproduce)).

Pinned versions: runner `py-genlayer:1jb45aa8…` (the one studionet accepts, and the one the docs'
own examples use), whose std library is byte-identical (43 of 43 files) to genvm tag `v0.2.16`
(`387e1a66`); genlayer-docs `a171ba9`; genlayer-studio `v0.123.6` (`41c7366`); genlayer-test
0.29.2; genlayer-py 0.19.2; solc 0.8.28. Studionet runs were on 5 December 2026.

## How to read a pattern

Each pattern has the Solidity you would write, the GenLayer equivalent, and **What surprises you**:
one or two behaviours that differ from what Solidity taught you, each followed by the test that
shows it. Source references look like `std/_genlayer_runner.py:130-131` and mean a file and line
range in a pinned repository:

| Prefix | Repository and commit | Folder |
|---|---|---|
| `std/` | genvm `387e1a66` (tag v0.2.16) | `runners/genlayer-py-std/src/` |
| `docs/` | genlayer-docs `a171ba9` | `pages/developers/intelligent-contracts/` |
| `studio/` | genlayer-studio `41c7366` (v0.123.6) | repository root |
| `gltest/` | genlayer-test 0.29.2 | the installed `gltest` package |

Evidence names: `test_p05_…` is a Direct Mode test in [`tests/test_direct.py`](tests/test_direct.py);
`test_dm_…` records what Direct Mode shows where GenVM differs; `forge test_p05_…` is a Solidity
test; a linked hash is a studionet transaction; "read `x`" is a free studionet call, logged in
[`data/studionet.jsonl`](data/studionet.jsonl) under that step name.

## The 30 patterns at a glance

| # | Solidity | GenLayer | The surprise |
|---|---|---|---|
| 1 | `uint256 public count;` | `count: u256` plus a `@gl.public.view` getter | no automatic getter; plain `int` fields are refused |
| 2 | `balances[a]` (0 if unset) | `self.balances.get(a, u256(0))` | `self.balances[a]` raises `KeyError` |
| 3 | `delete balances[a]` | `del self.balances[a]` | maps have a length and iterate in key order; deleting a missing key raises |
| 4 | `allow[a][b] = x` | `get_or_insert_default(a)[b] = x` | the inner map does not exist until you create it |
| 5 | `items.push(x)`, `items.pop()` | `DynArray.append`, `.pop()` | `items[-1]` works; `pop()` returns nothing |
| 6 | `Proposal storage p` / `memory p` | `p = self.proposals[i]` / `dataclasses.replace` | reading gives a storage reference; appending copies |
| 7 | `returns (string, uint)` | `return (a, b)` | a tuple arrives as a list |
| 8 | `constant`, `immutable` | class attribute, field set in `__init__` | an undeclared attribute is lost after the transaction |
| 9 | `constructor(...)` | `def __init__(self, ...)` | cannot be called after deployment |
| 10 | `event` + `emit` | `class X(gl.Event)` + `.emit()` | Studio keeps no record of it; indexed fields bind in A-Z order |
| 11 | `msg.sender` | `gl.message.sender_address` | an `Address` never equals a hex string |
| 12 | `tx.origin` | `gl.message.origin_address` | not observed: studionet canceled the message |
| 13 | `modifier onlyOwner` | a decorator | without `functools.wraps` the method becomes private |
| 14 | `require(c, "msg")` | `raise gl.vm.UserError("msg")` | an `assert` reports only `exit_code 1` |
| 15 | `revert` | uncaught exception | same rollback; Direct Mode tests keep the writes |
| 16 | `try` / `catch` | `try` / `except` | writes made before the exception stay |
| 17 | `view` | `@gl.public.view` | a view that writes runs, returns the new value, saves nothing |
| 18 | `internal` | method without a decorator | refused from outside; `@gl.private` does nothing |
| 19 | `payable`, `msg.value` | `@gl.public.write.payable`, `gl.message.value` | value to a non-payable method is refused |
| 20 | `call{value: x}("")` | `emit_transfer(value=x)` | queued; to an account, go through `gl.evm.contract_interface` |
| 21 | checked `uint256` math | `u256` | no overflow check until you store; arguments are never range-checked |
| 22 | `a / b` on `int256` | `a // b` | Python floors (`-7 // 2 == -4`); `/` gives an unreturnable float |
| 23 | `keccak256(x)` | `Keccak256(x).digest()` | `hashlib.sha3_256` is a different hash |
| 24 | `block.timestamp`, `block.number` | the transaction datetime | there is no block number |
| 25 | pseudo-randomness | `random` | returns the same numbers every call |
| 26 | `IToken(a).balanceOf(x)` | `.view().balance_of(x)` | in the callee, `sender_address` is the account, not your contract |
| 27 | `IToken(a).transfer(...)` | `.emit().transfer(...)` | not observed: studionet canceled the message |
| 28 | proxy + `upgradeTo` | replace `root.code` in place | no proxy; same address and storage |
| 29 | push oracle | `gl.nondet.web.get` in `strict_eq` | the contract fetches; every validator re-fetches |
| 30 | (none) | `gl.nondet.exec_prompt` | validators run their own model and must agree |

---

## Storage

### 1. State variables and getters

```solidity
uint256 public count;      // `public` generates a getter
address public owner;
bool public paused;
string public label;

function increment() external {
    count += 1;
}
```

```python
count: u256
owner: Address
paused: bool
label: str

@gl.public.view
def get_count(self) -> int:
    return self.count

@gl.public.write
def increment(self) -> None:
    self.count += 1
```

**What surprises you**

* **No automatic getter.** Fields are not callable from outside; write a `@gl.public.view` for each
  one you want to expose. A read of `count` on studionet was refused with
  `ValueError: call to private method` (read `sb.count_field`), because the runner only dispatches
  methods marked public (`std/_genlayer_runner.py:87-89`, `std/_genlayer_runner.py:134-138`).
  `get_count` returned 0 (read `sb.get_count`).
* **Plain `int` is not a storage type.** Every field needs a fixed-size type (`u8`…`u256`,
  `i8`…`i256`) or `bigint`. The counter-example [`contracts/bad_int_field.py`](contracts/bad_int_field.py)
  fails to load with `TypeError: use `bigint` or one of sized integers please`
  (`std/genlayer/py/storage/_internal/generate.py:218-221`; `test_p01_plain_int_field_is_refused`).
* Fields start at zero values, as in Solidity: `0`, `False`, `""` (`test_p01_fields_start_at_zero_values`).

### 2. Reading a mapping

```solidity
function balanceOf(address who) external view returns (uint256) {
    return balances[who]; // 0 for an address never written
}
```

```python
@gl.public.view
def balance_of(self, who: Address) -> int:
    return self.balances.get(who, u256(0))

@gl.public.view
def balance_of_unchecked(self, who: Address) -> int:
    return self.balances[who]  # KeyError for an address never written
```

**What surprises you**

* **A key that was never written raises `KeyError`.** `TreeMap.__getitem__` has no default
  (`std/genlayer/py/storage/tree_map.py:440-444`); `.get(key, default)` gives Solidity's behaviour
  (`std/genlayer/py/storage/tree_map.py:434-438`). On studionet the unchecked read failed with
  `KeyError` and `.get` returned 0 (reads `sb.missing_key.addr`, `sb.missing_key_get.addr`).
  Negative control: `test_ctl_p02_missing_key_read_as_zero`, written as if a missing key read 0,
  fails as it must. One example in the docs says the opposite in a comment
  ("balances default to zero for missing keys", `docs/types/address.mdx:121`).

### 3. Deleting, counting and iterating a mapping

```solidity
function credit(address who, uint256 amount) external {
    balances[who] += amount;
}

function close(address who) external {
    delete balances[who]; // no error if it was already 0
}
// a mapping has no length and cannot be iterated
```

```python
@gl.public.write
def credit(self, who: Address, amount: u256) -> None:
    self.balances[who] = self.balances.get(who, u256(0)) + amount

@gl.public.write
def close(self, who: Address) -> None:
    del self.balances[who]  # KeyError if `who` has no entry

@gl.public.view
def holders(self) -> list:
    return [who.as_hex for who in self.balances]  # sorted by key, not by insertion

@gl.public.view
def holder_count(self) -> int:
    return len(self.balances)
```

**What surprises you**

* **You can iterate and count**, which no Solidity mapping allows. Iteration follows the key
  order of the tree, not insertion order (`std/genlayer/py/storage/tree_map.py:478-479`): four
  addresses credited in the order carol, alice, dave, bob came back sorted by their bytes
  (`test_p03_iteration_is_sorted_and_delete_of_missing_key_raises`).
* **Deleting a missing key raises `KeyError`** (`std/genlayer/py/storage/tree_map.py:167-171`), where
  Solidity's `delete` is a no-op (`forge test_p03_delete_missing_key_is_a_no_op`). Control
  `test_ctl_p03_delete_missing_is_noop` fails as it must.

### 4. Nested mappings

```solidity
function approve(address spender, uint256 amount) external {
    allowances[msg.sender][spender] = amount; // inner mapping always "exists"
}
```

```python
@gl.public.write
def approve(self, spender: Address, amount: u256) -> None:
    mine = self.allowances.get_or_insert_default(gl.message.sender_address)
    mine[spender] = amount

@gl.public.write
def approve_naive(self, spender: Address, amount: u256) -> None:
    self.allowances[gl.message.sender_address][spender] = amount  # KeyError on a first approval

@gl.public.view
def allowance(self, owner: Address, spender: Address) -> int:
    inner = self.allowances.get(owner)
    return 0 if inner is None else inner.get(spender, u256(0))
```

**What surprises you**

* **The inner map does not exist until you create it.** `self.allowances[owner][spender] = x`
  raises `KeyError` on an owner's first approval, because `self.allowances[owner]` is a read of a
  missing key. `get_or_insert_default` creates the inner map and returns it
  (`std/genlayer/py/storage/tree_map.py:322-327`). Once it exists, the naive form works
  (`test_p04_nested_write_needs_inner_map`).

### 5. Dynamic arrays

```solidity
function push(uint256 value) external {
    items.push(value);
}

function pop() external {
    items.pop(); // returns nothing; reverts on an empty array
}

function last() external view returns (uint256) {
    return items[items.length - 1]; // no negative indexes
}
```

```python
@gl.public.write
def push(self, value: u256) -> None:
    self.items.append(value)

@gl.public.write
def pop(self) -> None:
    self.items.pop()  # returns None, like Solidity; raises on an empty array

@gl.public.view
def last(self) -> int:
    return self.items[-1]  # negative indexes count from the end
```

**What surprises you**

* **Negative indexes work**: `items[-1]` is the last element (`std/genlayer/py/storage/vec.py:33-39`).
* **`pop()` returns nothing**, unlike Python's `list.pop()`, and raises
  `Exception("can't pop from empty array")` on an empty array
  (`std/genlayer/py/storage/vec.py:169-173`; `test_p05_negative_index_and_empty_pop`). Solidity's
  `pop()` reverts on an empty array too (`forge test_p05_pop_on_empty_reverts`).

### 6. Structs

```solidity
struct Proposal {
    string title;
    uint256 votes;
}
Proposal[] public proposals;

function addProposal(string calldata title) external {
    proposals.push(Proposal(title, 0));
}

function vote(uint256 i) external {
    Proposal storage p = proposals[i]; // reference
    p.votes += 1;                      // persists
}

function voteOnCopy(uint256 i) external view returns (uint256) {
    Proposal memory p = proposals[i];  // copy
    p.votes += 1;                      // does not persist
    return p.votes;
}
```

```python
@allow_storage
@dataclass
class Proposal:
    title: str
    votes: u256

@gl.public.write
def add_proposal(self, title: str) -> None:
    p = Proposal(title=title, votes=u256(0))
    self.proposals.append(p)  # copies p into storage
    p.votes = u256(99)        # changes the local copy only

@gl.public.write
def vote(self, i: u32) -> None:
    p = self.proposals[i]     # a reference into storage, like `Proposal storage p`
    p.votes += 1              # persists

@gl.public.write
def vote_on_copy(self, i: u32) -> None:
    p = dataclasses.replace(self.proposals[i])  # an explicit in-memory copy, like `memory`
    p.votes += 1                                # does not persist
```

**What surprises you**

* **There is no `memory` keyword; a read is always a reference.** `p = self.proposals[i]` gives an
  object bound to its storage slot (`std/genlayer/py/storage/_internal/desc_record.py:33-38`), so
  `p.votes += 1` persists, like `Proposal storage p`. Storing a struct copies it field by field
  (`std/genlayer/py/storage/_internal/desc_record.py:40-47`), so editing the local `p` after
  `append` changes nothing. For a `memory`-style copy, make one explicitly
  (`dataclasses.replace`, or `gl.storage.copy_to_memory`, `docs/storage.mdx:198-199`).
  Shown by `test_p06_storage_reference_and_explicit_copy`: votes stayed 0 after the local edit,
  became 1 after `vote`, and stayed 1 after `vote_on_copy`.

### 7. Returning several values

```solidity
function summary() external view returns (string memory, uint256) {
    return (label, count);
}

function proposal(uint256 i) external view returns (Proposal memory) {
    return proposals[i];
}
```

```python
@gl.public.view
def summary_tuple(self) -> tuple:
    return (self.label, self.count)

@gl.public.view
def proposal_as_dict(self, i: u32) -> dict:
    p = self.proposals[i]
    return {"title": p.title, "votes": p.votes}
```

**What surprises you**

* **A tuple arrives as a list.** Results are encoded as calldata, which has arrays but no tuples:
  `summary_tuple()` came back from studionet as the list `['', 0]` (read `sb.tuple`). Return a dict
  when you want named fields; its keys must be strings (`std/genlayer/py/get_schema.py:84-87`).
  A Direct Mode test sees a Python `tuple` instead (`test_dm_p07_direct_returns_python_tuple`),
  because Direct Mode returns the object without encoding it (`gltest/direct/loader.py:425-433`).

### 8. Constants and immutables

```solidity
uint256 public constant MAX_FEE_BPS = 500;
address public immutable deployer;
uint256 public feeBps = 30;

constructor() {
    deployer = msg.sender;
    owner = msg.sender;
}

function setFee(uint256 newFeeBps) external {
    require(newFeeBps <= MAX_FEE_BPS, "fee too high");
    feeBps = newFeeBps;
}
```

```python
MAX_FEE_BPS = 500  # no annotation: a class constant, not a storage field

@gl.public.write
def set_fee(self, fee_bps: u256) -> None:
    if fee_bps > self.MAX_FEE_BPS:
        raise gl.vm.UserError("fee too high")
    self.fee_bps = fee_bps

@gl.public.write
def set_undeclared(self, value: u256) -> None:
    self.MAX_FEE_BPS = value  # no error, but not a field: gone after this transaction

@gl.public.view
def max_fee(self) -> int:
    return self.MAX_FEE_BPS
```

**What surprises you**

* **A constant is a class attribute without a type annotation.** Only annotated names become
  storage fields. There is no `immutable` keyword: set a field in `__init__` and do not write a
  setter.
* **Assigning to a name that is not a declared field raises no error, and the value is gone after
  the transaction.** Each run builds a fresh contract object over its storage slot
  (`std/genlayer/py/storage/_internal/desc_record.py:33-38`), so `self.MAX_FEE_BPS = 7` only sets an
  attribute on this run's object. On studionet the write [`0x43df9c70…`](https://explorer-studio.genlayer.com/tx/0x43df9c704c60a5cc3588cc2c3a6e8a2b567b4c9dc2e76ca33737b582ec2673ac) succeeded, and
  the next read of `max_fee()` returned 500 (read `sb.max_fee_after`). A Direct Mode test keeps the
  same object between calls and returns 7 (`test_dm_p08_direct_keeps_undeclared_attribute`).

## Lifecycle and events

### 9. Constructor

```solidity
constructor(uint256 initialFeeBps) {
    owner = msg.sender;
    feeBps = initialFeeBps;
}
```

```python
def __init__(self, fee_bps: u256):
    self.owner = gl.message.sender_address
    self.fee_bps = fee_bps
```

**What surprises you**

* **`__init__` cannot be called again**, not even by the owner: the runner refuses any method whose
  name starts with `__` (`std/_genlayer_runner.py:130-131`). A read of `__init__` on studionet failed
  with exactly that message (read `d.init_again`). `__init__` must also carry no `@gl.public`
  decorator (`std/_genlayer_runner.py:99-100`). Constructor arguments are passed at deployment
  (`test_p09_constructor_args`).

### 10. Events

```solidity
event Transfer(address indexed from, address indexed to, uint256 amount);

function send(address to, uint256 amount) external {
    emit Transfer(msg.sender, to, amount);
}
```

```python
class Transfer(gl.Event):
    def __init__(self, from_: Address, to: Address, /, **blob): ...  # indexed fields in A-Z order, then the rest


class TransferUnsorted(gl.Event):
    def __init__(self, to: Address, from_: Address, /, **blob): ...  # same fields, other order

@gl.public.write
def send(self, to: Address, amount: u256) -> None:
    self.sends += 1
    Transfer(gl.message.sender_address, to, amount=amount).emit()
```

**What surprises you**

* **Events exist, but studionet keeps no record of them.** The write [`0xc5c3e517…`](https://explorer-studio.genlayer.com/tx/0xc5c3e51740aebe402d6d6129bb866d84f7722e600d536ce02bf05d5ec9cff81b) succeeded and the
  counter beside the emit reached 1 (read `v.sends`), yet the full transaction record contains neither
  the event's topic `keccak256("Transfer(from_,to)")` nor its signature
  ([`data/receipts/v.send.json`](data/receipts/v.send.json)). The std library does emit it
  (`std/genlayer/gl/events.py:8-21`, `std/genlayer/gl/advanced.py:21-36`), and Studio types an
  `Event` emission (`studio/backend/node/genvm/origin/base_host.py:224-236`), but the code that
  handles emissions has cases only for the three message types
  (`studio/backend/node/genvm/base.py:641-695`). This is the gap that the events study in this kit's
  backlog (item 59) found: Studio drops events. Do not build a front end on contract events yet;
  expose a view instead.
* **Indexed fields are matched to your arguments in alphabetical order.** Indexed fields are the
  positional-only parameters before `/`; their names are sorted (`std/genlayer/py/_internal/event.py:75`)
  and then zipped with the positional arguments you pass (`std/genlayer/py/_internal/event.py:83-86`).
  If you declare them in any other order, values land in the wrong field: `TransferUnsorted(to, from_)`
  called with (A, B) stored `from_ = A` and `to = B` (read `v.event_fields`;
  `test_p10_indexed_fields_bind_in_sorted_order`).
  **Declare indexed fields in A-Z order.** The topic hashes the event name and the sorted field
  *names*, not Solidity's types (`std/genlayer/py/_internal/event.py:90-93`).
* Fields that are not indexed must be collected by `**blob`; a normal parameter after `/` is refused
  (`std/genlayer/py/_internal/event.py:68-71`). A Direct Mode test runs `.emit()` without error and
  keeps nothing (`test_dm_p10_direct_emit`; `gltest/direct/wasi_mock.py:194-195`).

## Callers and access control

### 11. `msg.sender`

```solidity
function whoami() external view returns (address) {
    return msg.sender;
}

function isOwner() external view returns (bool) {
    return msg.sender == owner;
}
```

```python
@gl.public.view
def whoami(self) -> str:
    return gl.message.sender_address.as_hex

@gl.public.view
def is_owner(self) -> bool:
    return gl.message.sender_address == self.owner

@gl.public.view
def is_owner_by_string(self, owner_hex: str) -> bool:
    return gl.message.sender_address == owner_hex  # an Address never equals a str
```

**What surprises you**

* **`sender_address` is an `Address` object, and an `Address` never equals a string**
  (`std/genlayer/py/types.py:222-225`). `is_owner_by_string(my_own_hex)` returned `False` even when I
  was the owner (read `d.is_owner_by_string`), while `is_owner()` returned `True` (read `d.is_owner`).
  Compare `Address` with `Address`, or convert with `Address("0x…")` at the boundary.

### 12. `tx.origin`

```solidity
function hit() external {
    hits += 1;
    lastSender = msg.sender; // the calling contract
    lastOrigin = tx.origin;  // the account that signed
}
```

```python
@gl.public.write
def hit(self) -> None:
    self.hits += 1
    self.last_sender = gl.message.sender_address.as_hex  # the calling contract
    self.last_origin = gl.message.origin_address.as_hex  # the account that signed

@gl.public.write
def fail(self) -> None:
    self.hits += 100
    raise gl.vm.UserError("callee refused")
```

**What the docs say, and what I could not observe.** Through an internal message the callee's
`sender_address` should be the calling contract and `origin_address` the account that signed
(`docs/features/messages.mdx:51-52`). Both studionet transactions that should have delivered such a
message ([`0x27aa471c…`](https://explorer-studio.genlayer.com/tx/0x27aa471c298ac6ef888955b6b4b3941b8b5e5b1734fc6883e04b2a67e1490dc5), retry [`0x130ee36f…`](https://explorer-studio.genlayer.com/tx/0x130ee36fedeab84ed2b0c7c13e116cd371f1a0afab487dd2049c783452381858)) were canceled by the network, so
`Callee.hit` never ran and this pattern is **not shown here** (see [Known problems](#known-problems-on-studionet-today)).

### 13. Modifiers

```solidity
modifier onlyOwner() {
    require(msg.sender == owner, "caller is not the owner");
    _;
}

function setFee(uint256 newFeeBps) external onlyOwner {
    feeBps = newFeeBps;
}
```

```python
def only_owner(fn):
    @functools.wraps(fn)  # copies the public marker set by @gl.public.write
    def wrapper(self, *args, **kwargs):
        if gl.message.sender_address != self.owner:
            raise gl.vm.UserError("caller is not the owner")
        return fn(self, *args, **kwargs)
    return wrapper


def only_owner_without_wraps(fn):
    def wrapper(self, *args, **kwargs):  # the public marker is lost
        if gl.message.sender_address != self.owner:
            raise gl.vm.UserError("caller is not the owner")
        return fn(self, *args, **kwargs)
    return wrapper

@only_owner
@gl.public.write
def set_fee(self, fee_bps: u256) -> None:
    self.fee_bps = fee_bps

@only_owner_without_wraps
@gl.public.write
def set_fee_broken(self, fee_bps: u256) -> None:
    self.fee_bps = fee_bps
```

**What surprises you**

* **There are no modifiers; a decorator does the job, but only with `functools.wraps`.**
  `@gl.public.write` marks a method by setting attributes on the function
  (`std/genlayer/gl/annotations.py:41-44`), and the runner refuses methods without them
  (`std/_genlayer_runner.py:87-89`). A wrapper that does not copy those attributes silently turns
  the method private: `set_fee_broken` was missing from the contract schema on studionet (step
  `d.schema`) and a call was refused with `call to private method` (read `d.set_fee_broken`).
  `set_fee`, wrapped with `functools.wraps`, is in the schema. A Direct Mode test can still call
  the broken method
  (`test_dm_p13_direct_calls_unmarked_method`).

## Errors

### 14. `require` and `revert` messages

```solidity
error InsufficientBalance(uint256 requested, uint256 available);

function withdraw(uint256 amount) external {
    require(amount <= balanceLeft, "insufficient balance");
    balanceLeft -= amount;
}

function withdrawCustomError(uint256 amount) external {
    if (amount > balanceLeft) revert InsufficientBalance(amount, balanceLeft);
    balanceLeft -= amount;
}
```

```python
@gl.public.write
def withdraw(self, amount: u256) -> None:
    if amount > self.balance_left:
        raise gl.vm.UserError("insufficient balance")  # like require(cond, "msg")
    self.balance_left -= amount

@gl.public.write
def withdraw_with_assert(self, amount: u256) -> None:
    assert amount <= self.balance_left, "insufficient balance"  # the text does not reach the caller
    self.balance_left -= amount
```

**What surprises you**

* **Only `UserError` carries your message.** `raise gl.vm.UserError("…")` becomes the transaction's
  result (`std/_genlayer_runner.py:63-67`): [`0xabaf3232…`](https://explorer-studio.genlayer.com/tx/0xabaf32328fd2f8a6705ba466b9a8b782f19919993f7ac61bfd488a95a51d58b7) ended with result `rollback` and
  payload `insufficient balance`. A failed `assert` (or any other exception) is an unrecoverable error
  (`docs/features/error-handling.mdx:18-21`): [`0x9f370fa2…`](https://explorer-studio.genlayer.com/tx/0x9f370fa23787eabce885d606d03b415c3e5dfce483a860bc1f6d102d42ceb9c4) ended with result
  `contract_error` and payload `exit_code 1`. The text survives only in the leader's debug output,
  not in the result a client or another contract sees. `UserError` carries one string
  (`std/genlayer/gl/vm.py:51-60`), so there are no custom errors with typed arguments; put what
  you need in the message.

### 15. Revert discards every write

```solidity
function writeThenRevert() external {
    balanceLeft = 0;
    audit.push("drained");
    revert("rolled back"); // both writes above are discarded
}
```

```python
@gl.public.write
def write_then_revert(self) -> None:
    self.balance_left = u256(0)
    self.audit.append("drained")
    raise gl.vm.UserError("rolled back")  # both writes above are discarded
```

**What surprises you**

* Nothing on GenVM: like `revert`, an uncaught exception discards every write of the transaction.
  [`0xd607c7ab…`](https://explorer-studio.genlayer.com/tx/0xd607c7abaf02ac4ed08bc2a1c5eb7ea8ddd7f4ee6fa45d68e22a05375d78f0c0) ended in `rollback`, and `state()` still read `100|` (read `e.state1`).
* **But a Direct Mode test keeps the writes**: the same call left `0|drained`
  (`test_dm_p15_direct_keeps_writes_of_failed_call`). Do not test rollback in Direct Mode; see
  [`research/direct-mode-fidelity`](../../research/direct-mode-fidelity/).

### 16. `try` / `catch`

```solidity
function writeThenCatch() external {
    try this.risky() {
    } catch {
        audit.push("caught"); // risky()'s own writes were undone
    }
}

function risky() external {
    balanceLeft = 1;
    revert("inner failure");
}
```

```python
@gl.public.write
def write_then_catch(self) -> None:
    try:
        self.balance_left = u256(1)  # written before the failure...
        self._risky()
    except gl.vm.UserError:
        self.audit.append("caught")  # ...and still there after the except

def _risky(self) -> None:
    raise gl.vm.UserError("inner failure")
```

**What surprises you**

* **Catching an exception does not undo anything.** In Solidity `try`/`catch` works only on external
  calls, and the failed call's writes are rolled back (`forge test_p16_try_catch_undoes_the_callee_writes`).
  In Python, `try`/`except` is ordinary control flow inside one execution: the write made before
  the exception stays. [`0x2cd0968c…`](https://explorer-studio.genlayer.com/tx/0x2cd0968cfcd9c98e1eefa98305d0877fd4d1835991711c0f6bf248b002825775) succeeded and `state()` read `1|caught` (read `e.state2`).
  If you need all-or-nothing, check first and write after.

## The call surface and value

### 17. `view` and write

```solidity
function getTouches() external view returns (uint256) {
    return touches;
}
// a `view` function that writes state does not compile
```

```python
@gl.public.view
def get_touches(self) -> int:
    return self.touches

@gl.public.view
def touch_in_view(self) -> int:
    self.touches += 1  # a write inside a view
    return self.touches
```

**What surprises you**

* **A view that writes is accepted.** Solidity refuses to compile it
  ([`solidity/negative/ViewWrites.sol`](solidity/negative/ViewWrites.sol), the negative control). On
  studionet `touch_in_view()` returned 1 twice in a row while `get_touches()` stayed 0
  (reads `d.touch1`, `d.touches`, `d.touch2`): the method runs, sees its own write, and nothing is
  saved. Studio discards storage changes of read-only executions
  (`studio/backend/node/genvm/base.py:631-636`). A Direct Mode test keeps the write
  (`test_dm_p17_direct_keeps_write_in_view`).

### 18. `internal` and `private` functions

```solidity
function _feeFor(uint256 amount) internal view returns (uint256) {
    return amount * feeBps / 10_000;
}

function quote(uint256 amount) external view returns (uint256) {
    return amount - _feeFor(amount);
}
```

```python
def _fee_for(self, amount: int) -> int:  # no decorator: internal
    return amount * self.fee_bps // 10_000

@gl.public.view
def quote(self, amount: u256) -> int:
    return amount - self._fee_for(amount)
```

**What surprises you**

* Every method without a `@gl.public` decorator is internal; a read of `_fee_for` was refused with
  `call to private method` (read `d.fee_for`). **`@gl.private` exists but does nothing**
  (`std/genlayer/gl/annotations.py:5-9`). A Direct Mode test can call internal methods
  (`test_dm_p18_direct_calls_internal_helper`).

### 19. `payable` and `msg.value`

```solidity
function deposit() external payable {
    deposits[msg.sender] += msg.value;
}

function register() external {} // sending value here reverts

function contractBalance() external view returns (uint256) {
    return address(this).balance;
}
```

```python
@gl.public.write.payable
def deposit(self) -> None:
    who = gl.message.sender_address
    self.deposits[who] = self.deposits.get(who, u256(0)) + gl.message.value

@gl.public.write
def register(self) -> None:  # not payable
    pass

@gl.public.view
def contract_balance(self) -> int:
    return self.balance
```

**What surprises you**

* Same rule as Solidity: [`0x97f0bd9f…`](https://explorer-studio.genlayer.com/tx/0x97f0bd9fd79c3fe017ec93f555de1b29f808a0329c3fc07297deadfd951514dd) with 1000 units succeeded and `contract_balance()` read 1000.
  Value sent to `register`, which is not payable, was refused ([`0xed487b35…`](https://explorer-studio.genlayer.com/tx/0xed487b35c784d79cead16d35af1b414fbdee572d423676772edaa3ffc3e28327):
  `called non-payable method … with non-zero value`; `std/_genlayer_runner.py:92-93`).
* **A Direct Mode test accepts value on a non-payable method** (`test_dm_p19_direct_accepts_value_on_non_payable`).

### 20. Sending native tokens

```solidity
function withdraw(uint256 amount) external {
    require(amount <= deposits[msg.sender], "insufficient deposit");
    deposits[msg.sender] -= amount;            // effects first
    (bool ok, ) = msg.sender.call{value: amount}("");
    require(ok, "send failed");                 // the balance has already dropped here
}
```

```python
@gl.evm.contract_interface
class _Account:  # an account (EOA) lives on the chain layer: reach it as an EVM address
    class View:
        pass

    class Write:
        pass

@gl.public.write
def withdraw(self, amount: u256) -> None:
    who = gl.message.sender_address
    held = self.deposits.get(who, u256(0))
    if amount > held:
        raise gl.vm.UserError("insufficient deposit")
    self.deposits[who] = held - amount  # effects first, as in Solidity
    _Account(who).emit_transfer(value=amount)  # queued; paid out after finalization
    self.balance_seen_after_send = self.balance
```

**What surprises you**

* **A payment is a message, and to an account it goes through an EVM interface.** An account lives
  on the chain layer, so paying it is an external message made with `gl.evm.contract_interface`
  (`docs/features/value-transfers.mdx:63-86`; `std/genlayer/gl/_internal/eth.py:55-62`). The
  contract-to-contract form, `gl.get_contract_at(account).emit_transfer(...)`, is not refused by the
  std library, but both studionet transactions that used it ([`0xbea5330d…`](https://explorer-studio.genlayer.com/tx/0xbea5330d443a270cce83fdaa1a71cb86e454e1f8d40d58615e0f88c41d8310ba),
  [`0x8da6ec99…`](https://explorer-studio.genlayer.com/tx/0x8da6ec99f416b2c1fdf8c9a6c5a58bc197c6f9a1a2de4ee3872e3da7f1c16a9c)) were canceled, as was every internal message in this run (see
  [Known problems](#known-problems-on-studionet-today)), so the cause is not proven. With the EVM
  interface, [`0xe5033acb…`](https://explorer-studio.genlayer.com/tx/0xe5033acb84941895854c5f50ba65d7e2206eab2bf0812b14de683283b1375b24) succeeded.
* **My prediction was wrong here.** I expected `self.balance` to be unchanged inside the
  transaction, as it is in Solidity until the call happens. It had already dropped: right after
  `emit_transfer(value=400)` the contract saw 600 (read `w.seen_after_send`). The docs say so: the
  value is deducted when the message is emitted (`docs/features/value-transfers.mdx:55`). The
  recipient is credited only when the message executes, on finalization
  (`docs/features/value-transfers.mdx:65`), and if that fails the value is not returned
  (`docs/features/value-transfers.mdx:59`). I did not measure the recipient's balance.

## Numbers and hashing

### 21. Integer overflow

```solidity
function addChecked(uint256 a, uint256 b) external pure returns (uint256) {
    return a + b; // reverts with Panic(0x11) on overflow since 0.8.0
}

function addWrapping(uint256 a, uint256 b) external pure returns (uint256) {
    unchecked { return a + b; } // wraps modulo 2**256
}

function echoU8(uint8 x) external pure returns (uint8) {
    return x; // the ABI decoder rejects 300 before this line runs
}
```

```python
@gl.public.view
def add_in_memory(self, a: u256, b: u256) -> int:
    return a + b  # a plain Python int: no wrap, no revert

@gl.public.write
def store_sum(self, a: u256, b: u256) -> None:
    self.stored = a + b  # the range is checked here, when the value is stored

@gl.public.view
def echo_u8(self, x: u8) -> int:
    return x  # arguments are not range-checked
```

**What surprises you**

* **`u256` is just `int` while you compute.** The sized types are `typing.NewType` aliases
  (`std/genlayer/py/types.py:43`), so `(2**256 - 1) + 1` is `2**256`, with no wrap and no revert:
  `add_in_memory` returned 115792089…639936 on studionet (read `n.add_in_memory`). The range is checked
  only when the value is stored, where `int.to_bytes` raises `OverflowError`
  (`std/genlayer/py/storage/_internal/desc_base_types.py:35-38`; `test_p21_overflow_unchecked_in_memory_checked_on_store`).
* **Arguments are never range-checked.** The runner passes decoded arguments straight to your method
  (`std/_genlayer_runner.py:169-172`): `echo_u8(300)` returned 300 and `echo_u8(-5)` returned −5 on
  studionet (reads `n.echo_u8_300`, `n.echo_u8_minus5`), where Solidity's ABI decoder rejects 300
  for a `uint8` (`forge test_p21_checked_overflow_wrapping_and_abi_range`). Even the Python type is
  not checked: an `Address` parameter accepted a `str` in this study's first run (see
  [`PREREG_AMENDMENTS.md`](PREREG_AMENDMENTS.md), A5). Validate inputs yourself.
  The docs state the storage-only check (`docs/types/primitive.mdx:11`).

### 22. Integer division

```solidity
function div(int256 a, int256 b) external pure returns (int256) {
    return a / b; // rounds toward zero: -7 / 2 == -3
}

function mod(int256 a, int256 b) external pure returns (int256) {
    return a % b; // takes the sign of a: -7 % 2 == -1
}
```

```python
@gl.public.view
def div_floor(self, a: int, b: int) -> int:
    return a // b  # rounds toward minus infinity: -7 // 2 == -4

@gl.public.view
def div_like_solidity(self, a: int, b: int) -> int:
    q = abs(a) // abs(b)
    return q if (a >= 0) == (b >= 0) else -q  # rounds toward zero: -3

@gl.public.view
def mod_floor(self, a: int, b: int) -> int:
    return a % b  # takes the sign of b: -7 % 2 == 1

@gl.public.view
def div_true(self, a: int, b: int) -> int:
    return a / b  # a float, which a contract cannot return
```

**What surprises you**

* **Python rounds toward minus infinity.** `-7 // 2` is −4 and `-7 % 2` is 1 on studionet (reads
  `n.div_floor`, `n.mod_floor`); Solidity gives −3 and −1 (`forge test_p22_division_rounds_toward_zero`).
  `div_like_solidity` reproduces Solidity's result, −3 (read `n.div_like_solidity`). Control
  `test_ctl_p22_floor_division_as_solidity` fails as it must.
* **`/` gives a float, and a float cannot be returned**: `div_true(7, 2)` failed on studionet with
  `TypeError: not calldata encodable 3.5: float` (read `n.div_true`). A Direct Mode test returns
  `3.5` (`test_dm_p22_direct_returns_float`).

### 23. `keccak256`

```solidity
function hash(string calldata text) external pure returns (bytes32) {
    return keccak256(bytes(text));
}
```

```python
@gl.public.view
def hashes(self, text: str) -> dict:
    data = text.encode("utf-8")
    return {
        "keccak256": Keccak256(data).digest().hex(),       # same as Solidity keccak256
        "sha3_256": hashlib.sha3_256(data).hexdigest(),    # NIST SHA3: a different hash
    }
```

**What surprises you**

* **`hashlib.sha3_256` is not `keccak256`.** Python's `sha3_256` is the final NIST SHA-3, which pads
  differently from the Keccak that Ethereum uses. For the empty string `Keccak256` gave `c5d24601…`,
  the same as Solidity (`forge test_p23_keccak_of_empty_string`), and `sha3_256` gave `a7ffc6f8…`
  (read `n.hashes`; `test_p23_keccak_is_not_sha3`). `Keccak256` is exported by
  `from genlayer import *` (`std/genlayer/py/keccak.py:411`). Control `test_ctl_p23_sha3_as_keccak`
  fails as it must.

## Time and randomness

### 24. `block.timestamp` and `block.number`

```solidity
uint256 public stampedAt;
uint256 public stampedBlock;

function stamp() external {
    stampedAt = block.timestamp;
    stampedBlock = block.number;
}
```

```python
@gl.public.write
def stamp(self) -> None:
    self.stamped_iso = gl.message_raw["datetime"]                    # ISO 8601 string
    self.stamped_unix = int(datetime.now(timezone.utc).timestamp())  # like block.timestamp
    self.stamped_time = int(time.time())
    self.roll_in_tx = random.getrandbits(64)

@gl.public.view
def message_fields(self) -> list:
    return sorted(gl.message_raw.keys())  # no block number among them
```

**What surprises you**

* **Use the transaction datetime; there is no block number.** In [`0x2525b587…`](https://explorer-studio.genlayer.com/tx/0x2525b587891fe4d99bfc8fabae0a2fd00cff8372c323d04a3f009f6aecd61406),
  `gl.message_raw["datetime"]`, `datetime.now(timezone.utc)` and `time.time()` all gave the same
  second (read `v.stamps`). The message fields are exactly `chain_id`, `contract_address`, `datetime`,
  `entry_data`, `entry_kind`, `entry_stage_data`, `is_init`, `origin_address`, `sender_address`,
  `stack` and `value` (read `v.message_fields`; `std/genlayer/_internal/msg.py:14-62`), with no block
  number or hash, as the docs say (`docs/features/transaction-context.mdx:118`). The datetime is an
  ISO 8601 string (`std/genlayer/_internal/msg.py:37-40`).
* In a Direct Mode test, `warp()` moves `datetime.now()` but not `time.time()`
  (`test_dm_p24_warp_does_not_move_time_time`; `gltest/direct/vm.py:240-243`).

### 25. Randomness

```solidity
function roll(uint256 salt) external view returns (uint256) {
    // predictable by miners and callers; production code uses a VRF oracle
    return uint256(keccak256(abi.encodePacked(block.prevrandao, block.timestamp, salt))) % 6 + 1;
}
```

```python
@gl.public.view
def roll(self) -> int:
    return random.getrandbits(64)  # the same number on every call

@gl.public.view
def roll_seeded(self, salt: str) -> int:
    seed = Keccak256((gl.message_raw["datetime"] + salt).encode()).digest()
    return random.Random(seed).getrandbits(64)  # varies with the transaction time and the salt
```

**What surprises you**

* **`random` gives the same number every time.** Every validator must compute the same result, so
  the generator starts from the same state: two separate reads of `roll()` and the write
  [`0x2525b587…`](https://explorer-studio.genlayer.com/tx/0x2525b587891fe4d99bfc8fabae0a2fd00cff8372c323d04a3f009f6aecd61406) all produced 8585144856630300890 (reads `v.roll1`, `v.roll2`, `v.stamps`). Seed it
  from transaction data, as the docs suggest (`docs/features/random.mdx:7-13`): `roll_seeded("a")`
  and `roll_seeded("b")` differ (reads `v.roll_seeded_a`, `v.roll_seeded_b`). Anyone can compute such
  a seed in advance, so do not use it where a player could profit from knowing the outcome.
  A Direct Mode test gets a new number on each call (`test_dm_p25_direct_random_advances`).

## Calling other contracts

### 26. Calling another contract's view

```solidity
interface ICallee {
    function getHits() external view returns (uint256);
    function hit() external;
    function fail() external;
}
```

```python
@gl.contract_interface
class CalleeInterface:
    class View:
        def get_hits(self) -> int: ...

    class Write:
        def hit(self) -> None: ...
        def fail(self) -> None: ...

@gl.public.view
def callee_hits(self) -> int:
    return CalleeInterface(self.target).view().get_hits()  # runs now, read-only
```

**What surprises you**

* A view call runs at once and returns the callee's value (`docs/features/interacting-with-intelligent-contracts.mdx:67`;
  read `cr.callee_hits0` returned the callee's 0). I meant to show it again after a message changed
  the callee, but the message never ran (pattern 27), so this is only partly shown.
* **Inside a view call, the callee's `sender_address` is the account, not your contract.** Called
  through `Caller`, `Callee.who_called_view()` reported the signing account as both sender and
  origin, with the `Caller` contract only in `gl.message_raw["stack"]` (read `cr.callee_sees`;
  `std/genlayer/_internal/msg.py:30-33`). In Solidity, `msg.sender` in the callee is the calling
  contract (`forge test_p12_p27_calls_are_synchronous` checks `lastSender == address(caller)`). An
  access check on `sender_address` in a view can therefore be passed through any contract the
  account calls. The docs describe `sender_address` as the immediate caller "EOA, EVM
  contract, or IC" (`docs/features/transaction-context.mdx:16`); for view calls that is not what
  studionet did. (This was a secondary prediction in the pre-registration, and it failed.)

### 27. Calling another contract's write method

```solidity
function poke(bool makeItFail) external {
    uint256 before = target.getHits();
    if (makeItFail) {
        target.fail();  // reverts this whole transaction
    } else {
        target.hit();   // runs now, inside this transaction
    }
    uint256 afterHits = target.getHits(); // already before + 1
    require(afterHits == before + 1);
}
```

```python
@gl.public.write
def poke(self, make_it_fail: bool) -> None:
    callee = CalleeInterface(self.target)
    before = callee.view().get_hits()
    if make_it_fail:
        returned = callee.emit().fail()  # queued; runs later as its own transaction
    else:
        returned = callee.emit().hit()
    after = callee.view().get_hits()     # unchanged: the callee has not run yet
    self.pokes += 1
    self.log = f"before={before} after={after} returned={returned!r}"
```

**What the docs and source say, and what I could not observe.** `emit()` does not call anything:
it posts a message that runs later as its own transaction (`std/genlayer/gl/genvm_contracts.py:85-106`;
`docs/features/interacting-with-intelligent-contracts.mdx:68`), by default after this transaction
is finalized (`std/genlayer/gl/genvm_contracts.py:129`). So the caller gets `None` instead of a
return value, cannot see the callee's effects, is not reverted when the callee fails, and cannot be
re-entered in the middle of a call. I meant to show all of this with [`0x27aa471c…`](https://explorer-studio.genlayer.com/tx/0x27aa471c298ac6ef888955b6b4b3941b8b5e5b1734fc6883e04b2a67e1490dc5); studionet
canceled it and its retry [`0x130ee36f…`](https://explorer-studio.genlayer.com/tx/0x130ee36fedeab84ed2b0c7c13e116cd371f1a0afab487dd2049c783452381858), and I skipped the failing-callee variant to stay
in budget. **Not shown here**; see [Known problems](#known-problems-on-studionet-today).

## Upgrades

### 28. Proxies and storage layout

```solidity
contract RegistryV1 {
    string public note; // lives in slot 0 of the PROXY's storage

    function setNote(string calldata n) external {
        note = n;
    }

    function version() external pure virtual returns (string memory) {
        return "v1";
    }
}

contract RegistryV2 is RegistryV1 {
    uint256 public edits; // new state goes after the old layout

    function version() external pure override returns (string memory) {
        return "v2";
    }
}

contract Proxy {
    // EIP-1967 slots: keccak256("eip1967.proxy.implementation") - 1 and keccak256("eip1967.proxy.admin") - 1
    bytes32 private constant IMPL = 0x360894a13ba1a3210667c828492db98dca3e2076cc3735a920a3ca505d382bbc;
    bytes32 private constant ADMIN = 0xb53127684a568b3173ae13b9f8a6016e243e63b6e8ee1178d6a717850b5d6103;

    constructor(address impl) {
        assembly {
            sstore(IMPL, impl)
            sstore(ADMIN, caller())
        }
    }

    function upgradeTo(address newImpl) external {
        address admin;
        assembly { admin := sload(ADMIN) }
        require(msg.sender == admin, "not admin");
        assembly { sstore(IMPL, newImpl) }
    }

    fallback() external payable {
        assembly {
            let impl := sload(IMPL)
            calldatacopy(0, 0, calldatasize())
            let ok := delegatecall(gas(), impl, 0, calldatasize(), 0, 0)
            returndatacopy(0, 0, returndatasize())
            switch ok case 0 { revert(0, returndatasize()) } default { return(0, returndatasize()) }
        }
    }

    receive() external payable {}
}
```

```python
# upgradable_v1.py
note: str  # storage layout: keep this field first in every later version

def __init__(self, note: str):
    self.note = note
    root = gl.storage.Root.get()
    root.upgraders.get().append(gl.message.sender_address)  # who may replace the code

@gl.public.write
def upgrade(self, new_code: bytes) -> None:
    code = gl.storage.Root.get().code.get()
    code.truncate()        # fails for anyone who is not an upgrader
    code.extend(new_code)

@gl.public.view
def version(self) -> str:
    return "v1"
```

```python
# upgradable_v2.py, sent as the bytes of the new file
note: str        # same first field as v1, so the stored value is read back unchanged
edits: u256      # new fields go after the old ones

def __init__(self, note: str):  # not run by an upgrade
    self.note = note

@gl.public.write
def upgrade(self, new_code: bytes) -> None:
    code = gl.storage.Root.get().code.get()
    code.truncate()
    code.extend(new_code)

@gl.public.view
def version(self) -> str:
    return "v2"
```

**What surprises you**

* **No proxy.** The code is itself a storage slot of the contract (`std/genlayer/py/storage/root.py:21-32`).
  An upgrader overwrites it in place: after [`0x20e9b2cd…`](https://explorer-studio.genlayer.com/tx/0x20e9b2cdd64468ae8c5abf9af884d459917961a6eb6b1c06eaffa10145c62558), the same address answered `version()`
  with `v2`, kept `note == "hello"`, and showed the new field `edits` as 0 (reads `u.version1`,
  `u.note1`, `u.edits1`). `__init__` is not run again.
* **Only upgraders may write the code slot**, and the list is empty unless `__init__` adds someone
  (`docs/features/upgradability.mdx:20-24`). The same upgrade sent by another account,
  [`0x40ca699c…`](https://explorer-studio.genlayer.com/tx/0x40ca699ce57c41d990eb84e853bd1824f4257c8fb4ffe08b7d63a13897776eb5), failed with `SystemError: 6: forbidden`, and the code stayed `v2`
  (read `u.version2`).
* **The storage layout rule is the same as with a proxy**: keep old fields where they are, add new
  ones after them (`docs/features/upgradability.mdx:72`).
* A detail for the curious: the docs say the runtime locks the root slots "after the constructor
  completes" (`docs/features/upgradability.mdx:24`), but the runner calls `lock_default()` before
  it calls `__init__` (`std/_genlayer_runner.py:162-171`). Adding upgraders in `__init__` still
  works, as this run shows.

## Beyond Solidity

### 29. Oracles and web data

```solidity
interface IPushOracle {
    function latestAnswer() external view returns (int256);
}

contract PriceConsumer {
    IPushOracle public immutable feed; // an off-chain network writes the value here

    constructor(IPushOracle f) {
        feed = f;
    }

    function price() external view returns (int256) {
        return feed.latestAnswer(); // the contract can only read what was pushed
    }
}
```

```python
@gl.public.write
def refresh(self) -> None:
    url = self.url  # read storage before the non-deterministic block

    def fetch() -> str:
        body = gl.nondet.web.get(url).body.decode("utf-8")
        return body.splitlines()[0].strip()

    self.first_line = gl.eq_principle.strict_eq(fetch)  # every validator fetches and must match
```

**What surprises you**

* **The contract fetches the data itself**, inside a non-deterministic block, and every validator
  repeats the fetch and compares under the rule you choose. `strict_eq` asks for identical results
  (`std/genlayer/gl/eq_principle.py:19-38`). [`0x88f57886…`](https://explorer-studio.genlayer.com/tx/0x88f57886800833dd72015d0ac2cfdce438600d7ed724588b020f3386f59ec57d) stored `Business Source License 1.1`,
  the first line of a file pinned by commit, with 4 validators agreeing and 1 idle, no disagreement
  (read `o.state`). `strict_eq` needs identical results, so use it only for data that does not
  change between the leader's fetch and the validators'. Read storage into local variables before the block, as `url = self.url` does.

### 30. LLM calls

```solidity
// No equivalent: an EVM contract cannot call a language model.
// The usual design is a request event, an off-chain worker, and a trusted callback.
contract AskViaCallback {
    address public immutable worker;
    int256 public answer;

    event Asked(string question);

    constructor(address w) {
        worker = w;
    }

    function ask() external {
        emit Asked("What is 17 + 25? Reply with the number only.");
    }

    function fulfil(int256 a) external {
        require(msg.sender == worker, "only the worker"); // you trust this one address
        answer = a;
    }
}
```

```python
@gl.public.write
def ask(self) -> None:
    def answer() -> int:
        reply = gl.nondet.exec_prompt("What is 17 + 25? Reply with the number only.")
        return int(re.findall(r"-?\d+", reply)[0])

    self.answer = gl.eq_principle.strict_eq(answer)  # validators ask their own model and compare
```

**What surprises you**

* **There is no Solidity equivalent**: the contract calls a language model and validators check the
  answer with their own models. [`0x682d4100…`](https://explorer-studio.genlayer.com/tx/0x682d4100f0672a5ff84bee685c7bf1267b07c06b8a7238d9bbbe258e103fa1a5) stored 42, with 3 validators agreeing and 2 idle
  (read `o.state`). Make the leader return something comparable, here an integer parsed from the
  reply, and choose the equivalence rule to match.
* `exec_prompt` returns `str` (`std/genlayer/gl/nondet/__init__.py:51-55`). A Direct Mode mock whose
  reply looks like a number comes back as an `int`, so this exact contract crashes in a Direct Mode
  test with the reply `"42"` (`test_dm_p30_direct_mock_json_like_reply_becomes_int`). Mock with a
  sentence, as `test_p30_llm_answer_parsed` does.

---

## Known problems on studionet today

* **Every transaction that posted an internal message was canceled.** Four transactions whose
  contract called `.emit()` or `get_contract_at(...).emit_transfer()` ([`0xbea5330d…`](https://explorer-studio.genlayer.com/tx/0xbea5330d443a270cce83fdaa1a71cb86e454e1f8d40d58615e0f88c41d8310ba),
  [`0x8da6ec99…`](https://explorer-studio.genlayer.com/tx/0x8da6ec99f416b2c1fdf8c9a6c5a58bc197c6f9a1a2de4ee3872e3da7f1c16a9c), [`0x27aa471c…`](https://explorer-studio.genlayer.com/tx/0x27aa471c298ac6ef888955b6b4b3941b8b5e5b1734fc6883e04b2a67e1490dc5), [`0x130ee36f…`](https://explorer-studio.genlayer.com/tx/0x130ee36fedeab84ed2b0c7c13e116cd371f1a0afab487dd2049c783452381858)) ended `CANCELED`: the leader
  returned successfully with one queued message, no validator vote was recorded, and the raw record
  of the first shows `max_recovery_cycles_exceeded`
  ([`data/receipts/d.withdraw.raw_after_cancel.json`](data/receipts/d.withdraw.raw_after_cancel.json)).
  The 25 other transactions, including the external-message payout [`0xe5033acb…`](https://explorer-studio.genlayer.com/tx/0xe5033acb84941895854c5f50ba65d7e2206eab2bf0812b14de683283b1375b24), were decided
  normally. I do not know the cause; it is worth a question to the Studio team.
* **Studio keeps no record of contract events** (pattern 10).
* **genlayer-py hides why a read failed.** It keeps only the error's code and message
  (`execution failed`), dropping the `data` field that carries GenVM's traceback. The runner in this
  folder keeps the whole error object, which is how the reasons quoted above were recorded.

## What Direct Mode tells you, and what it does not

genlayer-test's Direct Mode runs your contract in-process with the same std library, which makes it
fast and good for storage logic, arithmetic and hashing. It differs from GenVM in the places this
guide touches, and a test that passes there can be wrong on chain:

| Pattern | Direct Mode test | GenVM (studionet) |
|---|---|---|
| 7 | a tuple stays a tuple | a list |
| 8 | an undeclared attribute survives | gone after the transaction |
| 10 | `.emit()` does nothing, no error | emitted, not kept by Studio |
| 13, 18 | unmarked and internal methods can be called | refused |
| 14 | `assert` text visible | `exit_code 1` |
| 15 | a failed call keeps its writes | all writes discarded |
| 17 | a write in a view is kept | discarded |
| 19 | value to a non-payable method accepted | refused |
| 22 | a float is returned | the call fails |
| 24 | `warp()` does not move `time.time()` | all clocks agree |
| 25 | `random` changes every call | fixed |
| 30 | a number-like mocked reply is an `int` | `str` |

Each row is a `test_dm_…` test next to a studionet run; the full study of these differences is
[`research/direct-mode-fidelity`](../../research/direct-mode-fidelity/).

## How this was tested

* **Pre-registered first.** [`PREREG.md`](PREREG.md) and [`prereg.json`](prereg.json) froze the 30
  claims and every check that decides them before any test ran. Six amendments followed, each
  written down before the step it changed ([`PREREG_AMENDMENTS.md`](PREREG_AMENDMENTS.md)): A1, A2
  and A5 fix faults in my own test code, A4 replaces a wrong way of paying an account (pattern 20),
  and A3 and A6 respond to studionet canceling message transactions. None changed a predicted value.
* **Three runs.** Direct Mode: 39 tests; 35 pass and the 4 strict-xfail negative controls fail
  as required ([`data/direct_results.json`](data/direct_results.json)). Solidity: 8 of 8 files compile
  with solc 0.8.28, the negative control is refused, 16 of 16 forge tests pass
  ([`data/solidity_results.json`](data/solidity_results.json)). Studionet: 29 transactions
  (budget about 25; 3 added by amendment A4 and 2 retries of canceled transactions, 1 planned
  transaction skipped) and free reads, with every JSON-RPC request logged
  ([`data/requests.log`](data/requests.log), 409 requests, spaced at least 1.2 s apart).
* **Judged by script.** [`tests/judge.py`](tests/judge.py) evaluates the frozen checks and writes
  [`results/claims.json`](results/claims.json); [`verify.py`](verify.py) re-implements the rules on
  its own and also re-checks transaction hashes, file hashes, every code block in this page against
  its source file, and the cited source lines.
* **H1** (at least 5 confirmed surprises the docs do not state) **is supported: 11**, patterns
  4, 5, 7, 8, 10, 11, 13, 16, 17, 22 and 23. The docs check is in
  [`data/docs_check.json`](data/docs_check.json); it counts a claim as stated if any docs line states
  part of it.

### Limitations

* One network, one day. Studionet does not report its executor build.
* Patterns 12 and 27 were not observed, and pattern 26 only partly, because of the canceled message
  transactions.
* Each studionet step ran once (apart from the two retries). Web and LLM results depend on the
  validators of the moment.
* The runner is the v0.2-layout `py-genlayer:1jb45aa8…`; studionet does not accept the v0.3 one
  (see `research/direct-mode-fidelity`). The v0.3 SDK may change some details.

## Reproduce

```bash
python3 -m venv /tmp/s2g/venv && /tmp/s2g/venv/bin/pip install genlayer-test==0.29.2 pytest
python3 -m venv /tmp/s2g/venv_net && /tmp/s2g/venv_net/bin/pip install genlayer-py==0.19.2
cd docs/solidity-to-genlayer
/tmp/s2g/venv/bin/python -m pytest tests/test_direct.py      # Direct Mode -> data/direct_results.json
python3 tests/run_solidity.py                                  # solc 0.8.28 + forge -> data/solidity_results.json
/tmp/s2g/venv_net/bin/python tests/run_studionet.py            # studionet; key roles s2g-runner, s2g-outsider
/tmp/s2g/venv_net/bin/python tests/run_studionet.py --reread-errors
python3 tests/std_identity.py <genvm checkout at 387e1a66>
python3 tests/docs_check.py <genlayer-docs checkout at a171ba9>
python3 tests/judge.py && python3 tests/build_readme.py
python3 tests/citations.py <dir with genvm, genlayer-docs, genlayer-studio> <site-packages>/gltest
python3 verify.py                                              # stdlib only
```

`S2G_SRC=<dir with the three checkouts> python3 verify.py` also re-reads every cited line.

## Files

| Path | What |
|---|---|
| `contracts/` | the GenLayer side: 12 contract files, every example in this page |
| `solidity/` | the Solidity side, `test/Expectations.t.sol` (forge), `negative/ViewWrites.sol` |
| `tests/test_direct.py`, `tests/conftest.py` | Direct Mode suite |
| `tests/run_studionet.py` | studionet plan and runner (resumable, logs every request) |
| `tests/run_solidity.py` | solc and forge |
| `tests/claims.py`, `tests/judge.py` | the frozen claims and their judge |
| `tests/docs_check.py`, `tests/std_identity.py`, `tests/citations.py` | docs check, std identity, cited lines |
| `tests/build_readme.py`, `tests/README.template.md` | this page, rendered from the files that run |
| `data/` | raw results, full transaction records (`receipts/`), request log |
| `results/claims.json` | the verdict on every check |
| `PREREG.md`, `prereg.json`, `prereg.sha256`, `PREREG_AMENDMENTS.md` | pre-registration and amendments |
| `verify.py`, `MANIFEST.sha256` | independent re-check and file hashes |

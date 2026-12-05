"""A very small EVM interpreter, standard library only.

It is enough to run the pure and storage-light view getters of the Clarke staking contracts
offline, from the deployedBytecode in the genlayer-networks Hardhat artifacts. It supports
arithmetic, comparison, bit, stack, memory, jump, CALLDATA*, CODECOPY and SLOAD (from a dict
the caller supplies). Anything that would touch the outside world (CALL, LOG, SSTORE, ...)
aborts. It is a reading aid, not a full EVM: results are only trusted where they are
cross-checked (see PREREGISTRATION.md, controls NC5 and NC6).
"""
import re

M = 1 << 256


def _s(x):
    return x - M if x >> 255 else x


class Abort(Exception):
    pass


def load_code(code_hex):
    h = code_hex[2:] if code_hex.startswith("0x") else code_hex
    # unlinked library placeholders become the zero address
    h = re.sub(r"__\$[0-9a-f]{34}\$__", "0" * 40, h)
    return bytes.fromhex(h)


def run(code, calldata, storage=None, sload_log=None, max_steps=400000):
    if isinstance(code, str):
        code = load_code(code)
    jumpdests = set()
    i = 0
    while i < len(code):
        op = code[i]
        if op == 0x5B:
            jumpdests.add(i)
        i += 1 + (op - 0x5F if 0x60 <= op <= 0x7F else 0)
    st, mem, pc, cd = [], bytearray(), 0, calldata

    def mext(o, n):
        if len(mem) < o + n:
            mem.extend(b"\0" * (o + n - len(mem)))

    for _ in range(max_steps):
        op = code[pc] if pc < len(code) else 0
        pc += 1
        if 0x60 <= op <= 0x7F:
            n = op - 0x5F
            st.append(int.from_bytes(code[pc:pc + n], "big"))
            pc += n
            continue
        if op == 0x5F:
            st.append(0)
        elif 0x80 <= op <= 0x8F:
            st.append(st[-(op - 0x7F)])
        elif 0x90 <= op <= 0x9F:
            k = op - 0x8F
            st[-1], st[-1 - k] = st[-1 - k], st[-1]
        elif op == 0x00:
            return b""
        elif op == 0x01:
            a, b = st.pop(), st.pop(); st.append((a + b) % M)
        elif op == 0x02:
            a, b = st.pop(), st.pop(); st.append((a * b) % M)
        elif op == 0x03:
            a, b = st.pop(), st.pop(); st.append((a - b) % M)
        elif op == 0x04:
            a, b = st.pop(), st.pop(); st.append(a // b if b else 0)
        elif op == 0x05:
            a, b = _s(st.pop()), _s(st.pop())
            st.append(0 if b == 0 else ((abs(a) // abs(b)) * (1 if (a < 0) == (b < 0) else -1)) % M)
        elif op == 0x06:
            a, b = st.pop(), st.pop(); st.append(a % b if b else 0)
        elif op == 0x07:
            a, b = _s(st.pop()), _s(st.pop())
            st.append(0 if b == 0 else ((abs(a) % abs(b)) * (1 if a >= 0 else -1)) % M)
        elif op == 0x08:
            a, b, n = st.pop(), st.pop(), st.pop(); st.append((a + b) % n if n else 0)
        elif op == 0x09:
            a, b, n = st.pop(), st.pop(), st.pop(); st.append((a * b) % n if n else 0)
        elif op == 0x0A:
            a, b = st.pop(), st.pop(); st.append(pow(a, b, M))
        elif op == 0x0B:
            b, x = st.pop(), st.pop()
            if b < 31:
                m = 1 << (8 * b + 7)
                x = (x | (M - (m << 1))) if x & m else (x & ((m << 1) - 1))
            st.append(x % M)
        elif op == 0x10:
            a, b = st.pop(), st.pop(); st.append(int(a < b))
        elif op == 0x11:
            a, b = st.pop(), st.pop(); st.append(int(a > b))
        elif op == 0x12:
            a, b = st.pop(), st.pop(); st.append(int(_s(a) < _s(b)))
        elif op == 0x13:
            a, b = st.pop(), st.pop(); st.append(int(_s(a) > _s(b)))
        elif op == 0x14:
            a, b = st.pop(), st.pop(); st.append(int(a == b))
        elif op == 0x15:
            st.append(int(st.pop() == 0))
        elif op == 0x16:
            a, b = st.pop(), st.pop(); st.append(a & b)
        elif op == 0x17:
            a, b = st.pop(), st.pop(); st.append(a | b)
        elif op == 0x18:
            a, b = st.pop(), st.pop(); st.append(a ^ b)
        elif op == 0x19:
            st.append(M - 1 - st.pop())
        elif op == 0x1A:
            i_, x = st.pop(), st.pop(); st.append((x >> (8 * (31 - i_))) & 0xFF if i_ < 32 else 0)
        elif op == 0x1B:
            sh, v = st.pop(), st.pop(); st.append((v << sh) % M if sh < 256 else 0)
        elif op == 0x1C:
            sh, v = st.pop(), st.pop(); st.append(v >> sh if sh < 256 else 0)
        elif op == 0x1D:
            sh, v = st.pop(), st.pop(); st.append((_s(v) >> min(sh, 255)) % M)
        elif op == 0x34:  # CALLVALUE
            st.append(0)
        elif op == 0x35:
            o = st.pop(); st.append(int.from_bytes((cd[o:o + 32] + b"\0" * 32)[:32], "big"))
        elif op == 0x36:
            st.append(len(cd))
        elif op == 0x37:
            d, o, n = st.pop(), st.pop(), st.pop(); mext(d, n); mem[d:d + n] = (cd[o:o + n] + b"\0" * n)[:n]
        elif op == 0x38:
            st.append(len(code))
        elif op == 0x39:
            d, o, n = st.pop(), st.pop(), st.pop(); mext(d, n); mem[d:d + n] = (code[o:o + n] + b"\0" * n)[:n]
        elif op == 0x50:
            st.pop()
        elif op == 0x51:
            o = st.pop(); mext(o, 32); st.append(int.from_bytes(mem[o:o + 32], "big"))
        elif op == 0x52:
            o, v = st.pop(), st.pop(); mext(o, 32); mem[o:o + 32] = v.to_bytes(32, "big")
        elif op == 0x54:
            if storage is None:
                raise Abort("sload")
            k = st.pop()
            if sload_log is not None:
                sload_log.append(k)
            st.append(storage.get(k, 0))
        elif op == 0x56:
            d = st.pop()
            if d not in jumpdests:
                raise Abort("bad jump")
            pc = d
        elif op == 0x57:
            d, c = st.pop(), st.pop()
            if c:
                if d not in jumpdests:
                    raise Abort("bad jumpi")
                pc = d
        elif op == 0x59:
            st.append(len(mem))
        elif op == 0x5A:
            st.append(10 ** 7)
        elif op == 0x5B:
            pass
        elif op == 0xF3:
            o, n = st.pop(), st.pop(); mext(o, n); return bytes(mem[o:o + n])
        elif op == 0xFD:
            raise Abort("revert")
        else:
            raise Abort("unsupported opcode 0x%02x at %d" % (op, pc - 1))
    raise Abort("step limit")

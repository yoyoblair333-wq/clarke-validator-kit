"""Tests for glv-backup. Real age encryption, real v3 keystores (eth-account, dev-only)."""
import hashlib
import json
import os
import subprocess
import sys

import pytest

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
import glv_backup as gb  # noqa: E402

eth_account = pytest.importorskip("eth_account")
Account = eth_account.Account

OWNER_PW = "correct horse owner"
OPER_PW = "correct horse operator"
SECRET_MARKERS = [OWNER_PW, OPER_PW, "sk-or-v1-SECRETKEY", "CONDUITSECRET123"]


def write(path, data, mode=0o600):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb" if isinstance(data, bytes) else "w") as f:
        f.write(data)
    os.chmod(path, mode)


def make_keystore(pw, kdf="scrypt"):
    acct = Account.create()
    ks = Account.encrypt(acct.key, pw, kdf=kdf, iterations=2 if kdf == "pbkdf2" else 1024)
    return acct.address.lower(), json.dumps(ks)


@pytest.fixture
def host(tmp_path):
    root = tmp_path / "host"
    owner_addr, owner_ks = make_keystore(OWNER_PW)
    oper_addr, oper_ks = make_keystore(OPER_PW)
    write(root / "root/.genlayer/keystores/owner.json", owner_ks)
    write(root / "root/.genlayer/keystores/operator.json", oper_ks)
    write(root / "root/owner-password.txt", OWNER_PW + "\n")
    write(root / "root/operator-password.txt", OPER_PW + "\n")
    write(root / "opt/genlayer/current/data/node/keystore/UTC--op", oper_ks)
    write(root / "opt/genlayer/current/configs/node/config.yaml",
          f"node:\n  validatorWalletAddress: '0x{'ab' * 20}'\n  operatorAddress: '{oper_addr}'\n", 0o644)
    write(root / "opt/genlayer/node.env",
          "GENLAYERNODE_ROLLUP_GENLAYERCHAINRPCKEY=CONDUITSECRET123\nOPENROUTERKEY=sk-or-v1-SECRETKEY\nGENLAYERNODE_PASSWORD=x\n")
    write(root / "etc/systemd/system/genlayer-node.service", "[Unit]\n", 0o644)
    write(root / "etc/cron.d/gl-monitor", "*/5 * * * * root /root/gl-monitor.sh\n", 0o644)
    return {"root": str(root), "owner": owner_addr, "oper": oper_addr}


@pytest.fixture
def agekey(tmp_path):
    ident = tmp_path / "id.txt"
    subprocess.run(["age-keygen", "-o", str(ident)], check=True, capture_output=True)
    pub = [l for l in ident.read_text().splitlines() if l.startswith("# public key:")][0].split(": ")[1]
    return str(ident), pub


def run(argv, capsys):
    rc = gb.main(argv)
    out = capsys.readouterr()
    return rc, out.out + out.err


def create(host, agekey, tmp_path, capsys):
    out = tmp_path / "out"
    rc, text = run(["create", "--root", host["root"], "--out", str(out), "-r", agekey[1], "--label", "t"], capsys)
    assert rc == 0, text
    arc = [f for f in os.listdir(out) if f.endswith(".tar.gz.age")][0]
    return str(out / arc), text


# ---------------------------------------------------------------- keccak
@pytest.mark.parametrize("msg,digest", [
    (b"", "c5d2460186f7233c927e7db2dcc703c0e500b653ca82273b7bfad8045d85a470"),
    (b"abc", "4e03657aea45a94fc7d47ba826c8d667c0d1e6e33a64a036ec44f58fa12d6c45"),
    (b"a" * 200, None),
])
def test_keccak_vectors(msg, digest):
    from eth_utils import keccak
    got = gb.keccak256(msg).hex()
    assert got == keccak(msg).hex()
    if digest:
        assert got == digest


def test_keccak_block_boundaries():
    from eth_utils import keccak
    for n in (134, 135, 136, 137, 271, 272, 273):
        assert gb.keccak256(b"x" * n) == keccak(b"x" * n)


# ------------------------------------------------------------ password MAC
@pytest.mark.parametrize("kdf", ["scrypt", "pbkdf2"])
def test_password_unlocks(kdf):
    _, ks = make_keystore("pw1", kdf)
    _, crypto = gb.keystore_info(ks.encode())
    assert gb.password_unlocks(crypto, "pw1")
    assert not gb.password_unlocks(crypto, "pw2")


def test_keystore_info_rejects_junk():
    for bad in (b"{", b"{}", json.dumps({"version": 1, "crypto": {}}).encode()):
        with pytest.raises(ValueError):
            gb.keystore_info(bad)


# ---------------------------------------------------------------- plan
def test_plan_lists_names_not_secrets(host, capsys):
    rc, text = run(["plan", "--root", host["root"]], capsys)
    assert rc == 0
    assert "owner.json" in text and "node.env" in text
    assert "2 password file(s) matched" in text
    for s in SECRET_MARKERS:
        assert s not in text


def test_plan_flags_loose_modes(host, capsys):
    os.chmod(os.path.join(host["root"], "root/owner-password.txt"), 0o644)
    rc, text = run(["plan", "--root", host["root"]], capsys)
    assert "WARN /root/owner-password.txt is readable" in text


def test_plan_missing_required(tmp_path, capsys):
    os.makedirs(tmp_path / "empty")
    rc, text = run(["plan", "--root", str(tmp_path / "empty")], capsys)
    assert rc == 1 and "MISSING (required)" in text


# ------------------------------------------------------------ create/verify
def test_create_verify_roundtrip(host, agekey, tmp_path, capsys):
    arc, text = create(host, agekey, tmp_path, capsys)
    for s in SECRET_MARKERS:
        assert s not in text
    raw = open(arc, "rb").read()
    for s in SECRET_MARKERS:
        assert s.encode() not in raw  # archive is encrypted
    man = open(arc.replace(".tar.gz.age", ".manifest.json")).read()
    for s in SECRET_MARKERS:
        assert s not in man
    assert "node.env" not in man  # outer manifest carries no secret file names
    assert host["owner"] in man and host["oper"] in man
    rc, text = run(["verify", arc, "-i", agekey[0]], capsys)
    assert rc == 0, text
    assert "unlocks /root/.genlayer/keystores/owner.json" in text
    assert "unlocks /root/.genlayer/keystores/operator.json" in text
    assert f"config operatorAddress {host['oper']} has keystore" in text
    assert "3 variables set" in text
    assert "backup is restorable" in text
    for s in SECRET_MARKERS:
        assert s not in text


def test_verify_wrong_identity(host, agekey, tmp_path, capsys):
    arc, _ = create(host, agekey, tmp_path, capsys)
    other = tmp_path / "other.txt"
    subprocess.run(["age-keygen", "-o", str(other)], check=True, capture_output=True)
    rc, text = run(["verify", arc, "-i", str(other)], capsys)
    assert rc == 1 and "age decrypt failed" in text


def test_verify_detects_wrong_password_file(host, agekey, tmp_path, capsys):
    gb_root = host["root"]
    with open(os.path.join(gb_root, "root/owner-password.txt"), "w") as f:
        f.write("stale password\n")
    arc, _ = create(host, agekey, tmp_path, capsys)
    rc, text = run(["verify", arc, "-i", agekey[0]], capsys)
    assert rc == 1
    assert "owner-password.txt does NOT unlock" in text
    assert "stale password" not in text


def test_verify_detects_operator_without_keystore(host, agekey, tmp_path, capsys):
    cfg = os.path.join(host["root"], "opt/genlayer/current/configs/node/config.yaml")
    with open(cfg, "w") as f:
        f.write(f"node:\n  operatorAddress: '0x{'cd' * 20}'\n")
    arc, _ = create(host, agekey, tmp_path, capsys)
    rc, text = run(["verify", arc, "-i", agekey[0]], capsys)
    assert rc == 1 and "has NO keystore" in text


def test_verify_detects_tampered_archive(host, agekey, tmp_path, capsys):
    arc, _ = create(host, agekey, tmp_path, capsys)
    data = bytearray(open(arc, "rb").read())
    data[-5] ^= 0xFF
    open(arc, "wb").write(bytes(data))
    rc, text = run(["verify", arc, "-i", agekey[0]], capsys)
    assert rc == 1
    assert "DOES NOT match" in text


def test_verify_json(host, agekey, tmp_path, capsys):
    arc, _ = create(host, agekey, tmp_path, capsys)
    rc, text = run(["verify", arc, "-i", agekey[0], "--json"], capsys)
    data = json.loads(text)
    assert rc == 0 and data[-1]["level"] == "PASS"


def test_create_requires_recipient(host, tmp_path, capsys):
    with pytest.raises(SystemExit):
        gb.main(["create", "--root", host["root"], "--out", str(tmp_path / "o")])


def test_create_rejects_bad_recipient(host, tmp_path):
    with pytest.raises(SystemExit):
        gb.main(["create", "--root", host["root"], "--out", str(tmp_path / "o"), "-r", "hello"])


def test_multiple_recipients(host, agekey, tmp_path, capsys):
    second = tmp_path / "second.txt"
    subprocess.run(["age-keygen", "-o", str(second)], check=True, capture_output=True)
    pub2 = [l for l in second.read_text().splitlines() if l.startswith("# public key:")][0].split(": ")[1]
    out = tmp_path / "out2"
    rc, _ = run(["create", "--root", host["root"], "--out", str(out), "-r", agekey[1], "-r", pub2], capsys)
    arc = str(out / [f for f in os.listdir(out) if f.endswith(".age")][0])
    assert run(["verify", arc, "-i", agekey[0]], capsys)[0] == 0
    assert run(["verify", arc, "-i", str(second)], capsys)[0] == 0


def test_archive_file_mode(host, agekey, tmp_path, capsys):
    arc, _ = create(host, agekey, tmp_path, capsys)
    assert os.stat(arc).st_mode & 0o777 == 0o600


# ---------------------------------------------------------------- drill
def test_drill_restores_exact_bytes_and_modes(host, agekey, tmp_path, capsys):
    arc, _ = create(host, agekey, tmp_path, capsys)
    target = tmp_path / "drill"
    rc, text = run(["drill", arc, "-i", agekey[0], "--target", str(target), "--keep"], capsys)
    assert rc == 0, text
    assert "measured restore time" in text
    for rel in ("root/.genlayer/keystores/owner.json", "opt/genlayer/node.env", "etc/cron.d/gl-monitor"):
        a = open(os.path.join(host["root"], rel), "rb").read()
        b = open(target / rel, "rb").read()
        assert hashlib.sha256(a).digest() == hashlib.sha256(b).digest()
        assert os.stat(os.path.join(host["root"], rel)).st_mode == os.stat(target / rel).st_mode


def test_drill_refuses_root(host, agekey, tmp_path, capsys):
    arc, _ = create(host, agekey, tmp_path, capsys)
    with pytest.raises(SystemExit):
        gb.main(["drill", arc, "-i", agekey[0], "--target", "/"])


# --------------------------------------------------------------- restore
def test_restore_refuses_overwrite_then_forces(host, agekey, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(gb, "node_running", lambda: False)
    arc, _ = create(host, agekey, tmp_path, capsys)
    newroot = tmp_path / "new"
    assert run(["restore", arc, "-i", agekey[0], "--root", str(newroot)], capsys)[0] == 0
    with pytest.raises(SystemExit):
        gb.main(["restore", arc, "-i", agekey[0], "--root", str(newroot)])
    assert gb.main(["restore", arc, "-i", agekey[0], "--root", str(newroot), "--force"]) == 0


def test_restore_refuses_while_node_runs(host, agekey, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(gb, "node_running", lambda: True)
    arc, _ = create(host, agekey, tmp_path, capsys)
    with pytest.raises(SystemExit):
        gb.main(["restore", arc, "-i", agekey[0], "--root", str(tmp_path / "x")])


def test_restore_refuses_unverifiable(host, agekey, tmp_path, capsys, monkeypatch):
    monkeypatch.setattr(gb, "node_running", lambda: False)
    with open(os.path.join(host["root"], "root/owner-password.txt"), "w") as f:
        f.write("wrong\n")
    arc, _ = create(host, agekey, tmp_path, capsys)
    with pytest.raises(SystemExit):
        gb.main(["restore", arc, "-i", agekey[0], "--root", str(tmp_path / "y")])
    assert not os.path.exists(tmp_path / "y" / "root")


def test_unsafe_tar_member_rejected(tmp_path):
    import io
    import tarfile
    buf = io.BytesIO()
    with tarfile.open(fileobj=buf, mode="w:gz") as t:
        ti = tarfile.TarInfo("../evil")
        ti.size = 1
        t.addfile(ti, io.BytesIO(b"x"))
    with pytest.raises(RuntimeError):
        gb.extract_safely(buf.getvalue(), str(tmp_path / "d"))


# ----------------------------------------------------------------- prune
def test_prune(tmp_path, capsys):
    d = tmp_path / "p"
    d.mkdir()
    for i in range(5):
        (d / f"glv-backup-h-2026120{i}T000000Z.tar.gz.age").write_text("x")
        (d / f"glv-backup-h-2026120{i}T000000Z.manifest.json").write_text("{}")
    assert gb.main(["prune", str(d), "--keep", "2"]) == 0
    left = sorted(os.listdir(d))
    assert len(left) == 4 and left[0].startswith("glv-backup-h-20261203")

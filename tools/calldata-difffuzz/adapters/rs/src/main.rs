//! Rust adapter. Same JSONL protocol as cdfuzz/pyworker.py.
//!     cdfuzz-rs rc7 | v0216 | rc7-codec
//! rc7       genlayer_calldata::{encode, decode}            (genvm v0.3.0-rc7, unchanged crate)
//! rc7-codec genlayer_calldata::decode_obj::<Value>         (the codec path the host uses; decode only)
//! v0216     sdk-rs calldata bin.rs/types.rs at genvm v0.2.16, copied unchanged
//! A value with a lone surrogate cannot be a Rust String: reported as {"ok": -1} (unrepresentable).
//! Everything runs on a 1 GiB-stack thread so 2000-deep values do not overflow on drop/convert.

mod v0216;

use num_bigint::BigInt;
use std::io::{BufRead, Write};

enum N {
    Null,
    Bool(bool),
    Int(BigInt),
    Bytes(Vec<u8>),
    Str(Option<String>),
    Addr([u8; 20]),
    List(Vec<N>),
    Map(Vec<(Option<String>, N)>),
}

fn ct_parse(s: &str) -> Result<N, String> {
    let b = s.as_bytes();
    let mut pos = 0usize;
    struct F {
        items: Vec<N>,
        keys: Vec<Option<String>>,
        rem: usize,
        map: bool,
        key: Option<Option<String>>,
    }
    let mut stack: Vec<F> = vec![F { items: vec![], keys: vec![], rem: 1, map: false, key: None }];
    let until = |pos: &mut usize, ch: u8| -> &str {
        let start = *pos;
        while b[*pos] != ch {
            *pos += 1;
        }
        let r = &s[start..*pos];
        *pos += 1;
        r
    };
    let utf = |h: &str| -> Option<String> { String::from_utf8(hex::decode(h).unwrap()).ok() };
    loop {
        let top = stack.last_mut().unwrap();
        if top.rem == 0 {
            let f = stack.pop().unwrap();
            let done = if f.map { N::Map(f.keys.into_iter().zip(f.items).collect()) } else { N::List(f.items) };
            match stack.last_mut() {
                None => {
                    if let N::List(mut v) = done {
                        return Ok(v.pop().unwrap());
                    }
                    unreachable!()
                }
                Some(p) => {
                    if p.map {
                        p.keys.push(p.key.take().unwrap());
                    }
                    p.items.push(done);
                    p.rem -= 1;
                }
            }
            continue;
        }
        if top.map {
            let k = until(&mut pos, b';');
            top.key = Some(utf(k));
        }
        let c = b[pos];
        pos += 1;
        let v = match c {
            b'l' | b'm' => {
                let cnt: usize = until(&mut pos, b':').parse().unwrap();
                stack.push(F { items: vec![], keys: vec![], rem: cnt, map: c == b'm', key: None });
                continue;
            }
            b'n' => N::Null,
            b't' => N::Bool(true),
            b'f' => N::Bool(false),
            b'i' => N::Int(until(&mut pos, b';').parse().unwrap()),
            b'y' => N::Bytes(hex::decode(until(&mut pos, b';')).unwrap()),
            b's' => N::Str(utf(until(&mut pos, b';'))),
            b'a' => {
                let mut a = [0u8; 20];
                a.copy_from_slice(&hex::decode(&s[pos..pos + 40]).unwrap());
                pos += 40;
                N::Addr(a)
            }
            _ => return Err(format!("bad CT tag {}", c as char)),
        };
        let top = stack.last_mut().unwrap();
        if top.map {
            top.keys.push(top.key.take().unwrap());
        }
        top.items.push(v);
        top.rem -= 1;
    }
}

// ---- rc7
fn to_rc7(n: N) -> Option<genlayer_calldata::Value> {
    use genlayer_calldata::{Address, Value};
    Some(match n {
        N::Null => Value::Null,
        N::Bool(b) => Value::Bool(b),
        N::Int(i) => Value::Number(i),
        N::Bytes(b) => Value::Bytes(b),
        N::Str(s) => Value::Str(s?),
        N::Addr(a) => Value::Address(Address::from(a)),
        N::List(v) => Value::Array(v.into_iter().map(to_rc7).collect::<Option<Vec<_>>>()?),
        N::Map(v) => {
            let mut m = std::collections::BTreeMap::new();
            for (k, x) in v {
                m.insert(k?, to_rc7(x)?);
            }
            Value::Map(m)
        }
    })
}

fn rc7_ct(v: &genlayer_calldata::Value, out: &mut String) {
    use genlayer_calldata::Value;
    match v {
        Value::Null => out.push('n'),
        Value::Bool(true) => out.push('t'),
        Value::Bool(false) => out.push('f'),
        Value::Number(i) => out.push_str(&format!("i{};", i)),
        Value::Bytes(b) => out.push_str(&format!("y{};", hex::encode(b))),
        Value::Str(s) => out.push_str(&format!("s{};", hex::encode(s.as_bytes()))),
        Value::Address(a) => out.push_str(&format!("a{}", hex::encode(a.raw()))),
        Value::Array(v) => {
            out.push_str(&format!("l{}:", v.len()));
            for x in v {
                rc7_ct(x, out);
            }
        }
        Value::Map(m) => {
            out.push_str(&format!("m{}:", m.len()));
            for (k, x) in m {
                out.push_str(&format!("{};", hex::encode(k.as_bytes())));
                rc7_ct(x, out);
            }
        }
    }
}

// ---- v0216
fn to_v0216(n: N) -> Option<v0216::types::Value> {
    use v0216::types::{Address, Value};
    Some(match n {
        N::Null => Value::Null,
        N::Bool(b) => Value::Bool(b),
        N::Int(i) => Value::Number(i),
        N::Bytes(b) => Value::Bytes(b),
        N::Str(s) => Value::Str(s?),
        N::Addr(a) => Value::Address(Address::from(a)),
        N::List(v) => Value::Array(v.into_iter().map(to_v0216).collect::<Option<Vec<_>>>()?),
        N::Map(v) => {
            let mut m = std::collections::BTreeMap::new();
            for (k, x) in v {
                m.insert(k?, to_v0216(x)?);
            }
            Value::Map(m)
        }
    })
}

fn v0216_ct(v: &v0216::types::Value, out: &mut String) {
    use v0216::types::Value;
    match v {
        Value::Null => out.push('n'),
        Value::Bool(true) => out.push('t'),
        Value::Bool(false) => out.push('f'),
        Value::Number(i) => out.push_str(&format!("i{};", i)),
        Value::Bytes(b) => out.push_str(&format!("y{};", hex::encode(b))),
        Value::Str(s) => out.push_str(&format!("s{};", hex::encode(s.as_bytes()))),
        Value::Address(a) => out.push_str(&format!("a{}", hex::encode(a.raw()))),
        Value::Array(v) => {
            out.push_str(&format!("l{}:", v.len()));
            for x in v {
                v0216_ct(x, out);
            }
        }
        Value::Map(m) => {
            out.push_str(&format!("m{}:", m.len()));
            for (k, x) in m {
                out.push_str(&format!("{};", hex::encode(k.as_bytes())));
                v0216_ct(x, out);
            }
        }
    }
}

#[derive(serde::Deserialize)]
struct Req {
    id: serde_json::Value,
    op: String,
    ct: Option<String>,
    h: Option<String>,
}

fn handle(mode: &str, r: &Req) -> serde_json::Value {
    use serde_json::json;
    let id = r.id.clone();
    if r.op == "e" {
        let n = match ct_parse(r.ct.as_deref().unwrap()) {
            Ok(n) => n,
            Err(e) => return json!({"id": id, "ok": 0, "e": format!("CT: {e}")}),
        };
        match mode {
            "rc7" => match to_rc7(n) {
                Some(v) => json!({"id": id, "ok": 1, "h": hex::encode(genlayer_calldata::encode(&v))}),
                None => json!({"id": id, "ok": -1, "e": "unrepresentable: not UTF-8"}),
            },
            "v0216" => match to_v0216(n) {
                Some(v) => json!({"id": id, "ok": 1, "h": hex::encode(v0216::bin::encode(&v))}),
                None => json!({"id": id, "ok": -1, "e": "unrepresentable: not UTF-8"}),
            },
            _ => json!({"id": id, "ok": -2, "e": "decoder-only adapter"}),
        }
    } else {
        let data = hex::decode(r.h.as_deref().unwrap()).unwrap();
        let mut out = String::new();
        match mode {
            "rc7" => match genlayer_calldata::decode(&data) {
                Ok(v) => {
                    rc7_ct(&v, &mut out);
                    json!({"id": id, "ok": 1, "ct": out})
                }
                Err(e) => json!({"id": id, "ok": 0, "e": format!("{:?}", e).chars().take(80).collect::<String>()}),
            },
            "rc7-codec" => match genlayer_calldata::decode_obj::<genlayer_calldata::Value>(&data) {
                Ok(v) => {
                    rc7_ct(&v, &mut out);
                    json!({"id": id, "ok": 1, "ct": out})
                }
                Err(e) => json!({"id": id, "ok": 0, "e": format!("{:?}", e).chars().take(80).collect::<String>()}),
            },
            "v0216" => match v0216::bin::decode(&data) {
                Ok(v) => {
                    v0216_ct(&v, &mut out);
                    json!({"id": id, "ok": 1, "ct": out})
                }
                Err(e) => json!({"id": id, "ok": 0, "e": format!("{:?}", e).chars().take(80).collect::<String>()}),
            },
            _ => panic!("mode"),
        }
    }
}

fn main() {
    let mode = std::env::args().nth(1).expect("mode: rc7 | v0216 | rc7-codec");
    let t = std::thread::Builder::new()
        .stack_size(1 << 30)
        .spawn(move || {
            let stdin = std::io::stdin();
            let stdout = std::io::stdout();
            let mut out = std::io::BufWriter::new(stdout.lock());
            for line in stdin.lock().lines() {
                let line = line.unwrap();
                let r: Req = serde_json::from_str(&line).unwrap();
                let rep = handle(&mode, &r);
                writeln!(out, "{}", rep).unwrap();
            }
        })
        .unwrap();
    t.join().unwrap();
}

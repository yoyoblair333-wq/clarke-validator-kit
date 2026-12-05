use bytes::Bytes;
use genlayer_sdk::abi::entry::MessageData;
use genlayer_sdk::abi::entry::contract_def::{ConsensusStageData, Contract, MainCalldata};
use genlayer_sdk::calldata::Value;

/// genlayer-py >= 0.19 and genlayer-js 2.x send the method name under the key "";
/// GenVM's Python runner sends it under "method". Accept both.
fn parse_call(data: &[u8]) -> Result<MainCalldata, String> {
    let mut call = MainCalldata::parse(data).map_err(|error| error.to_string())?;
    if call.method.is_empty() {
        if let Ok(Value::Map(map)) = genlayer_sdk::calldata::decode(data) {
            if let Some(Value::Str(method)) = map.get("") {
                call.method = method.clone();
            }
        }
    }
    Ok(call)
}

#[derive(Default)]
struct HelloContract;

impl Contract for HelloContract {
    fn handle_main(&mut self, message: MessageData, data: Bytes) -> Result<Value, String> {
        if message.is_init {
            return Ok(Value::Null);
        }

        let call = parse_call(&data)?;
        if call.method != "greet" {
            return Err(format!("unknown method: {}", call.method));
        }

        let name = match (call.args.as_slice(), call.kwargs.is_empty()) {
            ([Value::Str(name)], true) => name,
            _ => return Err("greet expects one positional string argument".into()),
        };

        Ok(Value::Str(format!("Hello, {name}!")))
    }

    fn handle_sandbox(&mut self, _message: MessageData, _data: Bytes) -> Result<Vec<u8>, String> {
        Err("this contract does not use a sandbox".into())
    }

    fn handle_consensus_stage(
        &mut self,
        _message: MessageData,
        _data: Bytes,
        _stage: ConsensusStageData,
    ) -> Result<Value, String> {
        Err("this contract does not run a nondeterministic consensus stage".into())
    }
}

genlayer_sdk::contract_main!(HelloContract);

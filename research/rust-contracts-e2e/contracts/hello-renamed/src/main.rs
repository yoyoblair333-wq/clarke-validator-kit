use bytes::Bytes;
use genlayer_sdk::abi::entry::MessageData;
use genlayer_sdk::abi::entry::contract_def::{ConsensusStageData, Contract, MainCalldata};
use genlayer_sdk::calldata::Value;

#[derive(Default)]
struct HelloContract;

impl Contract for HelloContract {
    fn handle_main(&mut self, message: MessageData, data: Bytes) -> Result<Value, String> {
        if message.is_init {
            return Ok(Value::Null);
        }

        let call = MainCalldata::parse(&data).map_err(|error| error.to_string())?;
        if call.method != "salute" {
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

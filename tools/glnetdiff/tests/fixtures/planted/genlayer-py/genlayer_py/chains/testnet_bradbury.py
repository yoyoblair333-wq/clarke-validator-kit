from genlayer_py.types import GenLayerChain

FEE_MANAGER_CONTRACT = {"address": "0x00000000000000000000000000000000A11Ce005", "abi": [{"type": "function", "name": "calculateMinAppealBond", "stateMutability": "view", "inputs": [{"name": "a0", "type": "bytes32", "internalType": "bytes32"}, {"name": "a1", "type": "uint256", "internalType": "uint256"}, {"name": "a2", "type": "uint8", "internalType": "uint8"}], "outputs": [{"name": "", "type": "uint256", "internalType": "uint256"}]}]}

testnet_bradbury = GenLayerChain(
    id=4221,
    rpc_urls={"default": {"http": ["https://rpc.example"]}},
    block_explorers={"default": {"name": "x", "url": "https://scan.example"}},
    consensus_main_contract={"address": "0x00000000000000000000000000000000a11CE002", "abi": [{"type": "function", "name": "addTransaction", "stateMutability": "nonpayable", "inputs": [{"name": "a0", "type": "address", "internalType": "address"}, {"name": "a1", "type": "bytes", "internalType": "bytes"}], "outputs": []}], "bytecode": ""},
    consensus_data_contract={"address": "0x00000000000000000000000000000000A11ce003", "abi": [{"type": "function", "name": "count", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "uint256", "internalType": "uint256"}]}]},
    staking_contract={"address": "0x00000000000000000000000000000000A11CE004", "abi": [{"type": "function", "name": "epoch", "stateMutability": "view", "inputs": [], "outputs": [{"name": "", "type": "uint256", "internalType": "uint256"}]}]},
    fee_manager_contract=FEE_MANAGER_CONTRACT,
    rounds_storage_contract={"address": "0x00000000000000000000000000000000a11cE006", "abi": []},
    appeals_contract={"address": "0x00000000000000000000000000000000A11Ce007", "abi": [{"type": "function", "name": "canAppeal", "stateMutability": "view", "inputs": [{"name": "a0", "type": "bytes32", "internalType": "bytes32"}, {"name": "a1", "type": "uint256", "internalType": "uint256"}], "outputs": [{"name": "", "type": "bool", "internalType": "bool"}]}]},
)

import {Address, defineChain} from "viem";
// A comment with an address-like string that is not a preset: none
export const FEE_MANAGER_CONTRACT = {
  address: "0x00000000000000000000000000000000A11Ce005" as Address,
  abi: [
  {
    "type": "function",
    "name": "calculateMinAppealBond",
    "stateMutability": "view",
    "inputs": [
      {
        "name": "a0",
        "type": "bytes32",
        "internalType": "bytes32"
      },
      {
        "name": "a1",
        "type": "uint256",
        "internalType": "uint256"
      },
      {
        "name": "a2",
        "type": "uint8",
        "internalType": "uint8"
      }
    ],
    "outputs": [
      {
        "name": "",
        "type": "uint256",
        "internalType": "uint256"
      }
    ]
  },
  {
    "type": "function",
    "name": "ghost",
    "stateMutability": "view",
    "inputs": [],
    "outputs": [
      {
        "name": "",
        "type": "uint256",
        "internalType": "uint256"
      }
    ]
  }
] as const,
};

export const testnetClarke: GenLayerChain = defineChain({
  id: 0x107d,
  rpcUrls: { default: { http: ["https://rpc.example"] } },
  blockExplorers: { default: { name: "x", url: "https://scan.example" } },
  consensusMainContract: { address: "0x00000000000000000000000000000000a11CE002" as Address, abi: [], bytecode: "" },
  feeManagerContract: FEE_MANAGER_CONTRACT,
  appealsContract: { address: "0x00000000000000000000000000000000A11Ce007" as Address, abi: [] },
});

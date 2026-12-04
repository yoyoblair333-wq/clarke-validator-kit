// Network definitions. Every address comes from the vendored dashboard cores (src/vendor/dash), which in turn
// take them from genlayer-js 2.2.0 chain configs and the clarke-validator-kit research; test/unit/networks.test.mjs
// asserts that they still match the installed genlayer-js chain configs.
import { testnetBradbury, testnetClarke, studionet } from 'genlayer-js/chains';
import { DEPLOYMENTS as STAKING_DEPLOYMENTS } from './vendor/dash/chooser/core.mjs';
import { DEPLOYMENTS as DATA_DEPLOYMENTS, DEFAULT_RPC } from './vendor/dash/contracts/core.mjs';

export type NetworkKey = 'bradbury' | 'clarke' | 'studionet';
export const NETWORK_KEYS: NetworkKey[] = ['bradbury', 'clarke', 'studionet'];

export interface ChainNetwork {
  key: 'bradbury' | 'clarke';
  kind: 'chain';
  name: string;
  chainId: 4221;
  rpcUrl: string;
  explorer: string;
  main: string; // ConsensusMain
  data: string; // ConsensusData
  staking: string;
  slashing: string | null;
  sdkChain: typeof testnetBradbury;
}
export interface StudioNetwork {
  key: 'studionet';
  kind: 'studio';
  name: string;
  chainId: 61999;
  rpcUrl: string;
  explorer: string;
  sdkChain: typeof studionet;
}
export type Network = ChainNetwork | StudioNetwork;

const env = (k: string): string | undefined => {
  const v = process.env[k];
  return v && v.trim() ? v.trim() : undefined;
};

/** Builds the network table. RPC URLs can be overridden per network or for chain 4221 as a whole. */
export function buildNetworks(overrides: Partial<Record<NetworkKey, string>> = {}): Record<NetworkKey, Network> {
  const chainRpc = env('GENLAYER_CHAIN_RPC') || DEFAULT_RPC;
  const b = STAKING_DEPLOYMENTS.bradbury; const c = STAKING_DEPLOYMENTS.clarke;
  return {
    bradbury: {
      key: 'bradbury', kind: 'chain', name: 'Testnet Bradbury', chainId: 4221,
      rpcUrl: overrides.bradbury || env('GENLAYER_BRADBURY_RPC') || chainRpc,
      explorer: testnetBradbury.blockExplorers?.default?.url || 'https://scan.testnet-chain.genlayer.com',
      main: b.main, data: DATA_DEPLOYMENTS.bradbury.data, staking: b.staking, slashing: b.slashing, sdkChain: testnetBradbury,
    },
    clarke: {
      key: 'clarke', kind: 'chain', name: 'Testnet Clarke', chainId: 4221,
      rpcUrl: overrides.clarke || env('GENLAYER_CLARKE_RPC') || chainRpc,
      explorer: testnetClarke.blockExplorers?.default?.url || 'https://scan.testnet-chain.genlayer.com',
      main: c.main, data: DATA_DEPLOYMENTS.clarke.data, staking: c.staking, slashing: c.slashing, sdkChain: testnetClarke as typeof testnetBradbury,
    },
    studionet: {
      key: 'studionet', kind: 'studio', name: 'Studionet', chainId: 61999,
      rpcUrl: overrides.studionet || env('GENLAYER_STUDIONET_RPC') || studionet.rpcUrls.default.http[0],
      explorer: 'https://explorer-studio.genlayer.com', sdkChain: studionet,
    },
  };
}

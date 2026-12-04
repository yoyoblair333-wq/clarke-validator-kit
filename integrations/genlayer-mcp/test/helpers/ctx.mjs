import * as T from '../../dist/src/tools.js';
import { chainNode, studioNode, fixtureFetch, loadJson } from './mock-node.mjs';

export const CHAIN_URL = 'http://chain.fixture/rpc';
export const STUDIO_URL = 'http://studio.fixture/api';
export const NOW = Date.parse('2026-12-04T03:00:00Z');
export const chainFx = loadJson('chain-4221.json');
export const studioRec = loadJson('studionet.json');

/** A tool context whose RPCs are answered by the fixtures (no network). */
export function fixtureCtx({ maxRange, paceMs = 0, rateLimit } = {}) {
  const chain = chainNode(chainFx, { maxRange }); const studio = studioNode(studioRec);
  const fetch = fixtureFetch({ [CHAIN_URL]: chain, [STUDIO_URL]: studio }, { rateLimit });
  const ctx = T.createContext({ fetch, paceMs, backoffMs: 5, rpcUrls: { bradbury: CHAIN_URL, clarke: CHAIN_URL, studionet: STUDIO_URL }, now: () => NOW });
  return { ctx, chain, studio, fetch };
}
export { T };

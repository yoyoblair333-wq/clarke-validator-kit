// The Studionet calls that are recorded live (scripts/record-studionet.mjs) and replayed by the unit tests.
// Addresses and ids are the glfx FxOracle example deployed on Studionet on 2026-12-04 (integrations/glfx/docs/live/run.json).
export const STUDIO = {
  contract: '0xBC290ccae1e78107E8FDC10F07E241145056A82d',
  sender: '0x914B9306cE952da3bAEf170728232ecB5F0FcE71',
  callTx: '0xd334f8eee89b94211a68c42c2c69d8627da3675aa5e4a42896309e721a4dfdb4',
  deployTx: '0x682767b7ae4379c563e7ea5e4d753fa5db07fc0ce8e80845ab5a7ea047444e45',
  missingTx: '0x00000000000000000000000000000000000000000000000000000000000000ab',
  leader: '0x6fe9DE3d0adc76D6416A13CD8107aaE49A3CF98F',
};
export const STUDIO_CASES = [
  { name: 'status', fn: 'networkStatus', args: { network: 'studionet' } },
  { name: 'validators', fn: 'listValidators', args: { network: 'studionet', limit: 100 } },
  { name: 'validator', fn: 'getValidator', args: { network: 'studionet', address: STUDIO.leader, sample_address: STUDIO.contract } },
  { name: 'callTx', fn: 'getTransaction', args: { network: 'studionet', tx_id: STUDIO.callTx } },
  { name: 'deployTx', fn: 'getTransaction', args: { network: 'studionet', tx_id: STUDIO.deployTx } },
  { name: 'missingTx', fn: 'getTransaction', args: { network: 'studionet', tx_id: STUDIO.missingTx } },
  { name: 'contract', fn: 'getContract', args: { network: 'studionet', address: STUDIO.contract, max_source_chars: 400 } },
  { name: 'activity', fn: 'recentConsensus', args: { network: 'studionet', address: STUDIO.contract } },
  { name: 'fees', fn: 'estimateFees', args: { network: 'studionet' } },
  { name: 'feesWrite', fn: 'estimateFees', args: { network: 'studionet', write_call: { address: STUDIO.contract, function_name: 'record_rate', args: ['USD', 'JPY', '2026-11-27', 0] } } },
];

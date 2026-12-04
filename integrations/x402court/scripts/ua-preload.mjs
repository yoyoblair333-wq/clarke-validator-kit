// Loaded with `node --import` in front of verdict-relay's unchanged CLI: adds a descriptive
// User-Agent to every fetch (genlayer-js and viem use fetch) and spaces requests at least 2.5 s
// apart, so the relayers stay well under studionet's shared rate limit.
const real = globalThis.fetch;
let last = 0;
globalThis.fetch = async (input, init = {}) => {
  const wait = last + 2500 - Date.now();
  if (wait > 0) await new Promise((r) => setTimeout(r, wait));
  last = Date.now();
  const headers = new Headers(init.headers || (input instanceof Request ? input.headers : undefined));
  headers.set('User-Agent', 'x402court-relayer/0.1 (clarke-validator-kit; verdict-relay CLI)');
  return real(input, { ...init, headers });
};

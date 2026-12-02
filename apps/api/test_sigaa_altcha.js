const assert = require('assert');
const test = require('node:test');
const { createAltchaFormPayload, solveAltchaChallenge } = require('./sigaa_altcha');

test('resolve desafio ALTCHA real do SIGAA-UFPB (rede)', async () => {
  const res = await fetch('https://sigaa.ufpb.br/sigaa/logon.jsf', { redirect: 'manual' });
  const cookies = typeof res.headers.getSetCookie === 'function' ? res.headers.getSetCookie() : [];
  const cookieHeader = cookies.map((c) => c.split(';')[0]).join('; ');
  const challengeRes = await fetch('https://sigaa.ufpb.br/sigaa/gerarDesafioCaptcha', {
    headers: cookieHeader ? { cookie: cookieHeader } : {},
  });
  assert.equal(challengeRes.status, 200);
  const challenge = await challengeRes.json();
  const solution = await solveAltchaChallenge(challenge, { timeoutMs: 120000 });
  assert.ok(solution.counter >= 0);
  assert.ok(solution.derivedKey.startsWith(challenge.parameters.keyPrefix.toLowerCase()));
  const payload = createAltchaFormPayload(challenge, solution);
  const decoded = JSON.parse(Buffer.from(payload, 'base64').toString('utf8'));
  assert.equal(decoded.solution.counter, solution.counter);
});
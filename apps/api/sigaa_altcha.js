/**
 * Resolvedor ALTCHA usado pelo SIGAA-UFPB (PBKDF2/SHA-256, proof-of-work).
 * Implementacao propria com crypto do Node — sem pacote npm "altcha".
 */
const crypto = require('crypto');

function loginPageRequiresAltcha(html) {
  return /altcha-widget|gerarDesafioCaptcha/i.test(html || '');
}

function hexToBuffer(hex) {
  return Buffer.from(hex, 'hex');
}

function bufferToHex(buf) {
  return Buffer.from(buf).toString('hex');
}

function bufferStartsWith(buf, prefixBuf) {
  if (buf.length < prefixBuf.length) return false;
  for (let i = 0; i < prefixBuf.length; i += 1) {
    if (buf[i] !== prefixBuf[i]) return false;
  }
  return true;
}

function pbkdf2DigestName(algorithm) {
  return algorithm.replace('PBKDF2/', '').toLowerCase().replace('-', '');
}

function buildPasswordBuffer(nonceHex, counter) {
  const nonce = hexToBuffer(nonceHex);
  const buf = Buffer.alloc(nonce.length + 4);
  nonce.copy(buf, 0);
  buf.writeUInt32BE(counter >>> 0, nonce.length);
  return buf;
}

function deriveKeyPbkdf2(parameters, saltBuf, passwordBuf) {
  const keyLength = parameters.keyLength || 32;
  const digest = pbkdf2DigestName(parameters.algorithm);
  return crypto.pbkdf2Sync(passwordBuf, saltBuf, parameters.cost, keyLength, digest);
}

function isAltchaChallengeV1(challenge) {
  return challenge && challenge._version === 1;
}

function createAltchaFormPayload(challenge, solution) {
  let body;
  if (isAltchaChallengeV1(challenge)) {
    body = {
      algorithm: challenge.parameters.algorithm,
      challenge: challenge.parameters.keyPrefix,
      number: solution.counter,
      salt: challenge._originalSalt || challenge.parameters.nonce,
      signature: challenge.signature,
      took: solution.time || 0,
    };
  } else {
    // Formato atual do widget ALTCHA (SIGAA-UFPB): challenge + solution aninhados.
    body = {
      challenge: {
        parameters: challenge.parameters,
        signature: challenge.signature,
      },
      solution: {
        counter: solution.counter,
        derivedKey: solution.derivedKey,
        time: solution.time || 0,
      },
    };
  }
  return Buffer.from(JSON.stringify(body)).toString('base64');
}

async function solveAltchaChallenge(challenge, options = {}) {
  const timeoutMs = options.timeoutMs ?? 120000;
  const { nonce, keyPrefix, salt, algorithm } = challenge.parameters;
  if (!algorithm || !String(algorithm).startsWith('PBKDF2/')) {
    throw new Error(`SIGAA: algoritmo ALTCHA nao suportado: ${algorithm || 'desconhecido'}`);
  }
  const saltBuf = hexToBuffer(salt);
  const keyPrefixHex = keyPrefix.toLowerCase();
  const keyPrefixBuf = keyPrefix.length % 2 === 0 ? hexToBuffer(keyPrefix) : null;
  const start = Date.now();
  let counter = 0;
  while (Date.now() - start < timeoutMs) {
    const passwordBuf = buildPasswordBuffer(nonce, counter);
    const derivedKey = deriveKeyPbkdf2(challenge.parameters, saltBuf, passwordBuf);
    const matches = keyPrefixBuf
      ? bufferStartsWith(derivedKey, keyPrefixBuf)
      : bufferToHex(derivedKey).startsWith(keyPrefixHex);
    if (matches) {
      return {
        counter,
        derivedKey: bufferToHex(derivedKey),
        time: Math.round((Date.now() - start) * 10) / 10,
      };
    }
    counter += 1;
    if (counter % 16 === 0) {
      await new Promise((resolve) => setImmediate(resolve));
    }
  }
  throw new Error('SIGAA: timeout ao resolver desafio ALTCHA.');
}

async function fetchAndSolveSigaaAltcha(http, log = console.log) {
  log('[sigaa_sync] ALTCHA: obtendo desafio em /sigaa/gerarDesafioCaptcha ...');
  const challengePage = await http.get('/sigaa/gerarDesafioCaptcha');
  const raw = (challengePage.bodyDecoded || challengePage.body || '').trim();
  let challenge;
  try {
    challenge = JSON.parse(raw);
  } catch (parseErr) {
    throw new Error(`SIGAA: resposta ALTCHA invalida (${parseErr?.message || parseErr}).`);
  }
  log('[sigaa_sync] ALTCHA: calculando solucao (proof-of-work local, aguarde)...');
  const solution = await solveAltchaChallenge(challenge);
  return {
    challenge,
    solution,
    payload: createAltchaFormPayload(challenge, solution),
  };
}

module.exports = {
  loginPageRequiresAltcha,
  isAltchaChallengeV1,
  createAltchaFormPayload,
  solveAltchaChallenge,
  fetchAndSolveSigaaAltcha,
  buildPasswordBuffer,
};
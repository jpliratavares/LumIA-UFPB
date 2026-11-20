/**
 * POST de logon com ALTCHA v2 e credencial falsa.
 * Sucesso = mensagem de senha invalida (ALTCHA aceito), nao "Verificacao de seguranca".
 */
import {
  createAltchaFormPayload,
  loginPageRequiresAltcha,
  solveAltchaChallenge,
} from '../sigaa_altcha.js';

function collectCookies(headers, jar) {
  const list = typeof headers.getSetCookie === 'function' ? headers.getSetCookie() : [];
  for (const raw of list) {
    const [pair] = raw.split(';');
    const eq = pair.indexOf('=');
    if (eq > 0) jar[pair.slice(0, eq)] = pair.slice(eq + 1);
  }
}

function cookieHeader(jar) {
  return Object.entries(jar)
    .map(([k, v]) => `${k}=${v}`)
    .join('; ');
}

const jar = {};
const logonRes = await fetch('https://sigaa.ufpb.br/sigaa/logon.jsf');
collectCookies(logonRes.headers, jar);
const logonHtml = await logonRes.text();
if (!loginPageRequiresAltcha(logonHtml)) {
  throw new Error('Pagina de logon sem ALTCHA');
}
const actionMatch = logonHtml.match(/<form[^>]*name=['"]form['"][^>]*action=['"]([^'"]+)['"]/i);
const action = new URL(actionMatch?.[1] || '/sigaa/logon.jsf', logonRes.url).href;
const postValues = { form: 'form' };
for (const match of logonHtml.matchAll(/<input[^>]*name=['"]([^'"]+)['"][^>]*>/gi)) {
  const tag = match[0];
  const name = match[1];
  const valueMatch = tag.match(/value=['"]([^'"]*)['"]/i);
  postValues[name] = valueMatch ? valueMatch[1] : '';
}

const chalRes = await fetch('https://sigaa.ufpb.br/sigaa/gerarDesafioCaptcha', {
  headers: { cookie: cookieHeader(jar) },
});
collectCookies(chalRes.headers, jar);
const challenge = await chalRes.json();
const solution = await solveAltchaChallenge(challenge);
postValues.altcha = createAltchaFormPayload(challenge, solution);
postValues['form:login'] = 'usuario.inexistente.teste';
postValues['form:senha'] = 'senha-invalida-teste';
postValues['form:entrar'] = 'Entrar';
postValues['form:width'] = '1920';
postValues['form:height'] = '1080';

const body = new URLSearchParams(postValues).toString();
const postRes = await fetch(action, {
  method: 'POST',
  headers: {
    cookie: cookieHeader(jar),
    'content-type': 'application/x-www-form-urlencoded',
  },
  body,
  redirect: 'manual',
});
const postHtml = await postRes.text();
const securityFail = /Verifica[cç][aã]o de seguran[cç]a n[aã]o confirmada/i.test(postHtml);
const credFail = /Usu[aá]rio e\/ou senha inv[aá]lidos/i.test(postHtml);
const stillLogon = /action="\/sigaa\/logon\.jsf"/i.test(postHtml);
console.log('status', postRes.status);
console.log('final_url', postRes.url);
console.log('security_rejected', securityFail);
console.log('credentials_rejected', credFail);
console.log('still_on_logon', stillLogon);
if (securityFail) process.exit(2);
if (credFail) {
  console.log('ALTCHA aceito pelo SIGAA (POST v2 OK)');
  process.exit(0);
}
if (!stillLogon) {
  console.log('ALTCHA aceito: resposta pos-login (redirect)');
  process.exit(0);
}
console.log('snippet', postHtml.replace(/\s+/g, ' ').slice(0, 400));
process.exit(3);
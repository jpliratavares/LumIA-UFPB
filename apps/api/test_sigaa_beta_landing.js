const assert = require('assert');
const test = require('node:test');
const { load } = require('cheerio');

const {
  chooseSigaaBond,
  getAccountFromLanding,
  getBetaPortalSubmitName,
  normalizeSigaaCourseTitle,
  parseSigaaCourseTitles,
} = require('./sigaa_sync');
const {
  createAltchaFormPayload,
  loginPageRequiresAltcha,
} = require('./sigaa_altcha');

test('detects ALTCHA widget on SIGAA logon page', () => {
  const html = '<altcha-widget challenge="/sigaa/gerarDesafioCaptcha" name="altcha"></altcha-widget>';
  assert.equal(loginPageRequiresAltcha(html), true);
});

test('builds base64 ALTCHA payload for login form', () => {
  const challenge = {
    parameters: {
      algorithm: 'PBKDF2/SHA-256',
      keyPrefix: '00',
      nonce: 'abc',
    },
    signature: 'sig',
  };
  const solution = { counter: 42, time: 10.5 };
  const payload = createAltchaFormPayload(challenge, solution);
  const decoded = JSON.parse(Buffer.from(payload, 'base64').toString('utf8'));
  assert.equal(decoded.solution.counter, 42);
  assert.equal(decoded.challenge.parameters.algorithm, 'PBKDF2/SHA-256');
  assert.equal(decoded.challenge.parameters.nonce, 'abc');
});

test('detects enabled SIGAA beta student portal action', () => {
  const html = `
    <form id="form" name="form" action="/sigaa/acesso/menu.jsf">
      <a id="form:portalDiscente" href="#" onclick="jsfcljs(document.getElementById('form'),{'form:portalDiscente':'form:portalDiscente'},'');return false">
        <div>Discente</div>
      </a>
    </form>
  `;

  assert.equal(getBetaPortalSubmitName(html, 'student'), 'form:portalDiscente');
});

test('detects enabled SIGAA beta teacher portal action', () => {
  const html = `
    <form id="form" name="form" action="/sigaa/acesso/menu.jsf">
      <a id="form:portalDocente" href="#" onclick="jsfcljs(document.getElementById('form'),{'form:portalDocente':'form:portalDocente'},'');return false">
        <div>Docente</div>
      </a>
    </form>
  `;

  assert.equal(getBetaPortalSubmitName(html, 'teacher'), 'form:portalDocente');
});

test('returns null when SIGAA beta student portal is disabled', () => {
  const html = `
    <form id="form" name="form" action="/sigaa/acesso/menu.jsf">
      <span id="form:portalDiscente" name="form:portalDiscente">
        <div>Discente</div>
      </span>
      <a id="form:portalDocente" href="#" onclick="jsfcljs(document.getElementById('form'),{'form:portalDocente':'form:portalDocente'},'');return false">
        <div>Docente</div>
      </a>
    </form>
  `;

  assert.equal(getBetaPortalSubmitName(html, 'student'), null);
});

test('opens student portal from SIGAA beta menu after unknown homepage format', async () => {
  const html = `
    <form id="form" name="form" action="/sigaa/acesso/menu.jsf">
      <input type="hidden" name="form" value="form" />
      <input type="hidden" name="javax.faces.ViewState" value="abc123" />
      <a id="form:portalDiscente" href="#" onclick="jsfcljs(document.getElementById('form'),{'form:portalDiscente':'form:portalDiscente'},'');return false">
        <div>Discente</div>
      </a>
    </form>
  `;
  const landingPage = {
    body: html,
    url: new URL('https://sigaa.ufpb.br/sigaa/acesso/menu.jsf'),
    $: load(html),
  };
  const portalPage = {
    body: '<html>portal</html>',
    url: new URL('https://sigaa.ufpb.br/sigaa/portais/discente/beta/discente.jsf'),
    $: load('<html>portal</html>'),
  };
  const account = { ok: true };
  const posts = [];
  const sigaa = {
    accountFactory: {
      calls: 0,
      async getAccount(page) {
        this.calls += 1;
        if (page === landingPage) throw new Error('SIGAA: Unknown homepage format.');
        assert.equal(page, portalPage);
        return account;
      },
    },
    http: {
      async post(url, postValues) {
        posts.push({ url, postValues });
        return { statusCode: 302 };
      },
      async followAllRedirect() {
        return portalPage;
      },
    },
  };

  const result = await getAccountFromLanding(sigaa, landingPage);

  assert.equal(result, account);
  assert.equal(sigaa.accountFactory.calls, 2);
  assert.deepEqual(posts, [
    {
      url: 'https://sigaa.ufpb.br/sigaa/acesso/menu.jsf',
      postValues: {
        form: 'form',
        'javax.faces.ViewState': 'abc123',
        'form:portalDiscente': 'form:portalDiscente',
      },
    },
  ]);
});

test('opens teacher portal from SIGAA beta menu when student portal is unavailable', async () => {
  const html = `
    <div class="detalhes-usuario-nome"><span>DORGIVAL PEREIRA</span></div>
    <form id="form" name="form" action="/sigaa/acesso/menu.jsf">
      <input type="hidden" name="form" value="form" />
      <span id="form:portalDiscente" name="form:portalDiscente"><div>Discente</div></span>
      <a id="form:portalDocente" href="#" onclick="jsfcljs(document.getElementById('form'),{'form:portalDocente':'form:portalDocente'},'');return false">
        <div>Docente</div>
      </a>
    </form>
  `;
  const landingPage = {
    body: html,
    url: new URL('https://sigaa.ufpb.br/sigaa/acesso/menu.jsf'),
    $: load(html),
  };
  const posts = [];
  const sigaa = {
    accountFactory: {
      async getAccount() {
        throw new Error('SIGAA: Unknown homepage format.');
      },
    },
    http: {
      async post(url, postValues) {
        posts.push({ url, postValues });
        return { statusCode: 302 };
      },
      async followAllRedirect() {
        const teacherPortalHtml = `
          <table class="table table-hover minhas-turmas">
            <tr><td><a href="#" onclick="jsfcljs(document.getElementById('form'),{'form:turma':'form:turma','idTurma':'123'},'');return false">COMPILADORES</a></td></tr>
            <tr><td><a href="#" onclick="jsfcljs(document.getElementById('form'),{'form:turma2':'form:turma2','idTurma':'456'},'');return false">SISTEMAS OPERACIONAIS</a></td></tr>
          </table>
        `;
        return {
          body: teacherPortalHtml,
          url: new URL('https://sigaa.ufpb.br/sigaa/portais/docente/docente.jsf'),
          $: load(teacherPortalHtml),
        };
      },
    },
  };

  const account = await getAccountFromLanding(sigaa, landingPage);
  const bonds = await account.getActiveBonds();

  assert.equal(bonds[0].type, 'teacher');
  assert.deepEqual(await bonds[0].getCourses(), [
    { title: 'COMPILADORES' },
    { title: 'SISTEMAS OPERACIONAIS' },
  ]);
  assert.equal(await account.getName(), 'DORGIVAL PEREIRA');
  assert.deepEqual(posts, [
    {
      url: 'https://sigaa.ufpb.br/sigaa/acesso/menu.jsf',
      postValues: {
        form: 'form',
        'form:portalDocente': 'form:portalDocente',
      },
    },
  ]);
});

test('parses SIGAA course titles from minhas-turmas table', () => {
  const html = `
    <table class="minhas-turmas">
      <tr><td><a onclick="jsfcljs(document.getElementById('form'),{'idTurma':'1'},'')">  CALCULO I  </a></td></tr>
      <tr><td><a onclick="jsfcljs(document.getElementById('form'),{'idTurma':'2'},'')">METODOLOGIA CIENTIFICA</a></td></tr>
      <tr><td><a onclick="jsfcljs(document.getElementById('form'),{'outro':'x'},'')">Ignorar</a></td></tr>
    </table>
  `;

  assert.deepEqual(parseSigaaCourseTitles(load(html)), ['CALCULO I', 'METODOLOGIA CIENTIFICA']);
});

test('removes academic period from SIGAA course title', () => {
  assert.equal(normalizeSigaaCourseTitle('BANCO DE DADOS - 2025.1'), 'BANCO DE DADOS');
  assert.equal(normalizeSigaaCourseTitle('2025.1 - COMPILADORES'), 'COMPILADORES');
  assert.equal(normalizeSigaaCourseTitle('ENGENHARIA DE SOFTWARE (2025.1)'), 'ENGENHARIA DE SOFTWARE');
});

test('parses SIGAA course titles from any idTurma link', () => {
  const html = `
    <div id="turmasDocente">
      <a onclick="jsfcljs(document.getElementById('form'),{'idTurma':'9'},'')">BANCO DE DADOS</a>
      <a onclick="jsfcljs(document.getElementById('form'),{'idTurma':'10'},'')">ENGENHARIA DE SOFTWARE</a>
    </div>
  `;

  assert.deepEqual(parseSigaaCourseTitles(load(html)), ['BANCO DE DADOS', 'ENGENHARIA DE SOFTWARE']);
});

test('accepts teacher bond in login mode when student bond is unavailable', async () => {
  const account = {
    async getActiveBonds() {
      return [{ type: 'teacher' }];
    },
  };

  const selected = await chooseSigaaBond(account, 'login');

  assert.equal(selected.type, 'teacher');
  assert.deepEqual(selected.courses, []);
});

test('rejects teacher bond in sync mode until teacher material sync exists', async () => {
  const account = {
    async getActiveBonds() {
      return [{ type: 'teacher' }];
    },
  };

  await assert.rejects(
    () => chooseSigaaBond(account, 'sync'),
    /Sincronizacao de materiais para docente ainda nao esta implementada/
  );
});

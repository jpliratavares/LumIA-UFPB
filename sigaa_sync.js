const { Blob } = require('buffer');
if (!global.File) {
  global.File = class File extends Blob {
    constructor(parts, name, options = {}) {
      super(parts, options);
      this.name = name;
      this.lastModified = typeof options.lastModified === 'number' ? options.lastModified : Date.now();
      this.webkitRelativePath = '';
    }
  };
}

const { Sigaa } = require('sigaa-api');
const { SigaaLoginUFPB } = require('sigaa-api/dist/session/login/sigaa-login-ufpb');
const { SigaaCookiesController } = require('sigaa-api/dist/session/sigaa-cookies-controller');
const path = require('path');
const fs = require('fs');

function parseArgs() {
  const args = process.argv.slice(2);
  const parsed = {};
  for (const arg of args) {
    const [k, v] = arg.split('=');
    if (k && v !== undefined) parsed[k.replace(/^--/, '')] = v;
  }
  return parsed;
}

function sanitize(name) {
  const cleaned = (name || '').replace(/[^a-zA-Z0-9\-_]+/g, '_').replace(/^_+|_+$/g, '');
  return cleaned || 'sem_nome';
}

function loadCookies(cookiesPath) {
  try {
    const raw = fs.readFileSync(cookiesPath, 'utf8');
    return JSON.parse(raw);
  } catch (_) {
    return null;
  }
}

function saveCookies(cookiesPath, cookies) {
  try {
    fs.mkdirSync(path.dirname(cookiesPath), { recursive: true });
    fs.writeFileSync(cookiesPath, JSON.stringify(cookies, null, 2), 'utf8');
  } catch (err) {
    console.error('[sigaa_sync] falha ao salvar cookies', err.message || err);
  }
}

async function main() {
  const args = parseArgs();
  const userId = args['user-id'];
  const username = args.username;
  const password = args.password;
  const url = args.url || 'https://sigaa.ufpb.br';
  const institution = (args.institution || 'UFPB').toUpperCase();
  const dataDir = args['data-dir'] || 'data';

  console.log('[sigaa_sync args]', args);
  console.log('[sigaa_sync resolved]', { userId, username, url, institution, dataDir });

  if (!userId || !username || !password || !url) {
    throw new Error('Parametros obrigatorios: --user-id --username --password --url');
  }

  const cookiesPath = path.join(dataDir, userId, 'cookies.json');
  const cookiesController = new SigaaCookiesController();
  const loadedCookies = loadCookies(cookiesPath);
  if (loadedCookies) {
    // mantém apenas cookies do domínio UFPB para evitar redirecionar para outros hosts
    cookiesController.cookies = loadedCookies.filter((c) => (c.domain || '').includes('ufpb'));
    console.log('[sigaa_sync] cookies carregados', cookiesPath);
  }

  const sigaa = new Sigaa({ url, institution, cookiesController });
  if (institution === 'UFPB') {
    sigaa.loginInstance = new SigaaLoginUFPB(sigaa.http, sigaa.session);
  }
  try {
    const base = new URL(url);
    sigaa.httpSession.url = base.href;
    // garante que getURL sempre use o host da UFPB
    sigaa.httpSession.getURL = (p) => new URL(p, base.href);
  } catch (_) {}
  console.log('[sigaa_sync loginInstance]', sigaa.loginInstance?.constructor?.name);
  try {
    console.log('[sigaa_sync base URL]', sigaa.httpSession?.url?.toString());
  } catch (e) {
    console.log('[sigaa_sync base URL] erro ao ler', e?.message || e);
  }

  let account;
  let landingPage;
  try {
    console.log('[sigaa_sync] iniciando login', { url, institution, username });
    landingPage = await sigaa.loginInstance.login(username, password);
    console.log('[sigaa_sync] login ok', { status: landingPage.statusCode, url: landingPage.url?.href, bodyLen: landingPage.body?.length || 0 });
    const debugDir = path.join(dataDir, userId, '_debug');
    fs.mkdirSync(debugDir, { recursive: true });
    fs.writeFileSync(path.join(debugDir, 'landing.html'), landingPage.body, 'utf8');
    account = await sigaa.accountFactory.getAccount(landingPage);
    saveCookies(cookiesPath, cookiesController.cookies);
  } catch (err) {
    console.error('[sigaa_sync login error]', err?.stack || err);
    if (landingPage?.body) {
      const debugDir = path.join(dataDir, userId, '_debug');
      fs.mkdirSync(debugDir, { recursive: true });
      fs.writeFileSync(path.join(debugDir, 'landing.html'), landingPage.body, 'utf8');
      console.error('[sigaa_sync login error] landing.html salvo em', path.join(debugDir, 'landing.html'));
    }
    if (!landingPage?.body && err?.page?.body) {
      const debugDir = path.join(dataDir, userId, '_debug');
      fs.mkdirSync(debugDir, { recursive: true });
      fs.writeFileSync(path.join(debugDir, 'landing.html'), err.page.body, 'utf8');
      console.error('[sigaa_sync login error] landing.html salvo em', path.join(debugDir, 'landing.html'));
    }
    if (err?.page) {
      console.error('[sigaa_sync login error] page meta', { status: err.page.statusCode, url: err.page.url?.href, bodyLen: err.page.body?.length || 0 });
    }
    if (err?.page?.bodyDecoded) {
      console.error('[sigaa_sync login error body snippet]', err.page.bodyDecoded.slice(0, 800));
    }
    throw err;
  }

  const bond = (await account.getActiveBonds()).find((b) => b.type === 'student');
  if (!bond) throw new Error('Nenhum vinculo de aluno encontrado');

  const courses = await bond.getCourses(false);
  for (const course of courses) {
    const courseName = sanitize(course.title);
    const courseDir = path.join(dataDir, userId, courseName);
    fs.mkdirSync(courseDir, { recursive: true });

    try {
      const files = await course.getFiles();
      for (const file of files) {
        const fname = sanitize(file.name || file.title || `${file.id}.bin`);
        const dest = path.join(courseDir, fname);
        await file.download(dest);
      }
    } catch (err) {
      console.error(`Erro ao baixar arquivos de ${course.title}:`, err.message);
    }

    try {
      const news = await course.getNews();
      news.forEach((n, idx) => {
        const fname = path.join(courseDir, `news-${idx + 1}.txt`);
        const content = `${n.title || ''}\n${n.date ? n.date.toString() : ''}\n\n${n.body || ''}`;
        fs.writeFileSync(fname, content, 'utf8');
      });
    } catch (err) {
      console.error(`Erro ao salvar noticias de ${course.title}:`, err.message);
    }
  }
  sigaa.close();
  console.log('sync ok');
}

main().catch((err) => {
  console.error('sigaa sync failed', err.stack || err.message || err);
  process.exit(1);
});

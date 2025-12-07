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

  // Configure HTTP client to handle redirects better
  sigaa.httpSession.maxRedirects = 10; // Increase max redirects
  sigaa.httpSession.followRedirects = true; // Ensure redirects are followed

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

  // Tentar obter o nome do usuário
  let userName = args.username || 'Usuário'; // Usar username como padrão
  try {
    console.log('[sigaa_sync] Debug bond properties:', Object.keys(bond));
    console.log('[sigaa_sync] Debug account properties:', Object.keys(account));
    console.log('[sigaa_sync] Debug bond object:', bond);
    console.log('[sigaa_sync] Debug account object:', account);
    
    // Tentar propriedades mais específicas primeiro
    if (bond.fullName && bond.fullName.trim()) {
      userName = bond.fullName.trim();
    } else if (bond.name && bond.name.trim()) {
      userName = bond.name.trim();
    } else if (bond.username && bond.username.trim()) {
      userName = bond.username.trim();
    } else if (account.fullName && account.fullName.trim()) {
      userName = account.fullName.trim();
    } else if (account.name && account.name.trim()) {
      userName = account.name.trim();
    } else if (account.username && account.username.trim()) {
      userName = account.username.trim();
    } else {
      // Manter o username passado como parâmetro
      console.log(`[sigaa_sync] Usando username do parâmetro: ${userName}`);
    }
    console.log(`[sigaa_sync] Nome do usuário final: ${userName}`);
  } catch (err) {
    console.log(`[sigaa_sync] Erro ao obter nome do usuário: ${err.message}`);
    // Manter o username como fallback
  }

  const courses = await bond.getCourses(false);
  console.log(`[sigaa_sync] Encontradas ${courses.length} matérias`);
  for (const course of courses) {
    console.log(`[sigaa_sync] Course object keys:`, Object.keys(course));
    console.log(`[sigaa_sync] Course id:`, course.id);
    console.log(`[sigaa_sync] Course title:`, course.title);
    console.log(`[sigaa_sync] Course form keys:`, Object.keys(course.form));
    console.log(`[sigaa_sync] Course form action:`, course.form.action?.href);
    console.log(`[sigaa_sync] Course form postValues:`, course.form.postValues);
    
    const courseName = sanitize(course.title);
    const courseDir = path.join(dataDir, userId, courseName);
    fs.mkdirSync(courseDir, { recursive: true });
    console.log(`[sigaa_sync] Processando matéria: ${course.title} -> ${courseName}`);

    // Por enquanto, vamos apenas criar um arquivo placeholder
    // indicando que a matéria foi encontrada
    const placeholderFile = path.join(courseDir, '_materia_encontrada.txt');
    const placeholderContent = `Matéria: ${course.title}\nID: ${course.id || 'N/A'}\nData da sincronização: ${new Date().toISOString()}\n\nEsta matéria foi encontrada no SIGAA mas os arquivos não puderam ser baixados devido a mudanças na interface do sistema.`;
    fs.writeFileSync(placeholderFile, placeholderContent, 'utf8');
    console.log(`[sigaa_sync] Placeholder criado para ${course.title}`);

    try {
      console.log(`[sigaa_sync] Tentando obter arquivos de ${course.title}...`);
      
      // DEBUG: Salvar página do curso antes de tentar acessar submenus
      try {
        const coursePage = await course.requestCoursePage();
        if (coursePage?.body) {
          const debugFile = path.join(courseDir, '_debug_course_before_submenu.html');
          fs.writeFileSync(debugFile, coursePage.body, 'utf8');
          console.log(`[sigaa_sync] Página da matéria salva antes do submenu em: ${debugFile}`);
        }
      } catch (debugErr) {
        console.error(`[sigaa_sync] Erro ao salvar debug da matéria antes do submenu:`, debugErr.message);
      }
      
      let files = [];
      let apiSuccess = false;

      try {
        files = await course.getFiles();
        console.log(`[sigaa_sync] Encontrados ${files.length} arquivos em ${course.title} via API regular`);
        apiSuccess = true;

        for (const file of files) {
          const fname = sanitize(file.name || file.title || `${file.id}.bin`);
          const dest = path.join(courseDir, fname);
          console.log(`[sigaa_sync] Baixando arquivo: ${fname}`);
          await file.download(dest);
          console.log(`[sigaa_sync] Arquivo baixado: ${fname}`);
        }
      } catch (apiError) {
        console.error(`[sigaa_sync] API regular falhou para ${course.title}:`, apiError.message);
        console.log(`[sigaa_sync] Tentando browser automation como fallback...`);
      }

      // If no files found with regular API OR API failed, try browser automation as fallback
      console.log(`[sigaa_sync] apiSuccess: ${apiSuccess}, files.length: ${files.length}`);
      if (!apiSuccess || files.length === 0) {
        console.log(`[sigaa_sync] Usando browser automation para ${course.title}...`);

        // For now, just mark that browser automation would be used
        // The full browser automation will be handled by the separate script
        console.log(`[sigaa_sync] Browser automation fallback necessário para ${course.title}`);
        console.log(`[sigaa_sync] Execute: node sigaa_browser_sync.js --user-id=${userId} --username=${args.username} --password=${args.password}`);

        // Create a marker file indicating browser automation is needed
        const markerFile = path.join(courseDir, '_needs_browser_automation.txt');
        const markerContent = `Esta matéria requer browser automation para download de arquivos.\nExecute o comando acima para sincronizar.\n\nMatéria: ${course.title}\nID: ${course.id}\nData: ${new Date().toISOString()}`;
        fs.writeFileSync(markerFile, markerContent, 'utf8');
      }
    } catch (err) {
      console.error(`Erro ao baixar arquivos de ${course.title}:`, err.message);
      console.error(`[sigaa_sync] Detalhes do erro:`, err);
      // Tenta salvar informações de debug sobre a matéria
      try {
        const coursePage = await course.requestCoursePage();
        if (coursePage?.body) {
          const debugFile = path.join(courseDir, '_debug_course.html');
          fs.writeFileSync(debugFile, coursePage.body, 'utf8');
          console.log(`[sigaa_sync] Página da matéria salva em: ${debugFile}`);
        }
      } catch (debugErr) {
        console.error(`[sigaa_sync] Erro ao salvar debug da matéria:`, debugErr.message);
      }
    }

    // News fetching is currently disabled due to SIGAA interface changes
    // try {
    //   console.log(`[sigaa_sync] Tentando obter notícias de ${course.title}...`);
    //   const news = await course.getNews();
    //   console.log(`[sigaa_sync] Encontradas ${news.length} notícias em ${course.title}`);
    //   news.forEach((n, idx) => {
    //     const fname = path.join(courseDir, `news-${idx + 1}.txt`);
    //     const content = `${n.title || ''}\n${n.date ? n.date.toString() : ''}\n\n${n.body || ''}`;
    //     fs.writeFileSync(fname, content, 'utf8');
    //     console.log(`[sigaa_sync] Notícia salva: news-${idx + 1}.txt`);
    //   });
    // } catch (err) {
    //   console.error(`Erro ao salvar noticias de ${course.title}:`, err.message);
    //   console.error(`[sigaa_sync] Detalhes do erro:`, err);
    // }
  }
  sigaa.close();
  console.log('sync ok');
  console.log(`USER_NAME:${userName}`);
}

main().catch((err) => {
  console.error('sigaa sync failed', err.stack || err.message || err);
  process.exit(1);
});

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

const { SigaaLoginUFPB } = require('sigaa-api/dist/session/login/sigaa-login-ufpb');
const { SigaaCookiesController } = require('sigaa-api/dist/session/sigaa-cookies-controller');
const { SigaaParser } = require('sigaa-api/dist/helpers/sigaa-parser');
const { SigaaSession } = require('sigaa-api/dist/session/sigaa-session');
const { SigaaPageCacheFactory } = require('sigaa-api/dist/session/sigaa-page-cache-factory');
const { SigaaPageCacheWithBond } = require('sigaa-api/dist/session/sigaa-page-cache-with-bond');
const { SigaaRequestStack } = require('sigaa-api/dist/helpers/sigaa-request-stack');
const { SigaaHTTPSession } = require('sigaa-api/dist/session/sigaa-http-session');
const { SigaaBondController } = require('sigaa-api/dist/session/sigaa-bond-controller');
const { SigaaHTTPFactory } = require('sigaa-api/dist/session/sigaa-http-factory');
const { SigaaActivityFactory } = require('sigaa-api/dist/activity/sigaa-activity-factory');
const { SigaaCourseResourcesFactory } = require('sigaa-api/dist/courses/sigaa-course-resources-factory');
const { SigaaCourseResourceManagerFactory } = require('sigaa-api/dist/courses/sigaa-course-resources-manager-factory');
const { SigaaLessonParserFactory } = require('sigaa-api/dist/courses/sigaa-lesson-parser-factory');
const { SigaaCourseFactory } = require('sigaa-api/dist/courses/sigaa-course-student-factory');
const { SigaaBondFactory } = require('sigaa-api/dist/bonds/sigaa-bond-factory');
const { SigaaAccountFactory } = require('sigaa-api/dist/account/sigaa-account-factory');
// const puppeteer = require('puppeteer');
const path = require('path');
const fs = require('fs');
const {
  loginPageRequiresAltcha,
  createAltchaFormPayload,
  fetchAndSolveSigaaAltcha,
} = require('./sigaa_altcha');

function parseArgs() {
  const args = process.argv.slice(2);
  const parsed = {};
  for (const arg of args) {
    const [k, v] = arg.split('=');
    if (k && v !== undefined) parsed[k.replace(/^--/, '')] = v;
  }
  return parsed;
}

function cleanArg(value) {
  return (value || '')
    .replace(/[\u200B-\u200D\u2060\uFEFF]/g, '')
    .trim();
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

function getBetaPortalSubmitName(html, portalType) {
  const portalIdByType = {
    student: 'form:portalDiscente',
    teacher: 'form:portalDocente',
  };
  const portalId = portalIdByType[portalType];
  if (!html || !portalId) return null;

  const escapedId = portalId.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  const anchorPattern = new RegExp(`<a\\b[^>]*\\bid=["']${escapedId}["'][\\s\\S]*?<\\/a>`, 'i');
  const anchor = html.match(anchorPattern)?.[0];
  if (!anchor) return null;

  const onclick =
    anchor.match(/\bonclick="([^"]*)"/i)?.[1] ||
    anchor.match(/\bonclick='([^']*)'/i)?.[1] ||
    '';
  return onclick.includes(`'${portalId}'`) || onclick.includes(`"${portalId}"`) ? portalId : null;
}

function buildPostValuesFromForm(page, formSelector, submitName) {
  const form = page.$(formSelector);
  const postValues = {};
  form.find("input[name]:not([type='submit'])").each((_, input) => {
    const name = page.$(input).attr('name');
    if (name) postValues[name] = page.$(input).val() || '';
  });
  postValues[submitName] = submitName;
  return postValues;
}

async function openPortalFromBetaMenu(sigaa, landingPage, portalType) {
  const submitName = getBetaPortalSubmitName(landingPage.body || '', portalType);
  if (!submitName) {
    const label = portalType === 'teacher' ? 'Docente' : 'Discente';
    throw new Error(`SIGAA: portal ${label} nao esta habilitado para esta conta.`);
  }

  const form = landingPage.$('form#form, form[name="form"]').first();
  const action = form.attr('action');
  if (!action) throw new Error('SIGAA: formulario do menu beta sem action.');

  const postValues = buildPostValuesFromForm(landingPage, form, submitName);
  const portalPage = await sigaa.http.post(new URL(action, landingPage.url).href, postValues);
  return sigaa.http.followAllRedirect(portalPage);
}

function parseSigaaCourseTitles($) {
  const titles = [];
  const seen = new Set();
  $('a[onclick*="idTurma"]').each((_, link) => {
    const title = normalizeSigaaCourseTitle($(link).text());
    if (title && !seen.has(title)) {
      seen.add(title);
      titles.push(title);
    }
  });
  return titles;
}

function normalizeSigaaCourseTitle(title) {
  return (title || '')
    .replace(/\s*[-–—]\s*\d{4}\.\d\b/g, '')
    .replace(/\b\d{4}\.\d\s*[-–—]\s*/g, '')
    .replace(/\s*\(\s*\d{4}\.\d\s*\)\s*/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
}

function createTeacherAccountFromBetaMenu(landingPage, portalPage) {
  const name =
    landingPage.$('.detalhes-usuario-nome').text().replace(/\s+/g, ' ').trim() ||
    landingPage.$('.painel-usuario-identificacao').text().replace(/\s+/g, ' ').trim();
  const courseTitles = portalPage ? parseSigaaCourseTitles(portalPage.$) : [];

  return {
    async getActiveBonds() {
      return [{
        type: 'teacher',
        async getCourses() {
          return courseTitles.map((title) => ({ title }));
        },
      }];
    },
    async getInactiveBonds() {
      return [];
    },
    async getName() {
      return name;
    },
  };
}

async function getAccountFromLanding(sigaa, landingPage) {
  try {
    return await sigaa.accountFactory.getAccount(landingPage);
  } catch (err) {
    if (
      err?.message !== 'SIGAA: Unknown homepage format.' ||
      !landingPage?.url?.href?.includes('/sigaa/acesso/menu.jsf')
    ) {
      throw err;
    }

    const hasStudentPortal = !!getBetaPortalSubmitName(landingPage.body || '', 'student');
    if (hasStudentPortal) {
      console.log('[sigaa_sync] Página inicial beta detectada; tentando abrir Portal Discente...');
      const studentPortalPage = await openPortalFromBetaMenu(sigaa, landingPage, 'student');
      return sigaa.accountFactory.getAccount(studentPortalPage);
    }

    const hasTeacherPortal = !!getBetaPortalSubmitName(landingPage.body || '', 'teacher');
    if (hasTeacherPortal) {
      console.log('[sigaa_sync] Página inicial beta detectada; tentando abrir Portal Docente...');
      const teacherPortalPage = await openPortalFromBetaMenu(sigaa, landingPage, 'teacher');
      return createTeacherAccountFromBetaMenu(landingPage, teacherPortalPage);
    }

    throw err;
  }
}

async function chooseSigaaBond(account, mode) {
  const activeBonds = await account.getActiveBonds();
  const studentBond = activeBonds.find((b) => b.type === 'student');
  if (studentBond) return { type: 'student', bond: studentBond };

  const teacherBond = activeBonds.find((b) => b.type === 'teacher');
  if (teacherBond) {
    if (mode === 'login') return { type: 'teacher', bond: teacherBond, courses: [] };
    throw new Error('Sincronizacao de materiais para docente ainda nao esta implementada.');
  }

  throw new Error('Nenhum vinculo de aluno ou docente encontrado');
}

function stripHtmlToText(html, maxLen = 500) {
  const text = (html || '')
    .replace(/<script[\s\S]*?<\/script>/gi, ' ')
    .replace(/<style[\s\S]*?<\/style>/gi, ' ')
    .replace(/<[^>]+>/g, ' ')
    .replace(/\s+/g, ' ')
    .trim();
  return text.length > maxLen ? `${text.slice(0, maxLen)}…` : text;
}

function analyzeSigaaLoginFailurePage(page) {
  const body = page?.bodyDecoded || page?.body || '';
  const href = page?.url?.href || '';
  const checks = [
    {
      match: /Usuário e\/ou senha inválidos/i,
      message: 'Credenciais recusadas pelo SIGAA (mensagem na pagina).',
    },
    {
      match: /expirada|sess[aã]o.*expir/i,
      message: 'Sessao expirada ou redirect para pagina de expiracao.',
    },
    {
      match: /Verifica[cç][aã]o de seguran[cç]a n[aã]o confirmada|altcha-widget/i,
      message: 'ALTCHA (verificacao de seguranca) ausente ou invalido no POST de login.',
    },
    {
      match: /captcha|recaptcha/i,
      message: 'Possivel desafio de seguranca na pagina de login.',
    },
    {
      match: /manutenção|manutencao|indisponível|indisponivel/i,
      message: 'SIGAA pode estar em manutencao.',
    },
    {
      match: /ifsc\.edu\.br/i,
      message: 'Resposta aponta para host IFSC (redirect incorreto).',
    },
    {
      match: /action="\/sigaa\/logon\.jsf"/i,
      message: 'Permaneceu na pagina de logon apos o POST.',
    },
  ];
  const matchedHints = [];
  for (const check of checks) {
    if (check.match.test(body) || check.match.test(href)) {
      matchedHints.push(check.message);
    }
  }
  const titleMatch = body.match(/<title[^>]*>([^<]*)<\/title>/i);
  return {
    finalUrl: href,
    statusCode: page?.statusCode ?? null,
    title: titleMatch ? titleMatch[1].replace(/\s+/g, ' ').trim() : null,
    bodyLength: body.length,
    matchedHints,
    primaryReason:
      matchedHints[0] ||
      'Resposta inesperada apos POST de login (sem mensagem conhecida do SIGAA).',
    textSnippet: stripHtmlToText(body, 400),
    stillOnLoginForm: /action="\/sigaa\/logon\.jsf"/i.test(body),
  };
}

function installSigaaLoginSingleAttempt(loginInstance) {
  const originalLogin = loginInstance.login.bind(loginInstance);
  loginInstance.login = async function loginWithoutRetry(username, password) {
    return originalLogin(username, password, false);
  };
}

function installSigaaAltchaLogin(loginInstance, http) {
  const originalDesktopLogin = loginInstance.desktopLogin.bind(loginInstance);
  loginInstance.desktopLogin = async function desktopLoginWithAltcha(username, password) {
    loginInstance.form = undefined;
    const logonPage = await http.get('/sigaa/logon.jsf');
    const logonHtml = logonPage.bodyDecoded || logonPage.body || '';
    const { action, postValues } = loginInstance.parseLoginForm(logonPage);
    if (loginPageRequiresAltcha(logonHtml)) {
      console.log('[sigaa_sync] ALTCHA detectado; resolvendo desafio...');
      const altchaStarted = Date.now();
      const { payload, solution } = await fetchAndSolveSigaaAltcha(http, console.log);
      postValues.altcha = payload;
      console.log('[sigaa_sync] ALTCHA resolvido em', Date.now() - altchaStarted + 'ms', `(counter=${solution.counter})`);
    }
    postValues['form:login'] = username;
    postValues['form:senha'] = password;
    postValues['form:entrar'] = 'Entrar';
    postValues['form:width'] = String(1920);
    postValues['form:height'] = String(1080);
    const page = await http.post(action.href, postValues);
    return loginInstance.parseDesktopLoginResult(page);
  };
}

function installVerboseSigaaLogin(loginInstance, http) {
  const originalParse = loginInstance.parseDesktopLoginResult.bind(loginInstance);
  loginInstance.parseDesktopLoginResult = async function parseDesktopLoginResultVerbose(page) {
    try {
      return await originalParse(page);
    } catch (err) {
      let accountPage = err.page;
      if (!accountPage) {
        try {
          accountPage = await http.followAllRedirect(page);
        } catch (redirectErr) {
          accountPage = page;
          err.redirectFollowError = redirectErr?.message || String(redirectErr);
        }
      }
      if (accountPage) {
        const diagnostics = analyzeSigaaLoginFailurePage(accountPage);
        err.page = accountPage;
        err.sigaaDiagnostics = diagnostics;
        if (err.message === 'SIGAA: Invalid response after login attempt.') {
          err.message =
            `SIGAA: Invalid response after login attempt. ${diagnostics.primaryReason} ` +
            `(url=${diagnostics.finalUrl || 'n/a'}, status=${diagnostics.statusCode ?? 'n/a'}, ` +
            `title=${diagnostics.title || 'n/a'})`;
        } else if (err.message === 'SIGAA: Invalid credentials.') {
          err.message =
            `SIGAA: Invalid credentials. ${diagnostics.primaryReason} ` +
            `(url=${diagnostics.finalUrl || 'n/a'})`;
        }
      }
      throw err;
    }
  };
}

function createSigaaClient({ url, institution, cookiesController }) {
  const parser = new SigaaParser();
  const session = new SigaaSession(institution);
  const pageCacheFactory = new SigaaPageCacheFactory();
  const pageCache = new SigaaPageCacheWithBond(pageCacheFactory);
  const requestStackController = new SigaaRequestStack();
  const httpSession = new SigaaHTTPSession(url, cookiesController, pageCache, requestStackController);
  const bondController = new SigaaBondController();
  const httpFactory = new SigaaHTTPFactory(httpSession, pageCache, bondController);
  const http = httpFactory.createHttp();

  const activityFactory = new SigaaActivityFactory();
  const courseResourcesFactory = new SigaaCourseResourcesFactory(parser);
  const courseResourcesManagerFactory = new SigaaCourseResourceManagerFactory(courseResourcesFactory);
  const lessonParserFactory = new SigaaLessonParserFactory(parser);
  const courseFactory = new SigaaCourseFactory(
    http,
    parser,
    courseResourcesManagerFactory,
    lessonParserFactory
  );
  const bondFactory = new SigaaBondFactory(httpFactory, parser, courseFactory, activityFactory);
  const accountFactory = new SigaaAccountFactory(http, parser, session, bondFactory);
  const loginInstance = new SigaaLoginUFPB(http, session);
  installSigaaAltchaLogin(loginInstance, http);
  installSigaaLoginSingleAttempt(loginInstance);
  installVerboseSigaaLogin(loginInstance, http);

  return {
    loginInstance,
    http,
    httpSession,
    accountFactory,
    close: () => httpSession.close(),
  };
}

async function main() {
  const scriptStartTime = Date.now();
  console.log('[sigaa_sync] 🚀 Iniciando LumIA SIGAA Sync...');
  console.log('[sigaa_sync] 📅 Data/Hora:', new Date().toISOString());
  console.log('[sigaa_sync] ⚡ Script iniciado em', scriptStartTime);

  const args = parseArgs();
  const userId = cleanArg(args['user-id']);
  const username = cleanArg(args.username || process.env.SIGAA_USERNAME);
  const password = args.password || process.env.SIGAA_PASSWORD || '';
  const url = cleanArg(args.url) || 'https://sigaa.ufpb.br';
  const institution = cleanArg(args.institution || 'UFPB').toUpperCase();
  const dataDir = cleanArg(args['data-dir']) || 'data';
  const mode = cleanArg(args.mode) || 'sync';

  console.log('[sigaa_sync] ⚙️ Configurações carregadas:');
  console.log('[sigaa_sync]   - User ID:', userId);
  console.log('[sigaa_sync]   - Username:', username);
  console.log('[sigaa_sync]   - URL:', url);
  console.log('[sigaa_sync]   - Institution:', institution);
  console.log('[sigaa_sync]   - Data Dir:', dataDir);
  console.log('[sigaa_sync]   - Mode:', mode);

  if (!userId || !username || !password || !url) {
    throw new Error('Parametros obrigatorios: --user-id --username --url e SIGAA_PASSWORD no ambiente');
  }

  const cookiesPath = path.join(dataDir, userId, 'cookies.json');
  const cookiesController = new SigaaCookiesController();
  const loadedCookies = mode === 'login' ? null : loadCookies(cookiesPath);
  if (loadedCookies) {
    // mantém apenas cookies do domínio UFPB para evitar redirecionar para outros hosts
    cookiesController.cookies = loadedCookies.filter((c) => cleanArg(c.domain || '').includes('ufpb'));
    console.log('[sigaa_sync] cookies carregados', cookiesPath);
  } else if (mode === 'login') {
    console.log('[sigaa_sync] cookies ignorados no modo login');
  }

  const sigaa = createSigaaClient({ url, institution, cookiesController });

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
    console.log('[sigaa_sync] 🔐 Iniciando processo de login...');
    console.log('[sigaa_sync] 📋 Configurações:', {
      url,
      institution,
      username: username.substring(0, 3) + '***', // Oculta senha nos logs
      hasCookies: loadedCookies?.length > 0,
      cookiesCount: loadedCookies?.length || 0
    });

    console.log('[sigaa_sync] 🌐 Fazendo requisição de login para:', url);
    const loginStartTime = Date.now();

    landingPage = await sigaa.loginInstance.login(username, password);

    const loginDuration = Date.now() - loginStartTime;
    console.log('[sigaa_sync] ✅ Login concluído em', loginDuration + 'ms');
    console.log('[sigaa_sync] 📄 Resposta do login:', {
      status: landingPage.statusCode,
      url: landingPage.url?.href,
      bodyLength: landingPage.body?.length || 0,
      hasBody: !!landingPage.body
    });

    console.log('[sigaa_sync] 💾 Salvando página de debug...');
    const debugDir = path.join(dataDir, userId, '_debug');
    fs.mkdirSync(debugDir, { recursive: true });
    fs.writeFileSync(path.join(debugDir, 'landing.html'), landingPage.body, 'utf8');
    console.log('[sigaa_sync] ✅ Página de debug salva em:', path.join(debugDir, 'landing.html'));

    console.log('[sigaa_sync] 👤 Criando conta a partir da landing page...');
    const accountStartTime = Date.now();
    account = await getAccountFromLanding(sigaa, landingPage);
    const accountDuration = Date.now() - accountStartTime;
    console.log('[sigaa_sync] ✅ Conta criada em', accountDuration + 'ms');

    console.log('[sigaa_sync] 🍪 Salvando cookies...');
    saveCookies(cookiesPath, cookiesController.cookies);
    console.log('[sigaa_sync] ✅ Cookies salvos em:', cookiesPath);
  } catch (err) {
    console.error('[sigaa_sync] ❌ ERRO NO LOGIN:', err?.message || err);
    console.error('[sigaa_sync] 📋 Detalhes do erro:', {
      name: err?.name,
      stack: err?.stack?.split('\n')[0],
      hasLandingPage: !!landingPage,
      hasErrorPage: !!err?.page,
      redirectFollowError: err?.redirectFollowError || null,
    });

    if (err?.sigaaDiagnostics) {
      console.error('[sigaa_sync] 🔍 Diagnostico do login:', JSON.stringify(err.sigaaDiagnostics));
    }

    if (landingPage?.body) {
      const debugDir = path.join(dataDir, userId, '_debug');
      fs.mkdirSync(debugDir, { recursive: true });
      fs.writeFileSync(path.join(debugDir, 'landing.html'), landingPage.body, 'utf8');
      console.error('[sigaa_sync] 💾 Página de debug salva (landing) em:', path.join(debugDir, 'landing.html'));
    }

    const errorPage = err?.page;
    const errorBody = errorPage?.body || errorPage?.bodyDecoded;
    if (!landingPage?.body && errorBody) {
      const debugDir = path.join(dataDir, userId, '_debug');
      fs.mkdirSync(debugDir, { recursive: true });
      const errorHtmlPath = path.join(debugDir, 'landing_error.html');
      fs.writeFileSync(errorHtmlPath, errorBody, 'utf8');
      console.error('[sigaa_sync] 💾 Pagina de debug salva (erro) em:', errorHtmlPath);
    }

    if (errorPage) {
      console.error('[sigaa_sync] 📄 Metadados da pagina de erro:', {
        status: errorPage.statusCode,
        url: errorPage.url?.href,
        bodyLength: errorBody?.length || 0,
        hasBody: !!errorBody,
        diagnostics: err?.sigaaDiagnostics || null,
      });
    }

    if (errorPage?.bodyDecoded || errorPage?.body) {
      const snippetSource = errorPage.bodyDecoded || errorPage.body;
      console.error('[sigaa_sync] 📄 Snippet do corpo da pagina de erro (primeiros 800 chars):');
      console.error(snippetSource.slice(0, 800));
    }

    if (err?.sigaaDiagnostics?.textSnippet) {
      console.error('[sigaa_sync] 📄 Trecho legivel da pagina:', err.sigaaDiagnostics.textSnippet);
    }

    throw err;
  }

  const selectedBond = await chooseSigaaBond(account, mode);
  if (selectedBond.type === 'teacher') {
    let userName = args.username || 'Usuário';
    try {
      const accountName = typeof account.getName === 'function' ? await account.getName() : '';
      if (accountName && accountName.trim()) userName = accountName.trim();
    } catch (err) {
      console.log(`[sigaa_sync] Erro ao obter nome do docente: ${err.message}`);
    }

    const courses = typeof selectedBond.bond.getCourses === 'function'
      ? await selectedBond.bond.getCourses()
      : [];
    const courseTitles = courses.map(c => normalizeSigaaCourseTitle(c.title)).filter(Boolean);

    console.log(`[sigaa_sync] 👨‍🏫 Vínculo docente encontrado. ${courseTitles.length} turmas encontradas.`);
    console.log(`USER_NAME:${userName}`);
    console.log('USER_ROLE:teacher');
    console.log(`COURSES:${courseTitles.join(',')}`);
    process.exit(0);
  }

  const bond = selectedBond.bond;

  console.log('[sigaa_sync] 🎓 Vínculo de estudante encontrado:', {
    type: bond.type,
    hasFullName: !!bond.fullName,
    hasName: !!bond.name,
    hasUsername: !!bond.username
  });

  // Tentar obter o nome do usuário
  let userName = args.username || 'Usuário'; // Usar username como padrão
  try {
    console.log('[sigaa_sync] 👤 Tentando obter nome do usuário...');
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

  console.log('[sigaa_sync] 📚 Obtendo matérias do vínculo...');
  const coursesStartTime = Date.now();
  const courses = await bond.getCourses(false);
  const coursesDuration = Date.now() - coursesStartTime;
  console.log(`[sigaa_sync] ✅ ${courses.length} matérias encontradas em ${coursesDuration}ms`);

  if (mode === 'login') {
    const courseTitles = courses.map(c => normalizeSigaaCourseTitle(c.title)).filter(Boolean);
    console.log(`USER_NAME:${userName}`);
    console.log('USER_ROLE:student');
    console.log(`COURSES:${courseTitles.join(',')}`);
    process.exit(0);
  }

  for (const course of courses) {
    const courseStartTime = Date.now();
    console.log(`[sigaa_sync] 🚀 Iniciando processamento da matéria: ${course.title}`);
    console.log(`[sigaa_sync] 📖 Matéria: ${course.title} (ID: ${course.id})`);
    console.log(`[sigaa_sync] 🔍 Course object keys:`, Object.keys(course));
    console.log(`[sigaa_sync] 📋 Course form keys:`, Object.keys(course.form));
    console.log(`[sigaa_sync] 🔗 Course form action:`, course.form.action?.href);
    console.log(`[sigaa_sync] Course form postValues:`, course.form.postValues);
    
    const courseName = normalizeSigaaCourseTitle(course.title).normalize("NFC").replace(/[^\p{L}\p{M}\p{N}_.-]+/gu, "_").replace(/\.{2,}/g, "_").replace(/^_+|_+$/g, "") || "sem_nome";
    const courseDir = path.join(dataDir, userId, courseName);
    console.log(`[sigaa_sync] 📁 Criando diretório: ${courseDir}`);
    fs.mkdirSync(courseDir, { recursive: true });
    console.log(`[sigaa_sync] ✅ Diretório criado: ${courseName}`);

    // Por enquanto, vamos apenas criar um arquivo placeholder
    // indicando que a matéria foi encontrada
    const placeholderFile = path.join(courseDir, '_materia_encontrada.txt');
    const placeholderContent = `Matéria: ${course.title}\nID: ${course.id || 'N/A'}\nData da sincronização: ${new Date().toISOString()}\n\nEsta matéria foi encontrada no SIGAA mas os arquivos não puderam ser baixados devido a mudanças na interface do sistema.`;
    fs.writeFileSync(placeholderFile, placeholderContent, 'utf8');
    console.log(`[sigaa_sync] ✅ Placeholder criado para ${course.title}`);

    try {
      console.log(`[sigaa_sync] 📂 Tentando obter arquivos de ${course.title}...`);
      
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
        // Continue anyway - this is just debug info
      }
      
      let files = [];
      let apiSuccess = false;

      // Try to get course page info first, regardless of file access
      let coursePageInfo = null;
      try {
        coursePageInfo = await course.requestCoursePage();
        console.log(`[sigaa_sync] Course page status: ${coursePageInfo?.statusCode}, URL: ${coursePageInfo?.url?.href}`);
      } catch (pageErr) {
        console.error(`[sigaa_sync] Não foi possível acessar página da matéria ${course.title}:`, pageErr.message);
        // Continue anyway - we'll still try to get files
      }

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
        console.log(`[sigaa_sync] Browser automation fallback desabilitado; mantendo debug da falha para análise.`);

        // Save debug info about the failed course page
        if (coursePageInfo?.body) {
          const debugFile = path.join(courseDir, '_debug_course_failed.html');
          fs.writeFileSync(debugFile, coursePageInfo.body, 'utf8');
          console.log(`[sigaa_sync] Página da matéria com erro salva em: ${debugFile}`);
        }

        // Fallback: Use browser automation to scrape files
        /*
        let browser;
        try {
          console.log(`[sigaa_sync] Iniciando browser automation para ${course.title}...`);
          const outputDir = path.join(dataDir, userId, 'output_puppet');
          fs.mkdirSync(outputDir, { recursive: true });
          console.log(`[sigaa_sync] Diretório output_puppet criado: ${outputDir}`);

          browser = await puppeteer.launch({
            headless: true,
            executablePath: process.platform === 'win32'
              ? 'C:\\Program Files\\Google\\Chrome\\Application\\chrome.exe'
              : process.platform === 'darwin'
              ? '/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
              : '/usr/bin/google-chrome-stable',
            args: ['--no-sandbox', '--disable-setuid-sandbox', '--disable-dev-shm-usage']
          });

          const page = await browser.newPage();
          console.log(`[sigaa_sync] Nova página criada`);
          await page.setCookie(...cookiesController.cookies.map(c => ({
            name: c.name,
            value: c.value,
            domain: c.domain,
            path: c.path || '/',
            httpOnly: c.httpOnly,
            secure: c.secure
          })));

          // Set longer timeout and user agent
          page.setDefaultTimeout(60000);
          await page.setUserAgent('Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36');

          // Navigate to main student portal page first
          const portalUrl = 'https://sigaa.ufpb.br/sigaa/portal/discente/';
          console.log(`[sigaa_sync] Navegando para portal principal: ${portalUrl}`);
          await page.goto(portalUrl, {
            waitUntil: 'networkidle2',
            timeout: 60000
          });
          console.log(`[sigaa_sync] Navegação para portal concluída`);

          // Wait for page to load
          await new Promise(resolve => setTimeout(resolve, 3000));
          console.log(`[sigaa_sync] Espera inicial concluída`);

          // Debug: Take screenshot and save HTML
          const portalScreenshot = path.join(outputDir, `portal_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.png`);
          const portalHtml = path.join(outputDir, `portal_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.html`);
          await page.screenshot({ path: portalScreenshot, fullPage: true });
          fs.writeFileSync(portalHtml, await page.content(), 'utf8');
          console.log(`[sigaa_sync] Screenshot e HTML do portal salvos: ${portalScreenshot}, ${portalHtml}`);

          // Check if we are logged in by looking for login form or user elements
          const loginFormExists = await page.$('input[name="user.login"], input[name="username"], form[action*="login"]');
          const isLoggedIn = await page.evaluate(() => {
            const bodyText = document.body.textContent || '';
            return !document.querySelector('input[name="user.login"]') && (bodyText.includes('Bem-vindo') || bodyText.includes('Sair') || bodyText.includes('Logout') || document.querySelector('a[href*="logout"], a[href*="sair"]') !== null);
          });

          console.log(`[sigaa_sync] Formulário de login encontrado: ${!!loginFormExists}, Usuário logado: ${isLoggedIn}`);

          if (loginFormExists || !isLoggedIn) {
            console.log(`[sigaa_sync] Fazendo login no browser...`);
            // Always go to login page first
            await page.goto('https://sigaa.ufpb.br/sigaa/', { waitUntil: 'networkidle2', timeout: 60000 });
            await new Promise(resolve => setTimeout(resolve, 2000));

            // Check if already on login page or redirected
            const currentUrl = page.url();
            console.log(`[sigaa_sync] URL atual: ${currentUrl}`);
            if (!currentUrl.includes('logon') && !currentUrl.includes('login')) {
              // Try to find login link or go to logon page
              const loginLink = await page.$('a[href*="logon"], a[href*="login"]');
              if (loginLink) {
                await loginLink.click();
                await page.waitForNavigation({ waitUntil: 'networkidle2', timeout: 60000 });
              } else {
                await page.goto('https://sigaa.ufpb.br/sigaa/logon.jsf', { waitUntil: 'networkidle2', timeout: 60000 });
              }
              await new Promise(resolve => setTimeout(resolve, 2000));
            }

            // Wait for login form
            try {
              await page.waitForSelector('input[name="user.login"], input[name="username"], input[type="text"]', { timeout: 10000 });
            } catch (waitErr) {
              console.log(`[sigaa_sync] Campo de login não encontrado, tentando seletores alternativos...`);
              // Try alternative selectors
              await page.waitForSelector('input[id*="login"], input[id*="user"]', { timeout: 5000 });
            }

            // Clear and type credentials
            await page.evaluate(() => {
              const loginInput = document.querySelector('input[name="user.login"]') || document.querySelector('input[name="username"]') || document.querySelector('input[type="text"]');
              const passInput = document.querySelector('input[name="user.senha"]') || document.querySelector('input[name="password"]') || document.querySelector('input[type="password"]');
              if (loginInput) loginInput.value = '';
              if (passInput) passInput.value = '';
            });
            await page.type('input[name="user.login"], input[name="username"], input[type="text"]', username);
            await page.type('input[name="user.senha"], input[name="password"], input[type="password"]', password);

            // Submit form - try multiple ways
            try {
              await page.click('input[type="submit"], button[type="submit"], input[value*="Entrar"], input[value*="Login"]');
            } catch (clickErr) {
              console.log(`[sigaa_sync] Clique no botão falhou, tentando submit do form...`);
              await page.evaluate(() => {
                const form = document.querySelector('form');
                if (form) form.submit();
              });
            }

            await page.waitForNavigation({ waitUntil: 'networkidle2', timeout: 60000 });
            await new Promise(resolve => setTimeout(resolve, 3000));

            // Save login screenshot
            const loginScreenshot = path.join(outputDir, `login_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.png`);
            const loginHtml = path.join(outputDir, `login_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.html`);
            await page.screenshot({ path: loginScreenshot, fullPage: true });
            fs.writeFileSync(loginHtml, await page.content(), 'utf8');
            console.log(`[sigaa_sync] Screenshot e HTML de login salvos: ${loginScreenshot}, ${loginHtml}`);

            // Go to portal only if not already there
            const currentUrlAfterLogin = page.url();
            if (!currentUrlAfterLogin.includes('/portal/discente/') || !isLoggedIn) {
              console.log(`[sigaa_sync] Navegando para portal após login...`);
              await page.goto(portalUrl, { waitUntil: 'networkidle2', timeout: 60000 });
              await new Promise(resolve => setTimeout(resolve, 3000));
            } else {
              console.log(`[sigaa_sync] Já estamos no portal e logados`);
            }

            // Update portal screenshot
            await page.screenshot({ path: portalScreenshot, fullPage: true });
            fs.writeFileSync(portalHtml, await page.content(), 'utf8');
            console.log(`[sigaa_sync] Portal acessado após login`);
          }

          // Try to find course link by title - look for links containing the course name
          const courseLinks = await page.$$eval('a', links =>
            links.map(link => ({
              text: link.textContent?.trim(),
              href: link.href,
              onclick: link.onclick?.toString()
            })).filter(link => link.text && link.text.length > 3)
          );

          console.log(`[sigaa_sync] Encontrados ${courseLinks.length} links possíveis de matérias`);
          console.log(`[sigaa_sync] Links encontrados:`, courseLinks.map(l => `${l.text} -> ${l.href} ${l.onclick ? '(onclick)' : ''}`).slice(0, 10)); // Log first 10

          const targetCourse = courseLinks.find(link =>
            link.text?.toLowerCase().includes(course.title.toLowerCase().split(' ')[0]) ||
            course.title.toLowerCase().includes(link.text?.toLowerCase().split(' ')[0]) ||
            link.href.includes(course.id) ||
            link.href === '#' // Accept href="#"
          );

          console.log(`[sigaa_sync] Procurando por: "${course.title}"`);
          console.log(`[sigaa_sync] Target course encontrado:`, targetCourse ? `${targetCourse.text} -> ${targetCourse.href} ${targetCourse.onclick ? '(onclick)' : ''}` : 'Nenhum');

          if (targetCourse) {
            console.log(`[sigaa_sync] Clicando na matéria: ${targetCourse.text} (${targetCourse.href})`);

            // Handle JSF onclick for course links
            if (targetCourse.onclick && targetCourse.onclick.includes('jsfcljs')) {
              console.log(`[sigaa_sync] Usando onclick JSF para clicar na matéria...`);
              console.log(`[sigaa_sync] Onclick completo: ${targetCourse.onclick}`);

              // Extract jsfcljs parameters from onclick using better parsing
              const onclickStr = targetCourse.onclick.replace('javascript:', '').trim();

              // Use a more robust approach to extract the parameters
              try {
                // Find the jsfcljs call
                const jsfcljsMatch = onclickStr.match(/jsfcljs\s*\(\s*([^,]+),\s*(\{[^}]*\}|\[[^\]]*\]|[^,]+),\s*([^)]*)\s*\)/);
                if (jsfcljsMatch) {
                  const formExpr = jsfcljsMatch[1].trim();
                  const paramsExpr = jsfcljsMatch[2].trim();
                  const targetExpr = jsfcljsMatch[3].trim();

                  console.log(`[sigaa_sync] Parâmetros JSF extraídos: form=${formExpr}, params=${paramsExpr}, target=${targetExpr}`);

                  // Execute the jsfcljs call directly in the page context
                  await page.evaluate((form, params, target) => {
                    try {
                      // Create the jsfcljs function if it doesn't exist
                      if (typeof jsfcljs !== 'function') {
                        window.jsfcljs = function(form, params, target) {
                          // Simulate JSF form submission
                          if (form && form.submit) {
                            // Add hidden inputs for the parameters
                            if (params && typeof params === 'object') {
                              Object.keys(params).forEach(key => {
                                const input = document.createElement('input');
                                input.type = 'hidden';
                                input.name = key;
                                input.value = params[key];
                                form.appendChild(input);
                              });
                            }
                            // Add target if specified
                            if (target) {
                              const targetInput = document.createElement('input');
                              targetInput.type = 'hidden';
                              targetInput.name = 'target';
                              targetInput.value = target;
                              form.appendChild(targetInput);
                            }
                            form.submit();
                          }
                        };
                      }

                      // Execute the call
                      const formObj = eval(form);
                      const paramsObj = eval(params);
                      const targetVal = target ? eval(target) : null;
                      jsfcljs(formObj, paramsObj, targetVal);
                    } catch (err) {
                      console.error('JSF click failed:', err.message);
                      throw err;
                    }
                  }, formExpr, paramsExpr, targetExpr);

                  // Wait for navigation
                  await page.waitForNavigation({ waitUntil: 'networkidle2', timeout: 30000 }).catch(() => {
                    // Navigation might not happen, continue
                  });
                } else {
                  console.log(`[sigaa_sync] Não foi possível extrair parâmetros do onclick, tentando método alternativo...`);
                  // Fallback: try to click the link directly
                  await page.evaluate((onclick) => {
                    try {
                      eval(onclick.replace('javascript:', ''));
                    } catch (err) {
                      console.error('Fallback onclick failed:', err.message);
                    }
                  }, targetCourse.onclick);
                }
              } catch (parseErr) {
                console.error(`[sigaa_sync] Erro ao fazer parse do onclick:`, parseErr.message);
                // Fallback: try clicking the link directly
                try {
                  await page.click(`a[href="${targetCourse.href}"]`);
                } catch (clickErr) {
                  console.log(`[sigaa_sync] Fallback click também falhou, tentando navegação direta...`);
                  if (targetCourse.href && targetCourse.href !== '#') {
                    await page.goto(targetCourse.href, { waitUntil: 'networkidle2', timeout: 30000 });
                  }
                }
              }
            } else if (targetCourse.href && targetCourse.href !== '#') {
              // Regular link
              await page.goto(targetCourse.href, { waitUntil: 'networkidle2', timeout: 60000 });
            } else {
              // Try clicking the link directly
              await page.click(`a:contains("${targetCourse.text}")`);
            }

            await new Promise(resolve => setTimeout(resolve, 3000));

            // Save screenshot and HTML of course page
            const courseScreenshot = path.join(outputDir, `course_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.png`);
            const courseHtml = path.join(outputDir, `course_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.html`);
            await page.screenshot({ path: courseScreenshot, fullPage: true });
            fs.writeFileSync(courseHtml, await page.content(), 'utf8');
            console.log(`[sigaa_sync] Screenshot e HTML da matéria salvos: ${courseScreenshot}, ${courseHtml}`);

            // Navigate to the "Arquivos" section within the course page
            try {
              console.log(`[sigaa_sync] Procurando seção "Arquivos" na página da matéria...`);
              const arquivosLink = await page.evaluate(() => {
                const links = Array.from(document.querySelectorAll('a'));
                return links.find(link => link.textContent.trim().toLowerCase().includes('arquivos'));
              });
              if (arquivosLink) {
                console.log(`[sigaa_sync] Clicando na seção "Arquivos"...`);
                await page.click(`a[href="${arquivosLink.href}"]`);
                await new Promise(resolve => setTimeout(resolve, 3000)); // Wait for the arquivos section to load

                // Save screenshot and HTML of arquivos section
                const arquivosScreenshot = path.join(outputDir, `arquivos_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.png`);
                const arquivosHtml = path.join(outputDir, `arquivos_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.html`);
                await page.screenshot({ path: arquivosScreenshot, fullPage: true });
                fs.writeFileSync(arquivosHtml, await page.content(), 'utf8');
                console.log(`[sigaa_sync] Screenshot e HTML da seção Arquivos salvos: ${arquivosScreenshot}, ${arquivosHtml}`);
              } else {
                console.log(`[sigaa_sync] Seção "Arquivos" não encontrada, procurando por abas ou menus...`);
                // Try to find tab or menu item for files
                const fileTab = await page.evaluate(() => {
                  const elements = Array.from(document.querySelectorAll('[role="tab"], .tab, li a'));
                  return elements.find(el => el.textContent.trim().toLowerCase().includes('arquivos'));
                });
                if (fileTab) {
                  await fileTab.click();
                  await new Promise(resolve => setTimeout(resolve, 3000));

                  // Save screenshot and HTML of arquivos section (alternative)
                  const arquivosScreenshot = path.join(outputDir, `arquivos_alt_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.png`);
                  const arquivosHtml = path.join(outputDir, `arquivos_alt_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.html`);
                  await page.screenshot({ path: arquivosScreenshot, fullPage: true });
                  fs.writeFileSync(arquivosHtml, await page.content(), 'utf8');
                  console.log(`[sigaa_sync] Screenshot e HTML da seção Arquivos (alt) salvos: ${arquivosScreenshot}, ${arquivosHtml}`);
                } else {
                  console.log(`[sigaa_sync] Seção "Arquivos" não localizada, continuando na página atual...`);
                }
              }
            } catch (navErr) {
              console.error(`[sigaa_sync] Erro ao navegar para seção Arquivos:`, navErr.message);
            }
          } else {
            console.log(`[sigaa_sync] Matéria ${course.title} não encontrada nos links, pulando...`);
            return; // Skip to next course
          }

          // Look for file download links - focus on page_white_put icons
          let fileLinks = await page.$$eval('img.page_white_put', imgs =>
            imgs.map(img => {
              const link = img.closest('a');
              return link ? {
                name: link.textContent?.trim() || link.getAttribute('title')?.trim() || 'arquivo_sem_nome',
                url: link.href
              } : null;
            }).filter(Boolean)
          );

          // Remove duplicates
          fileLinks = fileLinks.filter((link, index, self) =>
            index === self.findIndex(l => l.url === link.url)
          );

          console.log(`[sigaa_sync] Encontrados ${fileLinks.length} arquivos via page_white_put`);

          // Save final screenshot and HTML after file search
          const finalScreenshot = path.join(outputDir, `final_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.png`);
          const finalHtml = path.join(outputDir, `final_${course.title.replace(/[^a-zA-Z0-9]/g, '_')}.html`);
          await page.screenshot({ path: finalScreenshot, fullPage: true });
          fs.writeFileSync(finalHtml, await page.content(), 'utf8');
          console.log(`[sigaa_sync] Screenshot e HTML final salvos: ${finalScreenshot}, ${finalHtml}`);

          for (const fileLink of fileLinks) {
            try {
              const fname = sanitize(fileLink.name);
              const dest = path.join(courseDir, fname);

              console.log(`[sigaa_sync] Baixando arquivo: ${fname} de ${fileLink.url}`);

              // Download file using page.evaluate to handle cookies properly
              const fileBuffer = await page.evaluate(async (url) => {
                try {
                  const response = await fetch(url, {
                    credentials: 'include',
                    headers: {
                      'User-Agent': navigator.userAgent
                    }
                  });
                  if (!response.ok) {
                    throw new Error(`HTTP ${response.status}: ${response.statusText}`);
                  }
                  const arrayBuffer = await response.arrayBuffer();
                  return Array.from(new Uint8Array(arrayBuffer));
                } catch (err) {
                  console.error('Download failed:', err.message);
                  return null;
                }
              }, fileLink.url);

              if (fileBuffer) {
                fs.writeFileSync(dest, Buffer.from(fileBuffer));
                console.log(`[sigaa_sync] Arquivo baixado via browser: ${fname}`);
              } else {
                console.error(`[sigaa_sync] Falha no download de ${fname}`);
              }
            } catch (downloadErr) {
              console.error(`[sigaa_sync] Erro ao baixar ${fileLink.name}:`, downloadErr.message);
            }
          }

          console.log(`[sigaa_sync] Browser automation concluído para ${course.title}`);

        } catch (browserErr) {
          console.error(`[sigaa_sync] Browser automation falhou para ${course.title}:`, browserErr.message);
        } finally {
          if (browser) {
            await browser.close();
          }
        }
        */
      }

      console.log(`[sigaa_sync] Sincronização concluída para ${course.title}`);
      const courseDuration = Date.now() - courseStartTime;
      console.log(`[sigaa_sync] ⏱️ Matéria ${course.title} processada em ${courseDuration}ms`);
    } catch (err) {
      const courseDuration = Date.now() - courseStartTime;
      console.error(`[sigaa_sync] ❌ Erro ao processar ${course.title} após ${courseDuration}ms:`, err.message);
      console.error(`[sigaa_sync] 📋 Detalhes do erro:`, err);
      // Tenta salvar informações de debug sobre a matéria
      try {
        const coursePage = await course.requestCoursePage();
        if (coursePage?.body) {
          const debugFile = path.join(courseDir, '_debug_course.html');
          fs.writeFileSync(debugFile, coursePage.body, 'utf8');
          console.log(`[sigaa_sync] 💾 Página da matéria salva em: ${debugFile}`);
        }
      } catch (debugErr) {
        console.error(`[sigaa_sync] ❌ Erro ao salvar debug da matéria:`, debugErr.message);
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
  const totalDuration = Date.now() - scriptStartTime;
  console.log('[sigaa_sync] ✅ Sincronização concluída com sucesso!');
  console.log(`[sigaa_sync] ⏱️ Tempo total: ${totalDuration}ms (${(totalDuration / 1000).toFixed(2)}s)`);
  console.log(`[sigaa_sync] 👤 Usuário: ${userName}`);
  console.log(`USER_NAME:${userName}`);
}

if (require.main === module) {
  main().catch((err) => {
    console.error('sigaa sync failed', err.stack || err.message || err);
    process.exit(1);
  });
}

module.exports = {
  chooseSigaaBond,
  getBetaPortalSubmitName,
  getAccountFromLanding,
  normalizeSigaaCourseTitle,
  parseSigaaCourseTitles,
  analyzeSigaaLoginFailurePage,
  stripHtmlToText,
};

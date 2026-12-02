
import 'nuclo';
import './styles.css';
import './refinement.css';
import './workspace.css';
import { subjectLabel, type Subject, type Conversation, type ChatMessage } from './data';
import * as api from './api';
import { files, workspace, workspaces, type Workspace } from './workspaces';

const ICON_PATHS:Record<string,string>={
 home:'<path d="m3 10 9-7 9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1z"/>',
 book:'<path d="M4 19.5A2.5 2.5 0 0 1 6.5 17H20"/><path d="M6.5 2H20v20H6.5A2.5 2.5 0 0 1 4 19.5v-15A2.5 2.5 0 0 1 6.5 2z"/>',
 chat:'<path d="M21 11.5a8.38 8.38 0 0 1-.9 3.8 8.5 8.5 0 0 1-7.6 4.7 8.38 8.38 0 0 1-3.8-.9L3 21l1.9-5.7a8.38 8.38 0 0 1-.9-3.8 8.5 8.5 0 0 1 4.7-7.6A8.38 8.38 0 0 1 12.5 3h.5a8.48 8.48 0 0 1 8 8z"/>',
 materials:'<rect x="5" y="3" width="14" height="18" rx="2"/><path d="M9 7h6M9 11h6M9 15h4"/>',
 help:'<circle cx="12" cy="12" r="10"/><path d="M9.1 9a3 3 0 0 1 5.8 1c0 2-3 3-3 3"/><path d="M12 17h.01"/>',
 search:'<circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/>',
 plus:'<path d="M12 5v14M5 12h14"/>',
 back:'<path d="m15 18-6-6 6-6"/>',
 arrow:'<path d="M7 17 17 7M7 7h10v10"/>',
 close:'<path d="M18 6 6 18M6 6l12 12"/>',
 menu:'<path d="M4 6h16M4 12h16M4 18h16"/>',
 cap:'<path d="m2 10 10-5 10 5-10 5z"/><path d="M6 12v5c3 2 9 2 12 0v-5"/><path d="M22 10v7"/>',
 logout:'<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9"/>',
 sparkle:'<path d="m12 3 1.9 6.1L20 11l-6.1 1.9L12 19l-1.9-6.1L4 11l6.1-1.9z"/>',
 clock:'<circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/>',
 chevron:'<path d="m9 18 6-6-6-6"/>',
 folder:'<path d="M3 7a2 2 0 0 1 2-2h4l2 2h8a2 2 0 0 1 2 2v10H3z"/>',
 layers:'<path d="m12 2 9 5-9 5-9-5zM3 12l9 5 9-5M3 17l9 5 9-5"/>',
 check:'<path d="m5 12 4 4L19 6"/>',
};
function icon(label:string){
 const markup=`<svg xmlns="http://www.w3.org/2000/svg" width="20" height="20" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">${ICON_PATHS[label]||ICON_PATHS.sparkle}</svg>`;
 return img({className:'ui-icon',src:`data:image/svg+xml,${encodeURIComponent(markup.replace(/currentColor/g,'#58718f'))}`,alt:'','aria-hidden':'true'});
}
type View = 'inicio' | 'disciplinas' | 'conversas' | 'materiais' | 'chat' | 'ajuda' | Workspace;
const paths: Record<View, string> = {
  inicio: '/dashboard', disciplinas: '/disciplinas', conversas: '/conversas', materiais: '/materiais',
  chat: '/nova-conversa', ajuda: '/sobre', analytics: '/analytics', suggestions: '/suggestions',
  benchmark: '/benchmark', admin: '/admin', backoffice: '/backoffice', 'sigaa-sync': '/sigaa-sync',
};
const pages: Record<View, string> = {
  inicio: 'Início', disciplinas: 'Minhas disciplinas', conversas: 'Conversas', materiais: 'Materiais',
  chat: 'Conversa', ajuda: 'Sobre a LumIA', analytics: 'Analytics', suggestions: 'Intervenções',
  benchmark: 'Benchmark DOK', admin: 'Administração', backoffice: 'Backoffice', 'sigaa-sync': 'Sincronização SIGAA',
};
let view: View = 'inicio';
let sidebar = false;
let picker = false;
let search = '';
let profile = false;
let subjects: Subject[] = [];
let conversations: Conversation[] = [];
let dashboardError = '';
let dashboardLoading = true;
let materials: ReturnType<typeof files> | null = null;
let materialSubject = '';
let materialRequest = 0;
let materialStatus = '';
const emptyChat = (subject: string, id: string | null = null) => ({
  subject, id, messages: [] as ChatMessage[], draft: '', loading: false, sending: false, error: '',
});
let chat = emptyChat('');
const name = () => sessionStorage.getItem('user_name') || 'Estudante';
const teacher = () => sessionStorage.getItem('user_role') === 'teacher';
let management = false;
let loginSyncWasRunning = false;

function go(next: View, path = paths[next]) {
  view = next;
  sidebar = picker = profile = false;
  search = '';
  if (window.location.pathname !== path) history.pushState(null, '', path);
  update();
  window.scrollTo(0, 0);
}

async function refreshDashboard() {
  const result = await Promise.allSettled([api.getSubjects(), api.getConversations()]);
  if (result[0].status === 'fulfilled') subjects = result[0].value;
  if (result[1].status === 'fulfilled') conversations = result[1].value;
  dashboardError = result.some(item => item.status === 'rejected')
    ? 'Não foi possível atualizar disciplinas ou conversas.' : '';
  dashboardLoading = false;
  update();
}

async function watchLoginSync() {
  if (teacher()) return;
  try {
    const status = await api.client.json<{ status: string }>('/api/sigaa/sync/status');
    if (status.status === 'running') {
      loginSyncWasRunning = true;
      setTimeout(() => void watchLoginSync(), 2000);
    } else if (loginSyncWasRunning && status.status === 'completed') {
      void refreshDashboard();
      void api.client.json('/preindex', {}).catch(() => {});
    }
  } catch {
    // A sincronização pode estar indisponível enquanto a API inicia.
  }
}

function newChat(subject: Subject) {
  chat = emptyChat(subject.name);
  go('chat');
}

async function openChat(id: string, subject = '') {
  const selected = emptyChat(subject, id);
  chat = selected;
  selected.loading = true;
  go('chat', '/conversas/' + encodeURIComponent(id));
  try {
    const data = await api.getChat(id);
    selected.subject = data.subject;
    selected.messages = data.messages;
  } catch (error) {
    selected.error = error instanceof Error ? error.message : 'Não foi possível carregar a conversa.';
  } finally {
    selected.loading = false;
    update();
  }
}

async function sendMessage() {
  const current = chat;
  const message = current.draft.trim();
  if (!message || !current.subject || current.loading || current.sending) return;
  current.sending = true;
  current.error = '';
  current.draft = '';
  current.messages = [...current.messages, { role: 'user', content: message }];
  update();
  try {
    if (!current.id) {
      current.id = await api.createChat(current.subject);
      if (current === chat && view === 'chat') history.replaceState(null, '', '/conversas/' + encodeURIComponent(current.id));
    }
    const answer = await api.postMessage(current.id, message);
    current.messages = [...current.messages, { role: 'assistant', content: answer }];
    void refreshDashboard();
  } catch (error) {
    current.error = error instanceof Error ? error.message : 'Não foi possível enviar a mensagem.';
    current.messages = current.messages.slice(0, -1);
    current.draft = message;
  } finally {
    current.sending = false;
    update();
  }
}

function loginScreen() {
  let feedback = '';
  let signingIn = false;
  return main({ className: 'login-page' }, section({ className: 'workspace-card login-card' },
    div({ className: 'brand-logo' }, '✦'), h1('LumIA'), p('Seu espaço de aprendizagem na UFPB.'),
    form({ className: 'workspace-form', onSubmit: async event => {
      event.preventDefault();
      const formElement = event.currentTarget;
      const data = new FormData(formElement);
      if (signingIn) return;
      signingIn = true;
      feedback = 'Entrando…'; update();
      try {
        const session = await api.client.login(String(data.get('username')), String(data.get('password')));
        sessionStorage.setItem('token', session.token);
        sessionStorage.setItem('user_id', session.user_id);
        sessionStorage.setItem('user_name', session.user_name);
        sessionStorage.setItem('user_role', session.role);
        sessionStorage.setItem('subjects', JSON.stringify(session.subjects));
        window.location.replace(location.pathname === '/' ? paths.inicio : location.pathname);
      } catch (error) {
        feedback = error instanceof Error ? error.message : 'Não foi possível entrar.';
      } finally {
        formElement.querySelector<HTMLInputElement>('input[type=password]')!.value = '';
        signingIn = false; update();
      }
    } }, label('Usuário SIGAA', input({ name: 'username', autocomplete: 'username', required: true })),
    label('Senha SIGAA', input({ name: 'password', type: 'password', autocomplete: 'current-password', required: true })),
    button({ type: 'submit', className: 'primary-button', disabled: () => signingIn }, 'Entrar com SIGAA'), p({ role: 'status' }, () => feedback))));
}

function logout() {
  for (const key of ['token', 'user_id', 'user_name', 'user_role', 'subjects']) sessionStorage.removeItem(key);
  window.location.replace('/');
}

function navButton(next: View, iconName: string) {
  return button({ className: () => 'nav-item' + (view === next ? ' active' : ''),
    'aria-current': () => view === next ? 'page' : undefined, onClick: () => go(next) }, icon(iconName), span(pages[next]));
}

function sidebarView() {
  return aside({ className: () => 'sidebar' + (sidebar ? ' open' : '') },
    div({ className: 'brand' }, div({ className: 'brand-logo' }, '✦'),
      div(div({ className: 'brand-name' }, 'LumIA'), div({ className: 'brand-sub' }, 'A Assistente Virtual Inteligente ')),
      button({ className: 'sidebar-close', 'aria-label': 'Fechar menu', onClick: () => { sidebar = false; update(); } }, '×')),
    nav({ className: 'nav-block', 'aria-label': 'Navegação principal' },
      div({ className: 'nav-caption' }, 'ESPAÇO ACADÊMICO'),
      navButton('inicio', 'home'), navButton('disciplinas', 'book'), navButton('conversas', 'chat'),
      navButton('materiais', 'materials'), navButton('sigaa-sync', 'clock'),
      when(teacher, div({ className: 'nav-block extra-nav' }, div({ className: 'nav-caption spaced' }, 'DOCÊNCIA'),
        navButton('analytics', 'layers'), navButton('suggestions', 'sparkle'), navButton('benchmark', 'check'))),
      when(() => management || teacher(), div({ className: 'nav-block extra-nav' }, div({ className: 'nav-caption spaced' }, 'GESTÃO'),
        navButton('admin', 'folder'), navButton('backoffice', 'layers'))),
      navButton('ajuda', 'help')));
}

function pageHeader(title: string, description: string) {
  return div({ className: 'page-heading' }, div(div({ className: 'eyebrow' }, 'LUMIA UFPB'), h1(title), p(description)));
}

function subjectCards(open: (subject: Subject) => void, limit?: number) {
  return div({ className: 'subject-grid' }, list(() => subjects.filter(s => matches(subjectLabel(s.name))).slice(0, limit), item =>
    button({ className: 'subject-card', onClick: () => open(item) },
      div({ className: 'subject-card-top' }, span({ className: 'subject-icon ' + item.color }, icon('book')), icon('arrow')),
      div({ className: 'subject-name' }, subjectLabel(item.name)),
      div({ className: 'subject-meta' }, view === 'materiais' ? 'Consultar materiais' : 'Iniciar uma conversa'))));
}

function matches(text: string) {
  return text.toLocaleLowerCase('pt-BR').includes(search.trim().toLocaleLowerCase('pt-BR'));
}

function conversationList(limit?: number) {
  return div({ className: 'conversation-list' },
    when(() => !dashboardLoading && !conversations.length, p({ className: 'empty' }, 'Você ainda não tem conversas.')),
    list(() => conversations.filter(item => matches(subjectLabel(item.subject) + ' ' + item.preview)).slice(0, limit), item =>
      button({ className: 'conversation-row', onClick: () => void openChat(item.chat_id, item.subject) },
        span({ className: 'conversation-icon' }, icon('chat')),
        span({ className: 'conversation-copy' }, small(subjectLabel(item.subject)), strong(item.preview || 'Conversa sem título')),
        span({ className: 'conversation-time' }, item.updated_at ? new Date(item.updated_at * 1000).toLocaleDateString('pt-BR') : ''),
        icon('chevron'))));
}

function home() {
  return section({ className: 'view' },
    div({ className: 'welcome' }, div({ className: 'welcome-main' },
      div({ className: 'date-line' }, icon('sparkle'), new Intl.DateTimeFormat('pt-BR', { dateStyle: 'full' }).format(new Date())),
      h1('Olá, ' + name().split(' ')[0]), p('Seu espaço para aprender e continuar de onde parou.'),
      div({ className: 'home-context' },
        div({ className: 'info-pill' }, icon('book'), span(strong(() => String(subjects.length)), small('Disciplinas'))),
        div({ className: 'info-pill' }, icon('chat'), span(strong(() => String(conversations.length)), small('Conversas'))))),
    button({ className: 'primary-button welcome-action', onClick: () => { picker = true; update(); } }, icon('plus'), 'Nova conversa')),
    section({ className: 'section' },
      div({ className: 'section-heading' }, h2('Minhas disciplinas'), button({ className: 'link-button', onClick: () => go('disciplinas') }, 'Ver todas')),
      subjectCards(newChat, 4)),
    section({ className: 'recent-section' },
      div({ className: 'section-heading' }, h2('Continuar aprendendo'), button({ className: 'link-button', onClick: () => go('conversas') }, 'Ver histórico')),
      conversationList(3)));
}

async function loadMaterials(subject: Subject) {
  const request = ++materialRequest;
  materialSubject = subjectLabel(subject.name);
  materialStatus = 'Carregando materiais…';
  materials = null;
  update();
  try {
    const data = await api.client.json<{ files: Parameters<typeof files>[0] }>('/subjects/' + encodeURIComponent(subject.name) + '/files');
    if (request !== materialRequest) return;
    materials = files(data.files);
    materialStatus = '';
  } catch (error) {
    if (request === materialRequest) materialStatus = error instanceof Error ? error.message : 'Erro ao consultar materiais.';
  } finally {
    update();
  }
}

function materialsView() {
  return section({ className: 'view' }, pageHeader(pages.materiais, 'Consulte os materiais disponíveis nas suas disciplinas.'),
    subjectCards(subject => void loadMaterials(subject)),
    when(() => Boolean(materialSubject), div({ className: 'workspace-card' },
      h2(() => materialSubject), p({ role: 'status' }, () => materialStatus),
      list(() => materials ? [materials] : [], item => item))));
}

const inline = (text: string) => text.split(/(\*\*[^*]+\*\*|`[^`]+`)/g).map(part => {
  if (part.startsWith('**') && part.endsWith('**')) return strong(part.slice(2, -2));
  if (part.startsWith('`') && part.endsWith('`')) return code(part.slice(1, -1));
  return part;
});

function assistantMessage(content: string) {
  return div({ className: 'answer' }, ...content.split(/\n{2,}/).filter(block => block.trim()).map(block => {
    const lines = block.split('\n').filter(line => line.trim());
    const marker = /^\s*(?:[-*]|\d+[.)])\s+/;
    return lines.every(line => marker.test(line))
      ? ul(...lines.map(line => li(...inline(line.replace(marker, '')))))
      : p(...inline(block));
  }));
}

function chatView() {
  return section({ className: 'view chat-page' },
    div({ className: 'chat-top' }, button({ className: 'back-button', onClick: () => go('conversas') }, icon('back'), 'Conversas'),
      h1(() => subjectLabel(chat.subject) || 'Conversa'), p('Tutoria contextualizada por disciplina')),
    div({ className: 'chat-panel' },
      div({ className: 'chat-messages', 'aria-live': 'polite' },
        when(() => chat.loading, p({ className: 'empty-small' }, 'Carregando conversa…')),
        when(() => !chat.loading && !chat.messages.length, div({ className: 'chat-empty' }, h2('O que vamos aprender hoje?'))),
        list(() => chat.messages, message => article({ className: 'bubble ' + message.role },
          small(message.role === 'user' ? 'Você' : 'LumIA'), message.role === 'user' ? p(message.content) : assistantMessage(message.content)))),
      when(() => Boolean(chat.error), div({ className: 'notice error', role: 'alert' }, () => chat.error)),
      div({ className: 'composer' },
        textarea({ placeholder: 'Escreva sua dúvida…', 'aria-label': 'Escreva sua dúvida', value: () => chat.draft,
          disabled: () => !chat.subject || chat.loading || chat.sending,
          onInput: event => { chat.draft = event.currentTarget.value; },
          onKeyDown: event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); void sendMessage(); } } }),
        button({ className: 'primary-button', disabled: () => !chat.subject || chat.loading || chat.sending, onClick: () => void sendMessage() },
          () => chat.sending ? 'Enviando…' : 'Enviar')),
      small({ className: 'composer-help' }, 'Enter para enviar · Shift + Enter para nova linha')));
}

function readLocation() {
  const path = location.pathname;
  if (path.startsWith('/chat/')) {
    try {
      const subject = decodeURIComponent(path.slice('/chat/'.length));
      const id = new URLSearchParams(location.search).get('chatId');
      history.replaceState(null, '', id ? '/conversas/' + encodeURIComponent(id) : paths.chat);
      if (id) void openChat(id, subject);
      else {
        chat = emptyChat(subject);
        go('chat');
      }
    } catch {
      go('inicio');
    }
    return;
  }
  if (path.startsWith('/conversas/')) {
    try { void openChat(decodeURIComponent(path.slice('/conversas/'.length))); } catch { go('inicio'); }
    return;
  }
  const route = (Object.keys(paths) as View[]).find(key => paths[key] === path);
  if (route === 'chat' && !chat.subject) { go('disciplinas'); return; }
  go(route ?? 'inicio');
}

function app() {
  return div({ className: 'app-shell' }, sidebarView(),
    when(() => sidebar, button({ className: 'mobile-scrim', 'aria-label': 'Fechar navegação', onClick: () => { sidebar = false; update(); } })),
    div({ className: 'app-main' }, header({ className: 'topbar' },
      div({ className: 'topbar-left' }, button({ className: 'mobile-menu', 'aria-label': 'Abrir menu', onClick: () => { sidebar = true; update(); } }, icon('menu')),
        strong(() => pages[view])),
      div({ className: 'topbar-right' },
        when(() => ['inicio', 'disciplinas', 'conversas', 'materiais'].includes(view), input({ className: 'topbar-search', type: 'search',
          placeholder: 'Buscar no painel', 'aria-label': 'Buscar no painel', value: () => search, onInput: event => { search = event.currentTarget.value; update(); } })),
        button({ className: 'profile-button', 'aria-label': 'Abrir menu de perfil', onClick: () => { profile = !profile; update(); } },
          span({ className: 'avatar' }, name().slice(0, 2).toUpperCase()), span({ className: 'profile-name' }, name())),
        when(() => profile, div({ className: 'profile-dropdown' }, p(name()),
          button({ onClick: logout }, icon('logout'), 'Sair'))))),
    main({ className: 'main-content' },
      when(() => dashboardLoading && view === 'inicio', p({ role: 'status' }, 'Carregando seu espaço…')),
      when(() => Boolean(dashboardError) && ['inicio', 'disciplinas', 'materiais', 'conversas'].includes(view),
        div({ className: 'notice error', role: 'alert' }, p(() => dashboardError),
          button({ className: 'link-button', onClick: () => void refreshDashboard() }, 'Tentar novamente'),
          button({ className: 'link-button', onClick: logout }, 'Voltar ao login'))),
      when(() => view === 'inicio', home()),
      when(() => view === 'disciplinas', section({ className: 'view' }, pageHeader(pages.disciplinas, 'Escolha uma disciplina para estudar.'), subjectCards(newChat))),
      when(() => view === 'conversas', section({ className: 'view' }, pageHeader(pages.conversas, 'Retome suas sessões de aprendizagem.'), conversationList())),
      when(() => view === 'materiais', materialsView()),
      when(() => view === 'chat', chatView()),
      when(() => view === 'ajuda', section({ className: 'view' },
        pageHeader('Aprender com contexto', 'A LumIA utiliza os materiais das disciplinas para apoiar seus estudos.'),
        div({ className: 'help-grid' }, div({ className: 'help-card' }, h2('Tutoria contextual'), p('Inicie uma conversa a partir de uma disciplina.')),
          div({ className: 'help-card' }, h2('Análises pedagógicas'), p('Docentes podem acompanhar temas e dificuldades recorrentes.'))))),
      ...Object.keys(workspaces).map(key => when(() => view === key, workspace(key as Workspace, () => void refreshDashboard()))))),
    when(() => picker, div({ className: 'modal-backdrop' }, div({ className: 'modal', role: 'dialog', 'aria-modal': 'true', 'aria-label': 'Escolher disciplina' },
      div({ className: 'modal-top' }, h2('Iniciar conversa'),
        button({ className: 'icon-button', 'aria-label': 'Fechar', onClick: () => { picker = false; update(); } }, icon('close'))),
      when(() => !subjects.length, p('Nenhuma disciplina disponível.')),
      div({ className: 'picker-list' }, list(() => subjects, subject =>
        button({ className: 'picker-row', onClick: () => newChat(subject) }, icon('book'), strong(subjectLabel(subject.name)))))))));
}

const root = document.querySelector('#root')!;
if (api.isConnected()) {
  render(app, root);
  readLocation();
  addEventListener('popstate', readLocation);
  addEventListener('keydown', event => {
    if (event.key === 'Escape') { picker = sidebar = profile = false; update(); }
  });
  void refreshDashboard();
  void watchLoginSync();
  void api.client.request('/admin/subjects').then(() => { management = true; update(); }).catch(() => {});
} else if (location.pathname === paths.benchmark) {
  render(() => main({ className: 'main-content' }, a({ href: '/' }, 'Entrar na LumIA'), workspace('benchmark', () => {})), root);
} else {
  render(loginScreen, root);
}

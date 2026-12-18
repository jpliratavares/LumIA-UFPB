import { ApiError, createApi } from './client';
import './dev-lab.css';

type Mode = 'demo' | 'live';
type Question = { id: string; question: string; objective: string; source: string; source_excerpt: string; intended_dok: number | null; rationale: string; grounding_quote?: string };
type Evidence = { kind: 'gap' | 'reach'; quote: string; observation: string; episode: number; status: string };
type Event = { kind: string; at: number; episode: number; value?: string };
type LabSession = {
  id: string; subject: string; mode: Mode; objective: string; protocol: string; model: string;
  questions: Question[]; selected: string | null; messages: { role: 'suggested' | 'user' | 'assistant'; content: string }[];
  evidence: Evidence[]; events: Event[]; episode: number; resolution_open: boolean; resolution: string | null; classification: string;
};
type Capability = { demo_subject: string; live_subjects: string[]; live_available: boolean; protocol: string };
type Saved = { id: string; subject: string; mode: Mode; updated: number };
const api = createApi(() => sessionStorage.getItem('token'));
const endpoint = '/api/dev-lab';
function el<K extends keyof HTMLElementTagNameMap>(tag: K, text?: string, cls?: string): HTMLElementTagNameMap[K] {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (cls) node.className = cls;
  return node;
}
function action(label: string, run: () => void, primary = false) {
  const b = el('button', label, primary ? 'primary-button' : 'lab-button');
  b.type = 'button';
  b.addEventListener('click', run);
  return b;
}
function append(parent: HTMLElement, ...children: HTMLElement[]) { parent.append(...children); return parent; }
function words(text: string) { return text.replaceAll('_', ' '); }

export async function mountDevLab(root: Element, logout: () => void) {
  const loading = el('div', 'Verificando acesso ao laboratório…', 'lab-shell');
  root.replaceChildren(loading);
  let capability: Capability;
  try {
    capability = await api.json<Capability>(endpoint + '/capabilities');
  } catch {
    root.replaceChildren(append(el('main', undefined, 'lab-shell'), el('h1', 'Acesso restrito'),
      el('p', 'O laboratório não está disponível para esta sessão.'), action('Voltar ao login', logout, true)));
    return;
  }
  let session: LabSession | null = null;
  let saved: Saved[] = [];
  let mode: Mode = 'demo';
  let liveSubject = capability.live_subjects[0] ?? '';
  let objective = '';
  let draft = '';
  let error = '';
  let objectiveNotice: { message: string; code: string } | null = null;
  let busy = false;
  async function refreshSaved() {
    try { saved = await api.json<Saved[]>(endpoint + '/sessions'); }
    catch { saved = []; }
  }
  async function refreshCorpora() {
    if (busy) return;
    busy = true; error = ''; draw();
    try {
      capability = await api.json<Capability>(endpoint + '/capabilities');
      if (!capability.live_subjects.includes(liveSubject)) liveSubject = capability.live_subjects[0] ?? '';
    } catch (e) {
      capability = { ...capability, live_subjects: [], live_available: false };
      liveSubject = '';
      error = e instanceof Error ? e.message : String(e);
    } finally { busy = false; draw(); }
  }
  async function run(operation: () => Promise<LabSession>) {
    if (busy) return;
    busy = true; error = ''; objectiveNotice = null; draw();
    try { session = await operation(); await refreshSaved(); }
    catch (e) {
      if (e instanceof ApiError && e.status === 422 &&
          (e.code === 'objective_unsupported' || e.code === 'objective_unverified')) {
        objectiveNotice = { code: e.code, message: e.message };
      } else error = e instanceof Error ? e.message : String(e);
    }
    finally { busy = false; draw(); }
  }
  function send(text = draft.trim()) {
    if (!text || !session) return;
    const id = session.id;
    draft = '';
    void run(async () => {
      try { return await api.json<LabSession>(endpoint + '/sessions/' + id + '/message', { text }); }
      catch (e) { draft = text; throw e; }
    });
  }
  function post(suffix: string, data: object) {
    const id = session?.id;
    if (!id) return;
    void run(() => api.json<LabSession>(endpoint + '/sessions/' + id + suffix, data));
  }
  function header() {
    return append(el('header', undefined, 'lab-header'),
      append(el('div'), el('strong', 'LumIA'), el('span', 'Laboratório de tutoria · ambiente de desenvolvimento')),
      action('Sair', logout));
  }
  function setup() {
    const modePicker = el('div', undefined, 'lab-mode-switch');
    modePicker.setAttribute('role', 'group');
    modePicker.setAttribute('aria-label', 'Modo de avaliação');
    for (const [value, title] of [['demo', 'Demonstração (sem IA)'], ['live', 'Modo ao vivo (IA real)']] as const) {
      const button = action(title, () => {
        mode = value; error = '';
        if (mode === 'live') void refreshCorpora();
        else draw();
      }, mode === value);
      button.setAttribute('aria-pressed', String(mode === value));
      modePicker.append(button);
    }
    const subject = mode === 'demo' ? capability.demo_subject : liveSubject;
    const options = el('select');
    options.id = 'lab-subject';
    for (const name of mode === 'demo' ? [capability.demo_subject] : capability.live_subjects) {
      const o = el('option', words(name)); o.value = name; options.append(o);
    }
    if (mode === 'live' && !capability.live_subjects.length) {
      const o = el('option', 'Nenhum corpus compartilhado disponível'); o.value = ''; options.append(o);
    }
    options.value = subject;
    options.disabled = mode === 'demo' || !capability.live_subjects.length;
    options.addEventListener('change', () => { liveSubject = options.value; draw(); });
    const goal = el('textarea');
    goal.id = 'lab-objective'; goal.value = objective; goal.rows = 3;
    goal.placeholder = 'Ex.: compreender a interpretação geométrica do produto escalar';
    goal.addEventListener('input', () => { objective = goal.value; });
    const subjectLabel = el('label', 'Disciplina'); subjectLabel.htmlFor = options.id;
    const goalLabel = el('label', 'Objetivo de aprendizagem (opcional)'); goalLabel.htmlFor = goal.id;
    const start = action(busy ? 'Gerando perguntas…' : mode === 'live' ? 'Gerar sugestões com IA' : 'Gerar sugestões de demonstração', () => {
      void run(() => api.json<LabSession>(endpoint + '/sessions', { subject, objective, mode }));
    }, true);
    start.disabled = busy || (mode === 'live' && (!capability.live_available || !liveSubject));
    const status = mode === 'demo' ? 'Demonstração com dados sintéticos — não usa o modelo e não mede aprendizagem.'
      : !capability.live_subjects.length ? 'Nenhuma disciplina com materiais compartilhados válidos foi encontrada.'
      : !capability.live_available ? 'Configure GROQ_API_KEY na API para testar o modelo real.'
      : 'Ao gerar sugestões, a LumIA usará o corpus compartilhado e o modelo Groq, consumindo tokens de inferência. Propostas experimentais, não validadas.';
    const panel = append(el('section', undefined, 'lab-card lab-setup'), el('h1', 'Avaliação categorial'),
      el('p', 'Escolha o modo e o corpus para gerar perguntas iniciais.'),
      modePicker,
      subjectLabel, options);
    if (mode === 'live') panel.append(action('Atualizar disciplinas', () => { void refreshCorpora(); }));
    panel.append(goalLabel, goal,
      el('p', status, 'lab-muted'), start);
    if (saved.length) {
      const recent = append(el('section', undefined, 'lab-card'), el('h2', 'Sessões anteriores'));
      for (const item of saved) recent.append(action(words(item.subject) + ' · ' + new Date(item.updated * 1000).toLocaleString('pt-BR'), () => {
        void run(() => api.json<LabSession>(endpoint + '/sessions/' + item.id));
      }));
      panel.append(recent);
    }
    return panel;
  }
  function suggestions(s: LabSession) {
    const panel = append(el('section', undefined, 'lab-card'), el('h2', 'Como você prefere começar?'),
      el('p', 'Selecione uma sugestão para iniciar ou formule sua própria dúvida.'));
    if (s.objective.trim()) panel.append(el('p', 'Objetivo: ' + s.objective, 'lab-muted'));
    for (const q of s.questions) {
      const b = action(q.question, () => post('/select', { question_id: q.id }));
      b.classList.add('lab-question');
      b.append(el('small', q.source + ' · DOK pretendido: ' + (q.intended_dok ?? 'indefinido') + ' (não validado)'));
      panel.append(b);
    }
    panel.append(action('Minha dúvida é outra', () => post('/free', {}), true));
    return panel;
  }
  const feedbackLabels = { resolved: 'Sim, consegui compreender.', partial: 'Parcialmente, ainda tenho dúvidas.',
    unresolved: 'Não, preciso de mais ajuda.', skipped: 'Continuar sem responder' };
  function conversation(s: LabSession) {
    const panel = append(el('section', undefined, 'lab-card lab-chat'), el('h2', 'Conversa'));
    const messages = el('div', undefined, 'lab-messages');
    messages.setAttribute('aria-live', 'polite');
    if (!s.messages.length) messages.append(el('p', 'Escreva sua dúvida para começar.', 'lab-muted'));
    for (const m of s.messages) {
      messages.append(append(el('article', undefined, 'lab-bubble ' + m.role),
        el('small', m.role === 'assistant' ? 'LumIA' : m.role === 'suggested' ? 'Pergunta sugerida' : 'Você'),
        el('p', m.content)));
    }
    panel.append(messages);
    if (busy) panel.append(el('p', 'Processando…', 'lab-muted'));
    const input = el('textarea');
    input.rows = 3; input.placeholder = 'Escreva sua dúvida ou responda à pergunta…'; input.value = draft;
    input.setAttribute('aria-label', 'Escreva sua dúvida'); input.disabled = busy;
    input.addEventListener('input', () => { draft = input.value; });
    input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
    const sendBtn = action('Enviar', () => send(), true); sendBtn.disabled = busy;
    panel.append(append(el('div', undefined, 'lab-composer'), input, sendBtn));
    if (s.mode === 'demo') {
      panel.append(append(el('div', undefined, 'lab-fixture'), el('small', 'Respostas sintéticas para testar a interface'),
        action('Simular lacuna', () => send('O produto escalar é sempre zero.')),
        action('Simular alcance', () => send('Se os vetores são ortogonais, o cosseno de 90 graus é zero.'))));
    }
    if (s.resolution_open) {
      const pop = el('div', undefined, 'lab-resolution');
      pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', 'Avaliação da dúvida');
      pop.append(el('h3', 'Sua dúvida foi esclarecida?'), el('p', 'O feedback é opcional e não altera a classificação.'));
      for (const value of Object.keys(feedbackLabels) as (keyof typeof feedbackLabels)[]) {
        pop.append(action(feedbackLabels[value], () => post('/resolution', { value }), value === 'resolved'));
      }
      panel.append(pop);
    }
    return panel;
  }
  function evidencePanel(s: LabSession) {
    const panel = append(el('aside', undefined, 'lab-card lab-evidence'), el('h2', 'Observações experimentais'),
      el('p', s.mode === 'demo' ? 'Dados simulados. Nenhuma inferência cognitiva real.' : 'Hipóteses do modelo; exigem validação humana.', 'lab-muted'));
    const q = s.questions.find(item => item.id === s.selected);
    panel.append(el('h3', 'DOK pretendido'), el('p', q?.intended_dok ? 'DOK ' + q.intended_dok + ' · não validado' : 'Não definido'));
    if (q) {
      const details = append(el('details'), el('summary', 'Material e fundamentação'), el('p', q.source), el('blockquote', q.source_excerpt), el('p', q.rationale));
      if (q.grounding_quote) details.append(el('h3', 'Referência de fundamentação'), el('blockquote', q.grounding_quote));
      panel.append(details);
    }
    for (const [kind, label] of [['gap', 'Lacunas / correções'], ['reach', 'Alcance cognitivo']] as const) {
      panel.append(el('h3', label));
      const entries = s.evidence.filter(e => e.kind === kind);
      if (!entries.length) panel.append(el('p', 'Sem evidência registrada.', 'lab-muted'));
      for (const item of entries) panel.append(append(el('div', undefined, 'lab-observation'), el('q', item.quote), el('p', item.observation)));
    }
    panel.append(el('h3', 'Classificação do estudante'), el('p', s.classification === 'insufficient_evidence'
      ? 'Abstenção: evidência insuficiente.' : s.mode === 'demo' ? 'Demonstração — não classificado.' : 'Pendente de validação especializada.'));
    panel.append(el('h3', 'Engajamento'), el('p', s.events.filter(e => e.kind === 'student_turn').length + ' respostas / dúvidas enviadas'));
    panel.append(el('h3', 'Resolução'), el('p', s.resolution ? feedbackLabels[s.resolution as keyof typeof feedbackLabels] : 'Sem feedback registrado.'));
    const events = append(el('details'), el('summary', 'Eventos registrados (' + s.events.length + ')'));
    for (const evt of s.events) events.append(el('p', evt.kind + (evt.value ? ': ' + evt.value : '') + ' · tópico ' + evt.episode));
    panel.append(events); return panel;
  }
  function draw() {
    const screen = append(el('main', undefined, 'lab-shell'), header());
    if (error) { const notice = el('p', error, 'lab-error'); notice.setAttribute('role', 'alert'); screen.append(notice); }
    if (!session) screen.append(setup());
    else {
      const s = session;
      const reset = action('Nova sessão', () => { session = null; mode = 'demo'; error = ''; draft = ''; draw(); });
      reset.disabled = busy;
      screen.append(append(el('div', undefined, 'lab-title'), append(el('div'), el('h1', words(s.subject)),
        el('p', s.mode === 'demo' ? 'Modo demonstração · sem IA' : 'Modo experimental · ' + s.model)), reset));
      screen.append(append(el('div', undefined, 'lab-layout'), s.selected === null ? suggestions(s) : conversation(s), evidencePanel(s)));
    }
    if (busy) for (const b of screen.querySelectorAll('button')) if (b.textContent !== 'Sair') b.disabled = true;
    let modal: HTMLDialogElement | null = null;
    if (objectiveNotice) {
      const notice = objectiveNotice;
      modal = el('dialog', undefined, 'lab-objective-dialog');
      const title = el('h2', notice.code === 'objective_unsupported' ? 'Objetivo sem referência suficiente' : 'Perguntas não validadas');
      title.id = 'lab-objective-dialog-title';
      const message = el('p', notice.message);
      message.id = 'lab-objective-dialog-message';
      modal.setAttribute('aria-labelledby', title.id);
      modal.setAttribute('aria-describedby', message.id);
      const dialog = modal;
      dialog.append(title, el('strong', 'Objetivo: ' + objective.trim()), message,
        el('p', 'Você pode revisar o objetivo ou selecionar outra disciplina. Nenhuma pergunta foi oferecida.'),
        action('Revisar objetivo', () => dialog.close(), true));
      dialog.addEventListener('close', () => {
        objectiveNotice = null;
        root.querySelector<HTMLTextAreaElement>('#lab-objective')?.focus();
      });
      screen.append(dialog);
    }
    root.replaceChildren(screen);
    modal?.showModal();
  }
  await refreshSaved(); draw();
}

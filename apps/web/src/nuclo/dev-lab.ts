import { appendInline, assistantMessage } from './answer';
import { ApiError, createApi } from './client';
import { labText, readLabLanguage, saveLabLanguage, type LabLanguage, type LabTextKey } from './dev-lab-locales';
import './dev-lab.css';

type Mode = 'demo' | 'live';
type Question = { id: string; question: string; objective: string; source: string; source_excerpt: string; intended_dok: number | null; rationale: string; grounding_quote?: string };
type Evidence = { kind: 'gap' | 'reach'; quote: string; observation: string; episode: number; status: string };
type Event = { kind: string; at: number; episode: number; value?: string };
type LabSession = {
  id: string; subject: string; mode: Mode; language?: LabLanguage; objective: string; protocol: string; model: string;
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
  let language: LabLanguage = 'pt-BR';
  try { language = readLabLanguage(localStorage); } catch { /* Storage may be disabled. */ }
  const t = (key: LabTextKey) => labText(language, key);
  const loading = el('div', t('loading'), 'lab-shell');
  root.replaceChildren(loading);
  let capability: Capability;
  try {
    capability = await api.json<Capability>(endpoint + '/capabilities');
  } catch {
    root.replaceChildren(append(el('main', undefined, 'lab-shell'), el('h1', t('restricted')),
      el('p', t('unavailable')), action(t('returnLogin'), logout, true)));
    return;
  }
  let session: LabSession | null = null;
  let saved: Saved[] = [];
  let mode: Mode = 'demo';
  let liveSubject = capability.live_subjects[0] ?? '';
  let objective = '';
  let draft = '';
  let error: unknown = null;
  let objectiveNotice: { message: string; code: string } | null = null;
  let busy = false;
  async function refreshSaved() {
    try { saved = await api.json<Saved[]>(endpoint + '/sessions'); }
    catch { saved = []; }
  }
  async function refreshCorpora() {
    if (busy) return;
    busy = true; error = null; draw();
    try {
      capability = await api.json<Capability>(endpoint + '/capabilities');
      if (!capability.live_subjects.includes(liveSubject)) liveSubject = capability.live_subjects[0] ?? '';
    } catch (e) {
      capability = { ...capability, live_subjects: [], live_available: false };
      liveSubject = '';
      error = e;
    } finally { busy = false; draw(); }
  }
  async function run(operation: () => Promise<LabSession>) {
    if (busy) return;
    busy = true; error = null; objectiveNotice = null; draw();
    try { session = await operation(); await refreshSaved(); }
    catch (e) {
      if (e instanceof ApiError && e.status === 422 &&
          (e.code === 'objective_unsupported' || e.code === 'objective_unverified')) {
        objectiveNotice = { code: e.code, message: e.message };
      } else error = e;
    }
    finally { busy = false; draw(); }
  }
  function send(text = draft.trim()) {
    if (!text || !session) return;
    const id = session.id;
    draft = '';
    void run(async () => {
      try { return await api.json<LabSession>(endpoint + '/sessions/' + id + '/message', { text, language }); }
      catch (e) { draft = text; throw e; }
    });
  }
  function post(suffix: string, data: object) {
    const id = session?.id;
    if (!id) return;
    void run(() => api.json<LabSession>(endpoint + '/sessions/' + id + suffix, data));
  }
  function subjectTitle(name: string, mode: Mode) {
    return mode === 'demo' ? t('demoSubject') : words(name);
  }
  function displayError(value: unknown) {
    if (language === 'pt-BR') return value instanceof Error ? value.message : String(value);
    if (value instanceof ApiError) {
      const keys: Record<number, LabTextKey> = { 401: 'errorAuth', 403: 'errorAuth', 404: 'errorNotFound',
        409: 'errorConflict', 422: 'errorUnprocessable', 502: 'errorProvider', 503: 'errorUnavailable', 504: 'errorTimeout' };
      return t(keys[value.status] ?? 'errorGeneric') + ' (HTTP ' + value.status + ')';
    }
    return t('errorGeneric');
  }
  function header() {
    const picker = el('select');
    picker.id = 'lab-language';
    picker.setAttribute('aria-label', t('language'));
    picker.title = t('languageHint');
    for (const [value, label] of [['pt-BR', 'Português (PT)'], ['en', 'English (EN)']] as const) {
      const option = el('option', label); option.value = value; picker.append(option);
    }
    picker.value = language;
    picker.disabled = busy;
    picker.addEventListener('change', () => {
      language = picker.value === 'en' ? 'en' : 'pt-BR';
      try { saveLabLanguage(localStorage, language); } catch { /* Storage may be disabled. */ }
      draw();
      root.querySelector<HTMLSelectElement>('#lab-language')?.focus();
    });
    const label = el('label', t('language')); label.htmlFor = picker.id;
    const docs = el('a', language === 'en' ? 'Research docs (PT)' : 'Arquitetura e literatura', 'lab-button');
    docs.href = '/pesquisa/index.html';
    docs.target = '_blank';
    docs.rel = 'noopener noreferrer';
    const exit = action(t('logout'), logout);
    exit.dataset.labLogout = 'true';
    return append(el('header', undefined, 'lab-header'),
      append(el('div'), el('strong', 'LumIA'), el('span', t('subtitle'))),
      append(el('div', undefined, 'lab-header-actions'), docs, append(el('div', undefined, 'lab-language'), label, picker), exit));
  }
  function setup() {
    const modePicker = el('div', undefined, 'lab-mode-switch');
    modePicker.setAttribute('role', 'group');
    modePicker.setAttribute('aria-label', t('modeLabel'));
    for (const [value, title] of [['demo', t('demoMode')], ['live', t('liveMode')]] as const) {
      const button = action(title, () => {
        mode = value; error = null;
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
      const o = el('option', subjectTitle(name, mode)); o.value = name; options.append(o);
    }
    if (mode === 'live' && !capability.live_subjects.length) {
      const o = el('option', t('noCorpus')); o.value = ''; options.append(o);
    }
    options.value = subject;
    options.disabled = mode === 'demo' || !capability.live_subjects.length;
    options.addEventListener('change', () => { liveSubject = options.value; draw(); });
    const goal = el('textarea');
    goal.id = 'lab-objective'; goal.value = objective; goal.rows = 3;
    goal.placeholder = t('goalPlaceholder');
    goal.addEventListener('input', () => { objective = goal.value; });
    const subjectLabel = el('label', t('subject')); subjectLabel.htmlFor = options.id;
    const goalLabel = el('label', t('goalLabel')); goalLabel.htmlFor = goal.id;
    const start = action(busy ? t('generating') : mode === 'live' ? t('generateLive') : t('generateDemo'), () => {
      void run(() => api.json<LabSession>(endpoint + '/sessions', { subject, objective, mode, language }));
    }, true);
    start.disabled = busy || (mode === 'live' && (!capability.live_available || !liveSubject));
    const status = mode === 'demo' ? t('demoStatus')
      : !capability.live_subjects.length ? t('noCorpusStatus')
      : !capability.live_available ? t('noKeyStatus')
      : t('liveStatus');
    const panel = append(el('section', undefined, 'lab-card lab-setup'), el('h1', t('setupTitle')),
      el('p', t('setupDescription')),
      modePicker,
      subjectLabel, options);
    if (mode === 'live') panel.append(action(t('refresh'), () => { void refreshCorpora(); }));
    panel.append(goalLabel, goal,
      el('p', status, 'lab-muted'), start);
    if (saved.length) {
      const recent = append(el('section', undefined, 'lab-card'), el('h2', t('recent')));
      for (const item of saved) recent.append(action(subjectTitle(item.subject, item.mode) + ' · ' + new Date(item.updated * 1000).toLocaleString(language === 'en' ? 'en-US' : 'pt-BR'), () => {
        void run(() => api.json<LabSession>(endpoint + '/sessions/' + item.id));
      }));
      panel.append(recent);
    }
    return panel;
  }
  function suggestions(s: LabSession) {
    const panel = append(el('section', undefined, 'lab-card'), el('h2', t('startingTitle')),
      el('p', t('startingDescription')));
    if (s.objective.trim()) panel.append(el('p', t('goalPrefix') + s.objective, 'lab-muted'));
    for (const q of s.questions) {
      const b = action('', () => post('/select', { question_id: q.id, language }));
      appendInline(b, q.question);
      b.classList.add('lab-question');
      b.append(el('small', q.source + t('dokPrefix') + (q.intended_dok ?? t('undefined')) + t('notValidatedSuffix')));
      panel.append(b);
    }
    panel.append(action(t('free'), () => post('/free', {}), true));
    return panel;
  }
  const feedbackKeys = { resolved: 'feedbackResolved', partial: 'feedbackPartial',
    unresolved: 'feedbackUnresolved', skipped: 'feedbackSkipped' } as const;
  function feedbackLabel(value: string) {
    const key = feedbackKeys[value as keyof typeof feedbackKeys];
    return key ? t(key) : value;
  }
  const eventKeys: Record<string, LabTextKey> = {
    offer: 'eventOffer', selected: 'eventSelected', free_chat: 'eventFree', student_turn: 'eventStudent',
    new_topic: 'eventNewTopic', resolution_offered: 'eventResolutionOffered',
    resolution_dismissed_by_message: 'eventResolutionDismissed', resolution_feedback: 'eventResolutionFeedback',
  };
  function conversation(s: LabSession) {
    const panel = append(el('section', undefined, 'lab-card lab-chat'), el('h2', t('chat')));
    const messages = el('div', undefined, 'lab-messages');
    messages.setAttribute('aria-live', 'polite');
    if (!s.messages.length) messages.append(el('p', t('startChat'), 'lab-muted'));
    for (const m of s.messages) {
      messages.append(append(el('article', undefined, 'lab-bubble ' + m.role),
        el('small', m.role === 'assistant' ? 'LumIA' : m.role === 'suggested' ? t('suggested') : t('you')),
        m.role === 'user' ? el('p', m.content) : assistantMessage(m.content)));
    }
    panel.append(messages);
    if (busy) panel.append(el('p', t('processing'), 'lab-muted'));
    const input = el('textarea');
    input.rows = 3; input.placeholder = t('draftPlaceholder'); input.value = draft;
    input.setAttribute('aria-label', t('draftAria')); input.disabled = busy;
    input.addEventListener('input', () => { draft = input.value; });
    input.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) { e.preventDefault(); send(); } });
    const sendBtn = action(t('send'), () => send(), true); sendBtn.disabled = busy;
    panel.append(append(el('div', undefined, 'lab-composer'), input, sendBtn));
    if (s.mode === 'demo') {
      panel.append(append(el('div', undefined, 'lab-fixture'), el('small', t('fixture')),
        action(t('simulateGap'), () => send(t('gapSample'))),
        action(t('simulateReach'), () => send(t('reachSample')))));
    }
    if (s.resolution_open) {
      const pop = el('div', undefined, 'lab-resolution');
      pop.setAttribute('role', 'dialog'); pop.setAttribute('aria-label', t('resolutionAria'));
      pop.append(el('h3', t('resolutionTitle')), el('p', t('resolutionNote')));
      for (const value of Object.keys(feedbackKeys)) {
        pop.append(action(feedbackLabel(value), () => post('/resolution', { value }), value === 'resolved'));
      }
      panel.append(pop);
    }
    return panel;
  }
  function evidencePanel(s: LabSession) {
    const panel = append(el('aside', undefined, 'lab-card lab-evidence'), el('h2', t('observations')),
      el('p', s.mode === 'demo' ? t('demoEvidence') : t('liveEvidence'), 'lab-muted'));
    const q = s.questions.find(item => item.id === s.selected);
    panel.append(el('h3', t('intendedDok')), el('p', q?.intended_dok ? 'DOK ' + q.intended_dok + t('notValidated') : t('unknownDok')));
    if (q) {
      const details = append(el('details'), el('summary', t('material')), el('p', q.source), el('blockquote', q.source_excerpt), el('p', q.rationale));
      if (q.grounding_quote) details.append(el('h3', t('grounding')), el('blockquote', q.grounding_quote));
      panel.append(details);
    }
    for (const [kind, label] of [['gap', t('gaps')], ['reach', t('reach')]] as const) {
      panel.append(el('h3', label));
      const entries = s.evidence.filter(e => e.kind === kind);
      if (!entries.length) panel.append(el('p', t('noEvidence'), 'lab-muted'));
      for (const item of entries) panel.append(append(el('div', undefined, 'lab-observation'), el('q', item.quote), el('p', item.observation)));
    }
    panel.append(el('h3', t('classification')), el('p', s.classification === 'insufficient_evidence'
      ? t('abstention') : s.mode === 'demo' ? t('demoClassification') : t('pendingValidation')));
    panel.append(el('h3', t('engagement')), el('p', s.events.filter(e => e.kind === 'student_turn').length + t('turns')));
    panel.append(el('h3', t('resolution')), el('p', s.resolution ? feedbackLabel(s.resolution) : t('noFeedback')));
    const events = append(el('details'), el('summary', t('events') + s.events.length + ')'));
    for (const evt of s.events) events.append(el('p', (eventKeys[evt.kind] ? t(eventKeys[evt.kind]) : evt.kind) + (evt.value ? ': ' + feedbackLabel(evt.value) : '') + t('topic') + evt.episode));
    panel.append(events); return panel;
  }
  function draw() {
    const screen = append(el('main', undefined, 'lab-shell'), header());
    screen.lang = language;
    if (error) { const notice = el('p', displayError(error), 'lab-error'); notice.setAttribute('role', 'alert'); screen.append(notice); }
    if (!session) screen.append(setup());
    else {
      const s = session;
      const reset = action(t('newSession'), () => { session = null; mode = 'demo'; error = null; draft = ''; draw(); });
      reset.disabled = busy;
      screen.append(append(el('div', undefined, 'lab-title'), append(el('div'), el('h1', subjectTitle(s.subject, s.mode)),
        el('p', s.mode === 'demo' ? t('demoTitle') : t('liveTitle') + s.model)), reset));
      screen.append(append(el('div', undefined, 'lab-layout'), s.selected === null ? suggestions(s) : conversation(s), evidencePanel(s)));
    }
    if (busy) for (const b of screen.querySelectorAll('button')) if (!b.dataset.labLogout) b.disabled = true;
    let modal: HTMLDialogElement | null = null;
    if (objectiveNotice) {
      const notice = objectiveNotice;
      modal = el('dialog', undefined, 'lab-objective-dialog');
      const title = el('h2', notice.code === 'objective_unsupported' ? t('unsupportedTitle') : t('unverifiedTitle'));
      title.id = 'lab-objective-dialog-title';
      const message = el('p', language === 'pt-BR' ? notice.message : t(notice.code === 'objective_unsupported' ? 'unsupportedMessage' : 'unverifiedMessage'));
      message.id = 'lab-objective-dialog-message';
      modal.setAttribute('aria-labelledby', title.id);
      modal.setAttribute('aria-describedby', message.id);
      const dialog = modal;
      dialog.append(title, el('strong', t('goalPrefix') + objective.trim()), message,
        el('p', t('objectiveDialogNote')),
        action(t('reviewObjective'), () => dialog.close(), true));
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

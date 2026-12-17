import type { GuidedQuestion } from './contracts';
import { client, download } from './api';
import { subjectLabel } from './data';
import { uploadDestinations, foldSearch, type UploadDestination } from './subject-management';
import { downloadAggregateReport } from './aggregate-report';
import { appendUploadFiles, clearUploadFields, missingRequiredUpload, upload } from './upload';
import type { AnalyticsDashboard, AnalyticsSubject, SubjectAnalytics, BenchmarkReport, BenchmarkRunList, BenchmarkComparison } from './contracts';

export type Workspace = 'analytics' | 'suggestions' | 'benchmark' | 'admin' | 'backoffice' | 'sigaa-sync';

export const workspaces: Record<Workspace, [string, string]> = {
  analytics: ['Analytics', 'Acompanhe interações, temas e níveis de profundidade por disciplina.'],
  suggestions: ['Intervenções', 'Analise e registre decisões sobre sugestões pedagógicas.'],
  benchmark: ['Benchmark DOK', 'Consulte e compare execuções de avaliação do classificador.'],
  admin: ['Administração', 'Gerencie materiais compartilhados e limites de uso.'],
  backoffice: ['Backoffice', 'Consulte os indicadores operacionais da LumIA.'],
  'sigaa-sync': ['Sincronização SIGAA', 'Acompanhe a importação dos materiais acadêmicos.'],
};

type NodeSpec = ReturnType<typeof div>;
type Data = Record<string, unknown>;

function card(title: string, ...children: NodeSpec[]) {
  return div({ className: 'workspace-card' }, h2(title), ...children);
}

function show(value: unknown): string {
  if (value == null) return '—';
  if (typeof value === 'boolean') return value ? 'Sim' : 'Não';
  return typeof value === 'number' ? value.toLocaleString('pt-BR', { maximumFractionDigits: 4 }) : String(value);
}

function facts(data: Data): NodeSpec {
  return div({ className: 'workspace-facts' }, ...Object.entries(data).map(([key, value]) => {
    const label = key.replace(/_/g, ' ');
    if (Array.isArray(value)) {
      return div(strong(label), ...value.map(item => typeof item === 'object' && item !== null ? facts(item) : p(show(item))));
    }
    return div(strong(label), typeof value === 'object' && value !== null ? facts(value as Data) : p(show(value)));
  }));
}

function tableRows<T>(columns: [string, (item: T) => unknown][], rows: T[]) {
  if (!rows.length) return div({ className: 'empty' }, 'Nenhum registro encontrado.');
  return div({ className: 'workspace-table' }, tableElement(columns, rows));
}

function tableElement<T>(columns: [string, (item: T) => unknown][], rows: T[]) {
  const grid = document.createElement('table');
  const heading = grid.createTHead().insertRow();
  for (const [label] of columns) {
    const cell = document.createElement('th');
    cell.scope = 'col';
    cell.textContent = label;
    heading.append(cell);
  }
  const body = grid.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const [, read] of columns) line.insertCell().textContent = show(read(row));
  }
  return grid;
}

function selectField(name: string, title: string, choices: [string, string][], selected?: string) {
  return label(title, select({ name, required: true },
    ...choices.map(([value, text]) => option({ value, selected: value === selected }, text))));
}

const periods: [string, string][] = [['7', '7 dias'], ['30', '30 dias'], ['90', '90 dias']];
const field = (name: string, title: string, type = 'text') =>
  label(title, input({ name, type, required: true, autocomplete: type === 'password' ? 'current-password' : undefined, min: type === 'number' ? '1' : undefined }));
const string = (data: FormData, name: string) => String(data.get(name) ?? '');
const segment = encodeURIComponent;

function action(title: string, fields: NodeSpec[], submit: (data: FormData) => Promise<void>) {
  let status = '';
  let busy = false;
  return form({ className: 'workspace-form', onSubmit: async event => {
    event.preventDefault();
    const formElement = event.currentTarget;
    const missingUpload = missingRequiredUpload(formElement);
    if (missingUpload) {
      status = missingUpload;
      update();
      return;
    }
    const data = new FormData(formElement);
    appendUploadFiles(formElement, data);
    if (busy) return;
    busy = true;
    status = 'Aguarde…'; update();
    try {
      await submit(data);
      status = 'Concluído.';
      clearUploadFields(formElement);
    } catch (error) {
      status = error instanceof Error ? error.message : 'Não foi possível concluir.';
    } finally {
      for (const secret of formElement.querySelectorAll<HTMLInputElement>('input[type=password]')) secret.value = '';
      busy = false;
      update();
    }
  } }, ...fields, button({ className: 'primary-button', type: 'submit', disabled: () => busy }, title),
    p({ role: 'status', className: 'workspace-feedback' }, () => status));
}

function results() {
  let children: NodeSpec[] = [];
  return {
    view: div(list(() => children, child => child)),
    replaceChildren(...nodes: NodeSpec[]) { children = nodes; },
    append(...nodes: NodeSpec[]) { children = [...children, ...nodes]; },
  };
}

function subjectCaption(subject: AnalyticsSubject) {
  return [subject.sigaa_code, subject.class_section ? `Turma ${subject.class_section}` : null].filter(Boolean).join(' · ');
}

function statistic(label: string, value: unknown, note?: string) {
  return div({ className: 'metric-card' }, span(label), strong(show(value)), note ? small(note) : span());
}

function barRows(rows: { label: string; count: number; note?: string }[]) {
  const max = Math.max(1, ...rows.map(row => row.count));
  if (!rows.length) return p({ className: 'empty-small' }, 'Ainda não há dados para este período.');
  return div({ className: 'analytics-bars' }, ...rows.map(row => div({ className: 'analytics-bar-row' },
    div({ className: 'analytics-bar-label' }, span(row.label), strong(show(row.count))),
    div({ className: 'analytics-bar-track', 'aria-hidden': 'true' }, div({ className: 'analytics-bar-fill', style: { width: `${Math.max(0, row.count / max * 100)}%` } })),
    row.note ? small(row.note) : span())));
}

function guidedCatalog(ref: string) {
  const output = results();
  let status = '';
  let busy = false;
  async function refresh() {
    try {
      const data = await client.json<{ questions: GuidedQuestion[] }>('/guided/catalog/' + segment(ref));
      output.replaceChildren(...data.questions.map(question => div({ className: 'workspace-entry' },
        strong(question.question), p(question.material), ...(question.follow_up ? [p('Atividade opcional: ' + question.follow_up)] : []),
        button({ className: 'link-button', onClick: async () => {
          try {
            await client.json('/guided/catalog/' + segment(ref) + '/' + segment(question.id), undefined, { method: 'DELETE' });
            await refresh();
          } catch (error) { status = String(error); update(); }
        } }, 'Desativar'))));
      if (!data.questions.length) output.replaceChildren(p('Nenhuma pergunta publicada nesta turma.'));
    } catch (error) { status = error instanceof Error ? error.message : String(error); }
    update();
  }
  return div({ onMount: () => void refresh() }, card('Perguntas orientadoras',
    p('Cadastre perguntas revisadas pelo docente com a referência do material. A atividade de acompanhamento é opcional e não recebe nota automática.'),
    form({ className: 'workspace-form guided-author', onSubmit: async event => {
      event.preventDefault();
      if (busy) return;
      busy = true; status = ''; update();
      const element = event.currentTarget;
      const data = new FormData(element);
      try {
        await client.json('/guided/catalog/' + segment(ref), { question: String(data.get('question')), material: String(data.get('material')), follow_up: String(data.get('follow_up')) });
        element.reset(); status = 'Pergunta publicada.'; await refresh();
      } catch (error) { status = error instanceof Error ? error.message : String(error); }
      finally { busy = false; update(); }
    } }, label('Pergunta', textarea({ name: 'question', required: true, maxLength: 1000 })),
      label('Referência do material', input({ name: 'material', required: true, maxLength: 500 })),
      label('Atividade de acompanhamento (opcional)', textarea({ name: 'follow_up', maxLength: 1000 })),
      button({ type: 'submit', className: 'primary-button', disabled: () => busy }, 'Publicar pergunta')),
    p({ role: 'status' }, () => status), output.view));
}

function analytics() {
  const output = results();
  const detail = results();
  let dashboard: AnalyticsDashboard | null = null;
  let period = '30';
  let selected = '';
  let dashboardBusy = false;
  let detailBusy = false;
  let dashboardError = '';
  let detailError = '';
  let generation = 0;
  let selection = 0;

  async function loadSubject(ref: string) {
    if (!ref || !dashboard?.subjects.some(subject => subject.subject_ref === ref)) return;
    selected = ref;
    const request = ++selection;
    const window = period;
    detailBusy = true; detailError = ''; detail.replaceChildren(); update();
    try {
      const report = await client.json<SubjectAnalytics>('/analytics/subjects/' + segment(ref) + '?period=' + window);
      if (request !== selection || window !== period) return;
      const evidence = report.evidence_summary;
      const engagement = report.engagement;
      const levels = [1, 2, 3, 4].map(level => ({ label: `DOK ${level}`, count: report.dok_distribution?.[String(level)] ?? 0 }));
      const themes = [...report.themes].sort((a, b) => b.count - a.count);
      const last = [...report.dok_timeline].slice(-14);
      detail.replaceChildren(
        card(subjectLabel(report.subject.display_name), p({ className: 'workspace-muted' }, subjectCaption(report.subject) || 'Resumo coletivo da disciplina'),
          div({ className: 'metric-grid' }, statistic('Interações acadêmicas', report.academic_interactions),
            statistic('Estudantes com interações', report.students),
            statistic('DOK mais frequente', report.dominant_dok_level ?? '—', 'Demanda classificada, não domínio individual')),
          button({ type: 'button', className: 'link-button', onClick: () => downloadAggregateReport(report) }, 'Baixar relatório agregado')),
        div({ className: 'analytics-columns' },
          card('Temas com maior incidência', barRows(themes.slice(0, 8).map(theme => ({ label: theme.theme, count: theme.count }))),
            p({ className: 'workspace-muted' }, 'Ocorrências de interações, não quantidade de estudantes com dificuldade.')),
          card('Distribuição da demanda cognitiva', barRows(levels),
            p({ className: 'workspace-muted' }, 'As classificações atuais incluem solicitações sem demonstração de raciocínio; não representam proficiência.'))),
        card('Atividade recente', barRows(last.map(item => ({ label: item.date, count: item.academic_interactions }))),
          p({ className: 'workspace-muted' }, 'Até 14 datas com dados no período selecionado.')),
        card('Evidências cognitivas · amostra recente', div({ className: 'metric-grid' },
          statistic('Interações na amostra', evidence?.entries ?? '—'), statistic('Com análise de evidência', evidence?.analyzed ?? '—'),
          statistic('Evidência insuficiente', evidence?.insufficient ?? '—'), statistic('Sem avaliação registrada', evidence?.unclassified ?? '—')),
          p({ className: 'workspace-muted' }, 'A API retorna até 30 interações recentes. Estes números não descrevem toda a turma.')),
        card('Participação na orientação', ...(engagement ? [
          div({ className: 'metric-grid' }, statistic('Sessões com orientação', engagement.offered),
            statistic('Perguntas selecionadas', engagement.selected),
            statistic('Taxa de seleção', engagement.selection_rate == null ? '—' : Math.round(engagement.selection_rate * 100) + '%'),
            statistic('Estudantes participantes', engagement.participants),
            statistic('Participantes com 2+ sessões', engagement.returning_participants),
            statistic('Respostas geradas', engagement.answered),
            statistic('Dúvidas resolvidas (autorrelato)', engagement.resolved),
            statistic('Dúvidas não resolvidas', engagement.unresolved),
            statistic('Chat aberto', engagement.fallback),
            statistic('Atividades oferecidas', engagement.assessment_offered),
            statistic('Atividades respondidas', engagement.assessment_completed),
            statistic('Taxa de resposta à atividade', engagement.assessment_completion_rate == null ? '—' : Math.round(engagement.assessment_completion_rate * 100) + '%'),
            statistic('Atividades dispensadas', engagement.assessment_skipped),
            statistic('Sem resposta à atividade', engagement.assessment_no_response),
            statistic('Evidência insuficiente (atividade sem resposta)', engagement.assessment_insufficient_evidence)),
          p({ className: 'workspace-muted' }, 'Sessões iniciadas no período. Participação observável, não interesse intrínseco nem proficiência. Respostas às atividades não são avaliadas automaticamente.')
        ] : [p('Indicadores indisponíveis.') ])),
        guidedCatalog(ref),
        card('Apoio à próxima aula', ...(themes.length
          ? [p('Revise os temas mais recorrentes e considere retomar ou aprofundar os conteúdos com a turma.'),
             ...themes.slice(0, 3).map(theme => div({ className: 'workspace-entry' }, strong(theme.theme), p(`${theme.count} interações no período`)))]
          : [p('Ainda não há interações suficientes para identificar temas recorrentes.')]),
          a({ href: '/suggestions', className: 'link-button' }, 'Consultar intervenções pedagógicas')),
      );
    } catch (error) {
      if (request === selection) detailError = error instanceof Error ? error.message : 'Não foi possível consultar a disciplina.';
    } finally {
      if (request === selection) { detailBusy = false; update(); }
    }
  }

  async function loadDashboard() {
    const request = ++generation;
    ++selection;
    const window = period;
    dashboardBusy = true; detailBusy = false; dashboardError = ''; detailError = '';
    dashboard = null; detail.replaceChildren(); output.replaceChildren(); update();
    try {
      const data = await client.json<AnalyticsDashboard>('/analytics/dashboard?period=' + window);
      if (request !== generation) return;
      dashboard = data;
      if (!data.subjects.some(subject => subject.subject_ref === selected)) selected = '';
      output.replaceChildren(
        div({ className: 'metric-grid' }, statistic('Disciplinas', data.totals.subjects),
          statistic('Estudantes com interações', data.totals.students), statistic('Interações acadêmicas', data.totals.academic_interactions)),
        card('Disciplinas', ...(data.subjects.length ? [div({ className: 'analytics-subjects' },
          ...data.subjects.map(subject => button({ type: 'button', className: () => 'analytics-subject' + (selected === subject.subject_ref ? ' selected' : ''),
            'aria-pressed': () => selected === subject.subject_ref ? 'true' : 'false', onClick: () => void loadSubject(subject.subject_ref) },
            strong(subjectLabel(subject.display_name)), small(subjectCaption(subject) || 'Disciplina'),
            span(`${show(subject.academic_interactions ?? 0)} interações · ${show(subject.students ?? 0)} estudantes`))))]
          : [p('Nenhuma disciplina autorizada disponível.')])));
      if (data.subjects.length) void loadSubject(selected || data.subjects[0].subject_ref);
    } catch (error) {
      if (request === generation) dashboardError = error instanceof Error ? error.message : 'Não foi possível carregar os indicadores.';
    } finally {
      if (request === generation) { dashboardBusy = false; update(); }
    }
  }

  return div({ onMount: () => { void loadDashboard(); }, onDestroy: () => { ++generation; ++selection; } },
    div({ className: 'workspace-toolbar' }, label('Período', select({ 'aria-label': 'Período', value: () => period, onChange: event => {
      period = event.currentTarget.value; void loadDashboard();
    } }, ...periods.map(([value, text]) => option({ value }, text)))),
      button({ className: 'primary-button', disabled: () => dashboardBusy, onClick: () => void loadDashboard() }, 'Atualizar indicadores')),
    when(() => dashboardBusy, p({ role: 'status', className: 'empty-small' }, 'Carregando indicadores…')),
    when(() => Boolean(dashboardError), p({ role: 'alert', className: 'notice error' }, () => dashboardError)),
    output.view,
    when(() => detailBusy, p({ role: 'status', className: 'empty-small' }, 'Carregando disciplina…')),
    when(() => Boolean(detailError), div({ role: 'alert', className: 'notice error' }, p(() => detailError),
      button({ className: 'link-button', onClick: () => void loadSubject(selected) }, 'Tentar novamente'))), detail.view);
}

interface Suggestion {
  id: string;
  title: string;
  prompt: string;
  reason: string;
  priority: string;
  teacher_decision: string;
  resources: { title: string; description: string; url: string; content: string }[];
}

function suggestions() {
  const output = results();
  return div(action('Buscar intervenções', [selectField('period', 'Período', periods, '30')], async data => {
    const result = await client.json<{ subjects: { subject: string; suggestions: Suggestion[] }[] }>(
      '/admin/analytics/innovation?period=' + string(data, 'period'));
    output.replaceChildren(...result.subjects.map(item => card(subjectLabel(item.subject),
      ...item.suggestions.map(suggestion => {
        let decision = suggestion.teacher_decision;
        return div({ className: 'workspace-entry' }, h3(suggestion.title), p('Prioridade ' + suggestion.priority),
          p(suggestion.prompt), p(suggestion.reason),
          ...suggestion.resources.map(resource => details(summary(resource.title), p(resource.description), p(resource.content), p(resource.url))),
          p(() => 'Decisão atual: ' + decision), action('Registrar decisão', [selectField('decision', 'Decisão', [['aceitar', 'Aceitar'], ['recusar', 'Recusar']])], async values => {
            const selected = string(values, 'decision');
            await client.json('/admin/analytics/innovation/decision', {
              suggestion_id: suggestion.id, subject: item.subject, decision: selected,
            });
            decision = selected;
          }));
      }))));
    if (!result.subjects.length) output.append(p('Nenhuma intervenção encontrada para o período.'));
  }), output.view);
}

function benchmark() {
  const base = '/api/benchmark/runs';
  const choices = results();
  const output = results();
  async function report(id: string) {
    const data = await client.json<BenchmarkReport>(base + '/' + segment(id));
    output.replaceChildren(card('Execução', facts({ Modelo: data.run.model, Versão: data.run.benchmark_version, ID: data.run.run_id })),
      card('Métricas e matriz de confusão', facts({ ...data.metrics })),
      card('Análise de erros', facts({ ...data.error_analysis })),
      card('Casos avaliados', div(...data.results.map(row => details(summary(row.case_id + ' · ' + row.question),
        facts({ Esperado: row.expected_dok, Previsto: row.predicted_dok, Confiança: row.confidence,
          Comparação: row.comparison, Justificativa: row.rationale, Rastreio: row.trace_id }))))));
  }
  return div(action('Listar execuções', [], async () => {
    const data = await client.json<BenchmarkRunList>(base);
    const runs: [string, string][] = data.runs.map(run => [run.run_id, run.run_id + ' · ' + run.model]);
    choices.replaceChildren();
    if (!runs.length) {
      choices.append(p('O histórico de execuções está vazio.'));
      await report('latest');
      return;
    }
    choices.append(action('Consultar execução', [selectField('run', 'Execução', runs)], values => report(string(values, 'run'))));
    if (runs.length > 1) choices.append(action('Comparar execuções', [
      selectField('base', 'Base', runs), selectField('candidate', 'Candidata', runs, runs[1][0]),
    ], async values => {
      const query = new URLSearchParams({ base_run_id: string(values, 'base'), candidate_run_id: string(values, 'candidate') });
      const data = await client.json<BenchmarkComparison>(base + '/compare?' + query);
      output.replaceChildren(card('Comparação', facts(data.metric_deltas)), card('Casos com alterações',
        tableRows([['Caso', row => row.case_id], ['DOK base', row => row.base_predicted_dok], ['DOK candidato', row => row.candidate_predicted_dok]], data.changed_cases)));
    }));
    await report('latest');
  }), action('Baixar relatório mais recente', [], () => download('/api/benchmark/reports/latest', 'benchmark_report.json')), choices.view, output.view);
}

interface FileEntry { name?: string; nome?: string; file_type?: string; tipo?: string; url?: string; compartilhado?: boolean }
interface Course { course_id: string; course_name: string; files: FileEntry[] }
interface TokenLimit { user_id: string; daily_limit: number; usage_today: number }
export function files(entries: FileEntry[]) {
  return tableRows([['Arquivo', row => row.nome ?? row.name], ['Tipo', row => row.tipo ?? row.file_type], ['Origem', row => row.compartilhado == null ? '—' : row.compartilhado ? 'Compartilhado' : 'Individual']], entries);
}

function admin() {
  const materialOutput = results();
  const materialActions = results();
  const tokenOutput = results();
  let destinations: UploadDestination[] = [];
  let selected: UploadDestination | undefined;
  let catalogStatus = '';
  let catalogBusy = false;
  let search = '';
  let filesStatus = '';
  let selection = 0;
  let catalogGeneration = 0;
  let fileGeneration = 0;
  let savedNotice = '';
  const credentials = () => [field('admin_user', 'Usuário administrativo'), field('admin_pass', 'Senha administrativa', 'password')];
  function adminHeaders(values: FormData) {
    return { 'X-Admin-User': string(values, 'admin_user'), 'X-Admin-Pass': string(values, 'admin_pass') };
  }
  async function refreshFiles(destination: UploadDestination, request: number) {
    const fileRequest = ++fileGeneration;
    filesStatus = 'Carregando materiais…'; update();
    try {
      const result = await client.json<{ files: FileEntry[] }>('/admin/subjects/' + segment(destination.courseName) + '/files');
      if (request !== selection || fileRequest !== fileGeneration) return;
      materialOutput.replaceChildren(files(result.files));
      filesStatus = result.files.length === 1 ? '1 arquivo encontrado.' : `${result.files.length} arquivos encontrados.`;
    } catch (error) {
      if (request === selection && fileRequest === fileGeneration) filesStatus = error instanceof Error ? error.message : 'Não foi possível listar os materiais.';
    } finally { if (request === selection && fileRequest === fileGeneration) update(); }
  }
  function choose(destination: UploadDestination) {
    selected = destination;
    const request = ++selection;
    savedNotice = ''; materialOutput.replaceChildren();
    const registerSaved = async () => {
      if (request !== selection) return;
      savedNotice = 'Material salvo. A indexação foi solicitada; sua conclusão ainda não foi confirmada.';
      await refreshFiles(destination, request);
    };
    materialActions.replaceChildren(
      card('Adicionar material', p({ className: 'workspace-muted' }, 'Destino: ' + destination.courseName + '. O upload é compartilhado no corpus desta disciplina.'),
        action('Enviar arquivo', [upload('file', 'Arquivo PDF ou TXT', '.pdf,.txt', { hint: 'PDF ou TXT' })], async data => {
          data.set('course_id', destination.courseId); data.set('course_name', destination.courseName);
          await client.json('/admin/upload-file', undefined, { method: 'POST', body: data }); await registerSaved();
        }),
        action('Importar por URL', [field('url', 'URL do material', 'url')], async data => {
          await client.json('/admin/upload-url', { url: string(data, 'url'), course_id: destination.courseId, course_name: destination.courseName }); await registerSaved();
        }), p({ role: 'status', className: 'workspace-feedback' }, () => savedNotice)),
      card('Materiais existentes', button({ className: 'link-button', onClick: () => void refreshFiles(destination, request) }, 'Atualizar lista'),
        p({ role: 'status', className: 'workspace-muted' }, () => filesStatus), materialOutput.view));
    void refreshFiles(destination, request);
    update();
  }
  async function loadCatalog() {
    const request = ++catalogGeneration;
    ++selection; selected = undefined; destinations = []; materialActions.replaceChildren();
    catalogBusy = true; catalogStatus = 'Carregando disciplinas…'; update();
    try {
      const teacher = sessionStorage.getItem('user_role') === 'teacher';
      const [all, sigaa, authorized] = await Promise.all([
        client.json<{ subjects: string[] }>('/admin/subjects'),
        client.json<{ courses: Course[] }>('/api/sigaa/courses').catch(() => ({ courses: [] })),
        teacher ? client.json<{ subjects: AnalyticsSubject[] }>('/analytics/subjects') : Promise.resolve(undefined),
      ]);
      if (request !== catalogGeneration) return;
      destinations = uploadDestinations(all.subjects, sigaa.courses, authorized?.subjects);
      catalogStatus = destinations.length ? '' : 'Nenhum corpus existente corresponde às disciplinas disponíveis. Verifique o vínculo e a sincronização com o SIGAA.';
    } catch (error) {
      if (request === catalogGeneration) catalogStatus = error instanceof Error ? error.message : 'Não foi possível listar as disciplinas.';
    } finally { if (request === catalogGeneration) { catalogBusy = false; update(); } }
  }
  const visible = () => destinations.filter(destination => foldSearch(`${destination.label} ${destination.courseName} ${destination.courseId}`).includes(foldSearch(search)));
  return div({ onMount: () => { void loadCatalog(); }, onDestroy: () => { ++selection; ++catalogGeneration; } },
    card('Materiais compartilhados', p('Escolha uma disciplina existente antes de enviar ou consultar documentos.'),
      div({ className: 'workspace-toolbar' }, label('Buscar disciplina', input({ type: 'search', 'aria-label': 'Buscar disciplina', placeholder: 'Nome ou código', value: () => search, onInput: event => { search = event.currentTarget.value; update(); } })),
        button({ className: 'primary-button', disabled: () => catalogBusy, onClick: () => void loadCatalog() }, 'Atualizar disciplinas')),
      p({ role: 'status', className: 'workspace-feedback' }, () => catalogStatus),
      div({ className: 'analytics-subjects' }, list(visible, destination => button({ type: 'button', className: () => 'analytics-subject' + (selected?.courseName === destination.courseName ? ' selected' : ''),
        'aria-pressed': () => selected?.courseName === destination.courseName ? 'true' : 'false', onClick: () => choose(destination) },
        strong(destination.label), small(destination.scope), span(destination.courseName)))),
      div(when(() => !catalogBusy && destinations.length > 0 && !visible().length, p('Nenhuma disciplina encontrada para essa busca.')))), materialActions.view,
    card('Administração de limites', div(details(summary('Gerenciar limites de uso'), action('Consultar limites', credentials(), async data => {
      const result = await client.json<{ users: TokenLimit[] }>('/api/admin/users/token-limits', undefined, { headers: adminHeaders(data) });
      tokenOutput.replaceChildren(tableRows([['Usuário', row => row.user_id], ['Limite diário', row => row.daily_limit], ['Uso hoje', row => row.usage_today]], result.users));
    }), tokenOutput.view,
    action('Salvar limite', [...credentials(), field('user_id', 'Conta'), field('daily_limit', 'Limite diário', 'number')], async data => {
      await client.json('/api/admin/users/' + segment(string(data, 'user_id')) + '/token-limit',
        { daily_limit: Number(data.get('daily_limit')) }, { headers: adminHeaders(data) });
    }),
    action('Zerar uso diário', [...credentials(), field('user_id', 'Conta')], async data => {
      await client.json('/api/admin/users/' + segment(string(data, 'user_id')) + '/reset-usage',
        {}, { headers: adminHeaders(data) });
    })))));
}

function backoffice() {
  const output = results();
  return div(action('Atualizar indicadores', [], async () => {
    output.replaceChildren(card('Indicadores do sistema', facts(await client.json<Data>('/admin/backoffice'))));
  }), output.view);
}

function sync(onSynced: () => void) {
  const output = results();
  let timer: ReturnType<typeof setTimeout> | undefined;
  async function refresh() {
    clearTimeout(timer);
    const [status, data] = await Promise.all([
      client.json<Data>('/api/sigaa/sync/status'),
      client.json<{ courses: Course[] }>('/api/sigaa/courses'),
    ]);
    output.replaceChildren(card('Status', facts({
      Estado: status.status, Progresso: status.progress, Mensagem: status.message, Erro: status.error,
    })), ...data.courses.map(course => card(subjectLabel(course.course_name), files(course.files))));
    if (status.status === 'running') {
      timer = setTimeout(() => {
        if (location.pathname !== '/sigaa-sync') return;
        void refresh().catch(error => {
          output.append(p({ role: 'alert' }, error.message));
          update();
        });
      }, 2000);
    } else if (status.status === 'completed') {
      onSynced();
    }
    update();
  }
  return div(sessionStorage.getItem('user_role') === 'teacher' ? p('A importação automática de materiais no SIGAA está disponível para contas discentes.') : action('Iniciar sincronização', [field('password', 'Senha SIGAA', 'password')], async data => {
    const username = sessionStorage.getItem('user_id');
    await client.json('/api/sigaa/sync/start', { user_id: username, username, password: string(data, 'password') });
    await refresh();
  }), action('Atualizar status e materiais', [], refresh), output.view);
}

const screens: Record<Workspace, (onSynced: () => void) => NodeSpec> = {
  analytics, suggestions, benchmark, admin, backoffice, 'sigaa-sync': sync,
};

export function workspace(view: Workspace, onSynced: () => void) {
  const [title, description] = workspaces[view];
  return section({ className: 'view workspace' },
    div({ className: 'page-heading' }, div(div({ className: 'eyebrow' }, 'LUMIA UFPB'), h1(title), p(description))),
    screens[view](onSynced));
}

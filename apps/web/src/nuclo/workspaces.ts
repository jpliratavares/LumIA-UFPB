import { client, download } from './api';
import { subjectLabel } from './data';
import { appendUploadFiles, clearUploadFields, missingRequiredUpload, upload } from './upload';
import type { AnalyticsDashboard, SubjectAnalytics, BenchmarkReport, BenchmarkRunList, BenchmarkComparison } from './contracts';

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

function analytics() {
  const output = results();
  const detail = results();
  const evidenceResults = results();
  async function load(period: string) {
    const data = await client.json<AnalyticsDashboard>('/analytics/dashboard?period=' + period);
    output.replaceChildren(card('Visão geral', facts({
      Disciplinas: data.totals.subjects, Estudantes: data.totals.students,
      Interações: data.totals.academic_interactions, 'DOK dominante': data.totals.dominant_dok_level,
    })));
    detail.replaceChildren();
    if (!data.subjects.length) return;
    const subjects: [string, string][] = data.subjects.map(row => [row.subject_ref, subjectLabel(row.display_name)]);
    output.append(action('Consultar disciplina', [selectField('subject', 'Disciplina', subjects)], async values => {
      const ref = string(values, 'subject');
      const path = '/analytics/subjects/' + segment(ref);
      const report = await client.json<SubjectAnalytics>(path + '?period=' + period);
      const entries = report.question_evidence;
      const analyzed = entries.filter(item => Boolean(item.evidence_sufficiency));
      const insufficient = analyzed.filter(item => item.evidence_sufficiency === 'insufficient').length;
      detail.replaceChildren(
        card(subjectLabel(report.subject.display_name), facts({
          Interações: report.academic_interactions, Estudantes: report.students,
          'Distribuição DOK': report.dok_distribution, 'Progressão cognitiva': report.cognitive_progression,
        }), action('Exportar relatório', [], () => download(path + '/export?period=' + period, 'analytics-' + period + 'd.json'))),
        card('Temas', tableRows([['Tema', row => row.theme], ['Ocorrências', row => row.count], ['DOK médio', row => row.average_dok]], report.themes)),
        card('Evolução por data', tableRows([['Data', row => row.date], ['Interações', row => row.academic_interactions], ['DOK médio', row => row.average_dok]], report.dok_timeline)),
        card('Alertas', div(...report.alerts.map(alert => p(alert.message)))),
        card('Classificação de evidências (amostra recente)', facts({
          'Interações exibidas': entries.length,
          'Com análise de evidência': analyzed.length,
          'Pedidos sem evidência suficiente': insufficient,
          'Registros anteriores sem análise': entries.length - analyzed.length,
        }), p('Estes números descrevem apenas as interações recentes retornadas pela API, não toda a turma.')),
        card('Evidências e metadados',
          action('Filtrar evidências', [selectField('evidence_filter', 'Suficiência', [
            ['all', 'Todas'], ['insufficient', 'Insuficiente'], ['partial_evidence', 'Tentativa observada'],
            ['declared_difficulty', 'Dificuldade declarada'], ['context_dependent', 'Depende do contexto'],
            ['undetermined', 'Indeterminada'], ['unclassified', 'Legado / não classificada'],
          ])], async values => {
            const filter = string(values, 'evidence_filter');
            const filtered = entries.filter(item => filter === 'all' ||
              (filter === 'unclassified' ? !item.evidence_sufficiency : item.evidence_sufficiency === filter));
            evidenceResults.replaceChildren(...filtered.map(item =>
              details(summary(item.question), facts({
                Tema: item.theme, DOK: item.dok_level, Confiança: item.dok_confidence,
                Justificativa: item.dok_rationale, Intenção: item.evidence_intent,
                'Suficiência de evidência': item.evidence_sufficiency,
                'Justificativa da evidência': item.evidence_rationale,
                'Estratégia pedagógica': item.pedagogical_strategy,
                'Versão da avaliação': item.evidence_version,
                'Seletor de contexto': item.dok_context_source,
                'Mensagens de contexto': item.dok_context_messages,
                Fontes: item.rag_sources, 'Modelo classificador': item.dok_classifier_model,
                'Metodologia DOK': item.dok_methodology_version, Rastreio: item.trace_id,
              }))));
            if (!filtered.length) evidenceResults.append(p('Nenhuma interação para este filtro.'));
          }), evidenceResults.view),

      );
    }));
  }
  return div(action('Consultar período', [selectField('period', 'Período', periods, '30')], data => load(string(data, 'period'))), output.view, detail.view);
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

interface FileEntry { name?: string; nome?: string; file_type?: string; tipo?: string; url?: string }
interface Course { course_id: string; course_name: string; files: FileEntry[] }
interface TokenLimit { user_id: string; daily_limit: number; usage_today: number }
export function files(entries: FileEntry[]) {
  return tableRows([['Arquivo', row => row.nome ?? row.name], ['Tipo', row => row.tipo ?? row.file_type]], entries);
}

function admin() {
  const materialOutput = results();
  const tokenOutput = results();
  const courseFields = () => [field('course_id', 'Código da disciplina'), field('course_name', 'Nome da disciplina')];
  const credentials = () => [field('admin_user', 'Usuário administrativo'), field('admin_pass', 'Senha administrativa', 'password')];
  function adminHeaders(values: FormData) {
    return { 'X-Admin-User': string(values, 'admin_user'), 'X-Admin-Pass': string(values, 'admin_pass') };
  }
  return div(card('Materiais compartilhados',
    action('Listar disciplinas', [], async () => {
      const [all, sigaa] = await Promise.all([
        client.json<{ subjects: string[] }>('/admin/subjects'),
        client.json<{ courses: Course[] }>('/api/sigaa/courses'),
      ]);
      materialOutput.replaceChildren(p(all.subjects.map(subjectLabel).join(' · ') || 'Nenhuma disciplina cadastrada.'),
        tableRows([['Código SIGAA', row => row.course_id], ['Disciplina', row => subjectLabel(row.course_name)]], sigaa.courses));
    }),
    action('Consultar arquivos', [field('subject', 'Disciplina')], async data => {
      const result = await client.json<{ files: FileEntry[] }>('/admin/subjects/' + segment(string(data, 'subject')) + '/files');
      materialOutput.replaceChildren(files(result.files));
    }), materialOutput.view,
    action('Enviar arquivo', [...courseFields(), upload('file', 'Arquivo PDF ou TXT', '.pdf,.txt', { hint: 'PDF ou TXT' })], async data => {
      await client.json('/admin/upload-file', undefined, { method: 'POST', body: data });
    }),
    action('Importar por URL', [...courseFields(), field('url', 'URL do arquivo', 'url')], async data => {
      await client.json('/admin/upload-url', { url: string(data, 'url'), course_id: string(data, 'course_id'), course_name: string(data, 'course_name') });
    })),
    card('Limites de uso', action('Consultar limites', credentials(), async data => {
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
    })));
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

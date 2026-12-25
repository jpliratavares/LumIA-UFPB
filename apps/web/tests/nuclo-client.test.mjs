import test from 'node:test';
import assert from 'node:assert/strict';
import { ApiError, createApi } from '../src/nuclo/client.ts';

test('SIGAA login uses the authenticated username and subsequent calls send only JWT', async () => {
  let session = '';
  const api = createApi(() => session, async (path, init) => {
    if (path === '/sigaa/login') {
      assert.equal(init.headers.has('Authorization'), false);
      assert.deepEqual(JSON.parse(init.body), { user_id: 'aluno', username: 'aluno', password: 'senha' });
      return Response.json({ token: 'jwt' });
    }
    assert.equal(path, '/chat/id/message');
    assert.equal(init.headers.get('Authorization'), 'Bearer jwt');
    assert.equal(init.headers.has('X-User-Id'), false);
    assert.deepEqual(JSON.parse(init.body), { message: 'Dúvida' });
    return Response.json({ answer: 'Resposta' });
  });
  session = (await api.login(' aluno ', 'senha')).token;
  assert.equal((await api.json('/chat/id/message', { message: 'Dúvida' })).answer, 'Resposta');
});

test('API surfaces the backend error and rejects HTML returned by the SPA fallback', async () => {
  const denied = createApi(() => 'jwt', async () => Response.json({ detail: 'Acesso restrito' }, { status: 403 }));
  await assert.rejects(denied.json('/analytics/dashboard'), /Acesso restrito/);
  const html = createApi(() => 'jwt', async () => new Response('<html/>', { headers: { 'Content-Type': 'text/html' } }));
  await assert.rejects(html.json('/subjects'), /JSON/);
});

test('API preserves structured objective abstention for the lab popup', async () => {
  const api = createApi(() => 'jwt', async () => Response.json({
    detail: { code: 'objective_unsupported', message: 'Referências insuficientes' },
  }, { status: 422 }));
  await assert.rejects(api.json('/api/dev-lab/sessions', {}), error =>
    error instanceof ApiError && error.status === 422 && error.code === 'objective_unsupported' &&
    error.message === 'Referências insuficientes');
});

test('discipline labels display spaces without changing the source name', async () => {
  const { subjectLabel } = await import('../src/nuclo/data.ts');
  const subject = 'ARQUITETURA_DE_COMPUTADORES_I';
  assert.equal(subjectLabel(subject), 'ARQUITETURA DE COMPUTADORES I');
  assert.equal(subjectLabel('Cálculo I'), 'Cálculo I');
  assert.equal(subject, 'ARQUITETURA_DE_COMPUTADORES_I');
});

test('material selection preserves real storage destinations and respects the teacher subject list', async () => {
  const { uploadDestinations } = await import('../src/nuclo/subject-management.ts');
  const authorized = [{ raw_subject: '8103169_-_MODELAGEM_DE_DADOS_-_T02', subject_key: 'MODELAGEM_DE_DADOS', subject_ref: 'ref', display_name: 'Modelagem de Dados', class_section: 'T02', sigaa_code: '8103169' }];
  const known = ['MODELAGEM_DE_DADOS', '8103169_-_MODELAGEM_DE_DADOS_-_T02', '8103169_-_MODELAGEM_DE_DADOS_-_T03', 'CALCULO_I'];
  const courses = [{ course_id: '8103169', course_name: 'MODELAGEM DE DADOS' }];
  const destinations = uploadDestinations(known, courses, authorized);
  assert.deepEqual(destinations.map(x => x.courseName).sort(), known.slice(0, 2).sort());
  assert.equal(destinations.find(x => x.courseName === 'MODELAGEM_DE_DADOS').courseId, '8103169');
  assert.match(destinations.find(x => x.courseName.endsWith('T02')).scope, /T02/);
  assert.deepEqual(uploadDestinations(known, courses, []), []);
  assert.equal(uploadDestinations(['CALCULO_I'], [])[0].courseId, 'local_calculo_i');
});

test('teacher export contains only aggregate metrics, never student histories or raw evidence', async () => {
  const { aggregateReport } = await import('../src/nuclo/aggregate-report.ts');
  const source = { analytics_version: 'v1', period_days: 30, generated_at: 1, subject: { display_name: 'Modelagem', subject_ref: 'modelagem' },
    academic_interactions: 3, students: 2, dok_distribution: { '1': 1, '2': 2 }, themes: [{ theme: 'Chaves', count: 3, hidden: 'PRIVATE' }],
    dok_timeline: [{ date: '2026-12-01', academic_interactions: 3, student_id: 'PRIVATE' }],
    evidence_summary: { entries: 2, analyzed: 1, insufficient: 1, unclassified: 1 }, question_evidence: [{ question: 'PRIVATE', evidence_sufficiency: 'insufficient', trace_id: 'PRIVATE' }, { question: 'PRIVATE' }],
    student_dok_history: [{ student_name: 'PRIVATE', student_id: 'PRIVATE' }] };
  const result = aggregateReport(source);
  assert.equal(result.students_with_interactions, 2);
  assert.deepEqual(result.recent_evidence_sample, { entries: 2, analyzed: 1, insufficient: 1, unclassified: 1 });
  assert.ok(!JSON.stringify(result).includes('PRIVATE'));
  assert.ok(!('student_dok_history' in result));
});

test('material destinations match accented names without losing scope or display spelling', async () => {
  const { uploadDestinations, foldSearch } = await import('../src/nuclo/subject-management.ts');
  const name = 'CÁLCULO_VETORIAL_E_GEOMETRIA_ANALÍTICA';
  const ascii = 'CALCULO_VETORIAL_E_GEOMETRIA_ANALITICA';
  const allowed = [{raw_subject: name, subject_key: ascii, subject_ref: ascii, display_name: 'Cálculo Vetorial e Geometria Analítica'}];
  const choices = uploadDestinations([ascii, name], [], allowed);
  assert.equal(choices.length, 1);
  assert.equal(choices[0].courseName, name);
  assert.equal(foldSearch('CÁLCULO'), 'calculo');
  assert.equal(uploadDestinations(['AVÓ', 'AVÔ', 'AVO'], []).length, 3);
});


test('Vite development proxy forwards every guided API operation with its method and encoded path', async () => {
  const { createServer: createHttpServer } = await import('node:http');
  const { createServer: createViteServer } = await import('vite');
  const { fileURLToPath } = await import('node:url');
  const backend = createHttpServer((req, res) => {
    res.writeHead(200, { 'Content-Type': 'application/json' });
    res.end(JSON.stringify({ method: req.method, url: req.url, authorization: req.headers.authorization }));
  });
  await new Promise(resolve => backend.listen(0, '127.0.0.1', resolve));
  const previousTarget = process.env.VITE_API_TARGET;
  process.env.VITE_API_TARGET = 'http://127.0.0.1:' + backend.address().port;
  let vite;
  try {
    vite = await createViteServer({
      configFile: fileURLToPath(new URL('../vite.config.ts', import.meta.url)),
      server: { host: '127.0.0.1', port: 0, strictPort: true, hmr: false },
      logLevel: 'silent',
    });
    await vite.listen();
    const base = 'http://127.0.0.1:' + vite.httpServer.address().port;
    const api = createApi(() => 'test-jwt', (path, init) => fetch(base + path, init));
    const subject = encodeURIComponent('CÁLCULO_VETORIAL_E_GEOMETRIA_ANALÍTICA');
    for (const [method, url] of [
      ['POST', '/guided/offer/' + subject],
      ['POST', '/guided/attempt/test/select'],
      ['POST', '/guided/attempt/test/event'],
      ['GET', '/guided/chat/test'],
      ['GET', '/guided/catalog/test'],
      ['POST', '/guided/catalog/test'],
      ['DELETE', '/guided/catalog/test/question'],
    ]) {
      assert.deepEqual(await api.json(url, method === 'POST' ? {} : undefined, { method }),
        { method, url, authorization: 'Bearer test-jwt' });
    }
  } finally {
    if (vite) await vite.close();
    if (previousTarget === undefined) delete process.env.VITE_API_TARGET;
    else process.env.VITE_API_TARGET = previousTarget;
    backend.closeAllConnections();
    await new Promise(resolve => backend.close(resolve));
  }
});

test('developer lab language defaults to Portuguese, persists English and switches back', async () => {
  const { labText, readLabLanguage, saveLabLanguage, LANGUAGE_KEY } = await import('../src/nuclo/dev-lab-locales.ts');
  const values = new Map();
  const storage = { getItem: key => values.get(key), setItem: (key, value) => values.set(key, value) };
  assert.equal(readLabLanguage(storage), 'pt-BR');
  saveLabLanguage(storage, 'en');
  assert.equal(values.get(LANGUAGE_KEY), 'en');
  assert.equal(readLabLanguage(storage), 'en');
  assert.equal(labText('en', 'setupTitle'), 'Categorical assessment');
  assert.equal(labText('en', 'unsupportedTitle'), 'Objective lacks sufficient source support');
  assert.equal(labText('en', 'gapSample'), 'The dot product is always zero.');
  saveLabLanguage(storage, 'pt-BR');
  assert.equal(readLabLanguage(storage), 'pt-BR');
  assert.equal(labText('pt-BR', 'setupTitle'), 'Avaliação categorial');
  storage.setItem(LANGUAGE_KEY, 'unknown');
  assert.equal(readLabLanguage(storage), 'pt-BR');
});

test('generated answers render safely in the lab and Nuclo chat', async t => {
  await import('nuclo/polyfill');
  const { renderToString } = await import('nuclo/ssr');
  const { assistantMessage, appendInline } = await import('../src/nuclo/answer.ts');
  const render = text => renderToString(assistantMessage(text));

  await t.test('repairs a split bold closing pair and keeps ordered steps', () => {
    assert.equal(render('1. **Escolher a visibilidade* *\n2. **Salvar**: pronto'),
      '<div class="answer"><ol start="1"><li><strong>Escolher a visibilidade</strong></li><li><strong>Salvar</strong>: pronto</li></ol></div>');
  });
  await t.test('separates paragraphs and lists without requiring blank lines', () => {
    assert.equal(render('Passos\r\n3) **Teste**\n- outro\nFim'),
      '<div class="answer"><p>Passos</p><ol start="3"><li><strong>Teste</strong></li></ol><ul><li>outro</li></ul><p>Fim</p></div>');
  });
  await t.test('keeps literal stars, fenced Java and inline code', () => {
    assert.equal(render('a * b e **incompleto\n```java\n**literal* *\n\n1. x\n```\n`**x**`'),
      '<div class="answer"><p>a * b e **incompleto</p><pre><code>**literal* *\n\n1. x</code></pre><p><code>**x**</code></p></div>');
  });
  await t.test('keeps HTML inert and supports code in a bold suggestion', () => {
    const b = document.createElement('button');
    appendInline(b, '**Usar `private`* * <img src=x onerror=alert(1)>');
    assert.equal(renderToString(b),
      '<button><strong>Usar <code>private</code></strong> &lt;img src=x onerror=alert(1)&gt;</button>');
  });
});

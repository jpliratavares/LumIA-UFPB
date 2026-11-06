import test from 'node:test';
import assert from 'node:assert/strict';
import { createApi } from '../src/nuclo/client.ts';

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

test('discipline labels display spaces without changing the source name', async () => {
  const { subjectLabel } = await import('../src/nuclo/data.ts');
  const subject = 'ARQUITETURA_DE_COMPUTADORES_I';
  assert.equal(subjectLabel(subject), 'ARQUITETURA DE COMPUTADORES I');
  assert.equal(subjectLabel('Cálculo I'), 'Cálculo I');
  assert.equal(subject, 'ARQUITETURA_DE_COMPUTADORES_I');
});

export function createApi(token: () => string | null, fetcher: typeof fetch = fetch) {
  async function request(path: string, init: RequestInit = {}, authenticated = true) {
    const headers = new Headers(init.headers);
    const jwt = authenticated && token();
    if (jwt && !headers.has('Authorization')) headers.set('Authorization', 'Bearer ' + jwt);
    const response = await fetcher(path, { ...init, headers });
    if (!response.ok) {
      const body = await response.json().catch(() => null);
      throw new Error(typeof body?.detail === 'string' ? body.detail : 'Falha na requisição (' + response.status + ')');
    }
    return response;
  }

  async function json<T>(path: string, body?: object, init: RequestInit = {}, authenticated = true): Promise<T> {
    const headers = new Headers(init.headers);
    if (body !== undefined) headers.set('Content-Type', 'application/json');
    const response = await request(path, body === undefined ? init : {
      ...init, method: init.method ?? 'POST', headers, body: JSON.stringify(body),
    }, authenticated);
    if (!response.headers.get('Content-Type')?.includes('application/json')) {
      throw new Error('A API retornou um conteúdo diferente de JSON.');
    }
    return response.json();
  }

  return {
    request,
    json,
    login(username: string, password: string) {
      username = username.trim();
      return json<{ token: string; user_id: string; user_name: string; role: 'student' | 'teacher' | 'developer'; subjects: string[] }>(
        '/sigaa/login', { user_id: username, username, password }, {}, false,
      );
    },
  };
}

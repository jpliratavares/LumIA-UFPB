Conversation summary (compact)
- Integ Sigaa login into LumIA-UFPB (FastAPI + React). Added multiuser headers (X-User-Id) to backend/frontend; new SIGAA sync endpoint.
- Implemented sigaa_sync.js (Node) to login with sigaa-api, download files/news per course.
- Multiple attempts to login UFPB with credentials joao.tavares/Xbox@2024 failed.
- Updated sigaa-api in node_modules: force SigaaLoginUFPB, send form:width/height/entrar.
- Added logs in sigaa_sync and sigaa-page.
- Issue: first GET redirects to https://sigaa.ifsc.edu.br/sigaa/expirada.jsp -> "Session expired". curl to https://sigaa.ufpb.br/sigaa/logon.jsf returns 200.
- Added cookie persistence (data/<user_id>/cookies.json) in sigaa_sync.
- Current state: login ainda falha; redirects para IFSC expirada. followAllRedirect corrigido (baseUrl null-check), força GET no host base para redirects de outro host/expirada (ou segue bruto sem base). login-ufpb loga url/status, salva logon-debug quando falta action, e se o GET inicial cair em outro host refaz GET no host base. requestPage agora zera Location que aponta para host diferente ou expirada.jsp para evitar seguir redirect externo. http-session constructor força URL base a ser https://sigaa.ufpb.br se outro host for passado.

import { useEffect, useState } from 'react'

const API_BASE = '/api'

function ChatMessage({ role, content }) {
  return (
    <div className={`msg ${role}`}>
      <div className="role">{role === 'user' ? 'Você' : 'Assistente'}</div>
      <div className="bubble">{content}</div>
    </div>
  )
}

export default function App() {
  const [subjects, setSubjects] = useState([])
  const [subjectsLoaded, setSubjectsLoaded] = useState(false)
  const [subject, setSubject] = useState('')
  const [chatId, setChatId] = useState('')
  const [messages, setMessages] = useState([])
  const [input, setInput] = useState('')
  const [hits, setHits] = useState([])
  const [loading, setLoading] = useState(false)
  const [creating, setCreating] = useState(false)
  const [error, setError] = useState('')

  const [adminSubject, setAdminSubject] = useState('')
  const [adminFile, setAdminFile] = useState('')
  const [adminContent, setAdminContent] = useState('')
  const [adminFileObj, setAdminFileObj] = useState(null)
  const [adminUser, setAdminUser] = useState('')
  const [adminPass, setAdminPass] = useState('')
  const [adminMsg, setAdminMsg] = useState('')

  useEffect(() => {
    if (subjectsLoaded) return
    fetch(`${API_BASE}/subjects`)
      .then((r) => r.json())
      .then((data) => {
        setSubjects(data.subjects || [])
        setSubjectsLoaded(true)
      })
      .catch((err) => setError(`Falha ao listar matérias: ${err}`))
  }, [subjectsLoaded])

  const handleCreateChat = async () => {
    if (!subject) {
      setError('Selecione uma matéria.')
      return
    }
    setError('')
    setCreating(true)
    try {
      const res = await fetch(`${API_BASE}/chat`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ subject }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data = await res.json()
      setChatId(data.chat_id)
      setMessages([])
      setHits([])
    } catch (err) {
      setError(`Erro ao criar chat: ${err}`)
    } finally {
      setCreating(false)
    }
  }

  const handleSend = async () => {
    if (!input.trim() || !chatId) return
    const question = input.trim()
    setInput('')
    setError('')
    setMessages((prev) => [...prev, { role: 'user', content: question }])
    setLoading(true)
    try {
      const res = await fetch(`${API_BASE}/chat/${chatId}/message`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: question }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data = await res.json()
      setMessages((prev) => [...prev, { role: 'assistant', content: data.answer }])
      setHits(data.hits || [])
      if (data.log) setError(data.log)
    } catch (err) {
      setError(`Erro ao enviar: ${err}`)
    } finally {
      setLoading(false)
    }
  }

  const handleAdminUpload = async () => {
    if (!adminSubject || !adminFile || !adminContent) {
      setAdminMsg('Preencha matéria, arquivo e conteúdo.')
      return
    }
    if (!adminUser || !adminPass) {
      setAdminMsg('Informe user/senha admin.')
      return
    }
    setAdminMsg('Enviando...')
    setError('')
    try {
      const res = await fetch(`${API_BASE}/admin/material`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: 'Basic ' + btoa(`${adminUser}:${adminPass}`),
        },
        body: JSON.stringify({ subject: adminSubject, filename: adminFile, content: adminContent }),
      })
      if (!res.ok) throw new Error(await res.text())
      const data = await res.json()
      setAdminMsg(`Enviado: ${data.file}`)
      // Atualiza lista de materias
      fetch(`${API_BASE}/subjects`)
        .then((r) => r.json())
        .then((d) => setSubjects(d.subjects || []))
      setAdminContent('')
    } catch (err) {
      setAdminMsg(`Erro: ${err}`)
    }
  }

  const handleAdminFileSelect = (file) => {
    if (!file) return
    const ext = (file.name.split('.').pop() || '').toLowerCase()
    if (ext !== 'txt') {
      setAdminMsg('Apenas .txt por enquanto. TODO: suportar PDF no futuro.')
      return
    }
    setAdminMsg('Lendo arquivo...')
    const reader = new FileReader()
    reader.onload = (e) => {
      setAdminContent(e.target.result || '')
      setAdminFile(file.name)
      setAdminMsg(`Arquivo carregado: ${file.name}`)
    }
    reader.onerror = () => {
      setAdminMsg('Falha ao ler arquivo.')
    }
    reader.readAsText(file)
    setAdminFileObj(file)
  }

  return (
    <div className="page">
      <header>
        <div>
          <h1>LumIA UFPB</h1>
          <p>Selecione a matéria, crie um chat e envie sua dúvida.</p>
        </div>
        <div className="pill">Backend: FastAPI + FAISS</div>
      </header>

      <section className="controls">
        <label>
          Matéria
          <select value={subject} onChange={(e) => setSubject(e.target.value)}>
            <option value="">Selecione</option>
            {subjects.map((s) => (
              <option key={s} value={s}>
                {s}
              </option>
            ))}
          </select>
        </label>
        <button onClick={handleCreateChat} disabled={!subject || creating}>
          {creating ? 'Criando...' : 'Novo chat'}
        </button>
        {chatId && <span className="pill">Chat: {chatId.slice(0, 8)}</span>}
      </section>

      <section className="chat">
        <div className="messages">
          {messages.length === 0 && <div className="hint">Nenhuma mensagem ainda.</div>}
          {messages.map((m, idx) => (
            <ChatMessage key={idx} role={m.role} content={m.content} />
          ))}
        </div>
        <div className="input-row">
          <input
            type="text"
            placeholder="Tenho uma dúvida..."
            value={input}
            onChange={(e) => setInput(e.target.value)}
            disabled={!chatId || loading}
            onKeyDown={(e) => {
              if (e.key === 'Enter') handleSend()
            }}
          />
          <button onClick={handleSend} disabled={!chatId || loading}>
            {loading ? 'Enviando...' : 'Enviar'}
          </button>
        </div>
        {error && <div className="error">{error}</div>}
      </section>

      <section className="hits">
        <h3>Contexto recuperado</h3>
        {hits.length === 0 && <div className="hint">Nada ainda.</div>}
        {hits.map((h, idx) => (
          <div key={idx} className="hit">
            <div className="hit-header">
              <span>{h.source}</span>
              <span className="score">score {Number(h.score).toFixed(2)}</span>
            </div>
            <p>{h.text}</p>
          </div>
        ))}
      </section>

      <section className="admin">
        <div className="admin-header">
          <h3>Admin / Upload de matéria</h3>
          <span className="pill">Protegido por Basic Auth</span>
        </div>
        <div className="admin-grid">
          <label>
            Matéria
            <input
              type="text"
              placeholder="ex.: matematica"
              value={adminSubject}
              onChange={(e) => setAdminSubject(e.target.value)}
            />
          </label>
          <label>
            Nome do arquivo
            <input
              type="text"
              placeholder="ex.: aula1.txt"
              value={adminFile}
              onChange={(e) => setAdminFile(e.target.value)}
            />
          </label>
          <label>
            Selecione arquivo (.txt)
            <input
              type="file"
              accept=".txt"
              onChange={(e) => handleAdminFileSelect(e.target.files[0])}
            />
            {/* TODO: permitir PDF futuramente */}
          </label>
          <label>
            Usuário admin
            <input
              type="text"
              value={adminUser}
              onChange={(e) => setAdminUser(e.target.value)}
              placeholder="ADMIN_USER"
            />
          </label>
          <label>
            Senha admin
            <input
              type="password"
              value={adminPass}
              onChange={(e) => setAdminPass(e.target.value)}
              placeholder="ADMIN_PASS"
            />
          </label>
        </div>
        <label>
          Conteúdo
          <textarea
            rows="6"
            value={adminContent}
            onChange={(e) => setAdminContent(e.target.value)}
            placeholder="Cole o texto da matéria aqui"
          />
        </label>
        <button onClick={handleAdminUpload}>Enviar material</button>
        {adminMsg && <div className="hint">{adminMsg}</div>}
      </section>
    </div>
  )
}

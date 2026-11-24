
import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import './App.css'

function normalizeMarkdown(text) {
  return (text || '')
    .replace(/\\\*/g, '*')
    .replace(/&#9;/g, '  ')
    .replace(/&nbsp;/g, ' ')
}

function App() {
  const [activePage, setActivePage] = useState('Documents')

  const [file, setFile] = useState(null)
  const [uploading, setUploading] = useState(false)
  const [uploadMessage, setUploadMessage] = useState('')
  const [documents, setDocuments] = useState([])
  const [documentsLoading, setDocumentsLoading] = useState(true)

  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([])
  const [chatLoading, setChatLoading] = useState(false)
  const [provider, setProvider] = useState('ollama')

  // Load saved documents from backend
  const loadDocuments = async () => {
    try {
      setDocumentsLoading(true)

      const response = await fetch(
        'http://127.0.0.1:8000/api/documents/list'
      )

      if (!response.ok) {
        throw new Error('Unable to load documents.')
      }

      const data = await response.json()
      setDocuments(data.documents || [])
    } catch (error) {
      setUploadMessage(error.message)
    } finally {
      setDocumentsLoading(false)
    }
  }

  useEffect(() => {
    loadDocuments()
  }, [])

  // Upload document
  const handleUpload = async () => {
    if (!file) {
      setUploadMessage('Please select a document first.')
      return
    }

    if (file.size > 10 * 1024 * 1024) {
      setUploadMessage('File size must be less than 10 MB.')
      return
    }

    const formData = new FormData()
    formData.append('file', file)

    try {
      setUploading(true)
      setUploadMessage('Uploading document...')

      const response = await fetch(
        'http://127.0.0.1:8000/api/documents/upload',
        {
          method: 'POST',
          body: formData,
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(data.detail || 'Upload failed.')
      }

      setUploadMessage('Document uploaded successfully!')
      setFile(null)

      await loadDocuments()
    } catch (error) {
      setUploadMessage(`Upload failed: ${error.message}`)
    } finally {
      setUploading(false)
    }
  }

  // Ask AI assistant
  const handleSendMessage = async () => {
    const currentQuestion = question.trim()

    if (!currentQuestion || chatLoading) {
      return
    }

    setMessages((previous) => [
      ...previous,
      {
        role: 'user',
        text: currentQuestion,
      },
    ])

    setQuestion('')
    setChatLoading(true)

    try {
      const response = await fetch(
        'http://127.0.0.1:8000/api/chat/ask',
        {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
          },
          body: JSON.stringify({
            question: currentQuestion,
            top_k: 3,
            provider: provider,
          }),
        }
      )

      const data = await response.json()

      if (!response.ok) {
        throw new Error(
          data.detail || 'Unable to get an answer.'
        )
      }

      setMessages((previous) => [
        ...previous,
        {
          role: 'assistant',
          text: data.answer || 'The AI returned an empty response.',
          sources: data.sources || [],
          provider: data.provider,
          fallbackUsed: data.fallback_used || false,
        },
      ])

    } catch (error) {
      setMessages((previous) => [
        ...previous,
        {
          role: 'assistant',
          text: `Error: ${error.message}`,
          sources: [],
        },
      ])

    } finally {
      setChatLoading(false)
    }
  }

  const menuItems = [
    { name: 'Overview', icon: '▦' },
    { name: 'Documents', icon: '▤' },
    { name: 'AI Assistant', icon: '✧' },
    { name: 'History', icon: '◷' },
  ]

  return (
    <div className="dashboard">

      {/* SIDEBAR */}
      <aside className="sidebar">
        <div className="sidebar-brand">
          <div className="brand-logo">D</div>

          <div>
            <h2>DocuMind</h2>
            <span>ENTERPRISE AI</span>
          </div>
        </div>

        <div className="sidebar-section">
          <p className="sidebar-label">WORKSPACE</p>

          {menuItems.map((item) => (
            <button
              key={item.name}
              className={`menu-item ${
                activePage === item.name ? 'active' : ''
              }`}
              onClick={() => setActivePage(item.name)}
            >
              <span className="menu-icon">{item.icon}</span>
              {item.name}
            </button>
          ))}
        </div>

        <div className="sidebar-bottom">
          <div className="sidebar-help">
            <span>?</span>

            <div>
              <strong>Need help?</strong>
              <p>Contact your administrator</p>
            </div>
          </div>

          <div className="profile">
            <div className="avatar">A</div>

            <div>
              <strong>Administrator</strong>
              <p>Workspace Admin</p>
            </div>
          </div>
        </div>
      </aside>

      {/* MAIN AREA */}
      <main className="main-area">

        <header className="topbar">
          <div>
            <span className="breadcrumb">Workspace /</span>
            <strong>{activePage}</strong>
          </div>

          <div className="topbar-right">
            <div className="online-status">
              <span></span>
              System Online
            </div>

            <div className="top-avatar">A</div>
          </div>
        </header>

        <div className="page-content">

          <section className="page-heading">
            <div>
              <p className="eyebrow">
                YOUR KNOWLEDGE WORKSPACE
              </p>

              <h1>{activePage}</h1>

              <p className="subtitle">
                Manage your company knowledge with intelligent AI.
              </p>
            </div>
          </section>

          {/* OVERVIEW PAGE */}
          {activePage === 'Overview' && (
            <>
              <section className="stats-grid">

                <div className="stat-card">
                  <div className="stat-icon blue">▤</div>
                  <p>Total Documents</p>
                  <h2>{documents.length}</h2>
                </div>

                <div className="stat-card">
                  <div className="stat-icon green">✓</div>
                  <p>Processed Documents</p>

                  <h2>
                    {
                      documents.filter(
                        (doc) =>
                          doc.status === 'processed' ||
                          doc.status === 'indexed'
                      ).length
                    }
                  </h2>
                </div>

                <div className="stat-card">
                  <div className="stat-icon purple">✧</div>
                  <p>AI Assistant</p>
                  <h2>Ready</h2>
                </div>

              </section>

              <section className="documents-panel">
                <h2>Welcome to DocuMind</h2>
                <p>Your enterprise AI knowledge assistant.</p>

                <button
                  className="primary-button"
                  onClick={() => setActivePage('Documents')}
                >
                  Manage Documents →
                </button>

                <button
                  className="primary-button secondary-button"
                  onClick={() => setActivePage('AI Assistant')}
                >
                  Open AI Assistant →
                </button>
              </section>
            </>
          )}

          {/* DOCUMENTS PAGE */}
          {activePage === 'Documents' && (
            <>
              <section className="stats-grid">

                <div className="stat-card">
                  <div className="stat-icon blue">▤</div>
                  <p>Total Documents</p>
                  <h2>{documents.length}</h2>
                </div>

                <div className="stat-card">
                  <div className="stat-icon green">✓</div>
                  <p>Processed</p>

                  <h2>
                    {
                      documents.filter(
                        (doc) =>
                          doc.status === 'processed' ||
                          doc.status === 'indexed'
                      ).length
                    }
                  </h2>
                </div>

                <div className="stat-card">
                  <div className="stat-icon purple">✧</div>
                  <p>AI Assistant</p>
                  <h2>Ready</h2>
                </div>

              </section>

              <section className="upload-panel">

                <div className="panel-heading">
                  <div>
                    <h2>Upload Documents</h2>
                    <p>Add documents to your AI knowledge base.</p>
                  </div>

                  <span className="panel-badge">
                    SECURE UPLOAD
                  </span>
                </div>

                <label className="dropzone">
                  <div className="cloud-icon">↑</div>

                  <h3>
                    {file
                      ? file.name
                      : 'Choose a document to upload'}
                  </h3>

                  <p>PDF, DOCX or TXT · Maximum size 10 MB</p>

                  <span className="browse-button">
                    Browse Files
                  </span>

                  <input
                    type="file"
                    accept=".pdf,.docx,.txt"
                    onChange={(event) => {
                      setFile(event.target.files[0] || null)
                      setUploadMessage('')
                    }}
                  />
                </label>

                <div className="upload-footer">
                  <span>Supported: PDF, DOCX, TXT</span>
                  <span>Maximum: 10 MB</span>
                </div>

                <button
                  className="primary-button"
                  onClick={handleUpload}
                  disabled={uploading}
                >
                  {uploading
                    ? 'Uploading...'
                    : 'Upload Document →'}
                </button>

                {uploadMessage && (
                  <div className="upload-message">
                    {uploadMessage}
                  </div>
                )}

              </section>

              <section className="documents-panel">

                <div className="panel-heading">
                  <div>
                    <h2>Recent Documents</h2>
                    <p>Your saved uploaded files.</p>
                  </div>

                  <span className="document-count">
                    {documents.length} Documents
                  </span>
                </div>

                {documentsLoading ? (
                  <div className="empty-state">
                    <p>Loading documents...</p>
                  </div>
                ) : documents.length === 0 ? (
                  <div className="empty-state">
                    <span>▤</span>
                    <h3>No documents yet</h3>
                    <p>
                      Upload your first document to get started.
                    </p>
                  </div>
                ) : (
                  documents.map((doc) => (
                    <div
                      className="document-row"
                      key={doc.document_id}
                    >
                      <div className="pdf-icon">DOC</div>

                      <div className="document-info">
                        <strong>{doc.original_filename}</strong>

                        <p>
                          {doc.page_count > 0
                            ? `${doc.page_count} pages`
                            : 'Page count unavailable'}

                          {' · '}

                          {doc.chunk_count} chunks
                        </p>
                      </div>

                      <span className="processed-badge">
                        ✓ {doc.status}
                      </span>
                    </div>
                  ))
                )}

              </section>
            </>
          )}

          {/* AI ASSISTANT PAGE */}
          {activePage === 'AI Assistant' && (
            <section className="chat-panel">

              <div className="chat-header">
                <div className="stat-icon purple">✧</div>

                <div>
                  <h2>Document AI Assistant</h2>
                  <p>
                    Ask questions about your uploaded documents.
                  </p>
                </div>

                <span className="chat-status">AI READY</span>
              </div>

              {/* AI PROVIDER SELECTOR */}
              <div className="provider-selector">
                <label htmlFor="provider-select">
                  AI Provider
                </label>

                <select
                  id="provider-select"
                  value={provider}
                  onChange={(event) =>
                    setProvider(event.target.value)
                  }
                  disabled={chatLoading}
                >
                  <option value="ollama">
                    Ollama (local AI)
                  </option>

                  <option value="gemini">
                    Gemini (automatic Ollama fallback)
                  </option>
                </select>

                <p>
                  {provider === 'gemini'
                    ? 'Gemini will be tried first. Ollama will be used automatically if Gemini is unavailable.'
                    : 'Questions will be answered directly using your local Ollama model.'}
                </p>
              </div>

              {/* CHAT MESSAGES */}
              <div className="chat-messages">

                {messages.length === 0 && (
                  <div className="chat-welcome">
                    <div className="welcome-icon">✧</div>

                    <h2>How can I help you?</h2>

                    <p>
                      Ask anything about your uploaded company documents.
                    </p>

                    <div className="suggestion">
                      "What is CI/CD pipeline?"
                    </div>
                  </div>
                )}

                {messages.map((msg, index) => (
                  <div
                    className={`chat-message ${msg.role}`}
                    key={index}
                  >
                    <strong>
                      {msg.role === 'user'
                        ? 'You'
                        : 'AI Assistant'}
                    </strong>

                    {msg.role === 'assistant' ? (
                      <div className="markdown-answer">
                        <ReactMarkdown
                          remarkPlugins={[remarkGfm]}
                        >
                          {normalizeMarkdown(msg.text)}
                        </ReactMarkdown>
                      </div>
                    ) : (
                      <p>{msg.text}</p>
                    )}

                    {msg.role === 'assistant' && msg.provider && (
                      <div className="provider-info">
                        Answered using: {msg.provider}

                        {msg.fallbackUsed &&
                          ' (Gemini unavailable; automatic fallback used)'}
                      </div>
                    )}

                    {msg.sources?.length > 0 && (
                      <div className="sources">

                        <strong>📚 Document Sources</strong>

                        {msg.sources.map((source, sourceIndex) => (
                          <div
                            className="source-item"
                            key={sourceIndex}
                          >
                            <div>
                              📄{' '}

                              <strong>
                                {source.document ||
                                  'Unknown document'}
                              </strong>
                            </div>

                            <div className="source-details">
                              <span>
                                {source.page
                                  ? `Page ${source.page}`
                                  : 'Page unavailable'}
                              </span>

                              <span>
                                Similarity:{' '}
                                {(Number(source.score) * 100).toFixed(1)}%
                              </span>
                            </div>
                          </div>
                        ))}

                      </div>
                    )}

                  </div>
                ))}

                {chatLoading && (
                  <div className="typing-indicator">
                    <span></span>
                    <span></span>
                    <span></span>
                    AI is thinking...
                  </div>
                )}

              </div>

              {/* CHAT INPUT */}
              <div className="chat-input-area">

                <input
                  type="text"
                  value={question}
                  onChange={(event) =>
                    setQuestion(event.target.value)
                  }
                  onKeyDown={(event) => {
                    if (
                      event.key === 'Enter' &&
                      !event.shiftKey
                    ) {
                      event.preventDefault()
                      handleSendMessage()
                    }
                  }}
                  placeholder="Ask a question about your documents..."
                  disabled={chatLoading}
                />

                <button
                  onClick={handleSendMessage}
                  disabled={chatLoading || !question.trim()}
                >
                  {chatLoading ? '...' : 'Send ↑'}
                </button>

              </div>

              <p className="chat-disclaimer">
                AI responses are based on retrieved document content.
                Please verify important information.
              </p>

            </section>
          )}

          {/* HISTORY PAGE */}
          {activePage === 'History' && (
            <section className="documents-panel">

              <h2>Chat History</h2>
              <p>Your current session conversations.</p>

              {messages.length === 0 ? (
                <div className="empty-state">
                  <span>◷</span>
                  <h3>No conversations yet</h3>
                  <p>Your conversations will appear here.</p>
                </div>
              ) : (
                messages
                  .filter((msg) => msg.role === 'user')
                  .map((msg, index) => (
                    <div
                      className="history-row"
                      key={index}
                    >
                      <span>◷</span>
                      {msg.text}
                    </div>
                  ))
              )}

            </section>
          )}

        </div>

        <footer className="main-footer">
          DocuMind Enterprise AI
          <span>·</span>
          Powered by React and FastAPI
        </footer>

      </main>
    </div>
  )
}

export default App

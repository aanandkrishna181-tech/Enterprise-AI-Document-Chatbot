
import { useEffect, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import './App.css'

const API_URL = import.meta.env.PROD ? '' : 'http://127.0.0.1:8000'
const TOKEN_KEY = 'nexora_access_token'


// Common API request function.
async function apiRequest(path, options = {}, token = null) {
  const headers = {
    ...(options.headers || {}),
  }

  if (options.body && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json'
  }

  if (token) {
    headers.Authorization = `Bearer ${token}`
  }

  const response = await fetch(`${API_URL}${path}`, {
    ...options,
    headers,
  })

  const data = await response.json().catch(() => ({}))

  if (!response.ok) {
    throw new Error(
      data.detail || `Request failed with status ${response.status}`
    )
  }

  return data
}


function normalizeMarkdown(text) {
  return (text || '')
    .replace(/\\\*/g, '*')
    .replace(/&#9;/g, '  ')
    .replace(/&nbsp;/g, ' ')
}


function App() {
  // Authentication state.
  const [user, setUser] = useState(null)
  const [authToken, setAuthToken] = useState(null)
  const [authMode, setAuthMode] = useState('login')
  const [authLoading, setAuthLoading] = useState(false)
  const [authChecking, setAuthChecking] = useState(true)
  const [authError, setAuthError] = useState('')
  const [forgotMessage, setForgotMessage] = useState('')

  const [fullName, setFullName] = useState('')
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [confirmPassword, setConfirmPassword] = useState('')
  const [resetToken, setResetToken] = useState('')

  // Existing dashboard state.
  const [activePage, setActivePage] = useState('Chat')
  const [question, setQuestion] = useState('')
  const [messages, setMessages] = useState([])
  const [chatLoading, setChatLoading] = useState(false)
  const [provider, setProvider] = useState(import.meta.env.PROD ? 'gemini' : 'ollama')

  const [conversationId, setConversationId] = useState(null)
  const [conversations, setConversations] = useState([])
  const [conversationsLoading, setConversationsLoading] = useState(false)
  const [conversationError, setConversationError] = useState('')


  // Restore reset-link state or existing login session.
  useEffect(() => {
    const restoreSession = async () => {
      const params = new URLSearchParams(window.location.search)
      const tokenFromUrl = params.get('reset_token')

      if (tokenFromUrl) {
        setResetToken(tokenFromUrl)
        setAuthMode('reset')
        setAuthChecking(false)
        return
      }

      const savedToken = localStorage.getItem(TOKEN_KEY)

      if (!savedToken) {
        setAuthChecking(false)
        return
      }

      try {
        const data = await apiRequest(
          '/api/auth/me',
          {},
          savedToken
        )

        setAuthToken(savedToken)
        setUser(data.user)
      } catch (error) {
        localStorage.removeItem(TOKEN_KEY)
        setAuthToken(null)
        setUser(null)
      } finally {
        setAuthChecking(false)
      }
    }

    restoreSession()
  }, [])


  // Register or log in.
  const handleAuthSubmit = async (event) => {
    event.preventDefault()

    setAuthError('')
    setForgotMessage('')
    setAuthLoading(true)

    try {
      const endpoint =
        authMode === 'register'
          ? '/api/auth/register'
          : '/api/auth/login'

      const requestBody =
        authMode === 'register'
          ? {
              full_name: fullName.trim(),
              email: email.trim(),
              password,
            }
          : {
              email: email.trim(),
              password,
            }

      const data = await apiRequest(endpoint, {
        method: 'POST',
        body: JSON.stringify(requestBody),
      })

      if (!data.access_token || !data.user) {
        throw new Error('Authentication response was incomplete.')
      }

      localStorage.setItem(TOKEN_KEY, data.access_token)

      setAuthToken(data.access_token)
      setUser(data.user)

      setPassword('')
      setConfirmPassword('')
      setAuthError('')
    } catch (error) {
      setAuthError(error.message)
    } finally {
      setAuthLoading(false)
    }
  }


  // Request password-reset email.
  const handleForgotPassword = async (event) => {
    event.preventDefault()

    setAuthError('')
    setForgotMessage('')
    setAuthLoading(true)

    try {
      const data = await apiRequest('/api/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({
          email: email.trim(),
        }),
      })

      setForgotMessage(
        data.message ||
        'If an account exists with this email, a password-reset link will be sent.'
      )
    } catch (error) {
      setAuthError(error.message)
    } finally {
      setAuthLoading(false)
    }
  }


  // Submit new password.
  const handleResetPassword = async (event) => {
    event.preventDefault()

    setAuthError('')
    setForgotMessage('')

    if (password.length < 8) {
      setAuthError('Your new password must contain at least 8 characters.')
      return
    }

    if (password !== confirmPassword) {
      setAuthError('Passwords do not match. Please try again.')
      return
    }

    if (!resetToken) {
      setAuthError('Reset token is missing. Please request a new reset link.')
      return
    }

    setAuthLoading(true)

    try {
      const data = await apiRequest('/api/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({
          token: resetToken,
          new_password: password,
        }),
      })

      // Clear the old login session so the user logs in again.
      localStorage.removeItem(TOKEN_KEY)

      setAuthToken(null)
      setUser(null)

      // Remove the reset token from the browser URL.
      window.history.replaceState(
        {},
        document.title,
        window.location.pathname
      )

      setResetToken('')
      setPassword('')
      setConfirmPassword('')
      setAuthError('')
      setAuthMode('login')

      setForgotMessage(
        data.message ||
        'Password reset successful. You can now log in.'
      )

    } catch (error) {
      setAuthError(error.message)
    } finally {
      setAuthLoading(false)
    }
  }


  // Switch authentication screen.
  const switchAuthMode = (mode) => {
    setAuthMode(mode)
    setAuthError('')
    setForgotMessage('')
    setPassword('')
    setConfirmPassword('')

    if (mode !== 'reset') {
      setResetToken('')

      if (window.location.search.includes('reset_token')) {
        window.history.replaceState(
          {},
          document.title,
          window.location.pathname
        )
      }
    }
  }


  // Log out.
  const handleLogout = () => {
    localStorage.removeItem(TOKEN_KEY)

    setAuthToken(null)
    setUser(null)

    setConversations([])
    setMessages([])
    setConversationId(null)
    setQuestion('')

    setActivePage('Chat')
    setConversationError('')
    setAuthError('')
    setForgotMessage('')
    setPassword('')
    setConfirmPassword('')
    setAuthMode('login')
  }


  // Load user conversations.
  const loadConversations = async () => {
    try {
      setConversationsLoading(true)

      const data = await apiRequest(
        '/api/conversations/',
        {},
        authToken
      )

      const saved = Array.isArray(data)
        ? data
        : data.conversations || []

      setConversations(saved)

      return saved
    } catch (error) {
      setConversationError(error.message)
      return []
    } finally {
      setConversationsLoading(false)
    }
  }


  // Create conversation.
  const createConversation = async (title = 'New Chat') => {
    const data = await apiRequest(
      '/api/conversations/',
      {
        method: 'POST',
        body: JSON.stringify({ title }),
      },
      authToken
    )

    return data.conversation
  }


  // Save message.
  const saveConversationMessage = async (id, role, text) => {
    return await apiRequest(
      `/api/conversations/${id}/messages`,
      {
        method: 'POST',
        body: JSON.stringify({ role, text }),
      },
      authToken
    )
  }


  // Load conversation.
  const loadConversation = async (id) => {
    try {
      setConversationError('')

      const data = await apiRequest(
        `/api/conversations/${id}`,
        {},
        authToken
      )

      setConversationId(id)

      setMessages(
        (data.messages || []).map((message) => ({
          role: message.role,
          text: message.text,
          provider: '',
          fallbackUsed: false,
        }))
      )

      return true
    } catch (error) {
      setConversationError(error.message)
      return false
    }
  }


  const handleOpenConversation = async (id) => {
    if (chatLoading) return

    const success = await loadConversation(id)

    if (success) {
      setActivePage('Chat')
      setQuestion('')
    }
  }


  // New chat.
  const handleNewChat = async () => {
    if (chatLoading) return

    try {
      setConversationError('')

      const conversation = await createConversation('New Chat')

      setConversationId(conversation.conversation_id)
      setMessages([])
      setQuestion('')
      setActivePage('Chat')

      await loadConversations()
    } catch (error) {
      setConversationError(error.message)
    }
  }


  // Rename conversation.
  const handleRenameConversation = async (conversation, event) => {
    event.stopPropagation()

    const newTitle = window.prompt(
      'Enter the new conversation title:',
      conversation.title
    )

    if (newTitle === null) return

    if (!newTitle.trim()) {
      setConversationError('Conversation title cannot be empty.')
      return
    }

    try {
      setConversationError('')

      await apiRequest(
        `/api/conversations/${conversation.conversation_id}`,
        {
          method: 'PATCH',
          body: JSON.stringify({
            title: newTitle.trim(),
          }),
        },
        authToken
      )

      await loadConversations()
    } catch (error) {
      setConversationError(error.message)
    }
  }


  // Delete conversation.
  const handleDeleteConversation = async (conversation, event) => {
    event.stopPropagation()

    const confirmed = window.confirm(
      `Delete "${conversation.title}"? This action cannot be undone.`
    )

    if (!confirmed) return

    try {
      setConversationError('')

      await apiRequest(
        `/api/conversations/${conversation.conversation_id}`,
        {
          method: 'DELETE',
        },
        authToken
      )

      setConversations((previous) =>
        previous.filter(
          (item) =>
            item.conversation_id !== conversation.conversation_id
        )
      )

      if (conversationId === conversation.conversation_id) {
        setConversationId(null)
        setMessages([])
        setQuestion('')
        setActivePage('History')
      }
    } catch (error) {
      setConversationError(error.message)
    }
  }


  // Restore conversations after login.
  useEffect(() => {
    if (!user || !authToken) return

    const restoreConversations = async () => {
      const saved = await loadConversations()

      if (saved.length > 0) {
        const sorted = [...saved].sort(
          (a, b) =>
            new Date(b.updated_at || b.created_at) -
            new Date(a.updated_at || a.created_at)
        )

        await loadConversation(sorted[0].conversation_id)
      }
    }

    restoreConversations()
  }, [user, authToken])


  // Send AI message.
  const handleSendMessage = async () => {
    const currentQuestion = question.trim()

    if (!currentQuestion || chatLoading) return

    const previousMessages = messages
    const currentProvider = import.meta.env.PROD ? 'gemini' : provider

    setMessages((previous) => [
      ...previous,
      {
        role: 'user',
        text: currentQuestion,
      },
    ])

    setQuestion('')
    setChatLoading(true)
    setConversationError('')

    try {
      let currentConversationId = conversationId

      if (!currentConversationId) {
        const conversation = await createConversation(currentQuestion)

        currentConversationId = conversation.conversation_id
        setConversationId(currentConversationId)
      }

      await saveConversationMessage(
        currentConversationId,
        'user',
        currentQuestion
      )

      const conversationHistory = previousMessages
        .slice(-10)
        .map((message) => ({
          role: message.role,
          text: message.text,
        }))

      const data = await apiRequest(
        '/api/assistant/ask',
        {
          method: 'POST',
          body: JSON.stringify({
            question: currentQuestion,
            mode: 'general',
            provider: currentProvider,
            history: conversationHistory,
          }),
        },
        authToken
      )

      const answer =
        data.answer || 'The AI returned an empty response.'

      await saveConversationMessage(
        currentConversationId,
        'assistant',
        answer
      )

      setMessages((previous) => [
        ...previous,
        {
          role: 'assistant',
          text: answer,
          provider: data.provider || currentProvider,
          fallbackUsed: data.fallback_used || false,
        },
      ])

      await loadConversations()
    } catch (error) {
      setConversationError(error.message)

      setMessages((previous) => [
        ...previous,
        {
          role: 'assistant',
          text: `Error: ${error.message}`,
          provider: '',
          fallbackUsed: false,
        },
      ])
    } finally {
      setChatLoading(false)
    }
  }


  const handleKeyDown = (event) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      handleSendMessage()
    }
  }


  const sortedConversations = [...conversations].sort(
    (a, b) =>
      new Date(b.updated_at || b.created_at) -
      new Date(a.updated_at || a.created_at)
  )


  // Loading screen.
  if (authChecking) {
    return (
      <div style={loadingScreenStyle}>
        Loading Nexora AI...
      </div>
    )
  }


  // Authentication screens.
  if (authMode === 'reset' || !user || !authToken) {
    return (
      <div style={authPageStyle}>
        <div style={authCardStyle}>

          <div style={authBrandStyle}>
            <img
  src="/nexora-logo.svg"
  alt="Nexora AI"
  style={authLogoStyle}
/>

            <h1 style={authTitleStyle}>Nexora AI</h1>

            <p style={authSubtitleStyle}>
              Your Intelligent AI Workspace
            </p>

            <p style={authTaglineStyle}>
              General AI &#183; Cloud & DevOps
            </p>
          </div>


          <h2 style={authHeadingStyle}>
            {authMode === 'login'
              ? 'Welcome back'
              : authMode === 'register'
                ? 'Create your account'
                : authMode === 'forgot'
                  ? 'Forgot your password?'
                  : 'Reset your password'}
          </h2>

          <p style={authDescriptionStyle}>
            {authMode === 'login'
              ? 'Log in to continue to your workspace.'
              : authMode === 'register'
                ? 'Register to start using Nexora AI.'
                : authMode === 'forgot'
                  ? 'Enter your registered email address to receive a password-reset link.'
                  : 'Create a new password for your Nexora AI account.'}
          </p>


          {authError && (
            <div role="alert" style={authErrorStyle}>
              {authError}
            </div>
          )}


          <form
            onSubmit={
              authMode === 'forgot'
                ? handleForgotPassword
                : authMode === 'reset'
                  ? handleResetPassword
                  : handleAuthSubmit
            }
          >

            {authMode === 'register' && (
              <div style={authFieldStyle}>
                <label htmlFor="full-name" style={authLabelStyle}>
                  Full name
                </label>

                <input
                  id="full-name"
                  type="text"
                  value={fullName}
                  onChange={(event) => setFullName(event.target.value)}
                  placeholder="Enter your full name"
                  minLength={2}
                  maxLength={120}
                  required
                  style={authInputStyle}
                />
              </div>
            )}


            {authMode !== 'reset' && (
              <div style={authFieldStyle}>
                <label htmlFor="email" style={authLabelStyle}>
                  Email address
                </label>

                <input
                  id="email"
                  type="email"
                  value={email}
                  onChange={(event) => setEmail(event.target.value)}
                  placeholder="Enter your email"
                  autoComplete="email"
                  required
                  style={authInputStyle}
                />
              </div>
            )}


            {authMode !== 'forgot' && (
              <div style={authPasswordFieldStyle}>
                <label htmlFor="password" style={authLabelStyle}>
                  {authMode === 'reset' ? 'New password' : 'Password'}
                </label>

                <input
                  id="password"
                  type="password"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  placeholder={
                    authMode === 'reset'
                      ? 'Enter your new password'
                      : 'Enter your password'
                  }
                  autoComplete={
                    authMode === 'login'
                      ? 'current-password'
                      : 'new-password'
                  }
                  minLength={
                    authMode === 'register' || authMode === 'reset'
                      ? 8
                      : 1
                  }
                  maxLength={128}
                  required
                  style={authInputStyle}
                />

                {(authMode === 'register' || authMode === 'reset') && (
                  <p style={authHintStyle}>
                    Use at least 8 characters.
                  </p>
                )}

                {authMode === 'login' && (
                  <div style={forgotLinkContainerStyle}>
                    <button
                      type="button"
                      onClick={() => switchAuthMode('forgot')}
                      style={forgotLinkStyle}
                    >
                      Forgot Password?
                    </button>
                  </div>
                )}
              </div>
            )}


            {authMode === 'reset' && (
              <div style={authFieldStyle}>
                <label
                  htmlFor="confirm-password"
                  style={authLabelStyle}
                >
                  Confirm new password
                </label>

                <input
                  id="confirm-password"
                  type="password"
                  value={confirmPassword}
                  onChange={(event) =>
                    setConfirmPassword(event.target.value)
                  }
                  placeholder="Enter your new password again"
                  autoComplete="new-password"
                  minLength={8}
                  maxLength={128}
                  required
                  style={authInputStyle}
                />
              </div>
            )}


            <button
              type="submit"
              disabled={authLoading}
              style={{
                ...authSubmitStyle,
                opacity: authLoading ? 0.7 : 1,
                cursor: authLoading ? 'not-allowed' : 'pointer',
              }}
            >
              {authLoading
                ? 'Please wait...'
                : authMode === 'login'
                  ? 'Login'
                  : authMode === 'register'
                    ? 'Create Account'
                    : authMode === 'forgot'
                      ? 'Send Reset Link'
                      : 'Reset Password'}
            </button>

          </form>


          {forgotMessage && (
            <div role="status" style={forgotSuccessStyle}>
              {forgotMessage}
            </div>
          )}


          <div style={authSwitchContainerStyle}>
            {authMode === 'login'
              ? "Don't have an account?"
              : authMode === 'register'
                ? 'Already have an account?'
                : 'Remember your password?'}

            <button
              type="button"
              onClick={() =>
                switchAuthMode(
                  authMode === 'login' ? 'register' : 'login'
                )
              }
              style={authSwitchButtonStyle}
            >
              {authMode === 'login' ? 'Register' : 'Login'}
            </button>
          </div>


          <p style={authFooterStyle}>
            Nexora AI &#183; Secure Personal Workspace
          </p>

        </div>
      </div>
    )
  }


  // Authenticated dashboard.
  return (
    <div className="dashboard">

      <aside className="sidebar">

        <div className="sidebar-brand">
          <img
  className="brand-logo"
  src="/nexora-logo.svg"
  alt="Nexora AI"
/>

          <div className="brand-text">
            <h2>Nexora</h2>
            <span>YOUR INTELLIGENT AI WORKSPACE</span>
          </div>
        </div>


        <button
          className="new-chat-button"
          onClick={handleNewChat}
          disabled={chatLoading}
        >
          + New Chat
        </button>


        <div className="sidebar-section">
          <p className="sidebar-label">WORKSPACE</p>

          <button
            className={`menu-item ${activePage === 'Chat' ? 'active' : ''}`}
            onClick={() => setActivePage('Chat')}
          >
            <span>&#10022;</span>
            AI Chat
          </button>

          <button
            className={`menu-item ${activePage === 'History' ? 'active' : ''}`}
            onClick={() => setActivePage('History')}
          >
            <span>&#10022;</span>
            Chat History
          </button>
        </div>


        <section className="sidebar-history">
          <p className="sidebar-label sidebar-history-heading">
            RECENT CONVERSATIONS
          </p>

          <div className="sidebar-history-list">

            {conversationsLoading && conversations.length === 0 && (
              <p className="sidebar-empty">
                Loading conversations...
              </p>
            )}

            {!conversationsLoading && conversations.length === 0 && (
              <p className="sidebar-empty">
                No conversations yet
              </p>
            )}

            {sortedConversations.slice(0, 30).map((conversation) => (
              <button
                className={`history-link ${
                  conversation.conversation_id === conversationId
                    ? 'active'
                    : ''
                }`}
                key={conversation.conversation_id}
                onClick={() =>
                  handleOpenConversation(conversation.conversation_id)
                }
                title={conversation.title}
                type="button"
              >
                <span className="history-link-text">
                  {conversation.title || 'Untitled conversation'}
                </span>
              </button>
            ))}

          </div>
        </section>


        <div className="sidebar-bottom">

          <div className="profile">
            <div className="avatar">
              {(user.full_name || 'U').charAt(0).toUpperCase()}
            </div>

            <div className="profile-text">
              <strong>{user.full_name}</strong>
              <p>{user.email}</p>
            </div>
          </div>


          <button
            type="button"
            onClick={handleLogout}
            style={logoutButtonStyle}
          >
            &#8592; Logout
          </button>

        </div>
      </aside>


      <main className="main-area">

        <header className="topbar">
          <div>
            <span className="breadcrumb">Nexora / </span>
            <strong>
              {activePage === 'Chat' ? 'AI Assistant' : 'Chat History'}
            </strong>
          </div>

          <div className="topbar-right">
            <div className="online-status">AI Assistant</div>

            <div className="top-avatar">
              {(user.full_name || 'U').charAt(0).toUpperCase()}
            </div>
          </div>
        </header>


        <div className="page-content">

          {activePage === 'Chat' && (
            <section className="chat-panel">

              <div className="chat-header">
                <div className="chat-heading">
                  <div className="stat-icon purple">&#10022;</div>

                  <div>
                    <h2>Nexora AI</h2>
                    <p>Your general-purpose AI assistant</p>
                  </div>
                </div>

                <span className="chat-status">READY</span>
              </div>


              <div className="provider-selector">
                <label htmlFor="provider-select">
                  AI Provider
                </label>

                {import.meta.env.PROD ? (
                  <>
                    <select
                      id="provider-select"
                      value="gemini"
                      disabled
                    >
                      <option value="gemini">Gemini (Cloud AI)</option>
                    </select>
                    <p>Powered by Google Gemini.</p>
                  </>
                ) : (
                  <>
                    <select
                      id="provider-select"
                      value={provider}
                      onChange={(event) => setProvider(event.target.value)}
                      disabled={chatLoading}
                    >
                      <option value="ollama">Ollama (Local AI)</option>
                      <option value="gemini">Gemini (Cloud AI)</option>
                    </select>

                    <p>
                      {provider === 'gemini'
                        ? 'Using Google Gemini Cloud AI.'
                        : 'Using Ollama Local AI.'}
                    </p>
                  </>
                )}
              </div>


              <div className="chat-actions">
                <span>
                  {messages.filter(
                    (message) => message.role === 'user'
                  ).length}
                  {' '}questions in this conversation
                </span>

                <button
                  type="button"
                  onClick={handleNewChat}
                  disabled={chatLoading}
                >
                  + New Chat
                </button>
              </div>


              {conversationError && (
                <div className="upload-message">
                  {conversationError}
                </div>
              )}


              <div className="chat-messages">

                {messages.length === 0 && (
                  <div className="chat-welcome">
                    <div className="welcome-icon">&#10022;</div>

                    <h2>How can I help you?</h2>

                    <p>
                      Ask me anything. I can help with learning,
                      programming, technology, writing, mathematics,
                      business and everyday questions.
                    </p>

                    <div className="suggestion">
                      Try: "Explain artificial intelligence in simple terms."
                    </div>
                  </div>
                )}


                {messages.map((message, index) => (
                  <div
                    className={`chat-message ${message.role}`}
                    key={`${index}-${message.role}`}
                  >
                    <strong>
                      {message.role === 'user' ? 'You' : 'Nexora AI'}
                    </strong>

                    {message.role === 'assistant' ? (
                      <div className="markdown-answer">
                        <ReactMarkdown remarkPlugins={[remarkGfm]}>
                          {normalizeMarkdown(message.text)}
                        </ReactMarkdown>
                      </div>
                    ) : (
                      <p>{message.text}</p>
                    )}

                    {message.role === 'assistant' && message.provider && (
                      <div className="provider-info">
                        Answered using: {message.provider}
                        {message.fallbackUsed &&
                          ' (Automatic provider fallback used)'}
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


              <div className="chat-input-area">
                <textarea
                  value={question}
                  onChange={(event) => setQuestion(event.target.value)}
                  onKeyDown={handleKeyDown}
                  placeholder="Ask Nexora anything..."
                  disabled={chatLoading}
                  rows={2}
                />

                <button
                  type="button"
                  onClick={handleSendMessage}
                  disabled={!question.trim() || chatLoading}
                >
                  {chatLoading ? 'Thinking...' : 'Send'}
                </button>
              </div>


              <p className="chat-disclaimer">
                AI responses may occasionally be inaccurate.
                Verify important information before relying on it.
              </p>

            </section>
          )}


          {activePage === 'History' && (
            <section className="documents-panel">

              <div className="panel-heading">
                <div>
                  <h2>Chat History</h2>
                  <p>Your saved conversations</p>
                </div>

                <button
                  className="primary-button"
                  onClick={handleNewChat}
                  disabled={chatLoading}
                >
                  + New Chat
                </button>
              </div>


              {conversationError && (
                <div className="upload-message">
                  {conversationError}
                </div>
              )}


              {conversationsLoading ? (
                <div className="empty-state">
                  <p>Loading conversations...</p>
                </div>
              ) : conversations.length === 0 ? (
                <div className="empty-state">
                  <span>&#9675;</span>
                  <h3>No conversations yet</h3>
                  <p>Your saved conversations will appear here.</p>
                </div>
              ) : (
                sortedConversations.map((conversation) => (
                  <div
                    className="history-row"
                    key={conversation.conversation_id}
                    onClick={() =>
                      handleOpenConversation(conversation.conversation_id)
                    }
                    role="button"
                    tabIndex={0}
                    onKeyDown={(event) => {
                      if (event.key === 'Enter') {
                        handleOpenConversation(conversation.conversation_id)
                      }
                    }}
                  >
                    <div className="history-row-info">
                      <span>&#9675;</span>

                      <div className="history-row-details">
                        <strong>{conversation.title}</strong>

                        <p>
                          {conversation.updated_at
                            ? new Date(
                                conversation.updated_at
                              ).toLocaleString()
                            : ''}
                        </p>
                      </div>
                    </div>

                    <div className="history-row-actions">
                      <button
                        type="button"
                        title="Rename conversation"
                        onClick={(event) =>
                          handleRenameConversation(conversation, event)
                        }
                      >
                        âœï¸
                      </button>

                      <button
                        type="button"
                        title="Delete conversation"
                        onClick={(event) =>
                          handleDeleteConversation(conversation, event)
                        }
                      >
                        &#128465;
                      </button>
                    </div>
                  </div>
                ))
              )}

            </section>
          )}

        </div>


        <footer className="main-footer">
          Nexora AI <span>&#183;</span> Powered by React and FastAPI
        </footer>

      </main>
    </div>
  )
}


// Authentication styles.
const loadingScreenStyle = {
  minHeight: '100vh',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  background: '#f5f6fb',
  color: '#5146a5',
  fontSize: '17px',
}

const authPageStyle = {
  minHeight: '100vh',
  display: 'flex',
  alignItems: 'center',
  justifyContent: 'center',
  padding: '24px',
  background: 'linear-gradient(135deg, #eef0ff, #f8f9ff)',
  fontFamily: 'Arial, sans-serif',
}

const authCardStyle = {
  width: '100%',
  maxWidth: '430px',
  boxSizing: 'border-box',
  background: '#ffffff',
  padding: '38px',
  borderRadius: '18px',
  boxShadow: '0 15px 50px rgba(40, 40, 90, 0.12)',
}

const authBrandStyle = {
  textAlign: 'center',
  marginBottom: '30px',
}

const authLogoStyle = {
  width: '76px',
  height: '76px',
  margin: '0 auto 14px',
  borderRadius: '20px',
  display: 'block',
  objectFit: 'contain',
  boxShadow: '0 8px 24px rgba(119, 76, 220, 0.2)',
}

const authTitleStyle = {
  margin: '0 0 8px',
  color: '#24233a',
  fontSize: '28px',
}

const authSubtitleStyle = {
  color: '#77778b',
  margin: 0,
}

const authTaglineStyle = {
  color: '#6558d3',
  fontSize: '13px',
  marginTop: '12px',
}

const authHeadingStyle = {
  color: '#29283d',
  fontSize: '21px',
  marginBottom: '8px',
}

const authDescriptionStyle = {
  color: '#77778b',
  fontSize: '14px',
  marginBottom: '24px',
  lineHeight: 1.5,
}

const authErrorStyle = {
  background: '#fff0f0',
  border: '1px solid #ffcaca',
  color: '#bd3030',
  padding: '12px',
  borderRadius: '8px',
  marginBottom: '18px',
  fontSize: '14px',
}

const authFieldStyle = {
  marginBottom: '17px',
}

const authPasswordFieldStyle = {
  marginBottom: '22px',
}

const authLabelStyle = {
  display: 'block',
  color: '#414056',
  fontSize: '13px',
  fontWeight: 'bold',
  marginBottom: '8px',
}

const authInputStyle = {
  width: '100%',
  boxSizing: 'border-box',
  padding: '12px',
  border: '1px solid #dedeea',
  borderRadius: '8px',
  outline: 'none',
  fontSize: '14px',
  color: '#29283d',
  background: '#ffffff',
}

const authHintStyle = {
  color: '#88889a',
  fontSize: '12px',
  marginTop: '7px',
}

const forgotLinkContainerStyle = {
  textAlign: 'right',
  marginTop: '10px',
}

const forgotLinkStyle = {
  border: 'none',
  background: 'none',
  color: '#6558d3',
  fontSize: '13px',
  fontWeight: 'bold',
  cursor: 'pointer',
  padding: 0,
}

const authSubmitStyle = {
  width: '100%',
  padding: '13px',
  border: 'none',
  borderRadius: '9px',
  background: '#6558d3',
  color: '#ffffff',
  fontSize: '15px',
  fontWeight: 'bold',
}

const forgotSuccessStyle = {
  background: '#effaf2',
  border: '1px solid #bce5c5',
  color: '#26743b',
  padding: '12px',
  borderRadius: '8px',
  marginTop: '16px',
  fontSize: '13px',
}

const authSwitchContainerStyle = {
  textAlign: 'center',
  marginTop: '23px',
  color: '#77778b',
  fontSize: '14px',
}

const authSwitchButtonStyle = {
  border: 'none',
  background: 'none',
  color: '#6558d3',
  fontWeight: 'bold',
  cursor: 'pointer',
  marginLeft: '5px',
}

const authFooterStyle = {
  textAlign: 'center',
  color: '#aaaabc',
  fontSize: '11px',
  marginTop: '28px',
  marginBottom: 0,
}

const logoutButtonStyle = {
  width: '100%',
  marginTop: '14px',
  padding: '10px',
  border: '1px solid rgba(255,255,255,0.2)',
  borderRadius: '8px',
  background: 'transparent',
  color: 'inherit',
  cursor: 'pointer',
  textAlign: 'left',
}


export default App



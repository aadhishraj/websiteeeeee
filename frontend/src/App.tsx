import { useCallback, useEffect, useRef, useState, type MouseEvent, type WheelEvent } from 'react'
import ChatPanel from './components/ChatPanel'
import DocumentStudio from './components/DocumentStudio'
import Navbar from './components/Navbar'
import WebsitePreview from './components/WebsitePreview'
import WorkflowPanel from './components/WorkflowPanel'
import { mapWorkflowSteps } from './workflowUtils'
import type {
  ActivityTab,
  AIChatResponse,
  AuditEvent,
  BrowserView,
  ChatMessage,
  CookieConsentChoice,
  WorkflowStep,
} from './types'

type AppPage = 'browser' | 'documents'
type MobilePaneTab = 'preview' | 'assistant' | 'workflow'

function App() {
  const [activePage, setActivePage] = useState<AppPage>(
    () => window.location.pathname === '/documents' ? 'documents' : 'browser',
  )
  const [mobileTab, setMobileTab] = useState<MobilePaneTab>('preview')
  const [url, setUrl] = useState('https://www.philips.co.in/')
  const [loadedUrl, setLoadedUrl] = useState(url)
  const [browserView, setBrowserView] = useState<BrowserView | null>(null)
  const [isLoading, setIsLoading] = useState(false)
  const [browserError, setBrowserError] = useState('')
  const [chatText, setChatText] = useState('')
  const [activityTab, setActivityTab] = useState<ActivityTab>('Workflow')
  const [messages, setMessages] = useState<ChatMessage[]>([])
  const [workflowSteps, setWorkflowSteps] = useState<WorkflowStep[]>([])
  const [actionHistory, setActionHistory] = useState<string[]>([])
  const [isChatLoading, setIsChatLoading] = useState(false)
  const [confirmingId, setConfirmingId] = useState<string | null>(null)
  const [consentingId, setConsentingId] = useState<string | null>(null)
  const [aiStatus, setAiStatus] = useState('Checking')
  const [approvedOrigins, setApprovedOrigins] = useState<string[]>([])
  const scrollTimer = useRef<number | null>(null)
  const queuedScroll = useRef({ x: 0, y: 0, deltaY: 0 })
  const chatEndRef = useRef<HTMLDivElement>(null)

  const navigateTo = (page: AppPage) => {
    const path = page === 'documents' ? '/documents' : '/'
    if (window.location.pathname !== path) {
      window.history.pushState({ intentFlowPage: page }, '', path)
    }
    setActivePage(page)
  }

  useEffect(() => {
    const syncPageFromHistory = () => {
      setActivePage(window.location.pathname === '/documents' ? 'documents' : 'browser')
    }
    window.addEventListener('popstate', syncPageFromHistory)
    return () => window.removeEventListener('popstate', syncPageFromHistory)
  }, [])

  const refreshActionHistory = useCallback(async () => {
    try {
      const response = await fetch('http://127.0.0.1:8000/audit/history')
      if (!response.ok) throw new Error('Could not load the action audit history.')
      const data = await response.json() as { events: AuditEvent[] }
      setActionHistory(data.events.map((event) => {
        const step = event.step_index === null ? '' : `Step ${event.step_index + 1} `
        const site = event.origin || 'Browser'
        return `${step}${event.action} · ${event.category} · ${event.outcome} · ${site}`
      }))
    } catch (error) {
      console.error('Could not refresh action audit history.', error)
    }
  }, [])

  const refreshSitePermissions = useCallback(async () => {
    try {
      const response = await fetch('http://127.0.0.1:8000/browser/permissions')
      if (!response.ok) throw new Error('Could not load website permissions.')
      const data = await response.json() as { origins: string[] }
      setApprovedOrigins(data.origins)
    } catch (error) {
      console.error('Could not refresh website permissions.', error)
    }
  }, [])

  const revokeOrigin = useCallback(async (origin: string) => {
    const response = await fetch('http://127.0.0.1:8000/browser/permissions/revoke', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ origin }),
    })
    const data = await response.json()
    if (!response.ok) throw new Error(data.detail || 'Could not revoke website access.')
    setApprovedOrigins(data.origins)
    if (data.browser) {
      setBrowserView(data.browser)
      setLoadedUrl(data.browser.url)
      setUrl('')
    }
    void refreshActionHistory()
  }, [refreshActionHistory])

  useEffect(() => {
    fetch('http://127.0.0.1:8000/health')
      .then(async (response) => {
        if (!response.ok) throw new Error('Backend is unavailable.')
        const health = await response.json() as { gemini_configured: boolean }
        setAiStatus(health.gemini_configured ? 'Online' : 'API key needed')
      })
      .catch(() => setAiStatus('Offline'))
    void refreshActionHistory()
    void refreshSitePermissions()
  }, [refreshActionHistory, refreshSitePermissions])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isChatLoading])

  const loadWebsite = async () => {
    if (!url.trim()) {
      setBrowserError('Enter a website URL.')
      setMobileTab('preview')
      return
    }

    setMobileTab('preview')
    setBrowserError('')
    setIsLoading(true)
    try {
      const response = await fetch('http://127.0.0.1:8000/browser/load', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ url }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Unable to load the website.')
      setBrowserView(data)
      setLoadedUrl(data.url)
      setUrl(data.url)
      void refreshSitePermissions()
    } catch (error) {
      setBrowserError(error instanceof Error ? error.message : 'Unable to load the website.')
    } finally {
      setIsLoading(false)
      void refreshActionHistory()
    }
  }

  const runBrowserAction = async (action: 'back' | 'forward' | 'refresh') => {
    setIsLoading(true)
    setBrowserError('')
    try {
      const response = await fetch(`http://127.0.0.1:8000/browser/${action}`, { method: 'POST' })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Browser action failed.')
      setBrowserView(data)
      setLoadedUrl(data.url)
      setUrl(data.url)
    } catch (error) {
      setBrowserError(error instanceof Error ? error.message : 'Browser action failed.')
    } finally {
      setIsLoading(false)
      void refreshActionHistory()
    }
  }

  const interactWithBrowser = async (x: number, y: number, deltaY?: number) => {
    setBrowserError('')
    setIsLoading(true)
    try {
      const response = await fetch('http://127.0.0.1:8000/browser/interact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ x, y, delta_y: deltaY }),
      })
      const data = await response.json()
      if (!response.ok) throw new Error(data.detail || 'Browser interaction failed.')
      setBrowserView(data)
      setLoadedUrl(data.url)
      setUrl(data.url)
    } catch (error) {
      setBrowserError(error instanceof Error ? error.message : 'Browser interaction failed.')
    } finally {
      setIsLoading(false)
      void refreshActionHistory()
    }
  }

  const handlePreviewClick = (event: MouseEvent<HTMLImageElement>) => {
    const bounds = event.currentTarget.getBoundingClientRect()
    const x = Math.round(((event.clientX - bounds.left) / bounds.width) * 1280)
    const y = Math.round(((event.clientY - bounds.top) / bounds.height) * 720)
    void interactWithBrowser(x, y)
  }

  const handlePreviewWheel = (event: WheelEvent<HTMLImageElement>) => {
    event.preventDefault()
    const bounds = event.currentTarget.getBoundingClientRect()
    queuedScroll.current.x = Math.round(((event.clientX - bounds.left) / bounds.width) * 1280)
    queuedScroll.current.y = Math.round(((event.clientY - bounds.top) / bounds.height) * 720)
    queuedScroll.current.deltaY += event.deltaY
    if (scrollTimer.current !== null) window.clearTimeout(scrollTimer.current)
    scrollTimer.current = window.setTimeout(() => {
      const { x, y, deltaY } = queuedScroll.current
      queuedScroll.current.deltaY = 0
      void interactWithBrowser(x, y, deltaY)
      scrollTimer.current = null
    }, 120)
  }

  const sendMessage = async (suggestedMessage?: string) => {
    const value = (suggestedMessage ?? chatText).trim()
    if (!value || isChatLoading) return
    const history = messages.slice(-8).map(({ role, text }) => ({ role, content: text }))
    setMessages((current) => [...current, { id: crypto.randomUUID(), role: 'user', text: value }])
    setChatText('')
    setIsChatLoading(true)
    try {
      const response = await fetch('http://127.0.0.1:8000/ai/chat', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ message: value, history }),
      })
      const data = await response.json() as AIChatResponse
      if (!response.ok) throw new Error(data.detail || 'The assistant could not process this request.')

      const chatMessage: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'assistant',
        text: data.reply,
        steps: data.steps,
        stepResults: data.step_results,
        requiresConfirmation: data.requires_confirmation,
        confirmationId: data.confirmation_id,
        cookieConsent: data.cookie_consent,
        executionError: data.execution_error,
        clarificationQuestion: data.clarification_question,
        comparison: data.comparison,
        paymentInvestigation: data.payment_investigation,
      }
      setMessages((current) => [...current, chatMessage])
      setBrowserView(data.browser)
      setLoadedUrl(data.browser.url)
      setUrl(data.browser.url)
      setWorkflowSteps(mapWorkflowSteps(data.steps, data.step_results, data.requires_confirmation))
    } catch (error) {
      setMessages((current) => [...current, {
        id: crypto.randomUUID(),
        role: 'assistant',
        text: error instanceof Error ? error.message : 'The assistant could not process this request.',
        isError: true,
      }])
    } finally {
      setIsChatLoading(false)
      void refreshActionHistory()
    }
  }

  const confirmPlan = async (confirmationId: string, messageId: string) => {
    setConfirmingId(confirmationId)
    try {
      const response = await fetch('http://127.0.0.1:8000/ai/confirm', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirmation_id: confirmationId }),
      })
      const data = await response.json() as AIChatResponse
      if (!response.ok) throw new Error(data.detail || 'The action could not be confirmed.')
      setMessages((current) => current.map((message) => message.id === messageId
        ? {
          ...message,
          text: data.reply,
          steps: data.steps,
          stepResults: data.step_results,
          requiresConfirmation: data.requires_confirmation,
          confirmationId: data.confirmation_id,
          cookieConsent: data.cookie_consent,
          executionError: data.execution_error,
          clarificationQuestion: data.clarification_question,
        }
        : message))
      setBrowserView(data.browser)
      setLoadedUrl(data.browser.url)
      setUrl(data.browser.url)
      setWorkflowSteps(mapWorkflowSteps(data.steps, data.step_results, data.requires_confirmation))
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'The action could not be confirmed.'
      setMessages((current) => current.map((message) => message.id === messageId
        ? { ...message, requiresConfirmation: false, confirmationId: null, executionError: detail }
        : message))
    } finally {
      setConfirmingId(null)
      void refreshActionHistory()
    }
  }

  const cancelPlan = async (confirmationId: string, messageId: string) => {
    try {
      const response = await fetch('http://127.0.0.1:8000/ai/cancel', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirmation_id: confirmationId }),
      })
      if (!response.ok) throw new Error('The plan could not be cancelled.')
      setMessages((current) => current.map((message) => message.id === messageId
        ? { ...message, requiresConfirmation: false, confirmationId: null, executionError: 'Plan cancelled.' }
        : message))
      setWorkflowSteps((current) => current.map((step) => ({ ...step, detail: 'Cancelled' })))
    } catch {
      setMessages((current) => current.map((message) => message.id === messageId
        ? { ...message, executionError: 'Could not cancel this plan. It will expire in five minutes.' }
        : message))
    } finally {
      void refreshActionHistory()
    }
  }

  const chooseCookieConsent = async (
    confirmationId: string,
    choice: CookieConsentChoice,
    messageId: string,
  ) => {
    setConsentingId(confirmationId)
    try {
      const response = await fetch('http://127.0.0.1:8000/ai/cookie-consent', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ confirmation_id: confirmationId, choice }),
      })
      const data = await response.json() as AIChatResponse
      if (!response.ok) throw new Error(data.detail || 'Could not handle the website overlay.')
      setMessages((current) => current.map((message) => message.id === messageId
        ? {
          ...message,
          text: data.reply,
          steps: data.steps,
          stepResults: data.step_results,
          requiresConfirmation: data.requires_confirmation,
          confirmationId: data.confirmation_id,
          cookieConsent: data.cookie_consent,
          executionError: data.execution_error,
          clarificationQuestion: data.clarification_question,
        }
        : message))
      setBrowserView(data.browser)
      setLoadedUrl(data.browser.url)
      setUrl(data.browser.url)
      setWorkflowSteps(mapWorkflowSteps(data.steps, data.step_results, data.requires_confirmation))
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'Could not handle the website overlay.'
      setMessages((current) => current.map((message) => message.id === messageId
        ? { ...message, executionError: detail }
        : message))
    } finally {
      setConsentingId(null)
      void refreshActionHistory()
    }
  }

  const openHistoryView = () => {
    if (activePage !== 'browser') navigateTo('browser')
    setActivityTab('History')
    setMobileTab('workflow')
  }

  return (
    <main className="flex h-dvh min-h-0 w-full flex-col overflow-hidden bg-[#090d1e] text-[#edf1ff]">
      <Navbar
        activePage={activePage}
        url={url}
        approvedOrigins={approvedOrigins}
        onPageChange={navigateTo}
        onOpenHistory={openHistoryView}
        onUrlChange={setUrl}
        onLoadWebsite={() => void loadWebsite()}
        onRevokeOrigin={revokeOrigin}
      />
      {activePage === 'documents' ? (
        <DocumentStudio />
      ) : (
        <>
          <nav
            aria-label="Mobile workspace view"
            className="flex shrink-0 border-b border-[#252d4e] bg-[#0e1326] px-2 md:hidden"
          >
            {([
              { id: 'preview', label: 'Preview' },
              { id: 'assistant', label: 'AI Assistant' },
              { id: 'workflow', label: 'Activity' },
            ] as const).map((tab) => {
              const active = mobileTab === tab.id
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => setMobileTab(tab.id)}
                  className={`relative flex flex-1 items-center justify-center gap-1.5 py-2.5 text-[11px] font-bold transition ${active ? 'text-[#c9d4ff]' : 'text-[#7b87a8]'}`}
                >
                  <span>{tab.label}</span>
                  {tab.id === 'assistant' && messages.length > 0 && (
                    <span className="rounded-full bg-[#2b345b] px-1.5 py-0.5 text-[9px] text-[#b9c6ff]">
                      {messages.length}
                    </span>
                  )}
                  {tab.id === 'workflow' && isChatLoading && (
                    <span className="h-1.5 w-1.5 animate-pulse rounded-full bg-[#53d5a1]" />
                  )}
                  {active && <span className="absolute bottom-0 left-1/2 h-[2px] w-12 -translate-x-1/2 bg-[#7865e8]" />}
                </button>
              )
            })}
          </nav>
          <section className="flex min-h-0 flex-1 flex-col md:grid md:grid-rows-[minmax(280px,50%)_minmax(0,1fr)] lg:grid-cols-[54%_46%] lg:grid-rows-1">
            <WebsitePreview
              className={`${mobileTab === 'preview' ? 'flex flex-1' : 'hidden md:flex'} min-h-0`}
              browserView={browserView}
              isLoading={isLoading}
              browserError={browserError}
              loadedUrl={loadedUrl}
              onBack={() => void runBrowserAction('back')}
              onForward={() => void runBrowserAction('forward')}
              onRefresh={() => void runBrowserAction('refresh')}
              onPreviewClick={handlePreviewClick}
              onPreviewWheel={handlePreviewWheel}
            />
            <div
              className={`${mobileTab === 'preview' ? 'hidden md:grid' : 'flex flex-1 md:grid'} min-h-0 flex-col md:grid-cols-[1.35fr_0.65fr] md:grid-rows-1 lg:grid-cols-1 lg:grid-rows-[minmax(0,1fr)_minmax(160px,34%)]`}
            >
              <ChatPanel
                className={`${mobileTab === 'assistant' ? 'flex flex-1' : 'hidden md:flex'} min-h-0`}
                messages={messages}
                chatText={chatText}
                aiStatus={aiStatus}
                isChatLoading={isChatLoading}
                confirmingId={confirmingId}
                consentingId={consentingId}
                chatEndRef={chatEndRef}
                onChatTextChange={setChatText}
                onSendMessage={sendMessage}
                onConfirmPlan={confirmPlan}
                onCancelPlan={cancelPlan}
                onCookieChoice={chooseCookieConsent}
              />
              <WorkflowPanel
                className={`${mobileTab === 'workflow' ? 'flex flex-1' : 'hidden md:flex'} min-h-0`}
                activityTab={activityTab}
                workflowSteps={workflowSteps}
                actionHistory={actionHistory}
                isChatLoading={isChatLoading}
                onActivityTabChange={setActivityTab}
              />
            </div>
          </section>
        </>
      )}
    </main>
  )
}

export default App

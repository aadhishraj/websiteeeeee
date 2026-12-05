import { useEffect, useRef, useState, type WheelEvent } from 'react'
import {
  ArrowLeft,
  ArrowRight,
  Check,
  ChevronDown,
  Clock3,
  Globe2,
  History,
  Maximize2,
  Monitor,
  Paperclip,
  RefreshCw,
  Send,
  Settings,
  Sparkles,
  UserRound,
  Zap,
} from 'lucide-react'

type ActivityTab = 'Workflow' | 'Status' | 'History'

type BrowserView = {
  loaded: boolean
  url: string
  title: string
  image: string
}

type PlannedAction = {
  action: 'click' | 'navigate'
  target: string
}

type ExecutedAction = PlannedAction & { url: string }

type AIChatResponse = {
  detail?: string
  intent: string
  reply: string
  actions: PlannedAction[]
  requires_confirmation: boolean
  confirmation_id: string | null
  executed_actions: ExecutedAction[]
  execution_error: string | null
  browser: BrowserView
}

type WorkflowStep = {
  label: string
  detail: string
  done: boolean
}

type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  text: string
  actions?: PlannedAction[]
  requiresConfirmation?: boolean
  confirmationId?: string | null
  executedActions?: PlannedAction[]
  executionError?: string | null
  isError?: boolean
}

function PhilipsPreview() {
  return (
    <div className="h-full min-h-0 bg-[#f4f7fb] text-[#091d38]">
      <div className="h-12 bg-white px-5 flex items-center justify-between shadow-[0_1px_0_rgba(15,23,42,.08)]">
        <div className="flex items-center gap-1.5">
          <div className="h-7 w-7 rounded-full border-[6px] border-[#0b5f9d] border-r-[#3ca1df]" />
          <div className="text-[20px] font-bold tracking-[-1px] text-[#087ac1]">PHILIPS</div>
        </div>
        <div className="hidden sm:flex items-center gap-5 text-[10px] font-semibold text-[#253858]">
          <span>Products⌄</span><span>Support⌄</span><span>About Us⌄</span>
        </div>
        <div className="flex items-center gap-3 text-[#253858]">⌕ <span>♙</span> <span>♙</span></div>
      </div>

      <div className="relative h-[43%] min-h-[210px] overflow-hidden bg-[#0e58a7]">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_20%,#54b7ff_0%,#1e73c3_20%,#103d86_72%)]" />
        <div className="absolute left-7 top-1/2 -translate-y-1/2 z-10">
          <h2 className="text-[27px] sm:text-[30px] font-bold text-white leading-tight">Welcome to Philips</h2>
          <p className="mt-2 text-[15px] leading-snug text-white/90">Innovation for a healthier,<br />brighter life</p>
          <button className="mt-5 rounded-full bg-white px-4 py-2 text-[11px] font-bold text-[#102a52]">
            Explore Products <span className="ml-2">→</span>
          </button>
        </div>
        <div className="absolute right-5 bottom-[-30px] h-[220px] w-[220px] rounded-[50%_50%_45%_45%] bg-[#8ebfff]/30" />
        <div className="absolute right-16 bottom-0 w-[118px] h-[205px]">
          <div className="absolute right-0 bottom-0 w-[118px] h-[170px] rounded-t-full bg-[#5d9dd3]" />
          <div className="absolute left-3 top-1 h-[58px] w-[58px] rounded-full bg-[#d7ad91] shadow-[0_12px_30px_rgba(2,34,79,.25)]" />
          <div className="absolute left-7 top-12 h-[135px] w-[90px] rounded-t-full bg-[#e2efff]" />
        </div>
      </div>

      <div className="px-5 pt-4 pb-5">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-[20px] font-bold">Popular Categories</h3>
          <button className="text-[11px] font-bold text-[#087ac1]">View all →</button>
        </div>
        <div className="grid grid-cols-3 gap-3">
          {[
            ['Audio', 'headphones', '🎧'],
            ['Personal Care', 'shaver', '⚫'],
            ['Home Appliances', 'air fryer', '◉'],
          ].map(([title, label, icon]) => (
            <div key={title} className="relative h-[145px] overflow-hidden rounded-lg border border-[#dde5ef] bg-white p-3">
              <div className="absolute right-2 bottom-4 text-[64px] leading-none opacity-90">{icon}</div>
              <div className="absolute bottom-3 left-3 z-10 max-w-[70px] text-[11px] font-bold leading-tight">{title}<br />&amp; {label}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function App() {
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
  const [aiStatus, setAiStatus] = useState('Checking')
  const scrollTimer = useRef<number | null>(null)
  const queuedScroll = useRef({ x: 0, y: 0, deltaY: 0 })
  const chatEndRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    fetch('http://127.0.0.1:8000/health')
      .then(async (response) => {
        if (!response.ok) throw new Error('Backend is unavailable.')
        const health = await response.json() as { gemini_configured: boolean }
        setAiStatus(health.gemini_configured ? 'Online' : 'API key needed')
      })
      .catch(() => setAiStatus('Offline'))
  }, [])

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: 'smooth' })
  }, [messages, isChatLoading])

  const loadWebsite = async () => {
    if (!url.trim()) {
      setBrowserError('Enter a website URL.')
      return
    }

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
    } catch (error) {
      setBrowserError(error instanceof Error ? error.message : 'Unable to load the website.')
    } finally {
      setIsLoading(false)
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
    }
  }

  const handlePreviewClick = (event: React.MouseEvent<HTMLImageElement>) => {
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

  const sendMessage = async () => {
    const value = chatText.trim()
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

      const executedActions = data.executed_actions
      const actions = data.actions
      const chatMessage: ChatMessage = {
        id: crypto.randomUUID(),
        role: 'assistant',
        text: data.reply,
        actions,
        requiresConfirmation: data.requires_confirmation,
        confirmationId: data.confirmation_id,
        executedActions,
        executionError: data.execution_error,
      }
      setMessages((current) => [...current, chatMessage])
      setBrowserView(data.browser)
      setLoadedUrl(data.browser.url)
      setUrl(data.browser.url)
      setWorkflowSteps(actions.map((action, index) => {
        const done = index < executedActions.length
        return {
          label: `${action.action === 'navigate' ? 'Open' : 'Click'} ${action.target}`,
          detail: done ? 'Completed' : data.requires_confirmation ? 'Waiting for confirmation' : data.execution_error || 'Waiting',
          done,
        }
      }))
      if (executedActions.length) {
        setActionHistory((current) => [
          ...executedActions.map((action) => `${action.action}: ${action.target}`),
          ...current,
        ].slice(0, 20))
      }
      if (data.execution_error) {
        setActionHistory((current) => [`Blocked: ${data.execution_error}`, ...current].slice(0, 20))
      }
    } catch (error) {
      setMessages((current) => [...current, {
        id: crypto.randomUUID(),
        role: 'assistant',
        text: error instanceof Error ? error.message : 'The assistant could not process this request.',
        isError: true,
      }])
    } finally {
      setIsChatLoading(false)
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
      const executedActions = data.executed_actions
      setMessages((current) => current.map((message) => message.id === messageId
        ? { ...message, requiresConfirmation: false, confirmationId: null, executedActions, executionError: data.execution_error }
        : message))
      setBrowserView(data.browser)
      setLoadedUrl(data.browser.url)
      setUrl(data.browser.url)
      setWorkflowSteps((current) => current.map((step, index) => ({
        ...step,
        done: index < executedActions.length,
        detail: index < executedActions.length ? 'Completed' : data.execution_error || 'Waiting',
      })))
      setActionHistory((current) => [
        ...executedActions.map((action) => `${action.action}: ${action.target}`),
        ...(data.execution_error ? [`Blocked: ${data.execution_error}`] : []),
        ...current,
      ].slice(0, 20))
    } catch (error) {
      const detail = error instanceof Error ? error.message : 'The action could not be confirmed.'
      setMessages((current) => current.map((message) => message.id === messageId
        ? { ...message, requiresConfirmation: false, confirmationId: null, executionError: detail }
        : message))
    } finally {
      setConfirmingId(null)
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
    }
  }
  return (
    <main className="h-screen min-h-[720px] w-full overflow-hidden bg-[#090d1e] text-[#edf1ff]">
      <header className="h-[88px] border-b border-[#252d4e] bg-[#11162c] px-4 lg:px-6 flex items-center">
        <div className="flex min-w-[280px] flex-1 items-center">
          <div className="mr-3 grid h-11 w-11 place-items-center">
            <Sparkles size={30} fill="#dbe5ff" className="text-[#8fafff]" />
          </div>
          <div>
            <div className="text-[20px] font-bold tracking-[.2px]">IntentFlow AI</div>
            <div className="text-[12px] text-[#9ea7c7]">Browse · Ask · Get It Done</div>
          </div>
        </div>

        <div className="hidden md:flex w-[35%] max-w-[520px] items-center gap-2">
          <div className="flex h-[43px] flex-1 items-center gap-3 rounded-lg border border-[#30385a] bg-[#1b2240] px-4">
            <Globe2 size={17} className="text-[#aab4d7]" />
            <input
              value={url}
              onChange={(event) => setUrl(event.target.value)}
              onKeyDown={(event) => event.key === 'Enter' && loadWebsite()}
              className="min-w-0 flex-1 border-0 bg-transparent text-[13px] text-[#dfe4f7] outline-none"
              aria-label="Website URL"
            />
          </div>
          <button
            onClick={loadWebsite}
            className="h-[43px] whitespace-nowrap rounded-lg bg-gradient-to-r from-[#6049d8] to-[#3c74c9] px-5 text-[12px] font-bold shadow-[0_8px_30px_rgba(81,91,220,.22)]"
          >
            ▶ &nbsp; Load Website
          </button>
        </div>

        <div className="flex flex-1 justify-end">
          <div className="hidden sm:flex items-center gap-7">
            <button className="flex flex-col items-center gap-1 text-[#dce2f7]" aria-label="History">
              <History size={20} /><span className="text-[11px]">History</span>
            </button>
            <button className="flex flex-col items-center gap-1 text-[#dce2f7]" aria-label="Settings">
              <Settings size={20} /><span className="text-[11px]">Settings</span>
            </button>
            <button className="grid h-9 w-9 place-items-center rounded-full bg-[#9aabe0] text-[14px] font-bold text-white">A</button>
          </div>
        </div>
      </header>

      <section className="grid h-[calc(100vh-88px)] grid-cols-1 lg:grid-cols-[54%_46%]">
        <div className="hidden lg:flex min-h-0 flex-col border-r border-[#242c49]">
          <div className="h-[56px] shrink-0 flex items-center justify-between px-5">
            <div className="flex items-center gap-2 text-[13px] font-bold text-[#edf1ff]">
              <Monitor size={19} /> Website Preview
            </div>
            <div className="flex items-center gap-2 rounded-md bg-[#142a2b] px-2 py-1 text-[11px] font-semibold text-[#53d5a1]">
              <span className="h-2 w-2 rounded-full bg-[#4edc9b]" /> Live
            </div>
          </div>
          <div className="mx-3 mb-3 flex-1 overflow-hidden rounded-lg bg-white shadow-[0_12px_35px_rgba(0,0,0,.25)]">
            {isLoading && !browserView ? (
              <div className="grid h-full place-items-center bg-[#eef3f8]">
                <div className="flex items-center gap-3 text-sm font-semibold text-[#53627a]">
                  <RefreshCw size={18} className="animate-spin" /> Loading {loadedUrl}
                </div>
              </div>
            ) : browserError && !browserView ? (
              <div className="grid h-full place-items-center bg-[#eef3f8] px-8 text-center">
                <div>
                  <div className="mx-auto mb-3 grid h-10 w-10 place-items-center rounded-full bg-[#fee7e7] text-[#c94a4a]">
                    !
                  </div>
                  <div className="text-sm font-bold text-[#26334d]">Website could not be loaded</div>
                  <div className="mt-2 max-w-md text-xs text-[#718096]">{browserError}</div>
                </div>
              </div>
            ) : browserView?.image ? (
              <div className="relative flex h-full w-full justify-center overflow-hidden bg-[#eef1f6]">
                <img
                  src={`data:image/jpeg;base64,${browserView.image}`}
                  alt={browserView.title || 'Loaded website'}
                  onClick={handlePreviewClick}
                  onWheel={handlePreviewWheel}
                  className="block h-auto w-auto max-h-full max-w-full cursor-crosshair select-none"
                  draggable={false}
                />
                {(isLoading || browserError) && (
                  <div className="pointer-events-none absolute right-3 top-3 max-w-[80%] rounded-full bg-[#11162c]/85 px-3 py-1.5 text-[10px] text-white">
                    {browserError ? browserError : <><RefreshCw size={12} className="mr-1 inline animate-spin" /> Updating page</>}
                  </div>
                )}
              </div>
            ) : (
              <PhilipsPreview />
            )}
          </div>
          <div className="h-[58px] shrink-0 flex items-center gap-4 px-5 text-[#8090b7]">
            <button onClick={() => runBrowserAction('back')} aria-label="Go back" className="transition hover:text-white">
              <ArrowLeft size={18} />
            </button>
            <button onClick={() => runBrowserAction('forward')} aria-label="Go forward" className="transition hover:text-white">
              <ArrowRight size={18} />
            </button>
            <button onClick={() => runBrowserAction('refresh')} aria-label="Refresh page" className="transition hover:text-white">
              <RefreshCw size={16} />
            </button>
            <div className="ml-auto flex items-center gap-3 text-[12px]">100% <ChevronDown size={14} /><Maximize2 size={16} /></div>
          </div>
        </div>

        <div className="grid min-h-0 grid-rows-[66%_34%]">
          <div className="flex min-h-0 flex-col border-b border-[#242c49]">
            <div className="h-[56px] shrink-0 flex items-center justify-between px-5">
              <div className="flex items-center gap-2 text-[13px] font-bold">
                <Sparkles size={20} fill="#edf1ff" /> AI Assistant
              </div>
              <div className={`flex items-center gap-2 rounded-md px-2 py-1 text-[11px] font-semibold ${aiStatus === 'Online' ? 'bg-[#142a2b] text-[#53d5a1]' : 'bg-[#302b22] text-[#e2bd72]'}`}>
                <span className={`h-2 w-2 rounded-full ${aiStatus === 'Online' ? 'bg-[#4edc9b]' : 'bg-[#d6a94f]'}`} /> {aiStatus}
              </div>
            </div>

            <div className="scrollbar-thin min-h-0 flex-1 overflow-y-auto px-5 pb-3">
              {messages.length === 0 && (
                <div className="flex h-full flex-col items-center justify-center text-center">
                  <Sparkles size={25} className="mb-3 text-[#8998e5]" />
                  <div className="text-[13px] font-semibold text-[#dce3f7]">What would you like to do?</div>
                  <div className="mt-1 text-[11px] text-[#7e89aa]">Ask about this page or tell me what to open.</div>
                </div>
              )}
              {messages.map((message) => (
                <div key={message.id} className={`mb-5 flex gap-3 ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
                  {message.role === 'assistant' && (
                    <div className="mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-[#2a3359] text-[#afbbff]">
                      <Sparkles size={17} fill="#dfe5ff" />
                    </div>
                  )}
                  <div className={`max-w-[84%] ${message.role === 'user' ? '' : 'min-w-0 flex-1'}`}>
                    <div className={`mb-1 flex items-center gap-2 text-[10px] text-[#7783a5] ${message.role === 'user' ? 'justify-end' : ''}`}>
                      {message.role === 'user'
                        ? <>You <span className="grid h-7 w-7 place-items-center rounded-full bg-[#a3c4ff]"><UserRound size={15} /></span></>
                        : 'IntentFlow AI'}
                    </div>
                    <div className={`whitespace-pre-wrap rounded-xl px-4 py-3 text-[12px] leading-relaxed ${message.role === 'user' ? 'rounded-tr-sm bg-[#252e50]' : message.isError ? 'border border-[#854c5a] bg-[#38202c] text-[#ffc3c3]' : 'rounded-tl-sm bg-[#171e36] text-[#dce3f7]'}`}>
                      {message.text}
                    </div>
                    {message.actions && message.actions.length > 0 && (
                      <div className="mt-2 rounded-lg border border-[#2c3555] bg-[#11172c] p-3">
                        <div className="mb-2 text-[10px] font-bold uppercase tracking-wide text-[#9aa7cf]">Workflow plan</div>
                        <div className="space-y-2">
                          {message.actions.map((action, index) => {
                            const done = index < (message.executedActions?.length ?? 0)
                            return (
                              <div key={`${action.action}-${action.target}-${index}`} className="flex items-center gap-2 text-[10px]">
                                {done ? <Check size={13} className="text-[#59c89c]" /> : <Clock3 size={13} className="text-[#7480a4]" />}
                                <span className="flex-1">{action.action} <b>{action.target}</b></span>
                                <span className={done ? 'text-[#59c89c]' : 'text-[#7e89aa]'}>{done ? 'Done' : 'Planned'}</span>
                              </div>
                            )
                          })}
                        </div>
                        {message.requiresConfirmation && message.confirmationId && (
                          <div className="mt-3 border-t border-[#2c3555] pt-3">
                            <p className="mb-2 text-[10px] text-[#e3c783]">Please confirm before these actions run.</p>
                            <div className="flex gap-2">
                              <button
                                onClick={() => void confirmPlan(message.confirmationId!, message.id)}
                                disabled={confirmingId === message.confirmationId}
                                className="rounded-md bg-[#5748bb] px-3 py-1.5 text-[10px] font-bold disabled:opacity-50"
                              >
                                {confirmingId === message.confirmationId ? 'Confirming…' : 'Confirm actions'}
                              </button>
                              <button
                                onClick={() => void cancelPlan(message.confirmationId!, message.id)}
                                disabled={confirmingId === message.confirmationId}
                                className="rounded-md border border-[#394362] px-3 py-1.5 text-[10px] text-[#c2c9dc] disabled:opacity-50"
                              >
                                Cancel
                              </button>
                            </div>
                          </div>
                        )}
                        {message.executionError && (
                          <div className="mt-2 text-[10px] text-[#f0a3a3]">{message.executionError}</div>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              ))}

              {isChatLoading && (
                <div className="mb-4 flex items-center gap-3 text-[11px] text-[#9aa7cf]">
                  <Sparkles size={17} className="animate-pulse" /> Planning with Gemini…
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            <div className="h-[64px] shrink-0 flex items-center gap-2 px-5">
              <button className="grid h-9 w-9 place-items-center text-[#8995b6]" aria-label="Attach file"><Paperclip size={17} /></button>
              <input
                value={chatText}
                onChange={(event) => setChatText(event.target.value)}
                onKeyDown={(event) => event.key === 'Enter' && void sendMessage()}
                className="h-[42px] flex-1 rounded-lg border border-[#2c3555] bg-[#171d35] px-4 text-[12px] text-[#dde4f7] outline-none placeholder:text-[#697496]"
                placeholder={aiStatus === 'API key needed' ? 'Configure GEMINI_API_KEY to chat...' : 'Ask anything about this website...'}
                disabled={isChatLoading}
              />
              <button
                onClick={() => void sendMessage()}
                disabled={isChatLoading}
                className="grid h-[42px] w-[42px] place-items-center rounded-lg bg-gradient-to-br from-[#654ce2] to-[#5d78dc]"
                aria-label="Send message"
              >
                {isChatLoading ? <RefreshCw size={17} className="animate-spin" /> : <Send size={17} fill="white" />}
              </button>
            </div>
          </div>

          <div className="min-h-0 bg-[#10162b]">
            <div className="flex h-[44px] border-b border-[#252d4e]">
              {(['Workflow', 'Status', 'History'] as ActivityTab[]).map((tab) => (
                <button
                  key={tab}
                  onClick={() => setActivityTab(tab)}
                  className={`relative flex-1 text-[11px] font-bold ${activityTab === tab ? 'text-[#b8c5ff]' : 'text-[#737f9f]'}`}
                >
                  {tab}
                  {activityTab === tab && <span className="absolute bottom-0 left-1/2 h-[2px] w-10 -translate-x-1/2 bg-[#7865e8]" />}
                </button>
              ))}
            </div>
            <div className="scrollbar-thin h-[calc(100%-44px)] overflow-y-auto px-5 py-3">
              {activityTab === 'Workflow' && (
                workflowSteps.length ? <div className="space-y-2">
                  {workflowSteps.map((step, index) => (
                    <div key={step.label} className="flex items-center gap-3 rounded-md border border-[#252d4d] bg-[#171d33] px-3 py-2">
                      <div className={`grid h-6 w-6 place-items-center rounded-full ${step.done ? 'bg-[#1f7f62] text-[#75dfb5]' : 'border border-[#3a4568] text-[#7480a4]'}`}>
                        {step.done ? <Check size={13} /> : <span className="text-[9px]">{index + 1}</span>}
                      </div>
                      <div className="min-w-0 flex-1">
                        <div className="text-[10px] font-bold">{step.label}</div>
                        <div className="text-[9px] text-[#7e89aa]">{step.detail}</div>
                      </div>
                      {step.done ? <span className="text-[9px] text-[#59c89c]">Done</span> : <Clock3 size={13} className="text-[#7480a4]" />}
                    </div>
                  ))}
                </div> : <div className="py-4 text-center text-[10px] text-[#737f9f]">Your next AI workflow will appear here.</div>
              )}
              {activityTab === 'Status' && (
                <div className="grid grid-cols-2 gap-2">
                  <div className="rounded-md border border-[#252d4d] bg-[#171d33] p-3">
                    <div className="text-[9px] text-[#7e89aa]">Execution</div>
                    <div className="mt-1 flex items-center gap-2 text-[11px] font-bold text-[#61d6a5]">
                      <Zap size={13} /> {isChatLoading ? 'Planning' : workflowSteps.length ? workflowSteps.every((step) => step.done) ? 'Completed' : 'Pending' : 'Idle'}
                    </div>
                  </div>
                  <div className="rounded-md border border-[#252d4d] bg-[#171d33] p-3">
                    <div className="text-[9px] text-[#7e89aa]">Actions completed</div>
                    <div className="mt-1 text-[11px] font-bold">{workflowSteps.filter((step) => step.done).length} / {workflowSteps.length}</div>
                  </div>
                </div>
              )}
              {activityTab === 'History' && (
                actionHistory.length ? <div className="space-y-2 text-[10px]">
                  {actionHistory.map((item, index) => (
                    <div key={`${item}-${index}`} className="flex items-center gap-3 border-b border-[#252d4d] py-2">
                      {item.startsWith('Blocked:') ? <span className="text-[#e7a5a5]">!</span> : <Check size={12} className="text-[#54c99a]" />}
                      <span className="flex-1">{item}</span>
                      <span className="text-[#737f9f]">{index === 0 ? 'Now' : 'Earlier'}</span>
                    </div>
                  ))}
                </div> : <div className="py-4 text-center text-[10px] text-[#737f9f]">No AI actions have run yet.</div>
              )}
            </div>
          </div>
        </div>
      </section>
    </main>
  )
}

export default App

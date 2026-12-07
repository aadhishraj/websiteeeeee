export type ActivityTab = 'Workflow' | 'Status' | 'History'

export type DocumentPreviewData = {
  name: string
  format: 'PDF' | 'DOCX' | 'TXT'
  text: string
  characters: number
  truncated: boolean
  page_count: number | null
}

export type DocumentSection = {
  heading: string
  content: string
  evidence: string[]
}

export type DocumentAIResult = {
  title: string
  summary: string
  summary_evidence: string[]
  sections: DocumentSection[]
  missing_information: string[]
}

export type DocumentReportType =
  | 'work_experience'
  | 'project_report'
  | 'resume'
  | 'custom'

export type AuditEvent = {
  created_at: string
  origin: string
  event_type: string
  action: string
  category: string
  outcome: string
  step_index: number | null
}

export type BrowserView = {
  loaded: boolean
  url: string
  title: string
  image: string
}

export type PlannedStep = {
  label: string
  action: 'click' | 'navigate'
  target: string
  verification: Array<{
    kind: 'url_contains' | 'title_contains' | 'text_visible' | 'control_visible'
    expected: string
  }>
}

export type StepResult = {
  step_index: number
  status: 'verified' | 'blocked' | 'failed' | 'verification_failed' | 'skipped'
  detail: string
  url: string
}

export type CookieConsentChoice = 'necessary' | 'customize' | 'continue' | 'leave'

export type CookieConsentOption = {
  choice: CookieConsentChoice
  label: string
  site_label?: string
}

export type CookieConsentPrompt = {
  confirmation_id: string
  kind: 'cookie_consent' | 'overlay'
  phase: 'consent' | 'customizing' | 'manual'
  requested_action: string
  requested_request: string
  issue: string
  instruction: string
  site_options: string[]
  options: CookieConsentOption[]
}

export type ComparedProduct = {
  name: string
  price: string | null
  material: string | null
  rating: string | null
  features: string[]
  specifications: string[]
}

export type ProductComparison = {
  source_url: string
  products: ComparedProduct[]
  best_value: string | null
  best_value_basis: string
  grounded_in_page_text: boolean
}

export type DemoTransaction = {
  transaction_id: string
  status: string
  amount: string
  currency: string
  failure_code?: string
  failure_message?: string
  occurred_at?: string
  next_step?: string
}

export type PaymentInvestigation = {
  transaction: DemoTransaction | null
  demo_transactions: DemoTransaction[]
  source: string
}

export type AIChatResponse = {
  detail?: string
  intent: string
  reply: string
  steps: PlannedStep[]
  step_results: StepResult[]
  requires_confirmation: boolean
  confirmation_id: string | null
  cookie_consent?: CookieConsentPrompt | null
  execution_error: string | null
  clarification_question: string
  recovery_attempts: number
  comparison?: ProductComparison
  payment_investigation?: PaymentInvestigation
  browser: BrowserView
}

export type WorkflowStep = {
  label: string
  detail: string
  done: boolean
  failed: boolean
}

export type ChatMessage = {
  id: string
  role: 'user' | 'assistant'
  text: string
  steps?: PlannedStep[]
  stepResults?: StepResult[]
  requiresConfirmation?: boolean
  confirmationId?: string | null
  cookieConsent?: CookieConsentPrompt | null
  executionError?: string | null
  clarificationQuestion?: string
  comparison?: ProductComparison
  paymentInvestigation?: PaymentInvestigation
  isError?: boolean
}

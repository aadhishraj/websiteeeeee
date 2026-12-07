import {
  Check,
  Clock3,
  Paperclip,
  RefreshCw,
  Send,
  Sparkles,
  UserRound,
} from 'lucide-react'
import type { RefObject } from 'react'
import type { ChatMessage, CookieConsentChoice } from '../types'

type ChatPanelProps = {
  className?: string
  messages: ChatMessage[]
  chatText: string
  aiStatus: string
  isChatLoading: boolean
  confirmingId: string | null
  consentingId: string | null
  chatEndRef: RefObject<HTMLDivElement | null>
  onChatTextChange: (value: string) => void
  onSendMessage: (suggestedMessage?: string) => Promise<void>
  onConfirmPlan: (confirmationId: string, messageId: string) => Promise<void>
  onCancelPlan: (confirmationId: string, messageId: string) => Promise<void>
  onCookieChoice: (
    confirmationId: string,
    choice: CookieConsentChoice,
    messageId: string,
  ) => Promise<void>
}

function ChatPanel({
  className = '',
  messages,
  chatText,
  aiStatus,
  isChatLoading,
  confirmingId,
  consentingId,
  chatEndRef,
  onChatTextChange,
  onSendMessage,
  onConfirmPlan,
  onCancelPlan,
  onCookieChoice,
}: ChatPanelProps) {
  return (
    <div className={`min-h-0 flex-col border-b border-[#242c49] md:border-r md:border-b-0 lg:border-r-0 lg:border-b ${className || 'flex'}`}>
      <div className="flex h-[48px] shrink-0 items-center justify-between px-3 sm:h-[56px] sm:px-5">
        <div className="flex items-center gap-2 text-[13px] font-bold">
          <Sparkles size={19} fill="#edf1ff" /> AI Assistant
        </div>
        <div className={`flex items-center gap-2 rounded-md px-2 py-1 text-[11px] font-semibold ${aiStatus === 'Online' ? 'bg-[#142a2b] text-[#53d5a1]' : 'bg-[#302b22] text-[#e2bd72]'}`}>
          <span className={`h-2 w-2 rounded-full ${aiStatus === 'Online' ? 'bg-[#4edc9b]' : 'bg-[#d6a94f]'}`} /> {aiStatus}
        </div>
      </div>

      <div className="scrollbar-thin @container min-h-0 flex-1 overflow-y-auto px-3 pb-3 sm:px-5">
        {messages.length === 0 && (
          <div className="flex h-full flex-col items-center justify-center px-2 text-center">
            <Sparkles size={25} className="mb-3 text-[#8998e5]" />
            <div className="text-[13px] font-semibold text-[#dce3f7]">Try an AI feature</div>
            <div className="mt-1 text-[11px] text-[#7e89aa]">Load a product page to compare listings, or try warranty navigation.</div>
            <div className="mt-4 flex max-w-lg flex-wrap justify-center gap-2">
              <button
                onClick={() => void onSendMessage('Compare these three shoes.')}
                className="rounded-full border border-[#394362] bg-[#171e36] px-3 py-2 text-[10px] text-[#dce3f7] hover:border-[#7865e8]"
              >
                Compare products
              </button>
              <button
                onClick={() => void onSendMessage('Open the warranty claim page.')}
                className="rounded-full border border-[#394362] bg-[#171e36] px-3 py-2 text-[10px] text-[#dce3f7] hover:border-[#7865e8]"
              >
                Find warranty claim
              </button>
              <button
                onClick={() => void onSendMessage('Why did paymen fail?')}
                className="rounded-full border border-[#394362] bg-[#171e36] px-3 py-2 text-[10px] text-[#dce3f7] hover:border-[#7865e8]"
              >
                Investigate  payment
              </button>
            </div>
          </div>
        )}
        {messages.map((message) => (
          <div key={message.id} className={`mb-5 flex gap-3 ${message.role === 'user' ? 'justify-end' : 'justify-start'}`}>
            {message.role === 'assistant' && (
              <div className="mt-1 grid h-8 w-8 shrink-0 place-items-center rounded-full bg-[#2a3359] text-[#afbbff]">
                <Sparkles size={17} fill="#dfe5ff" />
              </div>
            )}
            <div className={message.role === 'user' ? 'max-w-[90%] sm:max-w-[84%]' : 'min-w-0 flex-1'}>
              <div className={`mb-1 flex items-center gap-2 text-[10px] text-[#7783a5] ${message.role === 'user' ? 'justify-end' : ''}`}>
                {message.role === 'user'
                  ? <>You <span className="grid h-7 w-7 place-items-center rounded-full bg-[#a3c4ff]"><UserRound size={15} /></span></>
                  : 'IntentFlow AI'}
              </div>
              <div className={`whitespace-pre-wrap break-words rounded-xl px-3.5 py-2.5 text-[12px] leading-relaxed sm:px-4 sm:py-3 ${message.role === 'user' ? 'rounded-tr-sm bg-[#252e50]' : message.isError ? 'border border-[#854c5a] bg-[#38202c] text-[#ffc3c3]' : 'rounded-tl-sm bg-[#171e36] text-[#dce3f7]'}`}>
                {message.text}
              </div>

              {message.steps && message.steps.length > 0 && (
                <div className="mt-2 rounded-lg border border-[#2c3555] bg-[#11172c] p-3">
                  <div className="mb-2 text-[10px] font-bold uppercase tracking-wide text-[#9aa7cf]">Workflow plan</div>
                  <div className="space-y-2">
                    {message.steps.map((step, index) => {
                      const result = message.stepResults?.find((item) => item.step_index === index)
                      const done = result?.status === 'verified'
                      const failed = result !== undefined && result.status !== 'verified' && result.status !== 'skipped'
                      return (
                        <div key={`${step.action}-${step.target}-${index}`} className="flex items-start gap-2 text-[10px]">
                          {done
                            ? <Check size={13} className="mt-0.5 shrink-0 text-[#59c89c]" />
                            : failed
                              ? <span className="mt-0.5 shrink-0 text-[#f0a3a3]">!</span>
                              : <Clock3 size={13} className="mt-0.5 shrink-0 text-[#7480a4]" />}
                          <span className="min-w-0 flex-1">
                            <span className="block"><b>{step.label}</b> · {step.action} <b>{step.target}</b></span>
                            {result && <span className="mt-0.5 block text-[9px] text-[#7e89aa]">{result.detail}</span>}
                          </span>
                          <span className={done ? 'text-[#59c89c]' : failed ? 'text-[#f0a3a3]' : 'text-[#7e89aa]'}>
                            {done ? 'Verified' : failed ? result?.status.replace('_', ' ') : result?.status || 'Planned'}
                          </span>
                        </div>
                      )
                    })}
                  </div>
                  {message.requiresConfirmation && message.confirmationId && (
                    <div className="mt-3 border-t border-[#2c3555] pt-3">
                      <p className="mb-2 text-[10px] text-[#e3c783]">Please confirm before these steps run.</p>
                      <div className="flex flex-wrap gap-2">
                        <button
                          onClick={() => void onConfirmPlan(message.confirmationId!, message.id)}
                          disabled={confirmingId === message.confirmationId}
                          className="rounded-md bg-[#5748bb] px-3 py-1.5 text-[10px] font-bold disabled:opacity-50"
                        >
                          {confirmingId === message.confirmationId ? 'Confirming…' : 'Confirm steps'}
                        </button>
                        <button
                          onClick={() => void onCancelPlan(message.confirmationId!, message.id)}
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
              {message.clarificationQuestion && (
                <div className="mt-2 rounded-lg border border-[#665534] bg-[#282318] p-3 text-[10px] text-[#e3c783]">
                  {message.clarificationQuestion}
                </div>
              )}
              {message.cookieConsent && (
                <div className="mt-2 rounded-lg border border-[#854c5a] bg-[#2b202c] p-3 text-[10px] text-[#e9dff0]">
                  <div className="font-bold uppercase tracking-wide text-[#ffc3c3]">Execution report</div>
                  <div className="mt-2 font-bold text-[#ffc3c3]">Action blocked</div>
                  <div className="mt-1"><b>Your request:</b> {message.cookieConsent.requested_request}</div>
                  <div className="mt-1"><b>Actual issue detected:</b> {message.cookieConsent.issue}</div>
                  {message.cookieConsent.site_options.length > 0 && (
                    <div className="mt-1 text-[#aeb8d5]">
                      Consent options detected: {message.cookieConsent.site_options.join(' · ')}
                    </div>
                  )}
                  <div className="mt-2 text-[#e3c783]">{message.cookieConsent.instruction}</div>
                  <div className="mt-3 flex flex-wrap gap-2">
                    {message.cookieConsent.options.map((option) => (
                      <button
                        key={option.choice}
                        onClick={() => {
                          const prompt = message.cookieConsent
                          if (prompt) {
                            void onCookieChoice(prompt.confirmation_id, option.choice, message.id)
                          }
                        }}
                        disabled={consentingId === message.cookieConsent?.confirmation_id}
                        title={option.site_label ? `Website option: ${option.site_label}` : undefined}
                        className="rounded-md border border-[#665534] bg-[#352d28] px-3 py-2 text-left font-semibold text-[#f2e7c9] disabled:opacity-50"
                      >
                        {consentingId === message.cookieConsent?.confirmation_id
                          ? 'Updating…'
                          : option.label}
                      </button>
                    ))}
                  </div>
                </div>
              )}
              {message.comparison && (
                <div className="mt-2 rounded-lg border border-[#2c3555] bg-[#11172c] p-3">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <div className="text-[10px] font-bold uppercase tracking-wide text-[#9aa7cf]">Product comparison</div>
                    <span className="text-[9px] text-[#7e89aa]">Page-sourced facts</span>
                  </div>
                  <div className="grid grid-cols-1 gap-2 @[460px]:grid-cols-3">
                    {message.comparison.products.map((product) => (
                      <div key={product.name} className="min-w-0 rounded-md border border-[#252d4d] bg-[#171d33] p-2.5">
                        <div className="line-clamp-2 text-[10px] font-bold text-[#e6ebff]">{product.name}</div>
                        <div className="mt-2 space-y-1 text-[9px] text-[#aeb8d5]">
                          <div><b>Price:</b> {product.price || 'Not listed'}</div>
                          <div><b>Rating:</b> {product.rating || 'Not listed'}</div>
                          <div><b>Material:</b> {product.material || 'Not listed'}</div>
                          {product.features.length > 0 && (
                            <div><b>Features:</b> {product.features.slice(0, 3).join('; ')}</div>
                          )}
                          {product.specifications.length > 0 && (
                            <div><b>Specs:</b> {product.specifications.slice(0, 3).join('; ')}</div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                  <div className="mt-2 rounded-md border border-[#394362] bg-[#1a2039] p-2.5 text-[10px]">
                    <b className="text-[#dce3f7]">Best value signal:</b>{' '}
                    <span className="text-[#aeb8d5]">
                      {message.comparison.best_value
                        ? `${message.comparison.best_value}. ${message.comparison.best_value_basis}`
                        : message.comparison.best_value_basis}
                    </span>
                  </div>
                  {message.comparison.source_url && (
                    <div className="mt-2 truncate text-[9px] text-[#737f9f]" title={message.comparison.source_url}>
                      Source: {message.comparison.source_url}
                    </div>
                  )}
                </div>
              )}
              {message.paymentInvestigation && (
                <div className="mt-2 rounded-lg border border-[#2c3555] bg-[#11172c] p-3">
                  <div className="mb-2 flex items-center justify-between gap-2">
                    <div className="text-[10px] font-bold uppercase tracking-wide text-[#9aa7cf]">Payment investigation</div>
                    <span className="rounded-full bg-[#142a2b] px-2 py-1 text-[9px] text-[#53d5a1]">Sandbox only</span>
                  </div>
                  {message.paymentInvestigation.transaction ? (
                    <div className="space-y-1.5 rounded-md border border-[#252d4d] bg-[#171d33] p-3 text-[10px] text-[#aeb8d5]">
                      <div><b>Transaction:</b> {message.paymentInvestigation.transaction.transaction_id}</div>
                      <div><b>Status:</b> {message.paymentInvestigation.transaction.status}</div>
                      <div><b>Amount:</b> {message.paymentInvestigation.transaction.amount} {message.paymentInvestigation.transaction.currency}</div>
                      <div><b>Error code:</b> {message.paymentInvestigation.transaction.failure_code}</div>
                      <div><b>Stored reason:</b> {message.paymentInvestigation.transaction.failure_message}</div>
                      <div><b>Sandbox next step:</b> {message.paymentInvestigation.transaction.next_step}</div>
                      <div className="text-[9px] text-[#737f9f]">Record time: {message.paymentInvestigation.transaction.occurred_at}</div>
                    </div>
                  ) : (
                    <div className="space-y-2">
                      <div className="text-[10px] text-[#aeb8d5]">Choose a transaction retrieved from the local demo database:</div>
                      {message.paymentInvestigation.demo_transactions.map((transaction) => (
                        <button
                          key={transaction.transaction_id}
                          onClick={() => void onSendMessage(`Why did payment ${transaction.transaction_id} fail?`)}
                          className="flex w-full flex-wrap items-center justify-between gap-1.5 rounded-md border border-[#252d4d] bg-[#171d33] px-3 py-2 text-left text-[10px] text-[#dce3f7] hover:border-[#7865e8]"
                        >
                          <span>{transaction.transaction_id}</span>
                          <span>{transaction.amount} {transaction.currency} · {transaction.status}</span>
                        </button>
                      ))}
                    </div>
                  )}
                  <div className="mt-2 text-[9px] text-[#737f9f]">Source: {message.paymentInvestigation.source}. No live payment API or real account was accessed.</div>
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

      <div className="flex h-[58px] shrink-0 items-center gap-2 px-3 sm:h-[64px] sm:px-5">
        <button className="grid h-9 w-8 shrink-0 place-items-center text-[#8995b6] sm:w-9" aria-label="Attach file"><Paperclip size={17} /></button>
        <input
          value={chatText}
          onChange={(event) => onChatTextChange(event.target.value)}
          onKeyDown={(event) => event.key === 'Enter' && void onSendMessage()}
          className="h-[40px] min-w-0 flex-1 rounded-lg border border-[#2c3555] bg-[#171d35] px-3 text-[13px] text-[#dde4f7] outline-none placeholder:text-[#697496] sm:h-[42px] sm:px-4 sm:text-[12px]"
          placeholder={aiStatus === 'API key needed' ? 'Configure GEMINI_API_KEY to chat...' : 'Ask anything about this website...'}
          disabled={isChatLoading}
        />
        <button
          onClick={() => void onSendMessage()}
          disabled={isChatLoading}
          className="grid h-[42px] w-[42px] place-items-center rounded-lg bg-gradient-to-br from-[#654ce2] to-[#5d78dc]"
          aria-label="Send message"
        >
          {isChatLoading ? <RefreshCw size={17} className="animate-spin" /> : <Send size={17} fill="white" />}
        </button>
      </div>
    </div>
  )
}

export default ChatPanel

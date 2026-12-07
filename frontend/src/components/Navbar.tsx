import { useState } from 'react'
import { ArrowLeft, FileText, Globe2, History, Settings, Shield, Sparkles } from 'lucide-react'

type AppPage = 'browser' | 'documents'
type NavbarProps = {
  activePage: AppPage
  url: string
  approvedOrigins: string[]
  onPageChange: (page: AppPage) => void
  onOpenHistory: () => void
  onUrlChange: (value: string) => void
  onLoadWebsite: () => void
  onRevokeOrigin: (origin: string) => Promise<void>
}

function Navbar({
  activePage,
  url,
  approvedOrigins,
  onPageChange,
  onOpenHistory,
  onUrlChange,
  onLoadWebsite,
  onRevokeOrigin,
}: NavbarProps) {
  const [settingsOpen, setSettingsOpen] = useState(false)
  const [settingsError, setSettingsError] = useState('')

  return (
    <header className="flex shrink-0 flex-wrap items-center gap-x-2 gap-y-2.5 border-b border-[#252d4e] bg-[#11162c] px-3 py-2.5 sm:px-4 lg:h-[88px] lg:flex-nowrap lg:gap-x-4 lg:gap-y-0 lg:px-6 lg:py-0">
      <div className="flex min-w-0 flex-1 items-center lg:min-w-[260px] lg:flex-none">
        <div className="mr-2 grid h-9 w-9 shrink-0 place-items-center sm:mr-3 sm:h-11 sm:w-11">
          <Sparkles size={28} fill="#dbe5ff" className="text-[#8fafff] sm:h-[30px] sm:w-[30px]" />
        </div>
        <div className="min-w-0">
          <div className="truncate text-[16px] font-bold tracking-[.2px] sm:text-[19px] lg:text-[20px]">IntentFlow AI</div>
          <div className="truncate text-[10px] text-[#9ea7c7] sm:text-[11px] lg:text-[12px]">Browse · Ask · Get It Done</div>
        </div>
      </div>

      {activePage === 'browser' && (
        <div className="order-3 flex w-full min-w-0 items-center gap-2 lg:order-none lg:w-auto lg:max-w-[520px] lg:flex-1">
          <div className="flex h-[40px] min-w-0 flex-1 items-center gap-2 rounded-lg border border-[#30385a] bg-[#1b2240] px-2.5 sm:h-[42px] sm:gap-3 sm:px-4">
            <Globe2 size={16} className="shrink-0 text-[#aab4d7]" />
            <input
              value={url}
              onChange={(event) => onUrlChange(event.target.value)}
              onKeyDown={(event) => event.key === 'Enter' && onLoadWebsite()}
              className="min-w-0 flex-1 border-0 bg-transparent text-[13px] text-[#dfe4f7] outline-none sm:text-[13px]"
              aria-label="Website URL"
            />
          </div>
          <button
            onClick={onLoadWebsite}
            className="h-[40px] shrink-0 whitespace-nowrap rounded-lg bg-gradient-to-r from-[#6049d8] to-[#3c74c9] px-3 text-[11px] font-bold shadow-[0_8px_30px_rgba(81,91,220,.22)] sm:h-[42px] sm:px-4 sm:text-[12px] lg:px-5"
          >
            ▶ &nbsp; Load<span className="max-[380px]:hidden"> Website</span>
          </button>
        </div>
      )}

      <div className="relative flex flex-none justify-end lg:flex-1">
        <div className="flex items-center gap-3 sm:gap-5 lg:gap-7">
          <button
            onClick={() => onPageChange(activePage === 'documents' ? 'browser' : 'documents')}
            className="flex flex-col items-center gap-1 p-1 text-[#dce2f7]"
            aria-label={activePage === 'documents' ? 'Return to browser' : 'Open Document Intelligence'}
            title={activePage === 'documents' ? 'Return to browser' : 'Document Intelligence'}
          >
            {activePage === 'documents' ? <ArrowLeft size={19} /> : <FileText size={19} />}
            <span className="hidden text-[11px] md:block">
              {activePage === 'documents' ? 'Browser' : 'Documents'}
            </span>
          </button>
          <button
            onClick={onOpenHistory}
            className="flex flex-col items-center gap-1 p-1 text-[#dce2f7]"
            aria-label="History"
            title="Action History"
          >
            <History size={19} /><span className="hidden text-[11px] md:block">History</span>
          </button>
          <div>
            <button
              onClick={() => setSettingsOpen((open) => !open)}
              className="flex flex-col items-center gap-1 p-1 text-[#dce2f7]"
              aria-label="Settings"
              aria-expanded={settingsOpen}
            >
              <Settings size={19} /><span className="hidden text-[11px] md:block">Settings</span>
            </button>
            {settingsOpen && (
              <div className="absolute right-0 top-12 z-30 w-[min(310px,calc(100vw-24px))] rounded-lg border border-[#30385a] bg-[#141a32] p-4 shadow-xl">
                <div className="flex items-center gap-2 text-[12px] font-bold">
                  <Shield size={15} className="text-[#8fafff]" /> Website permissions
                </div>
                <p className="mt-2 text-[10px] leading-relaxed text-[#9ea7c7]">
                  Loading a URL grants that origin access for this browser session. Other sites must be loaded explicitly.
                  Session data stays in memory; revoking a site clears the browser session and current page.
                </p>
                <div className="mt-3 space-y-2">
                  {approvedOrigins.length ? approvedOrigins.map((origin) => (
                    <div key={origin} className="flex items-center gap-2 rounded-md border border-[#2c3555] bg-[#171d35] px-2.5 py-2">
                      <span className="min-w-0 flex-1 truncate text-[10px] text-[#dce3f7]" title={origin}>{origin}</span>
                      <button
                        onClick={() => {
                          setSettingsError('')
                          void onRevokeOrigin(origin).catch((error: unknown) => {
                            setSettingsError(error instanceof Error ? error.message : 'Could not revoke website access.')
                          })
                        }}
                        className="text-[9px] font-semibold text-[#f0a3a3] hover:text-white"
                      >
                        Revoke
                      </button>
                    </div>
                  )) : <div className="text-[10px] text-[#737f9f]">No sites currently approved.</div>}
                </div>
                {settingsError && <div className="mt-2 text-[10px] text-[#f0a3a3]">{settingsError}</div>}
              </div>
            )}
          </div>
          <button className="grid h-8 w-8 shrink-0 place-items-center rounded-full bg-[#9aabe0] text-[13px] font-bold text-white sm:h-9 sm:w-9 sm:text-[14px]">A</button>
        </div>
      </div>
    </header>
  )
}

export default Navbar

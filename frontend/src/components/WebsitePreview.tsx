import {
  ArrowLeft,
  ArrowRight,
  ChevronDown,
  Maximize2,
  Monitor,
  RefreshCw,
} from 'lucide-react'
import type { MouseEvent, WheelEvent } from 'react'
import type { BrowserView } from '../types'

type WebsitePreviewProps = {
  className?: string
  browserView: BrowserView | null
  isLoading: boolean
  browserError: string
  loadedUrl: string
  onBack: () => void
  onForward: () => void
  onRefresh: () => void
  onPreviewClick: (event: MouseEvent<HTMLImageElement>) => void
  onPreviewWheel: (event: WheelEvent<HTMLImageElement>) => void
}

function PhilipsPreview() {
  return (
    <div className="scrollbar-thin h-full min-h-0 overflow-y-auto bg-[#f4f7fb] text-[#091d38]">
      <div className="flex h-12 items-center justify-between bg-white px-4 shadow-[0_1px_0_rgba(15,23,42,.08)] sm:px-5">
        <div className="flex items-center gap-1.5">
          <div className="h-6 w-6 rounded-full border-[5px] border-[#0b5f9d] border-r-[#3ca1df] sm:h-7 sm:w-7 sm:border-[6px]" />
          <div className="text-[18px] font-bold tracking-[-1px] text-[#087ac1] sm:text-[20px]">PHILIPS</div>
        </div>
        <div className="hidden items-center gap-5 text-[10px] font-semibold text-[#253858] sm:flex">
          <span>Products⌄</span><span>Support⌄</span><span>About Us⌄</span>
        </div>
        <div className="flex items-center gap-2.5 text-[#253858] sm:gap-3">⌕ <span>♙</span> <span>♙</span></div>
      </div>

      <div className="relative flex min-h-[180px] items-center overflow-hidden bg-[#0e58a7] px-5 py-6 lg:min-h-[210px] lg:px-7 lg:py-8">
        <div className="absolute inset-0 bg-[radial-gradient(circle_at_70%_20%,#54b7ff_0%,#1e73c3_20%,#103d86_72%)]" />
        <div className="relative z-10 max-w-[260px] sm:max-w-[300px]">
          <h2 className="text-[24px] font-bold leading-tight text-white sm:text-[30px]">Welcome to Philips</h2>
          <p className="mt-2 text-[14px] leading-snug text-white/90 sm:text-[15px]">Innovation for a healthier,<br />brighter life</p>
          <button className="mt-4 rounded-full bg-white px-4 py-2 text-[11px] font-bold text-[#102a52] sm:mt-5">
            Explore Products <span className="ml-2">→</span>
          </button>
        </div>
        <div className="pointer-events-none absolute right-5 bottom-[-30px] hidden h-[220px] w-[220px] rounded-[50%_50%_45%_45%] bg-[#8ebfff]/30 sm:block" />
        <div className="pointer-events-none absolute right-16 bottom-0 hidden h-[205px] w-[118px] sm:block">
          <div className="absolute right-0 bottom-0 h-[170px] w-[118px] rounded-t-full bg-[#5d9dd3]" />
          <div className="absolute left-3 top-1 h-[58px] w-[58px] rounded-full bg-[#d7ad91] shadow-[0_12px_30px_rgba(2,34,79,.25)]" />
          <div className="absolute left-7 top-12 h-[135px] w-[90px] rounded-t-full bg-[#e2efff]" />
        </div>
      </div>

      <div className="px-4 pt-4 pb-5 sm:px-5">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="text-[17px] font-bold sm:text-[20px]">Popular Categories</h3>
          <button className="text-[11px] font-bold text-[#087ac1]">View all →</button>
        </div>
        <div className="grid grid-cols-1 gap-2.5 sm:grid-cols-3 sm:gap-3">
          {[
            ['Audio', 'headphones', '🎧'],
            ['Personal Care', 'shaver', '⚫'],
            ['Home Appliances', 'air fryer', '◉'],
          ].map(([title, label, icon]) => (
            <div key={title} className="relative h-[82px] overflow-hidden rounded-lg border border-[#dde5ef] bg-white p-3 sm:h-[135px] lg:h-[145px]">
              <div className="absolute right-3 top-1/2 -translate-y-1/2 text-[36px] leading-none opacity-90 sm:top-auto sm:right-2 sm:bottom-4 sm:translate-y-0 sm:text-[48px] lg:text-[64px]">{icon}</div>
              <div className="relative z-10 flex h-full items-center text-[12px] font-bold leading-tight sm:block sm:max-w-[85px] sm:text-[11px]">
                <span className="sm:absolute sm:bottom-0 sm:left-0">{title}<br className="hidden sm:inline" /> &amp; {label}</span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}

function WebsitePreview({
  className = '',
  browserView,
  isLoading,
  browserError,
  loadedUrl,
  onBack,
  onForward,
  onRefresh,
  onPreviewClick,
  onPreviewWheel,
}: WebsitePreviewProps) {
  return (
    <div className={`min-h-0 flex-col border-b border-[#242c49] lg:border-r lg:border-b-0 ${className || 'flex'}`}>
      <div className="flex h-[44px] shrink-0 items-center justify-between px-3 sm:h-[52px] sm:px-5">
        <div className="flex items-center gap-2 text-[13px] font-bold text-[#edf1ff]">
          <Monitor size={19} /> Website Preview
        </div>
        <div className="flex items-center gap-2 rounded-md bg-[#142a2b] px-2 py-1 text-[11px] font-semibold text-[#53d5a1]">
          <span className="h-2 w-2 rounded-full bg-[#4edc9b]" /> Live
        </div>
      </div>
      <div className="mx-2 mb-2 min-h-0 flex-1 overflow-hidden rounded-lg bg-white shadow-[0_12px_35px_rgba(0,0,0,.25)] sm:mx-3 sm:mb-3">
        {isLoading && !browserView ? (
          <div className="grid h-full place-items-center bg-[#eef3f8] px-4 text-center">
            <div className="flex items-center gap-3 text-sm font-semibold text-[#53627a]">
              <RefreshCw size={18} className="shrink-0 animate-spin" />
              <span className="truncate">Loading {loadedUrl}</span>
            </div>
          </div>
        ) : browserError && !browserView ? (
          <div className="grid h-full place-items-center bg-[#eef3f8] px-6 text-center sm:px-8">
            <div>
              <div className="mx-auto mb-3 grid h-10 w-10 place-items-center rounded-full bg-[#fee7e7] text-[#c94a4a]">!</div>
              <div className="text-sm font-bold text-[#26334d]">Website could not be loaded</div>
              <div className="mt-2 max-w-md text-xs text-[#718096]">{browserError}</div>
            </div>
          </div>
        ) : browserView?.image ? (
          <div className="relative flex h-full w-full items-center justify-center overflow-hidden bg-[#eef1f6]">
            <img
              src={`data:image/jpeg;base64,${browserView.image}`}
              alt={browserView.title || 'Loaded website'}
              onClick={onPreviewClick}
              onWheel={onPreviewWheel}
              className="block h-auto w-auto max-h-full max-w-full cursor-crosshair select-none object-contain"
              draggable={false}
            />
            {(isLoading || browserError) && (
              <div className="pointer-events-none absolute right-3 top-3 max-w-[85%] rounded-full bg-[#11162c]/85 px-3 py-1.5 text-[10px] text-white">
                {browserError ? browserError : <><RefreshCw size={12} className="mr-1 inline animate-spin" /> Updating page</>}
              </div>
            )}
          </div>
        ) : (
          <PhilipsPreview />
        )}
      </div>
      <div className="flex h-[46px] shrink-0 items-center gap-2 px-3 text-[#8090b7] sm:h-[54px] sm:gap-3 sm:px-5">
        <button onClick={onBack} aria-label="Go back" className="rounded-md p-1.5 transition hover:bg-[#19203c] hover:text-white"><ArrowLeft size={18} /></button>
        <button onClick={onForward} aria-label="Go forward" className="rounded-md p-1.5 transition hover:bg-[#19203c] hover:text-white"><ArrowRight size={18} /></button>
        <button onClick={onRefresh} aria-label="Refresh page" className="rounded-md p-1.5 transition hover:bg-[#19203c] hover:text-white"><RefreshCw size={16} /></button>
        <div className="ml-auto flex items-center gap-2 text-[12px] sm:gap-3">100% <ChevronDown size={14} /><Maximize2 size={16} /></div>
      </div>
    </div>
  )
}

export default WebsitePreview

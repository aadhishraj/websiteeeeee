import { Check } from 'lucide-react'

type ActionHistoryProps = {
  actionHistory: string[]
}

function ActionHistory({ actionHistory }: ActionHistoryProps) {
  if (!actionHistory.length) {
    return <div className="py-4 text-center text-[10px] text-[#737f9f]">No AI actions have run yet.</div>
  }

  return (
    <div className="space-y-2 text-[10px]">
      {actionHistory.map((item, index) => (
        <div key={`${item}-${index}`} className="flex items-center gap-3 border-b border-[#252d4d] py-2">
          {item.startsWith('Failed:') || item.startsWith('Blocked:')
            ? <span className="text-[#e7a5a5]">!</span>
            : <Check size={12} className="text-[#54c99a]" />}
          <span className="min-w-0 flex-1 break-words">{item}</span>
          <span className="shrink-0 text-[#737f9f]">{index === 0 ? 'Now' : 'Earlier'}</span>
        </div>
      ))}
    </div>
  )
}

export default ActionHistory

import { Check, Clock3, Zap } from 'lucide-react'
import type { ActivityTab, WorkflowStep } from '../types'
import ActionHistory from './ActionHistory'

type WorkflowPanelProps = {
  className?: string
  activityTab: ActivityTab
  workflowSteps: WorkflowStep[]
  actionHistory: string[]
  isChatLoading: boolean
  onActivityTabChange: (tab: ActivityTab) => void
}

function WorkflowPanel({
  className = '',
  activityTab,
  workflowSteps,
  actionHistory,
  isChatLoading,
  onActivityTabChange,
}: WorkflowPanelProps) {
  const executionStatus = isChatLoading
    ? 'Planning'
    : workflowSteps.some((step) => step.failed)
      ? 'Needs attention'
      : workflowSteps.length && workflowSteps.every((step) => step.done)
        ? 'Completed'
        : workflowSteps.length
          ? 'In progress'
          : 'Idle'

  return (
    <div className={`h-full min-h-0 flex-col bg-[#10162b] ${className || 'flex'}`}>
      <div className="flex h-[42px] shrink-0 border-b border-[#252d4e] sm:h-[44px]">
        {(['Workflow', 'Status', 'History'] as ActivityTab[]).map((tab) => (
          <button
            key={tab}
            onClick={() => onActivityTabChange(tab)}
            className={`relative flex-1 text-[11px] font-bold ${activityTab === tab ? 'text-[#b8c5ff]' : 'text-[#737f9f]'}`}
          >
            {tab}
            {activityTab === tab && <span className="absolute bottom-0 left-1/2 h-[2px] w-10 -translate-x-1/2 bg-[#7865e8]" />}
          </button>
        ))}
      </div>
      <div className="scrollbar-thin @container min-h-0 flex-1 overflow-y-auto px-3 py-3 sm:px-5">
        {activityTab === 'Workflow' && (
          workflowSteps.length ? (
            <div className="space-y-2">
              {workflowSteps.map((step, index) => (
                <div key={`${step.label}-${index}`} className="flex items-center gap-3 rounded-md border border-[#252d4d] bg-[#171d33] px-3 py-2">
                  <div className={`grid h-6 w-6 shrink-0 place-items-center rounded-full ${step.done ? 'bg-[#1f7f62] text-[#75dfb5]' : step.failed ? 'bg-[#582d3b] text-[#f0a3a3]' : 'border border-[#3a4568] text-[#7480a4]'}`}>
                    {step.done ? <Check size={13} /> : step.failed ? <span className="text-[12px]">!</span> : <span className="text-[9px]">{index + 1}</span>}
                  </div>
                  <div className="min-w-0 flex-1">
                    <div className="text-[10px] font-bold">{step.label}</div>
                    <div className="break-words text-[9px] text-[#7e89aa]">{step.detail}</div>
                  </div>
                  {step.done
                    ? <span className="shrink-0 text-[9px] text-[#59c89c]">Verified</span>
                    : step.failed
                      ? <span className="shrink-0 text-[9px] text-[#f0a3a3]">Needs attention</span>
                      : <Clock3 size={13} className="shrink-0 text-[#7480a4]" />}
                </div>
              ))}
            </div>
          ) : <div className="py-4 text-center text-[10px] text-[#737f9f]">Your next AI workflow will appear here.</div>
        )}
        {activityTab === 'Status' && (
          <div className="grid grid-cols-1 gap-2 @[240px]:grid-cols-2">
            <div className="rounded-md border border-[#252d4d] bg-[#171d33] p-3">
              <div className="text-[9px] text-[#7e89aa]">Execution</div>
              <div className={`mt-1 flex items-center gap-2 text-[11px] font-bold ${executionStatus === 'Needs attention' ? 'text-[#f0a3a3]' : 'text-[#61d6a5]'}`}>
                <Zap size={13} /> {executionStatus}
              </div>
            </div>
            <div className="rounded-md border border-[#252d4d] bg-[#171d33] p-3">
              <div className="text-[9px] text-[#7e89aa]">Actions completed</div>
              <div className="mt-1 text-[11px] font-bold">{workflowSteps.filter((step) => step.done).length} / {workflowSteps.length}</div>
            </div>
          </div>
        )}
        {activityTab === 'History' && <ActionHistory actionHistory={actionHistory} />}
      </div>
    </div>
  )
}

export default WorkflowPanel

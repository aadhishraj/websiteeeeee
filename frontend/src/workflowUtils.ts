import type { PlannedStep, StepResult, WorkflowStep } from './types'

export function mapWorkflowSteps(
  steps: PlannedStep[],
  results: StepResult[],
  awaitingConfirmation: boolean,
): WorkflowStep[] {
  return steps.map((step, index) => {
    const result = results.find((item) => item.step_index === index)
    if (result) {
      return {
        label: step.label,
        detail: result.detail,
        done: result.status === 'verified',
        failed: result.status !== 'verified' && result.status !== 'skipped',
      }
    }
    return {
      label: step.label,
      detail: awaitingConfirmation ? 'Waiting for confirmation' : 'Not started',
      done: false,
      failed: false,
    }
  })
}

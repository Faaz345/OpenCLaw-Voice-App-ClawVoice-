import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import type { NavPage } from '../types'

export interface TourStep {
  page: NavPage
  selector: string
  title: string
  description: string
}

interface TourOverlayProps {
  step: TourStep
  stepIndex: number
  totalSteps: number
  onNext: () => void
  onBack: () => void
  onSkip: () => void
}

type Rect = { top: number; left: number; width: number; height: number }

function clamp(v: number, min: number, max: number): number {
  return Math.max(min, Math.min(max, v))
}

export function TourOverlay({ step, stepIndex, totalSteps, onNext, onBack, onSkip }: TourOverlayProps) {
  const [rect, setRect] = useState<Rect | null>(null)
  const tooltipRef = useRef<HTMLDivElement | null>(null)
  const [tooltipHeight, setTooltipHeight] = useState(220)

  useEffect(() => {
    const el = document.querySelector(step.selector) as HTMLElement | null
    if (!el) {
      setRect(null)
      return
    }
    const update = () => {
      const r = el.getBoundingClientRect()
      setRect({ top: r.top, left: r.left, width: r.width, height: r.height })
    }
    el.classList.add('tour-focus')
    el.scrollIntoView({ block: 'nearest', inline: 'nearest', behavior: 'auto' })
    update()
    window.addEventListener('resize', update)
    window.addEventListener('scroll', update, true)
    return () => {
      el.classList.remove('tour-focus')
      window.removeEventListener('resize', update)
      window.removeEventListener('scroll', update, true)
    }
  }, [step])

  useLayoutEffect(() => {
    const update = () => {
      const h = tooltipRef.current?.getBoundingClientRect().height
      if (typeof h === 'number' && Number.isFinite(h) && h > 0) {
        setTooltipHeight(h)
      }
    }
    update()
    window.addEventListener('resize', update)
    return () => window.removeEventListener('resize', update)
  }, [stepIndex, rect])

  const tooltipStyle = useMemo(() => {
    if (!rect) return { top: '50%', left: '50%', transform: 'translate(-50%, -50%)' } as const
    const width = Math.min(360, window.innerWidth - 24)
    const gap = 12
    const top = rect.top + rect.height + gap
    const fitsBottom = top + tooltipHeight < window.innerHeight - 12
    const aboveTop = rect.top - tooltipHeight - gap
    const fitsTop = aboveTop >= 12
    const computedTop = fitsBottom ? top : fitsTop ? aboveTop : clamp(top, 12, window.innerHeight - tooltipHeight - 12)
    const left = clamp(rect.left + rect.width / 2 - width / 2, 12, window.innerWidth - width - 12)
    return { top: `${computedTop}px`, left: `${left}px`, width: `${width}px` } as const
  }, [rect, tooltipHeight])

  return (
    <div className='tour-overlay'>
      <div className='tour-dim' />
      {rect ? (
        <div
          className='tour-spotlight'
          style={{
            top: `${rect.top - 6}px`,
            left: `${rect.left - 6}px`,
            width: `${rect.width + 12}px`,
            height: `${rect.height + 12}px`,
          }}
        />
      ) : null}
      <div className='tour-tooltip' ref={tooltipRef} style={tooltipStyle}>
        <div className='tour-step'>
          Step {stepIndex + 1} of {totalSteps}
        </div>
        <h3>{step.title}</h3>
        <p>{step.description}</p>
        <div className='tour-actions'>
          <button onClick={onSkip}>Skip tutorial</button>
          <button onClick={onBack} disabled={stepIndex === 0}>Back</button>
          <button onClick={onNext}>{stepIndex + 1 === totalSteps ? 'Finish' : 'Next'}</button>
        </div>
      </div>
    </div>
  )
}

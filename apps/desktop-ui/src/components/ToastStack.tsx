import type { ToastItem } from '../types'

interface ToastStackProps {
  items: ToastItem[]
}

export function ToastStack({ items }: ToastStackProps) {
  return (
    <div className='toast-stack'>
      {items.map((t) => (
        <div key={t.id} className={`toast toast-${t.kind}`}>
          {t.text}
        </div>
      ))}
    </div>
  )
}

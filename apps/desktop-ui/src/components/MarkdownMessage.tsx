import { Fragment, type ReactNode } from 'react'

interface MarkdownMessageProps {
  text: string
}

function inlineTokens(text: string): ReactNode[] {
  const tokens: ReactNode[] = []
  const regex = /(\[[^\]]+\]\((https?:\/\/[^\s)]+)\)|`[^`]+`|\*\*[^*]+\*\*|\*[^*]+\*)/g
  let last = 0
  let m: RegExpExecArray | null
  while ((m = regex.exec(text)) !== null) {
    if (m.index > last) tokens.push(text.slice(last, m.index))
    const chunk = m[0]
    if (chunk.startsWith('[')) {
      const label = chunk.slice(1, chunk.indexOf(']'))
      const url = chunk.slice(chunk.indexOf('(') + 1, -1)
      tokens.push(
        <a key={`ln-${m.index}`} href={url} target='_blank' rel='noreferrer'>
          {label}
        </a>
      )
    } else if (chunk.startsWith('`')) {
      tokens.push(<code key={`ic-${m.index}`}>{chunk.slice(1, -1)}</code>)
    } else if (chunk.startsWith('**')) {
      tokens.push(<strong key={`bd-${m.index}`}>{chunk.slice(2, -2)}</strong>)
    } else if (chunk.startsWith('*')) {
      tokens.push(<em key={`it-${m.index}`}>{chunk.slice(1, -1)}</em>)
    }
    last = regex.lastIndex
  }
  if (last < text.length) tokens.push(text.slice(last))
  return tokens
}

function renderTextBlock(block: string, key: string): ReactNode {
  const lines = block.split('\n')

  if (lines.every((l) => /^\s*[-*]\s+/.test(l))) {
    return (
      <ul key={key}>
        {lines.map((line, i) => (
          <li key={`${key}-li-${i}`}>{inlineTokens(line.replace(/^\s*[-*]\s+/, ''))}</li>
        ))}
      </ul>
    )
  }

  if (lines.every((l) => /^\s*\d+\.\s+/.test(l))) {
    return (
      <ol key={key}>
        {lines.map((line, i) => (
          <li key={`${key}-ol-${i}`}>{inlineTokens(line.replace(/^\s*\d+\.\s+/, ''))}</li>
        ))}
      </ol>
    )
  }

  if (lines.length === 1 && /^#{1,6}\s+/.test(lines[0])) {
    const line = lines[0]
    const level = line.match(/^#{1,6}/)?.[0].length ?? 1
    const text = line.replace(/^#{1,6}\s+/, '')
    if (level === 1) return <h1 key={key}>{inlineTokens(text)}</h1>
    if (level === 2) return <h2 key={key}>{inlineTokens(text)}</h2>
    if (level === 3) return <h3 key={key}>{inlineTokens(text)}</h3>
    if (level === 4) return <h4 key={key}>{inlineTokens(text)}</h4>
    if (level === 5) return <h5 key={key}>{inlineTokens(text)}</h5>
    return <h6 key={key}>{inlineTokens(text)}</h6>
  }

  return (
    <p key={key}>
      {lines.map((line, i) => (
        <Fragment key={`${key}-ln-${i}`}>
          {inlineTokens(line)}
          {i < lines.length - 1 ? <br /> : null}
        </Fragment>
      ))}
    </p>
  )
}

function renderMarkdown(text: string): ReactNode[] {
  const parts: ReactNode[] = []
  const codeRegex = /```([a-zA-Z0-9_-]+)?\n([\s\S]*?)```/g
  let last = 0
  let m: RegExpExecArray | null

  while ((m = codeRegex.exec(text)) !== null) {
    const before = text.slice(last, m.index).trim()
    if (before) {
      before
        .split(/\n\n+/)
        .filter(Boolean)
        .forEach((block, i) => parts.push(renderTextBlock(block.trim(), `txt-${m.index}-${i}`)))
    }

    const lang = (m[1] || '').trim()
    const code = m[2] ?? ''
    parts.push(
      <div key={`code-${m.index}`} className='md-code-block'>
        <button
          className='md-copy-btn'
          onClick={() => navigator.clipboard.writeText(code)}
          title='Copy code'
        >
          Copy
        </button>
        <div className='md-code-head'>{lang || 'code'}</div>
        <pre>
          <code>{code}</code>
        </pre>
      </div>
    )

    last = codeRegex.lastIndex
  }

  const tail = text.slice(last).trim()
  if (tail) {
    tail
      .split(/\n\n+/)
      .filter(Boolean)
      .forEach((block, i) => parts.push(renderTextBlock(block.trim(), `tail-${i}`)))
  }

  return parts
}

export function MarkdownMessage({ text }: MarkdownMessageProps) {
  return <div className='markdown-render'>{renderMarkdown(text)}</div>
}

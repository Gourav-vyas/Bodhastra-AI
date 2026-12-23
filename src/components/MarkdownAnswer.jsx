import { Children, memo, useMemo, useState } from 'react'
import Markdown from 'markdown-to-jsx'
import hljs from 'highlight.js/lib/common'
import 'highlight.js/styles/github.css'
import { Check, Copy } from 'lucide-react'

function CodeBlock({ children }) {
  const element = Children.toArray(children)[0]
  const language = element?.props?.className?.replace(/^lang(uage)?-/, '') || ''
  const code = String(element?.props?.children ?? children)
  const [status, setStatus] = useState('')
  const highlighted = useMemo(() => {
    if (!language || !hljs.getLanguage(language)) return null
    return hljs.highlight(code, { language, ignoreIllegals: true }).value
  }, [code, language])

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(code)
      setStatus('Copied')
    } catch {
      setStatus('Select and copy manually')
    }
    setTimeout(() => setStatus(''), 1800)
  }

  return <div className="code-block">
    <div className="code-heading">
      <span>{language || 'Code'}</span>
      <button onClick={copy} aria-label="Copy code">
        {status === 'Copied' ? <Check size={14} /> : <Copy size={14} />}{status || 'Copy'}
      </button>
    </div>
    <pre>{highlighted === null
      ? <code>{code}</code>
      : <code className="hljs" dangerouslySetInnerHTML={{ __html: highlighted }} />}</pre>
  </div>
}

function Link({ href, children }) {
  if (!/^https?:\/\//i.test(href || '')) return <span>{children}</span>
  return <a href={href} target="_blank" rel="noopener noreferrer">{children}</a>
}

const options = {
  forceBlock: true,
  disableParsingRawHTML: true,
  overrides: {
    pre: CodeBlock,
    a: Link,
    img: ({ alt }) => <span>{alt}</span>,
    code: ({ children }) => <code>{children}</code>,
  },
}

export default memo(function MarkdownAnswer({ text }) {
  return <Markdown options={options}>{text}</Markdown>
})

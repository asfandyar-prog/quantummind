import { Children, cloneElement, isValidElement, useMemo } from 'react'
import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import 'katex/dist/katex.min.css'
import '@/styles/markdown.css'
import { normalizeMathDelimiters } from '@/lib/mathDelimiters'

// Renders model output as Markdown. Raw HTML in the text is NOT rendered:
// react-markdown escapes it unless rehype-raw is added, and it never is here.
// So an answer containing <img onerror=...> shows up as literal text.
// Maths in $...$, $$...$$, \( \) or \[ \] is typeset with KaTeX (trust off by
// default, so \href and friends can't add links or HTML).

const REMARK = [remarkGfm, remarkMath]
const REHYPE = [rehypeKatex]

const MONO = 'SF Mono, ui-monospace, Menlo, Consolas, monospace'

const SIZES = {
  md: { code: '13px', gap: '10px', pad: '16px 20px' },   // chat, lessons
  sm: { code: '12px', gap: '8px',  pad: '12px 14px' },   // Practice side panel
}

// The text and language of the <code> inside a fenced block.
function fencedCode(children) {
  const child = Children.toArray(children).find(isValidElement)
  if (!child) return { text: '', lang: '' }
  const raw = Children.toArray(child.props.children).join('')
  const lang = /language-([\w-]+)/.exec(child.props.className || '')?.[1] ?? ''
  return { text: raw.replace(/\n$/, ''), lang }
}

function components(size, codeAction) {
  const s = SIZES[size] ?? SIZES.md
  return {
    p:      ({ node, ...p }) => <p style={{ margin: 0 }} {...p} />,
    strong: ({ node, ...p }) => <strong style={{ fontWeight: 600 }} {...p} />,
    em:     ({ node, ...p }) => <em style={{ fontStyle: 'italic' }} {...p} />,
    ul:     ({ node, ...p }) => <ul style={{ margin: 0, paddingLeft: '1.4em', listStyle: 'disc' }} {...p} />,
    ol:     ({ node, ...p }) => <ol style={{ margin: 0, paddingLeft: '1.5em', listStyle: 'decimal' }} {...p} />,
    li:     ({ node, ...p }) => <li style={{ margin: '2px 0' }} {...p} />,
    h1:     ({ node, ...p }) => <p style={{ margin: 0, fontWeight: 700, fontSize: '1.15em' }} {...p} />,
    h2:     ({ node, ...p }) => <p style={{ margin: 0, fontWeight: 700, fontSize: '1.08em' }} {...p} />,
    h3:     ({ node, ...p }) => <p style={{ margin: 0, fontWeight: 600 }} {...p} />,
    h4:     ({ node, ...p }) => <p style={{ margin: 0, fontWeight: 600 }} {...p} />,
    blockquote: ({ node, ...p }) => (
      <blockquote style={{ margin: 0, paddingLeft: '12px', borderLeft: '3px solid rgba(0,0,0,0.12)', opacity: 0.85 }} {...p} />
    ),
    a: ({ node, ...p }) => (
      <a style={{ color: '#007AFF', textDecoration: 'underline' }} target="_blank" rel="noopener noreferrer" {...p} />
    ),
    hr: () => <hr style={{ border: 'none', borderTop: '1px solid rgba(0,0,0,0.1)', margin: '4px 0' }} />,
    table: ({ node, ...p }) => (
      <div style={{ overflowX: 'auto' }}>
        <table style={{ borderCollapse: 'collapse', fontSize: '0.92em' }} {...p} />
      </div>
    ),
    th: ({ node, ...p }) => <th style={{ border: '1px solid rgba(0,0,0,0.12)', padding: '4px 8px', textAlign: 'left', fontWeight: 600 }} {...p} />,
    td: ({ node, ...p }) => <td style={{ border: '1px solid rgba(0,0,0,0.12)', padding: '4px 8px' }} {...p} />,

    // Fenced code: a dark monospace box that scrolls sideways instead of wrapping.
    // The <code> inside is told it's a block so it doesn't get inline styling.
    pre: ({ node, children }) => {
      const box = (
        <pre style={{
          background: '#1A1A2E', color: '#CDD6F4', fontFamily: MONO, fontSize: s.code,
          lineHeight: 1.7, padding: s.pad, borderRadius: '12px', overflowX: 'auto',
          margin: 0, maxWidth: '100%', whiteSpace: 'pre',
        }}>
          {Children.map(children, c => (isValidElement(c) ? cloneElement(c, { block: true }) : c))}
        </pre>
      )
      const action = codeAction?.(fencedCode(children))
      if (!action) return box
      return (
        <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', minWidth: 0 }}>
          {box}
          {action}
        </div>
      )
    },
    code: ({ node, block, className, ...p }) => block
      ? <code className={className} style={{ fontFamily: 'inherit' }} {...p} />
      : <code style={{
          fontFamily: MONO, fontSize: '0.88em', background: 'rgba(0,0,0,0.07)',
          padding: '1px 5px', borderRadius: '4px', overflowWrap: 'anywhere',
        }} {...p} />,
  }
}

// codeAction, optional: ({ text, lang }) => a React node shown under that
// fenced code block, or null for none.
export default function Markdown({ content, size = 'md', codeAction }) {
  const comps = useMemo(() => components(size, codeAction), [size, codeAction])
  if (!content) return null
  const gap = (SIZES[size] ?? SIZES.md).gap
  return (
    <div className="qm-markdown" style={{ display: 'flex', flexDirection: 'column', gap, minWidth: 0 }}>
      <ReactMarkdown remarkPlugins={REMARK} rehypePlugins={REHYPE} components={comps}>
        {normalizeMathDelimiters(content)}
      </ReactMarkdown>
    </div>
  )
}

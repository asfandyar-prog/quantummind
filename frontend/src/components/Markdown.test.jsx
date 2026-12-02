// Model output is untrusted: HTML in it must render as text, never as markup.
// Rendered to a static string (no DOM needed); the escaped text proves React
// treated it as a text node.
import { describe, expect, it } from 'vitest'
import { renderToStaticMarkup } from 'react-dom/server'
import Markdown from './Markdown'

const render = (content, size) => renderToStaticMarkup(<Markdown content={content} size={size} />)

describe('Markdown', () => {
  it('renders an <img onerror> payload as text, not an element', () => {
    const html = render('Here is a picture: <img src=x onerror=alert(1)>')
    expect(html).not.toMatch(/<img/i)
    expect(html).toContain('&lt;img src=x onerror=alert(1)&gt;')
  })

  it('keeps a block-level HTML payload as text too', () => {
    const html = render('<img src=x onerror=alert(1)>\n\n<script>alert(1)</script>')
    expect(html).not.toMatch(/<img|<script/i)
    expect(html).toContain('&lt;script&gt;')
  })

  it('does not let a javascript: link through', () => {
    const html = render('[click](javascript:alert(1))')
    expect(html).not.toMatch(/javascript:/i)
  })

  it('renders the Markdown the tutor uses', () => {
    const html = render('**Bell state** and *phase*, with `qc.h(0)`:\n\n- one\n- two\n\n```python\nqc.cx(0, 1)\n```', 'sm')
    expect(html).toContain('<strong')
    expect(html).toContain('<em')
    expect(html).toMatch(/<code style="[^"]*background[^"]*">qc\.h\(0\)<\/code>/)
    expect(html).toMatch(/<ul[^>]*>\s*<li/)
    expect(html).toMatch(/<pre style="[^"]*overflow-x:auto[^"]*"><code class="language-python"[^>]*>qc\.cx\(0, 1\)/)
  })

  it('typesets $...$, $$...$$, \\( \\) and \\[ \\] with KaTeX', () => {
    for (const md of ['amp $\\alpha$', 'amp \\(\\alpha\\)', 'eq\n\n$$\n\\alpha\n$$', 'eq\n\\[\\alpha\\]']) {
      const html = render(md)
      expect(html, md).toContain('class="katex"')
      expect(html, md).toContain('α')                       // rendered, not the raw command
      expect(html, md).not.toMatch(/\\\(|\\\[|\$/)          // no delimiters left as text
    }
    expect(render('eq\n\\[\\alpha\\]')).toContain('katex-display')
  })

  it('leaves LaTeX inside code untouched', () => {
    const html = render('`\\(x\\)`\n\n```python\nprint("$x$")\n```')
    expect(html).not.toContain('class="katex"')
    expect(html).toContain('\\(x\\)')
    expect(html).toContain('print(&quot;$x$&quot;)')
  })

  it('does not let KaTeX add links or HTML', () => {
    const html = render('$\\href{javascript:alert(1)}{x}$ and $\\htmlId{a}{y}$')
      // KaTeX keeps the source as escaped text in a MathML <annotation>; ignore that.
      .replace(/<annotation[\s\S]*?<\/annotation>/g, '')
    expect(html).not.toMatch(/<a\b|javascript:|id="a"/)
  })

  it('calls codeAction with each fenced block and shows what it returns', () => {
    const seen = []
    const action = ({ text, lang }) => {
      seen.push({ text, lang })
      return lang === 'python' ? <button>insert</button> : null
    }
    const md = "Try:\n\n```python\nqc.h(0)\nqc.cx(0, 1)\n```\n\n**Output:**\n\n```\n{'00': 512}\n```"
    const html = renderToStaticMarkup(<Markdown content={md} codeAction={action} />)
    expect(seen).toEqual([
      { text: 'qc.h(0)\nqc.cx(0, 1)', lang: 'python' },
      { text: "{'00': 512}", lang: '' },
    ])
    expect(html.match(/<button>insert<\/button>/g)).toHaveLength(1)   // only under the Python block
  })
})

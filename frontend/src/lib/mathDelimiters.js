// remark-math understands $...$ and $$...$$ only. Models also write LaTeX's
// \( ... \) and \[ ... \], so rewrite those to dollar form before parsing.
// Code is left alone: fenced blocks and `inline code` keep their backslashes.

const FENCE = /^\s*(`{3,}|~{3,})/
const INLINE_CODE = /(`+)[\s\S]*?\1/g

function convertProse(text) {
  let out = ''
  let last = 0
  for (const m of text.matchAll(INLINE_CODE)) {
    out += convertMath(text.slice(last, m.index)) + m[0]
    last = m.index + m[0].length
  }
  return out + convertMath(text.slice(last))
}

function convertMath(text) {
  return text
    // \[ ... \] alone on its line(s): a display block. Elsewhere: inline $$...$$.
    .replace(/^([ \t]*)\\\[([\s\S]+?)\\\][ \t]*$/gm, (_, indent, m) => `${indent}$$\n${indent}${m.trim()}\n${indent}$$`)
    .replace(/\\\[([\s\S]+?)\\\]/g, (_, m) => '$$' + m.trim() + '$$')
    .replace(/\\\(([\s\S]+?)\\\)/g, (_, m) => '$' + m.trim() + '$')
}

export function normalizeMathDelimiters(md) {
  if (!md || !/\\[([]/.test(md)) return md
  const chunks = []          // { code, text }
  let buf = []
  let fence = null
  for (const line of md.split('\n')) {
    const f = FENCE.exec(line)
    if (fence) {
      buf.push(line)
      if (f && f[1][0] === fence[0] && f[1].length >= fence.length) {
        chunks.push({ code: true, text: buf.join('\n') })
        buf = []
        fence = null
      }
    } else if (f) {
      if (buf.length) chunks.push({ code: false, text: buf.join('\n') })
      buf = [line]
      fence = f[1]
    } else {
      buf.push(line)
    }
  }
  if (buf.length) chunks.push({ code: Boolean(fence), text: buf.join('\n') })
  return chunks.map(c => (c.code ? c.text : convertProse(c.text))).join('\n')
}

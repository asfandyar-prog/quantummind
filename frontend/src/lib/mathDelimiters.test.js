import { describe, expect, it } from 'vitest'
import { normalizeMathDelimiters as norm } from './mathDelimiters'

describe('normalizeMathDelimiters', () => {
  it('turns \\( \\) into inline dollars', () => {
    expect(norm('state \\( |11\\rangle \\) here')).toBe('state $|11\\rangle$ here')
  })

  it('turns a \\[ \\] line into a display block', () => {
    expect(norm('Before\n\\[ \\frac{1}{\\sqrt2} \\]\nAfter')).toBe('Before\n$$\n\\frac{1}{\\sqrt2}\n$$\nAfter')
  })

  it('turns a mid-sentence \\[ \\] into $$...$$', () => {
    expect(norm('so \\[x^2\\] holds')).toBe('so $$x^2$$ holds')
  })

  it('leaves fenced code and inline code alone', () => {
    const md = 'See `print("\\(x\\)")` and\n```python\ns = "\\[a\\]"\n```\nthen \\(y\\)'
    expect(norm(md)).toBe('See `print("\\(x\\)")` and\n```python\ns = "\\[a\\]"\n```\nthen $y$')
  })

  it('returns text without LaTeX delimiters unchanged', () => {
    expect(norm('plain **text** with $x$')).toBe('plain **text** with $x$')
    expect(norm('')).toBe('')
  })
})

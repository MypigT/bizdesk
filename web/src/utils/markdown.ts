/** 极简 Markdown -> HTML：加粗、行内代码、标题、无序列表、表格、换行。
 *  先整体转义 HTML 再替换少量语法，避免 XSS。 */

const esc = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;')

function inline(s: string): string {
  return s.replace(/\*\*(.+?)\*\*/g, '<strong>$1</strong>').replace(/`([^`]+)`/g, '<code>$1</code>')
}

const isTableRow = (l: string) => /^\s*\|.*\|\s*$/.test(l)
const isTableSep = (l: string) => /^\s*\|[\s:|-]+\|\s*$/.test(l) && l.includes('-')

function cells(row: string): string[] {
  return row.trim().replace(/^\||\|$/g, '').split('|').map((c) => c.trim())
}

export function renderMarkdown(src: string): string {
  const lines = esc(src).split('\n')
  const out: string[] = []
  let inList = false
  let i = 0

  const closeList = () => {
    if (inList) {
      out.push('</ul>')
      inList = false
    }
  }

  while (i < lines.length) {
    const line = lines[i].trimEnd()

    // 表格：| a | b | 紧跟 |---|
    if (isTableRow(line) && i + 1 < lines.length && isTableSep(lines[i + 1])) {
      closeList()
      const head = cells(line)
      i += 2
      const body: string[][] = []
      while (i < lines.length && isTableRow(lines[i])) body.push(cells(lines[i++]))
      out.push(
        `<div class="md-table-wrap"><table><thead><tr>${head
          .map((h) => `<th>${inline(h)}</th>`)
          .join('')}</tr></thead><tbody>${body
          .map((r) => `<tr>${r.map((c) => `<td>${inline(c)}</td>`).join('')}</tr>`)
          .join('')}</tbody></table></div>`
      )
      continue
    }

    const listMatch = /^\s*[-*]\s+(.*)$/.exec(line)
    if (listMatch) {
      if (!inList) {
        out.push('<ul>')
        inList = true
      }
      out.push(`<li>${inline(listMatch[1])}</li>`)
      i++
      continue
    }
    closeList()

    const h = /^(#{1,4})\s+(.*)$/.exec(line)
    if (h) {
      out.push(`<h${Math.min(h[1].length + 2, 5)}>${inline(h[2])}</h${Math.min(h[1].length + 2, 5)}>`)
      i++
      continue
    }
    if (!line) {
      out.push('<div class="md-gap"></div>')
      i++
      continue
    }
    out.push(`<p>${inline(line)}</p>`)
    i++
  }
  closeList()
  return out.join('')
}

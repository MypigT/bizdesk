import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
const p = await b.newPage({ viewport: { width: 1440, height: 980 } })
const logs = []
p.on('console', m => logs.push(m.type() + ': ' + m.text()))
p.on('pageerror', e => logs.push('PAGEERR: ' + e.message))
p.on('response', async r => {
  if (r.url().includes('/api/')) logs.push(`RES ${r.status()} ${r.url()} `)
})
await p.goto('http://127.0.0.1:8010/#/login', { waitUntil: 'networkidle' })
await p.click('button.el-button--primary')
await p.waitForTimeout(1200)
await p.goto('http://127.0.0.1:8010/#/customers', { waitUntil: 'networkidle' })
await p.waitForTimeout(1800)
await p.goto('http://127.0.0.1:8010/#/dashboard', { waitUntil: 'networkidle' })
await p.waitForTimeout(1800)
const dash = await p.evaluate(() => {
  const cards = [...document.querySelectorAll('.bd-card')]
  return cards.map(c => ({ title: c.querySelector('.bd-card-title')?.innerText, canvas: !!c.querySelector('canvas'), text: c.innerText.slice(0, 120) }))
})
console.log(JSON.stringify(dash, null, 1))
console.log(logs.filter(l => !l.includes('RES 200')).join('\n'))
await b.close()

import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
const p = await b.newPage({ viewport: { width: 1440, height: 950 } })
const errs = []
p.on('pageerror', e => errs.push('PAGE ' + e.message))
p.on('console', m => { if (m.type() === 'error') errs.push('CONSOLE ' + m.text()) })
await p.goto('http://127.0.0.1:8010/#/login', { waitUntil: 'networkidle' })
await p.click('button.el-button--primary')
await p.waitForTimeout(1200)
await p.goto('http://127.0.0.1:8010/#/assistant', { waitUntil: 'networkidle' })
await p.waitForTimeout(1200)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/32-assistant-presets.png' })
console.log('ERRORS:', errs.length ? errs.join('\n').slice(0, 800) : 'none')
await b.close()

import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
const p = await b.newPage({ viewport: { width: 1440, height: 980 } })
const errs = []
p.on('pageerror', e => errs.push('PAGE ' + e.message))
p.on('console', m => { if (m.type() === 'error') errs.push('CONSOLE ' + m.text()) })

await p.goto('http://127.0.0.1:8010/#/login', { waitUntil: 'networkidle' })
await p.click('button.el-button--primary')
await p.waitForTimeout(1500)

await p.goto('http://127.0.0.1:8010/#/dashboard', { waitUntil: 'networkidle' })
await p.waitForTimeout(1500)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/27-dashboard-viz.png', fullPage: true })

await p.goto('http://127.0.0.1:8010/#/products', { waitUntil: 'networkidle' })
await p.waitForTimeout(1500)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/28-products-viz.png', fullPage: true })
await p.click('text=出入库 >> nth=0')
await p.waitForTimeout(900)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/29-stock-flow.png' })
await p.keyboard.press('Escape')

await p.goto('http://127.0.0.1:8010/#/customers', { waitUntil: 'networkidle' })
await p.waitForTimeout(1500)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/30-customers-viz.png', fullPage: true })

console.log('ERRORS:', errs.length ? errs.join('\n').slice(0, 800) : 'none')
await b.close()

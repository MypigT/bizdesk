import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
const p = await b.newPage({ viewport: { width: 1440, height: 900 } })
const errs = []
p.on('pageerror', e => errs.push(e.message))
p.on('console', m => { if (m.type() === 'error') errs.push('CONSOLE ' + m.text()) })

await p.goto('http://127.0.0.1:8010/#/login', { waitUntil: 'networkidle' })
await p.click('button.el-button--primary')
await p.waitForTimeout(2000)

// 商品页 -> 智能补货
await p.goto('http://127.0.0.1:8010/#/products', { waitUntil: 'networkidle' })
await p.waitForTimeout(1500)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/20-products-restock-btn.png' })
await p.click('text=智能补货')
await p.waitForTimeout(2000)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/21-restock-dialog.png' })

// AI 解读
await p.click('text=AI 解读')
await p.waitForTimeout(12000)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/22-restock-ai.png' })

console.log('ERRORS:', errs.length ? errs.join('\n').slice(0, 800) : 'none')
await b.close()

import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
const p = await b.newPage({ viewport: { width: 1440, height: 900 } })
const errs = []
p.on('pageerror', e => errs.push(e.message))
p.on('console', m => { if (m.type() === 'error') errs.push('CONSOLE ' + m.text()) })

await p.goto('http://127.0.0.1:8010/#/login', { waitUntil: 'networkidle' })
await p.click('button.el-button--primary')
await p.waitForTimeout(2000)
await p.goto('http://127.0.0.1:8010/#/assistant', { waitUntil: 'networkidle' })
await p.waitForTimeout(1000)

// 点预设里的开单
await p.click('.preset >> nth=3')
await p.waitForTimeout(22000)
await p.screenshot({ path: 'C:/Twork/bizdesk/shots/23-draft-card.png' })

// 确认开单
const btn = p.locator('text=确认开单')
if (await btn.count()) {
  await btn.click()
  await p.waitForTimeout(3000)
  await p.screenshot({ path: 'C:/Twork/bizdesk/shots/24-draft-confirmed.png' })
} else {
  console.log('确认按钮未出现')
}

console.log('ERRORS:', errs.length ? errs.join('\n').slice(0, 600) : 'none')
await b.close()

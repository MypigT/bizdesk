import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
const p = await b.newPage({ viewport: { width: 1440, height: 980 } })
await p.goto('http://127.0.0.1:8010/#/login', { waitUntil: 'networkidle' })
await p.click('button.el-button--primary')
await p.waitForTimeout(1200)
await p.goto('http://127.0.0.1:8010/#/customers', { waitUntil: 'networkidle' })
await p.waitForTimeout(1500)
const info = await p.evaluate(() => {
  const el = document.querySelector('.bd-card [style*="height: 230px"]')
  // echarts instance stored via internal attr
  const inst = window.echarts && window.echarts.getInstanceByDom ? window.echarts.getInstanceByDom(el) : null
  return { hasEl: !!el, w: el?.clientWidth, h: el?.clientHeight, text: el?.innerText?.slice(0,200) }
})
console.log(JSON.stringify(info))
const data = await p.evaluate(async () => {
  const r = await fetch('/api/customers/stats', { headers: { Authorization: 'Bearer ' + localStorage.getItem('token') } })
  return await r.json()
})
console.log(JSON.stringify(data))
await b.close()

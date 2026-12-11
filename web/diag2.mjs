import { chromium } from 'playwright'
const b = await chromium.launch({ executablePath: 'C:/Program Files/Google/Chrome/Application/chrome.exe' })
const p = await b.newPage({ viewport: { width: 1440, height: 980 } })
await p.goto('http://127.0.0.1:8010/#/login', { waitUntil: 'networkidle' })
await p.click('button.el-button--primary')
await p.waitForTimeout(1200)
await p.goto('http://127.0.0.1:8010/#/customers', { waitUntil: 'networkidle' })
await p.waitForTimeout(2000)
const info = await p.evaluate(() => {
  const cards = [...document.querySelectorAll('.bd-card')]
  const chartCard = cards.find(c => c.innerText.includes('客户欠款排行'))
  const el = chartCard?.querySelector('div[style*="height: 230px"]')
  const canvas = el?.querySelector('canvas')
  // find echarts instance via internal property
  let inst = null
  for (const k in el) if (k.startsWith('__ec_inner')) inst = k
  const opt = inst ? el[inst]._model?.option : null
  return {
    elW: el?.clientWidth, elH: el?.clientHeight,
    canvasW: canvas?.width, canvasH: canvas?.height,
    xAxisMax: opt?.xAxis?.[0]?.max,
    seriesData: opt?.series?.[0]?.data,
    yAxisData: opt?.yAxis?.[0]?.data
  }
})
console.log(JSON.stringify(info))
await b.close()

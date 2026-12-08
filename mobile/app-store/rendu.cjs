// Rendu des captures App Store : chaque <section class="s"> → app-store/store/<id>.png (1320×2868)
// PW=chemin/vers/node_modules/playwright node mobile/app-store/rendu.cjs
const { chromium } = require(process.env.PW || '/Users/amine/Code/bodycaretravel/node_modules/playwright')
const path = require('path')
;(async () => {
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {})
  const p = await b.newPage({ viewport: { width: 1320, height: 2868 } })
  await p.goto('file://' + path.join(__dirname, 'captures-store.html'), { waitUntil: 'networkidle' })
  await p.waitForTimeout(1000)
  for (const el of await p.$$('section.s')) {
    await el.screenshot({ path: path.join(__dirname, 'store', (await el.getAttribute('id')) + '.png') })
  }
  await b.close()
})()

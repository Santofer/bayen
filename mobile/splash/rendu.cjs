// splash.html → ios/App/App/Assets.xcassets/Splash.imageset/splash.png (1290×2796)
const { chromium } = require(process.env.PW || '/Users/amine/Code/netspace-ui-passe/node_modules/playwright')
const fs = require('fs'), path = require('path')
;(async () => {
  const b = await chromium.launch(process.env.CHROME ? { executablePath: process.env.CHROME } : {})
  const p = await b.newPage({ viewport: { width: 430, height: 932 }, deviceScaleFactor: 3 })
  const svg = fs.readFileSync(path.join(__dirname, '../../design/logo/bayen-wordmark-cuillere.svg'), 'utf8')
  await p.goto('file://' + path.join(__dirname, 'splash.html'), { waitUntil: 'networkidle' })
  // image en data-URL : sinon le canvas est « contaminé » (file://) et illisible
  const png = 'data:image/png;base64,' + fs.readFileSync(path.join(__dirname, 'scene.png')).toString('base64')
  await p.evaluate(async (src) => { const i = document.querySelector('.scene'); i.src = src; await i.decode() }, png)
  // couleur du ciel = pixel en haut de la scène, pour que l'aplat la prolonge sans couture
  const ciel = await p.evaluate(() => { const i = document.querySelector('.scene'), c = document.createElement('canvas')
    c.width = i.naturalWidth; c.height = 20; const x = c.getContext('2d'); x.drawImage(i, 0, 0)
    const d = x.getImageData(0, 4, c.width, 1).data; let r = 0, g = 0, bl = 0, n = c.width
    for (let k = 0; k < n; k++) { r += d[k * 4]; g += d[k * 4 + 1]; bl += d[k * 4 + 2] }
    return `rgb(${Math.round(r / n)},${Math.round(g / n)},${Math.round(bl / n)})` })
  await p.evaluate(([s, c]) => { document.querySelector('.logo').innerHTML = s; document.body.style.setProperty('--ciel', c) }, [svg, ciel])
  const out = path.join(__dirname, '../ios/App/App/Assets.xcassets/Splash.imageset/splash.png')
  await p.screenshot({ path: out })
  console.log('ciel', ciel)
  await b.close()
})()

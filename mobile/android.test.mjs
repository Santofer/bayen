import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'

const read = path => readFileSync(new URL('./android/app/src/main/' + path, import.meta.url), 'utf8')

test('La version Android utilise Bayen en HTTPS et embarque la page hors connexion', () => {
  const config = JSON.parse(read('assets/capacitor.config.json'))
  assert.equal(config.appId, 'ma.bayen.app')
  assert.equal(config.server.url, 'https://bayen.ma')
  assert.equal(config.server.cleartext, false)
  assert.equal(config.server.errorPath, 'offline.html')
  assert.ok(read('assets/public/offline.html').length)
})

test('Scanner et partage sont disponibles, la caméra reste facultative', () => {
  const plugins = JSON.parse(read('assets/capacitor.plugins.json')).map(p => p.pkg)
  for (const name of ['barcode-scanner', 'filesystem', 'share']) {
    assert.ok(plugins.includes('@capacitor/' + name), name)
  }
  const manifest = read('AndroidManifest.xml')
  assert.match(manifest, /android.permission.CAMERA/)
  assert.match(manifest, /android.hardware.camera" android:required="false"/)
  assert.doesNotMatch(read('res/xml/file_paths.xml'), /<external-path/)
})

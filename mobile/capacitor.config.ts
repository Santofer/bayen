import type { CapacitorConfig } from '@capacitor/cli'

// L'app iOS affiche le site en production : chaque déploiement de bayen.ma met l'app à jour,
// sans repasser par l'App Store. Les fonctions natives (scanner…) passent par les plugins.
const config: CapacitorConfig = {
  appId: 'ma.bayen.app',
  appName: 'Bayen',
  webDir: 'www',
  server: {
    // BAYEN_URL=http://localhost:4322 npx cap sync ios : tester l'app contre le serveur de dev
    url: process.env.BAYEN_URL ?? 'https://bayen.ma',
    cleartext: !!process.env.BAYEN_URL,
    // le site appelle l'API et les images sur ces domaines
    allowNavigation: ['bayen.ma', '*.bayen.ma', 'localhost'],
  },
  ios: {
    contentInset: 'always',
    backgroundColor: '#FFF8EC',
  },
}

export default config

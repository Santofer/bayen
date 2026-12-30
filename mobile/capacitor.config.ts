import type { CapacitorConfig } from '@capacitor/cli'

// Chaque app affiche le site en production : chaque déploiement de bayen.ma met l'app à jour,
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
    // sans réseau : page Bayen (Naânaa) au lieu de l'erreur du WebView
    errorPath: 'offline.html',
  },
  ios: {
    contentInset: 'never',
    backgroundColor: '#FFF8EC',
  },
  plugins: {
    // scène riso (Naânaa, thé à la menthe) + logo au lancement (splash/splash.html) ; la page le masque dès qu'elle est prête (Layout.astro),
    // filet de sécurité : masqué au bout de 3 s quoi qu'il arrive
    SplashScreen: { launchAutoHide: true, launchShowDuration: 3000, launchFadeOutDuration: 200, backgroundColor: '#FDD577', showSpinner: false },
    StatusBar: { style: 'DEFAULT' },          // texte sombre sur crème, clair en mode sombre
    Keyboard: { resize: 'native', style: 'DEFAULT' },
  },
}

export default config

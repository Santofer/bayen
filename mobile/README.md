# Bayen iOS (Capacitor)

L'app iOS affiche https://bayen.ma dans une coquille native (`capacitor.config.ts`) : chaque déploiement du
site met l'app à jour sans repasser par l'App Store. Fonction native : le scanner de code-barres
(`@capacitor/barcode-scanner`), appelé par `frontend/src/components/BarcodeScanner.tsx` quand la page tourne
dans l'app.

```bash
cd mobile && npm ci
npx cap sync ios                              # après toute modification de capacitor.config.ts ou des plugins
BAYEN_URL=http://localhost:4321 npx cap sync ios   # tester contre le serveur de dev (resynchroniser ensuite sans)
npx cap open ios                              # ouvre le projet dans Xcode
```

TestFlight / App Store : dans Xcode, cible App → Signing & Capabilities → choisir l'équipe du compte
développeur, puis Product → Archive → Distribute App. Identifiant : `ma.bayen.app`.

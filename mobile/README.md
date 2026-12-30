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

## Widget et raccourci Scanner (iOS 16+)

Le petit widget et les phrases Siri « Scanner avec Bayen » et « Scanner un produit avec Bayen »
ouvrent la page de scan dans l’app. Seule l’app utilise la caméra. Le widget ne lit aucun historique.
La cible ScannerWidget utilise `ma.bayen.app.ScannerWidget`. Pour une archive, vérifier sa signature
et garder ses numéros de version et de build identiques à ceux de la cible App.

Depuis `mobile/ios/App`, tester le routage avec
`swiftc App/ScanRoute.swift Tests/main.swift -o /tmp/bayen-scan-test && /tmp/bayen-scan-test`.

Sur iPhone, ajouter le widget Bayen et le toucher après avoir quitté l’app. Annuler le scan,
revenir à l’accueil puis demander à Siri « Scanner avec Bayen ». Vérifier que la caméra se rouvre
une seule fois. Refaire en partant d’une fiche produit, puis vérifier la saisie manuelle si la
caméra est refusée et l’ouverture normale d’un lien produit. Pour revenir en arrière, annuler
le commit de la fonctionnalité et reconstruire l’app.

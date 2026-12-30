# Bayen iOS et Android (Capacitor)

Chaque app affiche https://bayen.ma dans une coquille native (`capacitor.config.ts`) : chaque déploiement du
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

## Android

Depuis la racine, avec Node 24, JDK 21 et le SDK Android 37. Garder BAYEN_URL absent pour les contrôles de distribution.

```bash
cd mobile
npm ci
npm run sync:android
npm run test:android
cd android
./gradlew :app:assembleDebug :app:bundleRelease
```

Le projet utilise `ma.bayen.app` et démarre à la version Android 1.0 (code 1).
Le bundle local non signé se trouve dans `app/build/outputs/bundle/release/`.
La CI compile sans signature ni envoi. Ne jamais ajouter de clé au dépôt.

Sur un téléphone Android, installer le paquet de débogage avec `./gradlew :app:installDebug`.
Vérifier le démarrage en français et en darija, la navigation retour, le scan EAN,
le refus caméra suivi de la saisie manuelle, puis le partage d’un score en image
(annuler avant envoi). Relancer hors connexion et tester la reprise du réseau.

Avant toute distribution, confirmer l'identifiant dans Play Console, vérifier la fiche,
les captures et les déclarations de données, puis préparer la signature hors dépôt.
Obtenir l'accord d'Amine avant tout envoi, y compris en test interne.
Pour revenir en arrière avant fusion, fermer la demande de fusion. Après fusion,
annuler le commit dans une nouvelle demande de fusion.

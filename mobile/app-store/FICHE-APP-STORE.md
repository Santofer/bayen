# Bayen sur l'App Store : fiche prête à coller

Tout ce qu'il faut saisir dans App Store Connect (app « Bayen », bundle `ma.bayen.app`, équipe 29LGF597H5).
Captures : `store/01…07.png` (1320 × 2868, format iPhone 6,9", accepté pour tous les iPhone).
Régénérer : `CHROME=… PW=… node mobile/app-store/rendu.cjs` (voir l'en-tête de `rendu.cjs`).

---

## 1. Informations de l'app

| Champ | Valeur | Limite |
|---|---|---|
| Nom | **Bayen : scanner alimentaire** | 27 / 30 |
| Sous-titre | **Score santé, additifs, repas** | 28 / 30 |
| Catégorie principale | Santé et forme | |
| Catégorie secondaire | Cuisine et boissons | |
| Langue principale | Français | |
| URL de confidentialité | https://bayen.ma/confidentialite | |
| URL d'assistance | https://bayen.ma/a-propos | |
| URL marketing | https://bayen.ma | |
| Copyright | 2026 N0 | |
| Prix | Gratuit, sans achat intégré | |
| Disponibilité | Tous les pays (ou Maroc + France/Belgique/Canada pour commencer) | |

## 2. Texte promotionnel (modifiable sans nouvelle version, 170 car.)

> Scanne tes produits au supermarché et découvre leur score santé en 3 secondes. Additifs, sucre, sel, beauté et repas : c'est clair, ça se voit. Gratuit.

## 3. Description (4 000 car. max)

```
Bayen, « c'est clair, ça se voit » en darija : l'appli qui note tes produits du quotidien au Maroc.

SCANNE, COMPRENDS, CHOISIS
Pointe la caméra sur un code-barres : Bayen affiche un score de 0 à 100, expliqué ligne par ligne. Nutri-Score, degré de transformation (NOVA), additifs, sucre, sel, graisses saturées : tu vois exactement ce qui fait monter ou baisser la note.

DES PRODUITS D'ICI
Des milliers de produits vendus au Maroc, complétés chaque jour par la communauté. Un produit manque ? Prends l'emballage en photo et Bayen complète la fiche.

COMPARE AVANT D'ACHETER
Deux yaourts, deux jus, deux paquets de biscuits : mets-les face à face et vois lequel est le meilleur choix, critère par critère.

TON PLAT EN PHOTO
Harira, tajine, couscous, msemen… Prends ton assiette en photo : Bayen estime les calories et les macros en fourchette, avec un conseil simple. Une estimation, jamais un avis médical.

UNIVERS BEAUTÉ
Crèmes, shampoings, solaires : Bayen lit la liste INCI et vérifie chaque ingrédient contre les listes officielles européennes. Les perturbateurs endocriniens suspectés sont signalés, avec leur source.

ADDITIFS SANS JARGON
150 additifs E-xxx classés : sûr, à limiter, à éviter, interdit dans l'UE. Avec des explications que tout le monde comprend.

PROTÉINES, HALAL, LISTE DE COURSES
Trouve les produits riches en protéines et pauvres en sucre, repère le logo halal, garde ta liste de courses et ton historique de scans.

EN FRANÇAIS ET EN DARIJA
Toute l'appli passe en darija d'un geste. Naânaa, notre brin de menthe, répond à tes questions.

TRANSPARENT ET INDÉPENDANT
Le score est calculé par un algorithme public et déterministe (méthode détaillée sur bayen.ma/methodologie). Aucune marque ne paie pour sa note. Pas de publicité, pas de traceur, aucune donnée vendue. Code source ouvert (licence AGPL).

Bayen est gratuit. Le compte est facultatif : il sert à gagner des points en contribuant et à garder ton journal repas.
```

## 4. Mots-clés (100 car., séparés par des virgules, sans espace)

```
nutriscore,additifs,code-barres,calories,halal,maroc,darija,cosmétique,ingrédients,protéines,santé
```
(98 caractères. Pas de nom de concurrent : Apple refuse les marques des autres apps.)

## 5. Fiche en arabe (darija), facultative mais conseillée

Ajouter la localisation « Arabe » dans App Store Connect :

- Nom : **باين : سكانر الماكلة** (20)
- Sous-titre : **النقطة ديال الصحة، الإضافات** (27)
- Texte promotionnel : سكاني المنتوجات ف السوبرماركي وشوف النقطة ديال الصحة ف 3 ثواني. الإضافات، السكر، الملحة، التجميل والماكلة: باين، كيبان. فابور.
- Mots-clés : `نوتريسكور,إضافات,كالوري,حلال,المغرب,الدارجة,كود بار,تجميل,بروتين,صحة`
- Description : reprendre la description française (Apple accepte une description en français dans la fiche arabe), ou la faire traduire.

## 6. Âge (questionnaire App Store Connect)

Répondre **Aucun** partout (pas de violence, pas de contenu adulte, pas de jeux d'argent), sauf :
- Contenu généré par les utilisateurs : **Oui**. Les fiches et photos d'emballage passent des filtres automatiques (anti-spam, limites de débit, garde-fous nutritionnels) et l'équipe peut les corriger ou les retirer depuis Directus. Apple attend aussi un moyen de signaler un contenu : le bouton de correction des fiches et contact@n0.ma (cité dans la page de confidentialité) en tiennent lieu.
- Accès web sans restriction : **Non** (la navigation reste sur bayen.ma).
- Informations médicales : **Non** (estimations nutritionnelles, pas de diagnostic ni de traitement).

Résultat attendu : **4+**.

## 7. Confidentialité de l'app (« étiquette nutritionnelle » Apple)

Suivi (tracking) : **Non**. Aucune donnée n'est partagée avec des courtiers ni utilisée pour la publicité.

Données collectées :

| Type Apple | Donnée Bayen | Liée à l'utilisateur | Usage |
|---|---|---|---|
| Coordonnées → Adresse e-mail | e-mail du compte (facultatif) | Oui | Fonctionnalités de l'app |
| Contenu utilisateur → Photos | photos d'emballage et de plats envoyées | Oui si connecté | Fonctionnalités de l'app |
| Contenu utilisateur → Autre | contributions (fiches, prix), messages à Naânaa | Oui si connecté | Fonctionnalités de l'app |
| Santé et forme → Forme | journal repas (calories estimées) | Oui | Fonctionnalités de l'app |
| Identifiants → ID utilisateur | identifiant du compte | Oui | Fonctionnalités de l'app |
| Utilisation → Interaction avec le produit | codes-barres scannés, statistiques Umami sans cookie | **Non** | Analyses |

Le profil santé (allergies, objectifs) reste sur le téléphone : **non collecté**.

## 8. Notes pour la revue Apple (champ « Notes »)

```
Bayen rates everyday food and cosmetic products sold in Morocco (French and Moroccan Arabic).

Native features in this build:
- Native barcode scanner (camera) — tap the green scan button in the tab bar.
- Native iOS share sheet on product pages.
- Pull to refresh, swipe-back navigation, haptic feedback on scan.
- Universal links for bayen.ma product pages.
- Offline screen when there is no connection.

No account is needed to use the app. An account is optional (points, meal journal).
Account deletion: Compte tab → « Supprimer mon compte » (deletes the account immediately).
Privacy policy: Home → Réglages → Confidentialité, or https://bayen.ma/confidentialite.

Any packaged food barcode works with the scanner; without a product at hand, use the Chercher tab (e.g. "Kéfir").
Meal estimates are clearly labelled as estimates, not medical advice.
User contributions (product photos and data) are rate-limited, spam-filtered and monitored by our team, who can correct or remove them. Users can report a problem at contact@n0.ma.
```

Compte de démonstration : pas obligatoire (tout fonctionne sans compte). Si tu veux qu'Apple teste
le journal repas, crée un compte de test sur bayen.ma et mets ses identifiants dans « Informations de
connexion ».

## 9. Chiffrement (export)

`ITSAppUsesNonExemptEncryption = NO` est déjà dans `Info.plist` : App Store Connect ne posera plus la
question à chaque build (HTTPS seulement, exempté).

## 10. Points de vigilance pour la revue

- **Règle 4.2 (« site web emballé »)** : c'est le risque principal pour une app Capacitor. Nos
  arguments : scanner natif, feuille de partage, haptique, tirer pour actualiser, liens universels,
  page hors ligne, écran d'accueil propre à l'app sans menu web, barre d'onglets native. Si Apple
  refuse quand même, la parade est d'ajouter une fonction que le site ne peut pas faire (widget
  « dernier scan », raccourci Siri « Scanner un produit », notifications) : voir le plan dans le
  résumé du 8/12.
- **Règle 5.1.1(v) (suppression du compte)** : faite (Compte → Supprimer mon compte). Elle demande
  le déploiement de l'extension Directus (`bayen-api` : endpoint `delete-account`) **avant** la
  soumission.
- **Règle 1.4.1 (santé)** : les estimations repas sont présentées comme des fourchettes avec un
  rappel « pas un avis médical ». Rien à changer.
- **iPad** : l'app est déclarée iPhone seulement (portrait), donc pas de captures iPad à fournir.

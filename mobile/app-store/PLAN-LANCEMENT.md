# Bayen : plan de lancement App Store (Instagram + Facebook)

Budget : ≈ 1 500 MAD / mois (≈ 50 MAD / jour). Objectif : un maximum d'installations iPhone au Maroc,
au coût le plus bas, sans négliger l'organique (gratuit, et c'est lui qui fait baisser le coût des pubs).

## Ce qu'il faut savoir avant de dépenser

- **L'app n'existe que sur iPhone.** Au Maroc, environ 1 téléphone sur 5 est un iPhone. Une pub
  « installe l'app » montrée à un Android est perdue : les campagnes d'installation ciblent **iOS seulement**.
  Pour les autres : bayen.ma (la PWA), via une campagne séparée ou l'organique.
- **Petit budget = l'algorithme apprend lentement.** Meta veut environ 50 installations par semaine pour
  sortir de l'apprentissage. À 50 MAD/jour on n'y arrive pas : **une seule campagne, un seul ensemble de pubs,
  et on ne touche à rien pendant 7 jours**. Chaque modification relance l'apprentissage.
- **Mesure.** Sans le SDK Meta dans l'app, Meta mesure les installs iPhone par SKAdNetwork (Apple) :
  chiffres agrégés, avec 24 à 72 h de retard. Les chiffres qui font foi : App Store Connect → App Analytics
  (sources : « App Referrer », « Web Referrer », liens de campagne).

## Mesure des installs (état à la version 1.1)

**Fait dans la 1.1 (rien à faire) :**

- `Info.plist` déclare les deux identifiants SKAdNetwork de Meta (`v9wttpbfk9.skadnetwork`,
  `n38lu8286q.skadnetwork`). Dès que l'app est déclarée chez Meta, les campagnes « Promotion d'app »
  reçoivent les installs iPhone par Apple (agrégées, 24 à 72 h de retard), sans SDK ni fenêtre de suivi.

**Liens de campagne App Store (à créer par Amine, sans attendre Meta) :**

- App Store Connect → Bayen → Analytics → Acquisition → Campagnes → « Générer un lien de campagne ».
  Le lien a cette forme (le jeton `pt` est celui du compte développeur, affiché par le générateur) :

  ```text
  https://apps.apple.com/app/apple-store/id6844395340?pt=<jeton-fournisseur>&ct=<campagne>&mt=8
  ```

- Un `ct` par source, 40 caractères au plus, sans espace ni accent :

  | Source | `ct` |
  | --- | --- |
  | Pubs Meta (lien de secours, hors objectif app) | `meta-ads` |
  | Bio Instagram | `insta-bio` |
  | Bio / page Facebook | `fb-page` |
  | TikTok | `tiktok` |
  | Créateur | `influ-<nom>` |
  | Lien vers l'app depuis bayen.ma | `site-bandeau` |
  | Image « Partager ce score » (si on y met un lien un jour) | `partage-score` |

- Lecture : App Analytics → Sources → Campagnes. Une campagne n'apparaît qu'à partir de 5 installs
  (seuil de confidentialité d'Apple), avec un jour de retard.

**En attente : SDK Meta (pas dans la 1.1).** Il servira à optimiser les pubs sur un événement
de l'app (« a scanné un produit ») plutôt que sur la seule installation. Il faut d'abord :

1. le **compte Meta Business + compte publicitaire Bayen** (étape 1 ci-dessous) ;
2. l'**app déclarée** sur developers.facebook.com (étape 3) → cela donne l'**App ID** ;
3. le **Client Token** (developers.facebook.com → l'app → Paramètres → Avancé → Sécurité).

Avec ces deux valeurs, la version suivante de l'app ajoutera : `FacebookAppID`, `FacebookClientToken`,
`FacebookDisplayName` et le schéma d'URL `fb<App ID>` dans `Info.plist`, un plugin Capacitor du SDK Meta
(compatibilité Capacitor 9 à vérifier à ce moment-là), la fenêtre « Autoriser le suivi » d'Apple
(`NSUserTrackingUsageDescription`), et la mise à jour de la fiche confidentialité App Store
(« Données utilisées pour vous suivre »). Tant que le SDK n'est pas là, la fiche confidentialité ne change pas.

## Semaine 0 : préparer (sans dépenser)

1. **Compte publicitaire dédié « Bayen »** dans le Business Manager Netspace, en MAD si possible, avec un moyen
   de paiement. Aujourd'hui, aucun compte n'est dédié à Bayen.
2. **Page Facebook + compte Instagram Bayen** reliés au Business Manager, et le compte Instagram relié à la Page.
3. **Déclarer l'app iOS chez Meta** (developers.facebook.com → nouvelle app → plateforme iOS, identifiant
   App Store `6844395340`), puis l'associer au compte pub. C'est obligatoire pour l'objectif « Promotion d'app ».
4. **Liens de campagne App Store** (App Store Connect → App Analytics → Campaigns) : un lien par source
   (`ct=meta-ads`, `ct=insta-bio`, `ct=tiktok`, `ct=influ-<nom>`), pour savoir d'où viennent les installs.
5. **Lien en bio** Instagram et Facebook = lien de campagne App Store ; texte : « iPhone : App Store · Android : bayen.ma ».
6. **Créations prêtes** (projet factory, avec le badge App Store) :
   - `ad-6s.mp4` : accroche scan, la plus courte (souvent la moins chère en Reels)
   - `ad-15s.mp4` : barbu + scan + packshot
   - `ad-scores-15s.mp4` : le pont des scores « 23 … 90 »
   - `clip-refrain.mp4` : la version musicale (organique et Reels)

## Semaines 1 et 2 : test créatif (≈ 700 MAD)

- **Campagne** : objectif « Promotion d'app » → *Advantage+ app campaign*, optimisation « Installations ».
- **Ciblage** : Maroc, 18-55 ans, **appareils iOS uniquement**, toutes langues, audience large
  (pas d'intérêts : à ce budget, ils ne font que renchérir).
- **Budget** : 50 MAD/jour.
- **Pubs** : les 3 vidéos (`ad-6s`, `ad-15s`, `ad-scores-15s`) dans le même ensemble.
  Texte principal en darija, 1 ligne : « صكاني… و كلشي باين. Bayen كيعطيك النقطة ديال كل منتوج ف 3 ثواني. فابور. »
  Variante FR : « Scanne, et tout devient clair. La note santé de tes courses en 3 secondes. Gratuit. »
- **Placements** : automatiques (Reels et Stories prendront l'essentiel ; les vidéos sont en 9:16).
- **Ne rien toucher pendant 7 jours.** Au jour 8, couper la vidéo la plus chère par installation si l'écart est ≥ 2×.

Ordre de grandeur attendu (estimation, à vérifier sur les 2 premières semaines) : 5 à 15 MAD par installation iPhone
au Maroc, soit environ 50 à 140 installations pour 700 MAD.

## Semaines 3 et 4 : on garde ce qui marche (≈ 800 MAD)

- Garder la ou les 2 meilleures vidéos et ajouter **1 nouvelle** création par semaine
  (voir les idées ci-dessous). Toujours une seule campagne.
- Si une **publication organique** marche nettement mieux que les autres (partages, enregistrements),
  la mettre en pub telle quelle (« Utiliser une publication existante ») : c'est souvent la pub la moins chère.
- Si le coût par installation dépasse 20 MAD deux semaines de suite : changer d'accroche avant de changer de ciblage.

## Idées de créations (rapides, sur l'existant)

1. **« Devine la note »** : un produit marocain connu, 3 s de suspense, le score tombe (format des tampons du clip).
2. **Le comparatif** : deux yaourts côte à côte, « واش عرفتي هادشي؟ », le gagnant.
3. **Le scan en vrai** : une main, un rayon de Marjane ou de Carrefour, l'écran de l'app (captures réelles uniquement).
4. **Naânaa répond** : une question du public (« le Leben c'est sain ? »), réponse en 10 s.
5. **Beauté** : un shampooing scanné, « مخلّ هرموني مشكوك فيه », pour viser les 25-40 ans.

## L'organique (gratuit, à faire en parallèle)

- **1 Reel par jour pendant 30 jours** (calendrier Suwar existant) : produits du quotidien notés, en darija.
- **Micro-créateurs** (5 à 30 k abonnés : nutrition, sport, mamans, beauté) : app offerte + mise en avant,
  ou 300 à 800 MAD le Reel. Leur donner un lien de campagne App Store chacun (`ct=influ-<nom>`).
- **Partage WhatsApp** : bouton « Partager ce score » (voir la mise à jour 1.1) ; c'est la boucle virale
  la plus forte au Maroc.
- **Avis App Store** : les 20 premiers avis 5 étoiles changent la conversion de la fiche. Demander aux proches
  et aux premiers utilisateurs ; la 1.1 ajoute la demande d'avis Apple dans l'app.
- **ASO** : test darija vs français dans « Optimisation de la page produit » (captures dans `store-ary-6.3/`).

## Ce qu'on suit chaque lundi

| Indicateur | Où | Objectif mois 1 |
| --- | --- | --- |
| Installations totales | App Store Connect → App Analytics | 300+ |
| Coût par installation (pub) | Gestionnaire de publicités | < 12 MAD |
| Taux de conversion de la fiche | App Store Connect (vues de fiche → installs) | > 30 % |
| Scans par utilisateur actif | tableau de bord Bayen (usage) | ≥ 3 / semaine |
| Note App Store | App Store Connect | ≥ 4,6 avec 20 avis |

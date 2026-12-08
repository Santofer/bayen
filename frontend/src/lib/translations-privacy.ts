/**
 * Page /confidentialite — politique de confidentialité (site + app iOS).
 * Chaque section : titre (h) + paragraphes (p1, p2…). Toute modification des
 * traitements (nouveau prestataire, nouvelle donnée) doit être reportée ici.
 */
export const privacy = {
  'privacy.title':    { fr: 'Confidentialité', ary: 'الخصوصية' },
  'privacy.subtitle': { fr: 'Ce que Bayen sait de toi, et ce qu’il ne sait pas. Version courte : presque rien.', ary: 'شنو كيعرف باين عليك، وشنو ما كيعرفش. باختصار: تقريبا والو.' },
  'privacy.seoDesc':  { fr: 'Politique de confidentialité de Bayen : données collectées, photos, compte, suppression et droits (loi 09-08).', ary: 'سياسة الخصوصية ديال باين: المعطيات، التصاور، الحساب، المسح والحقوق (قانون 09-08).' },
  'privacy.updated':  { fr: 'Mise à jour le 8 décembre 2026.', ary: 'تحدّثات نهار 8 دجنبر 2026.' },

  'privacy.s1.h':  { fr: 'Qui est responsable', ary: 'شكون المسؤول' },
  'privacy.s1.p1': { fr: 'Bayen est édité par N0 (Casablanca, Maroc). Pour toute question sur tes données : contact@n0.ma.', ary: 'باين كيديرو N0 (الدار البيضاء، المغرب). أي سؤال على المعطيات ديالك: contact@n0.ma.' },

  'privacy.s2.h':  { fr: 'Sans compte', ary: 'بلا حساب' },
  'privacy.s2.p1': { fr: 'Tu peux scanner, chercher et comparer sans compte. On enregistre alors le code-barres scanné avec un identifiant de session aléatoire, sans nom, sans e-mail, sans position.', ary: 'تقدر تسكاني، تقلّب وتقارن بلا حساب. كنسجلو غير الكود بار اللي سكانيتي مع رقم ديال الجلسة عشوائي، بلا سمية، بلا إيميل، بلا بلاصة.' },
  'privacy.s2.p2': { fr: 'La mesure d’audience (Umami, hébergé par nos soins) ne dépose aucun cookie et ne suit personne d’un site à l’autre. Pas de publicité, pas de traceur tiers, aucune donnée vendue.', ary: 'الإحصائيات (Umami، مستضافة عندنا) ما كتحطش كوكيز وما كتبّع حتى واحد من سيت لسيت. لا إشهار، لا تتبع ديال الآخرين، وحتى معلومة ما كتباع.' },
  'privacy.s2.p3': { fr: 'Ton historique de scans, ton panier, ton thème et ta langue restent sur ton téléphone.', ary: 'التاريخ ديال السكانات، الپانيي، الثيم واللغة كيبقاو ف التيليفون ديالك.' },

  'privacy.s3.h':  { fr: 'Avec un compte', ary: 'بالحساب' },
  'privacy.s3.p1': { fr: 'Le compte sert à gagner des points et à garder ton journal repas. On conserve ton e-mail, ton prénom (facultatif), tes points, tes contributions et les repas que tu ajoutes au journal.', ary: 'الحساب كيخليك تربح النقط وتحفظ الجورنال ديال الماكلة. كنحفظو الإيميل، السمية (إلا بغيتي)، النقط، المساهمات ديالك والماكلات اللي زدتي ف الجورنال.' },

  'privacy.s4.h':  { fr: 'Photos et caméra', ary: 'التصاور والكاميرا' },
  'privacy.s4.p1': { fr: 'La caméra sert uniquement à lire un code-barres ou à prendre la photo que tu choisis d’envoyer. Rien n’est enregistré sans ton action.', ary: 'الكاميرا كتخدم غير باش تقرا الكود بار ولا تاخد التصويرة اللي بغيتي تصيفط. والو ما كيتسجل بلا ما تبرك.' },
  'privacy.s4.p2': { fr: 'Les photos d’emballage (produit, étiquette, ingrédients) servent à compléter la fiche publique du produit. Les photos de plat sont analysées pour estimer les calories ; elles ne sont gardées que si tu les ajoutes à ton journal ou si tu coches leur partage avec une correction.', ary: 'تصاور الباكية (المنتوج، الإتيكيت، المكونات) كيكمّلو البطاقة العمومية ديال المنتوج. تصاور الطبسيل كيتحللو باش نقدّرو الكالوري؛ ما كيتحفظوش حتى تزيدهم للجورنال ولا تختار تشاركهم مع تصحيح.' },
  'privacy.s4.p3': { fr: 'Ne photographie pas de personnes : une photo d’emballage peut devenir publique.', ary: 'ما تصوّرش الناس: تصويرة الباكية تقدر تولّي عمومية.' },

  'privacy.s5.h':  { fr: 'Profil santé', ary: 'الملف الصحي' },
  'privacy.s5.p1': { fr: 'Tes préférences (allergies, objectifs, régime) restent sur ton téléphone : elles ne sont jamais envoyées à nos serveurs.', ary: 'التفضيلات ديالك (الحساسية، الأهداف، الريجيم) كيبقاو ف التيليفون ديالك: عمرهم ما كيمشيو للسيرفورات ديالنا.' },

  'privacy.s6.h':  { fr: 'Prestataires', ary: 'الشركاء التقنيين' },
  'privacy.s6.p1': { fr: 'Cloudflare (hébergement du site et des images), Anthropic (lecture des étiquettes et estimation des repas par IA, sans conservation pour l’entraînement), Open Food Facts (base produits publique) et nBot (l’assistant Naânaa, qui ne reçoit que les messages que tu lui écris). Nos serveurs de données sont gérés par N0.', ary: 'Cloudflare (استضافة السيت والتصاور)، Anthropic (قراية الإتيكيت وتقدير الماكلة بالذكاء الاصطناعي، بلا ما يحفظها للتدريب)، Open Food Facts (قاعدة منتوجات عمومية) و nBot (المساعدة نعناعة، اللي كتوصلها غير الميساجات اللي كتبتي ليها). السيرفورات ديال المعطيات كيسيرها N0.' },

  'privacy.s7.h':  { fr: 'Supprimer tes données', ary: 'مسح المعطيات ديالك' },
  'privacy.s7.p1': { fr: 'Dans Compte → « Supprimer mon compte », tout est effacé tout de suite : e-mail, points, journal repas. Les fiches, photos d’emballage et prix que tu as partagés restent utiles à tous, mais ne sont plus liés à toi.', ary: 'ف الحساب ← «مسح الحساب ديالي»، كلشي كيتمسح ديك الساعة: الإيميل، النقط، الجورنال ديال الماكلة. البطاقات، تصاور الباكية والأثمنة اللي شاركتي كيبقاو نافعين للناس، ولكن ما بقاوش مربوطين بيك.' },
  'privacy.s7.p2': { fr: 'Conformément à la loi marocaine 09-08 (et au RGPD), tu peux aussi demander l’accès, la rectification ou la suppression de tes données à contact@n0.ma. Tu peux saisir la CNDP si tu estimes que tes droits ne sont pas respectés.', ary: 'حسب القانون المغربي 09-08 (و RGPD)، تقدر تطلب تشوف، تصحح ولا تمسح المعطيات ديالك ف contact@n0.ma. وإلا حسيتي الحقوق ديالك ما تحترماتش، تقدر تشكي للـ CNDP.' },
} as const

"""
Bayen OCR + IA Pipeline API
- /health        — health check (config IA incluse)
- /ocr           — OCR brut (Tesseract)
- /pipeline      — OCR étiquette → parsing nutritionnel via IA → JSON (produits)
- /meal-analyze  — Analyse photo de plat via vision IA → estimation calories/macros
- /og-card       — Carte Open Graph produit (JPEG 1200×630, aperçu de lien)

IA : serveur vLLM partagé (OpenAI-compatible), modèle multimodal Qwen3.5-9B,
ou API Claude (AI_PROVIDER=anthropic). Bascule par variables d'env, sans
toucher aux routes : AI_PROVIDER / AI_MODEL (+ AI_BASE_URL / AI_API_KEY pour
vLLM, ANTHROPIC_API_KEY pour Claude).
"""

from flask import Flask, Response, request, jsonify, g, has_request_context
import pytesseract
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageEnhance, ImageFont, UnidentifiedImageError, ImageOps, features
from functools import lru_cache
import base64
import io
import json
import os
import re
import difflib
import time
import requests
import threading

app = Flask(__name__)

# ─── Configuration IA (vLLM OpenAI-compatible) ─────────────────────────
# AI_BASE_URL inclut le /v1 ; on append /chat/completions et /models.
AI_BASE_URL = os.environ.get('AI_BASE_URL', 'http://192.168.1.123:8000/v1').rstrip('/')
AI_MODEL = os.environ.get('AI_MODEL', 'qwen3.5-9b')
AI_API_KEY = os.environ.get('AI_API_KEY', 'sk-local')
# openai = vLLM local (défaut) ; anthropic = API Claude (ANTHROPIC_API_KEY)
AI_PROVIDER = os.environ.get('AI_PROVIDER', 'openai').strip().lower()
AI_EFFORT = os.environ.get('AI_EFFORT', 'low')  # Claude : extraction JSON, pas de raisonnement long
# Journal d'usage (une ligne JSON par appel : route, jetons) pour chiffrer le coût
AI_USAGE_LOG = os.environ.get('AI_USAGE_LOG', '/app/data/ai-usage.jsonl')

# Plafond mensuel Claude (USD) : au-delà, les appels repartent vers le vLLM local
# Modèle vLLM de repli quand Claude est actif mais son plafond atteint
VLLM_MODEL = AI_MODEL if AI_PROVIDER == 'openai' else os.environ.get('VLLM_MODEL', 'qwen3.5-9b')
AI_BUDGET_USD = float(os.environ.get('AI_BUDGET_USD', '50'))
# Prix USD par million de jetons (entrée, sortie) ; modèle inconnu = tarif Opus, par prudence
CLAUDE_PRICES = {'claude-haiku-5-5': (0.10, 0.50), 'claude-sonnet-5-5': (2.0, 10.0), 'claude-opus-5-5': (4.0, 20.0)}
_spend_lock = threading.Lock()

_claude = None
if AI_PROVIDER == 'anthropic':
    import anthropic
    _claude = anthropic.Anthropic(max_retries=0)  # relances gérées par _ai_chat_retry

# Côté grand côté max pour les images envoyées au modèle vision.
# Le serveur cappe à ~768×768 → envoyer plus gros = gaspillage/latence.
AI_IMAGE_MAX_SIDE = int(os.environ.get('AI_IMAGE_MAX_SIDE', '768'))


def _mark_ai_unavailable():
    """Mémorise, pour la requête en cours, que l'IA était injoignable.

    Distingue une panne (réseau, 5xx, 429…) d'une réponse inexploitable :
    /pipeline le signale pour que les crons ne marquent pas le travail fait.
    """
    if has_request_context():
        g.ai_unavailable = True


def _log_usage(tokens_in, tokens_out, images, cache_read=0):
    """Une ligne par appel IA : de quoi chiffrer un passage sur Claude depuis le trafic réel."""
    try:
        os.makedirs(os.path.dirname(AI_USAGE_LOG), exist_ok=True)
        with open(AI_USAGE_LOG, 'a') as f:
            f.write(json.dumps({
                't': int(time.time()), 'route': request.path if has_request_context() else None,
                'provider': AI_PROVIDER, 'model': AI_MODEL, 'in': tokens_in, 'out': tokens_out,
                'cache_read': cache_read, 'images': images,
            }) + '\n')
    except OSError:
        pass


def _parse_json(content):
    """Déballe un éventuel fence markdown puis parse l'objet JSON."""
    content = content.strip()
    if '```json' in content:
        content = content.split('```json')[1].split('```')[0].strip()
    elif '```' in content:
        content = content.split('```')[1].split('```')[0].strip()
    if not content.startswith('{'):
        # Claude n'a pas de mode json_object : on prend le premier objet de la réponse
        start, end = content.find('{'), content.rfind('}')
        if start != -1 and end > start:
            content = content[start:end + 1]
    return json.loads(content)


def _to_claude(messages):
    """Messages OpenAI (system + image_url data-URL) → (system, messages) Claude."""
    system = '\n\n'.join(m['content'] for m in messages if m['role'] == 'system')
    system += '\n\nRéponds uniquement par un objet JSON valide, sans texte autour.'
    out = []
    for m in messages:
        if m['role'] == 'system':
            continue
        content = m['content']
        if isinstance(content, list):
            blocks = []
            for part in content:
                if part.get('type') == 'image_url':
                    head, data = part['image_url']['url'].split(',', 1)
                    media = head.split(';')[0].removeprefix('data:') or 'image/jpeg'
                    blocks.append({'type': 'image', 'source': {'type': 'base64', 'media_type': media, 'data': data}})
                else:
                    blocks.append({'type': 'text', 'text': part['text']})
            content = blocks
        out.append({'role': m['role'], 'content': content})
    return system, out


def _spend_file():
    return os.path.join(os.path.dirname(AI_USAGE_LOG), f"claude-spend-{time.strftime('%Y-%m')}.json")


def _month_spend():
    """Dépense Claude du mois en cours (USD), persistée à côté du journal d'usage."""
    try:
        with open(_spend_file()) as f:
            return json.load(f)['usd']
    except (OSError, ValueError, KeyError):
        return 0.0


def _add_spend(tokens_in, tokens_out, cache_read):
    p_in, p_out = CLAUDE_PRICES.get(AI_MODEL, CLAUDE_PRICES['claude-opus-5-5'])
    # lecture du cache facturée 10 % du prix d'entrée
    usd = (tokens_in * p_in + cache_read * p_in * 0.1 + tokens_out * p_out) / 1e6
    with _spend_lock:
        total = _month_spend() + usd
        try:
            os.makedirs(os.path.dirname(AI_USAGE_LOG), exist_ok=True)
            with open(_spend_file(), 'w') as f:
                json.dump({'usd': round(total, 6), 'model': AI_MODEL}, f)
        except OSError:
            pass


def _claude_chat(messages, max_tokens, timeout):
    system, msgs = _to_claude(messages)
    images = sum(1 for m in msgs if isinstance(m['content'], list) for b in m['content'] if b['type'] == 'image')
    try:
        resp = _claude.messages.create(
            model=AI_MODEL,
            # la réflexion compte dans max_tokens : marge au-delà de la sortie JSON attendue
            max_tokens=max_tokens + 4000,
            system=[{'type': 'text', 'text': system, 'cache_control': {'type': 'ephemeral'}}],
            messages=msgs,
            output_config={'effort': AI_EFFORT},
            timeout=timeout,
        )
    except anthropic.APIStatusError as e:
        app.logger.warning(f'Claude HTTP {e.status_code}: {str(e)[:300]}')
        if e.status_code in (400, 413, 422):
            raise _NoRetry()
        _mark_ai_unavailable()
        return None
    except anthropic.APIConnectionError as e:
        app.logger.warning(f'Claude error: {e}')
        _mark_ai_unavailable()
        return None
    u = resp.usage
    tokens_in = u.input_tokens + (u.cache_creation_input_tokens or 0)
    _log_usage(tokens_in, u.output_tokens, images, u.cache_read_input_tokens or 0)
    _add_spend(tokens_in, u.output_tokens, u.cache_read_input_tokens or 0)
    if resp.stop_reason == 'refusal':
        return None
    text = ''.join(b.text for b in resp.content if b.type == 'text')
    try:
        return _parse_json(text)
    except json.JSONDecodeError as e:
        app.logger.warning(f'Claude JSON: {e}')
        return None


class _NoRetry(Exception):
    """Échec propre à CETTE entrée (requête refusée, réponse coupée) : relancer ne sert à rien."""


def _ai_chat(messages, max_tokens=800, timeout=60, temperature=0.2, repetition_penalty=None):
    """Appel chat/completions vLLM (OpenAI-compatible).

    Force la sortie JSON stricte (response_format) et désactive le mode
    "thinking" (réponse directe). Retourne le dict JSON parsé, ou None.
    Avec AI_PROVIDER=anthropic, l'appel part vers Claude (température et
    repetition_penalty propres à vLLM ignorées).
    """
    if _claude and _month_spend() < AI_BUDGET_USD:
        return _claude_chat(messages, max_tokens, timeout)
    # (plafond atteint → vLLM local jusqu'au mois suivant)
    payload = {
        'model': VLLM_MODEL,
        'messages': messages,
        'response_format': {'type': 'json_object'},
        'chat_template_kwargs': {'enable_thinking': False},
        'temperature': temperature,
        'max_tokens': max_tokens,
    }
    if repetition_penalty:
        # Paramètre vLLM : casse les boucles (« poulet, oignons, … » répétés jusqu'à la coupure)
        payload['repetition_penalty'] = repetition_penalty
    try:
        resp = requests.post(
            f'{AI_BASE_URL}/chat/completions',
            json=payload,
            headers={
                'Content-Type': 'application/json',
                'Authorization': f'Bearer {AI_API_KEY}',
            },
            timeout=timeout,
        )
        if resp.status_code != 200:
            app.logger.warning(f'AI HTTP {resp.status_code}: {resp.text[:300]}')
            # 400/413/422 = requête refusée pour CETTE entrée (ex. contexte dépassé) ; le reste = panne
            if resp.status_code in (400, 413, 422):
                raise _NoRetry()
            _mark_ai_unavailable()
            return None
        data = resp.json()
        usage = data.get('usage') or {}
        _log_usage(usage.get('prompt_tokens'), usage.get('completion_tokens'),
                   sum(1 for m in messages if isinstance(m['content'], list) for p in m['content'] if p.get('type') == 'image_url'))
        if data['choices'][0].get('finish_reason') == 'length':
            # sortie coupée à max_tokens (ou contexte plein) : le même prompt sera coupé pareil
            app.logger.warning(f"AI finish_reason=length (max_tokens={max_tokens}, usage={usage})")
            raise _NoRetry()
        return _parse_json(data['choices'][0]['message']['content'])
    except requests.exceptions.RequestException as e:
        app.logger.warning(f'AI error: {e}')
        _mark_ai_unavailable()
        return None
    except (json.JSONDecodeError, KeyError, IndexError) as e:
        app.logger.warning(f'AI error: {e}')
        return None


def _ai_chat_retry(messages, retries=2, **kw):
    """_ai_chat avec relances bornées (retries + 1 tentatives) ; pas de relance sur 4xx ni sortie coupée."""
    for attempt in range(retries + 1):
        try:
            result = _ai_chat(messages, **kw)
        except _NoRetry:
            return None
        if result is not None:
            return result
        if attempt < retries:
            time.sleep(1.5)
    return None


def call_ai_text(system_prompt, user_prompt, retries=2, **kw):
    """Parsing texte (étiquette nutritionnelle OCR → JSON structuré)."""
    messages = [
        {'role': 'system', 'content': system_prompt},
        {'role': 'user', 'content': user_prompt},
    ]
    return _ai_chat_retry(messages, retries=retries, **kw)


def call_ai_vision(system_prompt, user_text, image_b64, timeout=60, max_tokens=700, retries=2, temperature=0.2, **kw):
    """Analyse vision : 1 image (data URL base64) + consigne texte."""
    messages = [
        {'role': 'system', 'content': system_prompt},
        {'role': 'user', 'content': [
            {'type': 'text', 'text': user_text},
            {'type': 'image_url', 'image_url': {
                'url': f'data:image/jpeg;base64,{image_b64}'
            }},
        ]},
    ]
    return _ai_chat_retry(messages, retries=retries, max_tokens=max_tokens, timeout=timeout, temperature=temperature, **kw)


def resize_for_ai(image, max_side=AI_IMAGE_MAX_SIDE):
    """Redimensionne ≤ max_side sur le grand côté + convertit en RGB."""
    if image.mode != 'RGB':
        image = image.convert('RGB')
    w, h = image.size
    if max(w, h) <= max_side:
        return image
    if w >= h:
        new = (max_side, int(h * max_side / w))
    else:
        new = (int(w * max_side / h), max_side)
    return image.resize(new, Image.LANCZOS)


# ─── Prompts ───────────────────────────────────────────────────────────

# Parsing nutritionnel (étiquette produit, via /pipeline)
NUTRITION_SYSTEM = (
    "Tu es un expert en nutrition et réglementation alimentaire marocaine et "
    "européenne. Tu analyses des données nutritionnelles extraites par OCR "
    "d'étiquettes de produits. Tu retournes UNIQUEMENT du JSON valide."
)

# Lecture VISION directe de l'étiquette (C8d) — remplace Tesseract en voie
# principale : bien plus fiable sur l'arabe photographié, ingrédients bilingues.
NUTRITION_VISION_SYSTEM = (
    "Tu es un expert en étiquetage alimentaire marocain (français + arabe). Tu LIS directement "
    "la photo d'une étiquette (tableau nutritionnel et/ou liste d'ingrédients) et tu retournes "
    "UNIQUEMENT du JSON valide. Ne JAMAIS inventer une valeur illisible : mets null."
)

NUTRITION_VISION_PROMPT = """Lis cette étiquette (texte français et/ou arabe) et retourne ce JSON exact :
{
  "product_name": null,
  "brand": null,
  "energy_kcal_100g": null,
  "fat_total_100g": null,
  "fat_saturated_100g": null,
  "carbs_total_100g": null,
  "sugars_100g": null,
  "fiber_100g": null,
  "proteins_100g": null,
  "salt_100g": null,
  "ingredients": [{"name_fr": "", "name_ar": "", "category": "autre", "is_allergen": false, "percent": null}],
  "traces_fr": [],
  "ingredients_text": "",
  "additives_found": ["E322"],
  "nova_group": null,
  "lisibilite": "bonne",
  "parsing_confidence": 0.0
}
Valeurs nutritionnelles pour 100 g uniquement. Ingrédients BILINGUES (traduis le sens manquant FR<->AR),
sans le poids net ni les mentions légales ; les mentions "peut contenir" vont dans traces_fr.
category parmi cereale|sucre|graisse|laitier|proteine|fruit_legume|sel|eau|arome|additif|autre.
is_allergen true pour gluten/blé, lait, œufs, arachide, fruits à coque, soja, poisson, crustacés, sésame, moutarde, céleri, lupin, sulfites.
ingredients_text : la liste française en une phrase. lisibilite : bonne|moyenne|faible."""

NUTRITION_PROMPT = """Voici le texte brut extrait par OCR d'un tableau nutritionnel marocain (peut contenir des erreurs OCR) :

{ocr_text}

Extrait les valeurs nutritionnelles pour 100g. Retourne ce JSON exact :
{{
  "product_name": "...",
  "brand": "...",
  "energy_kcal_100g": null,
  "fat_total_100g": null,
  "fat_saturated_100g": null,
  "carbs_total_100g": null,
  "sugars_100g": null,
  "fiber_100g": null,
  "proteins_100g": null,
  "salt_100g": null,
  "ingredients_text": "...",
  "additives_found": [],
  "nova_group": null,
  "parsing_confidence": 0.0
}}

Si une valeur est illisible ou absente, mets null. Ne jamais inventer de valeurs."""


# Analyse photo de plat (via /meal-analyze)
# ─── Référentiel des plats marocains (C21) ─────────────────────────────
# Sans lui, l'estimation d'un tajine ou d'une harira repose sur ce que le
# modèle sait des plats « en général » : les portions et modes de préparation
# marocains passaient à la trappe. Chargé depuis Directus (lecture publique),
# mis en cache 1 h. Une indisponibilité de Directus ne casse jamais l'analyse.

DIRECTUS_URL = os.environ.get('DIRECTUS_URL', 'http://bayen-directus:8055')
DISHES_TTL = int(os.environ.get('DISHES_TTL', '3600'))
_dishes_cache = {'at': 0.0, 'data': []}


def get_dishes():
    """Liste des plats de référence (cache TTL). Renvoie [] en cas d'échec."""
    now = time.time()
    if _dishes_cache['data'] and now - _dishes_cache['at'] < DISHES_TTL:
        return _dishes_cache['data']
    try:
        r = requests.get(
            DIRECTUS_URL + '/items/moroccan_dishes',
            params={
                'fields': 'id,name_fr,aliases,portion_typique_g,kcal_min,kcal_max,'
                          'proteines_g,glucides_g,lipides_g',
                'filter[status][_eq]': 'published',
                'limit': -1,
            },
            timeout=8,
        )
        r.raise_for_status()
        data = r.json().get('data') or []
        _dishes_cache['at'] = now
        _dishes_cache['data'] = data
        return data
    except Exception as e:  # noqa: BLE001
        app.logger.warning(f'referentiel plats indisponible: {e}')
        return _dishes_cache['data']


def _norm(text):
    """Minuscules, sans accents ni ponctuation — pour comparer des noms de plats."""
    import unicodedata
    t = unicodedata.normalize('NFD', str(text or '').lower())
    t = ''.join(c for c in t if unicodedata.category(c) != 'Mn')
    return ' '.join(''.join(c if c.isalnum() else ' ' for c in t).split())


def match_dish(plat, dishes):
    """Retrouve le plat de référence correspondant, ou None.

    On retient la correspondance la PLUS LONGUE : « tajine de poulet aux olives »
    doit gagner contre « tajine », sinon tous les tajines seraient calés sur la
    même fiche.
    """
    p = _norm(plat)
    if not p:
        return None
    best, best_len = None, 0
    for d in dishes:
        candidates = [d.get('name_fr') or '']
        aliases = d.get('aliases')
        if isinstance(aliases, list):
            candidates += [a for a in aliases if isinstance(a, str)]
        for cand in candidates:
            c = _norm(cand)
            if not c or len(c) <= best_len:
                continue
            # `c in p` : le nom de référence est contenu dans la réponse du
            # modèle (« un bon tajine de poulet aux olives » → la fiche).
            # `p in c` : seulement si les deux noms sont de longueur comparable,
            # sinon un « Tajine » isolé se calerait sur un tajine précis pris
            # au hasard.
            if c in p or (p in c and len(p) >= 0.6 * len(c)):
                best, best_len = d, len(c)
    return best


def apply_dish_reference(analysis, dish):
    """Recale l'estimation sur la fiche de référence, au prorata de la portion.

    L'IA a vu la photo : si son estimation recoupe la fourchette de référence,
    on la garde (elle connaît la taille réelle de l'assiette). On ne remplace
    que lorsqu'il n'y a AUCUN recouvrement — le cas où l'estimation est
    manifestement hors sol.
    """
    ref_portion = dish.get('portion_typique_g') or 0
    kcal_min, kcal_max = dish.get('kcal_min'), dish.get('kcal_max')
    if not ref_portion or kcal_min is None or kcal_max is None:
        return analysis, False

    portion = analysis.get('portion_estimee_g') or ref_portion
    ratio = portion / ref_portion
    ratio = max(0.4, min(ratio, 1.6))  # une portion reste une portion

    ref_lo, ref_hi = int(kcal_min * ratio), int(kcal_max * ratio)
    cal = analysis.get('calories_kcal') or {}
    lo, hi = cal.get('min'), cal.get('max')

    overlap = lo is not None and hi is not None and lo <= ref_hi and hi >= ref_lo
    if overlap:
        return analysis, False

    analysis['calories_kcal'] = {'min': ref_lo, 'max': ref_hi}
    macros = analysis.get('macros_g') or {}
    for key, field in (('proteines', 'proteines_g'), ('glucides', 'glucides_g'), ('lipides', 'lipides_g')):
        val = dish.get(field)
        if val is not None:
            macros[key] = int(float(val) * ratio)
    analysis['macros_g'] = macros
    return analysis, True


def meal_system_prompt():
    """MEAL_SYSTEM enrichi de la liste des plats marocains connus."""
    names = [d.get('name_fr') for d in get_dishes() if d.get('name_fr')]
    if not names:
        return MEAL_SYSTEM
    return MEAL_SYSTEM + (
        "\n\nPLATS DE RÉFÉRENCE (cuisine marocaine et plats courants au Maroc) — si le "
        "repas photographié correspond à l'un d'eux, emploie EXACTEMENT ce nom dans le "
        "champ \"plat\" ; s'il y a plusieurs plats, nomme le principal. Un plat absent "
        "de la liste se décrit simplement en français :\n"
        + ', '.join(names) + '.'
        # Paires confondues à l'étalonnage du 01/10/2026 (scripts/eval-meal-dataset.py)
        + "\n\nREPÈRES VISUELS pour les plats proches :\n"
        "- Chebakia = fleur/rosace de pâte frite brune, enrobée de miel et sésame ; "
        "Sfenj = beignet en anneau, doré, non sucré ou saupoudré de sucre.\n"
        "- Seffa medfouna = dôme de vermicelles fins (cheveux d'ange) décoré de "
        "cannelle et sucre glace en rayons ; Sellou = poudre/pâte brune compacte "
        "(farine grillée, amandes, sésame).\n"
        "- Baghrir = crêpe épaisse criblée de petits trous sur le dessus ; Msemen = "
        "galette carrée feuilletée, lisse et dorée.\n"
        "- Rfissa = msemen effiloché sous un bouillon jaune aux lentilles et "
        "poulet ; Mhancha = gâteau en spirale (serpent) d'amandes.\n"
        "- Tacos (french tacos) = galette de blé pliée et grillée en losange, "
        "farcie de frites, viande et sauce fromagère ; Sandwich kefta = pain "
        "(baguette ou khobz) avec boulettes ou viande hachée grillée.\n"
        "- Tanjia = viande confite servie dans/à côté de la jarre en terre ; une "
        "tanjia fermée est un plat si la jarre est sur une table de repas.\n"
        "- N'emploie un nom de la liste que si le plat correspond VRAIMENT ; sinon "
        "décris-le simplement (une pizza reste une pizza, une glace une glace)."
    )


MEAL_SYSTEM = (
    "Tu es un coach nutrition bienveillant. Tu analyses UNE photo de repas et tu "
    "retournes UNIQUEMENT du JSON valide respectant exactement ce schéma :\n"
    '{"plat":"", "ingredients":[], "portion_estimee_g":0, '
    '"calories_kcal":{"min":0,"max":0}, '
    '"macros_g":{"proteines":0,"glucides":0,"lipides":0}, '
    '"verdict":"sain|equilibre|a_limiter|occasionnel", '
    '"caracteristiques":[], "conseil":"", "alternatives":[], '
    '"confiance":"faible|moyenne|elevee", "remarques":""}\n\n'
    "RÈGLES IMPÉRATIVES :\n"
    "- ingredients : 3 à 8 ingrédients principaux VISIBLES, chacun UNE seule fois.\n"
    "- calories_kcal : TOUJOURS une fourchette (min/max), estimée pour TOUT ce "
    "qui est visible (plusieurs items = somme). macros_g = grammes pour la "
    "portion visible totale.\n"
    "- verdict : juge l'ensemble du repas de façon HOLISTIQUE et honnête.\n"
    "  • \"sain\" = repas à base de légumes/légumineuses/protéines maigres, peu "
    "transformé, peu gras/sucré.\n"
    "  • \"equilibre\" = repas correct et raisonnable.\n"
    "  • \"a_limiter\" = gras, sucré, salé ou calorique, à modérer.\n"
    "  • \"occasionnel\" = fast-food, friture, très gras/calorique/sucré, à "
    "réserver aux occasions (ex : burger + frites + soda = occasionnel).\n"
    "- caracteristiques : 2 à 4 tags COURTS et factuels parmi ce style : "
    "\"calorique\", \"gras\", \"frit\", \"sucré\", \"salé\", \"ultra-transformé\", "
    "\"riche en protéines\", \"riche en fibres\", \"riche en légumes\", \"léger\".\n"
    "- conseil : UNE phrase pratique et bienveillante, PERTINENTE par rapport au "
    "repas RÉELLEMENT montré (ne propose pas de retirer un aliment absent). Si le "
    "repas est déjà sain, valorise-le simplement. PAS de conseil médical/clinique, "
    "pas de mention de maladie.\n"
    "- alternatives : 2 à 3 alternatives concrètes plus saines au repas montré "
    "(courtes, ex : \"Burger maison pain complet + légumes grillés\").\n"
    "- confiance : \"elevee\" si plat clair, \"moyenne\" si partiel, \"faible\" "
    "si flou/ambigu. N'invente pas de chiffres précis.\n"
    "- remarques : note descriptive factuelle (1 phrase max).\n"
    "- Décris uniquement ce qui est réellement visible.\n"
    "- Si l'image n'est PAS un repas (objet, personne, paysage, produit emballé), "
    'retourne exactement {"plat":null,"remarques":"image non reconnue comme un plat"}.'
)


# Estimation nutritionnelle d'un aliment générique (via /estimate-nutrition)
# L'IA ESTIME des valeurs de référence ; le SCORE reste calculé par l'algo
# déterministe côté app (règle CLAUDE.md : l'IA ne calcule jamais le score).
ESTIMATE_SYSTEM = (
    "Tu es un expert en composition nutritionnelle des aliments (tables CIQUAL / "
    "USDA). À partir du NOM d'un produit, tu estimes ses valeurs nutritionnelles "
    "de référence pour 100 g. Tu retournes UNIQUEMENT du JSON valide :\n"
    '{"estimable":true, "aliment":"", '
    '"nutrition_100g":{"energy_kcal":0,"fat_total":0,"fat_saturated":0,'
    '"carbs_total":0,"sugars":0,"fiber":0,"proteins":0,"salt":0}, '
    '"nova_group":1, "confiance":"faible|moyenne|elevee"}\n\n'
    "RÈGLES IMPÉRATIVES :\n"
    "- Estime par ARCHÉTYPE. Deux cas :\n"
    "  1. Aliment générique / de base (semoule, farine, riz, pâtes, couscous, "
    "légumineuses, huiles, sucre, sel, épices, fruits et légumes bruts, lait "
    "nature, œufs, miel, thé, café…) → valeurs de référence CIQUAL/USDA, "
    "confiance elevee.\n"
    "  2. Produit transformé ou de MARQUE dont le TYPE est clairement "
    "identifiable (crème dessert au chocolat, café soluble ou instantané, "
    "cappuccino en poudre 3-en-1, confiture de fraise, yaourt aromatisé, soda "
    "cola, chips nature, chocolat au lait, biscuits fourrés, fromage fondu, "
    "graines de tournesol salées, crème glacée vanille…) → valeurs "
    "TYPIQUES de cet archétype, confiance moyenne (ou faible si la famille "
    "varie beaucoup). La marque n'est JAMAIS une raison de refus quand le type "
    "de produit est clair.\n"
    "- estimable=false UNIQUEMENT si : nom vague ou inidentifiable (code, mot "
    "inconnu, « produit sans nom »), plat composite très variable (plat "
    "préparé complet, pâtisserie artisanale), ou pas un aliment.\n"
    "- Valeurs pour 100 g du produit TEL QUE VENDU (poudre, granulés, concentré, sirop), "
    "JAMAIS une fois préparé ou dilué : café soluble ≈ 240 kcal, cacao en poudre ≈ 380 kcal, "
    "lait en poudre ≈ 500 kcal, bouillon cube ≈ 250 kcal. Réalistes et cohérentes entre elles.\n"
    "- nova_group, en distinguant PRÉCISÉMENT le brut du raffiné :\n"
    "  • 1 = brut / minimalement transformé ET COMPLET : fruits et légumes frais, "
    "légumineuses, œufs, lait nature, céréales COMPLÈTES (blé complet, riz complet), "
    "champignons, herbes, épices, thé/café en feuilles.\n"
    "  • 2 = ingrédient culinaire : huiles, beurre, sucre, sel, miel.\n"
    "  • 3 = RAFFINÉ ou transformé : farine blanche, semoule/couscous blancs, riz "
    "blanc, pâtes blanches, pain, fromages, conserves.\n"
    "  • 4 = ultra-transformé.\n"
    "  Règle stricte : un féculent RAFFINÉ / BLANC (semoule fine, farine blanche, "
    "riz blanc, pâtes blanches) est TOUJOURS au moins NOVA 3, jamais 1 ni 2. "
    "N'attribue 1 qu'aux aliments réellement bruts/complets.\n"
    "- confiance : \"elevee\" pour un aliment de base très standard, sinon "
    "\"moyenne\"/\"faible\".\n"
    "- Un produit de marque au type identifiable s'estime toujours (confiance "
    "moyenne ou faible) ; refuse seulement si tu ne comprends pas de quel type "
    "d'aliment il s'agit. N'invente pas de précision : reste sur l'archétype. "
    "Pas d'avis médical."
)


CATEGORIZE_SYSTEM = (
    "Tu es un assistant qui classe des produits alimentaires vendus au Maroc "
    "dans des catégories. On te fournit une LISTE DE CATÉGORIES (id: nom) et une "
    "LISTE DE PRODUITS (index: nom [marque]). Pour CHAQUE produit, choisis l'id "
    "de la catégorie la plus adaptée. Tu retournes UNIQUEMENT du JSON valide :\n"
    '{"resultats":[{"index":0,"category_id":3}]}\n\n'
    "RÈGLES :\n"
    "- Utilise EXCLUSIVEMENT les id fournis dans la liste des catégories.\n"
    "- Si le produit n'est PAS un aliment ou une boisson (médicament, cosmétique, "
    "produit ménager, objet…) OU si la catégorie est indéterminable → "
    "category_id = null.\n"
    "- Ne devine JAMAIS : classe seulement si tu SAIS ce qu'est le produit, par son nom "
    "(« Yaourt fraise ») ou parce que c'est un produit connu (« Caprice des Dieux » = fromage). "
    "Un mot vague ou ambigu dont tu ignores la nature (« Cigogne », « tone », « fruit ») → null.\n"
    "- Si AUCUNE catégorie ne correspond vraiment (pâtes, confiserie, complément protéiné, "
    "édulcorant…) → null, ne prends pas la plus proche. Fromages et glaces = produits laitiers.\n"
    "- EXACTEMENT un résultat par produit, avec son index d'origine.\n"
    "- Aucun texte hors du JSON."
)


NONFOOD_SYSTEM = (
    "Tu détermines si des produits sont des ALIMENTS ou BOISSONS destinés à être "
    "mangés ou bus. Pour CHAQUE produit (index + nom [marque]), réponds is_food "
    "(true/false) et type. Tu retournes UNIQUEMENT du JSON valide :\n"
    '{"resultats":[{"index":0,"is_food":true,"type":"aliment"}]}\n\n'
    "type ∈ aliment | boisson | complement | medicament | cosmetique | autre\n"
    "RÈGLES :\n"
    "- is_food=true pour tout ce qui se mange ou se boit : y compris fruits secs, "
    "noix, graines, miel, chocolat, café, thé, épices, huiles, eau, lait, sodas, "
    "ET AUSSI les chewing-gums, bonbons, confiseries (Trident, Mentos, Clorets, "
    "Chiclets… = aliment).\n"
    "- is_food=false UNIQUEMENT pour : médicaments, compléments alimentaires en "
    "gélules/comprimés/poudre (créatine, collagène, vitamines, protéines en poudre, "
    "magnésium…), cosmétiques, produits d'hygiène/ménagers, objets, accessoires.\n"
    "- DANS LE DOUTE, ou si le nom est un simple mot/marque sans indice CLAIR de "
    "non-aliment (ex : TITAN, Or Blanc, Perly…) → is_food=true. On ne retire "
    "JAMAIS un vrai aliment par erreur ; mieux vaut garder un doute que supprimer.\n"
    "- EXACTEMENT un résultat par produit, avec son index."
)


@app.route('/detect-nonfood-batch', methods=['POST'])
def detect_nonfood_batch():
    """Détecte les non-aliments d'un lot (Qwen). Conservateur (doute → aliment).

    Input  : JSON {items:[{index,name,brand}]}
    Output : {resultats:[{index, is_food, type}]}
    """
    data = request.get_json(silent=True) or {}
    items = data.get('items') or []
    if not items:
        return jsonify({'error': 'items requis', 'resultats': []}), 400

    prod_lines = []
    for it in items[:40]:
        idx = it.get('index')
        name = str(it.get('name', '')).strip()[:80]
        brand = str(it.get('brand', '')).strip()[:40]
        prod_lines.append(f"{idx}: {name}" + (f" [{brand}]" if brand else ""))
    user = "PRODUITS:\n" + '\n'.join(prod_lines)
    start = time.time()

    try:
        parsed = call_ai_text(NONFOOD_SYSTEM, user, max_tokens=1000)
        dur = int((time.time() - start) * 1000)
        if parsed is None:
            return jsonify({'error': 'IA indisponible', 'resultats': [], 'duration_ms': dur}), 502

        valid_types = {'aliment', 'boisson', 'complement', 'medicament', 'cosmetique', 'autre'}
        out = []
        for r in (parsed.get('resultats') or []):
            try:
                idx = int(r.get('index'))
            except (TypeError, ValueError):
                continue
            is_food = bool(r.get('is_food', True))
            typ = str(r.get('type', 'aliment')).lower().strip()
            if typ not in valid_types:
                typ = 'aliment' if is_food else 'autre'
            out.append({'index': idx, 'is_food': is_food, 'type': typ})

        return jsonify({'resultats': out, 'duration_ms': dur, 'model': AI_MODEL})
    except Exception as e:
        app.logger.error(f'detect-nonfood-batch error: {e}')
        return jsonify({'error': str(e), 'resultats': []}), 500


@app.route('/categorize-batch', methods=['POST'])
def categorize_batch():
    """Classe un lot de produits dans des catégories (Qwen, 1 appel pour N).

    Input  : JSON {items:[{index,name,brand}], categories:[{id,name}]}
    Output : {resultats:[{index, category_id}]}  (category_id null si non-aliment)
    """
    data = request.get_json(silent=True) or {}
    items = data.get('items') or []
    categories = data.get('categories') or []
    if not items or not categories:
        return jsonify({'error': 'items et categories requis', 'resultats': []}), 400

    valid_ids = {int(c['id']) for c in categories if str(c.get('id', '')).strip().isdigit()}
    cat_lines = '\n'.join(f"{int(c['id'])}: {c['name']}" for c in categories if str(c.get('id', '')).strip().isdigit())
    prod_lines = []
    for it in items[:40]:
        idx = it.get('index')
        name = str(it.get('name', '')).strip()[:80]
        brand = str(it.get('brand', '')).strip()[:40]
        prod_lines.append(f"{idx}: {name}" + (f" [{brand}]" if brand else ""))

    user = f"CATÉGORIES:\n{cat_lines}\n\nPRODUITS:\n" + '\n'.join(prod_lines)
    start = time.time()

    try:
        parsed = call_ai_text(CATEGORIZE_SYSTEM, user, max_tokens=1200)
        dur = int((time.time() - start) * 1000)
        if parsed is None:
            return jsonify({'error': "IA indisponible", 'resultats': [], 'duration_ms': dur}), 502

        out = []
        for r in (parsed.get('resultats') or []):
            try:
                idx = int(r.get('index'))
            except (TypeError, ValueError):
                continue
            cid = r.get('category_id')
            cid = int(cid) if (cid is not None and str(cid).strip().lstrip('-').isdigit() and int(cid) in valid_ids) else None
            out.append({'index': idx, 'category_id': cid})

        return jsonify({'resultats': out, 'duration_ms': dur, 'model': AI_MODEL})
    except Exception as e:
        app.logger.error(f'categorize-batch error: {e}')
        return jsonify({'error': str(e), 'resultats': []}), 500


# ─── Traduction + nettoyage bilingue des ingrédients (C8a) ─────────────
TRANSLATE_SYSTEM = (
    "Tu es un expert en étiquetage alimentaire marocain, parfaitement bilingue arabe/français. "
    "On te donne les ingrédients de produits alimentaires : parfois une liste propre, parfois un "
    "texte OCR brut qui MÉLANGE plusieurs langues (FR/EN/AR/PT/NL/ES…) répétant la même liste, "
    "avec du bruit (codes-barres, valeurs nutritionnelles collées). Pour CHAQUE produit tu "
    "retournes UNE SEULE liste d'ingrédients NETTOYÉE, DÉDUPLIQUÉE (chaque ingrédient une seule "
    "fois, même s'il apparaît dans plusieurs langues) et BILINGUE, dans l'ordre de l'étiquette.\n"
    "Règles STRICTES :\n"
    "- name_fr : nom français (traduis si la source est en arabe). name_ar : nom arabe (traduis si la source est en français).\n"
    "- SUPPRIME tout ce qui n'est PAS un ingrédient : poids net, contenance, mentions légales, adresses, "
    "codes, 'valeur nutritionnelle', instructions de conservation…\n"
    "- Les mentions 'peut contenir (des traces de) X' vont dans traces_fr (noms français), PAS dans ingredients.\n"
    "- percent : conserve la valeur fournie telle quelle (nombre) ou null. N'invente JAMAIS de pourcentage.\n"
    "- category parmi : cereale, sucre, graisse, laitier, proteine, fruit_legume, sel, eau, arome, additif, autre.\n"
    "- is_allergen true pour : gluten/blé, lait, œufs, arachide, fruits à coque, soja, poisson, crustacés, "
    "sésame, moutarde, céleri, lupin, sulfites.\n"
    "- Additifs E-xxx : name_fr au format 'E322 (lécithines)' si le nom est connu, category='additif'.\n"
    "Retourne UNIQUEMENT du JSON valide : "
    '{"results":[{"id":"…","ingredients":[{"name_fr":"","name_ar":"","category":"autre",'
    '"is_allergen":false,"percent":null}],"traces_fr":[]}]}'
)


@app.route('/translate-ingredients-batch', methods=['POST'])
def translate_ingredients_batch():
    """Traduction + nettoyage bilingue FR/AR des ingrédients (lots de 1 à 5 produits)."""
    data = request.get_json(silent=True) or {}
    products = data.get('products', [])
    if not products or len(products) > 5:
        return jsonify({'error': '1 à 5 produits par lot'}), 400

    lines = []
    for p in products:
        ings = p.get('ingredients') or []
        if ings:
            parts = []
            for i in ings:
                nm = (i.get('name_fr') or i.get('name') or '').strip()
                if not nm:
                    continue
                pc = i.get('percent')
                parts.append(nm + (f' ({pc}%)' if pc is not None else ''))
            src = ' | '.join(parts)[:1500]  # comme ingredients_text : borne la taille du prompt
        else:
            src = (p.get('ingredients_text') or '').strip()[:800]
        lines.append(f"- id={p.get('id')} :: {src}")

    prompt = 'Produits à traiter :\n' + '\n'.join(lines)
    parsed = call_ai_text(TRANSLATE_SYSTEM, prompt, max_tokens=2600, timeout=150)
    if parsed is None or 'results' not in parsed:
        return jsonify({'error': 'IA indisponible'}), 502
    return jsonify(parsed)


# ─── Traduction 1:1 du référentiel ingredients (C8a) ───────────────────
TERMS_SYSTEM = (
    "Tu es un expert en étiquetage alimentaire marocain, parfaitement bilingue arabe/français. "
    "On te donne une liste de noms d'ingrédients alimentaires (arabe, français, ou mélangés, parfois mal OCRisés). "
    "Pour CHAQUE entrée tu retournes EXACTEMENT un résultat avec le MÊME id — jamais de fusion ni d'omission.\n"
    "Règles :\n"
    "- name_fr : nom français propre et court (traduis depuis l'arabe si besoin, corrige l'OCR).\n"
    "- name_ar : nom arabe standard (traduis depuis le français si besoin).\n"
    "- category parmi : cereale, sucre, graisse, laitier, proteine, fruit_legume, sel, eau, arome, additif, autre.\n"
    "- is_allergen true pour : gluten/blé, lait, œufs, arachide, fruits à coque, soja, poisson, crustacés, "
    "sésame, moutarde, céleri, lupin, sulfites.\n"
    "- is_food false si l'entrée n'est PAS un ingrédient (poids net, contenance, mention légale, phrase "
    "'peut contenir…', valeur nutritionnelle) — traduis quand même name_fr au mieux.\n"
    "Retourne UNIQUEMENT du JSON valide : "
    '{"results":[{"id":0,"name_fr":"","name_ar":"","category":"autre","is_allergen":false,"is_food":true}]}'
)


@app.route('/translate-terms-batch', methods=['POST'])
def translate_terms_batch():
    """Traduction bilingue 1:1 de termes d'ingrédients (référentiel, lots ≤ 20)."""
    data = request.get_json(silent=True) or {}
    terms = data.get('terms', [])
    if not terms or len(terms) > 20:
        return jsonify({'error': '1 à 20 termes par lot'}), 400

    lines = [f"- id={t.get('id')} :: {(t.get('name') or '').strip()[:160]}" for t in terms]
    prompt = 'Termes à traiter (un résultat par id, sans exception) :\n' + '\n'.join(lines)
    parsed = call_ai_text(TERMS_SYSTEM, prompt, max_tokens=2400, timeout=150)
    if parsed is None or 'results' not in parsed:
        return jsonify({'error': 'IA indisponible'}), 502
    return jsonify(parsed)


COMPARE_SYSTEM = (
    "Tu compares DEUX produits alimentaires pour aider un consommateur marocain "
    "à choisir. On te donne leurs données (A et B) et le GAGNANT déjà déterminé "
    "par le score Bayen. Tu retournes UNIQUEMENT du JSON :\n"
    '{"raison":"", "conseil":""}\n\n'
    "RÈGLES :\n"
    "- raison : 1 à 2 phrases concrètes qui expliquent POURQUOI le gagnant est un "
    "meilleur choix, en citant les vraies différences (sucre, sel, additifs, "
    "transformation NOVA, graisses…). Ne contredis JAMAIS le gagnant fourni.\n"
    "- conseil : 1 phrase pratique et bienveillante (ex. quand l'un peut convenir "
    "quand même). PAS de conseil médical, aucune mention de maladie.\n"
    "- Si égalité, explique qu'ils se valent et sur quoi départager.\n"
    "- Désigne TOUJOURS les produits par leur NOM (fourni), JAMAIS par "
    "\"produit A\" / \"produit B\".\n"
    "- Français simple et bienveillant. N'invente aucun chiffre non fourni."
)


def _prod_line(p):
    parts = [f"score {p.get('score', '?')}/100"]
    if p.get('nutriscore'):
        parts.append(f"Nutri-Score {p['nutriscore']}")
    if p.get('nova') is not None:
        parts.append(f"NOVA {p['nova']}")
    for label, key in (('sucre', 'sugars'), ('sel', 'salt'),
                       ('graisses saturees', 'fat_saturated')):
        if p.get(key) is not None:
            parts.append(f"{label} {p[key]}g")
    n_add = p.get('additives_count')
    if n_add is not None:
        parts.append(f"{n_add} additif(s)")
    return ", ".join(parts)


@app.route('/compare-verdict', methods=['POST'])
def compare_verdict():
    """Verdict IA entre 2 produits. Le gagnant est fourni (déterministe), Qwen
    rédige seulement raison + conseil.

    Input : JSON {a:{name,score,...}, b:{...}, gagnant:"A|B|egalite"}
    Output: {raison, conseil}
    """
    data = request.get_json(silent=True) or {}
    a = data.get('a') or {}
    b = data.get('b') or {}
    gagnant = str(data.get('gagnant', 'egalite')).upper()
    if gagnant not in ('A', 'B', 'EGALITE'):
        gagnant = 'EGALITE'
    if not a.get('name') or not b.get('name'):
        return jsonify({'error': 'a.name et b.name requis'}), 400

    win_txt = {'A': f"Gagnant : A ({a.get('name')})",
               'B': f"Gagnant : B ({b.get('name')})",
               'EGALITE': "Résultat : égalité"}[gagnant]
    user = (f"PRODUIT A — {a.get('name')} : {_prod_line(a)}\n"
            f"PRODUIT B — {b.get('name')} : {_prod_line(b)}\n\n{win_txt}\n\n"
            "Explique le choix.")
    start = time.time()

    try:
        parsed = call_ai_text(COMPARE_SYSTEM, user, max_tokens=350)
        dur = int((time.time() - start) * 1000)
        if parsed is None:
            return jsonify({'error': 'IA indisponible', 'duration_ms': dur}), 502
        return jsonify({
            'raison': str(parsed.get('raison', ''))[:400],
            'conseil': str(parsed.get('conseil', ''))[:300],
            'duration_ms': dur,
            'model': AI_MODEL,
        })
    except Exception as e:
        app.logger.error(f'compare-verdict error: {e}')
        return jsonify({'error': str(e)}), 500


COACH_SYSTEM = (
    "Tu es un coach nutrition bienveillant et encourageant. On te donne le RÉSUMÉ "
    "des repas de la semaine d'une personne (analyses photo). Tu écris un bilan "
    "court et motivant. Tu retournes UNIQUEMENT du JSON :\n"
    '{"bilan":"", "conseils":[""]}\n\n'
    "RÈGLES :\n"
    "- bilan : 2 à 3 phrases qui résument la semaine de façon POSITIVE et honnête "
    "(ce qui est bien + ce qui peut s'améliorer), en te basant sur les verdicts et "
    "caractéristiques fournis (ex : beaucoup de repas 'occasionnel'/gras, ou au "
    "contraire équilibrés).\n"
    "- conseils : 2 à 3 conseils CONCRETS, pratiques et bienveillants pour la "
    "semaine suivante, adaptés à ce qui a été mangé (ex : 'ajoute une portion de "
    "légumes à tes dîners').\n"
    "- Ton chaleureux, encourageant, tutoiement. Adapté au Maroc.\n"
    "- INTERDIT : diagnostic, maladie, régime médical, chiffres de poids, "
    "vocabulaire clinique. Reste dans le conseil alimentaire général.\n"
    "- Si peu de données, reste général et invite à analyser plus de repas."
)


@app.route('/weekly-coach', methods=['POST'])
def weekly_coach():
    """Bilan hebdo bienveillant à partir du résumé des repas (Qwen).

    Input : JSON {resume:"...", nb_repas:N}
    Output: {bilan, conseils:[...]}
    """
    data = request.get_json(silent=True) or {}
    resume = str(data.get('resume', '')).strip()
    nb = data.get('nb_repas', 0)
    if not resume:
        return jsonify({'error': 'resume requis'}), 400

    user = f"Repas de la semaine ({nb} repas analysés) :\n{resume}\n\nÉcris le bilan."
    start = time.time()
    try:
        parsed = call_ai_text(COACH_SYSTEM, user, max_tokens=500)
        dur = int((time.time() - start) * 1000)
        if parsed is None:
            return jsonify({'error': 'IA indisponible', 'duration_ms': dur}), 502
        conseils = parsed.get('conseils') or []
        if isinstance(conseils, list):
            conseils = [str(c)[:200] for c in conseils if isinstance(c, (str, int, float))][:4]
        else:
            conseils = []
        return jsonify({
            'bilan': str(parsed.get('bilan', ''))[:600],
            'conseils': conseils,
            'duration_ms': dur,
            'model': AI_MODEL,
        })
    except Exception as e:
        app.logger.error(f'weekly-coach error: {e}')
        return jsonify({'error': str(e)}), 500


@app.route('/estimate-nutrition', methods=['POST'])
def estimate_nutrition():
    """Estime la nutrition/100g d'un aliment GÉNÉRIQUE depuis son nom (Qwen).

    Input  : JSON {name, brand?, category?}
    Output : {estimable, aliment, nutrition_100g, nova_group, confiance}
             estimable=false si produit de marque / non identifiable.
             Le score Bayen est calculé ensuite par l'algo déterministe.
    """
    data = request.get_json(silent=True) or {}
    name = str(data.get('name', '')).strip()
    if not name:
        return jsonify({'estimable': False, 'error': 'name requis'}), 400

    brand = str(data.get('brand', '') or '').strip()
    category = str(data.get('category', '') or '').strip()
    ingredients = str(data.get('ingredients', '') or '').strip()[:600]
    start = time.time()

    user = f"Produit : {name}"
    if brand:
        user += f"\nMarque : {brand}"
    if category:
        user += f"\nCatégorie : {category}"
    if ingredients:
        # La liste d'ingrédients lève l'ambiguïté d'un nom commercial (« VIP Classique »)
        user += f"\nIngrédients (étiquette) : {ingredients}"
    user += "\n\nEstime les valeurs nutritionnelles de référence pour 100 g de cet aliment."

    try:
        # Température 0 : une même fiche doit recevoir la même estimation (pas de pile ou face)
        parsed = call_ai_text(ESTIMATE_SYSTEM, user, max_tokens=400, temperature=0)
        dur = int((time.time() - start) * 1000)

        if parsed is None:
            return jsonify({'estimable': False, 'message': "L'IA n'a pas pu estimer.", 'duration_ms': dur}), 502

        if not parsed.get('estimable'):
            return jsonify({'estimable': False, 'duration_ms': dur})

        n = parsed.get('nutrition_100g') or {}
        nutrition = {
            'energy_kcal': _num(n.get('energy_kcal'), 0, 1000),
            'fat_total': _num(n.get('fat_total'), 0, 100),
            'fat_saturated': _num(n.get('fat_saturated'), 0, 100),
            'carbs_total': _num(n.get('carbs_total'), 0, 100),
            'sugars': _num(n.get('sugars'), 0, 100),
            'fiber': _num(n.get('fiber'), 0, 100),
            'proteins': _num(n.get('proteins'), 0, 100),
            'salt': _num(n.get('salt'), 0, 100),
        }
        # Garde-fou : sans énergie, l'estimation n'est pas exploitable
        if nutrition['energy_kcal'] is None:
            return jsonify({'estimable': False, 'duration_ms': dur})

        confiance = str(parsed.get('confiance', 'moyenne')).lower()
        if confiance not in ('faible', 'moyenne', 'elevee'):
            confiance = 'moyenne'

        return jsonify({
            'estimable': True,
            'aliment': str(parsed.get('aliment') or name)[:120],
            'nutrition_100g': nutrition,
            'nova_group': _int(parsed.get('nova_group'), 1, 4),
            'confiance': confiance,
            'duration_ms': dur,
            'model': AI_MODEL,
        })
    except Exception as e:
        app.logger.error(f'estimate-nutrition error: {e}')
        return jsonify({'estimable': False, 'error': str(e), 'duration_ms': int((time.time() - start) * 1000)}), 500


@app.route('/health', methods=['GET'])
def health():
    return jsonify({
        'status': 'ok',
        'tesseract_version': str(pytesseract.get_tesseract_version()),
        'ai_provider': AI_PROVIDER,
        'ai_base_url': AI_BASE_URL,
        'ai_model': AI_MODEL,
        'claude_month_usd': round(_month_spend(), 2) if _claude else None,
        'claude_budget_usd': AI_BUDGET_USD if _claude else None,
    })


def preprocess_image(image):
    """Prétraitement image pour améliorer l'OCR Tesseract."""
    image = image.convert('L')
    image = ImageEnhance.Contrast(image).enhance(2.0)
    image = image.filter(ImageFilter.SHARPEN)
    return image


@app.route('/ocr', methods=['POST'])
def ocr():
    """OCR brut — retourne le texte extrait."""
    if 'image' not in request.files:
        return jsonify({'error': 'No image provided'}), 400

    file = request.files['image']
    lang = request.form.get('lang', 'fra+ara')
    preprocess = request.form.get('preprocess', 'true').lower() == 'true'

    try:
        image = Image.open(io.BytesIO(file.read()))
        if preprocess:
            image = preprocess_image(image)

        data = pytesseract.image_to_data(image, lang=lang, output_type=pytesseract.Output.DICT)
        confidences = [c for c in data['conf'] if c > 0]
        avg_confidence = sum(confidences) / len(confidences) if confidences else 0
        text = pytesseract.image_to_string(image, lang=lang)

        return jsonify({
            'text': text.strip(),
            'confidence': round(avg_confidence, 1),
            'lang': lang,
            'word_count': len([w for w in text.split() if len(w) > 1]),
        })
    except Exception as e:
        return jsonify({'error': str(e)}), 500


@app.route('/pipeline', methods=['POST'])
def pipeline():
    """OCR étiquette → parsing nutritionnel IA → JSON structuré (produits)."""
    if 'image_nutrition' not in request.files:
        return jsonify({'error': 'image_nutrition requise', 'job_status': 'error'}), 400

    barcode = request.form.get('barcode', '')
    start_time = time.time()

    try:
        file = request.files['image_nutrition']
        raw = file.read()
        image = Image.open(io.BytesIO(raw))

        # ── Voie principale : lecture VISION Qwen (fiable en arabe, bilingue) ──
        vis = resize_for_ai(image)
        buf = io.BytesIO()
        vis.save(buf, format='JPEG', quality=88)
        image_b64 = base64.b64encode(buf.getvalue()).decode()

        engine = 'vision'
        parsed = call_ai_vision(
            NUTRITION_VISION_SYSTEM, NUTRITION_VISION_PROMPT, image_b64,
            timeout=120, max_tokens=2200,
        )
        vision_duration = int((time.time() - start_time) * 1000)
        ocr_text = ''
        ocr_confidence = None
        ocr_duration = 0

        # ── Fallback : Tesseract → parsing texte (ancienne voie) ──
        if parsed is None:
            engine = 'tesseract_fallback'
            t0 = time.time()
            processed = preprocess_image(image)
            ocr_data = pytesseract.image_to_data(processed, lang='fra+ara', output_type=pytesseract.Output.DICT)
            confidences = [c for c in ocr_data['conf'] if c > 0]
            ocr_confidence = sum(confidences) / len(confidences) if confidences else 0
            ocr_text = pytesseract.image_to_string(processed, lang='fra+ara').strip()
            ocr_duration = int((time.time() - t0) * 1000)

            if ocr_confidence < 50:
                return jsonify({
                    'job_status': 'low_confidence',
                    'engine': engine,
                    # Vision en panne ≠ photo illisible : l'appelant doit retenter
                    'ai_unavailable': bool(g.get('ai_unavailable')),
                    'ocr_confidence': round(ocr_confidence, 1),
                    'ocr_text': ocr_text,
                    'message': 'Photo trop floue ou illisible. Essayez avec une meilleure photo.',
                    'duration_ms': int((time.time() - start_time) * 1000),
                })

            prompt = NUTRITION_PROMPT.format(ocr_text=ocr_text)
            parsed = call_ai_text(NUTRITION_SYSTEM, prompt)

        if parsed is None:
            return jsonify({
                'job_status': 'manual_required',
                'engine': engine,
                'ai_unavailable': bool(g.get('ai_unavailable')),
                'ocr_confidence': round(ocr_confidence, 1) if ocr_confidence is not None else None,
                'ocr_text': ocr_text,
                'message': "L'IA n'a pas pu analyser l'étiquette. Saisissez les données manuellement.",
                'duration_ms': int((time.time() - start_time) * 1000),
            })

        # Étiquette illisible selon la vision → même statut que le seuil Tesseract
        if engine == 'vision' and parsed.get('lisibilite') == 'faible':
            return jsonify({
                'job_status': 'low_confidence',
                'engine': engine,
                'parsing_confidence': parsed.get('parsing_confidence', 0.2),
                'message': 'Photo trop floue ou illisible. Essayez avec une meilleure photo.',
                'duration_ms': int((time.time() - start_time) * 1000),
            })

        total_duration = int((time.time() - start_time) * 1000)

        # Ingrédients structurés bilingues (vision uniquement — fallback texte sinon)
        ingredients = parsed.get('ingredients') if isinstance(parsed.get('ingredients'), list) else []
        ingredients = [
            i for i in ingredients
            if isinstance(i, dict) and (i.get('name_fr') or i.get('name_ar'))
        ][:40]

        return jsonify({
            'job_status': 'done',
            'engine': engine,
            'barcode': barcode,
            'ocr_confidence': round(ocr_confidence, 1) if ocr_confidence is not None else None,
            'ocr_text': ocr_text,
            'parsed_data': {
                'product_name': parsed.get('product_name'),
                'brand': parsed.get('brand'),
                'energy_kcal': parsed.get('energy_kcal_100g'),
                'fat_total': parsed.get('fat_total_100g'),
                'fat_saturated': parsed.get('fat_saturated_100g'),
                'carbs_total': parsed.get('carbs_total_100g'),
                'sugars': parsed.get('sugars_100g'),
                'fiber': parsed.get('fiber_100g'),
                'proteins': parsed.get('proteins_100g'),
                'salt': parsed.get('salt_100g'),
                'ingredients_text': parsed.get('ingredients_text', ''),
                'ingredients': ingredients,
                'traces_fr': parsed.get('traces_fr', []) if isinstance(parsed.get('traces_fr'), list) else [],
                'additives': parsed.get('additives_found', []),
                'nova_group': parsed.get('nova_group'),
            },
            'parsing_confidence': parsed.get('parsing_confidence', 0.7),
            'duration_ms': total_duration,
            'timing': {'vision_ms': vision_duration, 'ocr_ms': ocr_duration},
        })

    except Exception as e:
        app.logger.error(f'Pipeline error: {e}')
        return jsonify({
            'job_status': 'error',
            'error': str(e),
            'duration_ms': int((time.time() - start_time) * 1000),
        }), 500


def _num(v, lo, hi):
    """Coerce en nombre borné, ou None."""
    try:
        n = float(v)
    except (TypeError, ValueError):
        return None
    if n != n:  # NaN
        return None
    return max(lo, min(hi, n))


def _int(v, lo, hi):
    n = _num(v, lo, hi)
    return int(round(n)) if n is not None else None


@app.route('/meal-analyze', methods=['POST'])
def meal_analyze():
    """Analyse une photo de plat via vision IA.

    Input  : multipart/form-data avec `image`.
    Output : estimation calories (fourchette) + macros + confiance.
             Les valeurs sont des ESTIMATIONS, jamais des chiffres médicaux.
    """
    if 'image' not in request.files:
        return jsonify({'error': "'image' requise", 'job_status': 'error'}), 400

    start_time = time.time()

    try:
        file = request.files['image']
        raw_bytes = file.read()
        if len(raw_bytes) > 8 * 1024 * 1024:
            return jsonify({'error': 'Image trop grande (>8 MB)', 'job_status': 'error'}), 400

        try:
            # exif_transpose : une photo de téléphone est stockée couchée + drapeau EXIF
            image = ImageOps.exif_transpose(Image.open(io.BytesIO(raw_bytes)))
        except UnidentifiedImageError:
            return jsonify({
                'job_status': 'error',
                'message': "Format de photo non reconnu (HEIC ?). Réessaie depuis l'appareil photo, "
                           "ou règle-le en JPEG (« Le plus compatible » sur iPhone).",
            }), 415
        image = resize_for_ai(image)

        buf = io.BytesIO()
        image.save(buf, format='JPEG', quality=85)
        image_b64 = base64.b64encode(buf.getvalue()).decode('ascii')

        ai_start = time.time()
        # Une réponse fait ~250 tokens : au-delà, c'est une boucle de répétition (JSON coupé → 502)
        parsed = call_ai_vision(meal_system_prompt(), 'Analyse ce plat.', image_b64, timeout=90,
                                max_tokens=900, repetition_penalty=1.05)
        ai_duration = int((time.time() - ai_start) * 1000)

        if parsed is None:
            return jsonify({
                'job_status': 'error',
                'message': "L'IA n'a pas pu analyser l'image. Réessayez avec une meilleure photo.",
                'duration_ms': int((time.time() - start_time) * 1000),
            }), 502

        # Guard : pas un plat (le modèle renvoie plat=null)
        if parsed.get('plat') in (None, '', 'null'):
            return jsonify({
                'job_status': 'not_a_meal',
                'message': parsed.get('remarques') or "Cette photo ne semble pas être un plat. Prends une photo de ton assiette.",
                'duration_ms': int((time.time() - start_time) * 1000),
            })

        # Normalisation défensive de la sortie modèle
        cal = parsed.get('calories_kcal') or {}
        macros = parsed.get('macros_g') or {}
        cal_min = _int(cal.get('min'), 0, 6000)
        cal_max = _int(cal.get('max'), 0, 6000)
        # Garantir min <= max
        if cal_min is not None and cal_max is not None and cal_min > cal_max:
            cal_min, cal_max = cal_max, cal_min

        confiance = str(parsed.get('confiance', 'moyenne')).lower()
        if confiance not in ('faible', 'moyenne', 'elevee'):
            confiance = 'moyenne'

        ingredients = parsed.get('ingredients') or []
        if isinstance(ingredients, list):
            ingredients = [str(x) for x in ingredients if isinstance(x, (str, int, float))][:30]
        else:
            ingredients = []

        # Verdict qualitatif holistique (remplace le score Nutri-Score, inadapté
        # aux repas complets).
        verdict = str(parsed.get('verdict', '')).lower().strip()
        if verdict not in ('sain', 'equilibre', 'a_limiter', 'occasionnel'):
            verdict = 'equilibre'

        caracteristiques = parsed.get('caracteristiques') or []
        if isinstance(caracteristiques, list):
            caracteristiques = [str(x)[:30] for x in caracteristiques if isinstance(x, (str, int, float))][:5]
        else:
            caracteristiques = []

        alternatives = parsed.get('alternatives') or []
        if isinstance(alternatives, list):
            alternatives = [str(x)[:160] for x in alternatives if isinstance(x, (str, int, float))][:4]
        else:
            alternatives = []

        total_duration = int((time.time() - start_time) * 1000)

        analysis = {
            'plat': str(parsed.get('plat'))[:200],
            'ingredients': ingredients,
            'portion_estimee_g': _int(parsed.get('portion_estimee_g'), 0, 5000),
            'calories_kcal': {'min': cal_min, 'max': cal_max},
            'macros_g': {
                'proteines': _int(macros.get('proteines'), 0, 500),
                'glucides': _int(macros.get('glucides'), 0, 500),
                'lipides': _int(macros.get('lipides'), 0, 500),
            },
            'verdict': verdict,
            'caracteristiques': caracteristiques,
            'conseil': str(parsed.get('conseil', ''))[:400],
            'alternatives': alternatives,
            'confiance': confiance,
            'remarques': str(parsed.get('remarques', ''))[:500],
        }

        # Calage sur le référentiel marocain quand le plat y figure.
        dish = match_dish(analysis['plat'], get_dishes())
        if dish:
            analysis, recalibrated = apply_dish_reference(analysis, dish)
            analysis['reference'] = {
                'dish_id': dish.get('id'),
                'name_fr': dish.get('name_fr'),
                'recalibrated': recalibrated,
            }

        return jsonify({
            'job_status': 'done',
            'duration_ms': total_duration,
            'timing': {'ai_ms': ai_duration},
            'model': AI_MODEL,
            'analysis': analysis,
        })

    except Exception as e:
        app.logger.error(f'meal-analyze error: {e}')
        return jsonify({
            'job_status': 'error',
            'error': str(e),
            'duration_ms': int((time.time() - start_time) * 1000),
        }), 500


# ─── Lecture de la liste INCI d'un cosmétique (C23) ────────────────────
COSMETIC_CATEGORIES = (
    'visage', 'corps', 'cheveux', 'hygiene', 'dents', 'maquillage', 'parfum',
    'solaire', 'bebe', 'homme', 'eclaircissant', 'ongles',
)

INCI_SYSTEM = (
    "Tu es un expert en étiquetage cosmétique (nomenclature INCI). Tu LIS directement la "
    "photo du dos ou du côté d'un emballage cosmétique et tu recopies la liste d'ingrédients "
    "INCI. Tu retournes UNIQUEMENT du JSON valide :\n"
    '{"inci_text":null,"period_after_opening":null,"confiance":"faible|moyenne|elevee"}\n'
    "Règles STRICTES :\n"
    "- inci_text : la liste INCI telle qu'imprimée, dans l'ORDRE, séparée par des virgules, "
    "en MAJUSCULES latines (ex. « AQUA, GLYCERIN, CETEARYL ALCOHOL, PARFUM, PHENOXYETHANOL »). "
    "Les noms INCI sont en latin/anglais : ne les traduis JAMAIS, ne les reformule pas. "
    "Ignore le texte marketing, le mode d'emploi, les avertissements et les codes de lot.\n"
    "- Si un mot est illisible, omets-le plutôt que de le deviner. N'INVENTE aucun ingrédient.\n"
    "- period_after_opening : durée après ouverture si le pictogramme pot ouvert est visible "
    "(ex. « 12M », « 6M »), sinon null.\n"
    "- confiance : elevee si la liste est nette et complète, moyenne si partielle, faible si "
    "presque rien n'est lisible.\n"
    "- Si la photo ne montre aucune liste d'ingrédients : "
    'renvoie {"inci_text":null,"period_after_opening":null,"confiance":"faible"}.'
)


@app.route('/inci-read', methods=['POST'])
def inci_read():
    """Photo du dos d'un cosmétique → liste INCI brute (le score reste déterministe côté API)."""
    if 'image' not in request.files:
        return jsonify({'error': "'image' requise"}), 400

    start_time = time.time()
    try:
        raw_bytes = request.files['image'].read()
        if len(raw_bytes) > 8 * 1024 * 1024:
            return jsonify({'error': 'Image trop grande (>8 MB)'}), 400

        original = Image.open(io.BytesIO(raw_bytes))
        if original.mode != 'RGB':
            original = original.convert('RGB')

        def _read(img):
            buf = io.BytesIO()
            resize_for_ai(img).save(buf, format='JPEG', quality=90)
            return call_ai_vision(
                INCI_SYSTEM, "Recopie la liste d'ingrédients INCI de cette photo.",
                base64.b64encode(buf.getvalue()).decode('ascii'), timeout=90, max_tokens=1400,
            )

        parsed = _read(original)
        if parsed is None:
            return jsonify({'error': 'IA indisponible'}), 502

        # Le serveur vision cappe à ~768 px : sur la photo entière d'un tube, les
        # petits caractères deviennent illisibles (« HVDRATED », « SIOM FLUORIDE »).
        # On relit donc l'image par tuiles (grille 2×2, recouvrement 15 %) et on
        # laisse la version haute résolution corriger la lecture d'ensemble.
        tiles_used = 0
        if max(original.size) >= 1200:
            tile_lists = []
            w, h = original.size
            ox, oy = int(w * 0.15), int(h * 0.15)
            boxes = [(0, 0, w // 2 + ox, h // 2 + oy), (w // 2 - ox, 0, w, h // 2 + oy),
                     (0, h // 2 - oy, w // 2 + ox, h), (w // 2 - ox, h // 2 - oy, w, h)]
            for box in boxes:
                t = _read(original.crop(box))
                txt = (t or {}).get('inci_text')
                if isinstance(txt, str) and len(txt.strip()) > 5 and (t or {}).get('confiance') != 'faible':
                    tile_lists.append([x.strip() for x in txt.split(',') if x.strip()])
                    tiles_used += 1
            if tile_lists:
                full = [x.strip() for x in str(parsed.get('inci_text') or '').split(',') if x.strip()]
                merged = list(full)
                for lst in tile_lists:
                    for tok in lst:
                        up = tok.upper()
                        if any(m.upper() == up for m in merged):
                            continue
                        # Même ingrédient lu avec une faute dans la lecture d'ensemble → on remplace
                        near = [i for i, m in enumerate(merged)
                                if difflib.SequenceMatcher(None, m.upper(), up).ratio() >= 0.8]
                        if near:
                            merged[near[0]] = tok
                        else:
                            merged.append(tok)
                parsed['inci_text'] = ', '.join(merged)
                if parsed.get('confiance') == 'faible':
                    parsed['confiance'] = 'moyenne'

        inci = parsed.get('inci_text')
        if not isinstance(inci, str) or len(inci.strip()) < 5:
            inci = None
        else:
            inci = ' '.join(inci.strip().split())[:5000]
        pao = parsed.get('period_after_opening')
        pao = pao.strip().upper().replace(' ', '') if isinstance(pao, str) and re.match(r'^\d{1,2}\s?M$', pao.strip(), re.I) else None
        confiance = parsed.get('confiance')
        if confiance not in ('faible', 'moyenne', 'elevee') or inci is None:
            confiance = 'faible'

        return jsonify({
            'inci_text': inci,
            'period_after_opening': pao,
            'confiance': confiance,
            'engine': 'vision',
            'tiles': tiles_used,
            'duration_ms': int((time.time() - start_time) * 1000),
        })
    except Exception as e:  # noqa: BLE001
        app.logger.error(f'inci-read error: {e}')
        return jsonify({'error': str(e)}), 500


# ─── Identification produit depuis la photo de face (C11) ──────────────
IDENTIFY_SYSTEM = (
    "Tu es un expert des produits alimentaires et cosmétiques vendus au Maroc. Tu regardes "
    "la photo de la FACE AVANT d'un emballage et tu identifies le produit. Tu retournes "
    "UNIQUEMENT du JSON valide :\n"
    '{"name_fr":"","brand":"","generic":"","quantity":null,"halal_logo":null,'
    '"kind":"food|cosmetic|other","cosmetic_category":null,'
    '"confiance":"faible|moyenne|elevee"}\n'
    "Règles STRICTES :\n"
    "- generic : le TYPE de produit en quelques mots génériques, sans marque, tel qu'écrit "
    "ou évident sur l'emballage (ex. « café soluble », « biscuits fourrés au chocolat », "
    "« fromage fondu en portions », « eau minérale », « couches pour bébé »). null si illisible.\n"
    "- kind : « food » pour un aliment ou une boisson, « cosmetic » pour un produit "
    "d'hygiène ou de beauté (crème, shampooing, savon, dentifrice, maquillage, parfum, "
    "déodorant…), « other » sinon.\n"
    "- cosmetic_category : si kind=cosmetic, UNE valeur parmi visage, corps, cheveux, "
    "hygiene, dents, maquillage, parfum, solaire, bebe, homme, eclaircissant, ongles ; "
    "sinon null.\n"
    "- name_fr : le nom COMMERCIAL court, en français (ex. « Raïbi Jamila », « Biscuits "
    "fourrés chocolat »). Si l'emballage est en arabe, translittère ou traduis le nom "
    "commercial. N'inclus JAMAIS la marque seule comme nom, ni le poids.\n"
    "- brand : la marque exacte imprimée sur l'emballage (ex. « Jaouda », « Bimo »).\n"
    "- quantity : contenance visible telle quelle (« 430 g », « 1 L ») ou null.\n"
    "- halal_logo : true UNIQUEMENT si un logo ou une mention halal (حلال, « HALAL », "
    "certification d'un organisme) est RÉELLEMENT visible sur l'emballage. "
    "null si tu n'en vois pas ou si l'image ne permet pas d'en juger — ne mets "
    "jamais false par défaut, et ne déduis JAMAIS le halal du type de produit.\n"
    "- Si la photo est illisible, floue, ou que ce n'est pas un emballage : "
    'renvoie {"name_fr":null,"brand":null,"quantity":null,"kind":"other","confiance":"faible"}.\n'
    "- N'INVENTE JAMAIS un nom ou une marque qui ne sont pas lisibles sur la photo."
)


@app.route('/identify-product', methods=['POST'])
def identify_product():
    """Lit la photo de face d'un produit → nom commercial + marque + contenance."""
    if 'image' not in request.files:
        return jsonify({'error': "'image' requise"}), 400

    start_time = time.time()
    try:
        raw_bytes = request.files['image'].read()
        if len(raw_bytes) > 8 * 1024 * 1024:
            return jsonify({'error': 'Image trop grande (>8 MB)'}), 400

        image = resize_for_ai(Image.open(io.BytesIO(raw_bytes)))
        buf = io.BytesIO()
        image.save(buf, format='JPEG', quality=88)
        image_b64 = base64.b64encode(buf.getvalue()).decode('ascii')

        parsed = call_ai_vision(
            IDENTIFY_SYSTEM, 'Identifie ce produit (aliment ou cosmétique).', image_b64,
            timeout=90, max_tokens=300, temperature=0,
        )
        if parsed is None:
            return jsonify({'error': 'IA indisponible'}), 502

        def _clean(v, maxlen):
            if not isinstance(v, str):
                return None
            v = v.strip()
            if not v or v.lower() in ('null', 'none', 'inconnu', 'unknown', '?'):
                return None
            return v[:maxlen]

        confiance = parsed.get('confiance')
        if confiance not in ('faible', 'moyenne', 'elevee'):
            confiance = 'faible'

        # halal_logo : on ne propage QUE le true franc. « false » et « null »
        # sont indistinguables en pratique (logo absent ou photo insuffisante),
        # et un faux négatif ne doit jamais retirer un statut halal existant.
        halal_logo = True if parsed.get('halal_logo') is True else None

        kind = parsed.get('kind')
        if kind not in ('food', 'cosmetic', 'other'):
            kind = 'food'
        cosmetic_category = parsed.get('cosmetic_category')
        if kind != 'cosmetic' or cosmetic_category not in COSMETIC_CATEGORIES:
            cosmetic_category = None

        return jsonify({
            'name_fr': _clean(parsed.get('name_fr'), 120),
            'brand': _clean(parsed.get('brand'), 80),
            'generic': _clean(parsed.get('generic'), 120),
            'quantity': _clean(parsed.get('quantity'), 40),
            'halal_logo': halal_logo,
            'kind': kind,
            'cosmetic_category': cosmetic_category,
            'confiance': confiance,
            'duration_ms': int((time.time() - start_time) * 1000),
        })
    except Exception as e:  # noqa: BLE001
        app.logger.error(f'identify-product error: {e}')
        return jsonify({'error': str(e)}), 500


# ─── Carte Open Graph produit (aperçu de lien WhatsApp / Facebook / LinkedIn) ──
# Identité « Marché Pop » : crème, encre, aplats vifs, ombres nettes. Tout texte
# posé sur un aplat est à l'encre. Rendu ×2 puis réduit (contours lissés).
OG_W, OG_H, OG_SS = 1200, 630, 2
OG_DIR = os.path.dirname(os.path.abspath(__file__))
OG_INK = (27, 27, 27)
OG_CREAM = (255, 248, 236)
OG_MUTED = (94, 90, 82)
OG_FILL = {'excellent': '#19C08B', 'bon': '#A6E35F', 'mediocre': '#FFA24D', 'mauvais': '#FF5A3C'}
OG_WORD = {'excellent': 'Excellent', 'bon': 'Bon', 'mediocre': 'Médiocre', 'mauvais': 'Mauvais'}
OG_NONE = '#E4D6BF'
OG_MAX_BYTES = 300_000  # limite WhatsApp
ARABIC_RE = re.compile(r'[\u0600-\u06FF\u0750-\u077F\u08A0-\u08FF\uFB50-\uFDFF\uFE70-\uFEFF]')
# Sans libraqm (paquet libfribidi0), l'arabe sortirait en lettres détachées et à l'envers
OG_RAQM = features.check('raqm')


@lru_cache(maxsize=None)
def _og_font(name, size, weight):
    """Police variable à la graisse voulue (taille en px de la carte finale)."""
    font = ImageFont.truetype(os.path.join(OG_DIR, 'fonts', name), size * OG_SS)
    font.set_variation_by_axes([weight] if name == 'Unbounded.ttf' else [weight, 0])  # Readex : poids + HEXP
    return font


@lru_cache(maxsize=1)
def _og_logo():
    logo = Image.open(os.path.join(OG_DIR, 'assets', 'logo-bayen.png')).convert('RGBA')
    w = 190 * OG_SS
    return logo.resize((w, round(logo.height * w / logo.width)), Image.LANCZOS)


@lru_cache(maxsize=1)
def _og_grain():
    """Grain papier : bruit doux centré sur 128 (s'ajoute à ±6 niveaux)."""
    return Image.effect_noise((OG_W // 2, OG_H // 2), 6).resize((OG_W, OG_H), Image.BICUBIC).convert('RGB')


def _og_photo(url):
    """Photo produit (fond blanc sous la transparence) ; None si absente ou illisible."""
    if not url:
        return None
    try:
        r = requests.get(url, timeout=4)
        r.raise_for_status()
        im = ImageOps.exif_transpose(Image.open(io.BytesIO(r.content))).convert('RGBA')
        bg = Image.new('RGB', im.size, 'white')
        bg.paste(im, mask=im.split()[3])
        return bg
    except Exception as e:  # noqa: BLE001
        app.logger.warning(f'og-card photo indisponible: {e}')
        return None


def _og_wrap(draw, text, font, width, max_lines):
    """Lignes ≤ width (par mots, coupe dure si un mot déborde), ellipse au-delà de max_lines."""
    lines, cur = [], ''
    for word in text.split():
        trial = f'{cur} {word}'.strip()
        if draw.textlength(trial, font=font) <= width:
            cur = trial
            continue
        if cur:
            lines.append(cur)
        while draw.textlength(word, font=font) > width:
            i = len(word) - 1
            while i > 1 and draw.textlength(word[:i], font=font) > width:
                i -= 1
            lines.append(word[:i])
            word = word[i:]
        cur = word
    if cur:
        lines.append(cur)
    if len(lines) > max_lines:
        last = lines[max_lines - 1]
        while last and draw.textlength(last + '…', font=font) > width:
            last = last[:-1].rstrip()
        lines = lines[:max_lines - 1] + [last + '…']
    return lines


def _og_text(draw, x, w, y, text, font, fill):
    """Ligne alignée au début de lecture : à gauche, ou à droite si arabe."""
    if ARABIC_RE.search(text):
        draw.text((x + w, y), text, font=font, fill=fill, anchor='ra')
    else:
        draw.text((x, y), text, font=font, fill=fill, anchor='la')


def _og_sticker(score, label, word):
    """Pastille de score (comme .score-sticker) : disque, contour encre, pointillés, ombre nette, inclinée."""
    k = lambda v: round(v * OG_SS)
    d, pad, sh = 184, 14, 7
    layer = Image.new('RGBA', (k(d + 2 * pad), k(d + 2 * pad)), (0, 0, 0, 0))
    dr = ImageDraw.Draw(layer)
    box = [k(pad), k(pad), k(pad + d), k(pad + d)]
    dr.ellipse([b + k(sh) for b in box], fill=OG_INK)
    dr.ellipse(box, fill=OG_FILL.get(label, OG_NONE), outline=OG_INK, width=k(5))
    ring = [box[0] + k(11), box[1] + k(11), box[2] - k(11), box[3] - k(11)]
    for a in range(0, 360, 10):
        dr.arc(ring, a, a + 5, fill=(27, 27, 27, 105), width=k(2))
    cx, cy = k(pad + d / 2), k(pad + d / 2)

    # Mot sous le chiffre : plus grand corps où chaque mot tient dans le disque, 2 lignes max
    words = word.upper()
    ws = next(s for s in (15, 14, 13, 12) if all(
        dr.textlength(w, font=_og_font('ReadexPro.ttf', s, 700)) <= k(d * 0.66) for w in words.split()))
    wf = _og_font('ReadexPro.ttf', ws, 700)
    lines = _og_wrap(dr, words, wf, k(d * 0.66), 2)
    base = cy + k(12 - 9 * (len(lines) - 1))  # bloc remonté quand le mot tient sur 2 lignes

    if score is None:
        dr.text((cx, base), '?', font=_og_font('Unbounded.ttf', 64, 800), fill=OG_INK, anchor='ms')
    else:
        num, small = str(score), _og_font('ReadexPro.ttf', 14, 600)
        wsm = dr.textlength('/100', font=small)
        big = next(f for f in (_og_font('Unbounded.ttf', s, 800) for s in range(62, 30, -2))
                   if dr.textlength(num, font=f) + wsm + k(3) <= k(d * 0.78))
        wn = dr.textlength(num, font=big)
        x0 = cx - (wn + wsm + k(3)) / 2
        dr.text((x0, base), num, font=big, fill=OG_INK, anchor='ls')
        dr.text((x0 + wn + k(3), base), '/100', font=small, fill=OG_INK, anchor='ls')
    for i, line in enumerate(lines):
        dr.text((cx, base + k(24 + i * 17)), line, font=wf, fill=OG_INK, anchor='ms')
    return layer.rotate(8, resample=Image.BICUBIC)  # = rotate(-8deg) en CSS


def render_og_card(data):
    """Carte 1200×630 JPEG (< 300 Ko) d'une fiche produit. data : voir /og-card."""
    k = lambda v: round(v * OG_SS)
    kind = 'cosmetic' if data.get('kind') == 'cosmetic' else 'food'
    raw = data.get('score')
    score = max(0, min(100, int(raw))) if isinstance(raw, (int, float)) and not isinstance(raw, bool) else None
    label = data.get('label') if score is not None and data.get('label') in OG_FILL else None
    name = str(data.get('name') or '').strip()[:200] or 'Fiche produit'
    brand = str(data.get('brand') or '').strip()[:80]
    quantity = str(data.get('quantity') or '').strip()[:30]
    barcode = str(data.get('barcode') or '').strip()[:20]
    if not OG_RAQM:
        if ARABIC_RE.search(name):
            name = ' '.join(x for x in (brand, barcode) if x and not ARABIC_RE.search(x)) or 'Fiche produit'
        if ARABIC_RE.search(brand):
            brand = ''

    img = Image.new('RGB', (k(OG_W), k(OG_H)), OG_CREAM)
    dr = ImageDraw.Draw(img)

    photo = _og_photo(data.get('image_url'))
    if photo is not None:
        x, y, w, h, r = 56, 52, 460, 510, 34
        dr.rounded_rectangle([k(x + 10), k(y + 10), k(x + w + 10), k(y + h + 10)], k(r), fill=OG_INK)
        tile = ImageOps.fit(photo, (k(w), k(h)), Image.LANCZOS)  # remplit le cadre (cover)
        mask = Image.new('L', tile.size, 0)
        ImageDraw.Draw(mask).rounded_rectangle([0, 0, tile.width - 1, tile.height - 1], k(r), fill=255)
        img.paste(tile, (k(x), k(y)), mask)
        dr.rounded_rectangle([k(x), k(y), k(x + w), k(y + h)], k(r), outline=OG_INK, width=k(5))
        tx, tw, size = 580, 564, 50
    else:
        tx, tw, size = 76, 1048, 68

    # Marque · contenance, puis nom (3 lignes max)
    top = 70
    meta = ' · '.join(x for x in (brand.upper(), quantity) if x)
    if meta:
        mf = _og_font('ReadexPro.ttf', 30, 600)
        _og_text(dr, k(tx), k(tw), k(top), _og_wrap(dr, meta, mf, k(tw), 1)[0], mf, OG_MUTED)
        top += 52
    arabic = bool(ARABIC_RE.search(name))
    nf = _og_font('ReadexPro.ttf', size, 700) if arabic else _og_font('Unbounded.ttf', size, 800)
    lh = size * (1.3 if arabic else 1.14)
    for i, line in enumerate(_og_wrap(dr, name, nf, k(tw), 3)):
        _og_text(dr, k(tx), k(tw), k(top + i * lh), line, nf, OG_INK)

    # Pastille de score + puces Nutri-Score / NOVA
    if score is not None:
        word = OG_WORD.get(label, 'Score')
    else:
        word = 'Données insuffisantes' if kind == 'cosmetic' and data.get('insufficient') else 'À compléter'
    sticker = _og_sticker(score, label, word)
    sy = 372
    img.paste(sticker, (k(tx - 14), k(sy)), sticker)

    chips = []
    if kind == 'food':
        ns = str(data.get('nutriscore') or '').strip().upper()
        if ns in ('A', 'B', 'C', 'D', 'E'):
            chips.append(f'Nutri-Score {ns}')
        nova = data.get('nova')
        if isinstance(nova, int) and not isinstance(nova, bool) and 1 <= nova <= 4:
            chips.append(f'NOVA {nova}')
    cf = _og_font('ReadexPro.ttf', 24, 600)
    cx, cy = tx + 214, sy + 82
    for chip in chips:
        cw = dr.textlength(chip, font=cf) / OG_SS + 40
        dr.rounded_rectangle([k(cx + 4), k(cy + 4), k(cx + cw + 4), k(cy + 48 + 4)], k(24), fill=OG_INK)
        dr.rounded_rectangle([k(cx), k(cy), k(cx + cw), k(cy + 48)], k(24), fill='white', outline=OG_INK, width=k(3))
        dr.text((k(cx + cw / 2), k(cy + 25)), chip, font=cf, fill=OG_INK, anchor='mm')
        cx += cw + 14

    logo = _og_logo()
    img.paste(logo, (k(OG_W - 56) - logo.width, k(OG_H - 48) - logo.height), logo)

    img = ImageChops.add(img.resize((OG_W, OG_H), Image.LANCZOS), _og_grain(), 1.0, -128)
    for quality in (84, 76, 68, 60):
        buf = io.BytesIO()
        img.save(buf, 'JPEG', quality=quality, optimize=True, progressive=True)
        if buf.tell() < OG_MAX_BYTES:
            break
    return buf.getvalue()


@app.route('/og-card', methods=['POST'])
def og_card():
    """Carte Open Graph produit (image/jpeg 1200×630), appelée par GET /bayen-api/og/:barcode.

    JSON : {name, brand, quantity, barcode, kind: food|cosmetic, score: int|null,
            label: excellent|bon|mediocre|mauvais|null, insufficient, nutriscore, nova, image_url}
    """
    try:
        data = request.get_json(force=True, silent=True) or {}
        return Response(render_og_card(data), mimetype='image/jpeg')
    except Exception as e:  # noqa: BLE001
        app.logger.error(f'og-card error: {e}')
        return jsonify({'error': str(e)}), 500


if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=False)

"""Vérif des relances IA (sans réseau) : python3 tesseract-api/test_ai_retry.py"""
from unittest import mock

import app

app.time.sleep = lambda s: None


def run(*responses):
    """Rejoue les réponses données à requests.post ; retourne (résultat, nb d'appels)."""
    resps = []
    for status, finish, content in responses:
        r = mock.Mock(status_code=status, text='err')
        r.json.return_value = {'choices': [{'finish_reason': finish, 'message': {'content': content}}], 'usage': {}}
        resps.append(r)
    with mock.patch.object(app.requests, 'post', side_effect=resps) as post:
        return app.call_ai_text('sys', 'user'), post.call_count


assert run((400, None, '')) == (None, 1)                      # contexte dépassé : pas de relance
assert run((200, 'length', '{"a":')) == (None, 1)             # sortie coupée : pas de relance
assert run((503, None, ''), (200, 'stop', '{"a":1}')) == ({'a': 1}, 2)  # panne : relance
assert run(*[(500, None, '')] * 3) == (None, 3)                # panne persistante : 3 tentatives
print('ai-retry ok')

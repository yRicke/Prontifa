import json
from datetime import timedelta
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

from django.conf import settings
from django.utils import timezone


class ProviderError(Exception):
    def __init__(self, message, status=502):
        super().__init__(message)
        self.status = status


def _post(path, payload):
    if not settings.GEMINI_API_KEY:
        raise ProviderError("Configure GEMINI_API_KEY para usar a IA do Gemini.", 503)
    request = Request(
        f"https://generativelanguage.googleapis.com/v1beta/{path}",
        data=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"x-goog-api-key": settings.GEMINI_API_KEY, "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=30) as response:
            return json.load(response)
    except HTTPError as exc:
        if exc.code == 429:
            raise ProviderError("A cota do Gemini foi atingida. Tente mais tarde.", 429) from exc
        if exc.code in (401, 403):
            raise ProviderError("O Gemini recusou o acesso. Verifique a chave e o acesso ao modelo.", 503) from exc
        raise ProviderError("O Gemini não conseguiu atender à solicitação. Tente novamente.") from exc
    except (URLError, TimeoutError, ValueError):
        raise ProviderError("Falha na comunicação com o Gemini. Tente novamente.") from None


def generate_json(instructions, context, schema):
    model = quote(settings.GEMINI_MODEL, safe="")
    response = _post(f"models/{model}:generateContent", {
        "systemInstruction": {"parts": [{"text": instructions}]},
        "contents": [{"role": "user", "parts": [{"text": json.dumps(context, ensure_ascii=False)}]}],
        "generationConfig": {"responseMimeType": "application/json", "responseJsonSchema": schema,
                             "temperature": 0.2, "maxOutputTokens": 4096},
    })
    try:
        parts = response["candidates"][0]["content"]["parts"]
        result = json.loads("".join(part.get("text", "") for part in parts if not part.get("thought")))
    except (KeyError, IndexError, TypeError, ValueError):
        raise ProviderError("O Gemini não retornou uma resposta completa. Tente novamente.") from None
    if not isinstance(result, dict):
        raise ProviderError("O Gemini retornou uma resposta inválida. Tente novamente.")
    return result


def transcription_session(manual_turn=False):
    now = timezone.now()
    model = f"models/{settings.GEMINI_TRANSCRIPTION_MODEL}"
    transcription = {"languageCodes": ["pt-BR"], "mode": "VERBATIM"}
    setup = {"model": model, "generationConfig": {"responseModalities": ["TEXT"]},
             "inputAudioTranscription": transcription}
    if manual_turn:
        setup["realtimeInputConfig"] = {"automaticActivityDetection": {"disabled": True}}
    response = _post("auth_tokens", {
        "uses": 1,
        "newSessionExpireTime": (now + timedelta(minutes=1)).isoformat(),
        "expireTime": (now + timedelta(minutes=10)).isoformat(),
        "bidiGenerateContentSetup": setup,
    })
    token = response.get("name") if isinstance(response, dict) else None
    if not isinstance(token, str) or not token.startswith("auth_tokens/"):
        raise ProviderError("O Gemini não abriu a sessão de transcrição.")
    return {"token": token, "setup": setup}

"""Resolve a base e o destino de transcrições configurados para o simulador."""

from importlib import import_module

from django.conf import settings
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.module_loading import import_string


class RecordingUnavailable(Exception):
    pass


def recording_destination(member):
    if not settings.SIMULATOR_KNOWLEDGE_PROVIDER or not settings.SIMULATOR_RECORDINGS_MODULE:
        raise RecordingUnavailable("Gravar requer uma base de conhecimento e um módulo de gravações configurados.")

    try:
        resolve_base = import_string(settings.SIMULATOR_KNOWLEDGE_PROVIDER)
        module = import_module(settings.SIMULATOR_RECORDINGS_MODULE)
        section_url = module.section_url
        save_transcript = module.save_transcript
    except (ImportError, AttributeError) as exc:
        raise RecordingUnavailable("Confira a configuração das integrações de gravação.") from exc

    if not all(callable(integration) for integration in (resolve_base, section_url, save_transcript)):
        raise RecordingUnavailable("Confira a configuração das integrações de gravação.")

    base = resolve_base(member)
    if not isinstance(base, str) or not base.strip():
        raise RecordingUnavailable("Nenhuma base de conhecimento foi vinculada a este funcionário.")
    url = section_url(member)
    if not isinstance(url, str) or not url.startswith("/") or not url_has_allowed_host_and_scheme(url, allowed_hosts=set()):
        raise RecordingUnavailable("A seção de gravações está indisponível para este funcionário.")
    return base, url, save_transcript

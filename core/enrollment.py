import re
import secrets
from string import ascii_uppercase, digits

from django.core.cache import cache

from .models import Membership


def normalize_employee_code(value):
    value = value.strip()
    if not re.fullmatch(r"[A-Za-z0-9]{6,16}", value):
        raise ValueError("Use de 6 a 16 letras ou números no código, como ABC1234.")
    return value.upper()


def suggested_watch_code(request):
    code = request.session.get("watch_suggested_code")
    if code:
        return code
    while True:
        code = "".join(secrets.choice(ascii_uppercase) for _ in range(3))
        code += "".join(secrets.choice(digits) for _ in range(4))
        if not Membership.objects.filter(employee_code=code).exists():
            request.session["watch_suggested_code"] = code
            return code


def pairing_attempts_limited(request):
    return cache.get(_pairing_attempts_key(request), 0) >= 12


def record_failed_pairing(request):
    key = _pairing_attempts_key(request)
    if not cache.add(key, 1, timeout=300):
        try:
            cache.incr(key)
        except ValueError:
            cache.add(key, 1, timeout=300)


def _pairing_attempts_key(request):
    return f"watch-pairing:{request.META.get('REMOTE_ADDR', '')}"

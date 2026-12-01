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


def watch_attempt(request, company=None, renew=False):
    previous = request.session.get("watch_attempt", {})
    if company is None:
        company = previous.get("company", "")
    if previous.get("code") and company == previous.get("company") and not renew:
        return previous
    while True:
        code = "".join(secrets.choice(ascii_uppercase) for _ in range(3))
        code += "".join(secrets.choice(digits) for _ in range(4))
        if code != previous.get("code") and not Membership.objects.filter(employee_code=code).exists():
            attempt = {"id": secrets.token_urlsafe(16), "company": company, "code": code}
            request.session["watch_attempt"] = attempt
            return attempt


def pairing_member(company, code):
    candidates = Membership.objects.filter(role=Membership.SELLER, employee_code=code).select_related("user")
    if company:
        candidates = candidates.filter(tenant__slug=company)
    matches = list(candidates[:2])
    if len(matches) == 1 and matches[0].user.is_active:
        return matches[0]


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

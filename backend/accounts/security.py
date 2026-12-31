"""Authentication helpers: editor-only access, CSRF for anonymous POSTs, throttling."""

import logging
import time

from django.conf import settings
from django.core.cache import cache
from ninja.errors import HttpError
from ninja.security import SessionAuth
from ninja.utils import check_csrf

log = logging.getLogger(__name__)

LOGIN_WINDOW_SECONDS = 15 * 60
MAX_FAILURES_PER_USER = 5  # one account, from one address
MAX_FAILURES_PER_ACCOUNT = 50  # one account, from anywhere
MAX_FAILURES_PER_IP = 20

RENEWED_AT = "garina_renewed_at"
RENEW_AFTER_SECONDS = 60 * 60


def is_editor(user) -> bool:
    """Logged in, active and, where two-factor sign-in is required, verified."""
    if not (user.is_authenticated and user.is_active):
        return False
    return user.is_verified() or not settings.GARINA_REQUIRE_2FA


def keep_signed_in(request):
    """Start the session's lifetime (SESSION_COOKIE_AGE) again, for an editor who is using the site.
    At most once an hour: SESSION_SAVE_EVERY_REQUEST would write to the database each time."""
    now = time.time()
    if now - request.session.get(RENEWED_AT, 0) >= RENEW_AFTER_SECONDS:
        request.session[RENEWED_AT] = now  # a changed session is saved, and its cookie sent again


class EditorAuth(SessionAuth):
    """Editors only (see is_editor). CSRF is checked by SessionAuth."""

    def authenticate(self, request, key):
        if not is_editor(request.user):
            return None
        keep_signed_in(request)
        return request.user


editor_auth = EditorAuth()


def require_csrf(request):
    if check_csrf(request):
        raise HttpError(403, "CSRF check failed. Reload the page and try again.")


def client_ip(request) -> str:
    if getattr(settings, "GARINA_TRUST_X_FORWARDED_FOR", False):
        # Set by our own Caddy from the resolved client address (see frontend/Caddyfile).
        real_ip = request.META.get("HTTP_X_REAL_IP", "").strip()
        if real_ip:
            return real_ip
        forwarded = request.META.get("HTTP_X_FORWARDED_FOR", "")
        if forwarded:
            # The proxy appends the real client address as the last item.
            return forwarded.split(",")[-1].strip()
    return request.META.get("REMOTE_ADDR", "unknown")


def _keys(request, username: str | None):
    """Counters an attempt adds to, with their limits. An account is locked only for the address
    the failures come from (5); the account-wide limit (50) is high, so that someone who knows an
    editor's username cannot keep them locked out from elsewhere."""
    ip = client_ip(request)
    keys = [(f"auth-fail:ip:{ip}", MAX_FAILURES_PER_IP)]
    if username:
        name = username.lower()
        keys.append((f"auth-fail:user-ip:{name}:{ip}", MAX_FAILURES_PER_USER))
        keys.append((f"auth-fail:user:{name}", MAX_FAILURES_PER_ACCOUNT))
    return keys


def _bump(key: str) -> int:
    try:
        n = cache.incr(key)
    except ValueError:
        cache.set(key, 1, LOGIN_WINDOW_SECONDS)
        return 1
    # incr() may rewrite the entry with the cache's default timeout: keep the full window.
    cache.touch(key, LOGIN_WINDOW_SECONDS)
    return n


def begin_attempt(request, username: str | None):
    """Count a sign-in attempt *before* checking it, so parallel requests cannot all slip under
    the limit; raises 429 once a limit is passed. A successful attempt is taken back with
    attempt_succeeded()."""
    over = False
    for key, limit in _keys(request, username):
        if _bump(key) > limit:
            over = True
    if over:
        log.warning("Sign-in refused (too many failures): user=%r ip=%s", username, client_ip(request))
        raise HttpError(429, "Too many failed attempts. Try again in 15 minutes.")


def attempt_succeeded(request, username: str | None):
    for key, _ in _keys(request, username):
        try:
            if cache.decr(key) <= 0:
                cache.delete(key)
        except ValueError:
            pass


def clear_failures(request, username: str):
    """After a complete sign-in: forget this account's failures from this address."""
    name = username.lower()
    cache.delete(f"auth-fail:user-ip:{name}:{client_ip(request)}")

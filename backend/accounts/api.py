"""
Sign-in for editors. There is deliberately no registration endpoint: accounts are
created on the server with ``manage.py create_editor``, which also sets up the
second factor. Sign-in is two steps: password, then a code from the authenticator app, a code
sent by email (for accounts set up that way) or a backup code.
"""

import logging
import math
import time

from django.conf import settings
from django.contrib import auth
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.middleware.csrf import get_token
from django.utils import timezone
from django_otp import devices_for_user, verify_token
from django_otp.plugins.otp_email.models import EmailDevice
from ninja import Router, Schema
from ninja.errors import HttpError

from .security import (
    attempt_succeeded, begin_attempt, clear_failures, client_ip, editor_auth, is_editor, keep_signed_in,
    require_csrf,
)

log = logging.getLogger(__name__)
router = Router(tags=["auth"])

MAX_DISPLAY_NAME = 60
PENDING_USER = "garina_pending_2fa_user"
PENDING_AT = "garina_pending_2fa_at"
PENDING_TTL = 5 * 60
PENDING_TTL_EMAIL = 10 * 60  # emails can be slow, and a second one may be needed


class SessionOut(Schema):
    editor: bool
    username: str | None = None  # one's own; nobody else's is ever sent
    display_name: str | None = None  # as chosen; empty: none yet
    step: str | None = None  # "otp" while waiting for the second factor
    method: str | None = None  # with step "otp": "app" or "email"
    code_sent: bool | None = None  # with method "email", after /login and /resend


class DisplayNameIn(Schema):
    display_name: str


class LoginIn(Schema):
    username: str
    password: str


class CodeIn(Schema):
    code: str


class PasswordIn(Schema):
    current_password: str
    new_password: str


def _email_device(user) -> EmailDevice | None:
    return EmailDevice.objects.devices_for_user(user, confirmed=True).first()


def _pending_user(request):
    """The user who passed the password step in this session, if that was recent enough."""
    user_id = request.session.get(PENDING_USER)
    user = auth.get_user_model().objects.filter(pk=user_id, is_active=True).first() if user_id else None
    if user is not None:
        ttl = PENDING_TTL_EMAIL if _email_device(user) else PENDING_TTL
        if time.time() - request.session.get(PENDING_AT, 0) <= ttl:
            return user
    request.session.pop(PENDING_USER, None)
    raise HttpError(401, "Your sign-in expired. Enter your password again.")


def _send_code(request, device: EmailDevice) -> bool:
    """Email a new code. False if that failed: a backup code still works then."""
    try:
        device.generate_challenge()
    except Exception:  # whatever went wrong with the mail server, sign-in must go on
        log.exception("Could not send a sign-in code: user=%r", device.user.get_username())
        device.cooldown_reset()  # allow another try straight away
        return False
    log.info("Sign-in code sent: user=%r ip=%s", device.user.get_username(), client_ip(request))
    return True


def _signed_in(user) -> SessionOut:
    return SessionOut(editor=True, username=user.get_username(), display_name=user.first_name)


def _state(request) -> SessionOut:
    user = request.user
    if is_editor(user):
        keep_signed_in(request)
        return _signed_in(user)
    if user_id := request.session.get(PENDING_USER):
        return SessionOut(editor=False, step="otp", method="email" if _email_device(user_id) else "app")
    return SessionOut(editor=False)


@router.get("/session", response=SessionOut)
def session(request):
    get_token(request)  # make sure the CSRF cookie is set for the SPA
    return _state(request)


@router.post("/login", response=SessionOut)
def login(request, data: LoginIn):
    require_csrf(request)
    username = data.username.strip()
    begin_attempt(request, username)
    user = auth.authenticate(request, username=username, password=data.password)
    if user is None or not user.is_active:
        log.warning("Failed sign-in (password): user=%r ip=%s", username, client_ip(request))
        raise HttpError(401, "Wrong username or password.")
    attempt_succeeded(request, username)
    if not settings.GARINA_REQUIRE_2FA:
        # Local development only (see settings): the password is enough.
        auth.login(request, user)
        return _signed_in(user)
    if not any(True for _ in devices_for_user(user, confirmed=True)):
        raise HttpError(403, "This account has no second factor set up. Ask the administrator.")
    # Not logged in yet: remember who passed step one, for a few minutes only.
    request.session.cycle_key()
    request.session[PENDING_USER] = user.pk
    request.session[PENDING_AT] = time.time()
    device = _email_device(user)
    if device is None:
        return SessionOut(editor=False, step="otp", method="app")
    # Within a minute of the last email no other is sent: the code in that one still works.
    sent = _send_code(request, device) if device.generate_is_allowed()[0] else True
    return SessionOut(editor=False, step="otp", method="email", code_sent=sent)


@router.post("/resend", response=SessionOut)
def resend(request):
    """Email another code, for someone who has already entered their password."""
    require_csrf(request)
    device = _email_device(_pending_user(request))
    if device is None:
        raise HttpError(400, "This account doesn't use email codes.")
    allowed, why = device.generate_is_allowed()
    if not allowed:
        wait = max(1, math.ceil((why["next_generation_at"] - timezone.now()).total_seconds()))
        raise HttpError(429, f"A code was sent less than a minute ago. Try again in {wait} s.")
    return SessionOut(editor=False, step="otp", method="email", code_sent=_send_code(request, device))


@router.post("/verify", response=SessionOut)
def verify(request, data: CodeIn):
    require_csrf(request)
    user = _pending_user(request)
    begin_attempt(request, user.get_username())

    code = "".join(data.code.split())
    device = None
    for candidate in devices_for_user(user, confirmed=True):
        device = verify_token(user, candidate.persistent_id, code)
        if device:
            break
    if device is None:
        log.warning("Failed sign-in (code): user=%r ip=%s", user.get_username(), client_ip(request))
        if _email_device(user):
            raise HttpError(401, "That code didn't work. Use the one in the latest email, or send a new one.")
        raise HttpError(401, "That code didn't work. Check your authenticator app's clock.")

    request.session.pop(PENDING_USER, None)
    request.session.pop(PENDING_AT, None)
    user.otp_device = device  # django-otp marks the session as verified on login
    user.backend = "django.contrib.auth.backends.ModelBackend"
    auth.login(request, user)
    attempt_succeeded(request, user.get_username())
    clear_failures(request, user.get_username())
    return _signed_in(user)


@router.post("/logout", response=SessionOut)
def logout(request):
    require_csrf(request)
    auth.logout(request)
    return SessionOut(editor=False)


@router.put("/display-name", response=SessionOut, auth=editor_auth)
def change_display_name(request, data: DisplayNameIn):
    """The name shown to others beside what one has changed; empty: none."""
    user = request.auth
    name = " ".join(data.display_name.split())
    if len(name) > MAX_DISPLAY_NAME:
        raise HttpError(400, f"A display name can have at most {MAX_DISPLAY_NAME} characters.")
    if not name.isprintable():
        raise HttpError(400, "The display name has characters in it that cannot be seen.")
    # (compared with display names only: the answer must not tell which usernames there are)
    if name and auth.get_user_model().objects.exclude(pk=user.pk).filter(first_name__iexact=name).exists():
        raise HttpError(400, "Someone else goes by that name.")
    user.first_name = name
    user.save(update_fields=["first_name"])
    return _state(request)


@router.post("/password", response=SessionOut, auth=editor_auth)
def change_password(request, data: PasswordIn):
    user = request.auth
    begin_attempt(request, user.get_username())
    if not user.check_password(data.current_password):
        raise HttpError(400, "Your current password is wrong.")
    attempt_succeeded(request, user.get_username())
    try:
        validate_password(data.new_password, user)
    except ValidationError as exc:
        raise HttpError(400, " ".join(exc.messages)) from exc
    user.set_password(data.new_password)
    user.save()
    auth.update_session_auth_hash(request, user)
    return _state(request)

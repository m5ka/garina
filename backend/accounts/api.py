"""
Sign-in for editors. There is deliberately no registration endpoint: accounts are
created on the server with ``manage.py create_editor``, which also sets up the
authenticator app. Sign-in is two steps: password, then a TOTP or backup code.
"""

import logging
import time

from django.conf import settings
from django.contrib import auth
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.middleware.csrf import get_token
from django_otp import devices_for_user, verify_token
from ninja import Router, Schema
from ninja.errors import HttpError

from .security import (
    attempt_succeeded, begin_attempt, clear_failures, client_ip, editor_auth, is_editor, require_csrf,
)

log = logging.getLogger(__name__)
router = Router(tags=["auth"])

PENDING_USER = "garina_pending_2fa_user"
PENDING_AT = "garina_pending_2fa_at"
PENDING_TTL = 5 * 60


class SessionOut(Schema):
    editor: bool
    username: str | None = None
    step: str | None = None  # "otp" while waiting for the second factor


class LoginIn(Schema):
    username: str
    password: str


class CodeIn(Schema):
    code: str


class PasswordIn(Schema):
    current_password: str
    new_password: str


def _state(request) -> SessionOut:
    user = request.user
    if is_editor(user):
        return SessionOut(editor=True, username=user.get_username())
    if request.session.get(PENDING_USER):
        return SessionOut(editor=False, step="otp")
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
        return SessionOut(editor=True, username=user.get_username())
    if not any(True for _ in devices_for_user(user, confirmed=True)):
        raise HttpError(403, "This account has no authenticator set up. Ask the administrator.")
    # Not logged in yet: remember who passed step one, for a few minutes only.
    request.session.cycle_key()
    request.session[PENDING_USER] = user.pk
    request.session[PENDING_AT] = time.time()
    return SessionOut(editor=False, step="otp")


@router.post("/verify", response=SessionOut)
def verify(request, data: CodeIn):
    require_csrf(request)
    user_id = request.session.get(PENDING_USER)
    started = request.session.get(PENDING_AT, 0)
    if not user_id or time.time() - started > PENDING_TTL:
        request.session.pop(PENDING_USER, None)
        raise HttpError(401, "Your sign-in expired. Enter your password again.")

    user = auth.get_user_model().objects.filter(pk=user_id, is_active=True).first()
    if user is None:
        raise HttpError(401, "Your sign-in expired. Enter your password again.")
    begin_attempt(request, user.get_username())

    code = "".join(data.code.split())
    device = None
    for candidate in devices_for_user(user, confirmed=True):
        device = verify_token(user, candidate.persistent_id, code)
        if device:
            break
    if device is None:
        log.warning("Failed sign-in (code): user=%r ip=%s", user.get_username(), client_ip(request))
        raise HttpError(401, "That code didn't work. Check your authenticator app's clock.")

    request.session.pop(PENDING_USER, None)
    request.session.pop(PENDING_AT, None)
    user.otp_device = device  # django-otp marks the session as verified on login
    user.backend = "django.contrib.auth.backends.ModelBackend"
    auth.login(request, user)
    attempt_succeeded(request, user.get_username())
    clear_failures(request, user.get_username())
    return SessionOut(editor=True, username=user.get_username())


@router.post("/logout", response=SessionOut)
def logout(request):
    require_csrf(request)
    auth.logout(request)
    return SessionOut(editor=False)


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

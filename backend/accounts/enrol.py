"""Terminal enrolment of a second factor (used by the management commands)."""

import io
import secrets

import qrcode
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.mail import mailers, send_mail
from django.core.validators import validate_email
from django_otp.plugins.otp_email.models import EmailDevice
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

BACKUP_CODES = 10


def _clear_devices(user) -> None:
    """An account has one method at a time: it is only as strong as the weakest one it accepts."""
    for model in (TOTPDevice, EmailDevice, StaticDevice):
        model.objects.filter(user=user).delete()


def _backup_codes(user, stdout) -> None:
    static = StaticDevice.objects.create(user=user, name="backup codes", confirmed=True)
    codes = [secrets.token_hex(5) for _ in range(BACKUP_CODES)]
    for code in codes:
        StaticToken.objects.create(device=static, token=code)
    stdout.write("\nOne-time backup codes (store them safely, each works once):\n")
    for code in codes:
        stdout.write(f"  {code}\n")


def confirm_address(email: str, stdout, read_code) -> None:
    """Send a code to the address and ask for it. Touches no database rows, so that nothing is
    locked while waiting for the email: call it before opening a transaction."""
    try:
        validate_email(email)
    except ValidationError as exc:
        raise RuntimeError(f"“{email}” is not an email address.") from exc
    if "default" not in mailers:
        raise RuntimeError("Sending email is not set up: set GARINA_EMAIL_HOST and GARINA_EMAIL_FROM.")
    token = f"{secrets.randbelow(10**6):06d}"
    try:
        send_mail(
            "Confirm your address for the Oderian dictionary",
            f"Your confirmation code is {token}\n\nGive it to the person setting up your account.\n"
            "Later sign-in codes are only for you: never pass those on.\n",
            settings.OTP_EMAIL_SENDER,
            [email],
        )
    except Exception as exc:  # refused, unreachable, wrong credentials…
        raise RuntimeError(f"The email could not be sent; nothing was saved. ({exc})") from exc
    stdout.write(f"\nA code was sent to {email}.\n")
    for _ in range(3):
        code = "".join(read_code("Enter the 6-digit code from the email: ").split())
        if secrets.compare_digest(code.encode(), token.encode()):
            return
        stdout.write("That code didn't match.\n")
    raise RuntimeError("Could not confirm the address; nothing was saved.")


def enrol_email(user, email: str, stdout) -> None:
    """Replace the user's devices with codes sent to an address (already confirmed with
    confirm_address) and fresh backup codes."""
    _clear_devices(user)
    EmailDevice.objects.create(user=user, name="email", email=email, confirmed=True)
    stdout.write(f"\nSign-in codes will be sent to {email}.\n")
    _backup_codes(user, stdout)


def enrol(user, stdout, read_code) -> None:
    """Replace the user's devices with a new TOTP device and fresh backup codes."""
    _clear_devices(user)

    device = TOTPDevice.objects.create(user=user, name="authenticator", confirmed=False)
    uri = device.config_url

    qr = qrcode.QRCode(border=1)
    qr.add_data(uri)
    buf = io.StringIO()
    qr.print_ascii(out=buf, invert=True)
    stdout.write("\nScan this with your authenticator app (Aegis, 2FAS, Google Authenticator, …):\n")
    stdout.write(buf.getvalue())
    stdout.write(f"\nOr enter it by hand:\n  {uri}\n\n")

    for _ in range(3):
        code = "".join(read_code("Enter the 6-digit code your app shows: ").split())
        if device.verify_token(code):
            device.confirmed = True
            device.save()
            break
        stdout.write("That code didn't match. Check the phone's clock and try again.\n")
    else:
        device.delete()
        raise RuntimeError("Could not confirm the authenticator; nothing was saved.")

    stdout.write("\nAuthenticator confirmed.\n")
    _backup_codes(user, stdout)

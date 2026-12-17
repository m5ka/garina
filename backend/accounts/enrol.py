"""Terminal enrolment of an authenticator app (used by the management commands)."""

import io
import secrets

import qrcode
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

BACKUP_CODES = 10


def enrol(user, stdout, read_code) -> None:
    """Replace the user's devices with a new TOTP device and fresh backup codes."""
    TOTPDevice.objects.filter(user=user).delete()
    StaticDevice.objects.filter(user=user).delete()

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

    static = StaticDevice.objects.create(user=user, name="backup codes", confirmed=True)
    codes = [secrets.token_hex(5) for _ in range(BACKUP_CODES)]
    for code in codes:
        StaticToken.objects.create(device=static, token=code)
    stdout.write("\nAuthenticator confirmed. One-time backup codes (store them safely, each works once):\n")
    for code in codes:
        stdout.write(f"  {code}\n")

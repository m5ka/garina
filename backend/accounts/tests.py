import io
import json
import re
from datetime import timedelta
from unittest import mock

from django.contrib.auth import get_user_model
from django.core import mail
from django.core.cache import cache
from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import Client, TestCase, override_settings
from django.utils import timezone
from django_otp.oath import totp
from django_otp.plugins.otp_email.models import EmailDevice
from django_otp.plugins.otp_static.models import StaticDevice, StaticToken
from django_otp.plugins.otp_totp.models import TOTPDevice

from dictionary.models import Period

ENTRY = {
    "headword": "testas",
    "parts_of_speech": [{"pos": "noun", "gender": "masculine", "stem": "a-stem",
                         "glosses": [{"text": "test", "first_period": "classical"}]}],
}


def current_code(device):
    return f"{totp(device.bin_key, device.step, device.t0, device.digits, device.drift):06d}"


@override_settings(GARINA_REQUIRE_2FA=True)
class AuthFlowTests(TestCase):
    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user("maria", password="a-very-long-password-1")
        self.device = TOTPDevice.objects.create(user=self.user, name="app", confirmed=True)
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/api/auth/session")
        self.csrf = self.client.cookies["csrftoken"].value

    def post(self, url, data=None, method="post"):
        return getattr(self.client, method)(url, json.dumps(data or {}), content_type="application/json",
                                            HTTP_X_CSRFTOKEN=self.csrf)

    def sign_in(self):
        r = self.post("/api/auth/login", {"username": "maria", "password": "a-very-long-password-1"})
        self.assertEqual(r.json(), {"editor": False, "username": None, "display_name": None, "step": "otp",
                                    "method": "app", "code_sent": None})
        r = self.post("/api/auth/verify", {"code": current_code(self.device)})
        self.assertEqual(r.status_code, 200, r.content)
        self.csrf = self.client.cookies["csrftoken"].value
        return r

    def test_anonymous_cannot_edit(self):
        self.assertEqual(self.post("/api/entries", ENTRY).status_code, 401)

    def test_password_alone_is_not_enough(self):
        self.post("/api/auth/login", {"username": "maria", "password": "a-very-long-password-1"})
        self.assertEqual(self.post("/api/entries", ENTRY).status_code, 401)
        self.assertFalse(self.client.get("/api/auth/session").json()["editor"])

    def test_full_sign_in_allows_editing(self):
        self.assertTrue(self.sign_in().json()["editor"])
        r = self.post("/api/entries", ENTRY)
        self.assertEqual(r.status_code, 201, r.content)

    def test_csrf_required(self):
        self.sign_in()
        r = self.client.post("/api/entries", json.dumps(ENTRY), content_type="application/json")
        self.assertEqual(r.status_code, 403)
        r = self.client.post("/api/auth/login", json.dumps({"username": "maria", "password": "x"}),
                             content_type="application/json")
        self.assertEqual(r.status_code, 403)

    def test_wrong_code_rejected(self):
        self.post("/api/auth/login", {"username": "maria", "password": "a-very-long-password-1"})
        self.assertEqual(self.post("/api/auth/verify", {"code": "000000"}).status_code, 401)
        self.assertFalse(self.client.get("/api/auth/session").json()["editor"])

    def test_backup_code_works_once(self):
        static = StaticDevice.objects.create(user=self.user, name="backup", confirmed=True)
        StaticToken.objects.create(device=static, token="abcdef1234")
        self.post("/api/auth/login", {"username": "maria", "password": "a-very-long-password-1"})
        self.assertEqual(self.post("/api/auth/verify", {"code": "abcdef1234"}).status_code, 200)
        self.assertFalse(StaticToken.objects.exists())

    def test_login_throttled(self):
        for _ in range(5):
            r = self.post("/api/auth/login", {"username": "maria", "password": "wrong"})
            self.assertEqual(r.status_code, 401)
        r = self.post("/api/auth/login", {"username": "maria", "password": "a-very-long-password-1"})
        self.assertEqual(r.status_code, 429)

    def test_lockout_is_per_address(self):
        for _ in range(5):
            self.client.post("/api/auth/login", json.dumps({"username": "maria", "password": "wrong"}),
                             content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf, REMOTE_ADDR="198.51.100.7")
        r = self.client.post("/api/auth/login", json.dumps({"username": "maria", "password": "a-very-long-password-1"}),
                             content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf, REMOTE_ADDR="198.51.100.7")
        self.assertEqual(r.status_code, 429)
        # the editor, signing in from elsewhere, is not locked out by someone else's failures
        r = self.post("/api/auth/login", {"username": "maria", "password": "a-very-long-password-1"})
        self.assertEqual(r.status_code, 200, r.content)

    def test_lockout_lasts_the_whole_window(self):
        from accounts import security

        for _ in range(3):
            self.post("/api/auth/login", {"username": "maria", "password": "wrong"})
        key = "auth-fail:user:maria"
        path = cache._key_to_file(key)
        with open(path, "rb") as f:
            import pickle
            import time
            expiry = pickle.load(f)
        self.assertGreater(expiry - time.time(), security.LOGIN_WINDOW_SECONDS - 60)

    def test_wrong_current_password_throttled(self):
        self.sign_in()
        for _ in range(5):
            r = self.post("/api/auth/password", {"current_password": "nope", "new_password": "another-long-password-2"})
            self.assertEqual(r.status_code, 400)
        r = self.post("/api/auth/password", {"current_password": "nope", "new_password": "another-long-password-2"})
        self.assertEqual(r.status_code, 429)

    def test_account_without_device_cannot_sign_in(self):
        self.device.delete()
        r = self.post("/api/auth/login", {"username": "maria", "password": "a-very-long-password-1"})
        self.assertEqual(r.status_code, 403)

    def test_logout(self):
        self.sign_in()
        self.post("/api/auth/logout")
        self.assertFalse(self.client.get("/api/auth/session").json()["editor"])

    def test_session_is_renewed_by_use_at_most_hourly(self):
        self.sign_in()
        self.client.get("/api/auth/session")
        self.assertNotIn("sessionid", self.client.get("/api/auth/session").cookies)

        session = self.client.session
        session["garina_renewed_at"] -= 60 * 60
        session.save()
        renewed = self.client.get("/api/auth/session").cookies["sessionid"]
        self.assertEqual(renewed["max-age"], 3 * 24 * 60 * 60)
        self.assertNotIn("sessionid", self.client.get("/api/auth/session").cookies)

    def test_session_of_visitors_is_not_kept(self):
        self.assertNotIn("sessionid", self.client.get("/api/auth/session").cookies)

    def test_display_name(self):
        def choose(name):
            return self.client.put("/api/auth/display-name", json.dumps({"display_name": name}), content_type="application/json",
                                   HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value)

        self.assertEqual(choose("Marja").status_code, 401)
        self.sign_in()
        get_user_model().objects.create_user("jonas", first_name="Jānis")
        r = choose("  Marja   Wadgarā ")
        self.assertEqual((r.status_code, r.json()["display_name"], r.json()["username"]), (200, "Marja Wadgarā", "maria"))
        self.assertEqual(self.client.get("/api/auth/session").json()["display_name"], "Marja Wadgarā")
        for bad in ("Jānis", "jānis", "x" * 61, "a\u202eb"):
            self.assertEqual(choose(bad).status_code, 400, bad)
        entry = self.post("/api/entries", {"headword": "x", "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": "thing", "first_period": "classical"}]}]}).json()
        self.post("/api/wiki/articles", {"title": "Dogs", "body": "Bark."})
        shown = lambda: [self.client.get(url).json() for url in (f"/api/entries/{entry['id']}/revisions", "/api/wiki/articles/dogs/revisions")]
        self.assertEqual([r[0]["user"] for r in shown()], ["Marja Wadgarā"] * 2)
        self.assertEqual(self.client.get("/api/wiki/home").json()["activity"][0]["user"], "Marja Wadgarā")
        self.assertEqual(choose("").json()["display_name"], "")
        self.assertEqual([r[0]["user"] for r in shown()], ["an editor"] * 2)
        self.assertEqual(choose("Jonas").status_code, 200)  # a username: not given away by an error

    def test_usernames_stay_private(self):
        """Nothing that can be fetched names an account to anyone but its owner."""
        from config.api import api

        self.sign_in()
        self.user.username = "sekretname"
        self.user.save()
        entry = self.post("/api/entries", {"headword": "x", "parts_of_speech": [
            {"pos": "noun", "glosses": [{"text": "thing", "first_period": "classical"}]}]}).json()
        for url, data in (("wiki/articles", {"title": "Dogs", "body": "Bark."}), ("varieties", {"name": "Dogs", "body": "Bark."}),
                          ("works", {"kind": "original", "title": "Dogs", "body": "Bark.", "author": "Dogs"})):
            self.assertEqual(self.post(f"/api/{url}", data).status_code, 201, url)
        self.assertIn("sekretname", self.client.get("/api/auth/session").content.decode())

        other = Client()
        other.force_login(get_user_model().objects.create_user("jonas"))
        with override_settings(GARINA_REQUIRE_2FA=False):
            for who, client in (("visitor", Client()), ("another editor", other)):
                checked = 0
                for pattern in api.urls[0]:
                    path = re.sub(r"<(?:\w+:)?(\w+)>", lambda m: {"entry_id": str(entry["id"])}.get(m[1], "1" if m[1].endswith("id") else "dogs"),
                                  str(pattern.pattern))
                    r = client.get(f"/api/{path}")
                    if not r.streaming:
                        self.assertNotIn(b"sekretname", r.content, f"{who}: {path}")
                        checked += r.status_code == 200
                self.assertGreater(checked, 12, who)

    def test_no_registration_endpoint(self):
        self.assertEqual(self.post("/api/auth/register", {"username": "x"}).status_code, 404)

    def test_periods_seeded(self):
        self.assertEqual(list(Period.objects.values_list("slug", flat=True)),
                         ["classical", "biblical", "medieval", "neo"])


@override_settings(GARINA_REQUIRE_2FA=False)
class NoTwoFactorInDevelopmentTests(TestCase):
    """With GARINA_DEBUG=1 two-factor sign-in is off by default: the password is enough."""

    def setUp(self):
        cache.clear()
        get_user_model().objects.create_user("maria", password="a-very-long-password-1")
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/api/auth/session")
        self.csrf = self.client.cookies["csrftoken"].value

    def test_password_only_sign_in(self):
        r = self.client.post("/api/auth/login", json.dumps({"username": "maria", "password": "a-very-long-password-1"}),
                             content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(r.json(), {"editor": True, "username": "maria", "display_name": "", "step": None,
                                    "method": None, "code_sent": None})
        self.csrf = self.client.cookies["csrftoken"].value  # rotated on sign-in
        r = self.client.post("/api/entries", json.dumps({"headword": "x", "parts_of_speech": [
                                 {"pos": "noun", "glosses": [{"text": "thing", "first_period": "classical"}]}]}),
                             content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(r.status_code, 201, r.content)

    def test_wrong_password_still_rejected(self):
        r = self.client.post("/api/auth/login", json.dumps({"username": "maria", "password": "nope"}),
                             content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(r.status_code, 401)


PASSWORD = "a-very-long-password-1"


def emailed_code():
    return re.search(r"\b\d{6}\b", mail.outbox[-1].body).group()


def wrong(code):
    return f"{(int(code) + 1) % 10**6:06d}"


# A cache of its own: the other classes' would be shared (and cleared) under `test --parallel`.
@override_settings(GARINA_REQUIRE_2FA=True,
                   CACHES={"default": {"BACKEND": "django.core.cache.backends.locmem.LocMemCache"}})
class EmailCodeTests(TestCase):
    """Accounts set up with ``--email``: the second step is a code sent to them."""

    def setUp(self):
        cache.clear()
        self.user = get_user_model().objects.create_user("maria", password=PASSWORD)
        self.device = EmailDevice.objects.create(user=self.user, name="email", email="maria@example.com")
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/api/auth/session")

    def post(self, url, data=None):
        return self.client.post(url, json.dumps(data or {}), content_type="application/json",
                                HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value)

    def login(self, password=PASSWORD):
        return self.post("/api/auth/login", {"username": "maria", "password": password})

    def verify(self, code):
        return self.post("/api/auth/verify", {"code": code})

    def age_last_email(self, seconds):
        EmailDevice.objects.update(last_generated_timestamp=timezone.now() - timedelta(seconds=seconds))

    def age_password_step(self, seconds):
        session = self.client.session
        session["garina_pending_2fa_at"] -= seconds
        session.save()

    def test_full_sign_in(self):
        r = self.login()
        self.assertEqual(r.json(), {"editor": False, "username": None, "display_name": None, "step": "otp",
                                    "method": "email", "code_sent": True})
        self.assertEqual(self.client.get("/api/auth/session").json()["method"], "email")
        self.assertEqual(self.post("/api/entries", ENTRY).status_code, 401)
        self.assertEqual(mail.outbox[0].to, ["maria@example.com"])
        self.assertNotIn(emailed_code(), mail.outbox[0].subject)
        self.assertTrue(self.verify(emailed_code()).json()["editor"])
        self.assertEqual(self.post("/api/entries", ENTRY).status_code, 201)

    def test_wrong_password_sends_nothing(self):
        self.assertEqual(self.login("wrong").status_code, 401)
        self.assertEqual(mail.outbox, [])

    def test_code_works_once_and_next_sign_in_gets_a_new_one(self):
        self.login()
        code = emailed_code()
        self.assertEqual(self.verify(code).status_code, 200)
        self.post("/api/auth/logout")
        self.login()  # straight away: the used code must not leave them waiting
        self.assertEqual(len(mail.outbox), 2)
        self.assertEqual(self.verify(code if code != emailed_code() else wrong(code)).status_code, 401)

    def test_code_expires(self):
        self.login()
        EmailDevice.objects.update(valid_until=timezone.now())
        self.assertEqual(self.verify(emailed_code()).status_code, 401)

    def test_guessing_is_throttled(self):
        self.login()
        for _ in range(5):
            self.assertEqual(self.verify(wrong(emailed_code())).status_code, 401)
        self.assertEqual(self.verify(emailed_code()).status_code, 429)

    def test_password_again_within_a_minute_keeps_the_code(self):
        self.login()
        self.assertTrue(self.login().json()["code_sent"])
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(self.verify(emailed_code()).status_code, 200)

    def test_resend(self):
        self.login()
        first = emailed_code()
        self.assertEqual(self.post("/api/auth/resend").status_code, 429)
        self.age_last_email(61)
        self.assertTrue(self.post("/api/auth/resend").json()["code_sent"])
        self.assertEqual(len(mail.outbox), 2)
        if first != emailed_code():
            self.assertEqual(self.verify(first).status_code, 401)
            EmailDevice.objects.update(throttling_failure_timestamp=None, throttling_failure_count=0)
        self.assertEqual(self.verify(emailed_code()).status_code, 200)

    def test_resend_needs_a_recent_password_and_csrf(self):
        self.assertEqual(self.post("/api/auth/resend").status_code, 401)
        self.login()
        self.assertEqual(self.client.post("/api/auth/resend").status_code, 403)
        self.age_last_email(61)
        self.age_password_step(601)
        self.assertEqual(self.post("/api/auth/resend").status_code, 401)
        self.assertEqual(len(mail.outbox), 1)

    def test_resend_refused_for_authenticator_accounts(self):
        self.device.delete()
        TOTPDevice.objects.create(user=self.user, name="app", confirmed=True)
        self.login()
        self.assertEqual(self.post("/api/auth/resend").status_code, 400)
        self.assertEqual(mail.outbox, [])

    def test_backup_code_works_when_email_fails(self):
        static = StaticDevice.objects.create(user=self.user, name="backup", confirmed=True)
        StaticToken.objects.create(device=static, token="abcdef1234")
        with mock.patch("django_otp.plugins.otp_email.models.send_mail", side_effect=OSError("down")), \
                self.assertLogs("accounts.api", "ERROR"):
            r = self.login()
            self.assertEqual((r.status_code, r.json()["code_sent"]), (200, False))
            self.assertFalse(self.post("/api/auth/resend").json()["code_sent"])  # no waiting after a failure
        self.assertEqual(self.verify("abcdef1234").status_code, 200)


class EnrolEmailTests(TestCase):
    def setUp(self):
        self.user = get_user_model().objects.create_user("maria", password=PASSWORD)
        TOTPDevice.objects.create(user=self.user, name="app", confirmed=True)

    def setup_2fa(self, read_code, email="maria@example.com"):
        out = io.StringIO()
        with mock.patch("builtins.input", side_effect=read_code):
            call_command("setup_2fa", "maria", email=email, stdout=out)
        return out.getvalue()

    def test_replaces_the_authenticator(self):
        self.setup_2fa(lambda _: emailed_code())
        self.assertFalse(TOTPDevice.objects.exists())
        self.assertEqual(EmailDevice.objects.get().email, "maria@example.com")
        self.assertEqual(StaticToken.objects.count(), 10)

    def test_unconfirmed_address_changes_nothing(self):
        with self.assertRaises(CommandError):
            self.setup_2fa(lambda _: wrong(emailed_code()))
        with self.assertRaises(CommandError):
            self.setup_2fa(lambda _: "", email="not an address")
        self.assertTrue(TOTPDevice.objects.exists())
        self.assertFalse(EmailDevice.objects.exists())

    @override_settings(MAILERS={})
    def test_needs_a_mail_server(self):
        with self.assertRaisesMessage(CommandError, "GARINA_EMAIL_HOST"):
            self.setup_2fa(lambda _: "")

    def test_create_editor(self):
        with mock.patch("builtins.input", side_effect=lambda _: emailed_code()), \
                mock.patch("accounts.management.commands.create_editor.getpass", return_value="another-long-password-2"):
            call_command("create_editor", "jonas", email="jonas@example.com", stdout=io.StringIO())
        self.assertEqual(EmailDevice.objects.get().user.get_username(), "jonas")

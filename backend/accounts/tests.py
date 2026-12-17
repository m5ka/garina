import json

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import Client, TestCase, override_settings
from django_otp.oath import totp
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
        self.assertEqual(r.json(), {"editor": False, "username": None, "step": "otp"})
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
        self.assertEqual(r.json(), {"editor": True, "username": "maria", "step": None})
        self.csrf = self.client.cookies["csrftoken"].value  # rotated on sign-in
        r = self.client.post("/api/entries", json.dumps({"headword": "x", "parts_of_speech": [
                                 {"pos": "noun", "glosses": [{"text": "thing", "first_period": "classical"}]}]}),
                             content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(r.status_code, 201, r.content)

    def test_wrong_password_still_rejected(self):
        r = self.client.post("/api/auth/login", json.dumps({"username": "maria", "password": "nope"}),
                             content_type="application/json", HTTP_X_CSRFTOKEN=self.csrf)
        self.assertEqual(r.status_code, 401)

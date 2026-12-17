from django.apps import AppConfig
from django.conf import settings
from django.core import checks


class AccountsConfig(AppConfig):
    name = 'accounts'

    def ready(self):
        checks.register(two_factor_check, checks.Tags.security)


def two_factor_check(app_configs, **kwargs):
    if settings.GARINA_REQUIRE_2FA:
        return []
    return [checks.Warning(
        "Two-factor sign-in is turned off (GARINA_REQUIRE_2FA=0): a password alone gives editing rights.",
        hint="Fine for local development; never do this on a public server.",
        id="garina.W001",
    )]

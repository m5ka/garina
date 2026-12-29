from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.enrol import confirm_address, enrol, enrol_email


class Command(BaseCommand):
    help = "Set up (or replace) the second factor and backup codes of an existing account: an authenticator app, or --email."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--email", metavar="ADDRESS",
                            help="Send sign-in codes to this address instead of using an authenticator app")

    def handle(self, *args, username, email=None, **opts):
        user = get_user_model().objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"No account called “{username}”.")
        try:
            if email:
                confirm_address(email, self.stdout, input)
            with transaction.atomic():
                if email:
                    enrol_email(user, email, self.stdout)
                else:
                    enrol(user, self.stdout, input)
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"\nSecond factor for “{username}” replaced."))

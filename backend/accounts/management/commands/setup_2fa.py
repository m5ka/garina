from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.enrol import enrol


class Command(BaseCommand):
    help = "Set up (or replace) the authenticator app and backup codes of an existing account."

    def add_arguments(self, parser):
        parser.add_argument("username")

    def handle(self, *args, username, **opts):
        user = get_user_model().objects.filter(username=username).first()
        if user is None:
            raise CommandError(f"No account called “{username}”.")
        try:
            with transaction.atomic():
                enrol(user, self.stdout, input)
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"\nAuthenticator for “{username}” replaced."))

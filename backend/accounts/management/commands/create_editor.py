from getpass import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.enrol import enrol


class Command(BaseCommand):
    help = "Create an editor account and set up its authenticator app (two-factor sign-in)."

    def add_arguments(self, parser):
        parser.add_argument("username")
        parser.add_argument("--admin", action="store_true", help="Also allow access to the Django admin")

    def handle(self, *args, username, admin, **opts):
        User = get_user_model()
        if User.objects.filter(username=username).exists():
            raise CommandError(f"“{username}” already exists. Use setup_2fa to reset its authenticator.")
        password = getpass("Password: ")
        if password != getpass("Password (again): "):
            raise CommandError("The passwords don't match.")
        user = User(username=username, is_staff=admin, is_superuser=admin)
        try:
            validate_password(password, user)
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages)) from exc
        user.set_password(password)
        try:
            with transaction.atomic():
                user.save()
                enrol(user, self.stdout, input)
        except RuntimeError as exc:
            raise CommandError(str(exc)) from exc
        self.stdout.write(self.style.SUCCESS(f"\nEditor “{username}” created."))

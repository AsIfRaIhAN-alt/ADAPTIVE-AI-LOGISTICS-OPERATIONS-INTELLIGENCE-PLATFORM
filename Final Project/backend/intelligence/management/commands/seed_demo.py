from django.contrib.auth import password_validation
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Organization, Profile
from accounts.roles import ROLE_CHOICES
from intelligence.demo import seed_organization


class Command(BaseCommand):
    help = ("Create a demo organization with synthetic data and one account per role. "
            "Usernames are <prefix>_<role>, all with the password you choose.")

    def add_arguments(self, parser):
        parser.add_argument("--org", default="DIU Campus Supershop")
        parser.add_argument("--prefix", default="demo")
        parser.add_argument("--password", required=True, help="Password for every demo account")
        parser.add_argument("--email-domain", default="example.com")

    @transaction.atomic
    def handle(self, *args, **o):
        if Organization.objects.filter(name__iexact=o["org"]).exists():
            raise CommandError(f"Organization '{o['org']}' already exists.")
        try:
            password_validation.validate_password(o["password"])
        except ValidationError as exc:
            raise CommandError(" ".join(exc.messages))
        org = Organization.objects.create(name=o["org"], org_type="education")
        admin_user = None
        for role, label in ROLE_CHOICES:
            username = f"{o['prefix']}_{role}"
            if User.objects.filter(username=username).exists():
                raise CommandError(f"User '{username}' already exists. Use another --prefix.")
            user = User.objects.create_user(username, f"{username}@{o['email_domain']}", o["password"])
            Profile.objects.create(user=user, organization=org, role=role, display_name=label)
            admin_user = admin_user or user
            self.stdout.write(f"  {username:<22} {label}")
        stats = seed_organization(org, user=admin_user)
        self.stdout.write(self.style.SUCCESS(
            f"Created '{org.name}': {stats['items']} items, {stats['suppliers']} suppliers, "
            f"{stats['invoices']} invoices, {stats['transactions']} stock movements."))

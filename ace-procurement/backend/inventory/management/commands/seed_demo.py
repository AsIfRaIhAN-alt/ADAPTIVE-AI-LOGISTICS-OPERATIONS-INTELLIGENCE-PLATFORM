"""Create a demo organization with simulated history for the live demo.

    python manage.py seed_demo --org "DIU Campus Supershop" \
        --username demo_admin --email demo@example.com --password '<choose one>'

The history is SIMULATED (SRS NFR7 allows simulated test data): 12 full months of
consumption for four items, and only 4 months for "Lab Gloves" so the cold-start
fallback (FR14 / NFR10) can be shown. No credentials are hardcoded; the password
is a required argument.
"""
from django.contrib.auth.models import User
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from accounts.models import Organization, Profile
from inventory.demo_data import create_demo_data


class Command(BaseCommand):
    help = "Create a demo organization, user and simulated purchase/consumption history."

    def add_arguments(self, parser):
        parser.add_argument("--org", required=True)
        parser.add_argument("--username", required=True)
        parser.add_argument("--email", required=True)
        parser.add_argument("--password", required=True)
        parser.add_argument("--store-username", help="Also create a store officer (to demo roles).")
        parser.add_argument("--store-password")
        parser.add_argument("--seed", type=int, default=42)

    @transaction.atomic
    def handle(self, *args, **o):
        if Organization.objects.filter(name__iexact=o["org"]).exists():
            raise CommandError("That organization already exists.")
        if User.objects.filter(username__iexact=o["username"]).exists():
            raise CommandError("That username already exists.")
        try:
            validate_password(o["password"], User(username=o["username"], email=o["email"]))
        except ValidationError as exc:
            raise CommandError("Weak password: " + " ".join(exc.messages))

        org = Organization.objects.create(name=o["org"])
        admin = User.objects.create_user(o["username"], o["email"], o["password"])
        Profile.objects.create(user=admin, organization=org, role=Profile.ROLE_ADMIN)
        if o.get("store_username") and o.get("store_password"):
            store = User.objects.create_user(o["store_username"], password=o["store_password"])
            Profile.objects.create(user=store, organization=org, role=Profile.ROLE_STORE)

        item_count = create_demo_data(org, admin, o["seed"])

        self.stdout.write(self.style.SUCCESS(
            f"Created '{org.name}' with {item_count} items. "
            f"Log in as '{o['username']}'."))

"""Shared helpers for API tests: small models trained once into a temp folder."""
import tempfile

from django.contrib.auth.models import User
from django.core.cache import cache
from django.test import TestCase, override_settings
from rest_framework.authtoken.models import Token
from rest_framework.test import APIClient

from accounts.models import Organization, Profile
from intelligence.ml.registry import train_and_save

MODEL_DIR = tempfile.mkdtemp(prefix="ace-test-models-")
PASSWORD = "Str0ng-Pass!word"
_state = {"trained": False}


def ensure_models():
    if not _state["trained"]:
        train_and_save(n_series=120, seed=1, model_dir=MODEL_DIR, evaluate_personalization=False)
        _state["trained"] = True


def make_user(org, username, role):
    user = User.objects.create_user(username, f"{username}@example.com", PASSWORD)
    Profile.objects.create(user=user, organization=org, role=role)
    return user


def make_org(name="Test Org", username="admin1", role="admin"):
    org = Organization.objects.create(name=name)
    return org, make_user(org, username, role)


@override_settings(ACE_MODEL_DIR=MODEL_DIR)
class ApiTestCase(TestCase):
    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        ensure_models()

    def setUp(self):
        cache.clear()  # reset login / register rate limits
        self.client = APIClient()

    def login_as(self, user):
        token, _ = Token.objects.get_or_create(user=user)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token.key}")
        return token.key

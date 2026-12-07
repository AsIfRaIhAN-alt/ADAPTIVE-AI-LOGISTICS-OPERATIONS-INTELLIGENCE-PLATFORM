from django.contrib.auth.models import User
from django.core.cache import cache
from rest_framework.authtoken.models import Token
from rest_framework.test import APITestCase

from .models import Organization, Profile
from .roles import DEFAULT_ROLE_PERMISSIONS
from inventory.models import Item, Supplier, SupplierPrice, Transaction

STRONG = "Str0ng-Passw0rd!x"


class AuthTests(APITestCase):
    def setUp(self):
        cache.clear()   

    def register(self, **overrides):
        data = {
            "organization_name": "Test University",
            "username": "alice",
            "email": "alice@example.com",
            "password": STRONG,
            "password2": STRONG,
        }
        data.update(overrides)
        return self.client.post("/api/auth/register/", data, format="json")

    def test_register_creates_org_admin_and_hashes_password(self):
        resp = self.register()
        self.assertEqual(resp.status_code, 201)
        self.assertIn("token", resp.data)
        self.assertEqual(resp.data["user"]["role"], Profile.ROLE_ADMIN)
        user = User.objects.get(username="alice")
        self.assertNotEqual(user.password, STRONG)           
        self.assertTrue(user.password.startswith("pbkdf2_"))
        self.assertTrue(user.check_password(STRONG))

    def test_new_organization_gets_sample_data_for_visualizations(self):
        response = self.register(language="bn")
        organization = Organization.objects.get(name="Test University")
        self.assertEqual(Profile.objects.get(user__username="alice").language, "bn")
        self.assertEqual(Item.objects.filter(organization=organization).count(), 5)
        self.assertEqual(Supplier.objects.filter(organization=organization).count(), 3)
        self.assertGreater(Transaction.objects.filter(organization=organization).count(), 50)
        self.assertEqual(SupplierPrice.objects.filter(item__organization=organization).count(), 90)
        self.assertEqual(response.status_code, 201)

    def test_weak_and_mismatched_passwords_rejected(self):
        self.assertEqual(self.register(password="12345678", password2="12345678").status_code, 400)
        self.assertEqual(self.register(password2="different-Passw0rd!").status_code, 400)

    def test_invalid_email_and_duplicates_rejected(self):
        self.assertEqual(self.register(email="not-an-email").status_code, 400)
        self.assertEqual(self.register().status_code, 201)
        self.assertEqual(self.register(organization_name="test university", username="bob",
                                       email="bob@example.com").status_code, 400)
        self.assertEqual(self.register(organization_name="Other Uni").status_code, 400)  

    def test_login_success_and_failure(self):
        self.register()
        ok = self.client.post("/api/auth/login/", {"username": "alice", "password": STRONG}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertIn("token", ok.data)
        bad = self.client.post("/api/auth/login/", {"username": "alice", "password": "wrong"}, format="json")
        self.assertEqual(bad.status_code, 401)
        missing = self.client.post("/api/auth/login/", {"username": "alice"}, format="json")
        self.assertEqual(missing.status_code, 400)

    def test_me_requires_token(self):
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        token = self.register().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

    def test_cloudflare_quick_tunnel_hostname_is_accepted(self):
        response = self.client.get(
            "/api/auth/me/",
            HTTP_HOST="random-tunnel-name.trycloudflare.com",
        )
        self.assertEqual(response.status_code, 401)

    def test_admin_can_add_staff_only_in_own_org(self):
        token = self.register().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        resp = self.client.post("/api/auth/users/", {
            "username": "store1", "email": "s1@example.com", "password": STRONG,
            "role": Profile.ROLE_INVENTORY,
        }, format="json")
        self.assertEqual(resp.status_code, 201)
        self.assertEqual(Organization.objects.get(name="Test University").members.count(), 2)

    def test_admin_font_choice_applies_to_members_and_only_admin_can_change_it(self):
        token = self.register().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        changed = self.client.patch(
            "/api/auth/organization/preferences/",
            {"font_family": "manrope"},
            format="json",
        )
        self.assertEqual(changed.status_code, 200)
        self.assertEqual(changed.data["font_family"], "manrope")
        self.assertEqual(self.client.get("/api/auth/me/").data["organization"]["font_family"], "manrope")

        organization = Organization.objects.get(name="Test University")
        member = User.objects.create_user("staff", "staff@example.com", STRONG)
        Profile.objects.create(user=member, organization=organization, role=Profile.ROLE_INVENTORY)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {Token.objects.create(user=member).key}")
        self.assertEqual(self.client.get("/api/auth/me/").data["organization"]["font_family"], "manrope")
        denied = self.client.patch(
            "/api/auth/organization/preferences/",
            {"font_family": "nunito_sans"},
            format="json",
        )
        self.assertEqual(denied.status_code, 403)
        organization.refresh_from_db()
        self.assertEqual(organization.font_family, "manrope")

    def test_organization_font_choice_must_be_supported(self):
        token = self.register().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        response = self.client.patch(
            "/api/auth/organization/preferences/",
            {"font_family": "comic_sans"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_profile_update_changes_display_name_and_rotates_token_after_password_change(self):
        response = self.register()
        old_token = response.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {old_token}")
        updated = self.client.patch("/api/auth/me/", {
            "display_name": "Alice Example",
            "theme": "dark",
            "language": "bn",
            "current_password": STRONG,
            "new_password": "N3w!Secure-Pa55word",
            "confirm_password": "N3w!Secure-Pa55word",
        }, format="json")
        self.assertEqual(updated.status_code, 200)
        self.assertEqual(updated.data["user"]["display_name"], "Alice Example")
        self.assertEqual(updated.data["user"]["theme"], "dark")
        self.assertEqual(updated.data["user"]["language"], "bn")
        self.assertNotEqual(updated.data["token"], old_token)

        self.client.credentials(HTTP_AUTHORIZATION=f"Token {old_token}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 401)
        login = self.client.post("/api/auth/login/", {
            "username": "alice", "password": "N3w!Secure-Pa55word",
        }, format="json")
        self.assertEqual(login.status_code, 200)

    def test_profile_rejects_mismatched_password_and_invalid_avatar(self):
        token = self.register().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        mismatch = self.client.patch("/api/auth/me/", {
            "current_password": STRONG,
            "new_password": "N3w!Secure-Pa55word",
            "confirm_password": "different",
        }, format="json")
        self.assertEqual(mismatch.status_code, 400)
        invalid_avatar = self.client.patch("/api/auth/me/", {
            "avatar": "data:image/png;base64,Zm9v",
        }, format="json")
        self.assertEqual(invalid_avatar.status_code, 400)

    def test_role_permissions_are_organization_scoped_and_enforced(self):
        admin_token = self.register().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {admin_token}")
        self.client.post("/api/auth/users/", {
            "username": "stockuser", "email": "stock@example.com", "password": STRONG,
            "role": Profile.ROLE_INVENTORY,
        }, format="json")
        other_org = Organization.objects.create(name="Other University")
        other_user = User.objects.create_user("otherstock", "other@example.com", STRONG)
        Profile.objects.create(user=other_user, organization=other_org, role=Profile.ROLE_INVENTORY)

        role_data = self.client.get("/api/auth/roles/permissions/")
        roles = role_data.data["roles"]
        inventory_role = next(entry for entry in roles if entry["role"] == Profile.ROLE_INVENTORY)
        self.assertEqual(set(inventory_role["permissions"]), set(DEFAULT_ROLE_PERMISSIONS[Profile.ROLE_INVENTORY]))
        inventory_role["permissions"] = ["inventory_view"]
        saved = self.client.patch("/api/auth/roles/permissions/", {"roles": roles}, format="json")
        self.assertEqual(saved.status_code, 200)
        self.assertEqual(
            self.client.patch(
                f"/api/auth/users/{other_user.id}/", {"role": Profile.ROLE_FINANCE}, format="json"
            ).status_code,
            404,
        )

        member_login = self.client.post("/api/auth/login/", {
            "username": "stockuser", "password": STRONG,
        }, format="json")
        member_token = member_login.data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {member_token}")
        self.assertEqual(self.client.get("/api/items/").status_code, 200)
        self.assertEqual(self.client.post("/api/items/", {"name": "Paper", "unit": "pcs"}, format="json").status_code, 403)
        other_login = self.client.post("/api/auth/login/", {
            "username": "otherstock", "password": STRONG,
        }, format="json")
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {other_login.data['token']}")
        self.assertEqual(self.client.post("/api/items/", {"name": "Books", "unit": "pcs"}, format="json").status_code, 201)

    def test_admin_cannot_demote_themselves(self):
        token = self.register().data["token"]
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {token}")
        user_id = User.objects.get(username="alice").id
        self_role = self.client.patch(
            f"/api/auth/users/{user_id}/", {"role": Profile.ROLE_FINANCE}, format="json"
        )
        self.assertEqual(self_role.status_code, 400)

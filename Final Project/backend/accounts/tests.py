from django.contrib.auth.models import User
from rest_framework.authtoken.models import Token

from intelligence.tests.helpers import PASSWORD, ApiTestCase, make_org, make_user


class RegistrationTests(ApiTestCase):
    def payload(self, **kw):
        data = {"organization_name": "North Campus Store", "username": "asif", "email": "asif@example.com",
                "password": PASSWORD, "display_name": "Asif", "demo_data": False}
        data.update(kw)
        return data

    def test_register_creates_admin_and_token(self):
        r = self.client.post("/api/auth/register/", self.payload(), format="json")
        self.assertEqual(r.status_code, 201, r.content)
        body = r.json()
        self.assertEqual(body["user"]["role"], "admin")
        self.assertIn("team", body["user"]["permissions"])
        user = User.objects.get(username="asif")
        self.assertNotEqual(user.password, PASSWORD)  # stored as a hash
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {body['token']}")
        self.assertEqual(self.client.get("/api/auth/me/").status_code, 200)

    def test_weak_and_duplicate_input_rejected(self):
        r = self.client.post("/api/auth/register/", self.payload(password="12345678"), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("password", r.json())
        self.client.post("/api/auth/register/", self.payload(), format="json")
        r = self.client.post("/api/auth/register/", self.payload(organization_name="Other"), format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("username", r.json())
        r = self.client.post("/api/auth/register/", self.payload(username="b", email="b@example.com"), format="json")
        self.assertIn("organization_name", r.json())

    def test_login_logout(self):
        org, user = make_org()
        r = self.client.post("/api/auth/login/", {"username": user.username, "password": "wrong-pass"}, format="json")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["detail"], "Invalid username or password.")
        r = self.client.post("/api/auth/login/", {"username": user.username, "password": PASSWORD}, format="json")
        self.assertEqual(r.status_code, 200)
        self.client.credentials(HTTP_AUTHORIZATION=f"Token {r.json()['token']}")
        self.assertEqual(self.client.post("/api/auth/logout/").status_code, 204)
        self.assertFalse(Token.objects.filter(user=user).exists())

    def test_endpoints_need_a_token(self):
        self.assertEqual(self.client.get("/api/items/").status_code, 401)
        self.assertEqual(self.client.get("/api/dashboard/").status_code, 401)


class RoleTests(ApiTestCase):
    def setUp(self):
        super().setUp()
        self.org, self.admin = make_org()

    def test_admin_adds_member_and_roles_are_enforced(self):
        self.login_as(self.admin)
        r = self.client.post("/api/auth/members/", {"username": "store1", "email": "s1@example.com",
                                                    "password": PASSWORD, "role": "procurement"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        officer = User.objects.get(username="store1")
        self.login_as(officer)
        self.assertEqual(self.client.get("/api/auth/members/").status_code, 403)
        self.assertEqual(self.client.get("/api/finance/").status_code, 403)
        self.assertEqual(self.client.get("/api/rfm/").status_code, 403)
        self.assertEqual(self.client.get("/api/items/").status_code, 200)

    def test_finance_role_cannot_edit_inventory(self):
        finance = make_user(self.org, "fin1", "finance")
        self.login_as(finance)
        self.assertEqual(self.client.get("/api/items/").status_code, 200)
        r = self.client.post("/api/items/", {"name": "Pen"}, format="json")
        self.assertEqual(r.status_code, 403)

    def test_last_admin_and_self_protection(self):
        self.login_as(self.admin)
        r = self.client.patch(f"/api/auth/members/{self.admin.id}/", {"role": "manager"}, format="json")
        self.assertEqual(r.status_code, 400)
        other = make_user(self.org, "admin2", "admin")
        r = self.client.patch(f"/api/auth/members/{other.id}/", {"role": "manager"}, format="json")
        self.assertEqual(r.status_code, 200)

    def test_members_of_other_orgs_are_hidden(self):
        _, stranger = make_org("Elsewhere", "stranger")
        self.login_as(self.admin)
        names = [m["username"] for m in self.client.get("/api/auth/members/").json()]
        self.assertNotIn("stranger", names)
        self.assertEqual(self.client.patch(f"/api/auth/members/{stranger.id}/", {"role": "finance"},
                                           format="json").status_code, 404)

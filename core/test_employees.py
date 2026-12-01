from django.contrib.auth import get_user_model
from django.test import Client, TestCase, override_settings

from .models import Membership, Tenant
from .seed import DEMO_PASSWORD, seed
from .tests import Base


class DemoAccountsTests(TestCase):
    def test_seed_only_creates_ceo_accounts(self):
        seed()
        self.assertEqual(set(Membership.objects.values_list("role", flat=True)), {Membership.MANAGER})


class EmployeePairingTests(Base):
    def setUp(self):
        super().setUp()
        self.ceo = self.client_for("ceo.tijolao")
        self.other_ceo = self.client_for("ceo.goldko")

    @override_settings(DEBUG=True)
    def test_login_page_lists_only_ceos_and_rejects_legacy_password(self):
        member = Membership.objects.get(user__username="bruna.tijolao")
        member.user.set_password(DEMO_PASSWORD)
        member.user.save(update_fields=["password"])
        browser = Client()
        page = browser.get("/entrar/")
        self.assertContains(page, 'data-user="ceo.tijolao"')
        self.assertNotContains(page, 'data-user="bruna.tijolao"')
        response = browser.post("/entrar/", {"username": member.user.username, "password": DEMO_PASSWORD})
        self.assertContains(response, "inválidos")
        self.assertEqual(browser.get("/api/state/").status_code, 401)

    def register(self, client, name="Ana", code="ABC1234"):
        return self.post(client, "/api/employees/", {"name": name, "code": code})

    def test_code_is_unique_by_company_and_normalized(self):
        response = self.register(self.ceo, code="abc1234")
        self.assertEqual(response.status_code, 201)
        self.assertEqual(response.json()["employee"]["code"], "ABC1234")
        user = get_user_model().objects.get(pk=response.json()["employee"]["id"])
        self.assertFalse(user.has_usable_password())
        self.assertEqual(self.register(self.ceo, "Outra pessoa").status_code, 409)
        self.assertEqual(self.register(self.other_ceo, "Rita").status_code, 201)
        self.assertEqual(self.register(self.ceo, code="AB-12").status_code, 400)
        self.assertEqual(self.register(self.client_for("vendedor.teste")).status_code, 403)
        names = [employee["name"] for employee in self.ceo.get("/api/employees/").json()["employees"]]
        self.assertIn("Ana", names)
        self.assertNotIn("Rita", names)

    def test_first_watch_shows_code_and_links_after_ceo_registers_it(self):
        watch = Client(enforce_csrf_checks=True)
        first = watch.get("/relogio/?empresa=tijolao")
        self.assertContains(first, "Usar código existente")
        suggested = first.context["suggested_code"]
        self.assertRegex(suggested, r"^[A-Z]{3}[0-9]{4}$")
        self.assertContains(watch.get("/relogio/?empresa=tijolao"), suggested)
        params = {"company": "tijolao", "action": "suggested", "csrfmiddlewaretoken": watch.cookies["csrftoken"].value}
        self.assertContains(watch.post("/relogio/", params), "Código não encontrado", status_code=400)
        self.assertEqual(self.register(self.ceo, code=suggested).status_code, 201)
        response = watch.post("/relogio/", params)
        self.assertRedirects(response, "/relogio/")
        self.assertContains(watch.get("/relogio/"), "Ana")
        self.assertNotContains(watch.get("/relogio/"), "Usar código existente")
        self.assertRedirects(watch.get("/painel/"), "/relogio/", fetch_redirect_response=False)
        self.assertEqual(watch.get("/api/employees/").status_code, 403)
        self.assertNotIn("code", watch.get("/api/state/").json()["me"])

    def test_existing_code_uses_selected_company(self):
        self.register(self.ceo, "Ana")
        self.register(self.other_ceo, "Rita")
        Tenant.objects.filter(slug="goldko").update(slug="GoldKo")
        watch = Client()
        self.assertContains(watch.post("/relogio/", {"company": "agro", "action": "existing", "code": "abc1234"}),
                            "Código não encontrado", status_code=400)
        self.assertRedirects(watch.post("/relogio/", {"company": "GoldKo", "action": "existing", "code": "abc1234"}), "/relogio/")
        self.assertEqual(watch.get("/api/state/").json()["me"]["name"], "Rita")

    def test_ceo_can_add_code_to_legacy_employee_once(self):
        employee = Membership.objects.get(user__username="bruna.tijolao")
        Membership.objects.filter(pk=employee.pk).update(employee_code=None)
        url = f"/api/employees/{employee.user_id}/code/"
        self.assertEqual(self.post(self.other_ceo, url, {"code": "ABC1234"}).status_code, 404)
        self.assertEqual(self.post(self.ceo, url, {"code": "ABC1234"}).status_code, 200)
        self.assertEqual(self.post(self.ceo, url, {"code": "XYZ5678"}).status_code, 409)
        employee.refresh_from_db()
        self.assertEqual(employee.employee_code, "ABC1234")
        self.assertTrue(employee.user.trainings.exists())

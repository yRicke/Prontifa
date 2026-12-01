from importlib import import_module
from types import SimpleNamespace

from django.apps import apps
from django.contrib.auth import get_user_model
from django.db import connection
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
        self.assertContains(first, 'class="watch-case pairing-case"')
        self.assertContains(first, "Código existente")
        self.assertNotContains(first, 'id="pairing-company"')
        self.assertNotContains(first, 'id="pairing-code"')
        self.assertNotContains(first, "Vincular este código")
        suggested = first.context["suggested_code"]
        self.assertRegex(suggested, r"^[A-Z]{3}[0-9]{4}$")
        self.assertContains(watch.get("/relogio/?empresa=tijolao"), suggested)
        self.assertFalse(watch.get(first.context["check_url"]).json()["ready"])
        self.assertEqual(self.register(self.ceo, code=suggested).status_code, 201)
        self.assertTrue(watch.get(first.context["check_url"]).json()["ready"])
        params = {"attempt": first.context["attempt"], "action": "suggested", "csrfmiddlewaretoken": watch.cookies["csrftoken"].value}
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
        agro = watch.get("/relogio/?empresa=agro").context["attempt"]
        self.assertContains(watch.post("/relogio/", {"company": "GoldKo", "action": "existing", "code": "abc1234", "attempt": agro}),
                            "Código não encontrado", status_code=400)
        goldko = watch.get("/relogio/?empresa=GoldKo").context["attempt"]
        self.assertRedirects(watch.post("/relogio/", {"action": "existing", "code": "abc1234", "attempt": goldko}), "/relogio/")
        self.assertEqual(watch.get("/api/state/").json()["me"]["name"], "Rita")

    def test_only_existing_mode_shows_code_field_and_new_code_replaces_suggestion(self):
        watch = Client()
        first = watch.get("/relogio/?empresa=tijolao")
        code = first.context["suggested_code"]
        form = watch.get("/relogio/?modo=existente")
        self.assertContains(form, 'id="pairing-code"')
        self.assertContains(form, "Salvar")
        self.assertContains(form, "Gerar novo código")
        self.assertNotContains(form, 'id="watch-suggested-code"')
        self.register(self.ceo, code=code)
        response = watch.post("/relogio/", {"action": "regenerate", "attempt": first.context["attempt"]}, follow=True)
        self.assertNotEqual(response.context["suggested_code"], code)
        self.assertNotContains(response, 'id="pairing-code"')
        self.assertFalse(watch.get(response.context["check_url"]).json()["ready"])
        self.assertTrue(watch.get(first.context["check_url"]).json()["expired"])
        self.assertEqual(watch.post("/relogio/", {"action": "suggested", "attempt": first.context["attempt"]}).status_code, 409)
        self.assertEqual(watch.get("/api/state/").status_code, 401)

    def test_loading_another_company_link_rotates_the_pairing_attempt(self):
        watch = Client()
        first = watch.get("/relogio/?empresa=tijolao").context
        second = watch.get("/relogio/?empresa=goldko").context
        self.assertNotEqual(first["suggested_code"], second["suggested_code"])
        self.assertTrue(watch.get(first["check_url"]).json()["expired"])
        self.assertEqual(watch.post("/relogio/", {"action": "existing", "code": "GLD1001", "attempt": first["attempt"]}).status_code, 409)

    def test_without_company_link_only_an_unambiguous_existing_code_can_pair(self):
        self.register(self.ceo, "Ana")
        self.register(self.other_ceo, "Rita")
        self.register(self.ceo, "Carla", "CAR8197")
        watch = Client()
        form = watch.get("/relogio/?modo=existente")
        data = {"action": "existing", "code": "ABC1234", "attempt": form.context["attempt"]}
        self.assertContains(watch.post("/relogio/", data), "link enviado pelo CEO", status_code=400)
        data["code"] = "CAR8197"
        self.assertRedirects(watch.post("/relogio/", data), "/relogio/")
        self.assertEqual(watch.get("/api/state/").json()["me"]["name"], "Carla")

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

    def test_backfill_preserves_registered_codes_and_generates_missing_ones(self):
        team = Membership.objects.filter(tenant__slug="tijolao", role=Membership.SELLER)
        team.filter(user__username="bruna.tijolao").update(employee_code=None)
        team.filter(user__username="caio.tijolao").update(employee_code="")
        backfill = import_module("core.migrations.0004_generate_employee_codes")
        backfill.generate_missing_codes(apps, SimpleNamespace(connection=connection))

        codes = dict(team.values_list("user__username", "employee_code"))
        self.assertEqual(codes["vendedor.teste"], "VEN1001")
        self.assertRegex(codes["bruna.tijolao"], r"^[A-Z]{3}[0-9]{4}$")
        self.assertRegex(codes["caio.tijolao"], r"^[A-Z]{3}[0-9]{4}$")
        self.assertEqual(len(codes), len(set(codes.values())))

    def test_ceo_opens_clean_watch_and_keeps_separate_session(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.User.objects.get(username="ceo.tijolao"))
        panel = browser.get("/painel/")
        ceo_token = browser.cookies["csrftoken"].value
        smartwatch = "/relogio/simulador_smartwatch/"
        self.assertContains(panel, f"{smartwatch}?novo=1&amp;empresa=tijolao")
        self.assertRedirects(browser.get("/relogio/simulador/?novo=1&empresa=tijolao"),
                             f"{smartwatch}?novo=1&empresa=tijolao", fetch_redirect_response=False)
        entry = f"{smartwatch}?novo=1&empresa=tijolao"
        initial = browser.get(entry, follow=True)
        self.assertContains(initial, "Código existente")
        self.assertNotContains(initial, 'id="pairing-code"')
        self.assertEqual(browser.get(f"{smartwatch}api/state/").status_code, 401)
        suggested = initial.context["suggested_code"]
        self.assertEqual(browser.cookies["csrftoken"].value, ceo_token)
        employee = self.register(self.ceo, "Ana").json()["employee"]
        sim_token = browser.cookies["watch_csrftoken"].value
        response = browser.post(smartwatch, {"action": "existing", "code": "ABC1234", "attempt": initial.context["attempt"],
                                             "csrfmiddlewaretoken": sim_token})
        self.assertRedirects(response, smartwatch)
        self.assertEqual(browser.get(f"{smartwatch}api/state/").json()["me"]["name"], "Ana")
        self.assertEqual(browser.get("/api/state/").json()["me"]["role"], Membership.MANAGER)
        self.assertEqual(browser.cookies["csrftoken"].value, ceo_token)
        mission = browser.post("/api/missions/", {
            "idempotency_key": "test-sim-watch", "title": "Conferir prateleira", "assignee_id": employee["id"],
        }, content_type="application/json", HTTP_X_CSRFTOKEN=ceo_token).json()["mission"]
        action = f"{smartwatch}api/missions/{mission['id']}/accept/"
        self.assertEqual(browser.post(action, {}, content_type="application/json", HTTP_X_CSRFTOKEN=ceo_token).status_code, 403)
        sim_token = browser.cookies["watch_csrftoken"].value
        self.assertEqual(browser.post(action, {}, content_type="application/json", HTTP_X_CSRFTOKEN=sim_token).status_code, 200)
        next_watch = browser.get(entry, follow=True)
        self.assertNotEqual(next_watch.context["suggested_code"], suggested)
        self.assertEqual(browser.get(f"{smartwatch}api/state/").status_code, 401)
        self.assertEqual(browser.get("/painel/").status_code, 200)

    def test_generic_simulator_pairs_and_signs_out_independently_of_smartwatch(self):
        browser = Client(enforce_csrf_checks=True)
        browser.force_login(self.User.objects.get(username="ceo.tijolao"))
        self.register(self.ceo, "Ana")
        smartwatch = "/relogio/simulador_smartwatch/"
        generic = "/relogio/simulador_generico/"
        existing_code = "?modo=existente&empresa=tijolao"
        self.assertContains(browser.get("/painel/"), f"{generic}?novo=1&amp;empresa=tijolao")
        watch_pairing = browser.get(smartwatch + existing_code)
        page = browser.get(generic + existing_code)
        self.assertNotContains(page, 'class="strap')
        self.assertNotContains(page, 'class="crown')
        self.assertContains(page, 'class="simulator-content pairing-content"')
        self.assertContains(page, f'action="{generic}"')

        def pair(path, pairing, cookie):
            return browser.post(path, {"action": "existing", "code": "ABC1234",
                                       "attempt": pairing.context["attempt"],
                                       "csrfmiddlewaretoken": browser.cookies[cookie].value})

        self.assertRedirects(pair(smartwatch, watch_pairing, "watch_csrftoken"), smartwatch)
        self.assertEqual(browser.get(generic + "api/state/").status_code, 401)
        self.assertRedirects(pair(generic, page, "generic_watch_csrftoken"), generic)
        app = browser.get(generic)
        self.assertNotContains(app, 'class="watch-case')
        for screen in ("tasks", "chat", "tests", "record"):
            self.assertContains(app, f'data-screen="{screen}"')
        self.assertEqual(browser.get(generic + "api/state/").json()["me"]["name"], "Ana")

        signed_out = browser.post(generic + "sair/", {"csrfmiddlewaretoken": browser.cookies["generic_watch_csrftoken"].value})
        self.assertRedirects(signed_out, generic + "?empresa=tijolao")
        self.assertEqual(browser.get(generic + "api/state/").status_code, 401)
        self.assertEqual(browser.get(smartwatch + "api/state/").json()["me"]["name"], "Ana")
        self.assertEqual(browser.get("/painel/").status_code, 200)

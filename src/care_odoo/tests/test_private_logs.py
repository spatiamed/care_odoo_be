import base64
from unittest import mock

import requests
from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from care_odoo import tasks
from care_odoo.connector.connector import OdooConnector
from care_odoo.tests.test_connector import odoo_answer

PATIENT = {"partner_data": {"name": "Asha Example", "phone": "+919999900009"}}
REQUEST = "care_odoo.connector.connector.requests.request"


class PrivateLogTests(SimpleTestCase):
    """Neither the Odoo login nor patient details may reach the logs."""

    def logged(self, **answer):
        with (
            mock.patch("care_odoo.connector.connector.plugin_settings") as settings,
            mock.patch(REQUEST, **answer),
            self.assertLogs("care_odoo", "DEBUG") as logs,
        ):
            settings.CARE_ODOO_USERNAME, settings.CARE_ODOO_PASSWORD = "care-api", "not-a-real-password"
            try:
                OdooConnector.call_api("api/account/move", PATIENT)
            except ValidationError:
                pass
        return "\n".join(logs.output)

    def assert_private(self, text):
        login = base64.b64encode(b"care-api:not-a-real-password").decode()
        for secret in ("Authorization", login, "not-a-real-password", "Asha Example", "9999900009"):
            self.assertNotIn(secret, text)
        self.assertIn("api/account/move", text)

    def test_success(self):
        answer = odoo_answer(body=PATIENT)
        answer.text = str(PATIENT)
        self.assert_private(self.logged(return_value=answer))

    def test_refusal(self):
        self.assert_private(self.logged(return_value=odoo_answer(400, {"message": "bad phone +919999900009"})))

    def test_broken_connection(self):
        self.assert_private(self.logged(side_effect=requests.exceptions.ConnectionError("Asha Example")))

    def test_unreadable_answer(self):
        answer = odoo_answer()
        answer.json.side_effect = requests.exceptions.JSONDecodeError("Asha Example", "doc", 0)
        self.assert_private(self.logged(return_value=answer))


class CleanupTaskPrivacyTests(SimpleTestCase):
    """Celery logs what a task returns, and Odoo's answer to a clean-up names the patient."""

    TASKS = (
        ("payment_reconciliation.PaymentReconciliation", tasks.verify_payment_exists_or_cleanup),
        ("invoice.Invoice", tasks.verify_invoice_exists_or_cleanup),
    )

    def test_neither_result_nor_logs_name_the_patient(self):
        for model, task in self.TASKS:
            for answer in ({"return_value": {"partner": "Asha Example"}}, {"side_effect": ValidationError("Asha Example")}):
                with (
                    self.subTest(model=model, answer=answer),
                    mock.patch(f"care.emr.models.{model}") as records,
                    mock.patch.object(tasks.OdooConnector, "call_api", **answer) as call_api,
                    self.assertLogs("care_odoo.tasks", "DEBUG") as logs,
                ):
                    records.objects.filter.return_value.exists.return_value = False
                    try:
                        result = task.run("record-id")
                    except ValidationError:
                        result = None  # raised again so that Celery retries
                    call_api.assert_called_once()
                    self.assertNotIn("Asha Example", str(result) + "\n".join(logs.output))

from unittest import mock

from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from care_odoo.resources.account_move_payment import payment as module


class PaymentCounterTests(SimpleTestCase):
    def test_a_payment_without_a_counter_is_refused_clearly(self):
        paid = mock.Mock(issuer_type="patient", location=None)
        with (
            mock.patch.object(module, "PaymentReconciliation") as model,
            mock.patch.object(module.OdooConnector, "call_api") as call_api,
            self.assertRaisesMessage(ValidationError, "Choose the billing counter"),
        ):
            model.objects.select_related.return_value.get.return_value = paid
            module.OdooPaymentResource().sync_payment_to_odoo_api("payment-id")
        call_api.assert_not_called()

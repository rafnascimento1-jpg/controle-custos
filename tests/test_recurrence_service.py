import unittest
from datetime import date

from src.recurrence_service import (
    ajustar_valor_recorrencia,
    cancelar_recorrencia,
    criar_recorrencia,
    pausar_recorrencia,
    retomar_recorrencia,
    sincronizar_recorrencias,
)
from src.utils import somar_meses


class RecurrenceServiceTests(unittest.TestCase):
    def setUp(self):
        self.data = {"lancamentos": [], "recorrencias": []}

    def _create(self, quantity=12, start="2026-01", amount=14.99):
        return criar_recorrencia(
            self.data,
            descricao="Streaming",
            valor_mensal=amount,
            mes_inicio=start,
            quantidade_meses=quantity,
            forma_pagamento="Crédito",
            categoria="Assinaturas",
            pessoa="Ana",
            pagador="Ana",
            classificacao="Essencial",
        )

    def test_generates_exact_monthly_amount_and_is_idempotent(self):
        self._create()

        self.assertTrue(sincronizar_recorrencias(self.data, "2026-01"))
        self.assertEqual(len(self.data["lancamentos"]), 12)
        self.assertEqual(
            {item["valor"] for item in self.data["lancamentos"]},
            {14.99},
        )
        self.assertFalse(sincronizar_recorrencias(self.data, "2026-12"))
        self.assertEqual(
            len({(item["recorrencia_id"], item["mes_referencia"])
                 for item in self.data["lancamentos"]}),
            12,
        )

    def test_continuous_subscription_extends_through_selected_month(self):
        self._create(quantity=None, start="2026-01")

        self.assertTrue(sincronizar_recorrencias(self.data, "2026-03"))
        self.assertEqual(
            [item["mes_referencia"] for item in self.data["lancamentos"]],
            ["2026-01", "2026-02", "2026-03"],
        )
        self.assertTrue(sincronizar_recorrencias(self.data, "2026-04"))
        self.assertEqual(len(self.data["lancamentos"]), 4)

    def test_pause_resume_and_cancel_only_remove_future_occurrences(self):
        atual = date.today().replace(day=1)
        proximo = somar_meses(atual, 1).strftime("%Y-%m")
        depois = somar_meses(atual, 2).strftime("%Y-%m")
        cancelamento = somar_meses(atual, 3).strftime("%Y-%m")
        recorrencia = self._create(
            quantity=None,
            start=somar_meses(atual, -1).strftime("%Y-%m"),
        )
        sincronizar_recorrencias(self.data, depois)

        pausar_recorrencia(self.data, recorrencia["id"], proximo)
        self.assertTrue(sincronizar_recorrencias(self.data, depois))
        meses_apos_pausa = {
            item["mes_referencia"] for item in self.data["lancamentos"]
        }
        self.assertNotIn(proximo, meses_apos_pausa)
        self.assertNotIn(depois, meses_apos_pausa)
        self.assertIn(atual.strftime("%Y-%m"), meses_apos_pausa)

        retomar_recorrencia(self.data, recorrencia["id"], depois)
        sincronizar_recorrencias(self.data, depois)
        self.assertIn(
            depois,
            {item["mes_referencia"] for item in self.data["lancamentos"]},
        )
        self.assertNotIn(
            proximo,
            {item["mes_referencia"] for item in self.data["lancamentos"]},
        )

        cancelar_recorrencia(self.data, recorrencia["id"], cancelamento)
        sincronizar_recorrencias(self.data, cancelamento)
        self.assertNotIn(
            cancelamento,
            {item["mes_referencia"] for item in self.data["lancamentos"]},
        )

    def test_price_adjustment_changes_future_but_not_historical_entries(self):
        atual = date.today().replace(day=1)
        mes_anterior = somar_meses(atual, -1).strftime("%Y-%m")
        mes_reajuste = somar_meses(atual, 1).strftime("%Y-%m")
        recorrencia = self._create(
            quantity=4,
            start=mes_anterior,
            amount=10.0,
        )
        sincronizar_recorrencias(self.data, mes_anterior)

        ajustar_valor_recorrencia(
            self.data, recorrencia["id"], mes_reajuste, 12.5
        )
        sincronizar_recorrencias(self.data, mes_reajuste)

        valores = {
            item["mes_referencia"]: item["valor"]
            for item in self.data["lancamentos"]
        }
        self.assertEqual(valores[mes_anterior], 10.0)
        self.assertEqual(valores[atual.strftime("%Y-%m")], 10.0)
        self.assertEqual(valores[mes_reajuste], 12.5)

    def test_duplicate_subscription_and_invalid_start_are_rejected(self):
        self._create()
        with self.assertRaisesRegex(ValueError, "Já existe"):
            self._create()
        with self.assertRaisesRegex(ValueError, "Já existe"):
            self._create(start="2026-02")
        with self.assertRaises(ValueError):
            self._create(start="2026-13")

    def test_existing_matching_launch_is_not_duplicated(self):
        self.data["lancamentos"].append(
            {
                "id": "manual",
                "data": "2026-01-01",
                "mes_referencia": "2026-01",
                "tipo": "despesa",
                "valor": 12.99,
                "descricao": "Streaming",
                "categoria": "Assinaturas",
                "forma_pagamento": "Crédito",
                "pessoa": "Ana",
            }
        )
        self._create(quantity=2)

        sincronizar_recorrencias(self.data, "2026-02")

        self.assertEqual(len(self.data["lancamentos"]), 2)
        self.assertEqual(
            [item["mes_referencia"] for item in self.data["lancamentos"]],
            ["2026-01", "2026-02"],
        )
        self.assertEqual(self.data["lancamentos"][0]["valor"], 12.99)

    def test_existing_current_month_launch_is_linked_to_recurrence(self):
        mes_atual = date.today().strftime("%Y-%m")
        self.data["lancamentos"].append(
            {
                "id": "manual",
                "data": f"{mes_atual}-01",
                "mes_referencia": mes_atual,
                "tipo": "despesa",
                "valor": 12.99,
                "descricao": "Streaming",
                "categoria": "Assinaturas",
                "forma_pagamento": "Crédito",
                "pessoa": "Ana",
            }
        )
        recorrencia = self._create(
            quantity=1,
            start=mes_atual,
        )

        self.assertTrue(sincronizar_recorrencias(self.data, mes_atual))
        self.assertEqual(len(self.data["lancamentos"]), 1)
        self.assertEqual(
            self.data["lancamentos"][0]["recorrencia_id"], recorrencia["id"]
        )
        self.assertTrue(self.data["lancamentos"][0]["eh_recorrencia"])
        self.assertEqual(self.data["lancamentos"][0]["valor"], 14.99)


if __name__ == "__main__":
    unittest.main()

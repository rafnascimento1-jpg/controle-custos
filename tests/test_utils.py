import unittest
from datetime import date

import pandas as pd

from src.utils import (
    calcular_balanco_parcelas_cartao,
    calcular_impacto_parcelas_mes,
    classificar_contrato,
    eh_primeira_parcela,
    lancamentos_df,
)


class LancamentosDataFrameTests(unittest.TestCase):
    def test_parcel_columns_exist_when_no_installments_are_registered(self):
        df = lancamentos_df({"lancamentos": [{"id": "avista", "valor": 10}]})

        self.assertIn("parcela_atual", df.columns)
        self.assertIn("total_parcelas", df.columns)
        self.assertIn("grupo_parcela", df.columns)
        self.assertIsNone(df.loc[0, "parcela_atual"])
        self.assertIsNone(df.loc[0, "total_parcelas"])
        self.assertIsNone(df.loc[0, "grupo_parcela"])

    def test_empty_dataframe_includes_installment_columns(self):
        df = lancamentos_df({"lancamentos": []})

        self.assertIn("parcela_atual", df.columns)
        self.assertIn("total_parcelas", df.columns)
        self.assertIn("grupo_parcela", df.columns)

    def test_month_reference_uses_date_when_missing_and_preserves_explicit_month(self):
        dados = {
            "lancamentos": [
                {
                    "id": "fallback",
                    "data": "2026-03-15",
                    "valor": 10.0,
                    "mes_referencia": "",
                },
                {
                    "id": "explicit",
                    "data": "2026-04-15",
                    "valor": 20.0,
                    "mes_referencia": "2026-02",
                },
            ]
        }

        df = lancamentos_df(dados)

        meses = df.set_index("id")["mes_referencia"].to_dict()
        self.assertEqual(meses["fallback"], "2026-03")
        self.assertEqual(meses["explicit"], "2026-02")


class FirstInstallmentTests(unittest.TestCase):
    def test_only_first_installment_of_multi_installment_purchase_is_new(self):
        self.assertTrue(
            eh_primeira_parcela(
                {"eh_parcela": True, "parcela_atual": 1, "total_parcelas": 3}
            )
        )
        self.assertFalse(
            eh_primeira_parcela(
                {"eh_parcela": True, "parcela_atual": 2, "total_parcelas": 3}
            )
        )
        self.assertFalse(
            eh_primeira_parcela(
                {"eh_parcela": True, "parcela_atual": 1, "total_parcelas": 1}
            )
        )

    def test_missing_installment_values_and_non_installments_are_not_new(self):
        self.assertFalse(eh_primeira_parcela({"eh_parcela": False}))
        self.assertFalse(eh_primeira_parcela({"eh_parcela": True}))


class CreditCardInstallmentBalanceTests(unittest.TestCase):
    def test_balance_counts_only_credit_expenses_for_the_requested_month(self):
        df = lancamentos_df({"lancamentos": [
            {
                "tipo": "Despesa", "forma_pagamento": "CRÉDITO",
                "mes_referencia": "2026-03", "valor": 40,
                "eh_parcela": True, "parcela_atual": 3, "total_parcelas": 3,
            },
            {
                "tipo": "despesa", "forma_pagamento": "crédito",
                "mes_referencia": "2026-03", "valor": 25,
                "eh_parcela": True, "parcela_atual": 1, "total_parcelas": 4,
            },
            {
                "tipo": "despesa", "forma_pagamento": "débito",
                "mes_referencia": "2026-03", "valor": 100,
                "eh_parcela": True, "parcela_atual": 4, "total_parcelas": 4,
            },
            {
                "tipo": "despesa", "forma_pagamento": "crédito",
                "mes_referencia": "2026-02", "valor": 200,
                "eh_parcela": True, "parcela_atual": 1, "total_parcelas": 2,
            },
        ]})

        self.assertEqual(
            calcular_balanco_parcelas_cartao(df, "2026-03"),
            {
                "total_liberado": 40.0,
                "total_novas_parcelas": 25.0,
                "saldo_parcelas": 15.0,
            },
        )

    def test_empty_month_has_zero_totals(self):
        df = lancamentos_df({"lancamentos": []})

        self.assertEqual(
            calcular_balanco_parcelas_cartao(df, "2026-03"),
            {
                "total_liberado": 0.0,
                "total_novas_parcelas": 0.0,
                "saldo_parcelas": 0.0,
            },
        )

    def test_missing_dataframe_or_value_column_has_zero_totals(self):
        resultado_esperado = {
            "total_liberado": 0.0,
            "total_novas_parcelas": 0.0,
            "saldo_parcelas": 0.0,
        }

        self.assertEqual(calcular_balanco_parcelas_cartao(None, "2026-03"),
                         resultado_esperado)
        self.assertEqual(
            calcular_balanco_parcelas_cartao(pd.DataFrame(), "2026-03"),
            resultado_esperado,
        )
        self.assertEqual(
            calcular_balanco_parcelas_cartao(
                pd.DataFrame({"tipo": ["despesa"]}), "2026-03"
            ),
            resultado_esperado,
        )

    def test_missing_installment_columns_are_treated_as_not_installments(self):
        df = pd.DataFrame({
            "tipo": ["despesa"],
            "forma_pagamento": ["crédito"],
            "mes_referencia": ["2026-03"],
            "valor": [25.0],
        })

        self.assertEqual(
            calcular_balanco_parcelas_cartao(df, "2026-03"),
            {
                "total_liberado": 0.0,
                "total_novas_parcelas": 0.0,
                "saldo_parcelas": 0.0,
            },
        )

    def test_month_without_credit_card_expenses_has_zero_totals(self):
        df = pd.DataFrame({
            "tipo": ["despesa"],
            "forma_pagamento": ["débito"],
            "mes_referencia": ["2026-03"],
            "valor": [25.0],
        })

        self.assertEqual(
            calcular_balanco_parcelas_cartao(df, "2026-03"),
            {
                "total_liberado": 0.0,
                "total_novas_parcelas": 0.0,
                "saldo_parcelas": 0.0,
            },
        )


class CreditCardInstallmentMonthlyImpactTests(unittest.TestCase):
    def test_release_from_previous_month_and_new_installment_in_current_month(self):
        df = lancamentos_df({"lancamentos": [
            {
                "tipo": "despesa", "forma_pagamento": "crédito",
                "mes_referencia": "2026-02", "valor": 50.0,
                "eh_parcela": True, "parcela_atual": 3, "total_parcelas": 3,
            },
            {
                "tipo": "despesa", "forma_pagamento": "crédito",
                "mes_referencia": "2026-03", "valor": 20.0,
                "eh_parcela": True, "parcela_atual": 1, "total_parcelas": 4,
            },
            {
                "tipo": "despesa", "forma_pagamento": "crédito",
                "mes_referencia": "2026-03", "valor": 90.0,
                "eh_parcela": True, "parcela_atual": 4, "total_parcelas": 4,
            },
        ]})

        self.assertEqual(
            calcular_impacto_parcelas_mes(df, "2026-03"),
            {
                "liberado_no_mes": 50.0,
                "novas_no_mes": 20.0,
                "balanco_liquido": 30.0,
            },
        )

    def test_empty_dataframe_returns_zero_impact(self):
        impacto_zerado = {
            "liberado_no_mes": 0.0,
            "novas_no_mes": 0.0,
            "balanco_liquido": 0.0,
        }

        self.assertEqual(
            calcular_impacto_parcelas_mes(
                lancamentos_df({"lancamentos": []}), "2026-03"
            ),
            impacto_zerado,
        )
        self.assertEqual(
            calcular_impacto_parcelas_mes(None, "2026-03"),
            impacto_zerado,
        )


class ContratoClassificationTests(unittest.TestCase):
    def test_contract_status_uses_vencimento_and_renegotiation_window(self):
        hoje = date(2026, 1, 1)

        self.assertEqual(
            classificar_contrato(
                {"vencimento": "2025-12-31", "antecedencia_dias": 30},
                hoje,
            ),
            "vencido",
        )
        self.assertEqual(
            classificar_contrato(
                {"vencimento": "2026-01-31", "antecedencia_dias": 30},
                hoje,
            ),
            "renegociar_agora",
        )
        self.assertEqual(
            classificar_contrato(
                {"vencimento": "2026-02-15", "antecedencia_dias": 30},
                hoje,
            ),
            "proximo",
        )
        self.assertEqual(
            classificar_contrato(
                {"vencimento": "2026-02-16", "antecedencia_dias": 30},
                hoje,
            ),
            "em_dia",
        )

    def test_contract_with_invalid_date_is_not_classified(self):
        self.assertEqual(
            classificar_contrato(
                {"vencimento": "", "antecedencia_dias": 30},
                date(2026, 1, 1),
            ),
            "invalido",
        )


if __name__ == "__main__":
    unittest.main()

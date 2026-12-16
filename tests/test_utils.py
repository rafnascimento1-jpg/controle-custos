import unittest
from datetime import date

from src.utils import (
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

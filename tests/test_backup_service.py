import json
import unittest
from io import BytesIO

from openpyxl import load_workbook

from src.backup_service import (
    gerar_excel_backup_mensal,
    gerar_json_backup_completo,
)


class MonthlyBackupTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "lancamentos": [
                {
                    "id": "current",
                    "data": "2026-12-10",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 125.5,
                    "descricao": "=SUM(A1:A2)",
                },
                {
                    "id": "other-month",
                    "data": "2027-01-10",
                    "mes_referencia": "2027-01",
                    "tipo": "despesa",
                    "valor": 50,
                },
            ],
            "rendas": {"2026-12": {"Ana": 3200}},
            "metas": {"2026-12": {"despesa_total": 2500}},
            "orcamentos": {"Alimentação": 600},
            "categorias": ["Alimentação"],
            "acertos": [
                {"mes": "2026-12", "status": "Pendente", "valor": 200},
            ],
            "contratos": [{"empresa": "Fornecedor"}],
            "dividas": [{"pessoa": "Ana", "valor_total": 1000}],
            "financiamentos": [],
        }

    def test_excel_contains_monthly_data_and_obligation_snapshots(self):
        workbook = load_workbook(
            BytesIO(gerar_excel_backup_mensal(self.data, "2026-12"))
        )

        self.assertEqual(
            workbook.sheetnames,
            [
                "Resumo_Mensal",
                "Lancamentos",
                "Rendas",
                "Orcamentos_Metas",
                "Acertos",
                "Contratos",
                "Emprestimos",
            ],
        )
        lancamentos = workbook["Lancamentos"]
        self.assertEqual(lancamentos.max_row, 2)
        self.assertEqual(lancamentos["F2"].value, "'=SUM(A1:A2)")
        self.assertEqual(workbook["Resumo_Mensal"]["B4"].value, 125.5)

    def test_json_backup_includes_all_workspace_months(self):
        decoded = json.loads(gerar_json_backup_completo(self.data))

        self.assertEqual(len(decoded["lancamentos"]), 2)
        self.assertIn("2026-12", decoded["rendas"])
        self.assertEqual(decoded["contratos"], [{"empresa": "Fornecedor"}])

    def test_excel_rejects_invalid_month(self):
        with self.assertRaises(ValueError):
            gerar_excel_backup_mensal(self.data, "2026-13")

    def test_excel_includes_financing_snapshot_when_present(self):
        self.data["financiamentos"] = [{"pessoa": "Rui", "valor_total": 5000}]
        workbook = load_workbook(
            BytesIO(gerar_excel_backup_mensal(self.data, "2026-12"))
        )

        self.assertIn("Financiamentos", workbook.sheetnames)
        self.assertEqual(workbook["Financiamentos"]["A2"].value, "Rui")


if __name__ == "__main__":
    unittest.main()

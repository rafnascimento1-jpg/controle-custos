import unittest
from datetime import date
from decimal import Decimal

from src.weekly_summary import (
    build_weekly_summary,
    effective_date,
    find_existing_issue,
    issue_marker,
    issue_title,
    previous_week,
    render_markdown,
    week_containing,
)


class WeeklySummaryTests(unittest.TestCase):
    def setUp(self):
        self.week_start = date(2026, 12, 14)  # segunda-feira
        self.data = {
            "lancamentos": [
                {
                    "data": "2026-12-14",
                    "mes_referencia": "2026-12",
                    "tipo": "receita",
                    "valor": 1000,
                    "categoria": "Salário",
                    "pessoa": "Ana",
                    "descricao": "Nao deve aparecer",
                },
                {
                    "data": "2026-12-20",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 200,
                    "categoria": "Moradia",
                    "pessoa": "Ana",
                    "descricao": "Descricao secreta",
                },
                {
                    "data": "2026-12-15",
                    "mes_referencia": "2026-12",
                    "tipo": "Despesa",
                    "valor": "50.25",
                    "categoria": "Alimentação",
                    "pessoa": "Rui",
                },
                # Crédito: pesa na fatura de janeiro, não na semana da compra.
                {
                    "data": "2026-12-18",
                    "mes_referencia": "2027-01",
                    "tipo": "despesa",
                    "valor": 300,
                    "categoria": "Compras",
                    "pessoa": "Ana",
                },
                # Semana anterior.
                {
                    "data": "2026-12-07",
                    "mes_referencia": "2026-12",
                    "tipo": "receita",
                    "valor": 500,
                    "categoria": "Salário",
                    "pessoa": "Ana",
                },
                {
                    "data": "2026-12-13",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 100,
                    "categoria": "Moradia",
                    "pessoa": "Rui",
                },
                # Próximos 7 dias.
                {
                    "data": "2026-12-22",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 80,
                    "categoria": "Contas",
                    "pessoa": "Ana",
                },
                # Inválidos: ignorados sem derrubar o resumo.
                {"data": "ontem", "tipo": "despesa", "valor": 10},
                {"data": "2026-12-15", "tipo": "despesa", "valor": "abc"},
                {"data": "2026-12-15", "tipo": "transferencia", "valor": 10},
                {"data": "2026-12-15", "tipo": "despesa", "valor": -5},
            ],
            "contratos": [
                {"empresa": "Fornecedor", "valor": 150, "vencimento": "2026-12-23"},
                {"empresa": "Outro", "valor": 999, "vencimento": "2027-02-01"},
                {"empresa": "Sem data", "valor": 10, "vencimento": "invalido"},
            ],
            "financiamentos": [
                {"valor_parcela": 900, "prazo": 12, "pagas": 10},
                {"valor_parcela": 500, "prazo": 12, "pagas": 12},
            ],
            "dividas": [
                {"valor_parcela": 250, "prazo": 4, "recebidas": 2},
                {"valor_parcela": 100, "prazo": 4, "recebidas": 4},
            ],
            "acertos": [
                {"status": "Pendente", "valor": 120},
                {"status": "Transferido", "valor": 999},
            ],
        }

    def test_week_boundaries(self):
        self.assertEqual(
            week_containing(date(2026, 12, 20)),
            (date(2026, 12, 14), date(2026, 12, 20)),
        )
        # Segunda de manhã resume a semana que acabou de fechar.
        self.assertEqual(
            previous_week(date(2026, 12, 21)),
            (date(2026, 12, 14), date(2026, 12, 20)),
        )
        # No domingo, a semana anterior ainda é a retrasada.
        self.assertEqual(
            previous_week(date(2026, 12, 20)),
            (date(2026, 12, 7), date(2026, 12, 13)),
        )

    def test_effective_date_uses_reference_month_for_credit(self):
        self.assertEqual(
            effective_date(
                {"data": "2026-12-18", "mes_referencia": "2027-01"}
            ),
            date(2027, 1, 1),
        )
        self.assertEqual(
            effective_date(
                {"data": "2026-12-18", "mes_referencia": "2026-12"}
            ),
            date(2026, 12, 18),
        )
        self.assertIsNone(effective_date({"data": "invalido"}))

    def test_aggregates_prior_week_and_obligations(self):
        summary = build_weekly_summary(self.data, self.week_start)
        current = summary["atual"]

        self.assertEqual(current["receitas"], Decimal("1000"))
        self.assertEqual(current["despesas"], Decimal("250.25"))
        self.assertEqual(current["saldo"], Decimal("749.75"))
        self.assertEqual(current["quantidade_lancamentos"], 3)
        self.assertEqual(
            current["despesas_por_categoria"],
            {"Moradia": Decimal("200"), "Alimentação": Decimal("50.25")},
        )
        self.assertEqual(
            current["despesas_por_membro"],
            {"Ana": Decimal("200"), "Rui": Decimal("50.25")},
        )
        self.assertEqual(summary["anterior"]["receitas"], Decimal("500"))
        self.assertEqual(summary["anterior"]["despesas"], Decimal("100"))

        upcoming = summary["proximos_7_dias"]
        self.assertEqual(upcoming["contratos_vencendo"], 1)
        self.assertEqual(upcoming["contratos_total"], Decimal("150"))
        self.assertEqual(upcoming["lancamentos_cadastrados"], 1)
        self.assertEqual(upcoming["despesas_cadastradas"], Decimal("80"))

        monthly = summary["compromissos_mensais"]
        self.assertEqual(monthly["financiamentos_ativos"], 1)
        self.assertEqual(
            monthly["financiamentos_parcela_mensal"], Decimal("900")
        )
        self.assertEqual(monthly["dividas_ativas"], 1)
        self.assertEqual(monthly["dividas_parcela_mensal"], Decimal("250"))

        self.assertEqual(summary["acertos_pendentes"]["quantidade"], 1)
        self.assertEqual(summary["acertos_pendentes"]["total"], Decimal("120"))
        self.assertEqual(summary["lancamentos_ignorados"], 4)

    def test_empty_week_and_malformed_data_do_not_crash(self):
        summary = build_weekly_summary({}, self.week_start)
        self.assertEqual(summary["atual"]["quantidade_lancamentos"], 0)
        self.assertEqual(summary["atual"]["saldo"], Decimal("0"))
        markdown = render_markdown(summary)
        self.assertIn("R$ 0,00", markdown)

        summary = build_weekly_summary(
            {"lancamentos": "nao-e-lista", "acertos": None}, self.week_start
        )
        self.assertEqual(summary["atual"]["quantidade_lancamentos"], 0)

    def test_markdown_has_aggregates_only(self):
        summary = build_weekly_summary(self.data, self.week_start)
        markdown = render_markdown(summary)
        self.assertIn(issue_marker(self.week_start), markdown)
        self.assertIn("R$ 1.000,00", markdown)
        self.assertIn("Moradia", markdown)
        self.assertNotIn("Descricao secreta", markdown)
        self.assertNotIn("Nao deve aparecer", markdown)
        self.assertNotIn("Fornecedor", markdown)

    def test_issue_lookup_is_idempotent_and_skips_pull_requests(self):
        title = issue_title(self.week_start, date(2026, 12, 20))
        marker = issue_marker(self.week_start)
        issues = [
            {"number": 1, "title": title, "body": marker, "pull_request": {}},
            {"number": 2, "title": "Outra", "body": f"texto {marker}"},
            {"number": 3, "title": title, "body": ""},
        ]
        found = find_existing_issue(issues, title, marker)
        self.assertEqual(found["number"], 2)
        self.assertIsNone(find_existing_issue([], title, marker))


if __name__ == "__main__":
    unittest.main()

import json
import unittest
from datetime import datetime
from zoneinfo import ZoneInfo

from src.weekly_summary import gerar_resumo_semanal_json


class WeeklySummaryTests(unittest.TestCase):
    def setUp(self):
        self.agora = datetime(
            2026, 12, 16, 15, 30, tzinfo=ZoneInfo("America/Recife")
        )
        self.membros = ["Ana da Silva", "Rui Costa"]

    def gerar(self, dados):
        return json.loads(gerar_resumo_semanal_json(dados, self.agora))

    def test_uses_transaction_date_for_weeks_and_month_reference_for_months(self):
        dados = {
            "membros": self.membros,
            "lancamentos": [
                {
                    "id": "weekly-current",
                    "data": "2026-12-14",
                    "mes_referencia": "2027-01",
                    "tipo": "despesa",
                    "valor": 10,
                    "categoria": "Compras",
                    "pessoa": "Ana da Silva",
                    "pagador": "Rui Costa",
                },
                {
                    "id": "weekly-previous",
                    "data": "2026-12-07",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 20,
                    "categoria": "Lazer",
                },
                {
                    "id": "month-current",
                    "data": "2026-11-30",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 30,
                    "categoria": " compras ",
                },
                {
                    "id": "month-next",
                    "data": "2026-12-31",
                    "mes_referencia": "2027-01",
                    "tipo": "despesa",
                    "valor": 40,
                    "categoria": "LAZER",
                },
                {
                    "id": "next-14-days",
                    "data": "2026-12-22",
                    "mes_referencia": "2026-11",
                    "tipo": "despesa",
                    "valor": 5.126,
                    "categoria": "Compras",
                },
                {
                    "id": "receipt-next-14-days",
                    "data": "2026-12-23",
                    "mes_referencia": "2026-12",
                    "tipo": "receita",
                    "valor": 100,
                },
                {
                    "id": "outside-next-14-days",
                    "data": "2026-12-30",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 70,
                },
            ],
        }

        resumo = self.gerar(dados)

        self.assertEqual(
            resumo["periodos"]["semana_atual"],
            {"inicio": "2026-12-14", "fim": "2026-12-20"},
        )
        self.assertEqual(resumo["semana_atual"]["total_despesas"], 10.0)
        self.assertEqual(resumo["semana_anterior"]["total_despesas"], 20.0)
        self.assertEqual(resumo["mes_atual"]["total_despesas"], 120.0)
        self.assertEqual(
            resumo["mes_atual"]["total_receitas_extras"], 100.0
        )
        self.assertEqual(resumo["proximo_mes"]["total_despesas"], 50.0)
        self.assertEqual(
            resumo["proximos_14_dias"]["total_despesas"], 5.13
        )
        self.assertEqual(
            resumo["mes_atual"]["por_categoria"]["Compras"], 30.0
        )
        self.assertEqual(
            resumo["mes_atual"]["por_categoria"]["Lazer"], 20.0
        )

    def test_anonymizes_member_order_combined_names_and_unknowns(self):
        dados = {
            "membros": self.membros,
            "lancamentos": [
                {
                    "data": "2026-12-15",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 12.345,
                    "categoria": "Ana da Silva",
                    "pessoa": "ANA DA SILVA",
                    "pagador": "Rui Costa / Ana da Silva",
                    "descricao": "descrição privada única",
                    "id": "lancamento-privado-123",
                },
                {
                    "data": "2026-12-15",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 1,
                    "categoria": "Lazer",
                    "pessoa": "Rui Costa e Ana da Silva",
                    "pagador": "Pessoa desconhecida",
                },
            ],
            "workspace_id": "workspace-privado-456",
            "user_uid": "usuario-privado-789",
        }

        resumo = self.gerar(dados)
        texto_json = json.dumps(resumo, ensure_ascii=False)

        self.assertEqual(
            resumo["mes_atual"]["por_pessoa"],
            {"Compartilhado": 1.0, "Membro 1": 12.35},
        )
        self.assertEqual(
            resumo["mes_atual"]["por_pagador"],
            {"Compartilhado": 12.35, "Não informado": 1.0},
        )
        for dado_privado in (
            "Ana da Silva",
            "Rui Costa",
            "descrição privada única",
            "lancamento-privado-123",
            "workspace-privado-456",
            "usuario-privado-789",
            "Pessoa desconhecida",
        ):
            self.assertNotIn(dado_privado, texto_json)

    def test_pending_settlements_are_normalized_and_grouped_by_direction(self):
        resumo = self.gerar({
            "membros": self.membros,
            "acertos": [
                {
                    "devedor": "Ana da Silva",
                    "credor": "Rui Costa",
                    "valor": 100,
                    "status": "  Pendente  ",
                },
                {
                    "devedor": "Ana da Silva",
                    "credor": "Rui Costa",
                    "valor": 25.257,
                    "status": "Em   análise",
                },
                {
                    "devedor": "Rui Costa",
                    "credor": "Ana da Silva",
                    "valor": 10,
                    "status": " cOnClUíDa ",
                },
                {
                    "devedor": "Rui Costa",
                    "credor": "Ana da Silva",
                    "valor": 20,
                    "status": "Transferido",
                },
                {
                    "devedor": "Rui Costa",
                    "credor": "Ana da Silva",
                    "valor": 30,
                    "status": "Pago",
                },
                {
                    "devedor": "Rui Costa",
                    "credor": "Ana da Silva",
                    "valor": 40,
                    "status": "Paga",
                },
                {
                    "devedor": "Rui Costa",
                    "credor": "Ana da Silva",
                    "valor": 50,
                    "status": "Concluído",
                },
            ],
        })

        self.assertEqual(
            resumo["acertos_pendentes"],
            [{
                "direcao": "Membro 1 -> Membro 2",
                "quantidade": 2,
                "total": 125.26,
            }],
        )

    def test_missing_anticipation_and_missing_budget_are_null_or_zero(self):
        resumo = self.gerar({
            "membros": self.membros,
            "categorias": ["Compras", "Lazer"],
            "orcamentos": {"Compras": 100},
            "metas": {"2026-12": {"despesa_total": 850.126}},
            "meta_mensal": 400,
        })

        self.assertEqual(
            resumo["proximo_mes"]["antecipacao_acerto"],
            {"quem": None, "total": 0.0},
        )
        self.assertEqual(resumo["mes_atual"]["meta_despesa_total"], 850.13)
        self.assertEqual(resumo["proximo_mes"]["meta_despesa_total"], 400.0)
        budgets = {
            item["categoria"]: item["orcamento"]
            for item in resumo["mes_atual"]["orcamentos"]
        }
        self.assertEqual(budgets, {"Compras": 100.0, "Lazer": None})
        resumo_sem_metas = self.gerar({"membros": self.membros})
        self.assertIsNone(resumo_sem_metas["mes_atual"]["meta_despesa_total"])
        self.assertIsNone(
            resumo_sem_metas["proximo_mes"]["meta_despesa_total"]
        )

    def test_next_month_anticipation_and_income_use_anonymized_names(self):
        resumo = self.gerar({
            "membros": self.membros,
            "rendas": {
                "2027-01": {
                    "Ana da Silva": 3000.105,
                    "Rui Costa": 2500,
                }
            },
            "antecipacoes_acerto": {
                "Próximo mês_2027-01": {
                    "quem": "Rui Costa e Ana da Silva",
                    "valor": 19.999,
                }
            },
        })

        self.assertEqual(
            resumo["proximo_mes"]["renda_por_membro"],
            {"Membro 1": 3000.11, "Membro 2": 2500.0},
        )
        self.assertEqual(
            resumo["proximo_mes"]["antecipacao_acerto"],
            {"quem": "Compartilhado", "total": 20.0},
        )

    def test_invalid_dates_and_amounts_are_ignored_and_json_is_utf8(self):
        resumo_bytes = gerar_resumo_semanal_json(
            {
                "membros": self.membros,
                "lancamentos": [
                    {
                        "data": "2026-02-30",
                        "mes_referencia": "2026-12",
                        "tipo": "despesa",
                        "valor": 50,
                    },
                    {
                        "data": "2026-12-15",
                        "mes_referencia": "2026-12",
                        "tipo": "despesa",
                        "valor": "valor inválido",
                    },
                    {
                        "data": "2026-12-15",
                        "mes_referencia": "2026-12",
                        "tipo": "despesa",
                        "valor": "NaN",
                    },
                    {
                        "data": "2026-12-15",
                        "mes_referencia": "2026-12",
                        "tipo": "despesa",
                        "valor": 2.345,
                        "categoria": "Alimentação",
                    },
                ],
            },
            self.agora,
        )
        resumo = json.loads(resumo_bytes.decode("utf-8"))

        self.assertEqual(resumo["mes_atual"]["total_despesas"], 2.35)
        self.assertIn(b"Alimenta\xc3\xa7\xc3\xa3o", resumo_bytes)
        self.assertEqual(resumo["gerado_em"], "2026-12-16T15:30:00-03:00")


if __name__ == "__main__":
    unittest.main()

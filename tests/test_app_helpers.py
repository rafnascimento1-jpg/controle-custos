import unittest

from src.app_helpers import (
    _assinatura_sincronizacao_recorrencias,
    _limpar_estado_workspace,
    _mes_referencia_valido,
    _resolver_escolha_valida,
)


class AppHelpersTests(unittest.TestCase):
    def test_resolver_escolha_valida_uses_fallback_for_invalid_values(self):
        self.assertEqual(
            _resolver_escolha_valida(
                "Planejamento", ["Operação", "Planejamento"], "Operação"
            ),
            "Planejamento",
        )
        self.assertEqual(
            _resolver_escolha_valida(None, ["Operação"], "Operação"),
            "Operação",
        )
        self.assertEqual(
            _resolver_escolha_valida("Inválida", ["Operação"], "Operação"),
            "Operação",
        )

    def test_month_validation_rejects_malformed_and_noncanonical_months(self):
        self.assertEqual(
            _mes_referencia_valido("2026-02", "2027-01"), "2026-02"
        )
        for value in ("2026-13", "2026-2", "2026-02-01", None):
            with self.subTest(value=value):
                self.assertEqual(
                    _mes_referencia_valido(value, "2027-01"), "2027-01"
                )

    def test_recurrence_signature_tracks_only_relevant_launch_fields(self):
        dados = {
            "recorrencias": [
                {
                    "id": "r1",
                    "descricao": "Streaming",
                    "valor_mensal": 10.0,
                    "mes_inicio": "2026-01",
                }
            ],
            "lancamentos": [
                {
                    "id": "l1",
                    "descricao": "Streaming",
                    "valor": 10.0,
                    "anotacao": "irrelevante",
                }
            ],
        }
        assinatura = _assinatura_sincronizacao_recorrencias(
            "ws1", "2026-01", dados
        )
        dados["lancamentos"][0]["anotacao"] = "alterada"
        self.assertEqual(
            assinatura,
            _assinatura_sincronizacao_recorrencias(
                "ws1", "2026-01", dados
            ),
        )
        dados["lancamentos"][0]["valor"] = 11.0
        self.assertNotEqual(
            assinatura,
            _assinatura_sincronizacao_recorrencias(
                "ws1", "2026-01", dados
            ),
        )

    def test_workspace_cleanup_preserves_identity_only(self):
        estado = {
            "user": {"uid": "u1"},
            "workspace_id": "ws1",
            "dados": {},
            "_assinatura_sincronizacao_recorrencias": ("ws1", "2026-01"),
            "nav_secao": "Operação",
        }

        _limpar_estado_workspace(estado)

        self.assertEqual(
            estado,
            {"user": {"uid": "u1"}, "workspace_id": "ws1"},
        )
        _limpar_estado_workspace(estado, preservar_workspace=False)
        self.assertEqual(estado, {"user": {"uid": "u1"}})


if __name__ == "__main__":
    unittest.main()

import json
import unittest
from io import BytesIO
from unittest.mock import Mock, patch

from openpyxl import load_workbook
from googleapiclient.errors import HttpError

from src.google_drive_service import (
    DRIVE_SCOPE,
    TOKEN_URI,
    GoogleDriveExportError,
    _build_drive_service,
    _describe_http_error,
    _drive_settings,
    is_google_drive_configured,
    _upsert_drive_file,
)
from src.monthly_export import (
    collect_monthly_export,
    monthly_export_json,
    monthly_export_xlsx,
)


class MonthlyExportTests(unittest.TestCase):
    def setUp(self):
        self.data = {
            "lancamentos": [
                {
                    "id": "current",
                    "data": "2026-12-10",
                    "mes_referencia": "2026-12",
                    "tipo": "despesa",
                    "valor": 125.5,
                    "descricao": "Compra",
                },
                {
                    "id": "fallback",
                    "data": "2026-12-11",
                    "tipo": "despesa",
                    "valor": 20,
                },
                {
                    "id": "future",
                    "data": "2027-01-01",
                    "mes_referencia": "2027-01",
                    "tipo": "despesa",
                    "valor": 90,
                },
            ],
            "rendas": {"2026-12": {"Ana": 3200, "Rui": 2800}},
            "metas": {
                "2026-11": {"Moradia": 1000, "despesa_total": 2500},
            },
            "orcamentos": {"Alimentação": 600},
            "categorias": ["Moradia", "Alimentação"],
            "acertos": [
                {"mes": "2026-12", "status": "Pendente", "valor": 200},
                {"mes": "2026-11", "status": "Transferido", "valor": 50},
            ],
            "contratos": [{"empresa": "Fornecedor", "observacoes": "=1+1"}],
            "dividas": [],
            "financiamentos": [],
            "membros": ["Ana", "Rui"],
        }

    def test_collects_only_month_data_and_resolves_targets(self):
        package = collect_monthly_export(self.data, "2026-12")

        self.assertEqual(
            [item["id"] for item in package["lancamentos"]],
            ["current", "fallback"],
        )
        self.assertEqual(package["rendas"], {"Ana": 3200, "Rui": 2800})
        self.assertEqual(
            package["metas_orcamentos"]["orcamentos_categoria_aplicaveis"],
            {"Moradia": 1000.0, "Alimentação": 600.0},
        )
        self.assertEqual(package["metas_orcamentos"]["meta_total_despesas_aplicavel"], 2500)
        self.assertEqual(package["resumo"]["total_acertos_pendentes"], 200)
        self.assertEqual(len(package["obrigacoes_snapshot"]["contratos"]), 1)

    def test_rejects_invalid_month_and_emits_valid_json(self):
        with self.assertRaises(ValueError):
            collect_monthly_export(self.data, "2026-13")

        package = collect_monthly_export(self.data, "2026-12")
        decoded = json.loads(monthly_export_json(package))
        self.assertEqual(decoded["metadata"]["mes_referencia"], "2026-12")

    def test_xlsx_contains_expected_sheets_and_neutralizes_formula_text(self):
        package = collect_monthly_export(self.data, "2026-12")
        workbook = load_workbook(BytesIO(monthly_export_xlsx(package)))

        self.assertIn("Lancamentos", workbook.sheetnames)
        self.assertIn("Obrigações", workbook.sheetnames)
        contract_sheet = workbook["Obrigações"]
        self.assertEqual(contract_sheet["C2"].value, "'=1+1")
        self.assertEqual(contract_sheet["C2"].data_type, "s")

    def test_drive_upsert_updates_existing_file_and_rejects_ambiguous_duplicates(self):
        service = Mock()
        service.files.return_value.list.return_value.execute.return_value = {
            "files": [{"id": "existing-id", "name": "consolidado_2026-12.json"}]
        }
        service.files.return_value.update.return_value.execute.return_value = {
            "id": "existing-id",
            "name": "consolidado_2026-12.json",
            "webViewLink": "https://drive.example/file",
        }

        updated = _upsert_drive_file(
            service,
            "folder-id",
            "consolidado_2026-12.json",
            b'{"ok": true}',
            "application/json",
        )

        self.assertEqual(updated["id"], "existing-id")
        service.files.return_value.update.assert_called_once()
        service.files.return_value.create.assert_not_called()

        service.files.return_value.list.return_value.execute.return_value = {
            "files": [
                {"id": "one", "name": "duplicate.json"},
                {"id": "two", "name": "duplicate.json"},
            ]
        }
        with self.assertRaises(GoogleDriveExportError):
            _upsert_drive_file(
                service,
                "folder-id",
                "duplicate.json",
                b"{}",
                "application/json",
            )

    @patch("src.google_drive_service.build")
    @patch("src.google_drive_service.Credentials")
    @patch(
        "src.google_drive_service._drive_settings",
        return_value=("client-id", "client-secret", "refresh-token", "folder-id"),
    )
    def test_drive_service_uses_oauth_refresh_token(
        self, _settings, credentials_factory, build
    ):
        service = Mock()
        build.return_value = service

        result = _build_drive_service()

        credentials_factory.assert_called_once_with(
            token=None,
            refresh_token="refresh-token",
            token_uri=TOKEN_URI,
            client_id="client-id",
            client_secret="client-secret",
            scopes=[DRIVE_SCOPE],
        )
        build.assert_called_once()
        self.assertEqual(result, (service, "folder-id"))

    @patch.dict(
        "os.environ",
        {
            "GOOGLE_DRIVE_CLIENT_ID": "env-client-id",
            "GOOGLE_DRIVE_CLIENT_SECRET": "env-client-secret",
            "GOOGLE_DRIVE_REFRESH_TOKEN": "env-refresh-token",
            "GOOGLE_DRIVE_FOLDER_ID": "env-folder-id",
        },
        clear=False,
    )
    @patch("src.google_drive_service.st.secrets", {})
    def test_oauth_settings_load_from_environment(self):
        self.assertEqual(
            _drive_settings(),
            (
                "env-client-id",
                "env-client-secret",
                "env-refresh-token",
                "env-folder-id",
            ),
        )
        self.assertTrue(is_google_drive_configured())

    @patch(
        "src.google_drive_service.st.secrets",
        {
            "google_drive": {
                "client_id": "secret-client-id",
                "client_secret": "secret-client-secret",
                "refresh_token": "secret-refresh-token",
                "folder_id": "secret-folder-id",
            }
        },
    )
    def test_oauth_settings_load_from_streamlit_secrets_table(self):
        self.assertEqual(
            _drive_settings(),
            (
                "secret-client-id",
                "secret-client-secret",
                "secret-refresh-token",
                "secret-folder-id",
            ),
        )

    @patch(
        "src.google_drive_service._drive_settings",
        return_value=("client-id", "client-secret", "refresh-token", "folder-id"),
    )
    def test_drive_http_error_shows_reason_and_message_without_secrets(self, _settings):
        error = HttpError(
            resp=Mock(status=403),
            content=(
                b'{"error":{"code":403,"message":"Storage quota exceeded",'
                b'"errors":[{"reason":"storageQuotaExceeded"}]}}'
            ),
            uri="https://www.googleapis.com/drive/v3/files",
        )

        message = _describe_http_error(error)

        self.assertIn("HTTP 403", message)
        self.assertIn("reason=storageQuotaExceeded", message)
        self.assertIn("Storage quota exceeded", message)
        self.assertNotIn("client-secret", message)
        self.assertNotIn("refresh-token", message)


if __name__ == "__main__":
    unittest.main()

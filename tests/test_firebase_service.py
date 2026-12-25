import json
import unittest
from unittest.mock import patch

import src.firebase_service as firebase_service


class FakeSnapshot:
    def __init__(self, document_id, reference, data):
        self.id = document_id
        self.reference = reference
        self._data = data
        self.exists = data is not None

    def to_dict(self):
        return dict(self._data) if self._data is not None else None


class FakeDocumentReference:
    def __init__(self, database, path):
        self.database = database
        self.path = path
        self.id = path[-1]

    def collection(self, name):
        return FakeCollectionReference(self.database, self.path + (name,))

    def get(self, transaction=None):
        return FakeSnapshot(
            self.id, self, self.database.documents.get(self.path)
        )


class FakeCollectionReference:
    def __init__(self, database, path):
        self.database = database
        self.path = path

    def document(self, document_id):
        return FakeDocumentReference(
            self.database, self.path + (document_id,)
        )

    def stream(self):
        documents = []
        for path, data in self.database.documents.items():
            if len(path) == len(self.path) + 1 and path[:-1] == self.path:
                reference = FakeDocumentReference(self.database, path)
                documents.append(FakeSnapshot(path[-1], reference, data))
        return sorted(documents, key=lambda document: document.id)


class FakeBatch:
    def __init__(self, database):
        self.database = database
        self.operations = []

    def set(self, reference, data):
        self.operations.append(("set", reference, dict(data)))

    def delete(self, reference):
        self.operations.append(("delete", reference, None))

    def commit(self):
        for operation, reference, data in self.operations:
            if operation == "set":
                self.database.documents[reference.path] = data
            else:
                self.database.documents.pop(reference.path, None)
        self.operations.clear()


class FakeTransaction:
    def __init__(self, database):
        self.database = database

    def set(self, reference, data):
        self.database.documents[reference.path] = dict(data)


class FakeDatabase:
    def __init__(self, documents):
        self.documents = documents

    def collection(self, name):
        return FakeCollectionReference(self, (name,))

    def batch(self):
        return FakeBatch(self)

    def transaction(self):
        return FakeTransaction(self)


class FakeStreamlit:
    def __init__(self):
        self.session_state = {}
        self.errors = []

    def error(self, message):
        self.errors.append(message)


class FirebaseWorkspaceStorageTests(unittest.TestCase):
    def test_chunking_keeps_all_values_in_original_order(self):
        values = [{"id": str(index), "value": "x" * 12} for index in range(8)]

        with patch.object(firebase_service, "_CHUNK_TARGET_BYTES", 45):
            chunks = firebase_service._criar_chunks(values, "items")

        self.assertGreater(len(chunks), 1)
        self.assertEqual([value for chunk in chunks for value in chunk], values)

    def test_legacy_workspace_is_read_and_migrated_on_successful_save(self):
        workspace_id = "ws_legacy"
        lancamentos = [
            {
                "id": "entry-1",
                "data": "2026-12-01",
                "valor": 25,
                "descricao": "Legado",
            }
        ]
        legado = {
            "lancamentos": lancamentos,
            "recorrencias": [],
            "membros": ["Ana", "Rui"],
            "modo_divisao_padrao": "50/50",
            "porcentagem_manual_p1": 50,
            "categorias": ["Outros"],
            "orcamentos": {},
            "icones_categorias": {},
            "acertos": [
                {
                    "id": "settlement-1",
                    "mes": "2026-12",
                    "devedor": "Ana",
                    "credor": "Rui",
                    "valor": 12,
                    "status": "Pendente",
                }
            ],
            "antecipacoes": [],
            "antecipacoes_acerto": {"2026-12": {"quem": "Ana", "valor": 3}},
            "rendas": {"2026-12": {"Ana": 100}},
            "dividas": [],
            "financiamentos": [],
            "contratos": [],
            "metas": {},
            "meta_mensal": 0,
        }
        database = FakeDatabase({
            ("workspaces", workspace_id): {
                "payload": "legacy",
                "_version": 4,
            }
        })
        fake_st = FakeStreamlit()

        def descriptografar(documento):
            if documento.get("payload") == "legacy":
                return json.loads(json.dumps(legado))
            return json.loads(documento["payload"])

        with (
            patch.object(firebase_service, "db", database),
            patch.object(firebase_service, "st", fake_st),
            patch.object(firebase_service, "validar_acesso_workspace"),
            patch.object(
                firebase_service,
                "criptografar_dados",
                side_effect=lambda data: json.dumps(data, ensure_ascii=False),
            ),
            patch.object(
                firebase_service,
                "descriptografar_dados",
                side_effect=descriptografar,
            ),
            patch.object(firebase_service.firestore, "transactional", lambda fn: fn),
        ):
            fake_st.session_state["workspace_id"] = workspace_id
            loaded = firebase_service.carregar_dados("user-1")
            self.assertEqual(loaded["lancamentos"][0]["id"], "entry-1")
            self.assertEqual(loaded["acertos"][0]["id"], "settlement-1")
            self.assertEqual(loaded["antecipacoes_acerto"], legado["antecipacoes_acerto"])

            self.assertTrue(firebase_service.salvar_dados(loaded))

            root = database.documents[("workspaces", workspace_id)]
            self.assertEqual(root["_storage_format"], 2)
            self.assertNotIn("lancamentos", json.loads(root["payload"]))

            reloaded = firebase_service.carregar_dados("user-1")
            self.assertEqual(reloaded["lancamentos"][0]["id"], "entry-1")
            self.assertEqual(reloaded["acertos"][0]["id"], "settlement-1")
            self.assertEqual(
                reloaded["antecipacoes_acerto"],
                legado["antecipacoes_acerto"],
            )

    def test_oversized_document_is_rejected_with_diagnostic(self):
        with self.assertLogs(level="WARNING"):
            with self.assertRaises(ValueError):
                firebase_service._avisar_tamanho_documento(
                    "workspaces/test", {"payload": "x" * (1024 * 1024)}
                )

    def test_failed_snapshot_write_keeps_the_active_legacy_document(self):
        workspace_id = "ws_legacy"
        documento_legado = {"payload": "legacy", "_version": 2}
        database = FakeDatabase({
            ("workspaces", workspace_id): dict(documento_legado)
        })
        fake_st = FakeStreamlit()
        dados = {
            campo: []
            for campo in firebase_service._WORKSPACE_SPLIT_FIELDS
            if campo != "antecipacoes_acerto"
        }
        dados["antecipacoes_acerto"] = {}
        dados["membros"] = ["Ana", "Rui"]

        with (
            patch.object(firebase_service, "db", database),
            patch.object(firebase_service, "st", fake_st),
            patch.object(
                firebase_service,
                "criptografar_dados",
                side_effect=lambda data: json.dumps(data, ensure_ascii=False),
            ),
            patch.object(
                firebase_service,
                "_gravar_snapshot",
                side_effect=RuntimeError("falha simulada"),
            ),
        ):
            fake_st.session_state.update({
                "workspace_id": workspace_id,
                "_workspace_version:ws_legacy": 2,
            })

            self.assertFalse(firebase_service.salvar_dados(dados))

        self.assertEqual(
            database.documents[("workspaces", workspace_id)],
            documento_legado,
        )
        self.assertTrue(fake_st.errors)


if __name__ == "__main__":
    unittest.main()

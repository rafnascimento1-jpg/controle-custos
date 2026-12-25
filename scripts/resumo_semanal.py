#!/usr/bin/env python3
"""Gera o resumo semanal e publica/atualiza uma issue no repositório.

Roda fora do Streamlit (pensado para GitHub Actions):

- lê o workspace no Firestore com uma conta de serviço somente leitura;
- descriptografa em memória com a mesma chave Fernet do app;
- agrega a semana anterior (segunda a domingo) sem descrições individuais;
- cria ou atualiza uma única issue por semana (idempotente pelo marcador
  oculto no corpo da issue).

Segredos vêm apenas de variáveis de ambiente / GitHub Actions secrets e
nunca são impressos:

- ``CONTROLE_CUSTOS_FIREBASE_SERVICE_ACCOUNT_B64``: JSON da conta de
  serviço em base64 (mesmo formato do secret ``firebase_json_b64`` do app);
- ``CONTROLE_CUSTOS_CHAVE_CRIPTOGRAFIA``: mesma chave Fernet do app;
- ``CONTROLE_CUSTOS_WORKSPACE_ID``: ID do documento em ``workspaces/``;
- ``GITHUB_TOKEN`` e ``GITHUB_REPOSITORY``: fornecidos pelo Actions.

Para testar sem tocar em dados reais:
``python scripts/resumo_semanal.py --dados-json exemplo.json --dry-run``
"""

from __future__ import annotations

import argparse
import base64
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.weekly_summary import (  # noqa: E402
    build_weekly_summary,
    find_existing_issue,
    issue_marker,
    issue_title,
    previous_week,
    render_markdown,
    week_containing,
)

SPLIT_FIELDS = (
    "lancamentos",
    "recorrencias",
    "acertos",
    "antecipacoes",
    "antecipacoes_acerto",
    "dividas",
    "financiamentos",
    "contratos",
)
TIMEZONE = ZoneInfo("America/Recife")


def _required_env(name: str) -> str:
    value = os.environ.get(name, "").strip()
    if not value:
        raise SystemExit(f"Variável de ambiente obrigatória ausente: {name}")
    return value


def _decrypt(payload: object, fernet) -> dict:
    """Descriptografa um documento ``{"payload": "..."}`` (ou legado puro)."""
    if not isinstance(payload, dict):
        raise ValueError("Documento do workspace em formato inválido.")
    if "payload" not in payload:
        return payload
    encrypted = payload["payload"]
    if not isinstance(encrypted, str):
        raise ValueError("Payload criptografado inválido.")
    decoded = json.loads(fernet.decrypt(encrypted.encode("utf-8")).decode("utf-8"))
    if not isinstance(decoded, dict):
        raise ValueError("Conteúdo descriptografado inválido.")
    return decoded


def load_workspace(db, workspace_id: str, fernet) -> dict:
    """Lê o workspace (formato em chunks ou legado) sem escrever nada."""
    if not workspace_id or "/" in workspace_id:
        raise SystemExit("CONTROLE_CUSTOS_WORKSPACE_ID inválido.")
    reference = db.collection("workspaces").document(workspace_id)

    for _ in range(3):
        snapshot = reference.get()
        if not snapshot.exists:
            raise SystemExit("Workspace não encontrado no Firestore.")
        raw = snapshot.to_dict() or {}
        storage_format = raw.get("_storage_format", 1)
        snapshot_id = raw.get("_snapshot_id")
        snapshot_counts = raw.get("_snapshot_counts")
        raw = {
            key: value
            for key, value in raw.items()
            if key
            not in {"_version", "_storage_format", "_snapshot_id", "_snapshot_counts"}
        }
        dados = _decrypt(raw, fernet)
        if storage_format != 2:
            return dados
        if not isinstance(snapshot_id, str) or not snapshot_id:
            raise SystemExit("Snapshot do workspace ausente ou inválido.")
        if not isinstance(snapshot_counts, dict):
            raise SystemExit("Contagem de chunks do workspace inválida.")

        snapshot_ref = reference.collection("_snapshots").document(snapshot_id)
        changed = False
        for field in SPLIT_FIELDS:
            expected = snapshot_counts.get(field)
            if isinstance(expected, bool) or not isinstance(expected, int) or expected < 0:
                raise SystemExit(f"Contagem de chunks inválida para {field}.")
            documents = sorted(
                snapshot_ref.collection(field).stream(),
                key=lambda document: document.id,
            )
            if len(documents) != expected:
                changed = True
                break
            values: list = []
            for document in documents:
                chunk = _decrypt(document.to_dict() or {}, fernet)
                key = "entries" if field == "antecipacoes_acerto" else "items"
                items = chunk.get(key)
                if not isinstance(items, list):
                    raise SystemExit(f"Chunk inválido em {field}.")
                values.extend(items)
            dados[field] = dict(values) if field == "antecipacoes_acerto" else values
        if changed:
            current = reference.get().to_dict() or {}
            if current.get("_snapshot_id") != snapshot_id:
                continue
            raise SystemExit("Um chunk do workspace está ausente ou inválido.")
        current = reference.get().to_dict() or {}
        if current.get("_snapshot_id") != snapshot_id:
            continue
        return dados
    raise SystemExit("O workspace mudou durante a leitura; tente novamente.")


def load_from_firestore() -> dict:
    # Imports tardios: o modo --dados-json/--dry-run não precisa deles.
    import firebase_admin
    from cryptography.fernet import Fernet
    from firebase_admin import credentials, firestore

    service_account_b64 = _required_env(
        "CONTROLE_CUSTOS_FIREBASE_SERVICE_ACCOUNT_B64"
    )
    encryption_key = _required_env("CONTROLE_CUSTOS_CHAVE_CRIPTOGRAFIA")
    workspace_id = _required_env("CONTROLE_CUSTOS_WORKSPACE_ID")
    try:
        service_account = json.loads(
            base64.b64decode(service_account_b64, validate=True).decode("utf-8")
        )
    except (ValueError, UnicodeDecodeError) as error:
        raise SystemExit(
            "CONTROLE_CUSTOS_FIREBASE_SERVICE_ACCOUNT_B64 não é um JSON "
            "em base64 válido."
        ) from error

    if not firebase_admin._apps:
        firebase_admin.initialize_app(credentials.Certificate(service_account))
    return load_workspace(
        firestore.client(), workspace_id, Fernet(encryption_key.encode("utf-8"))
    )


def _github_request(method: str, path: str, payload: dict | None = None):
    token = _required_env("GITHUB_TOKEN")
    repository = _required_env("GITHUB_REPOSITORY")
    api_url = os.environ.get("GITHUB_API_URL", "https://api.github.com").rstrip("/")
    request = urllib.request.Request(
        f"{api_url}/repos/{repository}{path}",
        method=method,
        data=json.dumps(payload).encode("utf-8") if payload is not None else None,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "Content-Type": "application/json",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            return json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as error:
        raise SystemExit(
            f"GitHub API retornou HTTP {error.code} em {method} {path}."
        ) from error


def publish_issue(title: str, body: str, marker: str) -> dict:
    """Cria a issue da semana ou atualiza a existente (idempotente)."""
    issues: list = []
    for page in range(1, 11):
        batch = _github_request(
            "GET", f"/issues?state=all&per_page=100&page={page}"
        )
        if not isinstance(batch, list) or not batch:
            break
        issues.extend(batch)
        if len(batch) < 100:
            break
    existing = find_existing_issue(issues, title, marker)
    if existing is not None:
        return _github_request(
            "PATCH",
            f"/issues/{existing['number']}",
            {"title": title, "body": body, "state": "open"},
        )
    return _github_request("POST", "/issues", {"title": title, "body": body})


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--semana-inicio",
        help="Segunda-feira da semana resumida (YYYY-MM-DD). "
        "Padrão: semana anterior completa.",
    )
    parser.add_argument(
        "--dados-json",
        help="Arquivo JSON com dados sintéticos do workspace "
        "(teste local, sem Firestore).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Imprime o Markdown e não publica issue.",
    )
    args = parser.parse_args()

    if args.semana_inicio:
        try:
            requested = date.fromisoformat(args.semana_inicio)
        except ValueError as error:
            raise SystemExit("--semana-inicio deve ser YYYY-MM-DD.") from error
        week_start, week_end = week_containing(requested)
    else:
        today = datetime.now(TIMEZONE).date()
        week_start, week_end = previous_week(today)

    if args.dados_json:
        dados = json.loads(Path(args.dados_json).read_text(encoding="utf-8"))
    else:
        dados = load_from_firestore()

    summary = build_weekly_summary(dados, week_start)
    body = render_markdown(summary)
    if args.dry_run:
        print(body)
        return 0

    issue = publish_issue(
        issue_title(week_start, week_end), body, issue_marker(week_start)
    )
    print(
        f"Resumo de {week_start.isoformat()} a {week_end.isoformat()} "
        f"publicado na issue #{issue.get('number')}: {issue.get('html_url')}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

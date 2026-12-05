import json
import os
from collections.abc import Mapping
from io import BytesIO
from typing import Any

import streamlit as st
from google.auth.exceptions import GoogleAuthError
from google.oauth2.credentials import Credentials
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError
from googleapiclient.http import MediaIoBaseUpload
from httplib2 import HttpLib2Error


DRIVE_SCOPE = "https://www.googleapis.com/auth/drive"
TOKEN_URI = "https://oauth2.googleapis.com/token"


class GoogleDriveExportError(Exception):
    pass


def _drive_settings() -> tuple[Any, Any, Any, Any]:
    nested_settings = st.secrets.get("google_drive", {})
    if not isinstance(nested_settings, Mapping):
        nested_settings = {}

    def setting(secret_name: str, nested_name: str) -> Any:
        return (
            nested_settings.get(nested_name)
            or st.secrets.get(secret_name)
            or os.environ.get(secret_name)
        )

    return (
        setting("GOOGLE_DRIVE_CLIENT_ID", "client_id"),
        setting("GOOGLE_DRIVE_CLIENT_SECRET", "client_secret"),
        setting("GOOGLE_DRIVE_REFRESH_TOKEN", "refresh_token"),
        setting("GOOGLE_DRIVE_FOLDER_ID", "folder_id"),
    )


def is_google_drive_configured() -> bool:
    settings = _drive_settings()
    return all(isinstance(value, str) and value.strip() for value in settings)


def _redact_oauth_secrets(message: str) -> str:
    for secret in _drive_settings()[:3]:
        if isinstance(secret, str) and secret:
            message = message.replace(secret, "[redacted]")
    return message


def _build_drive_service():
    client_id, client_secret, refresh_token, folder_id = _drive_settings()
    missing = [
        name
        for name, value in (
            ("GOOGLE_DRIVE_CLIENT_ID", client_id),
            ("GOOGLE_DRIVE_CLIENT_SECRET", client_secret),
            ("GOOGLE_DRIVE_REFRESH_TOKEN", refresh_token),
            ("GOOGLE_DRIVE_FOLDER_ID", folder_id),
        )
        if not isinstance(value, str) or not value.strip()
    ]
    if missing:
        raise GoogleDriveExportError(
            "Configure estas variáveis para enviar ao Drive: "
            + ", ".join(missing)
            + "."
        )

    try:
        credentials = Credentials(
            token=None,
            refresh_token=refresh_token,
            token_uri=TOKEN_URI,
            client_id=client_id,
            client_secret=client_secret,
            scopes=[DRIVE_SCOPE],
        )
        service = build(
            "drive", "v3", credentials=credentials, cache_discovery=False
        )
    except (GoogleAuthError, TypeError, ValueError) as error:
        message = _redact_oauth_secrets(str(error)).strip()
        if not message:
            message = type(error).__name__
        raise GoogleDriveExportError(
            f"Não foi possível preparar a autenticação OAuth: {message[:700]}"
        ) from error
    return service, folder_id


def _escape_drive_query_value(value: str) -> str:
    return value.replace("\\", "\\\\").replace("'", "\\'")


def _upsert_drive_file(
    service: Any,
    folder_id: str,
    filename: str,
    content: bytes,
    mime_type: str,
) -> dict[str, str]:
    escaped_folder = _escape_drive_query_value(folder_id)
    escaped_filename = _escape_drive_query_value(filename)
    matching_files = (
        service.files()
        .list(
            q=(
                f"'{escaped_folder}' in parents and "
                f"name = '{escaped_filename}' and trashed = false"
            ),
            pageSize=100,
            fields="files(id,name,webViewLink)",
            includeItemsFromAllDrives=True,
            supportsAllDrives=True,
        )
        .execute()
        .get("files", [])
    )
    if len(matching_files) > 1:
        raise GoogleDriveExportError(
            f"Há mais de um arquivo chamado {filename} na pasta. "
            "Remova as duplicatas para permitir a atualização segura."
        )

    media = MediaIoBaseUpload(
        BytesIO(content),
        mimetype=mime_type,
        resumable=False,
    )
    if matching_files:
        drive_file = (
            service.files()
            .update(
                fileId=matching_files[0]["id"],
                media_body=media,
                fields="id,name,webViewLink",
                supportsAllDrives=True,
            )
            .execute()
        )
    else:
        drive_file = (
            service.files()
            .create(
                body={"name": filename, "parents": [folder_id]},
                media_body=media,
                fields="id,name,webViewLink",
                supportsAllDrives=True,
            )
            .execute()
        )
    return {
        "id": drive_file["id"],
        "name": drive_file["name"],
        "webViewLink": drive_file.get("webViewLink", ""),
    }


def _describe_http_error(error: HttpError) -> str:
    status = getattr(error.resp, "status", "desconhecido")
    try:
        payload = json.loads(error.content.decode("utf-8"))
    except (AttributeError, TypeError, UnicodeDecodeError, json.JSONDecodeError):
        payload = {}

    api_error = payload.get("error", {}) if isinstance(payload, dict) else {}
    if not isinstance(api_error, dict):
        api_error = {}
    api_errors = api_error.get("errors", [])
    first_detail = api_errors[0] if isinstance(api_errors, list) and api_errors else {}
    if not isinstance(first_detail, dict):
        first_detail = {}

    reason = first_detail.get("reason") or api_error.get("status")
    message = (
        api_error.get("message")
        or first_detail.get("message")
        or getattr(error, "reason", "")
    )
    message = _redact_oauth_secrets(str(message))[:700] if message else ""
    details = [f"HTTP {status}"]
    if reason:
        details.append(f"reason={_redact_oauth_secrets(str(reason))[:120]}")
    if message:
        details.append(message)
    return "O Google Drive respondeu: " + " — ".join(details)


def upload_monthly_package(
    month: str, json_content: bytes, xlsx_content: bytes
) -> list[dict[str, str]]:
    service, folder_id = _build_drive_service()
    files = (
        (
            f"consolidado_{month}.json",
            json_content,
            "application/json",
        ),
        (
            f"consolidado_{month}.xlsx",
            xlsx_content,
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        ),
    )

    try:
        return [
            _upsert_drive_file(service, folder_id, filename, content, mime_type)
            for filename, content, mime_type in files
        ]
    except HttpError as error:
        raise GoogleDriveExportError(_describe_http_error(error)) from error
    except (GoogleAuthError, HttpLib2Error, OSError) as error:
        message = _redact_oauth_secrets(str(error)).strip()
        if not message:
            message = type(error).__name__
        raise GoogleDriveExportError(
            f"Falha de autenticação/conexão com o Google Drive: {message[:700]}"
        ) from error

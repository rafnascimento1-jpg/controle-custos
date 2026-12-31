import base64
from copy import deepcopy
import json
import logging
import os
import uuid
from datetime import date, datetime, timezone

import firebase_admin
import requests
import streamlit as st
from firebase_admin import credentials, firestore
from google.api_core.exceptions import GoogleAPIError

from crypto_utils import criptografar_dados, descriptografar_dados
from src.config import CATEGORIAS_PADRAO


if not firebase_admin._apps:
    if os.path.exists("firebase-key.json"):
        cred = credentials.Certificate("firebase-key.json")
    else:
        b64_str = st.secrets["firebase_json_b64"]
        json_str = base64.b64decode(b64_str).decode("utf-8")
        cred = credentials.Certificate(json.loads(json_str))
    firebase_admin.initialize_app(cred)

db = firestore.client()
FIREBASE_WEB_API_KEY = st.secrets.get("FIREBASE_WEB_API_KEY", "")

_WORKSPACE_STORAGE_FORMAT = 2
_WORKSPACE_SPLIT_FIELDS = (
    "lancamentos",
    "recorrencias",
    "acertos",
    "antecipacoes",
    "antecipacoes_acerto",
    "dividas",
    "financiamentos",
    "contratos",
)
_DOCUMENT_WARNING_BYTES = 700 * 1024
_DOCUMENT_LIMIT_BYTES = 1024 * 1024
_CHUNK_TARGET_BYTES = 450 * 1024
_CHUNK_BATCH_SIZE = 400


class ConflitoVersaoWorkspace(Exception):
    pass


def _chave_versao_workspace(workspace_id):
    return f"_workspace_version:{workspace_id}"


def _registrar_chamada_workspace(operacao):
    chave = f"_firebase_calls:{operacao}"
    st.session_state[chave] = st.session_state.get(chave, 0) + 1


def _guardar_dados_pendentes(dados, workspace_id, conflito=False):
    pendente_atual = st.session_state.get("_workspace_pending")
    conflito_atual = (
        pendente_atual.get("conflict", False)
        if isinstance(pendente_atual, dict)
        and pendente_atual.get("workspace_id") == workspace_id
        else False
    )
    st.session_state["_workspace_pending"] = {
        "workspace_id": workspace_id,
        "data": deepcopy(dados),
        "conflict": conflito or conflito_atual,
    }


def _versao_documento_workspace(documento):
    versao = documento.get("_version", 0)
    if isinstance(versao, bool) or not isinstance(versao, int) or versao < 0:
        raise ValueError("A versão salva do workspace é inválida.")
    return versao


def _tamanho_aproximado_documento(documento):
    """Estima o tamanho do documento serializado para telemetria e limite."""
    return len(
        json.dumps(documento, ensure_ascii=False, separators=(",", ":")).encode(
            "utf-8"
        )
    )


def _avisar_tamanho_documento(referencia, documento):
    tamanho = _tamanho_aproximado_documento(documento)
    if tamanho > _DOCUMENT_WARNING_BYTES:
        logging.warning(
            "Documento Firestore %s próximo do limite: %.1f KB.",
            referencia,
            tamanho / 1024,
        )
    if tamanho >= _DOCUMENT_LIMIT_BYTES:
        raise ValueError(
            f"O documento {referencia} excederia o limite de 1 MiB "
            f"({tamanho / 1024:.1f} KB)."
        )
    return tamanho


def _json_compacto(valor):
    return json.dumps(valor, ensure_ascii=False, separators=(",", ":"))


def _criar_chunks(valores, chave_payload):
    chunks = []
    chunk_atual = []
    tamanho_atual = len(f'{{"{chave_payload}":[]}}'.encode("utf-8"))
    for valor in valores:
        valor_json = _json_compacto(valor)
        tamanho_valor = len(valor_json.encode("utf-8"))
        tamanho_adicional = tamanho_valor + (1 if chunk_atual else 0)
        if chunk_atual and tamanho_atual + tamanho_adicional > _CHUNK_TARGET_BYTES:
            chunks.append(chunk_atual)
            chunk_atual = []
            tamanho_atual = len(
                f'{{"{chave_payload}":[]}}'.encode("utf-8")
            )
            tamanho_adicional = tamanho_valor
        chunk_atual.append(valor)
        tamanho_atual += tamanho_adicional
    if chunk_atual:
        chunks.append(chunk_atual)
    return chunks


def _preparar_snapshot(dados):
    metadados = dict(dados)
    payloads = {}
    for campo in _WORKSPACE_SPLIT_FIELDS:
        if campo not in metadados:
            continue
        valores = metadados.pop(campo)
        if campo == "antecipacoes_acerto":
            if not isinstance(valores, dict):
                raise ValueError(
                    "Os dados de antecipações de acerto estão em formato inválido."
                )
            valores_chunk = [[chave, valor] for chave, valor in valores.items()]
            chave_payload = "entries"
        else:
            if not isinstance(valores, list):
                raise ValueError(
                    f"A coleção {campo} precisa estar no formato de lista."
                )
            valores_chunk = valores
            chave_payload = "items"
        payloads[campo] = [
            criptografar_dados({chave_payload: chunk})
            for chunk in _criar_chunks(valores_chunk, chave_payload)
        ]

    documento_metadados = {
        "payload": criptografar_dados(metadados),
        "_version": 0,
        "_storage_format": _WORKSPACE_STORAGE_FORMAT,
        "_snapshot_id": "pending",
    }
    _avisar_tamanho_documento("workspaces/{id}", documento_metadados)
    documentos_chunks = {}
    for campo, chunks_cifrados in payloads.items():
        documentos_chunks[campo] = []
        for indice, payload_cifrado in enumerate(chunks_cifrados):
            documento = {"payload": payload_cifrado}
            referencia = f"workspaces/{{id}}/_snapshots/{{id}}/{campo}/{indice:06d}"
            _avisar_tamanho_documento(referencia, documento)
            documentos_chunks[campo].append(documento)
    return metadados, documentos_chunks


def _gravar_snapshot(referencia_workspace, snapshot_id, documentos_chunks):
    snapshot_ref = referencia_workspace.collection("_snapshots").document(
        snapshot_id
    )
    for campo, documentos in documentos_chunks.items():
        colecao = snapshot_ref.collection(campo)
        batch = db.batch()
        quantidade = 0
        tamanho_batch = 0
        for indice, documento in enumerate(documentos):
            tamanho_documento = _tamanho_aproximado_documento(documento)
            if quantidade and (
                quantidade >= _CHUNK_BATCH_SIZE
                or tamanho_batch + tamanho_documento > 8 * 1024 * 1024
            ):
                batch.commit()
                batch = db.batch()
                quantidade = 0
                tamanho_batch = 0
            batch.set(colecao.document(f"{indice:06d}"), documento)
            quantidade += 1
            tamanho_batch += tamanho_documento
        if quantidade:
            batch.commit()


def _excluir_snapshot(referencia_workspace, snapshot_id):
    if not snapshot_id:
        return
    snapshot_ref = referencia_workspace.collection("_snapshots").document(
        snapshot_id
    )
    try:
        for campo in _WORKSPACE_SPLIT_FIELDS:
            colecao = snapshot_ref.collection(campo)
            batch = db.batch()
            quantidade = 0
            for documento in colecao.stream():
                batch.delete(documento.reference)
                quantidade += 1
                if quantidade >= _CHUNK_BATCH_SIZE:
                    batch.commit()
                    batch = db.batch()
                    quantidade = 0
            if quantidade:
                batch.commit()
    except Exception:
        logging.exception(
            "Não foi possível remover o snapshot antigo do workspace %s.",
            referencia_workspace.id,
        )


def _confirmar_snapshot_ativo(referencia_workspace, snapshot_id):
    try:
        documento = referencia_workspace.get().to_dict() or {}
    except Exception:
        logging.exception(
            "Não foi possível confirmar o snapshot do workspace %s.",
            referencia_workspace.id,
        )
        return None
    if documento.get("_snapshot_id") == snapshot_id:
        return documento
    _excluir_snapshot(referencia_workspace, snapshot_id)
    return {}


def autenticar_usuario(email, senha, operacao):
    if not FIREBASE_WEB_API_KEY:
        st.error("Configure FIREBASE_WEB_API_KEY nos secrets da aplicação.")
        return None

    url = (
        "https://identitytoolkit.googleapis.com/v1/"
        f"accounts:{operacao}?key={FIREBASE_WEB_API_KEY}"
    )
    try:
        resposta = requests.post(
            url,
            json={"email": email, "password": senha, "returnSecureToken": True},
            timeout=15,
        )
    except requests.RequestException as erro:
        st.error(f"Não foi possível conectar ao Firebase Authentication: {erro}")
        return None

    try:
        resultado = resposta.json()
    except ValueError:
        st.error("O Firebase Authentication retornou uma resposta inválida.")
        return None

    if not resposta.ok:
        detalhe = resultado.get("error", {}).get("message", "Erro desconhecido")
        st.error(f"Falha na autenticação: {detalhe}")
        return None

    uid = resultado.get("localId")
    email_autenticado = resultado.get("email", email)
    if not uid:
        st.error("A resposta do Firebase Authentication não contém o UID do usuário.")
        return None

    return {"uid": uid, "email": email_autenticado}

def solicitar_redefinicao_senha(email):
    if not FIREBASE_WEB_API_KEY:
        st.error("Configure FIREBASE_WEB_API_KEY nos secrets da aplicação.")
        return
    if not email or not email.strip():
        st.error("Informe o e-mail cadastrado.")
        return

    url = (
        "https://identitytoolkit.googleapis.com/v1/"
        f"accounts:sendOobCode?key={FIREBASE_WEB_API_KEY}"
    )
    try:
        resposta = requests.post(
            url,
            json={"requestType": "PASSWORD_RESET", "email": email.strip()},
            timeout=15,
        )
    except requests.RequestException as erro:
        st.error(f"Não foi possível solicitar a redefinição de senha: {erro}")
        return

    try:
        resultado = resposta.json()
    except ValueError:
        st.error("O Firebase Authentication retornou uma resposta inválida.")
        return

    if not resposta.ok:
        detalhe = resultado.get("error", {}).get("message", "Erro desconhecido")
        st.error(f"Não foi possível enviar o e-mail de redefinição: {detalhe}")
        return

    st.success("E-mail de redefinição enviado. Verifique sua caixa de entrada.")

def obter_workspace_usuario(user_uid):
    referencia_usuario = db.collection("usuarios").document(user_uid)
    snapshot = referencia_usuario.get()
    perfil = snapshot.to_dict() if snapshot.exists else {}
    workspace_id = perfil.get("workspace_id") if perfil else None

    if not isinstance(workspace_id, str) or not workspace_id.strip():
        workspace_id = f"ws_{user_uid[:8]}"
        referencia_usuario.set({"workspace_id": workspace_id}, merge=True)

    return workspace_id


def validar_acesso_workspace(user_uid, workspace_id):
    if not isinstance(user_uid, str) or not user_uid.strip():
        raise PermissionError("O usuário não está autenticado.")
    if not isinstance(workspace_id, str) or not workspace_id.strip():
        raise PermissionError("O workspace solicitado é inválido.")

    snapshot = db.collection("usuarios").document(user_uid).get()
    perfil = snapshot.to_dict() if snapshot.exists else {}
    if not perfil or perfil.get("workspace_id") != workspace_id:
        raise PermissionError(
            "Sua conta não possui vínculo autorizado com este workspace."
        )


def conectar_workspace_usuario(user_uid, workspace_id):
    if not isinstance(user_uid, str) or not user_uid.strip():
        raise ValueError("Não foi possível identificar o usuário atual.")
    workspace_id = workspace_id.strip() if isinstance(workspace_id, str) else ""
    if not workspace_id or "/" in workspace_id:
        raise ValueError("Informe um código de workspace válido.")

    vinculos = (
        db.collection("usuarios")
        .where("workspace_id", "==", workspace_id)
        .limit(1)
        .get()
    )
    if not vinculos:
        raise ValueError(
            "Não encontramos um workspace registrado com esse código."
        )

    db.collection("usuarios").document(user_uid).set(
        {"workspace_id": workspace_id}, merge=True
    )
    validar_acesso_workspace(user_uid, workspace_id)
    return workspace_id


def restaurar_workspace_usuario(user_uid):
    if not isinstance(user_uid, str) or not user_uid.strip():
        raise ValueError("Não foi possível identificar o usuário atual.")
    workspace_id = f"ws_{user_uid[:8]}"
    db.collection("usuarios").document(user_uid).set(
        {"workspace_id": workspace_id}, merge=True
    )
    validar_acesso_workspace(user_uid, workspace_id)
    return workspace_id


def dados_iniciais():
    return {
        "lancamentos": [],
        "recorrencias": [],
        "membros": ["Pessoa 1", "Pessoa 2"],
        "modo_divisao_padrao": "50/50",
        "porcentagem_manual_p1": 50.0,
        "categorias": CATEGORIAS_PADRAO.copy(),
        "orcamentos": {},
        "icones_categorias": {},
        "acertos": [],
        "antecipacoes": [],
        "rendas": {},
        "dividas": [],
        "financiamentos": [],
        "contratos": [],
        "metas": {},
        "meta_mensal": 0.0,
        "preset_lancamento": {
            "ativo": False,
            "tipo": "Despesa",
            "forma_pagamento": "PIX",
            "categoria": CATEGORIAS_PADRAO[0],
            "pessoa": "Pessoa 1",
            "pagador": "Pessoa 1",
            "classificacao": "Essencial",
            "mes_referencia_modo": "padrao",
            "mes_referencia_especifico": None,
        },
    }


def avisos_dados_legados(dados):
    contratos = dados.get("contratos", [])
    if not isinstance(contratos, list):
        return [
            "A lista de contratos está em formato inválido; "
            "revise os dados do workspace."
        ]

    registros_invalidos = []
    for indice, contrato in enumerate(contratos, start=1):
        vencimento = contrato.get("vencimento") if isinstance(contrato, dict) else None
        try:
            if not isinstance(vencimento, str) or not vencimento.strip():
                raise ValueError
            date.fromisoformat(vencimento)
            if isinstance(contrato, dict):
                int(contrato.get("antecedencia_dias", 30))
        except (TypeError, ValueError, OverflowError):
            nome = (
                contrato.get("empresa")
                if isinstance(contrato, dict)
                else None
            ) or f"registro {indice}"
            registros_invalidos.append(str(nome))

    if not registros_invalidos:
        return []

    exemplos = ", ".join(registros_invalidos[:5])
    if len(registros_invalidos) > 5:
        exemplos += ", ..."
    return [
        f"{len(registros_invalidos)} contrato(s) têm vencimento inválido "
        f"ou dados incompletos ({exemplos}). Revise-os na página Contratos."
    ]


def carregar_dados(user_uid=None):
    _registrar_chamada_workspace("carregar_dados")
    if user_uid is None:
        usuario = st.session_state.get("user", {})
        user_uid = usuario.get("uid") if isinstance(usuario, dict) else None
    workspace_id = st.session_state["workspace_id"]
    validar_acesso_workspace(user_uid, workspace_id)
    referencia = db.collection("workspaces").document(workspace_id)
    for _ in range(3):
        snapshot = referencia.get()
        dados_raw = snapshot.to_dict() if snapshot.exists else None
        versao = _versao_documento_workspace(dados_raw or {})
        formato_armazenamento = (dados_raw or {}).get("_storage_format", 1)
        snapshot_id = (dados_raw or {}).get("_snapshot_id")
        if (
            isinstance(formato_armazenamento, bool)
            or not isinstance(formato_armazenamento, int)
            or formato_armazenamento
            not in (1, _WORKSPACE_STORAGE_FORMAT)
        ):
            raise ValueError("O formato de armazenamento do workspace é inválido.")
        if dados_raw is not None:
            dados_raw.pop("_version", None)
            dados_raw.pop("_storage_format", None)
            dados_raw.pop("_snapshot_id", None)
            snapshot_counts = dados_raw.pop("_snapshot_counts", None)
            dados_raw.pop("updated_at", None)
            dados_raw.pop("updated_by_uid", None)
        else:
            snapshot_counts = None
        dados = descriptografar_dados(dados_raw)
        if formato_armazenamento != _WORKSPACE_STORAGE_FORMAT:
            break
        if not isinstance(snapshot_id, str) or not snapshot_id:
            snapshot_atual = referencia.get().to_dict() or {}
            if snapshot_atual.get("_snapshot_id") != snapshot_id:
                continue
            raise ValueError("O snapshot do workspace está ausente ou inválido.")
        if not isinstance(snapshot_counts, dict):
            raise ValueError("A contagem de chunks do workspace é inválida.")

        snapshot_ref = referencia.collection("_snapshots").document(snapshot_id)
        snapshot_invalido = False
        for campo in _WORKSPACE_SPLIT_FIELDS:
            quantidade_esperada = snapshot_counts.get(campo)
            if (
                isinstance(quantidade_esperada, bool)
                or not isinstance(quantidade_esperada, int)
                or quantidade_esperada < 0
            ):
                raise ValueError(f"A contagem de chunks de {campo} é inválida.")
            dados_lidos = []
            snapshots = sorted(
                snapshot_ref.collection(campo).stream(),
                key=lambda documento: documento.id,
            )
            if len(snapshots) != quantidade_esperada:
                snapshot_invalido = True
                break
            for documento in snapshots:
                chunk = descriptografar_dados(documento.to_dict())
                chave_payload = (
                    "entries" if campo == "antecipacoes_acerto" else "items"
                )
                valores = chunk.get(chave_payload)
                if not isinstance(valores, list):
                    snapshot_invalido = True
                    break
                dados_lidos.extend(valores)
            if snapshot_invalido:
                break
            if campo == "antecipacoes_acerto":
                dados[campo] = dict(dados_lidos)
            else:
                dados[campo] = dados_lidos
        if snapshot_invalido:
            snapshot_atual = referencia.get().to_dict() or {}
            if snapshot_atual.get("_snapshot_id") != snapshot_id:
                continue
            raise ValueError("Um chunk do workspace está ausente ou inválido.")
        snapshot_atual = referencia.get().to_dict() or {}
        if snapshot_atual.get("_snapshot_id") != snapshot_id:
            continue
        break
    else:
        raise RuntimeError(
            "O workspace mudou durante a leitura. Tente recarregar os dados."
        )
    membros_ausentes = "membros" not in dados
    dados.setdefault("lancamentos", [])
    dados.setdefault("recorrencias", [])
    dados.setdefault("categorias", CATEGORIAS_PADRAO.copy())
    dados.setdefault("orcamentos", {})
    if not isinstance(dados.get("icones_categorias"), dict):
        dados["icones_categorias"] = {}
    dados.setdefault("acertos", [])
    dados.setdefault("antecipacoes", [])
    dados.setdefault("rendas", {})
    dados.setdefault("dividas", [])
    dados.setdefault("financiamentos", [])
    dados.setdefault("contratos", [])
    dados.setdefault("metas", {})
    dados.setdefault("meta_mensal", 0.0)
    dados.setdefault("membros", ["Pessoa 1", "Pessoa 2"])
    categorias_preset = dados.get("categorias")
    categoria_preset = (
        categorias_preset[0]
        if isinstance(categorias_preset, list) and categorias_preset else None
    )
    membros_preset = dados.get("membros")
    pessoa_preset = (
        membros_preset[0]
        if isinstance(membros_preset, list) and membros_preset else "Pessoa 1"
    )
    dados.setdefault(
        "preset_lancamento",
        {
            "ativo": False,
            "tipo": "Despesa",
            "forma_pagamento": "PIX",
            "categoria": categoria_preset,
            "pessoa": pessoa_preset,
            "pagador": pessoa_preset,
            "classificacao": "Essencial",
            "mes_referencia_modo": "padrao",
            "mes_referencia_especifico": None,
        },
    )
    dados.setdefault("modo_divisao_padrao", "50/50")
    dados.setdefault("porcentagem_manual_p1", 50.0)
    if dados["modo_divisao_padrao"] not in {"50/50", "proporcional", "manual"}:
        dados["modo_divisao_padrao"] = "50/50"
    dados["porcentagem_manual_p1"] = min(
        max(float(dados["porcentagem_manual_p1"]), 0.0), 100.0
    )

    if membros_ausentes:
        possui_nomes_legados = any(
            item.get(campo) in {"Jeany", "Rafael", "Jeany e Rafael"}
            for colecao, campos in (
                ("lancamentos", ("pessoa", "pagador", "antecipado_por")),
                ("acertos", ("devedor", "credor")),
                ("dividas", ("pessoa",)),
                ("financiamentos", ("pessoa",)),
            )
            for item in dados[colecao]
            for campo in campos
        ) or any(
            any(nome in renda_mes for nome in ("Jeany", "Rafael"))
            for renda_mes in dados["rendas"].values()
        )
        if possui_nomes_legados:
            dados["membros"] = ["Jeany", "Rafael"]

    for l in dados["lancamentos"]:
        l.setdefault("pessoa", "Não informado")
        l.setdefault("eh_parcela", False)
        l.setdefault("mes_referencia", l.get("data", "")[:7])
        l.setdefault("pagador", l.get("pessoa", "Não informado"))
        l.setdefault("classificacao", "Essencial")
        l.setdefault("antecipado", False)
        l.setdefault("antecipado_por", None)
    st.session_state[_chave_versao_workspace(workspace_id)] = versao
    return dados

def salvar_dados(dados, *, sobrescrever_conflito=False):
    _registrar_chamada_workspace("salvar_dados")
    workspace_id = st.session_state["workspace_id"]
    chave_versao = _chave_versao_workspace(workspace_id)
    versao_esperada = st.session_state.get(chave_versao)
    referencia = db.collection("workspaces").document(workspace_id)
    if sobrescrever_conflito:
        try:
            documento_remoto = referencia.get().to_dict() or {}
            versao_esperada = _versao_documento_workspace(documento_remoto)
        except (GoogleAPIError, TypeError, ValueError) as erro:
            _guardar_dados_pendentes(dados, workspace_id, conflito=True)
            st.error(
                f"Não foi possível confirmar a revisão remota para sobrescrever: "
                f"{erro}"
            )
            return False
    if versao_esperada is None:
        _guardar_dados_pendentes(dados, workspace_id)
        st.error(
            "Não foi possível confirmar a versão dos dados. "
            "Recarregue o workspace antes de salvar."
        )
        return False

    snapshot_anterior = None
    snapshot_id = str(uuid.uuid4())
    manifesto_tentado = False
    try:
        metadados, documentos_chunks = _preparar_snapshot(dados)
        snapshot_atual = {
            "payload": criptografar_dados(metadados),
            "_version": 0,
            "_storage_format": _WORKSPACE_STORAGE_FORMAT,
            "_snapshot_id": snapshot_id,
            "_snapshot_counts": {
                campo: len(documentos_chunks.get(campo, []))
                for campo in _WORKSPACE_SPLIT_FIELDS
            },
        }
        _avisar_tamanho_documento(
            f"workspaces/{workspace_id}", snapshot_atual
        )
        _gravar_snapshot(referencia, snapshot_id, documentos_chunks)

        @firestore.transactional
        def salvar_com_versao(transaction):
            snapshot = referencia.get(transaction=transaction)
            documento = snapshot.to_dict() if snapshot.exists else {}
            versao_atual = _versao_documento_workspace(documento)
            if versao_atual != versao_esperada:
                raise ConflitoVersaoWorkspace
            nova_versao = versao_atual + 1
            snapshot_atual["_version"] = nova_versao
            snapshot_atual["updated_at"] = datetime.now(
                timezone.utc
            ).isoformat()
            usuario = st.session_state.get("user", {})
            uid = usuario.get("uid") if isinstance(usuario, dict) else None
            snapshot_atual["updated_by_uid"] = uid
            nonlocal snapshot_anterior
            snapshot_anterior = documento.get("_snapshot_id")
            transaction.set(
                referencia,
                snapshot_atual,
            )
            return nova_versao

        manifesto_tentado = True
        nova_versao = salvar_com_versao(db.transaction())
        st.session_state[chave_versao] = nova_versao
        st.session_state.pop("_workspace_conflict", None)
        _excluir_snapshot(referencia, snapshot_anterior)
        pendente = st.session_state.get("_workspace_pending")
        if (
            isinstance(pendente, dict)
            and pendente.get("workspace_id") == workspace_id
            and pendente.get("data") == dados
        ):
            st.session_state.pop("_workspace_pending", None)
        return True
    except ConflitoVersaoWorkspace:
        _excluir_snapshot(referencia, snapshot_id)
        st.session_state["_workspace_conflict"] = True
        _guardar_dados_pendentes(dados, workspace_id, conflito=True)
        st.error(
            "Conflito de revisão: este workspace avançou desde o carregamento. "
            "Revise os dados remotos antes de tentar novamente."
        )
        return False
    except Exception as e:
        if manifesto_tentado:
            snapshot_confirmado = _confirmar_snapshot_ativo(
                referencia, snapshot_id
            )
        else:
            _excluir_snapshot(referencia, snapshot_id)
            snapshot_confirmado = {}
        if snapshot_confirmado is not None:
            if snapshot_confirmado:
                st.session_state[chave_versao] = _versao_documento_workspace(
                    snapshot_confirmado
                )
                st.session_state.pop("_workspace_conflict", None)
                _excluir_snapshot(referencia, snapshot_anterior)
                st.warning(
                    "O Firestore confirmou a gravação após uma resposta inesperada."
                )
                pendente = st.session_state.get("_workspace_pending")
                if (
                    isinstance(pendente, dict)
                    and pendente.get("workspace_id") == workspace_id
                    and pendente.get("data") == dados
                ):
                    st.session_state.pop("_workspace_pending", None)
                return True
        _guardar_dados_pendentes(dados, workspace_id)
        st.error(f"Erro ao salvar no Firestore: {e}")
        return False


def obter_diagnostico_workspace():
    usuario = st.session_state.get("user", {})
    user_uid = usuario.get("uid") if isinstance(usuario, dict) else None
    workspace_id = st.session_state["workspace_id"]
    validar_acesso_workspace(user_uid, workspace_id)
    referencia = db.collection("workspaces").document(workspace_id)
    snapshot = referencia.get()
    documento = snapshot.to_dict() if snapshot.exists else None
    if not documento:
        return {
            "chunk_count": 0,
            "largest_chunk_bytes": 0,
            "total_bytes": 0,
            "updated_at": None,
            "snapshot_counts": {},
        }

    tamanho_total = _tamanho_aproximado_documento(documento)
    maior_chunk = 0
    contagem_chunks = 0
    snapshot_id = documento.get("_snapshot_id")
    if isinstance(snapshot_id, str) and snapshot_id:
        snapshot_ref = referencia.collection("_snapshots").document(snapshot_id)
        for campo in _WORKSPACE_SPLIT_FIELDS:
            for chunk_snapshot in snapshot_ref.collection(campo).stream():
                tamanho_chunk = _tamanho_aproximado_documento(
                    chunk_snapshot.to_dict() or {}
                )
                maior_chunk = max(maior_chunk, tamanho_chunk)
                tamanho_total += tamanho_chunk
                contagem_chunks += 1

    return {
        "chunk_count": contagem_chunks,
        "largest_chunk_bytes": maior_chunk,
        "total_bytes": tamanho_total,
        "updated_at": documento.get("updated_at"),
        "snapshot_counts": documento.get("_snapshot_counts", {}),
    }

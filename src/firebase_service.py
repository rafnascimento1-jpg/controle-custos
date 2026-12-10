import base64
import json
import os

import firebase_admin
import requests
import streamlit as st
from firebase_admin import credentials, firestore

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

def carregar_dados():
    referencia = db.collection("workspaces").document(
        st.session_state["workspace_id"]
    )
    snapshot = referencia.get()
    dados_raw = snapshot.to_dict() if snapshot.exists else None
    dados = descriptografar_dados(dados_raw)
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
    return dados

def salvar_dados(dados):
    try:
        conteudo_criptografado = criptografar_dados(dados)
        db.collection("workspaces").document(
            st.session_state["workspace_id"]
        ).set({"payload": conteudo_criptografado})
        return True
    except Exception as e:
        st.error(f"Erro ao salvar no Firestore: {e}")
        return False

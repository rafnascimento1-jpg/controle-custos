import json

import streamlit as st
from cryptography.fernet import Fernet, InvalidToken


def obter_fernet():
    chave = st.secrets["CHAVE_CRIPTOGRAFIA"]
    if isinstance(chave, str):
        chave = chave.encode("utf-8")
    return Fernet(chave)


def criptografar_dados(dados_dict):
    dados_json = json.dumps(dados_dict, ensure_ascii=False)
    dados_cifrados = obter_fernet().encrypt(dados_json.encode("utf-8"))
    return dados_cifrados.decode("utf-8")


def descriptografar_dados(dados_raw):
    if not dados_raw:
        return _dados_iniciais()
    if not isinstance(dados_raw, dict):
        st.error("Os dados lidos do Firestore não estão em um formato válido.")
        return _dados_iniciais()
    if "payload" not in dados_raw:
        return dados_raw

    try:
        dados_cifrados_str = dados_raw["payload"]
        if not isinstance(dados_cifrados_str, str):
            raise TypeError("O payload criptografado deve ser uma string.")
        dados_json = obter_fernet().decrypt(
            dados_cifrados_str.encode("utf-8")
        ).decode("utf-8")
        dados = json.loads(dados_json)
        if not isinstance(dados, dict):
            raise ValueError("O conteúdo descriptografado não é um dicionário.")
        return dados
    except (InvalidToken, KeyError, TypeError, ValueError) as erro:
        st.error(f"Não foi possível descriptografar os dados: {erro}")
        return dados_raw


def _dados_iniciais():
    return {
        "lancamentos": [],
        "membros": ["Pessoa 1", "Pessoa 2"],
        "modo_divisao_padrao": "50/50",
        "porcentagem_manual_p1": 50.0,
        "categorias": [
            "Alimentação", "Transporte", "Moradia", "Lazer", "Saúde",
            "Educação", "Compras", "Contas", "Outros",
        ],
        "orcamentos": {},
        "acertos": [],
        "antecipacoes": [],
        "rendas": {},
        "dividas": [],
        "financiamentos": [],
        "metas": {},
        "meta_mensal": 0.0,
    }

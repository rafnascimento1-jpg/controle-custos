import streamlit as st
import requests
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
from datetime import datetime, date, timedelta
import json
import os
import base64
import math
import uuid
import calendar
import pytz
from html import escape as html_escape
import firebase_admin
from firebase_admin import credentials, firestore
from crypto_utils import criptografar_dados, descriptografar_dados

st.set_page_config(page_title="Controle de Custos", page_icon="💰", layout="wide")

# ======================= CONFIG =======================
px.defaults.template = "plotly_dark"
px.defaults.color_discrete_sequence = [
    "#10b981", "#60a5fa", "#f59e0b", "#a78bfa", "#f87171", "#22d3ee"
]
FUSO = pytz.timezone('America/Sao_Paulo')

CATEGORIAS_PADRAO = ["Alimentação", "Transporte", "Moradia", "Lazer",
                     "Saúde", "Educação", "Compras", "Contas", "Outros"]
FORMAS_PAGAMENTO = ["Crédito", "PIX", "Débito", "Dinheiro", "Boleto", "Transferência"]
CLASSIFICACOES = ["Essencial", "Não Essencial"]

if not firebase_admin._apps:
    if os.path.exists("firebase-key.json"):
        # No seu PC: lê do arquivo local
        cred = credentials.Certificate("firebase-key.json")
    else:
        # Na nuvem: lê do Base64 no Secrets e converte para JSON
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

# Tema Dark Slate com acentos Emerald.
st.markdown("""
<style>
:root {
    color-scheme: dark;
    --slate-bg: #0f172a;
    --slate-surface: #1e293b;
    --slate-border: #334155;
    --slate-text: #f8fafc;
    --slate-muted: #94a3b8;
    --emerald: #10b981;
    --emerald-hover: #059669;
}
.stApp {
    background-color: var(--slate-bg);
    color: var(--slate-text);
}
[data-testid="stHeader"] {
    background-color: rgba(15, 23, 42, 0.88);
}
[data-testid="stSidebar"] {
    background-color: #111c31;
    border-right: 1px solid var(--slate-border);
}
[data-testid="stSidebar"] > div:first-child {
    background-color: transparent;
}
.main-title {
    font-size: 2.2rem !important;
    font-weight: 700 !important;
    color: var(--slate-text) !important;
    margin-bottom: 0 !important;
    display: inline-block !important;
}
.subtitle {
    color: var(--slate-muted);
    font-size: 0.9rem;
    margin-top: -5px;
    margin-bottom: 1.25rem;
}
[data-testid="stMetric"] {
    background-color: var(--slate-surface);
    border: 1px solid var(--slate-border);
    padding: 1rem 1.15rem;
    border-radius: 12px;
    box-shadow: 0 4px 14px rgba(2, 6, 23, 0.16);
    overflow: visible !important;
    min-width: 0 !important;
    min-height: 7rem;
}
[data-testid="stMetricLabel"] {
    font-size: 0.82rem;
    font-weight: 500;
    color: var(--slate-muted);
    white-space: normal !important;
    line-height: 1.4;
}
[data-testid="stMetricValue"] {
    font-size: clamp(1.25rem, 2vw, 1.65rem);
    font-weight: 650;
    color: var(--slate-text);
    white-space: normal !important;
    overflow-wrap: anywhere !important;
    word-break: break-word !important;
    line-height: 1.25 !important;
    margin-top: 0.15rem;
}
[data-testid="stMetricDelta"] {
    font-size: 0.8rem;
}
.stButton > button {
    box-sizing: border-box;
    border-radius: 9px;
    font-weight: 550;
    min-height: 2.6rem;
    padding: 0.45rem 0.85rem;
    transition: background-color 0.18s ease, border-color 0.18s ease,
                box-shadow 0.18s ease, transform 0.18s ease;
}
[data-testid="column"] .stButton > button {
    width: 100%;
}
.stButton > button:not([kind="primary"]) {
    background-color: var(--slate-surface);
    border: 1px solid var(--slate-border);
    color: var(--slate-text);
}
.stButton > button:not([kind="primary"]):hover {
    background-color: #29384f;
    border-color: #475569;
    box-shadow: 0 3px 10px rgba(2, 6, 23, 0.24);
    transform: translateY(-1px);
}
.stButton > button:focus-visible {
    outline: 2px solid var(--emerald);
    outline-offset: 2px;
}
.stButton > button[kind="primary"] {
    background: linear-gradient(135deg, var(--emerald), var(--emerald-hover));
    border: none;
    color: var(--slate-text);
}
.stButton > button[kind="primary"]:hover {
    background: linear-gradient(135deg, #34d399, var(--emerald));
    box-shadow: 0 4px 14px rgba(16, 185, 129, 0.2);
    transform: translateY(-1px);
}
[data-testid="stExpander"] {
    border: 1px solid var(--slate-border);
    border-radius: 12px;
    background-color: var(--slate-surface);
}
[data-testid="stVerticalBlockBorderWrapper"] {
    border-color: var(--slate-border);
    border-radius: 12px;
}
.stTextInput input,
.stNumberInput input,
.stDateInput input,
.stTextArea textarea {
    border-radius: 9px !important;
    background-color: var(--slate-surface) !important;
    color: var(--slate-text) !important;
    border-color: var(--slate-border) !important;
}
.stTextInput input:focus,
.stNumberInput input:focus,
.stDateInput input:focus,
.stTextArea textarea:focus {
    border-color: var(--emerald) !important;
    box-shadow: 0 0 0 1px var(--emerald) !important;
}
.stTextInput input::placeholder,
.stNumberInput input::placeholder,
.stDateInput input::placeholder,
.stTextArea textarea::placeholder {
    color: var(--slate-muted) !important;
}
[data-baseweb="select"] > div {
    border-radius: 9px !important;
    background-color: var(--slate-surface) !important;
    border-color: var(--slate-border) !important;
    color: var(--slate-text) !important;
}
[data-baseweb="popover"] [role="listbox"],
[data-baseweb="popover"] [role="option"] {
    background-color: var(--slate-surface);
    color: var(--slate-text);
}
[data-baseweb="popover"] [role="option"]:hover,
[data-baseweb="popover"] [aria-selected="true"] {
    background-color: #29384f;
}
hr {
    margin: 1.35rem 0;
    border: none;
    border-top: 1px solid var(--slate-border);
}
[data-testid="stAlert"] {
    border-radius: 11px;
}
[data-testid="stSegmentedControl"] {
    margin-bottom: 0.75rem;
    padding: 4px;
    border: 1px solid var(--slate-border);
    border-radius: 11px;
    background-color: var(--slate-surface);
}
[data-testid="stSegmentedControl"] button {
    min-height: 2.55rem;
    border-radius: 8px;
    color: var(--slate-muted);
    transition: color 0.18s ease, background-color 0.18s ease;
}
[data-testid="stSegmentedControl"] button[aria-checked="true"] {
    background-color: var(--emerald) !important;
    color: #052e25 !important;
    font-weight: 650;
}
[data-testid="stTabs"] [role="tab"] {
    color: var(--slate-muted);
}
[data-testid="stTabs"] [role="tab"][aria-selected="true"] {
    color: var(--emerald);
}
[data-testid="stTabs"] [data-baseweb="tab-highlight"] {
    background-color: var(--emerald);
}
[data-testid="stTable"],
[data-testid="stDataFrame"] {
    border: 1px solid var(--slate-border);
    border-radius: 10px;
    overflow: hidden;
}
table {
    color: var(--slate-text);
}
thead tr th {
    background-color: #26364c !important;
    color: var(--slate-text) !important;
    border-bottom: 1px solid var(--slate-border) !important;
}
tbody tr {
    background-color: var(--slate-surface);
    color: var(--slate-text);
}
tbody tr:nth-child(even) {
    background-color: #202f45;
}
.tab-header {
    background: linear-gradient(120deg, rgba(16, 185, 129, 0.11), rgba(30, 41, 59, 0.72));
    padding: 1.1rem 1.25rem;
    border: 1px solid var(--slate-border);
    border-left: 4px solid var(--emerald);
    border-radius: 12px;
    margin-bottom: 1rem;
}
.tab-header-title {
    font-size: 1.3rem;
    font-weight: 650;
    color: var(--slate-text);
}
.tab-header-description {
    color: var(--slate-muted);
    font-size: 0.9rem;
    line-height: 1.5;
    margin-top: 0.3rem;
}
@media (max-width: 640px) {
    .main-title, div[style*="font-size: 2.2rem"] {
        font-size: 1.5rem !important;
    }
    [data-testid="stMetric"] {
        padding: 0.8rem !important;
        min-height: 6rem;
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.72rem !important;
    }
    [data-testid="stMetricValue"] {
        font-size: 1.1rem !important;
        overflow-wrap: anywhere !important;
        word-break: break-word !important;
    }
    [data-testid="column"] {
        min-width: 48% !important;
        flex: 1 1 48% !important;
    }
    [data-testid="stMetricValue"] > div {
        overflow-wrap: anywhere !important;
        word-break: break-word !important;
    }
    .stButton > button {
        min-height: 2.6rem;
        padding-inline: 0.35rem;
    }
    .tab-header {
        padding: 0.9rem 1rem;
    }
}
@media (prefers-reduced-motion: reduce) {
    *,
    *::before,
    *::after {
        transition-duration: 0.01ms !important;
        scroll-behavior: auto !important;
    }
}
</style>
""", unsafe_allow_html=True)

if "user" not in st.session_state:
    st.title("💰 Controle de Custos")
    aba_entrar, aba_cadastro, aba_redefinir = st.tabs([
        "🔒 Entrar", "📝 Criar Conta", "🔑 Esqueci a Senha"
    ])

    with aba_entrar:
        with st.form("form_entrar"):
            email_entrar = st.text_input("E-mail", key="email_entrar")
            senha_entrar = st.text_input("Senha", type="password", key="senha_entrar")
            enviar_login = st.form_submit_button("Entrar", type="primary")
        if enviar_login:
            usuario = autenticar_usuario(email_entrar, senha_entrar, "signInWithPassword")
            if usuario:
                st.session_state["user"] = usuario
                st.rerun()

    with aba_cadastro:
        with st.form("form_cadastro"):
            email_cadastro = st.text_input("E-mail", key="email_cadastro")
            senha_cadastro = st.text_input("Senha", type="password", key="senha_cadastro")
            enviar_cadastro = st.form_submit_button("Criar Conta", type="primary")
        if enviar_cadastro:
            usuario = autenticar_usuario(email_cadastro, senha_cadastro, "signUp")
            if usuario:
                st.session_state["user"] = usuario
                st.rerun()

    with aba_redefinir:
        with st.form("form_redefinir_senha"):
            email_redefinir = st.text_input(
                "E-mail cadastrado", key="email_redefinir_senha"
            )
            enviar_redefinicao = st.form_submit_button(
                "Enviar e-mail de redefinição", type="primary"
            )
        if enviar_redefinicao:
            solicitar_redefinicao_senha(email_redefinir)

    st.stop()

if "workspace_id" not in st.session_state:
    try:
        st.session_state["workspace_id"] = obter_workspace_usuario(
            st.session_state["user"]["uid"]
        )
    except Exception as erro:
        st.error(f"Erro ao carregar o workspace do Firestore: {erro}")
        st.stop()

CURRENT_WORKSPACE_ID = st.session_state["workspace_id"]


def obter_opcoes_membros(dados):
    membros = dados.get("membros", ["Pessoa 1", "Pessoa 2"])
    if (
        not isinstance(membros, list)
        or len(membros) < 2
        or not all(isinstance(membro, str) and membro.strip() for membro in membros[:2])
        or membros[0].strip().casefold() == membros[1].strip().casefold()
    ):
        membros = ["Pessoa 1", "Pessoa 2"]
    p1, p2 = (membro.strip() for membro in membros[:2])
    opcao_conjunta = f"{p1} e {p2}"
    return p1, p2, opcao_conjunta, [p1, p2, opcao_conjunta]


def renomear_membros_dados(dados, membros_antigos, membros_novos):
    p1_antigo, p2_antigo = membros_antigos
    p1_novo, p2_novo = membros_novos
    nomes = {
        p1_antigo: p1_novo,
        p2_antigo: p2_novo,
        f"{p1_antigo} e {p2_antigo}": f"{p1_novo} e {p2_novo}",
    }

    for lancamento in dados["lancamentos"]:
        for campo in ("pessoa", "pagador", "antecipado_por"):
            if lancamento.get(campo) in nomes:
                lancamento[campo] = nomes[lancamento[campo]]

    for colecao in ("dividas", "financiamentos"):
        for item in dados[colecao]:
            if item.get("pessoa") in nomes:
                item["pessoa"] = nomes[item["pessoa"]]

    for acerto in dados["acertos"]:
        for campo in ("devedor", "credor"):
            if acerto.get(campo) in nomes:
                acerto[campo] = nomes[acerto[campo]]

    for renda_mes in dados["rendas"].values():
        valores_antigos = (
            renda_mes.get(p1_antigo, 0.0),
            renda_mes.get(p2_antigo, 0.0),
        )
        if p1_antigo != p1_novo:
            renda_mes.pop(p1_antigo, None)
        if p2_antigo != p2_novo:
            renda_mes.pop(p2_antigo, None)
        renda_mes[p1_novo], renda_mes[p2_novo] = valores_antigos


def dados_iniciais():
    return {
        "lancamentos": [],
        "membros": ["Pessoa 1", "Pessoa 2"],
        "modo_divisao_padrao": "50/50",
        "porcentagem_manual_p1": 50.0,
        "categorias": CATEGORIAS_PADRAO.copy(),
        "orcamentos": {},
        "acertos": [],
        "rendas": {},
        "dividas": [],
        "financiamentos": [],
        "metas": {},
        "meta_mensal": 0.0,
    }

# ======================= HELPERS =======================
def fmt_moeda(v):
    # Verifica se o modo privacidade está ativado
    if "mostrar_valores" in st.session_state and not st.session_state["mostrar_valores"]:
        return "R$ •••••"

    return f"R$ {v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def somar_meses(data_base, meses):
    mes = data_base.month - 1 + meses
    ano = data_base.year + mes // 12
    mes = mes % 12 + 1
    return date(ano, mes, 1)


def calcular_parcelas(valor_total, n_parcelas):
    valor_centavos = round(valor_total * 100)
    base = valor_centavos // n_parcelas
    resto = valor_centavos - (base * n_parcelas)
    parcelas = [base / 100.0] * n_parcelas
    parcelas[-1] = (base + resto) / 100.0
    return parcelas


def carregar_dados():
    referencia = db.collection("workspaces").document(
        st.session_state["workspace_id"]
    )
    snapshot = referencia.get()
    dados_raw = snapshot.to_dict() if snapshot.exists else None
    dados = descriptografar_dados(dados_raw)
    membros_ausentes = "membros" not in dados
    dados.setdefault("lancamentos", [])
    dados.setdefault("categorias", CATEGORIAS_PADRAO.copy())
    dados.setdefault("orcamentos", {})
    dados.setdefault("acertos", [])
    dados.setdefault("rendas", {})
    dados.setdefault("dividas", [])
    dados.setdefault("financiamentos", [])
    dados.setdefault("metas", {})
    dados.setdefault("meta_mensal", 0.0)
    dados.setdefault("membros", ["Pessoa 1", "Pessoa 2"])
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


def lancamentos_df(dados):
    cols = ["id","data","tipo","valor","categoria","descricao","forma_pagamento",
            "pessoa","eh_parcela","mes_referencia","pagador","classificacao",
            "antecipado","antecipado_por"]
    if not dados.get("lancamentos"):
        return pd.DataFrame(columns=cols)
    df = pd.DataFrame(dados["lancamentos"])
    for coluna in cols:
        if coluna not in df.columns:
            df[coluna] = None
    df["_ordem_insercao"] = range(len(df))
    df["data"] = pd.to_datetime(df["data"], errors="coerce")
    df["valor"] = df["valor"].astype(float)
    df["pessoa"] = df.get("pessoa", "Não informado").fillna("Não informado")
    df["eh_parcela"] = df.get("eh_parcela", False).fillna(False).astype(bool)
    mes_referencia_padrao = df["data"].apply(
        lambda d: d.strftime("%Y-%m") if pd.notna(d) else ""
    )
    df["mes_referencia"] = df["mes_referencia"].fillna(mes_referencia_padrao)
    df["pagador"] = df.get("pagador", df["pessoa"]).fillna(df["pessoa"])
    df["classificacao"] = df.get("classificacao", "Essencial").fillna("Essencial")
    df["antecipado"] = df.get("antecipado", False).fillna(False).astype(bool)
    return (
        df.sort_values(
            ["data", "_ordem_insercao"],
            ascending=[False, False],
            na_position="last",
        )
        .drop(columns="_ordem_insercao")
        .reset_index(drop=True)
    )


def mes_ref_de(row):
    if row.get("mes_referencia"):
        return row["mes_referencia"]
    d = row.get("data")
    return d.strftime("%Y-%m") if d else ""


def get_renda(dados, mes, pessoa):
    return float(dados["rendas"].get(mes, {}).get(pessoa, 0.0))


def get_meta(dados, mes):
    return float(dados["metas"].get(mes, {}).get("despesa_total", 0.0))


def salvar_meta_mensal():
    valor_anterior = float(dados.get("meta_mensal", 0.0))
    dados["meta_mensal"] = float(st.session_state["rel_meta_mensal"])
    if not salvar_dados(dados):
        dados["meta_mensal"] = valor_anterior
        st.session_state["rel_meta_mensal"] = valor_anterior


def badge(texto, cor="verde"):
    """Retorna HTML de um badge colorido no tema Dark Slate."""
    cores = {
        "verde":    ("rgba(16, 185, 129, 0.16)", "#6ee7b7"),
        "amarelo":  ("rgba(245, 158, 11, 0.16)", "#fcd34d"),
        "vermelho": ("rgba(239, 68, 68, 0.16)", "#fca5a5"),
        "azul":     ("rgba(59, 130, 246, 0.16)", "#93c5fd"),
        "cinza":    ("rgba(148, 163, 184, 0.16)", "#cbd5e1"),
    }
    bg, fg = cores.get(cor, cores["cinza"])
    texto_seguro = html_escape(str(texto))
    return (f'<span style="display:inline-flex;align-items:center;'
            f'background:{bg};color:{fg};padding:3px 10px;'
            f'border:1px solid {fg}33;border-radius:999px;'
            f'font-size:0.74rem;font-weight:600;line-height:1.35;">'
            f'{texto_seguro}</span>')


def cabecalho_aba(icone, titulo, descricao):
    """Renderiza um cabeçalho padronizado para cada aba."""
    icone_seguro = html_escape(str(icone))
    titulo_seguro = html_escape(str(titulo))
    descricao_segura = html_escape(str(descricao))
    st.markdown(f"""
    <div class="tab-header">
        <div class="tab-header-title">{icone_seguro} {titulo_seguro}</div>
        <div class="tab-header-description">{descricao_segura}</div>
    </div>
    """, unsafe_allow_html=True)


# ==================== CÁLCULO DE ACERTO ====================
def obter_divisao_p1(row, dados, p1, p2, divisao_conjunta=0.5):
    porcentagem_individual = row.get("porcentagem_p1")
    if porcentagem_individual is not None:
        try:
            porcentagem_individual = float(porcentagem_individual)
        except (TypeError, ValueError):
            porcentagem_individual = float("nan")
        if math.isfinite(porcentagem_individual):
            return min(max(porcentagem_individual / 100, 0), 1)

    modo_divisao = dados.get("modo_divisao_padrao", "50/50")
    if modo_divisao == "proporcional":
        mes = mes_ref_de(row)
        renda_p1 = get_renda(dados, mes, p1)
        renda_p2 = get_renda(dados, mes, p2)
        total_renda = renda_p1 + renda_p2
        return renda_p1 / total_renda if total_renda > 0 else 0.5
    if modo_divisao == "manual":
        porcentagem_manual_p1 = float(dados.get("porcentagem_manual_p1", 50.0))
        return min(max(porcentagem_manual_p1 / 100, 0), 1)
    return divisao_conjunta


def calcular_acerto(
    df_periodo, p1, p2, opcao_conjunta, dados, divisao_conjunta=0.5
):
    df_desp = df_periodo[df_periodo["tipo"] == "despesa"].copy()
    pago = {p1: 0.0, p2: 0.0}
    consumido = {p1: 0.0, p2: 0.0}

    for _, row in df_desp.iterrows():
        valor = float(row["valor"])
        divisao_p1 = obter_divisao_p1(row, dados, p1, p2, divisao_conjunta)
        divisao_p2 = 1 - divisao_p1

        pagador = row.get("pagador")
        dono = row.get("pessoa", "Não informado")
        antecipado = row.get("antecipado", False)
        antecipado_por = row.get("antecipado_por")
        if pd.notna(antecipado) and bool(antecipado) and pd.notna(antecipado_por):
            antecipado_por = str(antecipado_por).strip()
            if antecipado_por:
                pagador = antecipado_por

        # --- Quem pagou ---
        # Se o pagador não for um dos dois, assume que foi gasto conjunto
        # e distribui o "pago" proporcionalmente ao consumo (evita saldo fantasma).
        if pagador in pago:
            pago[pagador] += valor
        else:
            pago[p1] += valor * divisao_p1
            pago[p2] += valor * divisao_p2

        # --- Quem consumiu ---
        if dono == opcao_conjunta:
            consumido[p1] += valor * divisao_p1
            consumido[p2] += valor * divisao_p2
        elif dono in consumido:
            consumido[dono] += valor
        else:
            # Pessoa desconhecida → trata como conjunto
            consumido[p1] += valor * divisao_p1
            consumido[p2] += valor * divisao_p2

    saldo = {p: pago[p] - consumido[p] for p in pago}
    return {"pago": pago, "consumido": consumido, "saldo": saldo}

# ======================= SESSÃO / ESTADO GLOBAL =======================
if "dados" not in st.session_state:
    try:
        st.session_state.dados = carregar_dados()
    except Exception as e:
        st.error(f"Erro ao carregar dados do Firestore: {e}")
        st.stop()

dados = st.session_state.dados
p1, p2, opcao_conjunta, opcoes_pessoas = obter_opcoes_membros(dados)
opcoes_pagadores = [p1, p2]


def salvar_preferencia_divisao(campo, chave_widget):
    valor_anterior = dados.get(
        campo, "50/50" if campo == "modo_divisao_padrao" else 50.0
    )
    valor_novo = st.session_state[chave_widget]
    if campo == "modo_divisao_padrao":
        valor_novo = {
            "Padrão (50% / 50%)": "50/50",
            "Proporcional à Renda do Mês": "proporcional",
            "Personalizada (Porcentagem manual)": "manual",
        }[valor_novo]
    else:
        valor_novo = float(valor_novo)

    dados[campo] = valor_novo
    if not salvar_dados(dados):
        dados[campo] = valor_anterior
        st.session_state[chave_widget] = (
            {
                "50/50": "Padrão (50% / 50%)",
                "proporcional": "Proporcional à Renda do Mês",
                "manual": "Personalizada (Porcentagem manual)",
            }[valor_anterior]
            if campo == "modo_divisao_padrao"
            else float(valor_anterior)
        )


# 🆕 Mês de referência global (padrão: próximo mês)
if "mes_referencia_global" not in st.session_state:
    st.session_state.mes_referencia_global = somar_meses(date.today(), 1).strftime("%Y-%m")


# ======================= PÁGINAS =======================
def render_novo():
    cabecalho_aba("➕", "Novo Lançamento",
                  "Registre despesas e receitas. Compras no crédito podem ser parceladas.")

    if st.session_state.get("mensagem_sucesso_salvar"):
        st.success(st.session_state["mensagem_sucesso_salvar"])

    col1, col2 = st.columns(2)
    with col1:
        tipo = st.radio("Tipo", ["Despesa", "Receita"], horizontal=True, key="novo_tipo")

    with col2:
        data_lanc = st.date_input("Data", value=date.today(), key="novo_data")

    if tipo == "Despesa":
        forma = st.selectbox("Forma de pagamento", FORMAS_PAGAMENTO, key="novo_forma")
    else:
        forma = "—"

    eh_credito = (forma == "Crédito")
    parcelada = False
    if eh_credito:
        parcelada = st.checkbox("💳 Compra parcelada no cartão?", key="novo_parcelada")

    col3, col4, col5 = st.columns(3)
    with col3:
        if parcelada:
            valor_input = st.number_input("Valor TOTAL da compra (R$)", min_value=0.0,
                                          step=0.01, format="%.2f", key="novo_valor_total")
        else:
            valor_input = st.number_input("Valor (R$)", min_value=0.0, step=0.01,
                                          format="%.2f", value=0.0, key="novo_valor")
    with col4:
        categoria = st.selectbox("Categoria", dados["categorias"],
                                 index=0, key="novo_categoria")
    with col5:
        pessoa = st.selectbox("Para quem é o gasto", opcoes_pessoas, key="novo_pessoa")

    definir_divisao_especifica = False
    porcentagem_especifica_p1 = None
    if tipo == "Despesa" and pessoa == opcao_conjunta:
        definir_divisao_especifica = st.checkbox(
            "Definir divisão específica para este gasto?",
            key="novo_divisao_especifica",
        )
        if definir_divisao_especifica:
            porcentagem_especifica_p1 = st.slider(
                f"Parte de {p1} (%)",
                min_value=0,
                max_value=100,
                value=50,
                key="novo_porcentagem_p1",
            )

    classificacao = st.radio(
        "Classificação", CLASSIFICACOES, horizontal=True,
        help="Essencial: gastos fixos e necessários. Não Essencial: lazer, extras, etc.",
        key="novo_classificacao"
    )

    if tipo == "Despesa":
        pagador = st.selectbox(
            "Quem pagou (desembolsou o dinheiro)", opcoes_pagadores,
            help="Pode ser diferente de 'para quem é o gasto'.",
            key="novo_pagador"
        )
    else:
        pagador = pessoa

    mes_referencia_escolhido = None
    n_parcelas = 1
    parcela_inicial = 1
    mes_primeira = None

    if eh_credito and parcelada:
        colp1, colp2 = st.columns(2)
        with colp1:
            n_parcelas = st.number_input("Total de parcelas da compra",
                                         min_value=2, max_value=48, value=2, step=1,
                                         key="novo_n_parcelas")
        with colp2:
            parcela_inicial = st.number_input(
                "A partir da parcela nº",
                min_value=1, max_value=int(n_parcelas), value=1, step=1,
                help="Use 1 se está começando agora. Use 5, por exemplo, se já pagou 4.",
                key="novo_parcela_inicial"
            )
        mes_padrao = somar_meses(data_lanc, 1)
        mes_primeira = st.date_input("Mês da 1ª parcela a registrar",
                                     value=mes_padrao.replace(day=1),
                                     key="novo_mes_primeira")
        if valor_input > 0 and n_parcelas >= 2 and parcela_inicial <= n_parcelas:
            todas = calcular_parcelas(valor_input, n_parcelas)
            restantes = todas[parcela_inicial - 1:]
            ultima_mes = somar_meses(mes_primeira, len(restantes) - 1)
            aviso = (
                f"💡 Serão criadas **{len(restantes)} parcela(s)** "
                f"(da **{parcela_inicial}ª** à **{n_parcelas}ª**), "
                f"de **{fmt_moeda(restantes[0])}**. "
                f"1ª em **{mes_primeira.strftime('%m/%Y')}**, "
                f"última em **{ultima_mes.strftime('%m/%Y')}**."
            )
            if restantes[0] != restantes[-1]:
                aviso += f" (última: {fmt_moeda(restantes[-1])})"
            st.info(aviso)

    elif not parcelada:
        if eh_credito:
            mes_padrao = somar_meses(data_lanc, 1)
            mes_ref_input = st.date_input(
                "Fatura (mês de referência)",
                value=mes_padrao.replace(day=1),
                help="Compra no crédito pesa na fatura deste mês. Padrão: mês seguinte.",
                key="novo_mes_ref_input"
            )
            mes_referencia_escolhido = mes_ref_input.strftime("%Y-%m")
            st.info(
                f"💡 Esta compra de **{fmt_moeda(valor_input)}** vai pesar em "
                f"**{mes_ref_input.strftime('%m/%Y')}**."
            )
        elif tipo == "Despesa":
            lancar_mes_futuro = st.checkbox(
                "📅 Lançar para outro mês de referência (ex: acerto futuro)?",
                key="novo_lancar_futuro"
            )
            if lancar_mes_futuro:
                mes_padrao = somar_meses(data_lanc, 1)
                mes_ref_input = st.date_input(
                    "Mês de referência para acerto/relatório",
                    value=mes_padrao.replace(day=1),
                    key="novo_mes_ref_avista"
                )
                mes_referencia_escolhido = mes_ref_input.strftime("%Y-%m")

    descricao = st.text_input(
        "Descrição",
        value="",
        placeholder="Ex: Notebook Dell",
        key="novo_descricao"
    )

    data_lanc_str = data_lanc.strftime("%Y-%m-%d")
    descricao_salva = descricao or "—"
    if parcelada:
        valores_lancamentos = calcular_parcelas(valor_input, n_parcelas)[parcela_inicial - 1:]
    else:
        valores_lancamentos = [float(valor_input)]
    identidades_novos_lancamentos = [
        (data_lanc_str, float(valor), descricao_salva, pessoa)
        for valor in valores_lancamentos
    ]
    assinatura_formulario = (
        tipo, data_lanc_str, float(valor_input), categoria, classificacao,
        descricao, forma, pessoa, pagador, parcelada, n_parcelas,
        parcela_inicial, str(mes_primeira) if mes_primeira else None,
        mes_referencia_escolhido, definir_divisao_especifica,
        porcentagem_especifica_p1,
    )

    assinatura_pendente = st.session_state.get("lancamento_duplicado_pendente")
    if assinatura_pendente != assinatura_formulario:
        st.session_state.pop("lancamento_duplicado_pendente", None)
        assinatura_pendente = None

    confirmar_duplicado = False
    if assinatura_pendente is not None:
        st.warning(
            "Já existe um lançamento com a mesma data, valor, descrição e pessoa. "
            "Confirme se deseja salvar mesmo assim."
        )
        confirmar_duplicado = st.button(
            "Salvar mesmo assim", key="btn_confirmar_duplicado_novo"
        )

    salvar_clicado = st.button(
        "💾 Salvar lançamento", type="primary", key="btn_salvar_novo"
    )
    if salvar_clicado or confirmar_duplicado:
        if valor_input <= 0:
            st.warning("Informe um valor maior que zero.")
        elif parcelada and n_parcelas < 2:
            st.warning("Uma compra parcelada precisa ter ao menos 2 parcelas.")
        elif parcelada and parcela_inicial > n_parcelas:
            st.warning("A parcela inicial não pode ser maior que o total.")
        else:
            lancamentos_duplicados = any(
                (lanc.get("data"), lanc.get("valor"), lanc.get("descricao") or "—", lanc.get("pessoa"))
                == identidade
                for lanc in dados["lancamentos"]
                for identidade in identidades_novos_lancamentos
            )
            if lancamentos_duplicados and not confirmar_duplicado:
                st.session_state["lancamento_duplicado_pendente"] = assinatura_formulario
                st.rerun()

            if parcelada:
                grupo_id = str(uuid.uuid4())
                todas_parcelas = calcular_parcelas(valor_input, n_parcelas)
                parcelas_a_criar = todas_parcelas[parcela_inicial - 1:]
                for idx, v in enumerate(parcelas_a_criar):
                    numero_parcela = parcela_inicial + idx
                    mes_ref = somar_meses(mes_primeira, idx).strftime("%Y-%m")
                    novo_lancamento = {
                        "id": str(uuid.uuid4()),
                        "data": data_lanc_str,
                        "tipo": "despesa",
                        "valor": float(v),
                        "categoria": categoria,
                        "classificacao": classificacao,
                        "descricao": descricao_salva,
                        "forma_pagamento": forma,
                        "pessoa": pessoa,
                        "pagador": pagador,
                        "parcela_atual": numero_parcela,
                        "total_parcelas": n_parcelas,
                        "grupo_parcela": grupo_id,
                        "valor_total": float(valor_input),
                        "mes_referencia": mes_ref,
                        "eh_parcela": True,
                        "antecipado": False,
                        "antecipado_por": None,
                    }
                    if definir_divisao_especifica:
                        novo_lancamento["porcentagem_p1"] = float(
                            porcentagem_especifica_p1
                        )
                    dados["lancamentos"].append(novo_lancamento)
                if salvar_dados(dados):
                    st.session_state.pop("lancamento_duplicado_pendente", None)
                    st.session_state["mensagem_sucesso_salvar"] = (
                        f"✅ Compra parcelada salva! {len(parcelas_a_criar)} parcela(s)."
                    )
                    st.rerun()
            else:
                mes_ref_final = mes_referencia_escolhido or data_lanc_str[:7]
                novo_lancamento = {
                    "id": str(uuid.uuid4()),
                    "data": data_lanc_str,
                    "tipo": tipo.lower(),
                    "valor": float(valor_input),
                    "categoria": categoria,
                    "classificacao": classificacao,
                    "descricao": descricao_salva,
                    "forma_pagamento": forma,
                    "pessoa": pessoa,
                    "pagador": pagador,
                    "eh_parcela": False,
                    "mes_referencia": mes_ref_final,
                    "antecipado": False,
                    "antecipado_por": None,
                }
                if definir_divisao_especifica:
                    novo_lancamento["porcentagem_p1"] = float(
                        porcentagem_especifica_p1
                    )
                dados["lancamentos"].append(novo_lancamento)
                if salvar_dados(dados):
                    st.session_state.pop("lancamento_duplicado_pendente", None)
                    st.session_state["mensagem_sucesso_salvar"] = (
                        f"✅ {tipo} de {fmt_moeda(valor_input)} salva!"
                    )
                    st.rerun()


def render_lista():
    cabecalho_aba("📋", "Lançamentos",
                  "Filtre, edite e exclua lançamentos. Compras parceladas ficam agrupadas.")

    def pessoa_antecipacao(row):
        pessoa = row.get("antecipado_por")
        return (str(pessoa).strip()
                if pd.notna(pessoa) and str(pessoa).strip()
                else "Não informado")

    def render_destaque_antecipacao(pessoa):
        pessoa_html = html_escape(str(pessoa))
        st.markdown(
            '<div style="background:rgba(96,165,250,0.10);'
            'border:1px solid rgba(96,165,250,0.30);'
            'border-left:4px solid #60a5fa;border-radius:9px;'
            'padding:8px 12px;margin:4px 0 8px;color:#bfdbfe;">'
            f'⚡ Antecipado por: <strong>{pessoa_html}</strong></div>',
            unsafe_allow_html=True,
        )

    df = lancamentos_df(dados)
    if df.empty:
        st.info("Nenhum lançamento ainda.")
        return

    col1, col2, col3, col4, col5, col6 = st.columns(6)
    with col1:
        mes_global = st.session_state.mes_referencia_global
        meses_disp = sorted(set(
            df["data"].apply(lambda d: d.strftime("%Y-%m")).tolist() +
            df["mes_referencia"].dropna().tolist() +
            [date.today().strftime("%Y-%m"), mes_global]
        ), reverse=True)
        opcoes = ["Todos"] + list(meses_disp)
        index_padrao = opcoes.index(mes_global) if mes_global in opcoes else 0
        mes_sel = st.selectbox("Mês de referência", options=opcoes, index=index_padrao,
                            format_func=lambda m: m if m == "Todos" else f"{m[5:]}/{m[:4]}",
                            key="lista_mes_sel")
    with col2:
        cat_sel = st.selectbox("Categoria", ["Todas"] + dados["categorias"],
                            key="lista_cat_sel")
    with col3:
        tipo_sel = st.selectbox("Tipo", ["Todos", "Despesa", "Receita"],
                                key="lista_tipo_sel")
    with col4:
        pessoa_sel = st.selectbox("Pessoa", ["Todas"] + opcoes_pessoas + ["Não informado"],
                                key="lista_pessoa_sel")
    with col5:
        class_sel = st.selectbox("Classificação", ["Todas"] + CLASSIFICACOES,
                                key="lista_class_sel")
    with col6:
        forma_sel = st.selectbox("Forma de pagamento", ["Todas"] + FORMAS_PAGAMENTO,
                                key="lista_forma_sel")

    descricao_busca = st.text_input("🔍 Buscar na descrição",
                                    placeholder="Ex: mercado, notebook, uber...",
                                    key="filtro_descricao")

    df_f = df.copy()
    if mes_sel != "Todos":
        df_f = df_f[df_f.apply(lambda r: mes_ref_de(r) == mes_sel, axis=1)]
    if cat_sel != "Todas":
        df_f = df_f[df_f["categoria"] == cat_sel]
    if tipo_sel != "Todos":
        df_f = df_f[df_f["tipo"] == tipo_sel.lower()]
    if pessoa_sel != "Todas":
        df_f = df_f[df_f["pessoa"] == pessoa_sel]
    if class_sel != "Todas":
        df_f = df_f[df_f["classificacao"] == class_sel]
    if descricao_busca:
        df_f = df_f[df_f["descricao"].str.contains(descricao_busca, case=False, na=False)]
    if forma_sel != "Todas":
        df_f = df_f[df_f["forma_pagamento"] == forma_sel]

    total_desp = df_f[df_f["tipo"] == "despesa"]["valor"].sum()
    total_rec = df_f[df_f["tipo"] == "receita"]["valor"].sum()

    # 🆕 Cálculo de Essencial e Não Essencial (restaurado)
    ess = df_f[(df_f["tipo"] == "despesa") & (df_f["classificacao"] == "Essencial")]["valor"].sum()
    nao_ess = df_f[(df_f["tipo"] == "despesa") & (df_f["classificacao"] == "Não Essencial")]["valor"].sum()

    # 🆕 Correção do Saldo: Renda do Mês - Despesas
    mes_filtrado = st.session_state.get("lista_mes_sel", "Todos")
    if mes_filtrado == "Todos":
        # Se for "Todos", soma a renda de todos os meses que aparecem no filtro
        meses_unicos = df_f.apply(mes_ref_de, axis=1).unique()
        renda_mes_filtro = sum(
            get_renda(dados, m, p1) + get_renda(dados, m, p2)
            for m in meses_unicos
        )
    else:
        renda_mes_filtro = (
            get_renda(dados, mes_filtrado, p1) +
            get_renda(dados, mes_filtrado, p2)
        )

    saldo_correto = renda_mes_filtro - total_desp

    c1, c2, c3 = st.columns(3)
    c1.metric("Despesas", fmt_moeda(total_desp))
    c2.metric("Receitas", fmt_moeda(total_rec))
    c3.metric("Saldo", fmt_moeda(saldo_correto),
              help=f"Renda do período ({fmt_moeda(renda_mes_filtro)}) − Despesas ({fmt_moeda(total_desp)})")
    c4, c5 = st.columns(2)
    c4.metric("Essencial", fmt_moeda(ess))
    c5.metric("Não Essencial", fmt_moeda(nao_ess))

    st.divider()

    df_normais = df_f[~df_f["eh_parcela"]].copy().sort_values(
        "data", ascending=False, kind="stable"
    )
    df_parcelas = df_f[df_f["eh_parcela"]].copy()

    for _, row in df_normais.iterrows():
        antecipado = bool(row.get("antecipado", False))
        if antecipado:
            render_destaque_antecipacao(pessoa_antecipacao(row))
        cols = st.columns([1.0, 0.9, 0.9, 1.0, 1.2, 0.9, 0.9, 0.8, 0.6, 0.6])
        cols[0].write(f"**{row['data'].strftime('%d/%m/%Y')}**")
        emoji = "🔴" if row["tipo"] == "despesa" else "🟢"
        cols[1].write(f"{emoji} {row['tipo'].capitalize()}")
        cols[2].write(fmt_moeda(row["valor"]))
        cols[3].write(row["categoria"])
        cols[4].write(row["descricao"][:25])
        cols[5].write(f"👤 {row['pessoa']}")
        cols[6].write(f"💳 {row.get('pagador', row['pessoa'])}")
        cor_badge = "verde" if row["classificacao"] == "Essencial" else "amarelo"
        badges = [badge(row["classificacao"][:10], cor_badge)]
        if antecipado:
            badges.insert(0, badge("✅ Antec.", "azul"))
        cols[7].markdown(" ".join(badges), unsafe_allow_html=True)
        if cols[8].button("✏️", key=f"ed_{row['id']}", width="stretch"):
            st.session_state["edit_id"] = row["id"]
            st.rerun()
        if cols[9].button("🗑️", key=f"dl_{row['id']}", width="stretch"):
            dados["lancamentos"] = [l for l in dados["lancamentos"] if l["id"] != row["id"]]
            if salvar_dados(dados):
                st.success("Removido!")
                st.rerun()

    if not df_parcelas.empty:
        st.divider()
        st.caption("💳 Compras parceladas")
        grupos = df_parcelas.groupby("grupo_parcela")
        for grupo_id, g in grupos:
            g = g.sort_values("parcela_atual")
            primeira = g.iloc[0]
            ultima = g.iloc[-1]
            total_parcelas = int(primeira["total_parcelas"])
            valor_total = float(primeira.get("valor_total", g["valor"].sum()))
            num_inicial = int(primeira["parcela_atual"])
            num_final = int(ultima["parcela_atual"])
            faixa = (f"{num_inicial}/{total_parcelas}" if num_inicial == num_final
                     else f"{num_inicial}-{num_final}/{total_parcelas}")

            parcelas_antecipadas = g[g["antecipado"]]
            pessoas_antecipacao = sorted({
                pessoa_antecipacao(parcela)
                for _, parcela in parcelas_antecipadas.iterrows()
            })
            if pessoas_antecipacao:
                render_destaque_antecipacao(", ".join(pessoas_antecipacao))

            cols = st.columns([1.0, 0.9, 0.9, 1.0, 1.2, 0.9, 0.9, 0.8, 0.6, 0.6])
            cols[0].write(f"**{primeira['data'].strftime('%d/%m/%Y')}**")
            cols[1].write("💳 Parcelada")
            cols[2].write(f"**{fmt_moeda(valor_total)}**")
            cols[3].write(primeira["categoria"])
            cols[4].write(f"{primeira['descricao'][:22]} ({faixa})")
            cols[5].write(f"👤 {primeira['pessoa']}")
            cols[6].write(f"💳 {primeira.get('pagador', primeira['pessoa'])}")
            cor_badge = "verde" if primeira["classificacao"] == "Essencial" else "amarelo"
            badges = [badge(primeira["classificacao"][:10], cor_badge)]
            if pessoas_antecipacao:
                badges.insert(0, badge("✅ Antec.", "azul"))
            cols[7].markdown(" ".join(badges), unsafe_allow_html=True)

            expandir_key = f"exp_{grupo_id}"
            if expandir_key not in st.session_state:
                st.session_state[expandir_key] = False
            if cols[8].button("▼" if not st.session_state[expandir_key] else "▲",
                              key=f"expbtn_{grupo_id}", help="Expandir parcelas",
                              width="stretch"):
                st.session_state[expandir_key] = not st.session_state[expandir_key]
                st.rerun()
            if cols[9].button("🗑️", key=f"dlg_{grupo_id}",
                              help="Excluir compra inteira", width="stretch"):
                dados["lancamentos"] = [l for l in dados["lancamentos"]
                                        if l.get("grupo_parcela") != grupo_id]
                if salvar_dados(dados):
                    st.success("Compra parcelada removida inteira.")
                    st.rerun()

            if st.session_state[expandir_key]:
                for _, p in g.iterrows():
                    antecipado = bool(p.get("antecipado", False))
                    if antecipado:
                        render_destaque_antecipacao(pessoa_antecipacao(p))
                    cp = st.columns([1.0, 0.9, 0.9, 1.0, 1.2, 0.9, 0.9, 0.8, 0.6, 0.6])
                    cp[0].write(f"└ {p['parcela_atual']}/{int(p['total_parcelas'])}")
                    cp[1].write(f"📅 {p['mes_referencia']}")
                    cp[2].write(fmt_moeda(p["valor"]))
                    cp[3].write(p["categoria"])
                    cp[4].write("")
                    cp[5].write(f"👤 {p['pessoa']}")
                    cp[6].write(f"💳 {p.get('pagador', p['pessoa'])}")
                    cor_badge = "verde" if p["classificacao"] == "Essencial" else "amarelo"
                    badges = [badge(p["classificacao"][:10], cor_badge)]
                    if antecipado:
                        badges.insert(0, badge("✅ Antec.", "azul"))
                    cp[7].markdown(" ".join(badges), unsafe_allow_html=True)
                    if cp[8].button("✏️", key=f"edp_{p['id']}", width="stretch"):
                        st.session_state["edit_id"] = p["id"]
                        st.rerun()
                    if cp[9].button("🗑️", key=f"dlp_{p['id']}", width="stretch"):
                        dados["lancamentos"] = [l for l in dados["lancamentos"] if l["id"] != p["id"]]
                        if salvar_dados(dados):
                            st.success("Parcela removida.")
                            st.rerun()

    if "edit_id" in st.session_state:
        edit_id = st.session_state["edit_id"]
        lanc = next((l for l in dados["lancamentos"] if l["id"] == edit_id), None)
        if lanc:
            st.divider()
            st.subheader("✏️ Editar lançamento")
            eh_parc = lanc.get("eh_parcela", False)
            aplicar_sequencia = False
            if (eh_parc and lanc.get("grupo_parcela")
                    and lanc.get("parcela_atual") is not None):
                modo_edicao_parcelas = st.radio(
                    "Aplicar alterações em",
                    ["Apenas esta parcela", "Esta e todas as seguintes"],
                    horizontal=True,
                    key=f"edit_modo_parcelas_{edit_id}",
                )
                aplicar_sequencia = (
                    modo_edicao_parcelas == "Esta e todas as seguintes"
                )
            with st.form(f"editar_{edit_id}"):
                e_data = st.date_input("Data",
                                       value=datetime.strptime(lanc["data"], "%Y-%m-%d").date(),
                                       key=f"edit_data_{edit_id}",
                                       disabled=aplicar_sequencia)
                e_tipo = st.selectbox("Tipo", ["Despesa", "Receita"],
                                      index=0 if lanc["tipo"] == "despesa" else 1,
                                      disabled=eh_parc, key=f"edit_tipo_{edit_id}")
                e_valor = st.number_input("Valor", value=float(lanc["valor"]),
                                          min_value=0.0, format="%.2f",
                                          key=f"edit_valor_{edit_id}",
                                          disabled=aplicar_sequencia)
                e_cat = st.selectbox("Categoria", dados["categorias"],
                                     index=dados["categorias"].index(lanc["categoria"])
                                     if lanc["categoria"] in dados["categorias"] else 0,
                                     key=f"edit_cat_{edit_id}")
                e_class = st.radio("Classificação", CLASSIFICACOES, horizontal=True,
                                   index=0 if lanc.get("classificacao", "Essencial") == "Essencial" else 1,
                                   key=f"edit_class_{edit_id}")
                e_pessoa_val = lanc.get("pessoa", "Não informado")
                opcoes_pessoa_edicao = opcoes_pessoas + (
                    ["Não informado"] if e_pessoa_val == "Não informado" else []
                )
                e_pessoa = st.selectbox("Para quem é o gasto", opcoes_pessoa_edicao,
                                        index=opcoes_pessoa_edicao.index(e_pessoa_val)
                                        if e_pessoa_val in opcoes_pessoa_edicao else 0,
                                        key=f"edit_pessoa_{edit_id}")
                definir_divisao_edicao = False
                porcentagem_edicao_p1 = None
                if e_tipo == "Despesa" and e_pessoa == opcao_conjunta:
                    definir_divisao_edicao = st.checkbox(
                        "Definir divisão específica para este gasto?",
                        value=lanc.get("porcentagem_p1") is not None,
                        key=f"edit_divisao_especifica_{edit_id}",
                    )
                    if definir_divisao_edicao:
                        porcentagem_edicao_p1 = st.slider(
                            f"Parte de {p1} (%)",
                            min_value=0,
                            max_value=100,
                            value=min(
                                max(int(lanc.get("porcentagem_p1", 50)), 0), 100
                            ),
                            key=f"edit_porcentagem_p1_{edit_id}",
                        )
                e_pagador_val = lanc.get("pagador", e_pessoa_val)
                e_pagador = st.selectbox("Quem pagou", opcoes_pagadores,
                                         index=opcoes_pagadores.index(e_pagador_val)
                                         if e_pagador_val in opcoes_pagadores else 0,
                                         key=f"edit_pagador_{edit_id}")
                e_desc = st.text_input("Descrição", value=lanc["descricao"],
                                       key=f"edit_desc_{edit_id}")
                e_forma = st.selectbox("Forma de pagamento", FORMAS_PAGAMENTO,
                       index=FORMAS_PAGAMENTO.index(lanc["forma_pagamento"])
                       if lanc["forma_pagamento"] in FORMAS_PAGAMENTO else 0,
                       key=f"edit_forma_{edit_id}")
                e_antecip = st.checkbox("Antecipado?", value=lanc.get("antecipado", False),
                                        key=f"edit_antecip_{edit_id}")

                e_antecip_por = None
                if e_antecip:
                    antecipado_por_atual = lanc.get("antecipado_por") or e_pagador
                    index_antecipado_por = (
                        opcoes_pagadores.index(antecipado_por_atual)
                        if antecipado_por_atual in opcoes_pagadores else 0
                    )
                    e_antecip_por = st.selectbox("Antecipado por", opcoes_pagadores,
                                                 index=index_antecipado_por,
                                                 key=f"edit_antecip_por_{edit_id}")
                permite_mes_ref = (
                    eh_parc or lanc["forma_pagamento"] == "Crédito"
                    or e_antecip or lanc.get("antecipado", False)
                )
                e_mes_ref = None
                if permite_mes_ref:
                    mes_ref_padrao = lanc.get("mes_referencia", lanc["data"][:7])
                    if e_antecip and (
                        aplicar_sequencia or not lanc.get("antecipado", False)
                    ):
                        mes_ref_padrao = st.session_state.mes_referencia_global
                    e_mes_ref = st.text_input(
                        "Mês de referência (YYYY-MM)",
                        value=mes_ref_padrao,
                        key=f"edit_mes_ref_{edit_id}",
                        disabled=aplicar_sequencia,
                    )

                c1, c2 = st.columns(2)
                if c1.form_submit_button("Salvar alterações", type="primary"):
                    campos_comuns = {
                        "categoria": e_cat,
                        "classificacao": e_class,
                        "descricao": e_desc,
                        "forma_pagamento": e_forma,
                        "pessoa": e_pessoa,
                        "pagador": e_pagador,
                        "antecipado": e_antecip,
                        "antecipado_por": e_antecip_por,
                    }
                    campos_individuais = {
                        "data": e_data.strftime("%Y-%m-%d"),
                        "tipo": e_tipo.lower(),
                        "valor": float(e_valor),
                    }

                    def aplicar_divisao_especifica(lancamento):
                        if definir_divisao_edicao and porcentagem_edicao_p1 is not None:
                            lancamento["porcentagem_p1"] = float(
                                porcentagem_edicao_p1
                            )
                        else:
                            lancamento.pop("porcentagem_p1", None)

                    if aplicar_sequencia and lanc.get("grupo_parcela"):
                        grupo = lanc["grupo_parcela"]
                        parcela_editada = int(lanc["parcela_atual"])
                        for l in dados["lancamentos"]:
                            if (l.get("grupo_parcela") == grupo
                                    and int(l.get("parcela_atual") or 0) >= parcela_editada):
                                l.update(campos_comuns)
                                aplicar_divisao_especifica(l)
                                if e_antecip:
                                    l["mes_referencia"] = (
                                        st.session_state.mes_referencia_global
                                    )
                    else:
                        lanc.update(campos_comuns)
                        lanc.update(campos_individuais)
                        aplicar_divisao_especifica(lanc)
                        if permite_mes_ref and e_mes_ref:
                            lanc["mes_referencia"] = e_mes_ref

                    if salvar_dados(dados):
                        del st.session_state["edit_id"]
                        if aplicar_sequencia and lanc.get("grupo_parcela"):
                            st.success(
                                "✅ Alterações aplicadas à parcela selecionada e às seguintes!"
                            )
                        else:
                            st.success("Atualizado!")
                        st.rerun()
                if c2.form_submit_button("Cancelar"):
                    del st.session_state["edit_id"]
                    st.rerun()

    st.divider()
    csv = df_f.to_csv(index=False).encode("utf-8")
    st.download_button("⬇️ Exportar CSV", csv, "lancamentos.csv", "text/csv",
                       key="btn_export_csv")


def render_renda():
    cabecalho_aba("💼", "Renda Mensal",
                  "Cadastre a renda de cada pessoa por mês. Usada para calcular economia líquida.")

    mes_global = st.session_state.mes_referencia_global
    meses_renda = sorted(set(
        list(dados["rendas"].keys()) +
        [date.today().strftime("%Y-%m"), mes_global]
    ), reverse=True)

    col1, col2 = st.columns([2, 1])
    with col1:
        mes_renda = st.selectbox(
            "Mês de referência", options=meses_renda,
            index=meses_renda.index(mes_global) if mes_global in meses_renda else 0,
            format_func=lambda m: f"{m[5:]}/{m[:4]}", key="mes_renda")
    with col2:
        novo_mes = st.text_input("Adicionar novo mês (YYYY-MM)", placeholder="2026-11",
                                 key="novo_mes_renda")

    if novo_mes and len(novo_mes) == 7 and novo_mes[4] == "-":
        if novo_mes not in dados["rendas"]:
            dados["rendas"][novo_mes] = {p1: 0.0, p2: 0.0}
            if salvar_dados(dados):
                st.success(f"Mês {novo_mes} adicionado.")
                st.rerun()

    st.divider()

    if mes_renda not in dados["rendas"]:
        dados["rendas"][mes_renda] = {p1: 0.0, p2: 0.0}

    col_p1, col_p2 = st.columns(2)
    with col_p1:
        val_p1 = st.number_input(f"Renda {p1} em {mes_renda} (R$)",
                                min_value=0.0, step=50.0, format="%.2f",
                                value=float(dados["rendas"][mes_renda].get(p1, 0.0)),
                                key=f"renda_p1_{mes_renda}")
    with col_p2:
        val_p2 = st.number_input(f"Renda {p2} em {mes_renda} (R$)",
                                min_value=0.0, step=50.0, format="%.2f",
                                value=float(dados["rendas"][mes_renda].get(p2, 0.0)),
                                key=f"renda_p2_{mes_renda}")

    if st.button("💾 Salvar renda", type="primary", key="btn_salvar_renda"):
        dados["rendas"][mes_renda] = {p1: val_p1, p2: val_p2}
        if salvar_dados(dados):
            st.success(f"Renda de {mes_renda} salva.")
            st.rerun()

    st.divider()
    st.write("**Histórico de rendas cadastradas:**")
    if dados["rendas"]:
        rendas_df = pd.DataFrame([
            {"Mês": k, p1: fmt_moeda(v.get(p1, 0)),
             p2: fmt_moeda(v.get(p2, 0)),
             "Total": fmt_moeda(v.get(p1, 0) + v.get(p2, 0))}
            for k, v in sorted(dados["rendas"].items(), reverse=True)
        ])
        st.dataframe(rendas_df, use_container_width=True, hide_index=True)


def render_categorias():
    cabecalho_aba("🏷️", "Categorias",
                  "Gerencie as categorias usadas para classificar os lançamentos. "
                  "Use ⬆️/⬇️ para mudar a ordem (a ordem vale para todos os menus do app).")

    st.subheader("👥 Membros do Workspace")
    with st.form("form_membros_workspace"):
        membro1_novo = st.text_input("Membro 1", value=p1, key="membro_workspace_1")
        membro2_novo = st.text_input("Membro 2", value=p2, key="membro_workspace_2")
        salvar_membros = st.form_submit_button("💾 Salvar membros", type="primary")
    if salvar_membros:
        membro1_novo = membro1_novo.strip()
        membro2_novo = membro2_novo.strip()
        if not membro1_novo or not membro2_novo:
            st.error("Informe os nomes dos dois membros.")
        elif membro1_novo.casefold() == membro2_novo.casefold():
            st.error("Os nomes dos membros devem ser diferentes.")
        else:
            renomear_membros_dados(dados, (p1, p2), (membro1_novo, membro2_novo))
            dados["membros"] = [membro1_novo, membro2_novo]
            if salvar_dados(dados):
                st.rerun()

    st.divider()
    with st.form("nova_cat"):
        c1, c2 = st.columns([3, 1])
        nova = c1.text_input("Nova categoria", placeholder="Ex: Pets", key="nova_cat_input")
        if c2.form_submit_button("➕ Adicionar", type="primary"):
            if nova and nova not in dados["categorias"]:
                dados["categorias"].append(nova)
                if salvar_dados(dados):
                    st.success(f"Categoria '{nova}' adicionada!")
                    st.rerun()
            elif nova in dados["categorias"]:
                st.warning("Essa categoria já existe.")

    st.divider()
    st.write("**Categorias existentes (na ordem em que aparecem nos menus):**")

    total = len(dados["categorias"])
    categoria_em_edicao = st.session_state.get("categoria_em_edicao")
    if categoria_em_edicao not in dados["categorias"]:
        categoria_em_edicao = None
        st.session_state.pop("categoria_em_edicao", None)

    for i, cat in enumerate(list(dados["categorias"])):
        # layout: [nome] [⬆️] [⬇️] [✏️] [🗑️]
        c1, c2, c3, c4, c5 = st.columns([4, 0.6, 0.6, 0.6, 1])
        c1.write(f"**{i+1}.** 🏷️ {cat}")

        # Botão subir
        if c2.button(
            "⬆️",
            key=f"cat_up_{cat}",
            disabled=(i == 0),
            help="Mover para cima",
        ):
            cats = dados["categorias"]
            cats[i - 1], cats[i] = cats[i], cats[i - 1]
            if salvar_dados(dados):
                st.rerun()

        # Botão descer
        if c3.button(
            "⬇️",
            key=f"cat_down_{cat}",
            disabled=(i == total - 1),
            help="Mover para baixo",
        ):
            cats = dados["categorias"]
            cats[i + 1], cats[i] = cats[i], cats[i + 1]
            if salvar_dados(dados):
                st.rerun()

        if c4.button("✏️", key=f"cat_edit_{cat}", help="Editar categoria"):
            st.session_state["categoria_em_edicao"] = cat
            categoria_em_edicao = cat

        if categoria_em_edicao == cat:
            with st.form(f"form_editar_categoria_{i}"):
                novo_nome = st.text_input("Novo nome da categoria", value=cat)
                salvar_edicao = st.form_submit_button("💾 Salvar alteração")

            if salvar_edicao:
                novo_nome = novo_nome.strip()
                nomes_existentes = {
                    categoria.strip().casefold()
                    for categoria in dados["categorias"]
                    if categoria != cat
                }
                if not novo_nome:
                    st.error("O nome da categoria não pode ficar em branco.")
                elif novo_nome.casefold() in nomes_existentes:
                    st.error("Já existe uma categoria com esse nome.")
                elif novo_nome != cat:
                    indice = dados["categorias"].index(cat)
                    dados["categorias"][indice] = novo_nome
                    if cat in dados["orcamentos"]:
                        dados["orcamentos"][novo_nome] = dados["orcamentos"].pop(cat)
                    for lancamento in dados["lancamentos"]:
                        if lancamento.get("categoria") == cat:
                            lancamento["categoria"] = novo_nome
                    if salvar_dados(dados):
                        st.session_state.pop("categoria_em_edicao", None)
                        st.rerun()
                else:
                    st.session_state.pop("categoria_em_edicao", None)
                    st.rerun()

        # Botão excluir
        if c5.button("🗑️ Excluir", key=f"cat_del_{cat}"):
            dados["categorias"].remove(cat)
            dados["orcamentos"].pop(cat, None)
            if salvar_dados(dados):
                st.success(f"'{cat}' removida.")
                st.rerun()

def render_orcamentos():
    cabecalho_aba("🎯", "Orçamentos",
                  "Defina metas por categoria e acompanhe o quanto já gastou no mês.")

    df = lancamentos_df(dados)
    mes_global = st.session_state.mes_referencia_global
    meses_disponiveis = set()
    meses_disponiveis.add(date.today().strftime("%Y-%m"))
    meses_disponiveis.add(mes_global)
    if not df.empty:
        meses_disponiveis |= set(df["mes_referencia"].dropna().tolist())

    opcoes_orc = sorted(meses_disponiveis, reverse=True)
    index_orc_padrao = opcoes_orc.index(mes_global) if mes_global in opcoes_orc else 0

    mes_atual = st.selectbox("Mês de referência dos orçamentos", options=opcoes_orc,
                             index=index_orc_padrao,
                             format_func=lambda m: f"{m[5:]}/{m[:4]}",
                             key="orc_mes_sel")

    orcamentos_alterados = False
    for cat in dados["categorias"]:
        valor_orcamento = float(
            st.session_state.get(
                f"orc_{cat}", dados["orcamentos"].get(cat, 0.0)
            )
        )
        if valor_orcamento != float(dados["orcamentos"].get(cat, 0.0)):
            dados["orcamentos"][cat] = valor_orcamento
            orcamentos_alterados = True

    meta_total = sum(
        float(dados["orcamentos"].get(cat, 0.0))
        for cat in dados["categorias"]
    )
    meta_mes = dados["metas"].setdefault(mes_atual, {})
    if float(meta_mes.get("despesa_total", 0.0)) != meta_total:
        meta_mes["despesa_total"] = meta_total
        orcamentos_alterados = True
    if orcamentos_alterados:
        salvar_dados(dados)

    if not df.empty:
        df_mes = df[(df["tipo"] == "despesa") &
                    (df.apply(lambda r: mes_ref_de(r) == mes_atual, axis=1))].copy()
    else:
        df_mes = pd.DataFrame()

    gasto_total = float(df_mes["valor"].sum()) if not df_mes.empty else 0.0
    saldo_total = meta_total - gasto_total
    texto_saldo = (
        f"Saldo restante: {fmt_moeda(saldo_total)}"
        if saldo_total >= 0
        else f"Excedido em: {fmt_moeda(abs(saldo_total))}"
    )

    st.markdown(
        """
        <style>
        .orcamento-resumo {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            padding: 16px 18px;
            height: 100%;
        }
        .orcamento-resumo-label {
            color: #94a3b8;
            font-size: 0.85rem;
            margin-bottom: 6px;
        }
        .orcamento-resumo-valor {
            color: #f8fafc;
            font-size: 1.35rem;
            font-weight: 700;
        }
        .orcamento-card {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            padding: 14px 16px;
            margin: 4px 0 12px;
        }
        .orcamento-card-titulo {
            color: #f8fafc;
            font-size: 1rem;
            font-weight: 700;
            margin-bottom: 10px;
        }
        .orcamento-card-detalhes {
            color: #cbd5e1;
            display: flex;
            flex-wrap: wrap;
            gap: 6px 18px;
            font-size: 0.85rem;
            margin-bottom: 10px;
        }
        .orcamento-card-detalhes strong {
            color: #f8fafc;
        }
        .orcamento-barra-fundo {
            background: #334155;
            border-radius: 999px;
            height: 10px;
            overflow: hidden;
            width: 100%;
        }
        .orcamento-barra {
            border-radius: 999px;
            height: 100%;
        }
        .orcamento-sem-limite {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            color: #94a3b8;
            font-size: 0.9rem;
            padding: 14px 16px;
            margin: 4px 0 12px;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("#### 🎯 Meta total de despesa")
    resumo_colunas = st.columns(3)
    for coluna, rotulo, valor in (
        (resumo_colunas[0], "Limites configurados", fmt_moeda(meta_total)),
        (resumo_colunas[1], "Gasto total realizado", fmt_moeda(gasto_total)),
        (resumo_colunas[2], "Saldo da meta", texto_saldo),
    ):
        coluna.markdown(
            f'<div class="orcamento-resumo">'
            f'<div class="orcamento-resumo-label">{rotulo}</div>'
            f'<div class="orcamento-resumo-valor">{valor}</div>'
            "</div>",
            unsafe_allow_html=True,
        )
    st.divider()

    for cat in dados["categorias"]:
        c1, c2, c3 = st.columns([2, 2, 5])
        c1.write(f"**{cat}**")
        valor_atual = float(dados["orcamentos"].get(cat, 0))
        novo_valor = c2.number_input(f"Limite {cat}", min_value=0.0, step=10.0,
                                     value=valor_atual, key=f"orc_{cat}",
                                     label_visibility="collapsed", format="%.2f")
        if novo_valor != valor_atual:
            dados["orcamentos"][cat] = novo_valor
            dados["metas"].setdefault(mes_atual, {})["despesa_total"] = sum(
                float(dados["orcamentos"].get(categoria, 0.0))
                for categoria in dados["categorias"]
            )
            salvar_dados(dados)
        if novo_valor > 0:
            gasto = float(df_mes[df_mes["categoria"] == cat]["valor"].sum())
            pct = gasto / novo_valor
            restante = novo_valor - gasto
            cor_barra = (
                "#10b981" if pct <= 0.8
                else "#f59e0b" if pct <= 1.0
                else "#ef4444"
            )
            texto_restante = (
                f"Sobrou {fmt_moeda(restante)}"
                if restante >= 0
                else f"Excedeu {fmt_moeda(abs(restante))}"
            )
            largura_barra = min(max(pct * 100, 0.0), 100.0)
            c3.markdown(
                f'<div class="orcamento-card">'
                f'<div class="orcamento-card-titulo">{html_escape(str(cat))}</div>'
                f'<div class="orcamento-card-detalhes">'
                f'<span>Gasto: <strong>{fmt_moeda(gasto)}</strong></span>'
                f'<span>Limite: <strong>{fmt_moeda(novo_valor)}</strong></span>'
                f'<span><strong>{pct * 100:.1f}%</strong> consumido</span>'
                f'<span>{texto_restante}</span>'
                "</div>"
                '<div class="orcamento-barra-fundo">'
                f'<div class="orcamento-barra" style="width: {largura_barra:.2f}%; '
                f'background-color: {cor_barra};"></div>'
                "</div>"
                "</div>",
                unsafe_allow_html=True,
            )
        else:
            c3.markdown(
                f'<div class="orcamento-sem-limite">'
                f'{html_escape(str(cat))} — Sem limite definido'
                "</div>",
                unsafe_allow_html=True,
            )


def render_acerto():
    cabecalho_aba("⚖️", "Acerto de Contas",
                  f"Configure como dividir gastos conjuntos entre {p1} e {p2}. "
                  "O resultado mostra quem deve transferir para quem.")

    modos_divisao = {
        "Padrão (50% / 50%)": "50/50",
        "Proporcional à Renda do Mês": "proporcional",
        "Personalizada (Porcentagem manual)": "manual",
    }
    labels_modo = {valor: label for label, valor in modos_divisao.items()}
    chave_modo_divisao = f"modo_divisao_{CURRENT_WORKSPACE_ID}"
    st.session_state.setdefault(
        chave_modo_divisao,
        labels_modo.get(dados["modo_divisao_padrao"], "Padrão (50% / 50%)"),
    )
    st.selectbox(
        "Proporção das despesas conjuntas",
        options=list(modos_divisao),
        key=chave_modo_divisao,
        on_change=salvar_preferencia_divisao,
        args=("modo_divisao_padrao", chave_modo_divisao),
    )
    modo_divisao_selecionado = modos_divisao[st.session_state[chave_modo_divisao]]
    if modo_divisao_selecionado == "manual":
        chave_porcentagem_manual = f"porcentagem_manual_{CURRENT_WORKSPACE_ID}"
        st.session_state.setdefault(
            chave_porcentagem_manual,
            float(dados["porcentagem_manual_p1"]),
        )
        st.slider(
            f"Parte de {p1} (%)",
            min_value=0.0,
            max_value=100.0,
            step=1.0,
            key=chave_porcentagem_manual,
            on_change=salvar_preferencia_divisao,
            args=("porcentagem_manual_p1", chave_porcentagem_manual),
        )

    df = lancamentos_df(dados)
    if df.empty:
        st.info("Nenhum lançamento para calcular.")
        return

    hoje = date.today()
    mes_global = st.session_state.mes_referencia_global

    periodo_acerto = st.selectbox(
        "Período do acerto",
        ["Próximo mês", "Este mês", "Mês passado", "Mês específico",
         "Últimos 3 meses", "Este ano", "Tudo"], key="periodo_acerto")

    mes_acerto_especifico = None
    if periodo_acerto == "Mês específico":
        meses_ac = sorted(set(
            df["data"].apply(lambda d: d.strftime("%Y-%m")).tolist() +
            df["mes_referencia"].dropna().tolist() +
            [mes_global]
        ), reverse=True)
        mes_acerto_especifico = st.selectbox("Escolha o mês", options=meses_ac,
                                             format_func=lambda m: f"{m[5:]}/{m[:4]}",
                                             key="mes_acerto")

    def filtrar_acerto(d):
        if periodo_acerto == "Próximo mês":
            return d[d.apply(lambda r: mes_ref_de(r) == mes_global, axis=1)]
        if periodo_acerto == "Este mês":
            return d[d.apply(lambda r: mes_ref_de(r) == hoje.strftime("%Y-%m"), axis=1)]
        if periodo_acerto == "Mês passado":
            primeiro = hoje.replace(day=1)
            ultimo_mes = primeiro - timedelta(days=1)
            return d[d.apply(lambda r: mes_ref_de(r) == ultimo_mes.strftime("%Y-%m"), axis=1)]
        if periodo_acerto == "Mês específico" and mes_acerto_especifico:
            return d[d.apply(lambda r: mes_ref_de(r) == mes_acerto_especifico, axis=1)]
        if periodo_acerto == "Últimos 3 meses":
            return d[d.apply(lambda r: mes_ref_de(r) >=
                             somar_meses(hoje, -3).strftime("%Y-%m"), axis=1)]
        if periodo_acerto == "Este ano":
            return d[d.apply(lambda r: mes_ref_de(r).startswith(str(hoje.year)), axis=1)]
        return d

    df_ac = filtrar_acerto(df)
    res = calcular_acerto(
        df_ac, p1, p2, opcao_conjunta, dados, divisao_conjunta=0.5
    )

    st.divider()
    c1, c2, c3 = st.columns(3)
    c1.metric(f"👤 {p1} pagou", fmt_moeda(res["pago"][p1]))
    c2.metric(f"👤 {p2} pagou", fmt_moeda(res["pago"][p2]))
    c3.metric("Total pago", fmt_moeda(res["pago"][p1] + res["pago"][p2]))
    c4, c5, c6 = st.columns(3)
    c4.metric(f"🧾 {p1} consumiu", fmt_moeda(res["consumido"][p1]))
    c5.metric(f"🧾 {p2} consumiu", fmt_moeda(res["consumido"][p2]))
    c6.metric("Total consumo", fmt_moeda(res["consumido"][p1] + res["consumido"][p2]))

    st.divider()
    st.subheader("💸 Resultado do acerto")
    saldo_p1 = res["saldo"][p1]
    saldo_p2 = res["saldo"][p2]

    col_p1, col_p2 = st.columns(2)
    with col_p1:
        if saldo_p1 >= 0:
            st.success(f"**{p1} tem a receber**\n\n{fmt_moeda(saldo_p1)}")
        else:
            st.error(f"**{p1} deve transferir**\n\n{fmt_moeda(abs(saldo_p1))}")
    with col_p2:
        if saldo_p2 >= 0:
            st.success(f"**{p2} tem a receber**\n\n{fmt_moeda(saldo_p2)}")
        else:
            st.error(f"**{p2} deve transferir**\n\n{fmt_moeda(abs(saldo_p2))}")

    if abs(saldo_p1) < 0.01:
        st.info("🎉 Tudo certo! Ninguém precisa transferir nada.")
    elif saldo_p1 > 0:
        st.markdown(f"### ➡️ **{p2} deve transferir {fmt_moeda(saldo_p1)} para {p1}**")
    else:
        st.markdown(f"### ➡️ **{p1} deve transferir {fmt_moeda(abs(saldo_p1))} para {p2}**")

    if abs(saldo_p1) >= 0.01:
        devedor = p2 if saldo_p1 > 0 else p1
        credor = p1 if saldo_p1 > 0 else p2
        valor_acerto = abs(saldo_p1)
        with st.expander("📝 Registrar este acerto no histórico"):
            mes_acerto_label = (mes_acerto_especifico if periodo_acerto == "Mês específico"
                                else (mes_global if periodo_acerto == "Próximo mês"
                                      else hoje.strftime("%Y-%m")))
            obs = st.text_input("Observação (opcional)", key="obs_acerto")
            if st.button("✅ Registrar acerto como Pendente", key="btn_reg_acerto"):
                dados["acertos"].append({
                    "id": str(uuid.uuid4()),
                    "mes": mes_acerto_label,
                    "devedor": devedor,
                    "credor": credor,
                    "valor": float(valor_acerto),
                    "status": "Pendente",
                    "data_registro": datetime.now().strftime("%Y-%m-%d"),
                    "data_pagamento": None,
                    "observacao": obs,
                })
                if salvar_dados(dados):
                    st.success("Acerto registrado no histórico!")
                    st.rerun()

    with st.expander("📋 Ver detalhamento por categoria e pessoa"):
        df_desp = df_ac[df_ac["tipo"] == "despesa"].copy()
        if not df_desp.empty:
            grupos = list(df_desp.groupby(
                ["categoria", "pessoa", "pagador"], dropna=False, sort=False
            ))
            linhas_resumo = []
            for (categoria, pessoa, pagador), grupo in grupos:
                categoria_label = categoria if pd.notna(categoria) else "Sem categoria"
                pessoa_label = pessoa if pd.notna(pessoa) else "Não informado"
                pagador_label = pagador if pd.notna(pagador) else "Não informado"
                linhas_resumo.append({
                    "Categoria": categoria_label,
                    "Pessoa": pessoa_label,
                    "Pagador": pagador_label,
                    "Valor Total": fmt_moeda(grupo["valor"].sum()),
                })

            tabela_resumo = pd.DataFrame(linhas_resumo)
            selecao = st.dataframe(
                tabela_resumo,
                use_container_width=True,
                hide_index=True,
                on_select="rerun",
                selection_mode="single-row",
            )
            linhas_selecionadas = selecao.selection.rows
            if linhas_selecionadas:
                grupo_selecionado = grupos[linhas_selecionadas[0]][1]
                detalhes = grupo_selecionado.reindex(columns=[
                    "data", "descricao", "valor", "forma_pagamento", "classificacao"
                ]).copy()
                detalhes["data"] = (
                    pd.to_datetime(detalhes["data"], errors="coerce")
                    .dt.strftime("%d/%m/%Y")
                    .fillna("—")
                )
                detalhes["valor"] = detalhes["valor"].apply(fmt_moeda)
                detalhes = detalhes.rename(columns={
                    "data": "Data",
                    "descricao": "Descrição",
                    "valor": "Valor",
                    "forma_pagamento": "Forma de Pagamento",
                    "classificacao": "Classificação",
                })
                st.dataframe(detalhes, use_container_width=True, hide_index=True)
        else:
            st.info("Sem despesas no período.")


def render_acertos_pendentes():
    cabecalho_aba("✅", "Histórico de Acertos",
                  f"Acompanhe as transferências pendentes e já realizadas entre {p1} e {p2}.")

    if not dados["acertos"]:
        st.info("Nenhum acerto registrado ainda.")
        return

    pendentes = [a for a in dados["acertos"] if a["status"] == "Pendente"]
    pagos = [a for a in dados["acertos"] if a["status"] == "Transferido"]

    c1, c2, c3 = st.columns(3)
    c1.metric("Pendentes", len(pendentes))
    c2.metric("Transferidos", len(pagos))
    total_pend = sum(a["valor"] for a in pendentes)
    c3.metric("Total pendente", fmt_moeda(total_pend))

    st.divider()
    st.markdown("### 💸 Pendentes")
    if not pendentes:
        st.success("🎉 Nenhum acerto pendente!")
    else:
        for a in sorted(pendentes, key=lambda x: x["data_registro"]):
            cols = st.columns([1.0, 1.0, 1.0, 1.0, 1.5, 0.8, 0.8])
            cols[0].write(f"**{a['mes']}**")
            cols[1].write(f"👤 {a['devedor']}")
            cols[2].write(f"➡️ {a['credor']}")
            cols[3].write(f"**{fmt_moeda(a['valor'])}**")
            cols[4].caption(f"Reg.: {a['data_registro']} | {a.get('observacao','') or '—'}")
            if cols[5].button("✅ Pago", key=f"pg_{a['id']}"):
                a["status"] = "Transferido"
                a["data_pagamento"] = date.today().strftime("%Y-%m-%d")
                if salvar_dados(dados):
                    st.success("Marcado como transferido!")
                    st.rerun()
            if cols[6].button("🗑️", key=f"del_ac_{a['id']}"):
                dados["acertos"] = [x for x in dados["acertos"] if x["id"] != a["id"]]
                if salvar_dados(dados):
                    st.rerun()

    st.divider()
    st.markdown("### 📜 Histórico de transferidos")
    if not pagos:
        st.caption("Nenhum acerto transferido ainda.")
    else:
        hist = pd.DataFrame([
            {"Mês": a["mes"], "De": a["devedor"], "Para": a["credor"],
             "Valor": fmt_moeda(a["valor"]),
             "Data pagamento": a.get("data_pagamento", "—")}
            for a in sorted(pagos, key=lambda x: x.get("data_pagamento") or "", reverse=True)
        ])
        st.dataframe(hist, use_container_width=True, hide_index=True)


def render_relatorios():
    cabecalho_aba("📊", "Relatórios",
                  "Análises por período, pessoa, categoria e classificação Essencial/Não Essencial.")

    df = lancamentos_df(dados)
    if df.empty:
        st.info("Nenhum dado para exibir ainda.")
        return

    hoje = date.today()
    mes_global = st.session_state.mes_referencia_global

    col_per, col_pes, col_class = st.columns([2, 1, 1])
    with col_per:
        periodo = st.selectbox("Período",
                               ["Próximo mês", "Mês específico", "Intervalo personalizado",
                                "Este mês", "Mês passado", "Últimos 3 meses",
                                "Últimos 6 meses", "Este ano", "Tudo"],
                               key="rel_periodo_sel")
    with col_pes:
        pessoa_filtro = st.selectbox("Pessoa (relatórios)",
                                     ["Todas"] + opcoes_pessoas + ["Não informado"],
                                     key="rel_pessoa_sel")
    with col_class:
        class_filtro = st.selectbox("Classificação", ["Todas"] + CLASSIFICACOES,
                                    key="rel_class_sel")

    mes_especifico = None
    data_ini = None
    data_fim = None

    if periodo == "Mês específico":
        meses_com_dados = sorted(set(
            df["data"].apply(lambda d: d.strftime("%Y-%m")).tolist() +
            df["mes_referencia"].dropna().tolist() +
            [hoje.strftime("%Y-%m"), mes_global]
        ), reverse=True)
        index_padrao = meses_com_dados.index(mes_global) if mes_global in meses_com_dados else 0
        mes_especifico = st.selectbox("Escolha o mês", options=meses_com_dados,
                                      index=index_padrao,
                                      format_func=lambda m: f"{m[5:]}/{m[:4]}",
                                      key="rel_mes_esp_sel")
    elif periodo == "Intervalo personalizado":
        col_d1, col_d2 = st.columns(2)
        with col_d1:
            data_ini = st.date_input("Data inicial", value=hoje.replace(day=1),
                                     key="rel_data_ini")
        with col_d2:
            data_fim = st.date_input("Data final", value=hoje, key="rel_data_fim")
        if data_ini > data_fim:
            st.warning("A data inicial é maior que a final. Inverta os campos.")

    def filtrar(d):
        if periodo == "Próximo mês":
            return d[d.apply(lambda r: mes_ref_de(r) == mes_global, axis=1)]
        if periodo == "Este mês":
            return d[d.apply(lambda r: mes_ref_de(r) == hoje.strftime("%Y-%m"), axis=1)]
        if periodo == "Mês passado":
            primeiro = hoje.replace(day=1)
            ultimo_mes = primeiro - timedelta(days=1)
            return d[d.apply(lambda r: mes_ref_de(r) == ultimo_mes.strftime("%Y-%m"), axis=1)]
        if periodo == "Mês específico" and mes_especifico:
            return d[d.apply(lambda r: mes_ref_de(r) == mes_especifico, axis=1)]
        if periodo == "Intervalo personalizado" and data_ini and data_fim:
            ini_str = data_ini.strftime("%Y-%m")
            fim_str = data_fim.strftime("%Y-%m")
            return d[d.apply(lambda r: ini_str <= mes_ref_de(r) <= fim_str, axis=1)]
        if periodo == "Últimos 3 meses":
            return d[d.apply(lambda r: mes_ref_de(r) >=
                             somar_meses(hoje, -3).strftime("%Y-%m"), axis=1)]
        if periodo == "Últimos 6 meses":
            return d[d.apply(lambda r: mes_ref_de(r) >=
                             somar_meses(hoje, -6).strftime("%Y-%m"), axis=1)]
        if periodo == "Este ano":
            return d[d.apply(lambda r: mes_ref_de(r).startswith(str(hoje.year)), axis=1)]
        return d

    df_f = filtrar(df)
    if pessoa_filtro != "Todas":
        df_f = df_f[df_f["pessoa"] == pessoa_filtro]
    if class_filtro != "Todas":
        df_f = df_f[(df_f["classificacao"] == class_filtro) | (df_f["tipo"] == "receita")]

    desp = df_f[df_f["tipo"] == "despesa"]["valor"].sum()
    rec = df_f[df_f["tipo"] == "receita"]["valor"].sum()

    # 💰 Renda: soma todos os meses de referência presentes no filtro
    meses_no_filtro = set(df_f.apply(mes_ref_de, axis=1).dropna().unique())
    if not meses_no_filtro:
        # fallback: usa o mês global quando o filtro está vazio
        meses_no_filtro = {st.session_state.mes_referencia_global}

    renda_p1 = sum(get_renda(dados, m, p1) for m in meses_no_filtro)
    renda_p2 = sum(get_renda(dados, m, p2) for m in meses_no_filtro)
    renda = renda_p1 + renda_p2

    # Se filtrou por pessoa, usa só a renda dela no saldo
    if pessoa_filtro == p1:
        renda_para_saldo = renda_p1
    elif pessoa_filtro == p2:
        renda_para_saldo = renda_p2
    else:
        renda_para_saldo = renda

    dias = max((df_f["data"].max() - df_f["data"].min()).days + 1, 1) if not df_f.empty else 1
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("💸 Despesas", fmt_moeda(desp))
    c2.metric("💰 Renda", fmt_moeda(renda),
              help=f"{p1}: {fmt_moeda(renda_p1)} | {p2}: {fmt_moeda(renda_p2)}")
    c3.metric("📊 Saldo", fmt_moeda(renda_para_saldo - desp),
              help=f"Renda ({fmt_moeda(renda_para_saldo)}) − Despesas ({fmt_moeda(desp)})")
    c4.metric("📅 Média diária", fmt_moeda(desp / dias))

    # 🪙 Receitas extras (caso você ainda queira ver separado)
    if rec > 0:
        st.caption(f"🪙 Receitas extras lançadas no período: **{fmt_moeda(rec)}** "
                   f"(não entram no saldo acima)")

    st.divider()
    st.subheader("💼 Renda x Despesa x Economia por pessoa")
    st.caption("Usa a renda cadastrada na aba 💰 Renda.")

    if periodo == "Mês específico" and mes_especifico:
        renda_p1 = get_renda(dados, mes_especifico, p1)
        renda_p2 = get_renda(dados, mes_especifico, p2)
    elif periodo == "Próximo mês":
        renda_p1 = get_renda(dados, mes_global, p1)
        renda_p2 = get_renda(dados, mes_global, p2)
    elif periodo == "Este mês":
        mes_alvo = hoje.strftime("%Y-%m")
        renda_p1 = get_renda(dados, mes_alvo, p1)
        renda_p2 = get_renda(dados, mes_alvo, p2)
    else:
        renda_p1 = renda_p2 = 0.0

    if renda_p1 > 0 or renda_p2 > 0:
        df_desp = df_f[df_f["tipo"] == "despesa"]
        desp_p1 = df_desp[df_desp["pagador"] == p1]["valor"].sum()
        desp_p2 = df_desp[df_desp["pagador"] == p2]["valor"].sum()
        col_a, col_b = st.columns(2)
        with col_a:
            st.markdown(f"**👤 {p1}**")
            st.write(f"Renda: {fmt_moeda(renda_p1)}")
            st.write(f"Despesas pagas: {fmt_moeda(desp_p1)}")
            eco = renda_p1 - desp_p1
            st.metric("Economia líquida", fmt_moeda(eco),
                      delta=f"{(eco/renda_p1*100):.1f}%" if renda_p1 > 0 else None)
        with col_b:
            st.markdown(f"**👤 {p2}**")
            st.write(f"Renda: {fmt_moeda(renda_p2)}")
            st.write(f"Despesas pagas: {fmt_moeda(desp_p2)}")
            eco = renda_p2 - desp_p2
            st.metric("Economia líquida", fmt_moeda(eco),
                      delta=f"{(eco/renda_p2*100):.1f}%" if renda_p2 > 0 else None)
    else:
        st.info("Cadastre a renda mensal na aba 💰 Renda para ver a economia líquida.")

    st.divider()
    st.subheader("👥 Gastos por pessoa")
    df_desp_pessoa = df_f[df_f["tipo"] == "despesa"]
    if not df_desp_pessoa.empty:
        agg_pessoa = df_desp_pessoa.groupby("pessoa")["valor"].sum().reset_index()
        agg_pessoa = agg_pessoa.sort_values("valor", ascending=False)
        total_geral = agg_pessoa["valor"].sum()
        n_cols = min(len(agg_pessoa), 4)
        cols_p = st.columns(n_cols)
        for i, (_, r) in enumerate(agg_pessoa.iterrows()):
            pct = (r["valor"] / total_geral * 100) if total_geral > 0 else 0
            with cols_p[i % n_cols]:
                st.metric(f"👤 {r['pessoa']}", fmt_moeda(r["valor"]), f"{pct:.1f}%")

        col_p1, col_p2 = st.columns(2)
        with col_p1:
            fig = px.pie(agg_pessoa, values="valor", names="pessoa", hole=0.4,
                         title="Distribuição por pessoa")
            fig.update_traces(textposition='inside', textinfo='percent+label')
            st.plotly_chart(fig, use_container_width=True, key="rel_pie_pessoa")
        with col_p2:
            agg_cat_pessoa = df_desp_pessoa.groupby(["categoria", "pessoa"])["valor"].sum().reset_index()
            fig = px.bar(agg_cat_pessoa, x="categoria", y="valor", color="pessoa",
                         barmode="stack",
                         labels={"categoria": "Categoria", "valor": "R$", "pessoa": "Pessoa"},
                         title="Gastos por categoria e pessoa")
            fig.update_traces(texttemplate='R$ %{y:,.2f}', textposition='inside')
            st.plotly_chart(fig, use_container_width=True, key="rel_bar_cat_pessoa")
    else:
        st.info("Sem despesas no período.")

    st.divider()
    st.subheader("🎨 Essencial vs Não Essencial")
    df_desp_class = df_f[df_f["tipo"] == "despesa"]
    if not df_desp_class.empty:
        agg_class = df_desp_class.groupby("classificacao")["valor"].sum().reset_index()
        col_e1, col_e2 = st.columns(2)
        with col_e1:
            fig = px.pie(agg_class, values="valor", names="classificacao", hole=0.4,
                         title="Distribuição por classificação", color="classificacao",
                         color_discrete_map={"Essencial": "#10b981", "Não Essencial": "#f59e0b"})
            fig.update_traces(textposition='inside', textinfo='percent+label')
            st.plotly_chart(fig, use_container_width=True, key="rel_pie_class")
        with col_e2:
            df_cat_class = df_desp_class.groupby(["categoria", "classificacao"])["valor"].sum().reset_index()
            fig = px.bar(df_cat_class, x="categoria", y="valor", color="classificacao",
                         barmode="stack", title="Categorias por classificação",
                         color_discrete_map={"Essencial": "#10b981", "Não Essencial": "#f59e0b"})
            st.plotly_chart(fig, use_container_width=True, key="rel_bar_class")

    st.divider()
    st.subheader("📅 Evolução mensal por pessoa")
    df_desp2 = df_f[df_f["tipo"] == "despesa"].copy()
    if not df_desp2.empty:
        df_desp2["mes"] = df_desp2.apply(mes_ref_de, axis=1)
        agg_mes_pessoa = df_desp2.groupby(["mes", "pessoa"])["valor"].sum().reset_index()
        fig = px.bar(agg_mes_pessoa, x="mes", y="valor", color="pessoa",
                     barmode="group",
                     labels={"mes": "Mês", "valor": "R$", "pessoa": "Pessoa"},
                     title="Despesas mensais por pessoa")
        fig.update_traces(texttemplate='R$ %{y:,.2f}', textposition='outside')
        st.plotly_chart(fig, use_container_width=True, key="rel_bar_evol_pessoa")

    st.divider()
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Gastos por categoria")
        df_desp = df_f[df_f["tipo"] == "despesa"]
        if not df_desp.empty:
            agg = df_desp.groupby("categoria")["valor"].sum().reset_index()
            fig = px.pie(agg, values="valor", names="categoria", hole=0.4,
                         title="Distribuição das despesas")
            fig.update_traces(textposition='inside', textinfo='percent+label')
            st.plotly_chart(fig, use_container_width=True, key="rel_pie_cat")
        with col2:
            st.subheader("Renda vs Despesas por mês")

            # Despesas por mês
            df_f2 = df_f.copy()
            df_f2["mes"] = df_f2.apply(mes_ref_de, axis=1)
            agrup_desp = (df_f2[df_f2["tipo"] == "despesa"]
                        .groupby("mes")["valor"].sum()
                        .reset_index()
                        .rename(columns={"valor": "Despesas"}))

            # Renda por mês (das rendas cadastradas)
            meses_graf = sorted(df_f2["mes"].dropna().unique())
            rendas_rows = []
            for m in meses_graf:
                rendas_rows.append({
                    "mes": m,
                    "Renda": get_renda(dados, m, p1) + get_renda(dados, m, p2)
                })
            agrup_renda = pd.DataFrame(rendas_rows)

            # Junta os dois
            agrup = pd.merge(agrup_desp, agrup_renda, on="mes", how="outer").fillna(0)
            agrup = agrup.melt(id_vars="mes", value_vars=["Renda", "Despesas"],
                            var_name="Tipo", value_name="valor")

            if not agrup.empty:
                fig = px.bar(agrup, x="mes", y="valor", color="Tipo", barmode="group",
                            labels={"mes": "Mês", "valor": "R$", "Tipo": "Tipo"},
                            color_discrete_map={"Despesas": "#f87171", "Renda": "#10b981"})
                st.plotly_chart(fig, use_container_width=True, key="rel_bar_renda_desp")

    st.divider()
    st.subheader("Evolução de gastos vs meta mensal (Últimos 12 meses + Próximo mês)")
    st.session_state.setdefault(
        "rel_meta_mensal",
        float(dados.get("meta_mensal", 0.0)),
    )
    meta_mensal = st.number_input(
        "Meta Mensal (R$)",
        min_value=0.0,
        step=100.0,
        format="%.2f",
        key="rel_meta_mensal",
        on_change=salvar_meta_mensal,
        help="Defina o limite mensal para comparar com os gastos de cada mês.",
    )

    # 1. Gera 13 meses: de 11 meses atrás (-11) até o próximo mês (+1)
    # Ex: de Dez/2025 até Dez/2026 (se hoje for Nov/2026)
    meses_janela = [
        somar_meses(hoje, i).strftime("%Y-%m") for i in range(-11, 2)
    ]

    # 2. Filtra as despesas contidas nessa janela de 13 meses
    df_g = df[
        (df["tipo"] == "despesa") & 
        (df.apply(lambda r: mes_ref_de(r) in meses_janela, axis=1))
    ].copy()

    # Aplica os filtros laterais de Pessoa e Classificação se ativos
    if pessoa_filtro != "Todas":
        df_g = df_g[df_g["pessoa"] == pessoa_filtro]
    if class_filtro != "Todas":
        df_g = df_g[df_g["classificacao"] == class_filtro]

    # 3. Agrupa por mês de referência e reindexa para garanir todas as 13 barras
    if df_g.empty:
        agg_mes = pd.DataFrame({"mes": meses_janela, "valor": 0.0})
    else:
        df_g["mes"] = df_g.apply(mes_ref_de, axis=1)
        agg_mes = df_g.groupby("mes")["valor"].sum().reset_index()
        agg_mes = (
            agg_mes.set_index("mes")
            .reindex(meses_janela, fill_value=0.0)
            .rename_axis("mes")
            .reset_index()
        )

    agg_mes["meta_mensal"] = meta_mensal

    # 4. Renderiza o gráfico destacando o próximo mês
    # Dica visual: a barra do próximo mês pode ter uma cor levemente diferente ou borda tracejada
    mes_proximo_str = somar_meses(hoje, 1).strftime("%Y-%m")
    cores_barras = [
        "#a78bfa" if m == mes_proximo_str else "#f87171" 
        for m in agg_mes["mes"]
    ]

    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=agg_mes["mes"],
        y=agg_mes["valor"],
        name="Gasto / Projetado",
        text=agg_mes["valor"].apply(lambda v: f"R$ {v:,.2f}" if v > 0 else ""),
        textposition="outside",
        marker_color=cores_barras,
    ))
    fig.add_trace(go.Scatter(
        x=agg_mes["mes"],
        y=agg_mes["meta_mensal"],
        name="Meta mensal",
        mode="lines+markers",
        line=dict(color="#10b981", width=3, dash="dot"),
    ))
    fig.update_layout(
        xaxis_title="Mês (Últimos 12m + Projetado)",
        yaxis_title="R$",
        hovermode="x unified",
        template="plotly_dark",
    )
    st.plotly_chart(fig, use_container_width=True, key="rel_bar_acumulado")


def render_projecao():
    cabecalho_aba("📈", "Projeção de Parcelas",
                  "Veja quanto já está comprometido nos próximos meses por causa de compras parceladas.")

    df = lancamentos_df(dados)
    if df.empty:
        st.info("Sem dados para projetar.")
        return

    hoje = date.today()
    meses_futuros = st.slider("Meses para projetar", 3, 24, 12, key="proj_meses_slider")
    parcelas = df[df["eh_parcela"]].copy()
    if parcelas.empty:
        st.info("Nenhuma compra parcelada registrada.")
        return

    meses_ref = [somar_meses(hoje, i).strftime("%Y-%m") for i in range(meses_futuros)]
    dados_proj = []

    for m in meses_ref:
        sub = parcelas[parcelas["mes_referencia"] == m]
        
        # Filtra parcelas por pessoa / pagador
        val_p1 = sub[sub["pessoa"] == p1]["valor"].sum()
        val_p2 = sub[sub["pessoa"] == p2]["valor"].sum()
        val_conjunto = sub[sub["pessoa"] == opcao_conjunta]["valor"].sum()
        val_total = sub["valor"].sum()

        dados_proj.append({
            "Mês": m,
            f"Indiv. {p1}": val_p1,
            f"Indiv. {p2}": val_p2,
            f"Dividido ({opcao_conjunta})": val_conjunto,
            "Total Geral": val_total
        })

    df_proj = pd.DataFrame(dados_proj)
    
    # Formatação para exibição na tabela
    df_show = df_proj.copy()
    df_show["Mês"] = df_show["Mês"].apply(lambda m: f"{m[5:]}/{m[:4]}")
    df_show[f"Indiv. {p1}"] = df_show[f"Indiv. {p1}"].apply(fmt_moeda)
    df_show[f"Indiv. {p2}"] = df_show[f"Indiv. {p2}"].apply(fmt_moeda)
    df_show[f"Dividido ({opcao_conjunta})"] = df_show[f"Dividido ({opcao_conjunta})"].apply(fmt_moeda)
    df_show["Total Geral"] = df_show["Total Geral"].apply(fmt_moeda)

    st.dataframe(df_show, use_container_width=True, hide_index=True)

    # Gráfico empilhado mostrando a distribuição exata de cada categoria
    fig = px.bar(
        df_proj, 
        x="Mês", 
        y=[f"Indiv. {p1}", f"Indiv. {p2}", f"Dividido ({opcao_conjunta})"], 
        barmode="stack",
        title=f"Comprometimento futuro em parcelas ({meses_futuros} meses)",
        labels={"value": "R$", "variable": "Origem do Gasto"}
    )
    fig.update_layout(yaxis_title="R$")
    st.plotly_chart(fig, use_container_width=True, key="proj_bar")

    st.metric("Total comprometido no período", fmt_moeda(df_proj["Total Geral"].sum()))


def render_financiamentos():
    cabecalho_aba(
        "🏦",
        "Financiamentos",
        "Cadastre financiamentos, acompanhe a quitação, reajuste parcelas e registre amortizações extras.",
    )

    # 1. FORMULÁRIO DE CADASTRO
    with st.expander("➕ Cadastrar Novo Financiamento", expanded=not dados["financiamentos"]):
        with st.form("novo_fin"):
            c1, c2 = st.columns(2)
            with c1:
                fin_desc = st.text_input(
                    "Descrição", placeholder="Ex: Apartamento, Carro", key="fin_desc_input"
                )
                fin_valor_total = st.number_input(
                    "Valor Financiado / Original (R$)",
                    min_value=0.0,
                    step=1000.0,
                    format="%.2f",
                    key="fin_valor_total_input",
                )
                fin_parcela = st.number_input(
                    "Valor da Parcela Mensal Atual (R$)",
                    min_value=0.0,
                    step=10.0,
                    format="%.2f",
                    key="fin_parcela_input",
                )
            with c2:
                fin_prazo = st.number_input(
                    "Prazo Total (meses)", min_value=1, value=360, step=1, key="fin_prazo_input"
                )
                fin_pagas = st.number_input(
                    "Parcelas já pagas", min_value=0, value=0, step=1, key="fin_pagas_input"
                )
                fin_amortizado = st.number_input(
                    "Amortização Extra Acumulada (R$)",
                    min_value=0.0,
                    value=0.0,
                    step=500.0,
                    format="%.2f",
                    help="Valor total já quitado via aportes extras / FGTS",
                    key="fin_amortizado_input",
                )
                fin_pessoa = st.selectbox("Responsável", opcoes_pessoas, key="fin_pessoa_input")

            salvar_fin = st.form_submit_button("💾 Adicionar Financiamento", type="primary")

        if salvar_fin:
            if not fin_desc.strip():
                st.error("Informe uma descrição para o financiamento.")
            elif fin_valor_total <= 0 or fin_parcela <= 0:
                st.error("Informe valores válidos para o contrato e parcela.")
            elif fin_pagas > fin_prazo:
                st.error("O número de parcelas pagas não pode superar o prazo total.")
            else:
                dados["financiamentos"].append({
                    "id": str(uuid.uuid4()),
                    "descricao": fin_desc.strip(),
                    "valor_total": float(fin_valor_total),
                    "valor_parcela": float(fin_parcela),
                    "prazo": int(fin_prazo),
                    "pagas": int(fin_pagas),
                    "amortizacao_extra": float(fin_amortizado),
                    "pessoa": fin_pessoa,
                })
                if salvar_dados(dados):
                    st.success("Financiamento cadastrado com sucesso!")
                    st.rerun()

    st.divider()

    if not dados["financiamentos"]:
        st.info("Nenhum financiamento cadastrado.")
        return

    # 2. MÉTRICAS CONSOLIDADAS
    total_parcela_mensal = sum(f["valor_parcela"] for f in dados["financiamentos"])
    total_amortizado_extra = sum(f.get("amortizacao_extra", 0.0) for f in dados["financiamentos"])
    
    total_saldo_restante = 0.0
    total_pago = 0.0
    total_contratado = 0.0

    for f in dados["financiamentos"]:
        restantes = max(f["prazo"] - f["pagas"], 0)
        amort = f.get("amortizacao_extra", 0.0)
        pago_parc = f["valor_parcela"] * f["pagas"]
        
        saldo_futuro = f["valor_parcela"] * restantes
        pago_total = pago_parc + amort
        contratado = (f["valor_parcela"] * f["prazo"]) + amort

        total_saldo_restante += saldo_futuro
        total_pago += pago_total
        total_contratado += contratado

    pct_geral = (total_pago / total_contratado) if total_contratado > 0 else 0.0

    st.markdown("#### 📊 Panorama Geral")
    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Comprometimento Mensal", fmt_moeda(total_parcela_mensal))
    m2.metric("Total Restante a Pagar", fmt_moeda(total_saldo_restante))
    m3.metric(
        "Total Já Pago / Amortizado", 
        fmt_moeda(total_pago), 
        help=f"Inclui {fmt_moeda(total_amortizado_extra)} em amortizações extras (FGTS/Aportes)."
    )
    m4.metric("Quitação Global", f"{pct_geral * 100:.1f}%")

    st.divider()

    # 3. LISTAGEM E GERENCIAMENTO DE CADA FINANCIAMENTO
    for f in dados["financiamentos"]:
        fid = f["id"]
        f.setdefault("amortizacao_extra", 0.0)
        
        restantes = max(f["prazo"] - f["pagas"], 0)
        amort_extra = float(f["amortizacao_extra"])
        
        pago_parcelas = f["valor_parcela"] * f["pagas"]
        total_pago_item = pago_parcelas + amort_extra
        
        # Saldo futuro real baseado na parcela atualizada
        saldo_futuro = f["valor_parcela"] * restantes
        total_previsto = total_pago_item + saldo_futuro
        pct = (total_pago_item / total_previsto) if total_previsto > 0 else 0.0

        with st.expander(f"🏠 {f['descricao']} — {f['pessoa']} ({pct * 100:.1f}% quitado)"):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Parcelas Pagas", f"{f['pagas']}/{f['prazo']}")
            c2.metric("Total Pago (Parcelas + Extra)", fmt_moeda(total_pago_item))
            c3.metric("Saldo Futuro Restante", fmt_moeda(saldo_futuro))
            c4.metric("Valor Financiado Original", fmt_moeda(f["valor_total"]))

            st.progress(min(pct, 1.0), text=f"Progresso de Quitação: {pct * 100:.1f}% ({restantes} parcelas restantes)")

            st.markdown("---")
            st.markdown("##### ⚙️ Atualizações do Contrato")

            # Linha 1 de Atualizações
            col_act1, col_act2 = st.columns(2)
            with col_act1:
                novas_pagas = st.number_input(
                    "Parcelas pagas",
                    min_value=0,
                    max_value=f["prazo"],
                    value=f["pagas"],
                    key=f"pag_{fid}",
                )
                if novas_pagas != f["pagas"]:
                    f["pagas"] = int(novas_pagas)
                    if salvar_dados(dados):
                        st.rerun()

            with col_act2:
                novo_val_parc = st.number_input(
                    "Valor parcela atual (R$)",
                    min_value=0.0,
                    value=float(f["valor_parcela"]),
                    step=5.0,
                    format="%.2f",
                    key=f"reaj_{fid}",
                )
                if novo_val_parc != f["valor_parcela"]:
                    f["valor_parcela"] = float(novo_val_parc)
                    if salvar_dados(dados):
                        st.rerun()

            # Linha 2 de Atualizações
            col_act3, col_act4 = st.columns([3, 1])
            with col_act3:
                nova_amort = st.number_input(
                    "Amortização Extra Acumulada (R$)",
                    min_value=0.0,
                    value=float(f.get("amortizacao_extra", 0.0)),
                    step=500.0,
                    format="%.2f",
                    help="Insira o valor acumulado amortizado por fora (FGTS / aportes)",
                    key=f"amort_{fid}",
                )
                if nova_amort != f.get("amortizacao_extra", 0.0):
                    f["amortizacao_extra"] = float(nova_amort)
                    if salvar_dados(dados):
                        st.rerun()

            with col_act4:
                st.write("")
                st.write("")
                if st.button("🗑️ Excluir", key=f"delf_{fid}", type="secondary", width="stretch"):
                    dados["financiamentos"] = [x for x in dados["financiamentos"] if x["id"] != fid]
                    if salvar_dados(dados):
                        st.success("Financiamento removido.")
                        st.rerun()
                        
def render_dividas():
    cabecalho_aba("🤝", "Empréstimos Concedidos",
                  "Registre empréstimos feitos a outras pessoas e acompanhe o recebimento.")

    with st.form("nova_divida"):
        c1, c2, c3 = st.columns(3)
        with c1:
            d_pessoa = st.text_input("Pessoa/Devedor", placeholder="Ex: Joao/Maria",
                                     key="div_pessoa_input")
            d_valor_total = st.number_input("Valor total (R$)", min_value=0.0,
                                            step=10.0, format="%.2f",
                                            key="div_valor_total_input")
        with c2:
            d_parcela = st.number_input("Valor da parcela (R$)", min_value=0.0,
                                        step=10.0, format="%.2f",
                                        key="div_parcela_input")
            d_prazo = st.number_input("Nº de parcelas", min_value=1, value=12, step=1,
                                      key="div_prazo_input")
        with c3:
            d_recebidas = st.number_input("Parcelas já recebidas", min_value=0, value=0,
                                          step=1, key="div_recebidas_input")
            d_obs = st.text_input("Observação", key="div_obs_input")
        if st.form_submit_button("➕ Adicionar dívida", type="primary"):
            if d_pessoa and d_valor_total > 0:
                dados["dividas"].append({
                    "id": str(uuid.uuid4()),
                    "pessoa": d_pessoa,
                    "valor_total": float(d_valor_total),
                    "valor_parcela": float(d_parcela),
                    "prazo": int(d_prazo),
                    "recebidas": int(d_recebidas),
                    "observacao": d_obs,
                })
                if salvar_dados(dados):
                    st.success("Dívida adicionada!")
                    st.rerun()

    st.divider()
    if not dados["dividas"]:
        st.info("Nenhuma dívida registrada.")
        return

    for d in dados["dividas"]:
        restantes = d["prazo"] - d["recebidas"]
        recebido = d["valor_parcela"] * d["recebidas"]
        a_receber = d["valor_parcela"] * restantes
        pct = d["recebidas"] / d["prazo"] if d["prazo"] > 0 else 0
        with st.expander(f"👤 {d['pessoa']} — {d['prazo']}x de {fmt_moeda(d['valor_parcela'])}"):
            c1, c2, c3, c4 = st.columns(4)
            c1.metric("Parcelas recebidas", f"{d['recebidas']}/{d['prazo']}")
            c2.metric("Total recebido", fmt_moeda(recebido))
            c3.metric("A receber", fmt_moeda(a_receber))
            c4.metric("Valor total", fmt_moeda(d["valor_total"]))
            st.progress(min(pct, 1.0), text=f"{pct*100:.1f}% recebido")
            if d.get("observacao"):
                st.caption(f"📝 {d['observacao']}")
            cc1, cc2 = st.columns(2)
            nova_rec = cc1.number_input("Atualizar parcelas recebidas",
                                        min_value=0, max_value=d["prazo"],
                                        value=d["recebidas"], key=f"rec_{d['id']}")
            if nova_rec != d["recebidas"]:
                d["recebidas"] = int(nova_rec)
                salvar_dados(dados)
                st.rerun()
            if cc2.button("🗑️ Excluir", key=f"deld_{d['id']}"):
                dados["dividas"] = [x for x in dados["dividas"] if x["id"] != d["id"]]
                if salvar_dados(dados):
                    st.rerun()


def render_importar():
    cabecalho_aba("⚙️", "Importar Excel",
                  "Importe a aba 'Lançamentos_Gastos_Cartão' do Excel. "
                  "Linhas com 'Número de Parcelas' > 1 viram compras parceladas.")

    arquivo = st.file_uploader("Selecione o arquivo .xlsx", type=["xlsx"],
                               key="import_file_uploader")
    if not arquivo:
        return

    try:
        df_imp = pd.read_excel(arquivo, sheet_name="Lançamentos_Gastos_Cartão")
        st.write("**Prévia dos dados:**")
        st.dataframe(df_imp.head(20), use_container_width=True)

        col_data = "Data"
        col_valor = "Valor"
        col_cat = "Categoria"
        col_desc = "Descrição"
        col_pessoa = "Realizada por"
        col_parc = "Número de Parcelas"

        faltando = [c for c in [col_data, col_valor, col_desc, col_pessoa]
                    if c not in df_imp.columns]
        if faltando:
            st.error(f"Colunas faltando: {faltando}")
            return

        st.success(f"✅ {len(df_imp)} linhas encontradas.")
        modo = st.radio("Modo de importação",
                        ["Classificar tudo como Essencial",
                         "Usar coluna Categoria (Essencial/Não Essencial)",
                         "Definir classificação fixa"],
                        horizontal=True, key="import_modo_radio")
        class_fixa = "Essencial"
        if modo == "Definir classificação fixa":
            class_fixa = st.selectbox("Classificação", CLASSIFICACOES,
                                      key="import_class_fixa")

        if st.button("🚀 Importar", type="primary", key="btn_importar"):
            importados = 0
            erros = 0

            for _, row in df_imp.iterrows():
                try:
                    data_raw = row[col_data]
                    if pd.isna(data_raw):
                        continue
                    if isinstance(data_raw, str):
                        try:
                            data_lanc = pd.to_datetime(data_raw).date()
                        except Exception:
                            continue
                    else:
                        data_lanc = pd.to_datetime(data_raw).date()

                    valor = row[col_valor]
                    if pd.isna(valor) or not isinstance(valor, (int, float)):
                        try:
                            valor = float(str(valor).replace("=", "").split("*")[0])
                        except Exception:
                            erros += 1
                            continue
                    valor = float(valor)
                    if valor <= 0:
                        continue

                    desc = str(row.get(col_desc, "—"))[:80]
                    pessoa_raw = str(row.get(col_pessoa, opcao_conjunta)).strip()
                    pessoa = pessoa_raw if pessoa_raw in opcoes_pagadores else opcao_conjunta

                    n_parc = row.get(col_parc, 1)
                    try:
                        n_parc = int(float(n_parc)) if not pd.isna(n_parc) else 1
                    except Exception:
                        n_parc = 1
                    n_parc = max(1, n_parc)

                    if modo == "Usar coluna Categoria (Essencial/Não Essencial)":
                        cat_val = str(row.get(col_cat, "Essencial")).strip()
                        classificacao = cat_val if cat_val in CLASSIFICACOES else "Essencial"
                    elif modo == "Definir classificação fixa":
                        classificacao = class_fixa
                    else:
                        classificacao = "Essencial"

                    categoria = "Importado"
                    pagador = p2 if pessoa == opcao_conjunta else pessoa

                    if n_parc > 1:
                        grupo_id = str(uuid.uuid4())
                        parcelas = calcular_parcelas(valor, n_parc)
                        for idx, v in enumerate(parcelas):
                            mes_ref = somar_meses(data_lanc, idx).strftime("%Y-%m")
                            dados["lancamentos"].append({
                                "id": str(uuid.uuid4()),
                                "data": data_lanc.strftime("%Y-%m-%d"),
                                "tipo": "despesa", "valor": float(v),
                                "categoria": categoria, "classificacao": classificacao,
                                "descricao": desc, "forma_pagamento": "Crédito",
                                "pessoa": pessoa, "pagador": pagador,
                                "parcela_atual": idx + 1, "total_parcelas": n_parc,
                                "grupo_parcela": grupo_id, "valor_total": valor,
                                "mes_referencia": mes_ref, "eh_parcela": True,
                                "antecipado": False, "antecipado_por": None,
                            })
                            importados += 1
                    else:
                        mes_ref = data_lanc.strftime("%Y-%m")
                        dados["lancamentos"].append({
                            "id": str(uuid.uuid4()),
                            "data": data_lanc.strftime("%Y-%m-%d"),
                            "tipo": "despesa", "valor": valor,
                            "categoria": categoria, "classificacao": classificacao,
                            "descricao": desc, "forma_pagamento": "—",
                            "pessoa": pessoa, "pagador": pagador,
                            "eh_parcela": False, "mes_referencia": mes_ref,
                            "antecipado": False, "antecipado_por": None,
                        })
                        importados += 1
                except Exception:
                    erros += 1
                    continue

            if salvar_dados(dados):
                st.success(f"✅ {importados} lançamentos importados. {erros} erros ignorados.")
                st.rerun()
    except Exception as e:
        st.error(f"Erro ao ler arquivo: {e}")
        st.info("Verifique se a aba se chama 'Lançamentos_Gastos_Cartão'.")


# ======================= RESUMO TOPO =======================
def resumo_topo():
    if dados["lancamentos"] or dados.get("rendas"):
        df_topo = lancamentos_df(dados)
        mes_ref = st.session_state.get("mes_referencia_global") or somar_meses(date.today(), 1).strftime("%Y-%m")
        if df_topo.empty:
            desp_mes = 0.0
        else:
            df_mes = df_topo[df_topo.apply(lambda r: mes_ref_de(r) == mes_ref, axis=1)]
            desp_mes = df_mes[df_mes["tipo"] == "despesa"]["valor"].sum()

        # 💰 Renda do mês (vinda da aba Renda) — substitui "Receitas do mês"
        renda_p1 = get_renda(dados, mes_ref, p1)
        renda_p2 = get_renda(dados, mes_ref, p2)
        renda_mes = renda_p1 + renda_p2

        pendentes = [a for a in dados["acertos"] if a["status"] == "Pendente"]
        total_pend = sum(a["valor"] for a in pendentes)

        c1, c2, c3 = st.columns(3) # Mudei para 3 colunas
        c1.metric("💸 Despesas do mês", fmt_moeda(desp_mes))
        c2.metric("💰 Renda do mês", fmt_moeda(renda_mes),
                  help=f"{p1}: {fmt_moeda(renda_p1)} | {p2}: {fmt_moeda(renda_p2)}")
        c3.metric("⏳ Acertos pendentes",
                  f"{len(pendentes)}" if len(pendentes) == 0
                  else f"{len(pendentes)} ({fmt_moeda(total_pend)})")
        st.divider()
    else:
        st.info("👋 Bem-vindo! Comece cadastrando um lançamento na aba **➕ Novo**.")
        st.divider()


# ======================= NAVEGAÇÃO =======================
st.markdown("""
<div class="main-title"><span style="color: #10b981;">💰</span> Controle de Custos</div>
""", unsafe_allow_html=True)
st.markdown('<div class="subtitle">Gerencie despesas e receitas com sincronização no Firebase Firestore</div>',
            unsafe_allow_html=True)

with st.sidebar:
    st.caption(f"👤 {st.session_state['user']['email']}")
    if st.button("🚪 Sair", key="btn_sair"):
        st.session_state.clear()
        st.rerun()

    with st.expander("🔗 Compartilhar Banco de Dados"):
        st.write("Compartilhe este código com quem deve usar o mesmo banco:")
        st.code(CURRENT_WORKSPACE_ID)

        user_uid = st.session_state["user"]["uid"]
        workspace_padrao = f"ws_{user_uid[:8]}"
        if st.session_state.pop("workspace_proprio_restaurado", False):
            st.success("Workspace próprio restaurado com sucesso.")

        if st.session_state["workspace_id"] != workspace_padrao:
            if st.button(
                "🔄 Restaurar Meu Workspace Próprio",
                key="btn_restaurar_workspace",
            ):
                try:
                    db.collection("usuarios").document(user_uid).set(
                        {"workspace_id": workspace_padrao},
                        merge=True,
                    )
                except Exception as erro:
                    st.error(f"Erro ao restaurar seu workspace: {erro}")
                else:
                    st.session_state["workspace_id"] = workspace_padrao
                    st.session_state.pop("dados", None)
                    st.session_state["workspace_proprio_restaurado"] = True
                    st.rerun()

        codigo_workspace = st.text_input(
            "Código do workspace de outra pessoa",
            key="codigo_workspace_conectar",
        )
        if st.button("Conectar ao Workspace", key="btn_conectar_workspace"):
            novo_workspace_id = codigo_workspace.strip()
            if not novo_workspace_id or "/" in novo_workspace_id:
                st.error("Informe um código de workspace válido.")
            else:
                try:
                    db.collection("usuarios").document(
                        st.session_state["user"]["uid"]
                    ).set({"workspace_id": novo_workspace_id}, merge=True)
                except Exception as erro:
                    st.error(f"Erro ao conectar ao workspace: {erro}")
                else:
                    st.session_state["workspace_id"] = novo_workspace_id
                    st.session_state.pop("dados", None)
                    st.rerun()

    st.header("⚙️ Configurações")
    st.toggle("👁️ Mostrar valores", value=True, key="mostrar_valores")
    if st.session_state.get("mostrar_valores", True):
        st.caption("👁️ Valores visíveis")
    else:
        st.caption("🙈 Valores ocultos")

    if st.button("🔄 Recarregar dados do Firebase", key="btn_reconectar"):
        usuario_atual = st.session_state["user"]
        workspace_atual = st.session_state["workspace_id"]
        st.session_state.clear()
        st.session_state["user"] = usuario_atual
        st.session_state["workspace_id"] = workspace_atual
        st.rerun()
    st.caption("Sincroniza automaticamente ao salvar/editar")
    st.divider()

    # 🆕 Mês de referência global editável
    st.subheader("📅 Mês de referência")

    # Lista de meses disponíveis (baseado nos dados + corrente + próximo)
    meses_disponiveis = sorted(set(
        [date.today().strftime("%Y-%m"),
         somar_meses(date.today(), 1).strftime("%Y-%m"),
         somar_meses(date.today(), -1).strftime("%Y-%m")] +
        list(dados["rendas"].keys()) +
        [l.get("mes_referencia", "") for l in dados["lancamentos"] if l.get("mes_referencia")]
    ), reverse=True)
    meses_disponiveis = [m for m in meses_disponiveis if m]

    mes_atual_global = st.session_state.mes_referencia_global
    if mes_atual_global not in meses_disponiveis:
        meses_disponiveis.insert(0, mes_atual_global)

    mes_escolhido = st.selectbox(
        "Selecione",
        options=meses_disponiveis,
        index=meses_disponiveis.index(mes_atual_global),
        format_func=lambda m: f"{m[5:]}/{m[:4]}",
        key="sidebar_mes_sel",
        label_visibility="collapsed",
    )
    st.session_state.mes_referencia_global = mes_escolhido

    # Campo manual para digitar um mês específico
    novo_mes_sidebar = st.text_input(
        "Ou digite (YYYY-MM)",
        placeholder="Ex: 2026-12",
        key="sidebar_mes_input",
        label_visibility="collapsed",
    )
    if novo_mes_sidebar and len(novo_mes_sidebar) == 7 and novo_mes_sidebar[4] == "-":
        try:
            int(novo_mes_sidebar[:4])
            int(novo_mes_sidebar[5:])
            st.session_state.mes_referencia_global = novo_mes_sidebar
        except ValueError:
            st.caption("⚠️ Formato inválido. Use YYYY-MM.")

    st.caption(f"📍 Mês ativo: **{st.session_state.mes_referencia_global[5:]}/{st.session_state.mes_referencia_global[:4]}**")
    st.divider()

class render_Emprestimos_Concedidos:
    ...

paginas_por_secao = {
    "Operação": {
        "➕ Novo Lançamento": render_novo,
        "📋 Lançamentos": render_lista,
        "💼 Renda Mensal": render_renda,
    },
    "Planejamento": {
        "🎯 Orçamentos": render_orcamentos,
        "📈 Projeção": render_projecao,
        "🏦 Financiamentos": render_financiamentos,
        "🤝 Empréstimos Concedidos": render_dividas,
    },
    "Análise": {
        "⚖️ Acerto de Contas": render_acerto,
        "📜 Histórico de Acertos": render_acertos_pendentes,
        "📊 Relatórios": render_relatorios,
    },
    "Configuração": {
        "🏷️ Categorias": render_categorias,
        "⚙️ Importar Excel": render_importar,
    },
}

secao_ativa = st.segmented_control(
    "Seção",
    options=list(paginas_por_secao),
    default="Operação",
    key="nav_secao",
    label_visibility="collapsed",
    width="stretch",
)
pagina_ativa = st.selectbox(
    "Página",
    options=list(paginas_por_secao[secao_ativa]),
    key=f"nav_pagina_{secao_ativa}",
    label_visibility="collapsed",
)
st.divider()
resumo_topo()
paginas_por_secao[secao_ativa][pagina_ativa]()
from datetime import date, datetime, timedelta
from html import escape as html_escape

import pandas as pd
import streamlit as st

from src.firebase_service import salvar_dados

ICONE_CATEGORIA_FALLBACK = "🏷️"
ICONES_CATEGORIA_PADRAO = {
    "Alimentação": "🍽️",
    "Transporte": "🚗",
    "Moradia": "🏠",
    "Lazer": "🎉",
    "Saúde": "❤️",
    "Educação": "📚",
    "Compras": "🛍️",
    "Contas": "🧾",
    "Outros": "📦",
}
ICONES_CATEGORIA_OPCOES = [
    "🍽️", "🚗", "🏠", "🎉", "❤️", "📚", "🛍️", "🧾", "📦",
    "🏷️", "💳", "✈️", "🐾", "🎁", "💻", "⚡", "🏥", "🚌",
]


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

def lancamentos_df(dados):
    cols = ["id","data","tipo","valor","categoria","descricao","forma_pagamento",
            "pessoa","eh_parcela","mes_referencia","pagador","classificacao",
            "antecipado","antecipado_por","parcela_atual","total_parcelas",
            "grupo_parcela"]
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
    mes_referencia_padrao = df["data"].dt.strftime("%Y-%m")
    df["mes_referencia"] = (
        df["mes_referencia"].astype("string")
        .replace("", pd.NA)
        .fillna(mes_referencia_padrao)
        .fillna("")
        .astype(str)
    )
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


def classificar_contrato(contrato, hoje=None):
    if not isinstance(contrato, dict):
        return "invalido"
    vencimento = contrato.get("vencimento")
    if not isinstance(vencimento, str) or not vencimento.strip():
        return "invalido"
    try:
        data_vencimento = date.fromisoformat(vencimento)
        antecedencia = int(contrato.get("antecedencia_dias", 30))
    except (TypeError, ValueError, OverflowError):
        return "invalido"

    hoje = hoje or date.today()
    if data_vencimento < hoje:
        return "vencido"

    dias_para_renegociar = (
        data_vencimento - timedelta(days=antecedencia) - hoje
    ).days
    if dias_para_renegociar <= 0:
        return "renegociar_agora"
    if dias_para_renegociar <= 15:
        return "proximo"
    return "em_dia"


def get_renda(dados, mes, pessoa):
    return float(dados["rendas"].get(mes, {}).get(pessoa, 0.0))

def _mes_referencia_valido(mes_ref):
    if not isinstance(mes_ref, str):
        return False
    try:
        datetime.strptime(mes_ref, "%Y-%m")
    except ValueError:
        return False
    return len(mes_ref) == 7

def obter_meta_mes(dados, mes_ref, categoria):
    """Resolve a meta explícita, a última meta anterior e, por fim, o valor legado."""
    metas = dados.get("metas", {})
    if not isinstance(metas, dict) or not _mes_referencia_valido(mes_ref):
        metas = {}

    meta_mes = metas.get(mes_ref, {})
    if isinstance(meta_mes, dict) and categoria in meta_mes:
        return float(meta_mes[categoria])

    meses_anteriores = sorted(
        mes
        for mes, valores in metas.items()
        if _mes_referencia_valido(mes)
        and mes < mes_ref
        and isinstance(valores, dict)
        and categoria in valores
    )
    if meses_anteriores:
        return float(metas[meses_anteriores[-1]][categoria])

    if categoria == "despesa_total":
        return float(dados.get("meta_mensal", 0.0))
    return float(dados.get("orcamentos", {}).get(categoria, 0.0))

def get_meta(dados, mes):
    return obter_meta_mes(dados, mes, "despesa_total")


def obter_icone_categoria(dados, categoria):
    icones = dados.get("icones_categorias", {})
    if isinstance(icones, dict):
        icone_customizado = icones.get(categoria)
        if isinstance(icone_customizado, str) and icone_customizado.strip():
            return icone_customizado.strip()
    return (
        ICONES_CATEGORIA_PADRAO.get(categoria) or ICONE_CATEGORIA_FALLBACK
    )


def salvar_icone_categoria(
    dados, categoria, icone, categoria_anterior=None
):
    if icone is not None:
        if not isinstance(icone, str) or not icone.strip():
            st.error("Informe um ícone válido para a categoria.")
            return False
        icone = icone.strip()

    icones_originais = dados.get("icones_categorias")
    icones_existiam = "icones_categorias" in dados
    if isinstance(icones_originais, dict):
        icones = icones_originais
        icones_antes = icones.copy()
    else:
        icones = {}
        icones_antes = None
    dados["icones_categorias"] = icones

    if categoria_anterior is not None and categoria_anterior != categoria:
        icones.pop(categoria_anterior, None)
    if icone is None or icone == (
        ICONES_CATEGORIA_PADRAO.get(categoria) or ICONE_CATEGORIA_FALLBACK
    ):
        icones.pop(categoria, None)
    else:
        icones[categoria] = icone

    if salvar_dados(dados):
        return True

    if isinstance(icones_originais, dict):
        icones_originais.clear()
        icones_originais.update(icones_antes)
        dados["icones_categorias"] = icones_originais
    elif icones_existiam:
        dados["icones_categorias"] = icones_originais
    else:
        dados.pop("icones_categorias", None)
    return False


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


def salvar_meta_mensal(mes_ref, chave_widget):
    dados = st.session_state.dados
    valor_anterior = float(dados.get("meta_mensal", 0.0))
    metas = dados.setdefault("metas", {})
    meta_mes = metas.setdefault(mes_ref, {})
    meta_mes_anterior = meta_mes.get("despesa_total")
    valor_novo = float(st.session_state[chave_widget])
    dados["meta_mensal"] = valor_novo
    meta_mes["despesa_total"] = valor_novo
    if not salvar_dados(dados):
        dados["meta_mensal"] = valor_anterior
        if meta_mes_anterior is None:
            meta_mes.pop("despesa_total", None)
            if not meta_mes:
                metas.pop(mes_ref, None)
        else:
            meta_mes["despesa_total"] = meta_mes_anterior
        st.session_state[chave_widget] = (
            float(meta_mes_anterior)
            if meta_mes_anterior is not None
            else obter_meta_mes(dados, mes_ref, "despesa_total")
        )
def eh_ultima_parcela(lancamento) -> bool:
    if not lancamento.get("eh_parcela"):
        return False
    atual = lancamento.get("parcela_atual")
    total = lancamento.get("total_parcelas")
    if pd.isna(atual) or pd.isna(total):
        return False
    atual_int = int(atual)
    total_int = int(total)
    return total_int > 1 and atual_int == total_int


def eh_primeira_parcela(lancamento) -> bool:
    if not lancamento.get("eh_parcela"):
        return False
    atual = lancamento.get("parcela_atual")
    total = lancamento.get("total_parcelas")
    if pd.isna(atual) or pd.isna(total):
        return False
    atual_int = int(atual)
    total_int = int(total)
    return total_int > 1 and atual_int == 1


def calcular_balanco_parcelas_cartao(df, mes_referencia):
    """Calcula parcelas liberadas, novas e saldo líquido do mês no crédito."""
    balanco_zerado = {
        "total_liberado": 0.0,
        "total_novas_parcelas": 0.0,
        "saldo_parcelas": 0.0,
    }
    if df is None or df.empty or "valor" not in df.columns:
        return balanco_zerado

    df_mes = df[
        df["tipo"].astype(str).str.casefold().eq("despesa")
        & df["forma_pagamento"].astype(str).str.casefold().eq("crédito")
        & df["mes_referencia"].eq(mes_referencia)
    ]
    if df_mes.empty:
        return balanco_zerado

    df_ultimas = df_mes[df_mes.apply(eh_ultima_parcela, axis=1)]
    df_novas = df_mes[df_mes.apply(eh_primeira_parcela, axis=1)]
    total_liberado = float(df_ultimas["valor"].sum())
    total_novas_parcelas = float(df_novas["valor"].sum())

    return {
        "total_liberado": total_liberado,
        "total_novas_parcelas": total_novas_parcelas,
        "saldo_parcelas": total_liberado - total_novas_parcelas,
    }


def calcular_impacto_parcelas_mes(df, mes_ref):
    """Calcula no mês o efeito de parcelas encerradas antes e iniciadas nele."""
    impacto_zerado = {
        "liberado_no_mes": 0.0,
        "novas_no_mes": 0.0,
        "balanco_liquido": 0.0,
    }
    colunas_necessarias = {"tipo", "forma_pagamento", "mes_referencia", "valor"}
    if (
        df is None
        or df.empty
        or not colunas_necessarias.issubset(df.columns)
        or not _mes_referencia_valido(mes_ref)
    ):
        return impacto_zerado

    mes_anterior = somar_meses(
        datetime.strptime(mes_ref, "%Y-%m").date(), -1
    ).strftime("%Y-%m")
    despesas_credito = (
        df["tipo"].astype(str).str.casefold().eq("despesa")
        & df["forma_pagamento"].astype(str).str.casefold().eq("crédito")
    )
    df_anterior = df[
        despesas_credito & df["mes_referencia"].eq(mes_anterior)
    ]
    df_mes = df[
        despesas_credito & df["mes_referencia"].eq(mes_ref)
    ]

    liberado_no_mes = (
        float(
            df_anterior[
                df_anterior.apply(eh_ultima_parcela, axis=1)
            ]["valor"].sum()
        )
        if not df_anterior.empty else 0.0
    )
    novas_no_mes = (
        float(
            df_mes[
                df_mes.apply(eh_primeira_parcela, axis=1)
            ]["valor"].sum()
        )
        if not df_mes.empty else 0.0
    )
    return {
        "liberado_no_mes": liberado_no_mes,
        "novas_no_mes": novas_no_mes,
        "balanco_liquido": liberado_no_mes - novas_no_mes,
    }
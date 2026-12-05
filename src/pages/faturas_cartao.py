import pandas as pd
import streamlit as st

from src.utils import cabecalho_aba, fmt_moeda, lancamentos_df, mes_ref_de


def _parcela_label(lancamento):
    if lancamento.get("eh_recorrencia"):
        return "Recorrente"
    if not lancamento.get("eh_parcela"):
        return "À vista"
    atual = lancamento.get("parcela_atual")
    total = lancamento.get("total_parcelas")
    if pd.notna(atual) and pd.notna(total):
        return f"{int(atual)}/{int(total)}"
    return "Parcelada"


def render_faturas_cartao():
    dados = st.session_state.dados
    mes_ref = st.session_state.mes_referencia_global
    cabecalho_aba(
        "💳",
        "Faturas de Cartão",
        f"Despesas lançadas no crédito para {mes_ref[5:]}/{mes_ref[:4]}, "
        "incluindo parcelas previstas para este mês.",
    )

    df = lancamentos_df(dados)
    if df.empty:
        st.info("Nenhum lançamento de cartão para o mês selecionado.")
        return

    df_mes = df[
        (df["tipo"].astype(str).str.casefold() == "despesa")
        & (df["forma_pagamento"].astype(str).str.casefold() == "crédito")
        & df.apply(lambda row: mes_ref_de(row) == mes_ref, axis=1)
    ].copy()

    total_fatura = float(df_mes["valor"].sum()) if not df_mes.empty else 0.0
    df_parcelas = df_mes[df_mes["eh_parcela"]]
    total_parcelas = float(df_parcelas["valor"].sum())
    metricas = st.columns(3)
    metricas[0].metric("💳 Fatura estimada", fmt_moeda(total_fatura))
    metricas[1].metric("🧾 Despesas no crédito", str(len(df_mes)))
    metricas[2].metric("🔁 Parcelas do mês", fmt_moeda(total_parcelas))

    if df_mes.empty:
        st.info("Nenhuma despesa no crédito para o mês selecionado.")
        return

    st.subheader("Lançamentos da fatura")
    tabela = pd.DataFrame(
        {
            "Data da compra": df_mes["data"].apply(
                lambda valor: valor.strftime("%d/%m/%Y")
                if pd.notna(valor) else "—"
            ),
            "Descrição": df_mes["descricao"].fillna("—"),
            "Categoria": df_mes["categoria"].fillna("—"),
            "Pessoa": df_mes["pessoa"].fillna("Não informado"),
            "Pagador": df_mes["pagador"].fillna("Não informado"),
            "Parcela": df_mes.apply(_parcela_label, axis=1),
            "Valor": df_mes["valor"].apply(fmt_moeda),
        }
    )
    st.dataframe(tabela, use_container_width=True, hide_index=True)

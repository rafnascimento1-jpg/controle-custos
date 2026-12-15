import pandas as pd
import streamlit as st

from src.finance_engine import obter_opcoes_membros
from src.utils import (
    cabecalho_aba,
    eh_ultima_parcela,
    fmt_moeda,
    get_renda,
    lancamentos_df,
)


def _parcela_label(lancamento) -> str:
    if lancamento.get("eh_recorrencia"):
        return "Recorrente"
    if not lancamento.get("eh_parcela"):
        return "À vista"
    atual = lancamento.get("parcela_atual")
    total = lancamento.get("total_parcelas")
    if pd.notna(atual) and pd.notna(total):
        base = f"{int(atual)}/{int(total)}"
        return f"{base} · 🏁 Última" if eh_ultima_parcela(lancamento) else base
    return "Parcelada"


def render_faturas_cartao():
    dados = st.session_state.dados
    mes_ref = st.session_state.mes_referencia_global
    p1, p2, _, _ = obter_opcoes_membros(dados)

    cabecalho_aba(
        "💳",
        "Faturas de Cartão",
        f"Despesas lançadas no crédito para {mes_ref[5:]}/{mes_ref[:4]}, "
        "incluindo parcelas previstas para este mês e compras que se encerram.",
    )

    df = lancamentos_df(dados)
    if df.empty:
        st.info("Nenhum lançamento de cartão para o mês selecionado.")
        return

    df_mes = df[
        (df["tipo"].astype(str).str.casefold() == "despesa")
        & (df["forma_pagamento"].astype(str).str.casefold() == "crédito")
        & df["mes_referencia"].eq(mes_ref)
    ].copy()

    total_fatura = float(df_mes["valor"].sum()) if not df_mes.empty else 0.0
    df_parcelas = df_mes[df_mes["eh_parcela"]] if not df_mes.empty else df_mes
    total_parcelas = float(df_parcelas["valor"].sum()) if not df_parcelas.empty else 0.0

    mask_ultimas = (
        df_mes.apply(eh_ultima_parcela, axis=1)
        if not df_mes.empty
        else pd.Series(dtype=bool)
    )
    df_ultimas = df_mes[mask_ultimas] if not df_mes.empty else df_mes
    total_liberado = float(df_ultimas["valor"].sum()) if not df_ultimas.empty else 0.0

    renda_mes = float(get_renda(dados, mes_ref, p1) + get_renda(dados, mes_ref, p2))
    if renda_mes > 0 and total_liberado > 0:
        pct_renda = (total_liberado / renda_mes) * 100
        delta_renda = f"+{pct_renda:.1f}% da renda no próximo mês".replace(".", ",")
    elif total_liberado > 0:
        delta_renda = f"{len(df_ultimas)} compra(s) encerrando"
    else:
        delta_renda = "Nenhuma parcela encerra neste mês"

    metricas = st.columns(3)
    metricas[0].metric(
        "💳 Fatura estimada",
        fmt_moeda(total_fatura),
        help=f"{len(df_mes)} despesa(s) no crédito neste mês",
    )
    metricas[1].metric(
        "🔁 Parcelas do mês",
        fmt_moeda(total_parcelas),
        help=f"{len(df_parcelas)} despesa(s) parcelada(s)",
    )
    metricas[2].metric(
        "🏁 Libera na renda",
        fmt_moeda(total_liberado),
        delta=delta_renda,
        help="Soma das últimas parcelas deste mês que deixam de pesar no mês seguinte.",
    )

    if df_mes.empty:
        st.info("Nenhuma despesa no crédito para o mês selecionado.")
        return

    if not df_ultimas.empty:
        st.info(
            f"🏁 **Últimas parcelas neste mês:** {len(df_ultimas)} compra(s) encerrando "
            f"(libera **{fmt_moeda(total_liberado)}** na próxima fatura / folga na renda)."
        )

    st.subheader("Lançamentos da fatura")
    apenas_ultimas = False
    if not df_ultimas.empty:
        apenas_ultimas = st.toggle(
            "Mostrar apenas últimas parcelas",
            value=False,
            key=f"fatura_apenas_ultimas_{mes_ref}",
        )

    df_exibir = df_ultimas if apenas_ultimas else df_mes

    tabela = pd.DataFrame(
        {
            "Data da compra": df_exibir["data"].apply(
                lambda valor: valor.strftime("%d/%m/%Y")
                if pd.notna(valor) else "—"
            ),
            "Descrição": df_exibir["descricao"].fillna("—"),
            "Categoria": df_exibir["categoria"].fillna("—"),
            "Pessoa": df_exibir["pessoa"].fillna("Não informado"),
            "Pagador": df_exibir["pagador"].fillna("Não informado"),
            "Parcela": df_exibir.apply(_parcela_label, axis=1),
            "Valor": df_exibir["valor"].apply(fmt_moeda),
        }
    )
    st.dataframe(tabela, use_container_width=True, hide_index=True)
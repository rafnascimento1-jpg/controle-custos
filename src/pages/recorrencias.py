from copy import deepcopy
from datetime import date, datetime

import pandas as pd
import streamlit as st

from src.config import CLASSIFICACOES, FORMAS_PAGAMENTO
from src.finance_engine import obter_opcoes_membros
from src.firebase_service import salvar_dados
from src.recurrence_service import (
    ajustar_valor_recorrencia,
    cancelar_recorrencia,
    criar_recorrencia,
    obter_valor_mensal,
    pausar_recorrencia,
    retomar_recorrencia,
    sincronizar_recorrencias,
)
from src.utils import cabecalho_aba, fmt_moeda, somar_meses


def _data_mes(mes_ref):
    try:
        mes = datetime.strptime(mes_ref, "%Y-%m").date().replace(day=1)
    except (TypeError, ValueError):
        return date.today().replace(day=1)
    return mes if mes.strftime("%Y-%m") == mes_ref else date.today().replace(day=1)


def _restaurar_dados(dados, snapshot):
    dados.clear()
    dados.update(snapshot)


def _salvar_operacao(dados, mes_alvo, operacao, mensagem_sucesso):
    snapshot = deepcopy(dados)
    try:
        operacao()
        sincronizar_recorrencias(dados, mes_alvo)
    except ValueError as erro:
        _restaurar_dados(dados, snapshot)
        st.error(f"Não foi possível atualizar a recorrência: {erro}")
        return

    if salvar_dados(dados):
        st.success(mensagem_sucesso)
        st.rerun()
    _restaurar_dados(dados, snapshot)


def _pausa_aberta(recorrencia):
    return next(
        (
            pausa for pausa in reversed(recorrencia.get("pausas", []))
            if pausa.get("fim") is None
        ),
        None,
    )


def _status_recorrencia(recorrencia, mes_ref):
    cancelada_em = recorrencia.get("cancelada_em")
    if cancelada_em:
        return f"Cancelada a partir de {cancelada_em}"
    pausa = _pausa_aberta(recorrencia)
    if pausa:
        return f"Pausada a partir de {pausa['inicio']}"
    quantidade = recorrencia.get("quantidade_meses")
    if quantidade is not None:
        fim = somar_meses(
            _data_mes(recorrencia["mes_inicio"]), quantidade - 1
        ).strftime("%Y-%m")
        if fim < mes_ref:
            return f"Concluída em {fim}"
    return "Ativa"


def _mes_acao_padrao(mes_global):
    mes_seguinte = somar_meses(date.today().replace(day=1), 1)
    return max(_data_mes(mes_global), mes_seguinte)


def render_recorrencias():
    dados = st.session_state.dados
    mes_global = st.session_state.mes_referencia_global
    if _data_mes(mes_global).strftime("%Y-%m") != mes_global:
        st.error("O mês de referência global deve estar no formato YYYY-MM.")
        return
    p1, p2, _, opcoes_pessoas = obter_opcoes_membros(dados)
    opcoes_pagadores = [p1, p2]
    categorias = dados.get("categorias", []) or ["Outros"]

    cabecalho_aba(
        "🔁",
        "Assinaturas & Recorrências",
        "Cadastre cobranças mensais pelo valor cobrado a cada mês, gerencie "
        "pausas e cancelamentos e registre reajustes sem alterar o histórico.",
    )
    st.info(
        "Esta página é para cobranças recorrentes. Lançamentos avulsos e compras "
        "parceladas continuam na página **Novo Lançamento**. O modelo atual "
        "identifica o cartão pela forma de pagamento (por exemplo, Crédito); "
        "não há um campo separado para apelido ou número do cartão."
    )

    with st.expander("➕ Cadastrar cobrança recorrente", expanded=not dados.get("recorrencias")):
        with st.form("form_nova_recorrencia"):
            descricao = st.text_input(
                "Descrição",
                placeholder="Ex.: Streaming, música ou armazenamento",
                key="recorrencia_descricao",
            )
            col_valor, col_inicio = st.columns(2)
            valor_mensal = col_valor.number_input(
                "Valor mensal (R$)",
                min_value=0.01,
                value=9.99,
                step=0.01,
                format="%.2f",
                key="recorrencia_valor_mensal",
            )
            mes_inicio = col_inicio.text_input(
                "Mês inicial (YYYY-MM)",
                value=mes_global,
                placeholder="2026-12",
                key="recorrencia_mes_inicio",
            )

            col_duracao, col_continua = st.columns([2, 1])
            quantidade_meses = col_duracao.number_input(
                "Quantidade de meses",
                min_value=1,
                max_value=360,
                value=12,
                step=1,
                key="recorrencia_quantidade_meses",
            )
            continua = col_continua.checkbox(
                "Assinatura contínua",
                help="Sem mês final. As cobranças são geradas conforme o mês "
                "de referência selecionado.",
                key="recorrencia_continua",
            )

            col_forma, col_categoria = st.columns(2)
            forma_pagamento = col_forma.selectbox(
                "Cartão / forma de pagamento",
                FORMAS_PAGAMENTO,
                index=FORMAS_PAGAMENTO.index("Crédito")
                if "Crédito" in FORMAS_PAGAMENTO else 0,
                key="recorrencia_forma_pagamento",
            )
            categoria = col_categoria.selectbox(
                "Categoria", categorias, key="recorrencia_categoria"
            )

            col_pessoa, col_pagador = st.columns(2)
            pessoa = col_pessoa.selectbox(
                "Membro / pessoa", opcoes_pessoas, key="recorrencia_pessoa"
            )
            pagador = col_pagador.selectbox(
                "Pagador", opcoes_pagadores, key="recorrencia_pagador"
            )
            classificacao = st.selectbox(
                "Classificação",
                CLASSIFICACOES,
                key="recorrencia_classificacao",
            )
            salvar = st.form_submit_button(
                "💾 Cadastrar recorrência", type="primary"
            )

        if salvar:
            snapshot = deepcopy(dados)
            try:
                criar_recorrencia(
                    dados,
                    descricao=descricao,
                    valor_mensal=valor_mensal,
                    mes_inicio=mes_inicio.strip(),
                    quantidade_meses=None if continua else int(quantidade_meses),
                    forma_pagamento=forma_pagamento,
                    categoria=categoria,
                    pessoa=pessoa,
                    pagador=pagador,
                    classificacao=classificacao,
                )
                sincronizar_recorrencias(dados, mes_global)
            except ValueError as erro:
                _restaurar_dados(dados, snapshot)
                st.error(f"Não foi possível cadastrar a recorrência: {erro}")
            else:
                if salvar_dados(dados):
                    st.success("Cobrança recorrente cadastrada e sincronizada.")
                    st.rerun()
                _restaurar_dados(dados, snapshot)

    recorrencias = dados.get("recorrencias", [])
    st.subheader("Cobranças cadastradas")
    if not recorrencias:
        st.info("Nenhuma cobrança recorrente cadastrada.")
        return

    mes_acao_default = _mes_acao_padrao(mes_global)
    mes_acao_minimo = date.today().replace(day=1)
    for recorrencia in recorrencias:
        descricao = recorrencia.get("descricao", "Cobrança recorrente")
        valor_atual = obter_valor_mensal(recorrencia, mes_global)
        status = _status_recorrencia(recorrencia, mes_global)
        with st.expander(
            f"{descricao} · {fmt_moeda(valor_atual)} / mês · {status}"
        ):
            quantidade = recorrencia.get("quantidade_meses")
            duracao = (
                "contínua"
                if quantidade is None
                else f"{quantidade} mês(es), desde {recorrencia['mes_inicio']}"
            )
            st.caption(
                f"{recorrencia.get('categoria', '—')} · "
                f"{recorrencia.get('pessoa', '—')} · "
                f"{recorrencia.get('forma_pagamento', '—')} · "
                f"Início: {recorrencia.get('mes_inicio', '—')} · {duracao}"
            )

            alteracoes = recorrencia.get("alteracoes", [])
            if alteracoes:
                st.write("**Histórico de valores:**")
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "A partir de": alteracao["mes_inicio"],
                                "Valor mensal": fmt_moeda(
                                    alteracao["valor_mensal"]
                                ),
                            }
                            for alteracao in alteracoes
                        ]
                    ),
                    hide_index=True,
                    use_container_width=True,
                )

            cancelada = bool(recorrencia.get("cancelada_em"))
            pausa_aberta = _pausa_aberta(recorrencia)
            if not cancelada:
                if pausa_aberta:
                    mes_retomada_minimo = max(
                        mes_acao_minimo,
                        somar_meses(
                            _data_mes(pausa_aberta["inicio"]), 1
                        ),
                    )
                    mes_retomada = st.date_input(
                        "Retomar a partir do mês",
                        value=max(mes_acao_default, mes_retomada_minimo),
                        min_value=mes_retomada_minimo,
                        key=f"recorrencia_retomada_{recorrencia['id']}",
                    )
                    if st.button(
                        "▶️ Retomar cobrança",
                        key=f"recorrencia_btn_retomar_{recorrencia['id']}",
                    ):
                        _salvar_operacao(
                            dados,
                            mes_global,
                            lambda: retomar_recorrencia(
                                dados,
                                recorrencia["id"],
                                mes_retomada.strftime("%Y-%m"),
                            ),
                            "Cobrança retomada.",
                        )
                else:
                    mes_acao = st.date_input(
                        "Pausar ou cancelar a partir do mês",
                        value=mes_acao_default,
                        min_value=mes_acao_minimo,
                        key=f"recorrencia_acao_{recorrencia['id']}",
                    )
                    col_pausar, col_cancelar = st.columns(2)
                    if col_pausar.button(
                        "⏸️ Pausar",
                        key=f"recorrencia_btn_pausar_{recorrencia['id']}",
                    ):
                        _salvar_operacao(
                            dados,
                            mes_global,
                            lambda: pausar_recorrencia(
                                dados,
                                recorrencia["id"],
                                mes_acao.strftime("%Y-%m"),
                            ),
                            "Cobrança pausada.",
                        )
                    if col_cancelar.button(
                        "🛑 Cancelar futuras cobranças",
                        key=f"recorrencia_btn_cancelar_{recorrencia['id']}",
                    ):
                        _salvar_operacao(
                            dados,
                            mes_global,
                            lambda: cancelar_recorrencia(
                                dados,
                                recorrencia["id"],
                                mes_acao.strftime("%Y-%m"),
                            ),
                            "Cobranças futuras canceladas.",
                        )

                with st.form(f"form_reajuste_{recorrencia['id']}"):
                    mes_reajuste = st.text_input(
                        "Aplicar novo valor a partir de (YYYY-MM)",
                        value=mes_acao_default.strftime("%Y-%m"),
                        key=f"recorrencia_mes_reajuste_{recorrencia['id']}",
                    )
                    valor_reajustado = st.number_input(
                        "Novo valor mensal (R$)",
                        min_value=0.01,
                        value=valor_atual,
                        step=0.01,
                        format="%.2f",
                        key=f"recorrencia_valor_reajuste_{recorrencia['id']}",
                    )
                    aplicar_reajuste = st.form_submit_button(
                        "📈 Atualizar valor futuro"
                    )
                if aplicar_reajuste:
                    _salvar_operacao(
                        dados,
                        mes_global,
                        lambda: ajustar_valor_recorrencia(
                            dados,
                            recorrencia["id"],
                            mes_reajuste.strip(),
                            valor_reajustado,
                        ),
                        "Novo valor aplicado às cobranças futuras.",
                    )

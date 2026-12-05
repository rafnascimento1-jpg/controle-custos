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
    editar_recorrencia,
    excluir_recorrencia,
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


def _opcoes_com_atual(opcoes, atual, fallback):
    valores = [atual] if isinstance(atual, str) and atual else []
    valores.extend(opcoes)
    if not valores:
        valores.append(fallback)
    return list(dict.fromkeys(valores))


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
            mes_valor_edicao = max(
                date.today().replace(day=1),
                _data_mes(recorrencia["mes_inicio"]),
            ).strftime("%Y-%m")
            valor_edicao_atual = obter_valor_mensal(
                recorrencia, mes_valor_edicao
            )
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

            with st.form(f"form_editar_recorrencia_{recorrencia['id']}"):
                st.markdown("**✏️ Editar recorrência**")
                descricao_edicao = st.text_input(
                    "Descrição",
                    value=recorrencia.get("descricao", ""),
                    key=f"recorrencia_editar_descricao_{recorrencia['id']}",
                )
                col_valor_edicao, col_inicio_edicao = st.columns(2)
                valor_edicao = col_valor_edicao.number_input(
                    "Valor mensal (R$)",
                    min_value=0.01,
                    value=float(valor_edicao_atual),
                    step=0.01,
                    format="%.2f",
                    key=f"recorrencia_editar_valor_{recorrencia['id']}",
                )
                mes_inicio_edicao = col_inicio_edicao.text_input(
                    "Mês inicial (YYYY-MM)",
                    value=recorrencia.get("mes_inicio", mes_global),
                    key=f"recorrencia_editar_inicio_{recorrencia['id']}",
                )

                col_duracao_edicao, col_continua_edicao = st.columns([2, 1])
                quantidade_atual = recorrencia.get("quantidade_meses")
                quantidade_valida = (
                    quantidade_atual
                    if isinstance(quantidade_atual, int)
                    and not isinstance(quantidade_atual, bool)
                    and quantidade_atual >= 1
                    else 12
                )
                quantidade_edicao = col_duracao_edicao.number_input(
                    "Quantidade de meses",
                    min_value=1,
                    max_value=max(360, quantidade_valida),
                    value=quantidade_valida,
                    step=1,
                    key=f"recorrencia_editar_quantidade_{recorrencia['id']}",
                )
                continua_edicao = col_continua_edicao.checkbox(
                    "Assinatura contínua",
                    value=quantidade_atual is None,
                    key=f"recorrencia_editar_continua_{recorrencia['id']}",
                )

                forma_atual = recorrencia.get("forma_pagamento")
                formas_edicao = _opcoes_com_atual(
                    FORMAS_PAGAMENTO, forma_atual, "Crédito"
                )
                categoria_atual = recorrencia.get("categoria")
                categorias_edicao = _opcoes_com_atual(
                    categorias, categoria_atual, "Outros"
                )
                col_forma_edicao, col_categoria_edicao = st.columns(2)
                forma_edicao = col_forma_edicao.selectbox(
                    "Cartão / forma de pagamento",
                    formas_edicao,
                    index=formas_edicao.index(forma_atual)
                    if forma_atual in formas_edicao else 0,
                    key=f"recorrencia_editar_forma_{recorrencia['id']}",
                )
                categoria_edicao = col_categoria_edicao.selectbox(
                    "Categoria",
                    categorias_edicao,
                    index=categorias_edicao.index(categoria_atual)
                    if categoria_atual in categorias_edicao else 0,
                    key=f"recorrencia_editar_categoria_{recorrencia['id']}",
                )

                pessoa_atual = recorrencia.get("pessoa")
                pessoas_edicao = _opcoes_com_atual(
                    opcoes_pessoas, pessoa_atual, p1
                )
                pagador_atual = recorrencia.get("pagador", pessoa_atual)
                pagadores_edicao = _opcoes_com_atual(
                    opcoes_pagadores, pagador_atual, p1
                )
                col_pessoa_edicao, col_pagador_edicao = st.columns(2)
                pessoa_edicao = col_pessoa_edicao.selectbox(
                    "Membro / pessoa",
                    pessoas_edicao,
                    index=pessoas_edicao.index(pessoa_atual)
                    if pessoa_atual in pessoas_edicao else 0,
                    key=f"recorrencia_editar_pessoa_{recorrencia['id']}",
                )
                pagador_edicao = col_pagador_edicao.selectbox(
                    "Pagador",
                    pagadores_edicao,
                    index=pagadores_edicao.index(pagador_atual)
                    if pagador_atual in pagadores_edicao else 0,
                    key=f"recorrencia_editar_pagador_{recorrencia['id']}",
                )

                classificacao_atual = recorrencia.get("classificacao")
                classificacoes_edicao = _opcoes_com_atual(
                    CLASSIFICACOES, classificacao_atual, "Essencial"
                )
                classificacao_edicao = st.selectbox(
                    "Classificação",
                    classificacoes_edicao,
                    index=classificacoes_edicao.index(classificacao_atual)
                    if classificacao_atual in classificacoes_edicao else 0,
                    key=f"recorrencia_editar_classificacao_{recorrencia['id']}",
                )
                salvar_edicao = st.form_submit_button(
                    "💾 Salvar alterações", type="primary"
                )

            if salvar_edicao:
                _salvar_operacao(
                    dados,
                    mes_global,
                    lambda: editar_recorrencia(
                        dados,
                        recorrencia["id"],
                        descricao=descricao_edicao,
                        valor_mensal=valor_edicao,
                        mes_inicio=mes_inicio_edicao.strip(),
                        quantidade_meses=(
                            None if continua_edicao else int(quantidade_edicao)
                        ),
                        forma_pagamento=forma_edicao,
                        categoria=categoria_edicao,
                        pessoa=pessoa_edicao,
                        pagador=pagador_edicao,
                        classificacao=classificacao_edicao,
                    ),
                    "Cobrança recorrente atualizada.",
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

            with st.form(f"form_excluir_recorrencia_{recorrencia['id']}"):
                st.markdown("**🗑️ Excluir recorrência**")
                confirmar_exclusao = st.checkbox(
                    "Confirmo a exclusão desta recorrência",
                    key=f"recorrencia_confirmar_exclusao_{recorrencia['id']}",
                )
                remover_futuros = st.checkbox(
                    "Remover lançamentos vinculados deste mês em diante",
                    value=True,
                    help="Desmarque para manter esses lançamentos como despesas avulsas.",
                    key=f"recorrencia_remover_futuros_{recorrencia['id']}",
                )
                remover_passados = st.checkbox(
                    "Remover também lançamentos vinculados de meses passados",
                    value=False,
                    key=f"recorrencia_remover_passados_{recorrencia['id']}",
                )
                confirmar_excluir = st.form_submit_button(
                    "🗑️ Excluir recorrência"
                )

            if confirmar_excluir:
                if not confirmar_exclusao:
                    st.warning("Marque a confirmação antes de excluir.")
                else:
                    _salvar_operacao(
                        dados,
                        mes_global,
                        lambda: excluir_recorrencia(
                            dados,
                            recorrencia["id"],
                            remover_lancamentos_futuros=remover_futuros,
                            remover_lancamentos_passados=remover_passados,
                        ),
                        "Recorrência excluída.",
                    )

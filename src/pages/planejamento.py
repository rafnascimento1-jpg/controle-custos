import calendar
from copy import deepcopy
from datetime import date, datetime, timedelta
from html import escape as html_escape
from urllib.parse import quote
import uuid

import pandas as pd
import plotly.express as px
import streamlit as st

from src.finance_engine import obter_opcoes_membros
from src.firebase_service import salvar_dados
from src.utils import (
    ICONE_CATEGORIA_FALLBACK, cabecalho_aba, fmt_moeda, lancamentos_df,
    classificar_contrato, obter_icone_categoria, obter_meta_mes, somar_meses,
)


def _adicionar_meses(data_base: date, meses: int) -> date:
    total_meses = data_base.month - 1 + meses
    ano = data_base.year + total_meses // 12
    mes = total_meses % 12 + 1
    dia = min(data_base.day, calendar.monthrange(ano, mes)[1])
    return date(ano, mes, dia)


def _gerar_link_google_agenda(contrato: dict, data_renegociacao: date) -> str:
    vencimento = _data_vencimento_segura(contrato)
    if vencimento is None:
        raise ValueError("O contrato não possui um vencimento válido.")
    titulo = f"Renegociar contrato: {contrato['empresa']}"
    detalhes = "\n".join(
        (
            f"Objeto: {contrato.get('objeto') or 'Não informado'}",
            f"Valor: {fmt_moeda(float(contrato.get('valor', 0.0)))}",
            f"Vencimento final: {vencimento.strftime('%d/%m/%Y')}",
            f"Observações: {contrato.get('observacoes') or 'Nenhuma'}",
        )
    )
    data_inicio = data_renegociacao.strftime("%Y%m%d")
    data_fim = (data_renegociacao + timedelta(days=1)).strftime("%Y%m%d")
    return (
        "https://calendar.google.com/calendar/render?action=TEMPLATE"
        f"&text={quote(titulo, safe='')}"
        f"&dates={data_inicio}/{data_fim}"
        f"&details={quote(detalhes, safe='')}"
    )


def _data_vencimento_segura(contrato):
    vencimento = contrato.get("vencimento")
    if not isinstance(vencimento, str) or not vencimento.strip():
        return None
    try:
        return date.fromisoformat(vencimento)
    except ValueError:
        return None


def render_contratos():
    dados = st.session_state.dados
    contratos_salvos = dados.get("contratos", [])
    if not isinstance(contratos_salvos, list):
        contratos_salvos = []
        st.warning("A lista de contratos está em formato inválido.")
    contratos_invalidos = [
        contrato
        for contrato in contratos_salvos
        if not isinstance(contrato, dict)
        or _data_vencimento_segura(contrato) is None
        or classificar_contrato(contrato) == "invalido"
    ]
    if contratos_invalidos:
        st.warning(
            f"{len(contratos_invalidos)} contrato(s) com vencimento inválido "
            "não podem ser exibidos. Os dados foram mantidos no workspace."
        )
    contratos = [
        contrato
        for contrato in contratos_salvos
        if isinstance(contrato, dict)
        and _data_vencimento_segura(contrato) is not None
        and classificar_contrato(contrato) != "invalido"
    ]
    cabecalho_aba(
        "📑",
        "Gestão de Contratos",
        "Acompanhe vencimentos, organize renegociações e renove contratos.",
    )

    with st.expander("➕ Cadastrar Novo Contrato", expanded=not contratos):
        with st.form("novo_contrato"):
            col1, col2 = st.columns(2)
            with col1:
                empresa = st.text_input(
                    "Empresa *",
                    placeholder="Ex: Empresa fornecedora",
                    key="contrato_empresa_input",
                )
                objeto = st.text_input(
                    "Objeto",
                    placeholder="Ex: Serviço de internet",
                    key="contrato_objeto_input",
                )
                valor = st.number_input(
                    "Valor (R$)",
                    min_value=0.0,
                    step=10.0,
                    format="%.2f",
                    key="contrato_valor_input",
                )
            with col2:
                vencimento = st.date_input(
                    "Vencimento",
                    value=date.today(),
                    key="contrato_vencimento_input",
                )
                antecedencia_dias = st.number_input(
                    "Antecedência para renegociação (dias)",
                    min_value=0,
                    value=30,
                    step=1,
                    key="contrato_antecedencia_input",
                )
                observacoes = st.text_area(
                    "Observações",
                    key="contrato_observacoes_input",
                )

            cadastrar = st.form_submit_button(
                "💾 Cadastrar Contrato",
                type="primary",
            )

        if cadastrar:
            if not empresa.strip():
                st.error("Informe o nome da empresa.")
            else:
                dados_novos = deepcopy(dados)
                dados_novos.setdefault("contratos", []).append(
                    {
                        "id": str(uuid.uuid4())[:8],
                        "empresa": empresa.strip(),
                        "objeto": objeto.strip(),
                        "valor": float(valor),
                        "vencimento": vencimento.strftime("%Y-%m-%d"),
                        "antecedencia_dias": int(antecedencia_dias),
                        "observacoes": observacoes.strip(),
                    }
                )
                if salvar_dados(dados_novos):
                    st.session_state.dados = dados_novos
                    st.success("Contrato cadastrado com sucesso!")
                    st.rerun()

    st.divider()
    if not contratos:
        st.info("Nenhum contrato cadastrado.")
        return

    hoje = date.today()
    contratos_ordenados = sorted(
        contratos,
        key=lambda contrato: (
            _data_vencimento_segura(contrato)
            - timedelta(days=int(contrato.get("antecedencia_dias", 30)))
        ),
    )
    for contrato in contratos_ordenados:
        vencimento_contrato = _data_vencimento_segura(contrato)
        data_renegociacao = vencimento_contrato - timedelta(
            days=int(contrato.get("antecedencia_dias", 30))
        )
        dias_ate_renegociacao = (data_renegociacao - hoje).days
        dias_ate_vencimento = (vencimento_contrato - hoje).days

        status = {
            "vencido": "🔴 Vencido",
            "renegociar_agora": "🟠 Renegociar agora",
            "proximo": "🟡 Próximo (<= 15d)",
            "em_dia": "🟢 Em dia",
        }[classificar_contrato(contrato, hoje)]

        with st.container(border=True):
            st.markdown(f"#### {contrato['empresa']}")
            st.markdown(
                f"**{status}** · Renegociar até "
                f"**{data_renegociacao.strftime('%d/%m/%Y')}**"
            )
            col1, col2 = st.columns(2)
            col1.write(f"**Objeto:** {contrato.get('objeto') or 'Não informado'}")
            col1.write(f"**Valor:** {fmt_moeda(float(contrato.get('valor', 0.0)))}")
            col2.write(
                f"**Vencimento:** {vencimento_contrato.strftime('%d/%m/%Y')}"
            )
            col2.write(
                f"**Prazo:** {dias_ate_vencimento} dia(s) até o vencimento"
            )
            if contrato.get("observacoes"):
                st.caption(f"📝 {contrato['observacoes']}")

            col_agenda, col_acoes = st.columns([1, 3])
            col_agenda.link_button(
                "📅 Google Agenda",
                _gerar_link_google_agenda(contrato, data_renegociacao),
                width="stretch",
            )
            with col_acoes:
                col_renovar, col_editar, col_excluir = st.columns(3)
                with col_renovar:
                    with st.popover(
                        "🔄 Renovar",
                        use_container_width=True,
                    ):
                        with st.form(key=f"form_renovar_{contrato['id']}"):
                            periodo_renovacao = st.selectbox(
                                "Período renovado",
                                options=[
                                    "6 meses",
                                    "12 meses (1 ano)",
                                    "24 meses (2 anos)",
                                    "Data específica",
                                ],
                                index=1,
                                key=f"periodo_renovacao_{contrato['id']}",
                            )
                            data_especifica = st.date_input(
                                "Novo vencimento (para data específica)",
                                value=_adicionar_meses(vencimento_contrato, 12),
                                help="Usada somente ao selecionar Data específica.",
                                key=f"data_renovacao_{contrato['id']}",
                            )
                            novo_valor = st.number_input(
                                "Novo valor (R$)",
                                min_value=0.0,
                                value=float(contrato.get("valor", 0.0)),
                                step=10.0,
                                format="%.2f",
                                key=f"valor_renovacao_{contrato['id']}",
                            )
                            confirmar_renovacao = st.form_submit_button(
                                "✅ Confirmar Renovação",
                                type="primary",
                            )

                        if confirmar_renovacao:
                            if periodo_renovacao == "6 meses":
                                novo_vencimento = _adicionar_meses(
                                    vencimento_contrato, 6
                                )
                            elif periodo_renovacao == "12 meses (1 ano)":
                                novo_vencimento = _adicionar_meses(
                                    vencimento_contrato, 12
                                )
                            elif periodo_renovacao == "24 meses (2 anos)":
                                novo_vencimento = _adicionar_meses(
                                    vencimento_contrato, 24
                                )
                            else:
                                novo_vencimento = data_especifica

                            dados_novos = deepcopy(dados)
                            contrato_novo = next(
                                item
                                for item in dados_novos["contratos"]
                                if item["id"] == contrato["id"]
                            )
                            contrato_novo["vencimento"] = novo_vencimento.strftime(
                                "%Y-%m-%d"
                            )
                            contrato_novo["valor"] = float(novo_valor)
                            if salvar_dados(dados_novos):
                                st.session_state.dados = dados_novos
                                st.toast("Contrato renovado com sucesso.")
                                st.rerun()

                with col_editar:
                    with st.popover(
                        "✏️ Editar",
                        use_container_width=True,
                    ):
                        with st.form(key=f"form_edit_{contrato['id']}"):
                            empresa_editada = st.text_input(
                                "Empresa *",
                                value=contrato.get("empresa", ""),
                                key=f"empresa_edit_{contrato['id']}",
                            )
                            objeto_editado = st.text_input(
                                "Objeto",
                                value=contrato.get("objeto", ""),
                                key=f"objeto_edit_{contrato['id']}",
                            )
                            valor_editado = st.number_input(
                                "Valor (R$)",
                                min_value=0.0,
                                value=float(contrato.get("valor", 0.0)),
                                step=10.0,
                                format="%.2f",
                                key=f"valor_edit_{contrato['id']}",
                            )
                            vencimento_editado = st.date_input(
                                "Vencimento",
                                value=vencimento_contrato,
                                key=f"vencimento_edit_{contrato['id']}",
                            )
                            antecedencia_editada = st.number_input(
                                "Antecedência para renegociação (dias)",
                                min_value=0,
                                value=int(contrato.get("antecedencia_dias", 30)),
                                step=1,
                                key=f"antecedencia_edit_{contrato['id']}",
                            )
                            observacoes_editadas = st.text_area(
                                "Observações",
                                value=contrato.get("observacoes", ""),
                                key=f"observacoes_edit_{contrato['id']}",
                            )
                            salvar_alteracoes = st.form_submit_button(
                                "💾 Salvar Alterações",
                                type="primary",
                            )

                        if salvar_alteracoes:
                            if not empresa_editada.strip():
                                st.error("Informe o nome da empresa.")
                            else:
                                dados_novos = deepcopy(dados)
                                contrato_novo = next(
                                    item
                                    for item in dados_novos["contratos"]
                                    if item["id"] == contrato["id"]
                                )
                                contrato_novo.update(
                                    {
                                        "empresa": empresa_editada.strip(),
                                        "objeto": objeto_editado.strip(),
                                        "valor": float(valor_editado),
                                        "vencimento": vencimento_editado.strftime(
                                            "%Y-%m-%d"
                                        ),
                                        "antecedencia_dias": int(
                                            antecedencia_editada
                                        ),
                                        "observacoes": observacoes_editadas.strip(),
                                    }
                                )
                                if salvar_dados(dados_novos):
                                    st.session_state.dados = dados_novos
                                    st.toast("Alterações salvas com sucesso.")
                                    st.rerun()

                with col_excluir:
                    if st.button(
                        "🗑️ Excluir",
                        key=f"excluir_contrato_{contrato['id']}",
                        width="stretch",
                    ):
                        dados_novos = deepcopy(dados)
                        dados_novos["contratos"] = [
                            item
                            for item in dados_novos.get("contratos", [])
                            if item["id"] != contrato["id"]
                        ]
                        if salvar_dados(dados_novos):
                            st.session_state.dados = dados_novos
                            st.success("Contrato removido.")
                            st.rerun()


def _salvar_meta_categoria(mes_ref, categoria, chave_widget):
    dados = st.session_state.dados
    metas = dados.setdefault("metas", {})
    meta_mes = metas.setdefault(mes_ref, {})
    valor_meta_anterior = meta_mes.get(categoria)
    total_anterior = meta_mes.get("despesa_total")
    valor_base_anterior = dados["orcamentos"].get(categoria)

    valor_novo = float(st.session_state[chave_widget])
    dados["orcamentos"][categoria] = valor_novo
    meta_mes[categoria] = valor_novo
    meta_mes["despesa_total"] = sum(
        obter_meta_mes(dados, mes_ref, categoria_atual)
        for categoria_atual in dados["categorias"]
    )
    if salvar_dados(dados):
        return

    if valor_base_anterior is None:
        dados["orcamentos"].pop(categoria, None)
    else:
        dados["orcamentos"][categoria] = valor_base_anterior
    if valor_meta_anterior is None:
        meta_mes.pop(categoria, None)
    else:
        meta_mes[categoria] = valor_meta_anterior
    if total_anterior is None:
        meta_mes.pop("despesa_total", None)
    else:
        meta_mes["despesa_total"] = total_anterior
    st.session_state[chave_widget] = obter_meta_mes(
        dados, mes_ref, categoria
    )
    if not meta_mes:
        metas.pop(mes_ref, None)


def _excluir_meta_historica(mes_ref, categoria):
    dados = st.session_state.dados
    metas = dados.get("metas", {})
    meta_mes = metas.get(mes_ref) if isinstance(metas, dict) else None
    if not isinstance(meta_mes, dict) or categoria not in meta_mes:
        st.error("Esse registro não está mais disponível. Atualize o histórico.")
        return False

    meta_mes_anterior = meta_mes.copy()
    meta_mes.pop(categoria)
    if not meta_mes:
        metas.pop(mes_ref)

    if salvar_dados(dados):
        return True

    metas[mes_ref] = meta_mes_anterior
    return False


def _formatar_categoria_historico(categoria):
    if categoria == "despesa_total":
        return "Meta total de despesa"
    return categoria


def render_orcamentos():
    dados = st.session_state.dados
    cabecalho_aba("🎯", "Orçamentos",
                  "Defina metas por categoria e acompanhe o quanto já gastou no mês.")

    df = lancamentos_df(dados)
    mes_atual = st.session_state.mes_referencia_global
    st.info(
        f"Metas visualizadas e editadas para **{mes_atual[5:]}/{mes_atual[:4]}**. "
        "Meses futuros sem meta explícita herdam a meta mais recente anterior."
    )

    if not df.empty:
        df_mes = df[
            (df["tipo"] == "despesa")
            & df["mes_referencia"].eq(mes_atual)
        ].copy()
    else:
        df_mes = df.iloc[0:0].copy()

    metas_mes = dados.get("metas", {}).get(mes_atual, {})
    valores_orcamento = {
        cat: obter_meta_mes(dados, mes_atual, cat)
        for cat in dados["categorias"]
    }
    meta_total = sum(valores_orcamento.values())
    gasto_total = float(df_mes["valor"].sum()) if not df_mes.empty else 0.0
    saldo_total = meta_total - gasto_total
    texto_saldo = (
        fmt_moeda(saldo_total)
        if saldo_total >= 0
        else f"-{fmt_moeda(abs(saldo_total))}"
    )
    ano_ref, mes_ref = (int(parte) for parte in mes_atual.split("-"))
    dias_mes = calendar.monthrange(ano_ref, mes_ref)[1]
    valor_por_dia = max(saldo_total, 0.0) / dias_mes
    texto_diario = (
        f"{fmt_moeda(valor_por_dia)}/dia"
        if saldo_total > 0
        else "R$ 0,00/dia"
    )

    st.markdown(
        """
        <style>
        .orcamento-resumo {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            box-sizing: border-box;
            min-width: 0;
            overflow: hidden;
            padding: 12px 14px;
            height: 100%;
        }
        .orcamento-resumo-label {
            color: #94a3b8;
            font-size: 0.78rem;
            margin-bottom: 6px;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        .orcamento-resumo-valor {
            color: #f8fafc;
            font-size: 1.05rem;
            font-weight: 700;
            overflow: hidden;
            text-overflow: ellipsis;
            white-space: nowrap;
        }
        .orcamento-resumo-alerta {
            background: #2a1820;
            border-color: #ef444488;
        }
        .orcamento-resumo-valor--negativo {
            color: #f87171;
        }
        .orcamento-card {
            background: #1e293b;
            border: 1px solid #334155;
            border-radius: 12px;
            box-sizing: border-box;
            display: flex;
            flex-direction: column;
            height: 100%;
            justify-content: space-between;
            min-height: 190px;
            padding: 14px 16px;
            width: 100%;
        }
        .orcamento-card-titulo {
            align-items: center;
            color: #f8fafc;
            display: flex;
            flex-wrap: wrap;
            gap: 8px;
            justify-content: space-between;
            font-size: 1rem;
            font-weight: 700;
            margin-bottom: 10px;
        }
        .orcamento-card-status {
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 650;
            line-height: 1.35;
            padding: 3px 10px;
            white-space: nowrap;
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
        .orcamento-card-percentual {
            color: #f8fafc;
            font-size: 1rem;
            font-weight: 750;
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
        </style>
        """,
        unsafe_allow_html=True,
    )
    st.markdown("#### 🎯 Meta total de despesa")
    percentual_global = gasto_total / meta_total * 100 if meta_total > 0 else None
    texto_percentual_global = (
        f"{percentual_global:.1f}%" if percentual_global is not None
        else "Sem meta definida"
    )
    resumo_colunas = st.columns(5)
    excedido = saldo_total < 0
    for coluna, rotulo, valor, classe_card, classe_valor, titulo in (
        (
            resumo_colunas[0], "Limites configurados", fmt_moeda(meta_total),
            "", "", "",
        ),
        (
            resumo_colunas[1], "Gasto realizado", fmt_moeda(gasto_total),
            "", "", "",
        ),
        (
            resumo_colunas[2], "Saldo da meta", texto_saldo,
            " orcamento-resumo-alerta" if excedido else "",
            " orcamento-resumo-valor--negativo" if excedido else "",
            texto_saldo,
        ),
        (
            resumo_colunas[3], "% global atingido", texto_percentual_global,
            "", "", "",
        ),
        (
            resumo_colunas[4], f"Ritmo/dia ({dias_mes}d)", texto_diario,
            "", " orcamento-resumo-valor--negativo" if excedido else "",
            f"Base: {dias_mes} dias do ciclo {mes_atual}",
        ),
    ):
        coluna.markdown(
            f'<div class="orcamento-resumo{classe_card}"'
            f' title="{html_escape(titulo)}">'
            f'<div class="orcamento-resumo-label">{html_escape(rotulo)}</div>'
            f'<div class="orcamento-resumo-valor{classe_valor}">'
            f'{html_escape(str(valor))}</div>'
            "</div>",
            unsafe_allow_html=True,
        )
    st.divider()

    filtro_status = st.segmented_control(
        "Status de consumo",
        options=["Todas", "Atenção / Estouradas", "Estouradas"],
        default="Todas",
        key="orc_filtro_status_consumo",
        width="stretch",
    )
    gastos_categoria = {
        cat: float(df_mes[df_mes["categoria"] == cat]["valor"].sum())
        for cat in dados["categorias"]
    }
    icones_categoria = {
        cat: obter_icone_categoria(dados, cat) for cat in dados["categorias"]
    }
    categorias_com_limite = []
    categorias_sem_limite = []
    for cat in dados["categorias"]:
        valor_atual = valores_orcamento[cat]
        if valor_atual <= 0:
            if filtro_status == "Todas":
                categorias_sem_limite.append(cat)
            continue

        gasto = gastos_categoria[cat]
        pct = gasto / valor_atual
        if filtro_status == "Atenção / Estouradas" and pct < 0.8:
            continue
        if filtro_status == "Estouradas" and pct <= 1.0:
            continue
        categorias_com_limite.append(cat)

    for inicio in range(0, len(categorias_com_limite), 3):
        linha_categorias = categorias_com_limite[inicio:inicio + 3]
        colunas_grade = st.columns(3)
        for coluna, cat in zip(colunas_grade, linha_categorias):
            valor_atual = valores_orcamento[cat]
            gasto = gastos_categoria[cat]
            pct = gasto / valor_atual
            restante = valor_atual - gasto
            cor_barra = (
                "#10b981" if pct <= 0.8
                else "#f59e0b" if pct <= 1.0
                else "#ef4444"
            )
            texto_status, cor_status = (
                ("🟢 Na meta", "#10b981") if pct <= 0.8
                else ("🟡 Atenção", "#f59e0b") if pct <= 1.0
                else ("🔴 Estourado", "#ef4444")
            )
            texto_restante = (
                f"Sobrou {fmt_moeda(restante)}"
                if restante >= 0
                else f"Excedeu {fmt_moeda(abs(restante))}"
            )
            largura_barra = min(max(pct * 100, 0.0), 100.0)
            icone = html_escape(
                str(icones_categoria.get(cat) or ICONE_CATEGORIA_FALLBACK)
            )
            categoria_html = html_escape(str(cat))
            with coluna:
                st.markdown(
                    f'<div class="orcamento-card">'
                    f'<div class="orcamento-card-titulo">'
                    f'<span>{icone} {categoria_html}</span>'
                    f'<span class="orcamento-card-status" style="color: {cor_status}; '
                    f'background-color: {cor_status}22; '
                    f'border: 1px solid {cor_status}66;">'
                    f'{html_escape(texto_status)}</span>'
                    "</div>"
                    f'<div class="orcamento-card-detalhes">'
                    f'<span>Gasto: <strong>{html_escape(fmt_moeda(gasto))}</strong></span>'
                    f'<span>Limite: <strong>{html_escape(fmt_moeda(valor_atual))}</strong></span>'
                    f'<span class="orcamento-card-percentual">'
                    f'{html_escape(f"{pct * 100:.1f}%")} atingido</span>'
                    f'<span>{html_escape(texto_restante)}</span>'
                    "</div>"
                    '<div class="orcamento-barra-fundo">'
                    f'<div class="orcamento-barra" style="width: {largura_barra:.2f}%; '
                    f'background-color: {cor_barra};"></div>'
                    "</div>"
                    "</div>",
                    unsafe_allow_html=True,
                )
                chave_widget = f"orc_{mes_atual}_{cat}"
                with st.popover("✏️ Ajustar limite"):
                    st.number_input(
                        f"Limite {cat}",
                        min_value=0.0,
                        step=10.0,
                        value=valor_atual,
                        format="%.2f",
                        key=chave_widget,
                        on_change=_salvar_meta_categoria,
                        args=(mes_atual, cat, chave_widget),
                    )

    if categorias_sem_limite:
        with st.expander("➕ Categorias sem limite definido", expanded=False):
            for cat in categorias_sem_limite:
                coluna_categoria, coluna_limite = st.columns([2, 3])
                icone = html_escape(
                    str(icones_categoria.get(cat) or ICONE_CATEGORIA_FALLBACK)
                )
                coluna_categoria.markdown(
                    f"{icone} **{html_escape(str(cat))}**"
                )
                chave_widget = f"orc_{mes_atual}_{cat}"
                coluna_limite.number_input(
                    f"Limite {cat}",
                    min_value=0.0,
                    step=10.0,
                    value=valores_orcamento[cat],
                    format="%.2f",
                    key=chave_widget,
                    on_change=_salvar_meta_categoria,
                    args=(mes_atual, cat, chave_widget),
                )

    with st.expander("📚 Histórico de metas mensais", expanded=False):
        historico = []
        for mes, valores in dados.get("metas", {}).items():
            if not isinstance(valores, dict):
                continue
            try:
                datetime.strptime(mes, "%Y-%m")
            except (TypeError, ValueError):
                continue
            if len(mes) != 7:
                continue
            for categoria, valor in valores.items():
                historico.append(
                    {"mes_ref": mes, "categoria": categoria, "valor": float(valor)}
                )
        historico.sort(
            key=lambda registro: (registro["mes_ref"], registro["categoria"]),
            reverse=True,
        )

        if not historico:
            st.info("Ainda não há registros explícitos no histórico de metas.")
        else:
            categorias_historico = sorted(
                {registro["categoria"] for registro in historico}
            )
            meses_historico = sorted(
                {registro["mes_ref"] for registro in historico}
            )
            anos_historico = sorted(
                {mes[:4] for mes in meses_historico}, reverse=True
            )
            filtro_colunas = st.columns(3)
            categoria_filtro = filtro_colunas[0].selectbox(
                "Categoria",
                options=["Todas", *categorias_historico],
                format_func=_formatar_categoria_historico,
                key="orc_historico_filtro_categoria",
            )
            periodo_filtro = filtro_colunas[1].selectbox(
                "Período",
                options=["Todos", "Ano", "Intervalo de meses"],
                key="orc_historico_filtro_periodo",
            )

            mes_inicio = mes_fim = None
            if periodo_filtro == "Ano":
                ano_filtro = filtro_colunas[2].selectbox(
                    "Ano",
                    options=anos_historico,
                    key="orc_historico_filtro_ano",
                )
            elif periodo_filtro == "Intervalo de meses":
                meses_c1, meses_c2 = st.columns(2)
                mes_inicio = meses_c1.selectbox(
                    "De",
                    options=meses_historico,
                    format_func=lambda mes: f"{mes[5:]}/{mes[:4]}",
                    key="orc_historico_mes_inicio",
                )
                mes_fim = meses_c2.selectbox(
                    "Até",
                    options=meses_historico,
                    index=len(meses_historico) - 1,
                    format_func=lambda mes: f"{mes[5:]}/{mes[:4]}",
                    key="orc_historico_mes_fim",
                )
            else:
                ano_filtro = None

            historico_filtrado = [
                registro
                for registro in historico
                if (
                    categoria_filtro == "Todas"
                    or registro["categoria"] == categoria_filtro
                )
                and (
                    periodo_filtro != "Ano"
                    or registro["mes_ref"].startswith(f"{ano_filtro}-")
                )
                and (
                    periodo_filtro != "Intervalo de meses"
                    or min(mes_inicio, mes_fim)
                    <= registro["mes_ref"]
                    <= max(mes_inicio, mes_fim)
                )
            ]
            historico_filtrado.sort(
                key=lambda registro: (
                    registro["mes_ref"], registro["categoria"]
                ),
                reverse=True,
            )

            if historico_filtrado:
                st.dataframe(
                    pd.DataFrame(
                        [
                            {
                                "Mês de vigência": (
                                    f"{registro['mes_ref'][5:]}/"
                                    f"{registro['mes_ref'][:4]}"
                                ),
                                "Categoria": _formatar_categoria_historico(
                                    registro["categoria"]
                                ),
                                "Valor": fmt_moeda(registro["valor"]),
                            }
                            for registro in historico_filtrado
                        ]
                    ),
                    hide_index=True,
                    use_container_width=True,
                )
                opcoes_exclusao = [
                    (registro["mes_ref"], registro["categoria"])
                    for registro in historico_filtrado
                ]
                registro_selecionado = st.selectbox(
                    "Registro para excluir",
                    options=opcoes_exclusao,
                    format_func=lambda registro: (
                        f"{registro[0][5:]}/{registro[0][:4]} — "
                        f"{_formatar_categoria_historico(registro[1])}"
                    ),
                    key="orc_historico_registro_exclusao",
                )
                if registro_selecionado not in opcoes_exclusao:
                    registro_selecionado = opcoes_exclusao[0]
                mes_exclusao, categoria_exclusao = registro_selecionado
                chave_confirmacao = (
                    "orc_historico_confirmar_"
                    f"{mes_exclusao}_{categoria_exclusao}"
                )
                confirmar_exclusao = st.checkbox(
                    "Confirmo a exclusão definitiva deste registro",
                    key=chave_confirmacao,
                )
                if st.button(
                    "🗑️ Excluir registro selecionado",
                    key=(
                        "orc_historico_excluir_"
                        f"{mes_exclusao}_{categoria_exclusao}"
                    ),
                    disabled=not confirmar_exclusao,
                ):
                    if _excluir_meta_historica(
                        mes_exclusao, categoria_exclusao
                    ):
                        st.rerun()
            else:
                st.info("Nenhum registro corresponde aos filtros selecionados.")

def render_projecao():
    dados = st.session_state.dados
    p1, p2, opcao_conjunta, _ = obter_opcoes_membros(dados)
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
    dados = st.session_state.dados
    _, _, _, opcoes_pessoas = obter_opcoes_membros(dados)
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
    dados = st.session_state.dados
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

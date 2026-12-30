import calendar
from datetime import date, datetime, timedelta
import uuid

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.config import CLASSIFICACOES
from src.finance_engine import (
    calcular_acerto, obter_opcoes_membros, salvar_preferencia_divisao,
)
from src.firebase_service import salvar_dados
from src.utils import (
    calcular_impacto_parcelas_mes,
    cabecalho_aba, fmt_moeda, get_renda, lancamentos_df,
    obter_meta_mes, salvar_meta_mensal, somar_meses,
)


def _moeda_grafico(valor):
    if not st.session_state.get("mostrar_valores", True):
        return "R$ •••"
    return fmt_moeda(valor)


def _estilo_grafico(fig, margem=None):
    fig.update_layout(
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=margem or dict(t=40, b=30, l=20, r=20),
    )
    if not st.session_state.get("mostrar_valores", True):
        fig.update_yaxes(showticklabels=False, title_text="")


def render_acerto():
    dados = st.session_state.dados
    p1, p2, opcao_conjunta, _ = obter_opcoes_membros(dados)
    CURRENT_WORKSPACE_ID = st.session_state["workspace_id"]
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
    modo_divisao_label = st.selectbox(
        "Proporção das despesas conjuntas",
        options=list(modos_divisao),
        key=chave_modo_divisao,
        on_change=salvar_preferencia_divisao,
        args=("modo_divisao_padrao", chave_modo_divisao),
    )
    if (
        not isinstance(modo_divisao_label, str)
        or modo_divisao_label not in modos_divisao
    ):
        modo_divisao_label = labels_modo.get(
            dados["modo_divisao_padrao"], "Padrão (50% / 50%)"
        )
    modo_divisao_selecionado = modos_divisao[modo_divisao_label]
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
            df.loc[df["mes_referencia"].ne(""), "mes_referencia"].tolist() +
            [mes_global]
        ), reverse=True)
        mes_acerto_especifico = st.selectbox("Escolha o mês", options=meses_ac,
                                             format_func=lambda m: f"{m[5:]}/{m[:4]}",
                                             key="mes_acerto")

    def filtrar_acerto(d):
        if periodo_acerto == "Próximo mês":
            return d[d["mes_referencia"].eq(mes_global)]
        if periodo_acerto == "Este mês":
            return d[d["mes_referencia"].eq(hoje.strftime("%Y-%m"))]
        if periodo_acerto == "Mês passado":
            primeiro = hoje.replace(day=1)
            ultimo_mes = primeiro - timedelta(days=1)
            return d[d["mes_referencia"].eq(ultimo_mes.strftime("%Y-%m"))]
        if periodo_acerto == "Mês específico" and mes_acerto_especifico:
            return d[d["mes_referencia"].eq(mes_acerto_especifico)]
        if periodo_acerto == "Últimos 3 meses":
            return d[d["mes_referencia"].ge(
                somar_meses(hoje, -3).strftime("%Y-%m")
            )]
        if periodo_acerto == "Este ano":
            return d[d["mes_referencia"].str.startswith(str(hoje.year))]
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
    saldo_p1_bruto = float(res["saldo"][p1])
    saldo_p2_bruto = float(res["saldo"][p2])
    chave_periodo_antecipacao = (
        f"{periodo_acerto}_{mes_acerto_especifico or mes_global}"
    )
    quem_antecipou_padrao = p2 if saldo_p1_bruto > 0.009 else p1
    antecipacoes_salvas = dados.get("antecipacoes_acerto", {})
    registro_antecipacao_salvo = (
        antecipacoes_salvas.get(chave_periodo_antecipacao)
        if isinstance(antecipacoes_salvas, dict)
        else None
    )
    quem_antecipou_salvo = (
        registro_antecipacao_salvo.get("quem", quem_antecipou_padrao)
        if isinstance(registro_antecipacao_salvo, dict)
        else quem_antecipou_padrao
    )
    if quem_antecipou_salvo not in (p1, p2):
        quem_antecipou_salvo = quem_antecipou_padrao
    valor_antecipado_salvo = (
        float(registro_antecipacao_salvo.get("valor", 0.0))
        if isinstance(registro_antecipacao_salvo, dict)
        else 0.0
    )
    col_quem_antecipou, col_valor_antecipado = st.columns(2)
    with col_quem_antecipou:
        quem_antecipou = st.selectbox(
            "Quem antecipou?",
            options=[p1, p2],
            index=[p1, p2].index(quem_antecipou_salvo),
            key=f"quem_antecipou_acerto_{chave_periodo_antecipacao}",
        )
    with col_valor_antecipado:
        valor_antecipado = st.number_input(
            "Valor já antecipado (R$)",
            min_value=0.0,
            value=valor_antecipado_salvo,
            step=10.0,
            format="%.2f",
            key=f"valor_antecipado_acerto_{chave_periodo_antecipacao}",
        )
    valor_antecipado = float(valor_antecipado)

    if (
        quem_antecipou != quem_antecipou_salvo
        or valor_antecipado != valor_antecipado_salvo
    ):
        havia_antecipacoes = isinstance(
            dados.get("antecipacoes_acerto"), dict
        )
        if not havia_antecipacoes:
            dados["antecipacoes_acerto"] = {}
        antecipacoes_acerto = dados.setdefault("antecipacoes_acerto", {})
        registro_anterior = antecipacoes_acerto.get(chave_periodo_antecipacao)
        antecipacoes_acerto[chave_periodo_antecipacao] = {
            "quem": quem_antecipou,
            "valor": valor_antecipado,
        }
        if not salvar_dados(dados):
            if registro_anterior is None:
                antecipacoes_acerto.pop(chave_periodo_antecipacao, None)
            else:
                antecipacoes_acerto[chave_periodo_antecipacao] = registro_anterior
            if not havia_antecipacoes:
                dados.pop("antecipacoes_acerto", None)

    saldo_p1 = saldo_p1_bruto
    saldo_p2 = saldo_p2_bruto

    if valor_antecipado > 0:
        if quem_antecipou == p1:
            saldo_p1 = saldo_p1_bruto + valor_antecipado
            saldo_p2 = saldo_p2_bruto - valor_antecipado
        else:
            saldo_p1 = saldo_p1_bruto - valor_antecipado
            saldo_p2 = saldo_p2_bruto + valor_antecipado

    if valor_antecipado > 0:
        st.caption(
            f"{quem_antecipou} antecipou {fmt_moeda(valor_antecipado)}; "
            "valor abatido do acerto."
        )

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
                observacao = obs
                if valor_antecipado > 0:
                    antecipacao_obs = (
                        f"Antecipação feita por {quem_antecipou}: "
                        f"{fmt_moeda(valor_antecipado)}"
                    )
                    observacao = (
                        f"{obs} | {antecipacao_obs}" if obs else antecipacao_obs
                    )
                acerto = {
                    "id": str(uuid.uuid4()),
                    "mes": mes_acerto_label,
                    "devedor": devedor,
                    "credor": credor,
                    "valor": float(valor_acerto),
                    "status": "Pendente",
                    "data_registro": datetime.now().strftime("%Y-%m-%d"),
                    "data_pagamento": None,
                    "observacao": observacao,
                }
                dados["acertos"].append(acerto)
                if salvar_dados(dados):
                    st.success("Acerto registrado no histórico!")
                    st.rerun()
                else:
                    dados["acertos"].remove(acerto)
                    st.error("O acerto não foi registrado na nuvem.")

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
    dados = st.session_state.dados
    p1, p2, _, _ = obter_opcoes_membros(dados)
    workspace_id = st.session_state["workspace_id"]
    mes_global = st.session_state.mes_referencia_global
    cabecalho_aba("✅", "Histórico de Acertos",
                  f"Acompanhe as transferências pendentes e já realizadas entre {p1} e {p2}.")

    st.divider()
    st.markdown("### 💰 Antecipações")
    col_quem, col_para = st.columns(2)
    with col_quem:
        quem_antecipou = st.selectbox(
            "Quem antecipou?",
            options=[p1, p2],
            key=f"nova_antecipacao_quem_{workspace_id}",
        )
    para_quem = p2 if quem_antecipou == p1 else p1
    with col_para:
        st.text_input(
            "Para quem",
            value=para_quem,
            disabled=True,
            key=f"nova_antecipacao_para_{workspace_id}_{quem_antecipou}",
        )

    col_mes, col_data, col_valor = st.columns(3)
    with col_mes:
        mes_antecipacao_data = st.date_input(
            "Mês da antecipação",
            value=datetime.strptime(f"{mes_global}-01", "%Y-%m-%d").date(),
            key=f"nova_antecipacao_mes_{workspace_id}",
        )
    with col_data:
        data_antecipacao = st.date_input(
            "Data",
            value=date.today(),
            key=f"nova_antecipacao_data_{workspace_id}",
        )
    with col_valor:
        valor_antecipacao = st.number_input(
            "Valor (R$)",
            min_value=0.0,
            value=0.0,
            step=10.0,
            format="%.2f",
            key=f"nova_antecipacao_valor_{workspace_id}",
        )
    observacao_antecipacao = st.text_input(
        "Observação (opcional)",
        key=f"nova_antecipacao_observacao_{workspace_id}",
    )
    registrar_antecipacao = st.button(
        "💾 Registrar antecipação",
        key=f"btn_nova_antecipacao_{workspace_id}",
    )

    if registrar_antecipacao:
        if valor_antecipacao <= 0:
            st.warning("Informe um valor maior que zero.")
        else:
            antecipacoes_existiam = "antecipacoes" in dados
            antecipacoes = dados.setdefault("antecipacoes", [])
            antecipacao = {
                "id": str(uuid.uuid4()),
                "mes": mes_antecipacao_data.strftime("%Y-%m"),
                "quem_antecipou": quem_antecipou,
                "para_quem": para_quem,
                "valor": float(valor_antecipacao),
                "data": data_antecipacao.strftime("%Y-%m-%d"),
                "observacao": observacao_antecipacao,
            }
            antecipacoes.append(antecipacao)
            if salvar_dados(dados):
                st.success("Antecipação registrada!")
                st.rerun()
            else:
                antecipacoes.pop()
                if not antecipacoes_existiam:
                    dados.pop("antecipacoes", None)
                st.error("A antecipação não foi registrada na nuvem.")

    antecipacoes = dados.setdefault("antecipacoes", [])
    if not antecipacoes:
        st.caption("Nenhuma antecipação registrada.")
    else:
        for antecipacao in sorted(
            antecipacoes, key=lambda item: item.get("data", ""), reverse=True
        ):
            cols = st.columns([1.0, 1.0, 1.0, 1.5, 0.8])
            cols[0].write(f"**{antecipacao['mes']}**")
            cols[1].write(
                f"{antecipacao['quem_antecipou']} → {antecipacao['para_quem']}"
            )
            cols[2].write(f"**{fmt_moeda(antecipacao['valor'])}**")
            cols[3].caption(
                f"{antecipacao['data']} | "
                f"{antecipacao.get('observacao', '') or '—'}"
            )
            if cols[4].button(
                "🗑️", key=f"del_antecipacao_{antecipacao['id']}"
            ):
                antecipacoes_anteriores = antecipacoes
                dados["antecipacoes"] = [
                    item for item in antecipacoes
                    if item["id"] != antecipacao["id"]
                ]
                if salvar_dados(dados):
                    st.rerun()
                else:
                    dados["antecipacoes"] = antecipacoes_anteriores
                    st.error("A antecipação não foi excluída da nuvem.")

    st.divider()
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
                status_anterior = a["status"]
                tinha_data_pagamento = "data_pagamento" in a
                pagamento_anterior = a.get("data_pagamento")
                a["status"] = "Transferido"
                a["data_pagamento"] = date.today().strftime("%Y-%m-%d")
                if salvar_dados(dados):
                    st.success("Marcado como transferido!")
                    st.rerun()
                else:
                    a["status"] = status_anterior
                    if tinha_data_pagamento:
                        a["data_pagamento"] = pagamento_anterior
                    else:
                        a.pop("data_pagamento", None)
                    st.error("O acerto não foi atualizado na nuvem.")
            if cols[6].button("🗑️", key=f"del_ac_{a['id']}"):
                acertos_anteriores = dados["acertos"]
                dados["acertos"] = [
                    x for x in acertos_anteriores if x["id"] != a["id"]
                ]
                if salvar_dados(dados):
                    st.rerun()
                else:
                    dados["acertos"] = acertos_anteriores
                    st.error("O acerto não foi excluído da nuvem.")

    st.divider()
    st.markdown("### 📜 Histórico de transferidos")
    if not pagos:
        st.caption("Nenhum acerto transferido ainda.")
    else:
        pagos_ordenados = sorted(
            pagos, key=lambda x: x.get("data_pagamento") or "", reverse=True
        )
        hist = pd.DataFrame([
            {"Mês": a["mes"], "De": a["devedor"], "Para": a["credor"],
             "Valor": fmt_moeda(a["valor"]),
             "Data pagamento": a.get("data_pagamento", "—")}
            for a in pagos_ordenados
        ])
        st.dataframe(hist, use_container_width=True, hide_index=True)
        acertos_por_id = {acerto["id"]: acerto for acerto in pagos_ordenados}
        acerto_id_selecionado = st.selectbox(
            "Selecionar transferência",
            options=list(acertos_por_id),
            format_func=lambda acerto_id: (
                f"{acertos_por_id[acerto_id]['mes']} · "
                f"{acertos_por_id[acerto_id]['devedor']} → "
                f"{acertos_por_id[acerto_id]['credor']} · "
                f"{fmt_moeda(acertos_por_id[acerto_id]['valor'])}"
            ),
            key=f"selecionar_acerto_transferido_{workspace_id}",
        )
        if acerto_id_selecionado is not None:
            acerto = acertos_por_id[acerto_id_selecionado]
            try:
                pagamento_atual = datetime.strptime(
                    acerto.get("data_pagamento") or "", "%Y-%m-%d"
                ).date()
            except (TypeError, ValueError):
                pagamento_atual = date.today()
            try:
                valor_atual = max(float(acerto.get("valor") or 0), 0.01)
            except (TypeError, ValueError):
                valor_atual = 0.01

            with st.expander("✏️ Editar transferência selecionada", expanded=False):
                with st.form(f"editar_acerto_{acerto['id']}"):
                    col_mes, col_devedor, col_credor = st.columns(3)
                    with col_mes:
                        mes_texto = st.text_input(
                            "Mês (YYYY-MM)",
                            value=acerto.get("mes", ""),
                            key=f"editar_acerto_mes_{acerto['id']}",
                        )
                    devedor_atual = acerto.get("devedor") or p1
                    credor_atual = acerto.get("credor") or p2
                    opcoes_devedores = list(dict.fromkeys(
                        [p1, p2, devedor_atual]
                    ))
                    opcoes_credores = list(dict.fromkeys(
                        [p1, p2, credor_atual]
                    ))
                    with col_devedor:
                        devedor_editado = st.selectbox(
                            "De",
                            options=opcoes_devedores,
                            index=opcoes_devedores.index(devedor_atual),
                            key=f"editar_acerto_devedor_{acerto['id']}",
                        )
                    with col_credor:
                        credor_editado = st.selectbox(
                            "Para",
                            options=opcoes_credores,
                            index=opcoes_credores.index(credor_atual),
                            key=f"editar_acerto_credor_{acerto['id']}",
                        )

                    col_valor, col_data, col_status = st.columns(3)
                    with col_valor:
                        valor_editado = st.number_input(
                            "Valor (R$)",
                            min_value=0.01,
                            value=valor_atual,
                            step=10.0,
                            format="%.2f",
                            key=f"editar_acerto_valor_{acerto['id']}",
                        )
                    with col_data:
                        pagamento_editado = st.date_input(
                            "Data de pagamento",
                            value=pagamento_atual,
                            key=f"editar_acerto_data_{acerto['id']}",
                        )
                    with col_status:
                        status_editado = st.selectbox(
                            "Status",
                            options=["Transferido", "Pendente"],
                            index=0,
                            key=f"editar_acerto_status_{acerto['id']}",
                        )
                    observacao_editada = st.text_input(
                        "Observação",
                        value=acerto.get("observacao", "") or "",
                        key=f"editar_acerto_observacao_{acerto['id']}",
                    )
                    salvar_edicao = st.form_submit_button("Salvar alterações")

                if salvar_edicao:
                    try:
                        mes_editado = datetime.strptime(
                            mes_texto.strip(), "%Y-%m"
                        ).strftime("%Y-%m")
                    except ValueError:
                        st.warning("Informe o mês no formato YYYY-MM.")
                    else:
                        if valor_editado <= 0:
                            st.warning("O valor precisa ser maior que zero.")
                        else:
                            acerto_anterior = acerto.copy()
                            acerto.update({
                                "mes": mes_editado,
                                "devedor": devedor_editado,
                                "credor": credor_editado,
                                "valor": float(valor_editado),
                                "data_pagamento": (
                                    pagamento_editado.strftime("%Y-%m-%d")
                                    if status_editado == "Transferido" else None
                                ),
                                "observacao": observacao_editada,
                                "status": status_editado,
                            })
                            if salvar_dados(dados):
                                st.success("Acerto atualizado!")
                                st.rerun()
                            else:
                                acerto.clear()
                                acerto.update(acerto_anterior)
                                st.error("O acerto não foi atualizado na nuvem.")

                if st.button(
                    "🗑️ Excluir acerto",
                    key=f"excluir_acerto_transferido_{acerto['id']}",
                ):
                    acertos_anteriores = dados["acertos"]
                    dados["acertos"] = [
                        item for item in acertos_anteriores
                        if item["id"] != acerto["id"]
                    ]
                    if salvar_dados(dados):
                        st.rerun()
                    else:
                        dados["acertos"] = acertos_anteriores
                        st.error("O acerto não foi excluído da nuvem.")


def render_relatorios():
    dados = st.session_state.dados
    p1, p2, _, opcoes_pessoas = obter_opcoes_membros(dados)
    mostrar_valores = st.session_state.get("mostrar_valores", True)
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
            df.loc[df["mes_referencia"].ne(""), "mes_referencia"].tolist() +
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
            return d[d["mes_referencia"].eq(mes_global)]
        if periodo == "Este mês":
            return d[d["mes_referencia"].eq(hoje.strftime("%Y-%m"))]
        if periodo == "Mês passado":
            primeiro = hoje.replace(day=1)
            ultimo_mes = primeiro - timedelta(days=1)
            return d[d["mes_referencia"].eq(ultimo_mes.strftime("%Y-%m"))]
        if periodo == "Mês específico" and mes_especifico:
            return d[d["mes_referencia"].eq(mes_especifico)]
        if periodo == "Intervalo personalizado" and data_ini and data_fim:
            ini_str = data_ini.strftime("%Y-%m")
            fim_str = data_fim.strftime("%Y-%m")
            return d[
                d["mes_referencia"].ge(ini_str)
                & d["mes_referencia"].le(fim_str)
            ]
        if periodo == "Últimos 3 meses":
            return d[d["mes_referencia"].ge(
                somar_meses(hoje, -3).strftime("%Y-%m")
            )]
        if periodo == "Últimos 6 meses":
            return d[d["mes_referencia"].ge(
                somar_meses(hoje, -6).strftime("%Y-%m")
            )]
        if periodo == "Este ano":
            return d[d["mes_referencia"].str.startswith(str(hoje.year))]
        return d

    df_f = filtrar(df)
    if pessoa_filtro != "Todas":
        df_f = df_f[df_f["pessoa"] == pessoa_filtro]
    if class_filtro != "Todas":
        df_f = df_f[(df_f["classificacao"] == class_filtro) | (df_f["tipo"] == "receita")]

    desp = df_f[df_f["tipo"] == "despesa"]["valor"].sum()
    rec = df_f[df_f["tipo"] == "receita"]["valor"].sum()

    # 💰 Renda: soma todos os meses de referência presentes no filtro
    meses_no_filtro = set(
        df_f.loc[df_f["mes_referencia"].ne(""), "mes_referencia"].unique()
    )
    if not meses_no_filtro:
        # fallback: usa o mês global quando o filtro está vazio
        meses_no_filtro = {st.session_state.mes_referencia_global}

    if periodo == "Próximo mês":
        ano, mes = map(int, mes_global.split("-"))
        dias = calendar.monthrange(ano, mes)[1]
    elif periodo == "Este mês":
        dias = calendar.monthrange(hoje.year, hoje.month)[1]
    elif periodo == "Mês passado":
        ultimo_mes = hoje.replace(day=1) - timedelta(days=1)
        dias = calendar.monthrange(ultimo_mes.year, ultimo_mes.month)[1]
    elif periodo == "Mês específico" and mes_especifico:
        ano, mes = map(int, mes_especifico.split("-"))
        dias = calendar.monthrange(ano, mes)[1]
    elif (
        periodo == "Intervalo personalizado"
        and data_ini
        and data_fim
        and data_ini <= data_fim
    ):
        dias = (data_fim - data_ini).days + 1
    elif meses_no_filtro:
        dias = sum(
            calendar.monthrange(int(m[:4]), int(m[5:]))[1]
            for m in meses_no_filtro
            if len(m) == 7
        ) or 1
    else:
        dias = (
            max((df_f["data"].max() - df_f["data"].min()).days + 1, 1)
            if not df_f.empty else 1
        )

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

    c1, c2, c3, c4 = st.columns(4)
    c1.metric("💸 Despesas", fmt_moeda(desp))
    c2.metric("💰 Renda", fmt_moeda(renda),
              help=f"{p1}: {fmt_moeda(renda_p1)} | {p2}: {fmt_moeda(renda_p2)}")
    c3.metric("📊 Saldo", fmt_moeda(renda_para_saldo - desp),
              help=f"Renda ({fmt_moeda(renda_para_saldo)}) − Despesas ({fmt_moeda(desp)})")
    c4.metric("📅 Média diária", fmt_moeda(desp / max(dias, 1)),
              help=f"{fmt_moeda(desp)} em {max(dias, 1)} dia(s) de referência")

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
            fig.update_traces(
                textposition="inside",
                textinfo="percent+label" if mostrar_valores else "percent",
                hovertemplate=(
                    "%{label}<br>%{customdata}<br>%{percent}<extra></extra>"
                    if mostrar_valores else
                    "%{label}<br>%{percent}<extra></extra>"
                ),
                customdata=agg_pessoa["valor"].map(_moeda_grafico),
            )
            _estilo_grafico(fig)
            st.plotly_chart(fig, use_container_width=True, key="rel_pie_pessoa")
        with col_p2:
            agg_cat_pessoa = df_desp_pessoa.groupby(["categoria", "pessoa"])["valor"].sum().reset_index()
            ordem_categorias = (
                agg_cat_pessoa.groupby("categoria")["valor"].sum()
                .sort_values(ascending=False).index.tolist()
            )
            fig = px.bar(agg_cat_pessoa, x="categoria", y="valor", color="pessoa",
                         barmode="stack",
                         labels={"categoria": "Categoria", "valor": "R$", "pessoa": "Pessoa"},
                         title="Gastos por categoria e pessoa")
            for trace in fig.data:
                valores = [float(v) for v in trace.y]
                trace.customdata = [_moeda_grafico(v) for v in valores]
                trace.hovertemplate = (
                    "%{x}<br>%{fullData.name}: %{customdata}<extra></extra>"
                    if mostrar_valores else
                    "%{x}<br>%{fullData.name}<extra></extra>"
                )
            fig.update_xaxes(categoryorder="array", categoryarray=ordem_categorias)
            _estilo_grafico(fig)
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
            fig.update_traces(
                textposition="inside",
                textinfo="percent+label" if mostrar_valores else "percent",
                customdata=agg_class["valor"].map(_moeda_grafico),
                hovertemplate=(
                    "%{label}<br>%{customdata}<br>%{percent}<extra></extra>"
                    if mostrar_valores else
                    "%{label}<br>%{percent}<extra></extra>"
                ),
            )
            _estilo_grafico(fig)
            st.plotly_chart(fig, use_container_width=True, key="rel_pie_class")
        with col_e2:
            df_cat_class = df_desp_class.groupby(["categoria", "classificacao"])["valor"].sum().reset_index()
            ordem_categorias = (
                df_cat_class.groupby("categoria")["valor"].sum()
                .sort_values(ascending=False).index.tolist()
            )
            fig = px.bar(df_cat_class, x="categoria", y="valor", color="classificacao",
                         barmode="stack", title="Categorias por classificação",
                         color_discrete_map={"Essencial": "#10b981", "Não Essencial": "#f59e0b"})
            fig.update_xaxes(categoryorder="array", categoryarray=ordem_categorias)
            for trace in fig.data:
                valores = [float(v) for v in trace.y]
                trace.customdata = [_moeda_grafico(v) for v in valores]
                trace.hovertemplate = (
                    "%{x}<br>%{customdata}<extra></extra>"
                    if mostrar_valores else
                    "%{x}<extra></extra>"
                )
            _estilo_grafico(fig)
            st.plotly_chart(fig, use_container_width=True, key="rel_bar_class")

    st.divider()
    st.subheader("📅 Evolução mensal por pessoa")
    df_desp2 = df_f[df_f["tipo"] == "despesa"].copy()
    if not df_desp2.empty:
        df_desp2["mes"] = df_desp2["mes_referencia"]
        agg_mes_pessoa = df_desp2.groupby(["mes", "pessoa"])["valor"].sum().reset_index()
        fig = px.bar(agg_mes_pessoa, x="mes", y="valor", color="pessoa",
                     barmode="group",
                     labels={"mes": "Mês", "valor": "R$", "pessoa": "Pessoa"},
                     title="Despesas mensais por pessoa")
        for trace in fig.data:
            valores = [float(v) for v in trace.y]
            trace.customdata = [_moeda_grafico(v) for v in valores]
            trace.hovertemplate = (
                "%{x}<br>%{customdata}<extra></extra>"
                if mostrar_valores else
                "%{x}<extra></extra>"
            )
        fig.update_layout(barmode="group")
        fig.update_xaxes(categoryorder="array", categoryarray=sorted(agg_mes_pessoa["mes"].unique()))
        _estilo_grafico(fig)
        st.plotly_chart(fig, use_container_width=True, key="rel_bar_evol_pessoa")

    st.divider()
    col1, col2 = st.columns(2)
    with col1:
        st.subheader("Gastos por categoria")
        df_desp = df_f[df_f["tipo"] == "despesa"]
        if not df_desp.empty:
            agg = df_desp.groupby("categoria")["valor"].sum().reset_index()
            agg = agg.sort_values("valor", ascending=False)
            fig = px.pie(agg, values="valor", names="categoria", hole=0.4,
                         title="Distribuição das despesas")
            fig.update_traces(
                textposition="inside",
                textinfo="percent+label" if mostrar_valores else "percent",
                customdata=agg["valor"].map(_moeda_grafico),
                hovertemplate=(
                    "%{label}<br>%{customdata}<br>%{percent}<extra></extra>"
                    if mostrar_valores else
                    "%{label}<br>%{percent}<extra></extra>"
                ),
            )
            _estilo_grafico(fig)
            st.plotly_chart(fig, use_container_width=True, key="rel_pie_cat")
    with col2:
        st.subheader("Renda vs Despesas por mês")

        # Despesas por mês
        df_f2 = df_f.copy()
        df_f2["mes"] = df_f2["mes_referencia"]
        agrup_desp = (df_f2[df_f2["tipo"] == "despesa"]
                      .groupby("mes")["valor"].sum()
                      .reset_index()
                      .rename(columns={"valor": "Despesas"}))

        # Renda por mês (das rendas cadastradas)
        meses_graf = sorted(df_f2["mes"].dropna().unique())
        if not meses_graf:
            meses_graf = [mes_global]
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
            for trace in fig.data:
                valores = [float(v) for v in trace.y]
                trace.customdata = [_moeda_grafico(v) for v in valores]
                trace.hovertemplate = (
                    "%{x}<br>%{customdata}<extra>%{fullData.name}</extra>"
                    if mostrar_valores else
                    "%{x}<extra>%{fullData.name}</extra>"
                )
            fig.update_layout(legend_title_text="")
            fig.update_xaxes(categoryorder="array", categoryarray=sorted(agrup["mes"].unique()))
            _estilo_grafico(fig)
            st.plotly_chart(fig, use_container_width=True, key="rel_bar_renda_desp")

    st.divider()
    st.subheader("Evolução de gastos vs meta mensal (Últimos 12 meses + Próximo mês)")
    mes_meta_ativa = st.session_state.mes_referencia_global
    chave_meta_mensal = f"rel_meta_mensal_{mes_meta_ativa}"
    if mostrar_valores:
        st.number_input(
            f"Meta mensal de {mes_meta_ativa[5:]}/{mes_meta_ativa[:4]} (R$)",
            min_value=0.0,
            step=100.0,
            format="%.2f",
            value=obter_meta_mes(dados, mes_meta_ativa, "despesa_total"),
            key=chave_meta_mensal,
            on_change=salvar_meta_mensal,
            args=(mes_meta_ativa, chave_meta_mensal),
            help="Defina o limite mensal para comparar com os gastos de cada mês.",
        )
    else:
        st.caption(
            "A meta mensal está oculta. Ative “Mostrar valores” para visualizá-la "
            "ou editá-la."
        )

    # 1. Gera 13 meses: de 11 meses atrás (-11) até o próximo mês (+1)
    # Ex: de Dez/2025 até Dez/2026 (se hoje for Nov/2026)
    meses_janela = [
        somar_meses(hoje, i).strftime("%Y-%m") for i in range(-11, 2)
    ]

    # 2. Filtra as despesas contidas nessa janela de 13 meses
    df_g = df[
        (df["tipo"] == "despesa") & 
        (df["mes_referencia"].isin(meses_janela))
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
        df_g["mes"] = df_g["mes_referencia"]
        agg_mes = df_g.groupby("mes")["valor"].sum().reset_index()
        agg_mes = (
            agg_mes.set_index("mes")
            .reindex(meses_janela, fill_value=0.0)
            .rename_axis("mes")
            .reset_index()
        )

    agg_mes["meta_mensal"] = [
        obter_meta_mes(dados, mes, "despesa_total")
        for mes in agg_mes["mes"]
    ]

    # 4. Renderiza o gráfico destacando o próximo mês
    mes_proximo_str = somar_meses(hoje, 1).strftime("%Y-%m")

    fig = go.Figure()
    realizados = agg_mes["mes"] != mes_proximo_str
    fig.add_trace(go.Bar(
        x=agg_mes.loc[realizados, "mes"],
        y=agg_mes.loc[realizados, "valor"],
        name="Gasto realizado",
        marker_color="#f87171",
        text=(
            agg_mes.loc[realizados, "valor"].map(_moeda_grafico)
            if mostrar_valores else None
        ),
        textposition="outside",
        customdata=[
            _moeda_grafico(float(v))
            for v in agg_mes.loc[realizados, "valor"]
        ],
        hovertemplate=(
            "%{x}<br>%{customdata}<extra>Gasto realizado</extra>"
            if mostrar_valores else
            "%{x}<extra>Gasto realizado</extra>"
        ),
    ))
    projetado = agg_mes["mes"] == mes_proximo_str
    fig.add_trace(go.Bar(
        x=agg_mes.loc[projetado, "mes"],
        y=agg_mes.loc[projetado, "valor"],
        name="Mês projetado",
        marker_color="#a78bfa",
        marker_line=dict(color="#7c3aed", width=2),
        text=(
            agg_mes.loc[projetado, "valor"].map(_moeda_grafico)
            if mostrar_valores else None
        ),
        textposition="outside",
        customdata=[
            _moeda_grafico(float(v))
            for v in agg_mes.loc[projetado, "valor"]
        ],
        hovertemplate=(
            "%{x}<br>%{customdata}<extra>Mês projetado</extra>"
            if mostrar_valores else
            "%{x}<extra>Mês projetado</extra>"
        ),
    ))
    fig.add_trace(go.Scatter(
        x=agg_mes["mes"],
        y=agg_mes["meta_mensal"],
        name="Meta mensal",
        mode="lines+markers",
        line=dict(color="#10b981", width=3, dash="dot"),
        marker=dict(color="#10b981", size=7),
        customdata=agg_mes["meta_mensal"].map(_moeda_grafico),
        hovertemplate=(
            "%{x}<br>%{customdata}<extra>Meta mensal</extra>"
            if mostrar_valores else
            "%{x}<extra>Meta mensal</extra>"
        ),
    ))
    fig.update_layout(
        xaxis_title="Mês (Últimos 12m + Projetado)",
        yaxis_title="R$",
        hovermode="x unified",
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        margin=dict(t=40, b=30, l=20, r=20),
        legend=dict(orientation="h", yanchor="bottom", y=1.02, xanchor="right", x=1),
    )
    if not mostrar_valores:
        fig.update_yaxes(showticklabels=False, title_text="")
    st.plotly_chart(fig, use_container_width=True, key="rel_bar_acumulado")

    st.divider()
    periodos_balanco = [
        "Últimos 12m + Próximo mês",
        "Próximos 6 meses",
        "Próximos 12 meses",
        "Últimos 6 meses",
        "Personalizado",
    ]
    periodo_balanco = st.selectbox(
        "Período do gráfico de balanço",
        periodos_balanco,
        key="rel_balanco_parcelas_periodo",
        help=(
            "Os períodos são relativos ao mês de hoje. Os próximos meses "
            "começam no mês seguinte."
        ),
    )

    if periodo_balanco == "Personalizado":
        meses_personalizados = set()
        for mes in df["mes_referencia"].dropna().astype(str):
            if len(mes) != 7:
                continue
            try:
                datetime.strptime(mes, "%Y-%m")
            except ValueError:
                continue
            meses_personalizados.add(mes)
        meses_personalizados.update(
            somar_meses(hoje, i).strftime("%Y-%m")
            for i in range(-11, 13)
        )
        meses_personalizados = sorted(meses_personalizados)
        mes_inicio_padrao = somar_meses(hoje, -11).strftime("%Y-%m")
        mes_fim_padrao = somar_meses(hoje, 1).strftime("%Y-%m")

        col_mes_inicio, col_mes_fim = st.columns(2)
        with col_mes_inicio:
            mes_inicio = st.selectbox(
                "Mês inicial",
                meses_personalizados,
                index=meses_personalizados.index(mes_inicio_padrao),
                format_func=lambda mes: f"{mes[5:]}/{mes[:4]}",
                key="rel_balanco_parcelas_mes_inicio",
            )
        with col_mes_fim:
            mes_fim = st.selectbox(
                "Mês final",
                meses_personalizados,
                index=meses_personalizados.index(mes_fim_padrao),
                format_func=lambda mes: f"{mes[5:]}/{mes[:4]}",
                key="rel_balanco_parcelas_mes_fim",
            )

        if mes_inicio > mes_fim:
            st.warning("O mês inicial deve ser anterior ou igual ao mês final.")
            return

        data_inicio = datetime.strptime(mes_inicio, "%Y-%m").date()
        quantidade_meses = (
            (int(mes_fim[:4]) - data_inicio.year) * 12
            + int(mes_fim[5:]) - data_inicio.month
        )
        meses_parcelas = [
            somar_meses(data_inicio, i).strftime("%Y-%m")
            for i in range(quantidade_meses + 1)
        ]
        titulo_periodo = (
            f"Personalizado ({mes_inicio[5:]}/{mes_inicio[:4]} – "
            f"{mes_fim[5:]}/{mes_fim[:4]})"
        )
    else:
        offsets_periodo = {
            "Últimos 12m + Próximo mês": range(-11, 2),
            "Próximos 6 meses": range(1, 7),
            "Próximos 12 meses": range(1, 13),
            "Últimos 6 meses": range(-5, 1),
        }
        meses_parcelas = [
            somar_meses(hoje, i).strftime("%Y-%m")
            for i in offsets_periodo[periodo_balanco]
        ]
        titulo_periodo = periodo_balanco

    data_inicio_periodo = datetime.strptime(meses_parcelas[0], "%Y-%m").date()
    meses_consulta_parcelas = [
        somar_meses(data_inicio_periodo, i).strftime("%Y-%m")
        for i in range(-1, len(meses_parcelas))
    ]
    df_parcelas_historico = df
    if pessoa_filtro != "Todas":
        df_parcelas_historico = df_parcelas_historico[
            df_parcelas_historico["pessoa"] == pessoa_filtro
        ]
    df_parcelas_historico = df_parcelas_historico[
        df_parcelas_historico["mes_referencia"].isin(meses_consulta_parcelas)
    ]

    impactos_parcelas = [
        calcular_impacto_parcelas_mes(df_parcelas_historico, mes)
        for mes in meses_parcelas
    ]
    saldos_parcelas = [
        impacto["balanco_liquido"] for impacto in impactos_parcelas
    ]

    st.subheader(
        "Balanço líquido no fluxo de caixa das parcelas de cartão "
        f"({titulo_periodo})"
    )
    st.caption(
        "Cada mês considera parcelas encerradas no mês anterior como liberadas "
        "e novas parcelas iniciadas no mês como novos compromissos. "
        "Saldo positivo indica folga; saldo negativo, aumento líquido. "
        "O filtro de Pessoa selecionado é aplicado; período e classificação "
        "não alteram este histórico."
    )

    mes_atual_str = hoje.strftime("%Y-%m")
    fig = go.Figure()
    fig.add_trace(go.Bar(
        x=meses_parcelas,
        y=saldos_parcelas,
        name="Balanço líquido",
        marker_color=[
            "#10b981" if saldo >= 0 else "#f87171"
            for saldo in saldos_parcelas
        ],
        marker_line=dict(
            color=[
                "#7c3aed" if mes > mes_atual_str else "rgba(0,0,0,0)"
                for mes in meses_parcelas
            ],
            width=[3 if mes > mes_atual_str else 0 for mes in meses_parcelas],
        ),
        text=(
            [_moeda_grafico(saldo) for saldo in saldos_parcelas]
            if mostrar_valores else None
        ),
        textposition="outside",
        cliponaxis=False,
        customdata=[
            [
                _moeda_grafico(impacto["liberado_no_mes"]),
                _moeda_grafico(impacto["novas_no_mes"]),
                _moeda_grafico(impacto["balanco_liquido"]),
            ]
            for impacto in impactos_parcelas
        ],
        hovertemplate=(
            "%{x}"
            "<br>Parcelas liberadas (encerradas no mês anterior): "
            "%{customdata[0]}"
            "<br>Novas parcelas (iniciadas no mês): %{customdata[1]}"
            "<br>Balanço líquido do mês: %{customdata[2]}"
            "<extra></extra>"
            if mostrar_valores else
            "%{x}<extra>Balanço líquido</extra>"
        ),
    ))
    fig.add_hline(y=0, line_color="#94a3b8", line_width=1)
    fig.update_xaxes(
        categoryorder="array",
        categoryarray=meses_parcelas,
        title=f"Mês de referência ({titulo_periodo})",
    )
    fig.update_yaxes(title="Balanço líquido (R$)")
    if not mostrar_valores:
        fig.update_yaxes(showticklabels=False, title_text="")
    _estilo_grafico(fig, margem=dict(t=55, b=75, l=35, r=20))
    st.plotly_chart(
        fig, use_container_width=True, key="rel_bar_balanco_parcelas"
    )

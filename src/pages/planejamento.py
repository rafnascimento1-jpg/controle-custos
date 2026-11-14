from datetime import date
from html import escape as html_escape
import uuid

import pandas as pd
import plotly.express as px
import streamlit as st

from src.finance_engine import obter_opcoes_membros
from src.firebase_service import salvar_dados
from src.utils import cabecalho_aba, fmt_moeda, lancamentos_df, mes_ref_de, somar_meses


def render_orcamentos():
    dados = st.session_state.dados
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

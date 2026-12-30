from copy import deepcopy
import uuid
from datetime import date, datetime
from html import escape as html_escape

import pandas as pd
import streamlit as st

from src.config import CLASSIFICACOES, FORMAS_PAGAMENTO
from src.finance_engine import obter_opcoes_membros
from src.firebase_service import salvar_dados
from src.utils import (
    badge, cabecalho_aba, calcular_parcelas, eh_ultima_parcela, fmt_moeda, get_renda,
    lancamentos_df, mes_ref_de, somar_meses,
)


def _mes_preset_para_data(mes):
    if not isinstance(mes, str):
        return None
    try:
        return datetime.strptime(mes, "%Y-%m").date().replace(day=1)
    except ValueError:
        return None


def _lancamento_recorrente(lancamento):
    return pd.notna(lancamento.get("recorrencia_id"))


def _persistir_operacao_renda(dados, operacao, mensagem, apos_salvar=None):
    snapshot = deepcopy(dados.get("rendas", {}))
    operacao()
    if not salvar_dados(dados):
        rendas = dados.setdefault("rendas", {})
        rendas.clear()
        rendas.update(snapshot)
        return False

    st.success(mensagem)
    if apos_salvar:
        apos_salvar()
    st.rerun()


def _aplicar_preset_novo(
    preset, categorias, opcoes_pessoas, opcoes_pagadores, mes_global, force=False
):
    tipo = preset.get("tipo")
    if tipo not in ("Despesa", "Receita"):
        tipo = "Despesa"
    forma = preset.get("forma_pagamento")
    if forma not in FORMAS_PAGAMENTO:
        forma = FORMAS_PAGAMENTO[0]
    categoria = preset.get("categoria")
    if categoria not in categorias:
        categoria = categorias[0]
    pessoa = preset.get("pessoa")
    if pessoa not in opcoes_pessoas:
        pessoa = opcoes_pessoas[0]
    pagador = preset.get("pagador")
    if pagador not in opcoes_pagadores:
        pagador = pessoa if pessoa in opcoes_pagadores else opcoes_pagadores[0]
    classificacao = preset.get("classificacao")
    if classificacao not in CLASSIFICACOES:
        classificacao = CLASSIFICACOES[0]

    valores = {
        "novo_tipo": (tipo, ("Despesa", "Receita")),
        "novo_forma": (forma, FORMAS_PAGAMENTO),
        "novo_categoria": (categoria, categorias),
        "novo_pessoa": (pessoa, opcoes_pessoas),
        "novo_pagador": (pagador, opcoes_pagadores),
        "novo_classificacao": (classificacao, CLASSIFICACOES),
    }
    for key, (value, opcoes) in valores.items():
        if force or key not in st.session_state or st.session_state[key] not in opcoes:
            st.session_state[key] = value

    tipo_efetivo = st.session_state["novo_tipo"]
    forma_efetiva = st.session_state["novo_forma"]
    modo_mes = preset.get("mes_referencia_modo", "padrao")
    if modo_mes in ("mes_global", "mes_especifico"):
        mes = (
            mes_global if modo_mes == "mes_global"
            else preset.get("mes_referencia_especifico")
        )
        mes_data = _mes_preset_para_data(mes)
        if mes_data is not None:
            for key in ("novo_mes_primeira", "novo_mes_ref_input", "novo_mes_ref_avista"):
                if force or key not in st.session_state:
                    st.session_state[key] = mes_data
            if tipo_efetivo == "Despesa" and forma_efetiva != "Crédito":
                if force or "novo_lancar_futuro" not in st.session_state:
                    st.session_state["novo_lancar_futuro"] = True
    elif force:
        st.session_state["novo_lancar_futuro"] = False
        for key in ("novo_mes_primeira", "novo_mes_ref_input", "novo_mes_ref_avista"):
            st.session_state.pop(key, None)


def render_novo():
    dados = st.session_state.dados
    p1, p2, opcao_conjunta, opcoes_pessoas = obter_opcoes_membros(dados)
    opcoes_pagadores = [p1, p2]
    categorias = dados.get("categorias", []) or ["Outros"]
    cabecalho_aba("➕", "Novo Lançamento",
                  "Registre despesas e receitas. Compras no crédito podem ser parceladas.")
    st.caption(
        "Para assinaturas e cobranças mensais, use a página "
        "**Assinaturas & Recorrências**."
    )

    preset = dados.get("preset_lancamento", {})
    preset_ativo = isinstance(preset, dict) and preset.get("ativo") is True
    if "novo_preset_ignorado" not in st.session_state:
        st.session_state["novo_preset_ignorado"] = False

    if preset_ativo:
        if (
            not st.session_state["novo_preset_ignorado"]
            and not st.session_state.get("novo_preset_inicializado", False)
        ):
            _aplicar_preset_novo(
                preset, categorias, opcoes_pessoas, opcoes_pagadores,
                st.session_state.get("mes_referencia_global", ""),
            )
            st.session_state["novo_preset_inicializado"] = True

        col_preset_aplicar, col_preset_ignorar = st.columns(2)
        if col_preset_aplicar.button("🎛️ Aplicar preset", key="btn_aplicar_preset_novo"):
            _aplicar_preset_novo(
                preset, categorias, opcoes_pessoas, opcoes_pagadores,
                st.session_state.get("mes_referencia_global", ""), force=True,
            )
            st.session_state["novo_preset_ignorado"] = False
            st.session_state["novo_preset_inicializado"] = True
        if not st.session_state["novo_preset_ignorado"]:
            if col_preset_ignorar.button(
                "Ignorar preset neste lançamento", key="btn_ignorar_preset_novo"
            ):
                st.session_state.update({
                    "novo_tipo": "Despesa",
                    "novo_forma": FORMAS_PAGAMENTO[0],
                    "novo_categoria": categorias[0],
                    "novo_pessoa": opcoes_pessoas[0],
                    "novo_pagador": opcoes_pagadores[0],
                    "novo_classificacao": CLASSIFICACOES[0],
                    "novo_lancar_futuro": False,
                    "novo_preset_ignorado": True,
                })
                for key in (
                    "novo_mes_primeira", "novo_mes_ref_input", "novo_mes_ref_avista"
                ):
                    st.session_state.pop(key, None)
        else:
            col_preset_ignorar.caption("Preset ignorado neste formulário.")

    for key, opcoes, fallback in (
        ("novo_tipo", ["Despesa", "Receita"], "Despesa"),
        ("novo_forma", FORMAS_PAGAMENTO, FORMAS_PAGAMENTO[0]),
        ("novo_categoria", categorias, categorias[0]),
        ("novo_pessoa", opcoes_pessoas, opcoes_pessoas[0]),
        ("novo_pagador", opcoes_pagadores, opcoes_pagadores[0]),
        ("novo_classificacao", CLASSIFICACOES, CLASSIFICACOES[0]),
    ):
        if key in st.session_state and st.session_state[key] not in opcoes:
            st.session_state[key] = fallback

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
        categoria = st.selectbox("Categoria", categorias,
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
    if preset_ativo and not st.session_state["novo_preset_ignorado"]:
        modo_mes_preset = preset.get("mes_referencia_modo", "padrao")
        if modo_mes_preset == "mes_global":
            mes_referencia_escolhido = st.session_state.get("mes_referencia_global")
        elif modo_mes_preset == "mes_especifico":
            mes_referencia_escolhido = preset.get("mes_referencia_especifico")
        if mes_referencia_escolhido and tipo == "Receita":
            mes_referencia_escolhido = (
                mes_referencia_escolhido
                if _mes_preset_para_data(mes_referencia_escolhido)
                else None
            )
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
                dados_novos = deepcopy(dados)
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
                    dados_novos["lancamentos"].append(novo_lancamento)
                if salvar_dados(dados_novos):
                    st.session_state.dados = dados_novos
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
                dados_novos = deepcopy(dados)
                dados_novos["lancamentos"].append(novo_lancamento)
                if salvar_dados(dados_novos):
                    st.session_state.dados = dados_novos
                    st.session_state.pop("lancamento_duplicado_pendente", None)
                    st.session_state["mensagem_sucesso_salvar"] = (
                        f"✅ {tipo} de {fmt_moeda(valor_input)} salva!"
                    )
                    st.rerun()


def render_lista():
    dados = st.session_state.dados
    p1, p2, opcao_conjunta, opcoes_pessoas = obter_opcoes_membros(dados)
    opcoes_pagadores = [p1, p2]
    cabecalho_aba("📋", "Lançamentos",
                  "Filtre, edite e exclua lançamentos. Compras parceladas ficam agrupadas.")
    
    def render_destaque_ultima_parcela(row):
        desc_html = html_escape(str(row.get("descricao") or "Parcela"))
        parc_texto = f"{int(row['parcela_atual'])}/{int(row['total_parcelas'])}"
        valor_html = html_escape(fmt_moeda(row["valor"]))
        st.markdown(
            '<div style="background:rgba(34,197,94,0.10);'
            'border:1px solid rgba(34,197,94,0.30);'
            'border-left:4px solid #22c55e;border-radius:9px;'
            'padding:6px 12px;margin:4px 0 6px;color:#bbf7d0;">'
            f'🏁 <strong>Última parcela ({parc_texto})</strong> — {desc_html} '
            f'<span style="color:#4ade80;font-weight:600;">({valor_html} libera no próximo ciclo)</span></div>',
            unsafe_allow_html=True,
        )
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

    def pagador_efetivo(row):
        for campo in ("pagador", "pessoa"):
            valor = row.get(campo)
            if pd.notna(valor) and str(valor).strip():
                return str(valor).strip()
        return "Não informado"

    pagadores_efetivos = df.apply(pagador_efetivo, axis=1)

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
        pagador_sel = st.selectbox(
            "Quem pagou",
            ["Todos"] + opcoes_pagadores + ["Não informado"],
            key="lista_pagador_sel",
        )
    with col4:
        pessoa_sel = st.selectbox("Pessoa", ["Todas"] + opcoes_pessoas + ["Não informado"],
                                key="lista_pessoa_sel")
    with col5:
        class_sel = st.selectbox("Classificação", ["Todas"] + CLASSIFICACOES,
                                key="lista_class_sel")
    with col6:
        forma_sel = st.selectbox("Forma de pagamento", ["Todas"] + FORMAS_PAGAMENTO,
                                key="lista_forma_sel")

    ordem_data = st.selectbox(
        "Ordenar por data",
        [
            "Data (mais recente → mais antigo)",
            "Data (mais antigo → mais recente)",
        ],
        key="lista_ordem_data",
    )
    ascendente = ordem_data == "Data (mais antigo → mais recente)"

    descricao_busca = st.text_input("🔍 Buscar na descrição",
                                    placeholder="Ex: mercado, notebook, uber...",
                                    key="filtro_descricao")

    df_f = df.copy()
    if mes_sel != "Todos":
        df_f = df_f[df_f.apply(lambda r: mes_ref_de(r) == mes_sel, axis=1)]
    if cat_sel != "Todas":
        df_f = df_f[df_f["categoria"] == cat_sel]
    if pagador_sel != "Todos":
        df_f = df_f[pagadores_efetivos.loc[df_f.index] == pagador_sel]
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
        "data", ascending=ascendente, kind="stable"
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
        recorrente = _lancamento_recorrente(row)
        if recorrente:
            badges.insert(0, badge("🔁 Recorrente", "azul"))
        cols[7].markdown(" ".join(badges), unsafe_allow_html=True)
        if cols[8].button(
            "✏️",
            key=f"ed_{row['id']}",
            width="stretch",
            disabled=recorrente,
            help="Gerencie a cobrança na página Assinaturas & Recorrências."
            if recorrente else None,
        ):
            st.session_state["edit_id"] = row["id"]
            st.rerun()
        if cols[9].button(
            "🗑️",
            key=f"dl_{row['id']}",
            width="stretch",
            disabled=recorrente,
            help="Gerencie a cobrança na página Assinaturas & Recorrências."
            if recorrente else None,
        ):
            dados["lancamentos"] = [l for l in dados["lancamentos"] if l["id"] != row["id"]]
            if salvar_dados(dados):
                st.success("Removido!")
                st.rerun()

    if not df_parcelas.empty:
        st.divider()
        st.caption("💳 Compras parceladas")
        grupos = sorted(
            df_parcelas.groupby("grupo_parcela"),
            key=lambda item: item[1]["data"].min(),
            reverse=not ascendente,
        )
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
                    ultima_parc = eh_ultima_parcela(p)
                    if antecipado:
                        render_destaque_antecipacao(pessoa_antecipacao(p))
                    if ultima_parc:
                        render_destaque_ultima_parcela(p)
                    cp = st.columns([1.0, 0.9, 0.9, 1.0, 1.2, 0.9, 0.9, 0.8, 0.6, 0.6])
                    parc_fmt = f"{int(p['parcela_atual'])}/{int(p['total_parcelas'])}"
                    valor_fmt = fmt_moeda(p["valor"])
                    if ultima_parc:
                        cp[0].markdown(
                            f'<span style="color:#4ade80;font-weight:700;">└ {parc_fmt} · 🏁</span>',
                            unsafe_allow_html=True,
                        )
                        cp[1].markdown(
                            f'<span style="color:#86efac;">📅 {html_escape(str(p["mes_referencia"]))}</span>',
                            unsafe_allow_html=True,
                        )
                        cp[2].markdown(
                            f'<span style="color:#4ade80;font-weight:700;">{html_escape(valor_fmt)}</span>',
                            unsafe_allow_html=True,
                        )
                    else:
                        cp[0].write(f"└ {parc_fmt}")
                        cp[1].write(f"📅 {p['mes_referencia']}")
                        cp[2].write(valor_fmt)
                    cp[3].write(p["categoria"])
                    cp[4].write("")
                    cp[5].write(f"👤 {p['pessoa']}")
                    cp[6].write(f"💳 {p.get('pagador', p['pessoa'])}")
                    cor_badge = "verde" if p["classificacao"] == "Essencial" else "amarelo"
                    badges = [badge(p["classificacao"][:10], cor_badge)]
                    if ultima_parc:
                        badges.insert(0, badge("🏁 Última", "verde"))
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
        lancamento_em_edicao = next(
            (
                lancamento for lancamento in dados["lancamentos"]
                if lancamento["id"] == st.session_state["edit_id"]
            ),
            None,
        )
        if lancamento_em_edicao and lancamento_em_edicao.get("recorrencia_id"):
            st.info(
                "Esta cobrança é gerenciada na página "
                "**Assinaturas & Recorrências**."
            )
            st.session_state.pop("edit_id", None)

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
    dados = st.session_state.dados
    p1, p2, _, _ = obter_opcoes_membros(dados)
    cabecalho_aba("💼", "Renda Mensal",
                  "Cadastre a renda de cada pessoa por mês. Usada para calcular economia líquida.")

    mes_global = st.session_state.mes_referencia_global
    rendas = dados.setdefault("rendas", {})

    mes_limpar_campos = st.session_state.pop(
        "renda_mes_campos_para_limpar", None
    )
    if isinstance(mes_limpar_campos, str):
        st.session_state.pop(f"renda_p1_{mes_limpar_campos}", None)
        st.session_state.pop(f"renda_p2_{mes_limpar_campos}", None)
        st.session_state.pop(
            f"confirmar_exclusao_renda_{mes_limpar_campos}", None
        )
        st.session_state.pop("renda_contexto_widget_ativo", None)

    meses_renda = sorted(
        set(rendas) | {date.today().strftime("%Y-%m"), mes_global},
        reverse=True,
    )
    mes_pendente = st.session_state.pop("renda_mes_pendente", None)
    if isinstance(mes_pendente, str) and mes_pendente in meses_renda:
        st.session_state["mes_renda"] = mes_pendente
    if (
        "mes_renda" in st.session_state
        and st.session_state["mes_renda"] not in meses_renda
    ):
        st.session_state["mes_renda"] = (
            mes_global if mes_global in meses_renda else meses_renda[0]
        )
    ignorar_selecao_tabela = st.session_state.pop(
        "renda_ignorar_selecao_tabela", False
    )

    col1, col2 = st.columns([2, 1])
    with col1:
        argumentos_mes = {
            "options": meses_renda,
            "format_func": lambda m: f"{m[5:]}/{m[:4]}",
            "key": "mes_renda",
        }
        if "mes_renda" not in st.session_state:
            argumentos_mes["index"] = (
                meses_renda.index(mes_global)
                if mes_global in meses_renda else 0
            )
        mes_renda = st.selectbox(
            "Mês de referência", **argumentos_mes
        )
    with col2:
        novo_mes = st.text_input("Adicionar novo mês (YYYY-MM)", placeholder="2026-11",
                                 key="novo_mes_renda")

    if novo_mes:
        try:
            data_novo_mes = datetime.strptime(novo_mes, "%Y-%m")
            if data_novo_mes.strftime("%Y-%m") != novo_mes:
                raise ValueError
        except ValueError:
            st.warning("Use um mês válido no formato YYYY-MM.")
        else:
            if novo_mes not in rendas:
                def adicionar_mes():
                    rendas[novo_mes] = {p1: 0.0, p2: 0.0}

                _persistir_operacao_renda(
                    dados,
                    adicionar_mes,
                    f"Mês {novo_mes} adicionado.",
                    apos_salvar=lambda: st.session_state.update(
                        {
                            "renda_mes_pendente": novo_mes,
                            "renda_ignorar_selecao_tabela": True,
                        }
                    ),
                )

    st.divider()

    renda_mes = rendas.get(mes_renda, {})
    contexto_widget = (mes_renda, p1, p2)
    if st.session_state.get("renda_contexto_widget_ativo") != contexto_widget:
        st.session_state[f"renda_p1_{mes_renda}"] = float(
            renda_mes.get(p1, 0.0)
        )
        st.session_state[f"renda_p2_{mes_renda}"] = float(
            renda_mes.get(p2, 0.0)
        )
        st.session_state["renda_contexto_widget_ativo"] = contexto_widget

    st.caption(
        "Edite os valores e salve por cima do registro do mês. Informe 0 para "
        "zerar a renda de uma pessoa."
    )

    col_p1, col_p2 = st.columns(2)
    with col_p1:
        val_p1 = st.number_input(
            f"Renda {p1} em {mes_renda} (R$)",
            min_value=0.0,
            step=50.0,
            format="%.2f",
            key=f"renda_p1_{mes_renda}",
        )
    with col_p2:
        val_p2 = st.number_input(
            f"Renda {p2} em {mes_renda} (R$)",
            min_value=0.0,
            step=50.0,
            format="%.2f",
            key=f"renda_p2_{mes_renda}",
        )

    if st.button("💾 Salvar renda", type="primary", key="btn_salvar_renda"):
        def salvar_renda():
            rendas[mes_renda] = {p1: val_p1, p2: val_p2}

        _persistir_operacao_renda(
            dados,
            salvar_renda,
            f"Renda de {mes_renda} salva.",
        )

    st.divider()
    st.write("**Histórico de rendas cadastradas:**")
    if rendas:
        rendas_df = pd.DataFrame(
            [
                {
                    "Mês": k,
                    p1: fmt_moeda(v.get(p1, 0)),
                    p2: fmt_moeda(v.get(p2, 0)),
                    "Total": fmt_moeda(v.get(p1, 0) + v.get(p2, 0)),
                }
                for k, v in sorted(rendas.items(), reverse=True)
            ]
        )
        selecao = st.dataframe(
            rendas_df,
            use_container_width=True,
            hide_index=True,
            on_select="rerun",
            selection_mode="single-row",
            key="rendas_historico_tabela",
        )
        linhas_selecionadas = selecao.selection.rows
        if linhas_selecionadas:
            mes_selecionado = rendas_df.iloc[linhas_selecionadas[0]]["Mês"]
            mes_selecionado_anterior = st.session_state.get(
                "renda_tabela_mes_aplicado"
            )
            st.session_state["renda_tabela_mes_aplicado"] = mes_selecionado
            if (
                not ignorar_selecao_tabela
                and mes_selecionado != mes_selecionado_anterior
                and mes_selecionado != mes_renda
            ):
                st.session_state["renda_mes_pendente"] = mes_selecionado
                st.rerun()
        elif ignorar_selecao_tabela:
            st.session_state["renda_tabela_mes_aplicado"] = None

        with st.form(f"form_excluir_renda_{mes_renda}"):
            confirmar_exclusao = st.checkbox(
                f"Confirmo excluir as rendas de {mes_renda}",
                key=f"confirmar_exclusao_renda_{mes_renda}",
            )
            excluir_mes = st.form_submit_button(
                "🗑️ Excluir rendas deste mês",
                disabled=mes_renda not in rendas,
            )

        if excluir_mes:
            if not confirmar_exclusao:
                st.warning("Marque a confirmação antes de excluir.")
            else:
                def excluir_renda():
                    rendas.pop(mes_renda, None)

                meses_apos_exclusao = sorted(
                    set(rendas) | {date.today().strftime("%Y-%m"), mes_global},
                    reverse=True,
                )
                mes_fallback = (
                    mes_global
                    if mes_global in meses_apos_exclusao
                    else meses_apos_exclusao[0]
                )

                def preparar_tela_apos_exclusao():
                    st.session_state["renda_mes_campos_para_limpar"] = mes_renda
                    st.session_state["renda_mes_pendente"] = mes_fallback
                    st.session_state[
                        "renda_ignorar_selecao_tabela"
                    ] = True

                _persistir_operacao_renda(
                    dados,
                    excluir_renda,
                    f"Rendas de {mes_renda} excluídas.",
                    apos_salvar=preparar_tela_apos_exclusao,
                )
    else:
        st.info("Nenhum registro de renda salvo ainda.")

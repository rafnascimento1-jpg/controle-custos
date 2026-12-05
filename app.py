import streamlit as st

st.set_page_config(page_title="Controle de Custos", page_icon="💰", layout="wide")

from copy import deepcopy
from datetime import date, datetime, timedelta
from html import escape as html_escape

from src.config import aplicar_estilos
from src.finance_engine import obter_opcoes_membros
from src.firebase_service import (
    autenticar_usuario, carregar_dados, db, obter_workspace_usuario, salvar_dados,
    solicitar_redefinicao_senha,
)
from src.pages.analise import render_acerto, render_acertos_pendentes, render_relatorios
from src.pages.backup import render_backup
from src.pages.configuracao import (
    render_categorias, render_importar, render_preset_lancamento,
)
from src.pages.faturas_cartao import render_faturas_cartao
from src.pages.operacao import render_lista, render_novo, render_renda
from src.pages.planejamento import (
    render_contratos, render_dividas, render_financiamentos, render_orcamentos,
    render_projecao,
)
from src.pages.recorrencias import render_recorrencias
from src.recurrence_service import sincronizar_recorrencias
from src.utils import fmt_moeda, get_renda, lancamentos_df, mes_ref_de, somar_meses

aplicar_estilos()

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

if "dados" not in st.session_state:
    try:
        st.session_state.dados = carregar_dados()
    except Exception as erro:
        st.error(f"Erro ao carregar dados do Firestore: {erro}")
        st.stop()

dados = st.session_state.dados
CURRENT_WORKSPACE_ID = st.session_state["workspace_id"]

if "mes_referencia_global" not in st.session_state:
    st.session_state.mes_referencia_global = somar_meses(date.today(), 1).strftime("%Y-%m")

def resumo_topo():
    dados = st.session_state.dados
    contratos_para_renegociar = [
        contrato.get("empresa", "Empresa não informada")
        for contrato in dados.get("contratos", [])
        if date.fromisoformat(contrato["vencimento"])
        - timedelta(
            days=int(contrato.get("antecedencia_dias", 30))
        )
        <= date.today()
    ]
    if contratos_para_renegociar:
        st.warning(
            "📑 Renegociação necessária: "
            + ", ".join(contratos_para_renegociar)
        )

    p1, p2, _, _ = obter_opcoes_membros(dados)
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

mes_ativo_label = (
    f"{st.session_state.mes_referencia_global[5:]}/"
    f"{st.session_state.mes_referencia_global[:4]}"
)
st.markdown(
    f"""
    <div class="app-heading">
        <div class="app-brand">
            <div class="main-title"><span class="brand-icon">💰</span> Controle de Custos</div>
        </div>
        <span class="active-month-badge">📅 Mês ativo · {html_escape(mes_ativo_label)}</span>
    </div>
    """,
    unsafe_allow_html=True,
)

with st.sidebar:
    st.subheader("📅 Mês de referência")

    # Lista de meses disponíveis (baseado nos dados + corrente + próximo)
    meses_disponiveis = sorted(set(
        [date.today().strftime("%Y-%m"),
         somar_meses(date.today(), 1).strftime("%Y-%m"),
         somar_meses(date.today(), -1).strftime("%Y-%m")] +
        list(dados["rendas"].keys()) +
        list(dados.get("metas", {}).keys()) +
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
            mes_manual = datetime.strptime(novo_mes_sidebar, "%Y-%m")
            if mes_manual.strftime("%Y-%m") != novo_mes_sidebar:
                raise ValueError
            st.session_state.mes_referencia_global = novo_mes_sidebar
        except ValueError:
            st.caption("⚠️ Formato inválido. Use YYYY-MM.")

    st.toggle("👁️ Mostrar valores", value=True, key="mostrar_valores")
    st.caption(
        "👁️ Valores visíveis"
        if st.session_state.get("mostrar_valores", True)
        else "🙈 Valores ocultos"
    )
    st.divider()

    with st.expander("👤 Conta e Workspace"):
        st.caption(f"👤 {st.session_state['user']['email']}")
        if st.button("🚪 Sair", key="btn_sair"):
            st.session_state.clear()
            st.rerun()

        st.markdown("**🔗 Compartilhar Banco de Dados**")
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

        st.divider()
        if st.button("🔄 Recarregar dados do Firebase", key="btn_reconectar"):
            usuario_atual = st.session_state["user"]
            workspace_atual = st.session_state["workspace_id"]
            st.session_state.clear()
            st.session_state["user"] = usuario_atual
            st.session_state["workspace_id"] = workspace_atual
            st.rerun()
        st.caption("Sincroniza automaticamente ao salvar/editar")

if dados.get("recorrencias"):
    lancamentos_antes_da_sincronizacao = deepcopy(dados["lancamentos"])
    try:
        recorrencias_sincronizadas = sincronizar_recorrencias(
            dados, st.session_state.mes_referencia_global
        )
    except ValueError as erro:
        dados["lancamentos"] = lancamentos_antes_da_sincronizacao
        st.error(f"Não foi possível atualizar as cobranças recorrentes: {erro}")
    else:
        if recorrencias_sincronizadas and not salvar_dados(dados):
            dados["lancamentos"] = lancamentos_antes_da_sincronizacao

paginas_por_secao = {
    "Operação": {
        "➕ Novo Lançamento": render_novo,
        "📋 Lançamentos": render_lista,
        "💳 Faturas de Cartão": render_faturas_cartao,
        "🔁 Assinaturas & Recorrências": render_recorrencias,
        "💼 Renda Mensal": render_renda,
    },
    "Planejamento": {
        "🎯 Orçamentos": render_orcamentos,
        "📈 Projeção": render_projecao,
        "🏦 Financiamentos": render_financiamentos,
        "🤝 Empréstimos Concedidos": render_dividas,
        "📑 Contratos": render_contratos,
    },
    "Análise": {
        "⚖️ Acerto de Contas": render_acerto,
        "📜 Histórico de Acertos": render_acertos_pendentes,
        "📊 Relatórios": render_relatorios,
    },
    "Configuração": {
        "🏷️ Categorias": render_categorias,
        "🎛️ Preset de Lançamentos": render_preset_lancamento,
        "⚙️ Importar Excel": render_importar,
        "💾 Backup Mensal": render_backup,
    },
}

secoes_disponiveis = list(paginas_por_secao)
if not secoes_disponiveis:
    st.error("Nenhuma seção de navegação está disponível.")
    st.stop()

secao_padrao = (
    "Operação" if "Operação" in paginas_por_secao else secoes_disponiveis[0]
)
ultima_secao_valida = st.session_state.get(
    "ultima_secao_valida", secao_padrao
)
if (
    not isinstance(ultima_secao_valida, str)
    or ultima_secao_valida not in paginas_por_secao
):
    ultima_secao_valida = secao_padrao

if (
    "nav_secao" in st.session_state
    and (
        not isinstance(st.session_state["nav_secao"], str)
        or st.session_state["nav_secao"] not in paginas_por_secao
    )
):
    st.session_state["nav_secao"] = ultima_secao_valida

secao_widget = st.segmented_control(
    "Seção",
    options=secoes_disponiveis,
    default=ultima_secao_valida,
    key="nav_secao",
    label_visibility="collapsed",
    width="stretch",
)
if isinstance(secao_widget, str) and secao_widget in paginas_por_secao:
    secao_ativa = secao_widget
    st.session_state["ultima_secao_valida"] = secao_ativa
else:
    secao_ativa = ultima_secao_valida

paginas_disponiveis = list(paginas_por_secao.get(secao_ativa, {}))
if not paginas_disponiveis:
    st.error(f"Nenhuma página disponível na seção {secao_ativa}.")
    st.stop()

chave_pagina = f"nav_pagina_{secao_ativa}"
chave_ultima_pagina = f"ultima_pagina_valida_{secao_ativa}"
ultima_pagina_valida = st.session_state.get(
    chave_ultima_pagina, paginas_disponiveis[0]
)
if (
    not isinstance(ultima_pagina_valida, str)
    or ultima_pagina_valida not in paginas_disponiveis
):
    ultima_pagina_valida = paginas_disponiveis[0]
if (
    chave_pagina in st.session_state
    and (
        not isinstance(st.session_state[chave_pagina], str)
        or st.session_state[chave_pagina] not in paginas_disponiveis
    )
):
    st.session_state[chave_pagina] = ultima_pagina_valida

pagina_ativa = st.selectbox(
    "Página",
    options=paginas_disponiveis,
    index=paginas_disponiveis.index(ultima_pagina_valida),
    key=chave_pagina,
    label_visibility="collapsed",
)
if isinstance(pagina_ativa, str) and pagina_ativa in paginas_disponiveis:
    st.session_state[chave_ultima_pagina] = pagina_ativa
else:
    pagina_ativa = ultima_pagina_valida

st.divider()
resumo_topo()
st.markdown(
    f"""
    <div class="page-breadcrumb">
        <span>{html_escape(secao_ativa)}</span>
        <span class="breadcrumb-separator">›</span>
        <strong>{html_escape(pagina_ativa)}</strong>
    </div>
    """,
    unsafe_allow_html=True,
)
render_pagina = paginas_por_secao.get(secao_ativa, {}).get(pagina_ativa)
if callable(render_pagina):
    render_pagina()
else:
    st.error("A página selecionada não está disponível. Selecione outra opção.")

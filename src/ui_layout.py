from copy import deepcopy
from datetime import date, datetime

import streamlit as st

from src.backup_service import gerar_json_backup_completo
from src.finance_engine import obter_opcoes_membros
from src.firebase_service import (
    autenticar_usuario,
    avisos_dados_legados,
    conectar_workspace_usuario,
    restaurar_workspace_usuario,
    salvar_dados,
    solicitar_redefinicao_senha,
)
from src.utils import (
    classificar_contrato,
    fmt_moeda,
    get_renda,
    lancamentos_df,
    somar_meses,
)


def render_tela_autenticacao():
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
            usuario = autenticar_usuario(
                email_entrar, senha_entrar, "signInWithPassword"
            )
            if usuario:
                st.session_state["user"] = usuario
                st.rerun()

    with aba_cadastro:
        with st.form("form_cadastro"):
            email_cadastro = st.text_input("E-mail", key="email_cadastro")
            senha_cadastro = st.text_input("Senha", type="password", key="senha_cadastro")
            enviar_cadastro = st.form_submit_button(
                "Criar Conta", type="primary"
            )
        if enviar_cadastro:
            usuario = autenticar_usuario(
                email_cadastro, senha_cadastro, "signUp"
            )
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


def render_sidebar(dados):
    with st.sidebar:
        st.subheader("📅 Mês de referência")

        meses_disponiveis = sorted(set(
            [
                date.today().strftime("%Y-%m"),
                somar_meses(date.today(), 1).strftime("%Y-%m"),
                somar_meses(date.today(), -1).strftime("%Y-%m"),
            ]
            + list(dados["rendas"].keys())
            + list(dados.get("metas", {}).keys())
            + [
                lancamento.get("mes_referencia", "")
                for lancamento in dados["lancamentos"]
                if lancamento.get("mes_referencia")
            ]
        ), reverse=True)
        meses_disponiveis = [mes for mes in meses_disponiveis if mes]

        mes_atual_global = st.session_state.mes_referencia_global
        if mes_atual_global not in meses_disponiveis:
            meses_disponiveis.insert(0, mes_atual_global)

        mes_escolhido = st.selectbox(
            "Selecione",
            options=meses_disponiveis,
            index=meses_disponiveis.index(mes_atual_global),
            format_func=lambda mes: f"{mes[5:]}/{mes[:4]}",
            key="sidebar_mes_sel",
            label_visibility="collapsed",
        )
        st.session_state.mes_referencia_global = mes_escolhido

        with st.form("form_mes_manual_sidebar"):
            novo_mes_sidebar = st.text_input(
                "Ou digite (YYYY-MM)",
                placeholder="Ex: 2026-12",
                key="sidebar_mes_input",
                label_visibility="collapsed",
            )
            aplicar_mes_sidebar = st.form_submit_button("Aplicar")
        if aplicar_mes_sidebar:
            try:
                mes_manual = datetime.strptime(novo_mes_sidebar, "%Y-%m")
                if mes_manual.strftime("%Y-%m") != novo_mes_sidebar:
                    raise ValueError
                if st.session_state.mes_referencia_global != novo_mes_sidebar:
                    st.session_state.mes_referencia_global = novo_mes_sidebar
                    st.rerun()
            except ValueError:
                st.error(
                    "Mês inválido. Informe uma data válida no formato YYYY-MM."
                )

        st.toggle("👁️ Mostrar valores", value=True, key="mostrar_valores")
        st.caption(
            "👁️ Valores visíveis"
            if st.session_state.get("mostrar_valores", True)
            else "🙈 Valores ocultos"
        )
        st.divider()

        with st.expander("👤 Conta e Workspace"):
            usuario = st.session_state["user"]
            user_uid = usuario["uid"]
            workspace_id = st.session_state["workspace_id"]
            workspace_proprio_id = f"ws_{user_uid[:8]}"
            st.caption(f"👤 {usuario['email']}")
            if workspace_id == workspace_proprio_id:
                st.success("🏠 Você está no Workspace próprio.")
            else:
                st.info("🔗 Você está em um Workspace compartilhado.")

            if st.button("🚪 Sair", key="btn_sair"):
                st.session_state.clear()
                st.rerun()

            st.markdown("**🔗 Compartilhar Banco de Dados**")
            st.write("Compartilhe este código com quem deve usar o mesmo banco:")
            revelar_codigo = st.toggle(
                "Revelar código do workspace",
                value=False,
                key="revelar_codigo_workspace",
            )
            if (
                revelar_codigo
                and st.session_state.get("mostrar_valores", True)
            ):
                st.code(workspace_id)
            else:
                st.caption("Código do workspace: ••••••••")
                if revelar_codigo:
                    st.caption(
                        "Ative “Mostrar valores” para revelar o código."
                    )

            if st.session_state.pop("workspace_proprio_restaurado", False):
                st.success("Workspace próprio restaurado com sucesso.")

            if workspace_id != workspace_proprio_id:
                if st.button(
                    "🔄 Restaurar Meu Workspace Próprio",
                    key="btn_restaurar_workspace",
                ):
                    try:
                        novo_workspace_id = restaurar_workspace_usuario(user_uid)
                    except Exception as erro:
                        st.error(f"Erro ao restaurar seu workspace: {erro}")
                    else:
                        st.session_state["workspace_id"] = novo_workspace_id
                        st.session_state.pop("dados", None)
                        st.session_state["workspace_proprio_restaurado"] = True
                        st.rerun()

            codigo_workspace = st.text_input(
                "Código do workspace de outra pessoa",
                key="codigo_workspace_conectar",
            )
            if st.button("Conectar ao Workspace", key="btn_conectar_workspace"):
                try:
                    novo_workspace_id = conectar_workspace_usuario(
                        user_uid, codigo_workspace
                    )
                except ValueError as erro:
                    st.error(str(erro))
                except Exception as erro:
                    st.error(f"Erro ao conectar ao workspace: {erro}")
                else:
                    st.session_state["workspace_id"] = novo_workspace_id
                    st.session_state.pop("dados", None)
                    st.rerun()

            st.divider()
            if st.button(
                "🔄 Recarregar dados do Firebase", key="btn_reconectar"
            ):
                usuario_atual = st.session_state["user"]
                workspace_atual = st.session_state["workspace_id"]
                st.session_state.clear()
                st.session_state["user"] = usuario_atual
                st.session_state["workspace_id"] = workspace_atual
                st.rerun()
            st.caption("Sincroniza automaticamente ao salvar/editar")


def render_salvamento_pendente(workspace_id):
    pendente = st.session_state.get("_workspace_pending")
    if (
        not isinstance(pendente, dict)
        or pendente.get("workspace_id") != workspace_id
    ):
        return False

    conflito = pendente.get("conflict", False)
    with st.container(border=True):
        if conflito:
            st.error(
                "Conflito de revisão: há alterações locais não sincronizadas "
                "e o workspace remoto avançou."
            )
            st.caption(
                "Exporte ou revise os dados antes de sobrescrever explicitamente "
                "a versão remota."
            )
        else:
            st.warning(
                "Há alterações locais pendentes de sincronização. "
                "Elas continuam disponíveis nesta sessão."
            )

        col_retry, col_force = st.columns(2)
        if col_retry.button(
            "Tentar salvar novamente",
            key="retry_workspace_save",
            width="stretch",
        ):
            if salvar_dados(pendente["data"]):
                st.session_state.dados = deepcopy(pendente["data"])
                st.session_state.pop("_workspace_pending", None)
                st.rerun()
        if conflito and col_force.button(
            "Sobrescrever versão remota",
            key="overwrite_workspace_revision",
            type="secondary",
            width="stretch",
        ):
            if salvar_dados(
                pendente["data"], sobrescrever_conflito=True
            ):
                st.session_state.dados = deepcopy(pendente["data"])
                st.session_state.pop("_workspace_pending", None)
                st.session_state.pop("_workspace_conflict", None)
                st.rerun()

        try:
            backup_pendente = gerar_json_backup_completo(pendente["data"])
        except (TypeError, ValueError, KeyError) as erro:
            st.error(f"Não foi possível exportar os dados pendentes: {erro}")
        else:
            st.download_button(
                "Baixar backup local das alterações",
                data=backup_pendente,
                file_name="Backup_Alteracoes_Pendentes.json",
                mime="application/json",
                key="download_pending_workspace_backup",
                width="stretch",
            )
    return True


def render_resumo_topo():
    dados = st.session_state.dados
    contratos = dados.get("contratos", [])
    contratos_vencidos = []
    contratos_para_renegociar = []
    if isinstance(contratos, list):
        for contrato in contratos:
            classificacao = classificar_contrato(contrato)
            nome = (
                contrato.get("empresa", "Empresa não informada")
                if isinstance(contrato, dict)
                else "Contrato sem identificação"
            )
            if classificacao == "vencido":
                contratos_vencidos.append(nome)
            elif classificacao in {"renegociar_agora", "proximo"}:
                contratos_para_renegociar.append(nome)

    if contratos_vencidos:
        st.error("🔴 Contratos já vencidos: " + ", ".join(contratos_vencidos))
    if contratos_para_renegociar:
        st.warning(
            "📑 Renegociar agora ou em até 15 dias: "
            + ", ".join(contratos_para_renegociar)
        )
    for aviso in avisos_dados_legados(dados):
        st.warning(f"⚠️ {aviso}")

    p1, p2, _, _ = obter_opcoes_membros(dados)
    if dados["lancamentos"] or dados.get("rendas"):
        df_topo = lancamentos_df(dados)
        mes_ref = st.session_state.get(
            "mes_referencia_global",
            somar_meses(date.today(), 1).strftime("%Y-%m"),
        )
        if df_topo.empty:
            desp_mes = 0.0
        else:
            df_mes = df_topo[df_topo["mes_referencia"].eq(mes_ref)]
            desp_mes = df_mes[df_mes["tipo"] == "despesa"]["valor"].sum()

        renda_p1 = get_renda(dados, mes_ref, p1)
        renda_p2 = get_renda(dados, mes_ref, p2)
        renda_mes = renda_p1 + renda_p2

        pendentes = [a for a in dados["acertos"] if a["status"] == "Pendente"]
        total_pend = sum(a["valor"] for a in pendentes)

        c1, c2, c3 = st.columns(3)
        c1.metric("💸 Despesas do mês", fmt_moeda(desp_mes))
        c2.metric(
            "💰 Renda do mês",
            fmt_moeda(renda_mes),
            help=f"{p1}: {fmt_moeda(renda_p1)} | {p2}: {fmt_moeda(renda_p2)}",
        )
        c3.metric(
            "⏳ Acertos pendentes",
            f"{len(pendentes)}"
            if len(pendentes) == 0
            else f"{len(pendentes)} ({fmt_moeda(total_pend)})",
        )
        st.divider()
    else:
        st.info("👋 Bem-vindo! Comece cadastrando um lançamento na aba **➕ Novo**.")
        st.divider()

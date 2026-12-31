import streamlit as st

st.set_page_config(page_title="Controle de Custos", page_icon="💰", layout="wide")

from copy import deepcopy
from datetime import date
import hashlib
import json
import logging
from html import escape as html_escape

from src.config import aplicar_estilos
from src.firebase_service import (
    carregar_dados,
    obter_diagnostico_workspace,
    obter_workspace_usuario,
    salvar_dados,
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
from src.ui_layout import (
    render_resumo_topo,
    render_sidebar,
    render_salvamento_pendente,
    render_tela_autenticacao,
)
from src.utils import somar_meses

aplicar_estilos()

if "user" not in st.session_state:
    render_tela_autenticacao()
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
        st.session_state.dados = carregar_dados(
            st.session_state["user"]["uid"]
        )
    except PermissionError as erro:
        st.error(f"Sem acesso ao workspace: {erro}")
        st.stop()
    except Exception as erro:
        st.error(f"Erro ao carregar dados do Firestore: {erro}")
        st.stop()

dados = st.session_state.dados
CURRENT_WORKSPACE_ID = st.session_state["workspace_id"]


def _ha_salvamento_pendente():
    pendente = st.session_state.get("_workspace_pending")
    return (
        isinstance(pendente, dict)
        and pendente.get("workspace_id") == CURRENT_WORKSPACE_ID
    )


if "mes_referencia_global" not in st.session_state:
    st.session_state.mes_referencia_global = somar_meses(date.today(), 1).strftime("%Y-%m")

def _assinatura_sincronizacao_recorrencias(workspace_id, mes_alvo, dados):
    conteudo = json.dumps(
        {
            "recorrencias": dados.get("recorrencias", []),
            "lancamentos": dados.get("lancamentos", []),
        },
        ensure_ascii=False,
        sort_keys=True,
        default=str,
    )
    return (
        workspace_id,
        mes_alvo,
        hashlib.sha256(conteudo.encode("utf-8")).hexdigest(),
    )




render_sidebar(dados)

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
banner_sync_renderizado = render_salvamento_pendente(CURRENT_WORKSPACE_ID)

if dados.get("recorrencias") and not _ha_salvamento_pendente():
    mes_alvo_recorrencias = st.session_state.mes_referencia_global
    assinatura_recorrencias = _assinatura_sincronizacao_recorrencias(
        CURRENT_WORKSPACE_ID, mes_alvo_recorrencias, dados
    )
    chave_assinatura_recorrencias = "_assinatura_sincronizacao_recorrencias"
    if (
        st.session_state.get(chave_assinatura_recorrencias)
        != assinatura_recorrencias
    ):
        lancamentos_antes_da_sincronizacao = deepcopy(dados["lancamentos"])
        try:
            recorrencias_sincronizadas = sincronizar_recorrencias(
                dados, mes_alvo_recorrencias
            )
        except ValueError as erro:
            dados["lancamentos"] = lancamentos_antes_da_sincronizacao
            st.session_state[chave_assinatura_recorrencias] = assinatura_recorrencias
            logging.warning(
                "Sincronização de recorrências inválida no workspace %s: %s",
                CURRENT_WORKSPACE_ID,
                erro,
            )
            st.error(f"Não foi possível atualizar as cobranças recorrentes: {erro}")
        else:
            if recorrencias_sincronizadas:
                ids_anteriores = {
                    item.get("id") for item in lancamentos_antes_da_sincronizacao
                }
                ids_atuais = {
                    item.get("id") for item in dados["lancamentos"]
                }
                if salvar_dados(dados):
                    st.session_state[chave_assinatura_recorrencias] = (
                        _assinatura_sincronizacao_recorrencias(
                            CURRENT_WORKSPACE_ID, mes_alvo_recorrencias, dados
                        )
                    )
                    logging.info(
                        "Recorrências sincronizadas no workspace %s para %s "
                        "(%d incluídos, %d removidos).",
                        CURRENT_WORKSPACE_ID,
                        mes_alvo_recorrencias,
                        len(ids_atuais - ids_anteriores),
                        len(ids_anteriores - ids_atuais),
                    )
                else:
                    dados["lancamentos"] = lancamentos_antes_da_sincronizacao
                    st.session_state[chave_assinatura_recorrencias] = (
                        assinatura_recorrencias
                    )
                    logging.warning(
                        "Falha ao salvar recorrências no workspace %s; "
                        "lançamentos restaurados.",
                        CURRENT_WORKSPACE_ID,
                    )
            else:
                st.session_state[chave_assinatura_recorrencias] = assinatura_recorrencias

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
        "💾 Backup": render_backup,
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
render_resumo_topo()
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
if not _ha_salvamento_pendente():
    if callable(render_pagina):
        render_pagina()
    else:
        st.error("A página selecionada não está disponível. Selecione outra opção.")

if not banner_sync_renderizado and _ha_salvamento_pendente():
    st.rerun()

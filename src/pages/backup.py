from datetime import datetime, timezone
from zoneinfo import ZoneInfo

import streamlit as st
from google.api_core.exceptions import GoogleAPIError

from src.backup_service import (
    gerar_excel_backup_mensal,
    gerar_json_backup_completo,
)
from src.firebase_service import obter_diagnostico_workspace
from src.utils import cabecalho_aba
from src.weekly_summary import gerar_resumo_semanal_json


def _registrar_backup_baixado():
    st.session_state["ultimo_backup_baixado_em"] = datetime.now(
        timezone.utc
    ).isoformat()


def _idade_ultimo_backup():
    registrado_em = st.session_state.get("ultimo_backup_baixado_em")
    if not isinstance(registrado_em, str):
        return "Nenhum download registrado nesta sessão"
    try:
        instante = datetime.fromisoformat(registrado_em)
    except ValueError:
        return "Data do último download inválida"
    if instante.tzinfo is None:
        instante = instante.replace(tzinfo=timezone.utc)
    segundos = max(
        0,
        int((datetime.now(timezone.utc) - instante).total_seconds()),
    )
    if segundos < 60:
        return f"{segundos} s"
    if segundos < 3600:
        return f"{segundos // 60} min"
    if segundos < 86400:
        return f"{segundos // 3600} h"
    return f"{segundos // 86400} dias"


def render_backup():
    mes_ref = st.session_state.mes_referencia_global
    cabecalho_aba(
        "💾",
        "Backup",
        f"Baixe os dados compilados de {mes_ref[5:]}/{mes_ref[:4]} para "
        "armazenar manualmente no Google Drive.",
    )
    st.warning(
        "Os arquivos contêm informações financeiras e dados do workspace. "
        "Armazene-os em um local seguro."
    )

    try:
        diagnostico = obter_diagnostico_workspace()
    except (GoogleAPIError, PermissionError, TypeError, ValueError) as erro:
        st.warning(f"Não foi possível carregar o diagnóstico Firestore: {erro}")
    else:
        maior_chunk = diagnostico["largest_chunk_bytes"]
        total_workspace = diagnostico["total_bytes"]
        st.subheader("Integridade e atividade do workspace")
        col_chunks, col_maior, col_total, col_backup = st.columns(4)
        col_chunks.metric("Chunks ativos", diagnostico["chunk_count"])
        col_maior.metric(
            "Maior chunk / limite",
            f"{maior_chunk / 1024:.1f} / 1024 KiB",
            help="Estimativa do documento de chunk, comparada ao limite de 1 MiB.",
        )
        col_total.metric(
            "Workspace estimado",
            f"{total_workspace / 1024:.1f} KiB",
        )
        col_backup.metric(
            "Idade do último backup",
            _idade_ultimo_backup(),
        )
        with st.expander("Detalhes técnicos da sessão", expanded=False):
            st.caption(
                "O tamanho é uma estimativa dos documentos ativos. A idade do "
                "backup reflete downloads registrados somente nesta sessão."
            )
            st.caption(
                "Chamadas nesta sessão — "
                f"carregar_dados: "
                f"{st.session_state.get('_firebase_calls:carregar_dados', 0)} · "
                f"salvar_dados: "
                f"{st.session_state.get('_firebase_calls:salvar_dados', 0)}"
            )

    try:
        excel = gerar_excel_backup_mensal(st.session_state.dados, mes_ref)
        json_completo = gerar_json_backup_completo(st.session_state.dados)
    except (TypeError, ValueError, KeyError) as erro:
        st.error(f"Não foi possível gerar o backup: {erro}")
        return

    col_excel, col_json = st.columns(2)
    col_excel.download_button(
        "⬇️ Baixar Excel mensal",
        data=excel,
        file_name=f"Backup_Controle_Custos_{mes_ref}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=f"backup_excel_{mes_ref}",
        on_click=_registrar_backup_baixado,
        width="stretch",
    )
    col_json.download_button(
        "⬇️ Baixar JSON completo",
        data=json_completo,
        file_name=f"Backup_Completo_Firestore_{mes_ref}.json",
        mime="application/json",
        key=f"backup_json_{mes_ref}",
        on_click=_registrar_backup_baixado,
        width="stretch",
    )

    st.divider()
    st.subheader("Resumo semanal (JSON)")
    st.caption(
        "Este arquivo contém somente agregados anonimizados, sem lançamentos "
        "individuais, descrições ou identificadores."
    )
    agora_recife = datetime.now(ZoneInfo("America/Recife"))
    try:
        resumo_semanal = gerar_resumo_semanal_json(
            st.session_state.dados, agora_recife
        )
    except (TypeError, ValueError, KeyError) as erro:
        st.error(f"Não foi possível gerar o resumo semanal: {erro}")
    else:
        st.download_button(
            "⬇️ Baixar Resumo semanal (JSON)",
            data=resumo_semanal,
            file_name=(
                f"Resumo_Semanal_Controle_Custos_"
                f"{agora_recife.date().isoformat()}.json"
            ),
            mime="application/json",
            key="download_resumo_semanal_json",
            on_click=_registrar_backup_baixado,
            width="stretch",
        )

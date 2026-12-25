from datetime import datetime
from zoneinfo import ZoneInfo

import streamlit as st

from src.backup_service import (
    gerar_excel_backup_mensal,
    gerar_json_backup_completo,
)
from src.utils import cabecalho_aba
from src.weekly_summary import gerar_resumo_semanal_json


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
    )
    col_json.download_button(
        "⬇️ Baixar JSON completo",
        data=json_completo,
        file_name=f"Backup_Completo_Firestore_{mes_ref}.json",
        mime="application/json",
        key=f"backup_json_{mes_ref}",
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
        )

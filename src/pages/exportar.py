import streamlit as st

from src.google_drive_service import (
    GoogleDriveExportError,
    is_google_drive_configured,
    upload_monthly_package,
)
from src.monthly_export import (
    collect_monthly_export,
    monthly_export_json,
    monthly_export_xlsx,
)


def render_exportar_mes():
    month = st.session_state.mes_referencia_global
    st.subheader("📦 Exportar e compartilhar mês")
    st.write(
        "Gere um pacote de backup com lançamentos, rendas, metas, acertos e "
        "uma fotografia das obrigações cadastradas."
    )
    st.warning(
        "O pacote contém informações financeiras e nomes. O acesso aos arquivos "
        "no Drive será herdado da pasta de destino."
    )

    try:
        export_data = collect_monthly_export(st.session_state.dados, month)
        json_content = monthly_export_json(export_data)
        xlsx_content = monthly_export_xlsx(export_data)
    except (TypeError, ValueError, KeyError) as error:
        st.error(f"Não foi possível gerar o pacote mensal: {error}")
        return

    filename_base = f"consolidado_{month}"
    col_json, col_xlsx = st.columns(2)
    col_json.download_button(
        "⬇️ Baixar JSON",
        data=json_content,
        file_name=f"{filename_base}.json",
        mime="application/json",
        key=f"download_json_{month}",
    )
    col_xlsx.download_button(
        "⬇️ Baixar XLSX",
        data=xlsx_content,
        file_name=f"{filename_base}.xlsx",
        mime="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
        key=f"download_xlsx_{month}",
    )

    if not is_google_drive_configured():
        st.info(
            "Para enviar ao Drive, configure `GOOGLE_DRIVE_CLIENT_ID`, "
            "`GOOGLE_DRIVE_CLIENT_SECRET`, `GOOGLE_DRIVE_REFRESH_TOKEN` e "
            "`GOOGLE_DRIVE_FOLDER_ID` nos secrets ou variáveis de ambiente. "
            "O token deve pertencer à conta Google com acesso à pasta."
        )

    if st.button(
        "☁️ Enviar ou atualizar pacote no Google Drive",
        type="primary",
        key=f"upload_drive_{month}",
        disabled=not is_google_drive_configured(),
    ):
        with st.spinner("Enviando pacote ao Google Drive..."):
            try:
                uploaded_files = upload_monthly_package(
                    month, json_content, xlsx_content
                )
            except GoogleDriveExportError as error:
                st.error(f"Falha ao enviar o pacote: {error}")
            else:
                st.success(
                    "Pacote enviado. Arquivos com o mesmo nome foram atualizados."
                )
                for uploaded_file in uploaded_files:
                    link = uploaded_file.get("webViewLink")
                    if link:
                        st.link_button(
                            f"📄 Abrir {uploaded_file['name']} no Drive",
                            link,
                        )

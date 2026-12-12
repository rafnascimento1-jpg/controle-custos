from copy import deepcopy
from datetime import date, datetime
from html import escape as html_escape
import uuid

import pandas as pd
import streamlit as st

from src.config import CLASSIFICACOES, FORMAS_PAGAMENTO
from src.finance_engine import obter_opcoes_membros, renomear_membros_dados
from src.firebase_service import salvar_dados
from src.utils import (
    ICONE_CATEGORIA_FALLBACK, ICONES_CATEGORIA_OPCOES,
    ICONES_CATEGORIA_PADRAO, cabecalho_aba, calcular_parcelas,
    obter_icone_categoria, salvar_icone_categoria, somar_meses,
)


def _render_seletor_icone_categoria(categoria, icone_atual, chave):
    opcoes = ["Padrão da categoria", *ICONES_CATEGORIA_OPCOES, "Personalizado"]
    if icone_atual == (
        ICONES_CATEGORIA_PADRAO.get(categoria) or ICONE_CATEGORIA_FALLBACK
    ):
        indice = 0
    elif icone_atual in ICONES_CATEGORIA_OPCOES:
        indice = opcoes.index(icone_atual)
    else:
        indice = len(opcoes) - 1

    selecao = st.selectbox(
        "Ícone",
        options=opcoes,
        index=indice,
        key=f"{chave}_opcao",
    )
    icone_personalizado = st.text_input(
        "Emoji personalizado (usado com a opção Personalizado)",
        value=(
            icone_atual
            if icone_atual not in ICONES_CATEGORIA_OPCOES
            and icone_atual != (
                ICONES_CATEGORIA_PADRAO.get(categoria)
                or ICONE_CATEGORIA_FALLBACK
            )
            else ""
        ),
        max_chars=8,
        key=f"{chave}_personalizado",
    ).strip()
    if selecao == "Padrão da categoria":
        return selecao
    return icone_personalizado if selecao == "Personalizado" else selecao


def _icone_selecionado_categoria(categoria, selecao):
    if selecao == "Padrão da categoria":
        return (
            ICONES_CATEGORIA_PADRAO.get(categoria)
            or ICONE_CATEGORIA_FALLBACK
        )
    return selecao


def render_preset_lancamento():
    dados = st.session_state.dados
    p1, p2, _, opcoes_pessoas = obter_opcoes_membros(dados)
    opcoes_pagadores = [p1, p2]
    categorias = dados.get("categorias", [])
    preset = dados.get("preset_lancamento", {})
    if not isinstance(preset, dict):
        preset = {}
    categoria_salva = preset.get("categoria")
    pessoa_salva = preset.get("pessoa")
    pagador_salvo = preset.get("pagador")

    categoria_valida = categoria_salva in categorias
    pessoa_valida = pessoa_salva in opcoes_pessoas
    pagador_valido = pagador_salvo in opcoes_pagadores
    if preset.get("ativo") and not categoria_valida:
        st.warning("A categoria do preset não existe mais. Escolha uma categoria válida.")
    if preset.get("ativo") and not pessoa_valida:
        st.warning("A pessoa do preset foi removida ou renomeada. Escolha uma pessoa válida.")
    if preset.get("ativo") and not pagador_valido:
        st.warning("O pagador do preset foi removido ou renomeado. Escolha um pagador válido.")

    formas_preset = preset.get("forma_pagamento")
    tipo_preset = preset.get("tipo")
    forma_padrao = formas_preset if formas_preset in FORMAS_PAGAMENTO else "PIX"
    tipo_padrao = tipo_preset if tipo_preset in ("Despesa", "Receita") else "Despesa"
    classificacao_padrao = (
        preset.get("classificacao")
        if preset.get("classificacao") in CLASSIFICACOES else CLASSIFICACOES[0]
    )
    modo_padrao = preset.get("mes_referencia_modo")
    if modo_padrao not in ("padrao", "mes_global", "mes_especifico"):
        modo_padrao = "padrao"
    mes_especifico = date.today().replace(day=1)
    mes_salvo = preset.get("mes_referencia_especifico")
    if isinstance(mes_salvo, str):
        try:
            mes_especifico = datetime.strptime(mes_salvo, "%Y-%m").date()
        except ValueError:
            pass

    categoria_padrao = (
        categoria_salva if categoria_valida else (categorias[0] if categorias else None)
    )
    pessoa_padrao = pessoa_salva if pessoa_valida else p1
    pagador_padrao = pagador_salvo if pagador_valido else p1

    for key, value, options in (
        ("preset_cfg_tipo", tipo_padrao, ["Despesa", "Receita"]),
        ("preset_cfg_forma", forma_padrao, FORMAS_PAGAMENTO),
        ("preset_cfg_categoria", categoria_padrao, categorias),
        ("preset_cfg_pessoa", pessoa_padrao, opcoes_pessoas),
        ("preset_cfg_pagador", pagador_padrao, opcoes_pagadores),
        ("preset_cfg_classificacao", classificacao_padrao, CLASSIFICACOES),
        ("preset_cfg_mes_modo", modo_padrao,
         ["padrao", "mes_global", "mes_especifico"]),
    ):
        if key not in st.session_state or st.session_state[key] not in options:
            st.session_state[key] = value

    cabecalho_aba(
        "🎛️", "Preset de Lançamentos",
        "Configure os valores iniciais usados ao criar um novo lançamento.",
    )
    if st.button("↩️ Restaurar padrão", key="btn_restaurar_preset"):
        dados["preset_lancamento"] = {
            "ativo": False,
            "tipo": "Despesa",
            "forma_pagamento": "PIX",
            "categoria": categorias[0] if categorias else None,
            "pessoa": p1,
            "pagador": p1,
            "classificacao": CLASSIFICACOES[0],
            "mes_referencia_modo": "padrao",
            "mes_referencia_especifico": None,
        }
        for key in (
            "preset_cfg_tipo", "preset_cfg_forma", "preset_cfg_categoria",
            "preset_cfg_pessoa", "preset_cfg_pagador",
            "preset_cfg_classificacao", "preset_cfg_mes_modo",
            "preset_cfg_mes_data", "preset_cfg_ativo",
        ):
            st.session_state.pop(key, None)
        if salvar_dados(dados):
            st.success("Preset padrão restaurado.")
            st.rerun()

    with st.form("form_preset_lancamento"):
        ativo = st.toggle(
            "Ativar preset para novos lançamentos",
            value=bool(preset.get("ativo", False)),
            key="preset_cfg_ativo",
        )
        tipo = st.selectbox(
            "Tipo", ["Despesa", "Receita"], key="preset_cfg_tipo"
        )
        forma = st.selectbox(
            "Forma de pagamento (para despesas)",
            FORMAS_PAGAMENTO,
            key="preset_cfg_forma",
        )
        if categorias:
            categoria = st.selectbox(
                "Categoria", categorias, key="preset_cfg_categoria"
            )
        else:
            categoria = None
            st.warning("Cadastre ao menos uma categoria para incluí-la no preset.")
        pessoa = st.selectbox(
            "Pessoa", opcoes_pessoas, key="preset_cfg_pessoa"
        )
        pagador = st.selectbox(
            "Pagador", opcoes_pagadores, key="preset_cfg_pagador"
        )
        classificacao = st.selectbox(
            "Classificação", CLASSIFICACOES, key="preset_cfg_classificacao"
        )
        mes_modo = st.selectbox(
            "Mês de referência",
            ["padrao", "mes_global", "mes_especifico"],
            format_func={
                "padrao": "Padrão do lançamento",
                "mes_global": "Mês de referência global",
                "mes_especifico": "Mês específico",
            }.get,
            key="preset_cfg_mes_modo",
        )
        mes_data = st.date_input(
            "Mês específico",
            value=mes_especifico,
            help="Usado somente quando o modo de referência for mês específico.",
            key="preset_cfg_mes_data",
        )
        salvar = st.form_submit_button("💾 Salvar preset", type="primary")

    if salvar:
        dados["preset_lancamento"] = {
            "ativo": ativo,
            "tipo": tipo,
            "forma_pagamento": forma if tipo == "Despesa" else "—",
            "categoria": categoria,
            "pessoa": pessoa,
            "pagador": pagador if tipo == "Despesa" else pessoa,
            "classificacao": classificacao,
            "mes_referencia_modo": mes_modo,
            "mes_referencia_especifico": (
                mes_data.strftime("%Y-%m") if mes_modo == "mes_especifico" else None
            ),
        }
        if salvar_dados(dados):
            st.success("Preset salvo no workspace.")
            st.rerun()


def render_categorias():
    dados = st.session_state.dados
    p1, p2, _, _ = obter_opcoes_membros(dados)
    cabecalho_aba("🏷️", "Categorias",
                  "Gerencie as categorias usadas para classificar os lançamentos. "
                  "Use ⬆️/⬇️ para mudar a ordem (a ordem vale para todos os menus do app).")

    st.subheader("👥 Membros do Workspace")
    with st.form("form_membros_workspace"):
        membro1_novo = st.text_input("Membro 1", value=p1, key="membro_workspace_1")
        membro2_novo = st.text_input("Membro 2", value=p2, key="membro_workspace_2")
        salvar_membros = st.form_submit_button("💾 Salvar membros", type="primary")
    if salvar_membros:
        membro1_novo = membro1_novo.strip()
        membro2_novo = membro2_novo.strip()
        if not membro1_novo or not membro2_novo:
            st.error("Informe os nomes dos dois membros.")
        elif membro1_novo.casefold() == membro2_novo.casefold():
            st.error("Os nomes dos membros devem ser diferentes.")
        else:
            renomear_membros_dados(dados, (p1, p2), (membro1_novo, membro2_novo))
            dados["membros"] = [membro1_novo, membro2_novo]
            if salvar_dados(dados):
                st.rerun()

    st.divider()
    with st.form("nova_cat"):
        c1, c2, c3 = st.columns([3, 2, 1])
        nova = c1.text_input(
            "Nova categoria",
            placeholder="Ex: Pets",
            key="nova_cat_input",
        )
        with c2:
            icone_novo = _render_seletor_icone_categoria(
                nova.strip(),
                ICONES_CATEGORIA_PADRAO.get(nova.strip())
                or ICONE_CATEGORIA_FALLBACK,
                "nova_cat_icone",
            )
        adicionar_categoria = c3.form_submit_button(
            "➕ Adicionar",
            type="primary",
        )
    if adicionar_categoria:
        nova = nova.strip()
        icone_novo = _icone_selecionado_categoria(nova, icone_novo)
        if not nova:
            st.error("Informe o nome da categoria.")
        elif not icone_novo:
            st.error("Informe um emoji para a categoria.")
        elif nova in dados["categorias"]:
            st.warning("Essa categoria já existe.")
        else:
            dados_anteriores = deepcopy(dados)
            dados["categorias"].append(nova)
            if salvar_icone_categoria(dados, nova, icone_novo):
                st.success(f"Categoria '{nova}' adicionada!")
                st.rerun()
            else:
                dados.clear()
                dados.update(dados_anteriores)
                st.error(
                    "A categoria não foi adicionada; as alterações foram revertidas."
                )

    st.divider()
    st.write("**Categorias existentes (na ordem em que aparecem nos menus):**")

    total = len(dados["categorias"])
    categoria_em_edicao = st.session_state.get("categoria_em_edicao")
    if categoria_em_edicao not in dados["categorias"]:
        categoria_em_edicao = None
        st.session_state.pop("categoria_em_edicao", None)

    for i, cat in enumerate(list(dados["categorias"])):
        # layout: [nome] [⬆️] [⬇️] [✏️] [🗑️]
        c1, c2, c3, c4, c5 = st.columns([4, 0.6, 0.6, 0.6, 1])
        icone_atual = obter_icone_categoria(dados, cat)
        c1.markdown(
            f"**{i+1}.** {html_escape(icone_atual)} {html_escape(str(cat))}"
        )

        # Botão subir
        if c2.button(
            "⬆️",
            key=f"cat_up_{cat}",
            disabled=(i == 0),
            help="Mover para cima",
        ):
            cats = dados["categorias"]
            cats[i - 1], cats[i] = cats[i], cats[i - 1]
            if salvar_dados(dados):
                st.rerun()

        # Botão descer
        if c3.button(
            "⬇️",
            key=f"cat_down_{cat}",
            disabled=(i == total - 1),
            help="Mover para baixo",
        ):
            cats = dados["categorias"]
            cats[i + 1], cats[i] = cats[i], cats[i + 1]
            if salvar_dados(dados):
                st.rerun()

        if c4.button("✏️", key=f"cat_edit_{cat}", help="Editar categoria"):
            st.session_state["categoria_em_edicao"] = cat
            categoria_em_edicao = cat

        if categoria_em_edicao == cat:
            with st.form(f"form_editar_categoria_{i}"):
                nome_coluna, icone_coluna = st.columns([3, 2])
                novo_nome = nome_coluna.text_input(
                    "Novo nome da categoria",
                    value=cat,
                    key=f"editar_categoria_nome_{cat}",
                )
                with icone_coluna:
                    icone_novo = _render_seletor_icone_categoria(
                        cat,
                        icone_atual,
                        f"editar_categoria_icone_{cat}",
                    )
                salvar_edicao = st.form_submit_button(
                    "💾 Salvar alteração"
                )

            if salvar_edicao:
                novo_nome = novo_nome.strip()
                icone_novo = _icone_selecionado_categoria(
                    novo_nome, icone_novo
                )
                nomes_existentes = {
                    categoria.strip().casefold()
                    for categoria in dados["categorias"]
                    if categoria != cat
                }
                if not novo_nome:
                    st.error("O nome da categoria não pode ficar em branco.")
                elif not icone_novo:
                    st.error("Informe um emoji para a categoria.")
                elif novo_nome.casefold() in nomes_existentes:
                    st.error("Já existe uma categoria com esse nome.")
                else:
                    dados_anteriores = deepcopy(dados)
                    if novo_nome != cat:
                        indice = dados["categorias"].index(cat)
                        dados["categorias"][indice] = novo_nome
                        if cat in dados["orcamentos"]:
                            dados["orcamentos"][novo_nome] = (
                                dados["orcamentos"].pop(cat)
                            )
                        for metas_mes in dados.get("metas", {}).values():
                            if isinstance(metas_mes, dict) and cat in metas_mes:
                                metas_mes[novo_nome] = metas_mes.pop(cat)
                        for lancamento in dados["lancamentos"]:
                            if lancamento.get("categoria") == cat:
                                lancamento["categoria"] = novo_nome

                    if salvar_icone_categoria(
                        dados,
                        novo_nome,
                        icone_novo,
                        categoria_anterior=cat if novo_nome != cat else None,
                    ):
                        st.session_state.pop("categoria_em_edicao", None)
                        st.rerun()
                    else:
                        dados.clear()
                        dados.update(dados_anteriores)
                        st.error(
                            "A alteração foi revertida porque não foi salva."
                        )

        # Botão excluir
        if c5.button("🗑️ Excluir", key=f"cat_del_{cat}"):
            dados_anteriores = deepcopy(dados)
            dados["categorias"].remove(cat)
            dados["orcamentos"].pop(cat, None)
            for metas_mes in dados.get("metas", {}).values():
                if isinstance(metas_mes, dict):
                    metas_mes.pop(cat, None)
            if salvar_icone_categoria(dados, cat, None):
                st.success(f"'{cat}' removida.")
                st.rerun()
            else:
                dados.clear()
                dados.update(dados_anteriores)
                st.error("A exclusão foi revertida porque não foi salva.")


def render_importar():
    dados = st.session_state.dados
    p1, p2, opcao_conjunta, _ = obter_opcoes_membros(dados)
    opcoes_pagadores = [p1, p2]
    resultado_importacao = st.session_state.pop("resultado_importacao", None)
    if resultado_importacao:
        st.success(
            f"✅ {resultado_importacao['importados']} lançamentos importados. "
            f"{resultado_importacao['erros']} linha(s) com erro."
        )
        if resultado_importacao["detalhes"]:
            with st.expander("Detalhes das linhas com erro"):
                for detalhe in resultado_importacao["detalhes"]:
                    st.text(detalhe)
                if resultado_importacao["erros"] > len(
                    resultado_importacao["detalhes"]
                ):
                    st.caption(
                        f"Exibindo os primeiros "
                        f"{len(resultado_importacao['detalhes'])} de "
                        f"{resultado_importacao['erros']} erros."
                    )

    cabecalho_aba("⚙️", "Importar Excel",
                  "Importe a aba 'Lançamentos_Gastos_Cartão' do Excel. "
                  "Linhas com 'Número de Parcelas' > 1 viram compras parceladas.")

    arquivo = st.file_uploader("Selecione o arquivo .xlsx", type=["xlsx"],
                               key="import_file_uploader")
    if not arquivo:
        return

    try:
        df_imp = pd.read_excel(arquivo, sheet_name="Lançamentos_Gastos_Cartão")
        st.write("**Prévia dos dados:**")
        st.dataframe(df_imp.head(20), use_container_width=True)

        col_data = "Data"
        col_valor = "Valor"
        col_cat = "Categoria"
        col_desc = "Descrição"
        col_pessoa = "Realizada por"
        col_parc = "Número de Parcelas"

        faltando = [c for c in [col_data, col_valor, col_desc, col_pessoa]
                    if c not in df_imp.columns]
        if faltando:
            st.error(f"Colunas faltando: {faltando}")
            return

        st.success(f"✅ {len(df_imp)} linhas encontradas.")
        modo = st.radio("Modo de importação",
                        ["Classificar tudo como Essencial",
                         "Usar coluna Categoria (Essencial/Não Essencial)",
                         "Definir classificação fixa"],
                        horizontal=True, key="import_modo_radio")
        class_fixa = "Essencial"
        if modo == "Definir classificação fixa":
            class_fixa = st.selectbox("Classificação", CLASSIFICACOES,
                                      key="import_class_fixa")

        if st.button("🚀 Importar", type="primary", key="btn_importar"):
            importados = 0
            erros = 0
            erros_detalhados = []

            def registrar_erro(linha, motivo):
                nonlocal erros
                erros += 1
                if len(erros_detalhados) < 100:
                    erros_detalhados.append(f"Linha {linha}: {motivo}")

            for linha_excel, (_, row) in enumerate(df_imp.iterrows(), start=2):
                try:
                    data_raw = row[col_data]
                    if pd.isna(data_raw):
                        registrar_erro(linha_excel, "data vazia")
                        continue
                    try:
                        data_convertida = pd.to_datetime(data_raw, errors="raise")
                        if pd.isna(data_convertida):
                            raise ValueError("data vazia")
                        data_lanc = data_convertida.date()
                    except (TypeError, ValueError, OverflowError) as erro:
                        registrar_erro(linha_excel, f"data inválida ({erro})")
                        continue

                    valor = row[col_valor]
                    if pd.isna(valor) or not isinstance(valor, (int, float)):
                        try:
                            valor = float(str(valor).replace("=", "").split("*")[0])
                        except (TypeError, ValueError, OverflowError) as erro:
                            registrar_erro(linha_excel, f"valor inválido ({erro})")
                            continue
                    valor = float(valor)
                    if valor <= 0:
                        continue

                    desc = str(row.get(col_desc, "—"))[:80]
                    pessoa_raw = str(row.get(col_pessoa, opcao_conjunta)).strip()
                    pessoa = pessoa_raw if pessoa_raw in opcoes_pagadores else opcao_conjunta

                    n_parc = row.get(col_parc, 1)
                    try:
                        n_parc = int(float(n_parc)) if not pd.isna(n_parc) else 1
                    except Exception:
                        n_parc = 1
                    n_parc = max(1, n_parc)

                    if modo == "Usar coluna Categoria (Essencial/Não Essencial)":
                        cat_val = str(row.get(col_cat, "Essencial")).strip()
                        classificacao = cat_val if cat_val in CLASSIFICACOES else "Essencial"
                    elif modo == "Definir classificação fixa":
                        classificacao = class_fixa
                    else:
                        classificacao = "Essencial"

                    categoria = "Importado"
                    pagador = p2 if pessoa == opcao_conjunta else pessoa

                    if n_parc > 1:
                        grupo_id = str(uuid.uuid4())
                        parcelas = calcular_parcelas(valor, n_parc)
                        for idx, v in enumerate(parcelas):
                            mes_ref = somar_meses(data_lanc, idx).strftime("%Y-%m")
                            dados["lancamentos"].append({
                                "id": str(uuid.uuid4()),
                                "data": data_lanc.strftime("%Y-%m-%d"),
                                "tipo": "despesa", "valor": float(v),
                                "categoria": categoria, "classificacao": classificacao,
                                "descricao": desc, "forma_pagamento": "Crédito",
                                "pessoa": pessoa, "pagador": pagador,
                                "parcela_atual": idx + 1, "total_parcelas": n_parc,
                                "grupo_parcela": grupo_id, "valor_total": valor,
                                "mes_referencia": mes_ref, "eh_parcela": True,
                                "antecipado": False, "antecipado_por": None,
                            })
                            importados += 1
                    else:
                        mes_ref = data_lanc.strftime("%Y-%m")
                        dados["lancamentos"].append({
                            "id": str(uuid.uuid4()),
                            "data": data_lanc.strftime("%Y-%m-%d"),
                            "tipo": "despesa", "valor": valor,
                            "categoria": categoria, "classificacao": classificacao,
                            "descricao": desc, "forma_pagamento": "—",
                            "pessoa": pessoa, "pagador": pagador,
                            "eh_parcela": False, "mes_referencia": mes_ref,
                            "antecipado": False, "antecipado_por": None,
                        })
                        importados += 1
                except Exception as erro:
                    registrar_erro(linha_excel, str(erro) or type(erro).__name__)
                    continue

            if salvar_dados(dados):
                st.session_state["resultado_importacao"] = {
                    "importados": importados,
                    "erros": erros,
                    "detalhes": erros_detalhados,
                }
                st.rerun()
    except Exception as e:
        st.error(f"Erro ao ler arquivo: {e}")
        st.info("Verifique se a aba se chama 'Lançamentos_Gastos_Cartão'.")

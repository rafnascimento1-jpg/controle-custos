import math

import pandas as pd
import streamlit as st

from src.firebase_service import salvar_dados
from src.utils import get_renda, mes_ref_de


def obter_opcoes_membros(dados):
    membros = dados.get("membros", ["Pessoa 1", "Pessoa 2"])
    if (
        not isinstance(membros, list)
        or len(membros) < 2
        or not all(isinstance(membro, str) and membro.strip() for membro in membros[:2])
        or membros[0].strip().casefold() == membros[1].strip().casefold()
    ):
        membros = ["Pessoa 1", "Pessoa 2"]
    p1, p2 = (membro.strip() for membro in membros[:2])
    opcao_conjunta = f"{p1} e {p2}"
    return p1, p2, opcao_conjunta, [p1, p2, opcao_conjunta]

def renomear_membros_dados(dados, membros_antigos, membros_novos):
    p1_antigo, p2_antigo = membros_antigos
    p1_novo, p2_novo = membros_novos
    nomes = {
        p1_antigo: p1_novo,
        p2_antigo: p2_novo,
        f"{p1_antigo} e {p2_antigo}": f"{p1_novo} e {p2_novo}",
    }

    for lancamento in dados["lancamentos"]:
        for campo in ("pessoa", "pagador", "antecipado_por"):
            if lancamento.get(campo) in nomes:
                lancamento[campo] = nomes[lancamento[campo]]

    for recorrencia in dados.get("recorrencias", []):
        for campo in ("pessoa", "pagador"):
            if recorrencia.get(campo) in nomes:
                recorrencia[campo] = nomes[recorrencia[campo]]

    for colecao in ("dividas", "financiamentos"):
        for item in dados[colecao]:
            if item.get("pessoa") in nomes:
                item["pessoa"] = nomes[item["pessoa"]]

    for acerto in dados["acertos"]:
        for campo in ("devedor", "credor"):
            if acerto.get(campo) in nomes:
                acerto[campo] = nomes[acerto[campo]]

    for renda_mes in dados["rendas"].values():
        valores_antigos = (
            renda_mes.get(p1_antigo, 0.0),
            renda_mes.get(p2_antigo, 0.0),
        )
        if p1_antigo != p1_novo:
            renda_mes.pop(p1_antigo, None)
        if p2_antigo != p2_novo:
            renda_mes.pop(p2_antigo, None)
        renda_mes[p1_novo], renda_mes[p2_novo] = valores_antigos

def obter_divisao_p1(row, dados, p1, p2, divisao_conjunta=0.5):
    porcentagem_individual = row.get("porcentagem_p1")
    if porcentagem_individual is not None:
        try:
            porcentagem_individual = float(porcentagem_individual)
        except (TypeError, ValueError):
            porcentagem_individual = float("nan")
        if math.isfinite(porcentagem_individual):
            return min(max(porcentagem_individual / 100, 0), 1)

    modo_divisao = dados.get("modo_divisao_padrao", "50/50")
    if modo_divisao == "proporcional":
        mes = mes_ref_de(row)
        renda_p1 = get_renda(dados, mes, p1)
        renda_p2 = get_renda(dados, mes, p2)
        total_renda = renda_p1 + renda_p2
        return renda_p1 / total_renda if total_renda > 0 else 0.5
    if modo_divisao == "manual":
        porcentagem_manual_p1 = float(dados.get("porcentagem_manual_p1", 50.0))
        return min(max(porcentagem_manual_p1 / 100, 0), 1)
    return divisao_conjunta

def calcular_acerto(
    df_periodo, p1, p2, opcao_conjunta, dados, divisao_conjunta=0.5
):
    df_desp = df_periodo[df_periodo["tipo"] == "despesa"].copy()
    pago = {p1: 0.0, p2: 0.0}
    consumido = {p1: 0.0, p2: 0.0}

    for _, row in df_desp.iterrows():
        valor = float(row["valor"])
        divisao_p1 = obter_divisao_p1(row, dados, p1, p2, divisao_conjunta)
        divisao_p2 = 1 - divisao_p1

        pagador = row.get("pagador")
        dono = row.get("pessoa", "Não informado")
        antecipado = row.get("antecipado", False)
        antecipado_por = row.get("antecipado_por")
        if pd.notna(antecipado) and bool(antecipado) and pd.notna(antecipado_por):
            antecipado_por = str(antecipado_por).strip()
            if antecipado_por:
                pagador = antecipado_por

        # --- Quem pagou ---
        # Se o pagador não for um dos dois, assume que foi gasto conjunto
        # e distribui o "pago" proporcionalmente ao consumo (evita saldo fantasma).
        if pagador in pago:
            pago[pagador] += valor
        else:
            pago[p1] += valor * divisao_p1
            pago[p2] += valor * divisao_p2

        # --- Quem consumiu ---
        if dono == opcao_conjunta:
            consumido[p1] += valor * divisao_p1
            consumido[p2] += valor * divisao_p2
        elif dono in consumido:
            consumido[dono] += valor
        else:
            # Pessoa desconhecida → trata como conjunto
            consumido[p1] += valor * divisao_p1
            consumido[p2] += valor * divisao_p2

    saldo = {p: pago[p] - consumido[p] for p in pago}
    return {"pago": pago, "consumido": consumido, "saldo": saldo}


def salvar_preferencia_divisao(campo, chave_widget):
    dados = st.session_state.dados
    valor_anterior = dados.get(
        campo, "50/50" if campo == "modo_divisao_padrao" else 50.0
    )
    valor_novo = st.session_state[chave_widget]
    if campo == "modo_divisao_padrao":
        opcoes_modo = {
            "Padrão (50% / 50%)": "50/50",
            "Proporcional à Renda do Mês": "proporcional",
            "Personalizada (Porcentagem manual)": "manual",
        }
        if not isinstance(valor_novo, str) or valor_novo not in opcoes_modo:
            st.session_state[chave_widget] = {
                "50/50": "Padrão (50% / 50%)",
                "proporcional": "Proporcional à Renda do Mês",
                "manual": "Personalizada (Porcentagem manual)",
            }.get(valor_anterior, "Padrão (50% / 50%)")
            return
        valor_novo = opcoes_modo[valor_novo]
    else:
        valor_novo = float(valor_novo)

    dados[campo] = valor_novo
    if not salvar_dados(dados):
        dados[campo] = valor_anterior
        st.session_state[chave_widget] = (
            {
                "50/50": "Padrão (50% / 50%)",
                "proporcional": "Proporcional à Renda do Mês",
                "manual": "Personalizada (Porcentagem manual)",
            }[valor_anterior]
            if campo == "modo_divisao_padrao"
            else float(valor_anterior)
        )

from collections.abc import Mapping, Sequence
from datetime import datetime
from typing import Any


_CAMPOS_RECURRENCIA_ASSINATURA = (
    "id",
    "descricao",
    "valor_mensal",
    "mes_inicio",
    "quantidade_meses",
    "forma_pagamento",
    "categoria",
    "pessoa",
    "pagador",
    "classificacao",
    "pausas",
    "cancelada_em",
    "alteracoes",
)
_CAMPOS_LANCAMENTO_ASSINATURA = (
    "recorrencia_id",
    "mes_referencia",
    "data",
    "tipo",
    "descricao",
    "categoria",
    "forma_pagamento",
    "pessoa",
    "pagador",
    "valor",
    "classificacao",
    "eh_recorrencia",
)


def _resolver_escolha_valida(
    escolha: Any, opcoes: Sequence[str], padrao: str
) -> str:
    if isinstance(escolha, str) and escolha in opcoes:
        return escolha
    return padrao


def _mes_referencia_valido(mes: Any, fallback: str) -> str:
    if not isinstance(mes, str):
        return fallback
    try:
        data = datetime.strptime(mes, "%Y-%m")
    except ValueError:
        return fallback
    return mes if data.strftime("%Y-%m") == mes else fallback


def _assinatura_sincronizacao_recorrencias(
    workspace_id: str, mes_alvo: str, dados: Mapping[str, Any]
) -> tuple[Any, ...]:
    recorrencias = _projetar_registros(
        dados.get("recorrencias", []), _CAMPOS_RECURRENCIA_ASSINATURA
    )
    lancamentos = _projetar_registros(
        dados.get("lancamentos", []), _CAMPOS_LANCAMENTO_ASSINATURA
    )
    return workspace_id, mes_alvo, recorrencias, lancamentos


def _projetar_registros(registros: Any, campos: Sequence[str]) -> tuple[Any, ...]:
    if not isinstance(registros, list):
        return ("colecao-invalida",)
    return tuple(
        tuple((campo in registro, registro.get(campo)) for campo in campos)
        if isinstance(registro, Mapping)
        else ("registro-invalido",)
        for registro in registros
    )


def _limpar_estado_workspace(
    estado: Any, *, preservar_workspace: bool = True
) -> None:
    chaves_preservadas = {"user"}
    if preservar_workspace:
        chaves_preservadas.add("workspace_id")
    for chave in list(estado):
        if chave not in chaves_preservadas:
            del estado[chave]

import json
import math
import re
import unicodedata
from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo


_FUSO_RECIFE = ZoneInfo("America/Recife")
_STATUS_CONCLUIDOS = {
    "transferido",
    "pago",
    "paga",
    "concluido",
    "concluida",
}


def _normalizar_texto(valor: Any) -> str:
    if not isinstance(valor, str):
        return ""
    sem_acentos = unicodedata.normalize("NFKD", valor)
    return " ".join(
        "".join(
            caractere
            for caractere in sem_acentos
            if not unicodedata.combining(caractere)
        ).casefold().split()
    )


def _normalizar_separadores(valor: str) -> str:
    texto = _normalizar_texto(valor)
    texto = re.sub(r"\s*([,&+/;|])\s*", r"\1", texto)
    return texto


def _obter_membros(dados: Mapping[str, Any]) -> tuple[str, str]:
    membros = dados.get("membros", [])
    if not isinstance(membros, list) or len(membros) < 2:
        return "", ""
    primeiro, segundo = membros[:2]
    if not isinstance(primeiro, str) or not isinstance(segundo, str):
        return "", ""
    primeiro = _normalizar_texto(primeiro)
    segundo = _normalizar_texto(segundo)
    if not primeiro or not segundo or primeiro == segundo:
        return "", ""
    return primeiro, segundo


def _anonimizar_pessoa(valor: Any, membros: tuple[str, str]) -> str:
    nome = _normalizar_texto(valor)
    if not nome:
        return "Não informado"
    primeiro, segundo = membros
    if primeiro and nome == primeiro:
        return "Membro 1"
    if segundo and nome == segundo:
        return "Membro 2"
    if primeiro and segundo:
        nome_composto = _normalizar_separadores(str(valor))
        separadores = (" e ", " and ", " & ", " + ", " / ", ", ", "; ", " | ", " - ")
        for primeiro_nome, segundo_nome in (
            (primeiro, segundo),
            (segundo, primeiro),
        ):
            for separador in separadores:
                candidato = _normalizar_separadores(
                    f"{primeiro_nome}{separador}{segundo_nome}"
                )
                if nome_composto == candidato:
                    return "Compartilhado"
    return "Não informado"


def _normalizar_categoria(valor: Any, membros: tuple[str, str]) -> str:
    if not isinstance(valor, str) or not valor.strip():
        return "Não informado"
    categoria = valor.strip()
    chave = _normalizar_texto(categoria)
    for nome_membro in membros:
        if nome_membro and re.search(
            rf"(?<!\w){re.escape(nome_membro)}(?!\w)", chave
        ):
            return "Não informado"
    if chave == "compras":
        return "Compras"
    if chave == "lazer":
        return "Lazer"
    return categoria


def _valor_monetario(valor: Any) -> float | None:
    if isinstance(valor, bool):
        return None
    try:
        numero = float(valor)
    except (TypeError, ValueError, OverflowError):
        return None
    return numero if math.isfinite(numero) else None


def _arredondar(valor: float) -> float:
    arredondado = round(valor, 2)
    return 0.0 if arredondado == 0 else arredondado


def _data_iso(valor: Any) -> date | None:
    if not isinstance(valor, str) or len(valor) != 10:
        return None
    try:
        resultado = date.fromisoformat(valor)
    except ValueError:
        return None
    return resultado if resultado.isoformat() == valor else None


def _mes_iso(valor: Any) -> str | None:
    if not isinstance(valor, str) or not re.fullmatch(r"\d{4}-\d{2}", valor):
        return None
    try:
        resultado = datetime.strptime(valor, "%Y-%m")
    except ValueError:
        return None
    return valor if resultado.strftime("%Y-%m") == valor else None


def _lancamentos_validos(
    dados: Mapping[str, Any], membros: tuple[str, str]
) -> list[dict[str, Any]]:
    lancamentos = dados.get("lancamentos", [])
    if not isinstance(lancamentos, list):
        return []
    resultado = []
    for lancamento in lancamentos:
        if not isinstance(lancamento, Mapping):
            continue
        data_lancamento = _data_iso(lancamento.get("data"))
        valor = _valor_monetario(lancamento.get("valor"))
        tipo = str(lancamento.get("tipo") or "").strip().casefold()
        if (
            data_lancamento is None
            or valor is None
            or tipo not in {"despesa", "receita"}
        ):
            continue
        resultado.append(
            {
                "data": data_lancamento,
                "mes_referencia": _mes_iso(lancamento.get("mes_referencia")),
                "tipo": tipo,
                "valor": valor,
                "categoria": _normalizar_categoria(
                    lancamento.get("categoria"), membros
                ),
                "pessoa": _anonimizar_pessoa(lancamento.get("pessoa"), membros),
                "pagador": _anonimizar_pessoa(
                    lancamento.get("pagador"), membros
                ),
            }
        )
    return resultado


def _somar_lancamentos(
    lancamentos: list[dict[str, Any]], predicado
) -> dict[str, Any]:
    despesas = 0.0
    receitas = 0.0
    quantidade_despesas = 0
    quantidade_receitas = 0
    por_categoria = defaultdict(float)
    por_pessoa = defaultdict(float)
    por_pagador = defaultdict(float)
    for lancamento in lancamentos:
        if not predicado(lancamento):
            continue
        if lancamento["tipo"] == "receita":
            receitas += lancamento["valor"]
            quantidade_receitas += 1
            continue
        despesas += lancamento["valor"]
        quantidade_despesas += 1
        por_categoria[lancamento["categoria"]] += lancamento["valor"]
        por_pessoa[lancamento["pessoa"]] += lancamento["valor"]
        por_pagador[lancamento["pagador"]] += lancamento["valor"]

    return {
        "quantidade_despesas": quantidade_despesas,
        "quantidade_receitas_extras": quantidade_receitas,
        "total_despesas": _arredondar(despesas),
        "total_receitas_extras": _arredondar(receitas),
        "por_categoria": {
            chave: _arredondar(valor)
            for chave, valor in sorted(por_categoria.items())
        },
        "por_pessoa": {
            chave: _arredondar(valor)
            for chave, valor in sorted(por_pessoa.items())
        },
        "por_pagador": {
            chave: _arredondar(valor)
            for chave, valor in sorted(por_pagador.items())
        },
    }


def _proximo_mes(mes_atual: str) -> str:
    ano, mes = (int(parte) for parte in mes_atual.split("-"))
    if mes == 12:
        return f"{ano + 1:04d}-01"
    return f"{ano:04d}-{mes + 1:02d}"


def _renda_por_membro(
    dados: Mapping[str, Any],
    mes: str,
    membros: tuple[str, str],
) -> dict[str, float]:
    rendas = dados.get("rendas", {})
    renda_mes = rendas.get(mes, {}) if isinstance(rendas, Mapping) else {}
    totais = defaultdict(float)
    if membros[0] and membros[1]:
        totais["Membro 1"] = 0.0
        totais["Membro 2"] = 0.0
    if isinstance(renda_mes, Mapping):
        for pessoa, valor_original in renda_mes.items():
            valor = _valor_monetario(valor_original)
            if valor is not None:
                totais[_anonimizar_pessoa(pessoa, membros)] += valor
    return {
        chave: _arredondar(valor) for chave, valor in sorted(totais.items())
    }


def _meta_despesa_mes(dados: Mapping[str, Any], mes: str) -> float | None:
    metas = dados.get("metas", {})
    meta_mes = metas.get(mes, {}) if isinstance(metas, Mapping) else {}
    if isinstance(meta_mes, Mapping) and "despesa_total" in meta_mes:
        valor = _valor_monetario(meta_mes["despesa_total"])
        return _arredondar(valor) if valor is not None else None
    if "meta_mensal" in dados:
        valor = _valor_monetario(dados["meta_mensal"])
        return _arredondar(valor) if valor is not None else None
    return None


def _orcamentos_mes(
    dados: Mapping[str, Any],
    membros: tuple[str, str],
    resumo_mes: Mapping[str, Any],
) -> list[dict[str, Any]]:
    categorias = []
    categorias_configuradas = dados.get("categorias", [])
    if not isinstance(categorias_configuradas, list):
        categorias_configuradas = []
    for categoria in categorias_configuradas:
        categoria = _normalizar_categoria(categoria, membros)
        if categoria not in categorias:
            categorias.append(categoria)
    for categoria in resumo_mes["por_categoria"]:
        if categoria not in categorias:
            categorias.append(categoria)

    orcamentos = dados.get("orcamentos", {})
    orcamentos_por_categoria = defaultdict(float)
    categorias_com_valor_orcamento = set()
    if isinstance(orcamentos, Mapping):
        for categoria_original, valor_original in orcamentos.items():
            categoria = _normalizar_categoria(categoria_original, membros)
            if categoria == "Não informado":
                continue
            valor = _valor_monetario(valor_original)
            if valor is not None:
                orcamentos_por_categoria[categoria] += valor
                categorias_com_valor_orcamento.add(categoria)
            if categoria not in categorias:
                categorias.append(categoria)

    return [
        {
            "categoria": categoria,
            "total_despesas": resumo_mes["por_categoria"].get(categoria, 0.0),
            "orcamento": (
                _arredondar(orcamentos_por_categoria[categoria])
                if categoria in categorias_com_valor_orcamento
                else None
            ),
        }
        for categoria in categorias
    ]


def _acertos_pendentes(
    dados: Mapping[str, Any], membros: tuple[str, str]
) -> list[dict[str, Any]]:
    acertos = dados.get("acertos", [])
    if not isinstance(acertos, list):
        return []
    agrupados = {}
    for acerto in acertos:
        if not isinstance(acerto, Mapping):
            continue
        status = _normalizar_texto(acerto.get("status"))
        if status in _STATUS_CONCLUIDOS:
            continue
        devedor = _anonimizar_pessoa(acerto.get("devedor"), membros)
        credor = _anonimizar_pessoa(acerto.get("credor"), membros)
        direcao = f"{devedor} -> {credor}"
        agrupado = agrupados.setdefault(
            direcao, {"quantidade": 0, "total": 0.0}
        )
        agrupado["quantidade"] += 1
        valor = _valor_monetario(acerto.get("valor"))
        if valor is not None:
            agrupado["total"] += valor
    return [
        {
            "direcao": direcao,
            "quantidade": valores["quantidade"],
            "total": _arredondar(valores["total"]),
        }
        for direcao, valores in sorted(agrupados.items())
    ]


def _antecipacao_proximo_mes(
    dados: Mapping[str, Any], proximo_mes: str, membros: tuple[str, str]
) -> dict[str, Any]:
    antecipacoes = dados.get("antecipacoes_acerto", {})
    chave = f"Próximo mês_{proximo_mes}"
    registro = (
        antecipacoes.get(chave)
        if isinstance(antecipacoes, Mapping)
        else None
    )
    if not isinstance(registro, Mapping):
        return {"quem": None, "total": 0.0}
    valor = _valor_monetario(registro.get("valor"))
    return {
        "quem": _anonimizar_pessoa(registro.get("quem"), membros),
        "total": _arredondar(valor if valor is not None else 0.0),
    }


def gerar_resumo_semanal_json(
    dados: Mapping[str, Any], agora: datetime
) -> bytes:
    """Gera JSON agregado e anonimizado; `agora` deve ser timezone-aware."""
    if not isinstance(dados, Mapping):
        raise ValueError("Os dados do workspace não estão em um formato válido.")
    if not isinstance(agora, datetime) or agora.tzinfo is None:
        raise ValueError("A data de geração precisa conter um fuso horário.")

    agora_recife = agora.astimezone(_FUSO_RECIFE)
    hoje = agora_recife.date()
    inicio_semana = hoje - timedelta(days=hoje.weekday())
    fim_semana = inicio_semana + timedelta(days=6)
    inicio_semana_anterior = inicio_semana - timedelta(days=7)
    fim_semana_anterior = inicio_semana - timedelta(days=1)
    fim_proximos_14_dias = hoje + timedelta(days=13)
    mes_atual = hoje.strftime("%Y-%m")
    proximo_mes = _proximo_mes(mes_atual)

    membros = _obter_membros(dados)
    lancamentos = _lancamentos_validos(dados, membros)
    semana_atual = _somar_lancamentos(
        lancamentos,
        lambda item: inicio_semana <= item["data"] <= fim_semana,
    )
    semana_anterior = _somar_lancamentos(
        lancamentos,
        lambda item: inicio_semana_anterior
        <= item["data"]
        <= fim_semana_anterior,
    )
    resumo_mes_atual = _somar_lancamentos(
        lancamentos, lambda item: item["mes_referencia"] == mes_atual
    )
    resumo_proximo_mes = _somar_lancamentos(
        lancamentos, lambda item: item["mes_referencia"] == proximo_mes
    )
    proximos_14_dias = _somar_lancamentos(
        lancamentos,
        lambda item: (
            item["tipo"] == "despesa"
            and hoje <= item["data"] <= fim_proximos_14_dias
        ),
    )

    resumo_mes_atual.update({
        "renda_por_membro": _renda_por_membro(dados, mes_atual, membros),
        "meta_despesa_total": _meta_despesa_mes(dados, mes_atual),
        "orcamentos": _orcamentos_mes(
            dados, membros, resumo_mes_atual
        ),
    })
    resumo_proximo_mes.update({
        "renda_por_membro": _renda_por_membro(dados, proximo_mes, membros),
        "meta_despesa_total": _meta_despesa_mes(dados, proximo_mes),
        "orcamentos": _orcamentos_mes(
            dados, membros, resumo_proximo_mes
        ),
        "antecipacao_acerto": _antecipacao_proximo_mes(
            dados, proximo_mes, membros
        ),
    })
    proximos_14_dias = {
        "inicio": hoje.isoformat(),
        "fim": fim_proximos_14_dias.isoformat(),
        "quantidade_despesas": proximos_14_dias["quantidade_despesas"],
        "total_despesas": proximos_14_dias["total_despesas"],
        "por_categoria": proximos_14_dias["por_categoria"],
        "por_pessoa": proximos_14_dias["por_pessoa"],
        "por_pagador": proximos_14_dias["por_pagador"],
    }

    resumo = {
        "schema_version": 1,
        "gerado_em": agora_recife.isoformat(timespec="seconds"),
        "periodos": {
            "semana_atual": {
                "inicio": inicio_semana.isoformat(),
                "fim": fim_semana.isoformat(),
            },
            "semana_anterior": {
                "inicio": inicio_semana_anterior.isoformat(),
                "fim": fim_semana_anterior.isoformat(),
            },
            "mes_atual": mes_atual,
            "proximo_mes": proximo_mes,
        },
        "semana_atual": semana_atual,
        "semana_anterior": semana_anterior,
        "mes_atual": resumo_mes_atual,
        "proximo_mes": resumo_proximo_mes,
        "proximos_14_dias": proximos_14_dias,
        "acertos_pendentes": _acertos_pendentes(dados, membros),
    }
    return json.dumps(
        resumo,
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
    ).encode("utf-8")

import math
import uuid
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from src.utils import somar_meses


def _mes_data(mes_ref: str) -> date:
    if not isinstance(mes_ref, str):
        raise ValueError("O mês deve estar no formato YYYY-MM.")
    try:
        mes = datetime.strptime(mes_ref, "%Y-%m").date().replace(day=1)
    except ValueError as error:
        raise ValueError("O mês deve estar no formato YYYY-MM.") from error
    if mes.strftime("%Y-%m") != mes_ref:
        raise ValueError("O mês deve estar no formato YYYY-MM.")
    return mes


def _valor_positivo(valor: Any) -> float:
    try:
        resultado = float(valor)
    except (TypeError, ValueError) as error:
        raise ValueError("Informe um valor mensal numérico.") from error
    if not math.isfinite(resultado) or resultado <= 0:
        raise ValueError("O valor mensal precisa ser maior que zero.")
    return round(resultado, 2)


def _obter_recorrencia(dados: dict[str, Any], recorrencia_id: str) -> dict[str, Any]:
    recorrencias = dados.get("recorrencias", [])
    for recorrencia in recorrencias:
        if recorrencia.get("id") == recorrencia_id:
            return recorrencia
    raise ValueError("A recorrência selecionada não foi encontrada.")


def obter_valor_mensal(recorrencia: Mapping[str, Any], mes_ref: str) -> float:
    _mes_data(mes_ref)
    valor = _valor_positivo(recorrencia.get("valor_mensal"))
    alteracoes = recorrencia.get("alteracoes", [])
    if not isinstance(alteracoes, list):
        raise ValueError("O histórico de valores da recorrência está inválido.")

    alteracoes_validas = []
    for alteracao in alteracoes:
        if not isinstance(alteracao, Mapping):
            raise ValueError("Há um reajuste inválido nesta recorrência.")
        mes_alteracao = alteracao.get("mes_inicio")
        _mes_data(mes_alteracao)
        valor_alteracao = _valor_positivo(alteracao.get("valor_mensal"))
        if mes_alteracao <= mes_ref:
            alteracoes_validas.append((mes_alteracao, valor_alteracao))
    if alteracoes_validas:
        valor = max(alteracoes_validas, key=lambda item: item[0])[1]
    return valor


def criar_recorrencia(
    dados: dict[str, Any],
    *,
    descricao: str,
    valor_mensal: float,
    mes_inicio: str,
    quantidade_meses: int | None,
    forma_pagamento: str,
    categoria: str,
    pessoa: str,
    pagador: str,
    classificacao: str,
) -> dict[str, Any]:
    _mes_data(mes_inicio)
    valor = _valor_positivo(valor_mensal)
    if (
        quantidade_meses is not None
        and (
            isinstance(quantidade_meses, bool)
            or not isinstance(quantidade_meses, int)
            or quantidade_meses < 1
        )
    ):
        raise ValueError("A duração deve ser de pelo menos um mês.")

    descricao = descricao.strip()
    if not descricao:
        raise ValueError("Informe a descrição da cobrança recorrente.")
    if not categoria or not pessoa or not forma_pagamento:
        raise ValueError("Informe forma de pagamento, categoria e membro.")

    recorrencias = dados.setdefault("recorrencias", [])
    identidade = (
        descricao.casefold(),
        categoria,
        pessoa,
        forma_pagamento,
        round(valor * 100),
    )
    for existente in recorrencias:
        identidade_existente = (
            str(existente.get("descricao", "")).strip().casefold(),
            existente.get("categoria"),
            existente.get("pessoa"),
            existente.get("forma_pagamento"),
            round(float(existente.get("valor_mensal", 0.0)) * 100),
        )
        if identidade_existente != identidade:
            continue

        inicio_existente = _mes_data(existente.get("mes_inicio")).strftime(
            "%Y-%m"
        )
        fim_novo = (
            somar_meses(_mes_data(mes_inicio), quantidade_meses).strftime("%Y-%m")
            if quantidade_meses is not None else None
        )
        fim_existente = existente.get("cancelada_em")
        quantidade_existente = existente.get("quantidade_meses")
        if quantidade_existente is not None:
            fim_por_duracao = somar_meses(
                _mes_data(inicio_existente), quantidade_existente
            ).strftime("%Y-%m")
            if fim_existente is None or fim_por_duracao < fim_existente:
                fim_existente = fim_por_duracao

        intervalos_sobrepostos = (
            (fim_existente is None or mes_inicio < fim_existente)
            and (fim_novo is None or inicio_existente < fim_novo)
        )
        if intervalos_sobrepostos:
            raise ValueError(
                "Já existe uma cobrança recorrente igual em um ou mais meses."
            )

    recorrencia = {
        "id": str(uuid.uuid4()),
        "descricao": descricao,
        "valor_mensal": valor,
        "mes_inicio": mes_inicio,
        "quantidade_meses": quantidade_meses,
        "forma_pagamento": forma_pagamento,
        "categoria": categoria,
        "pessoa": pessoa,
        "pagador": pagador,
        "classificacao": classificacao,
        "pausas": [],
        "cancelada_em": None,
        "alteracoes": [],
    }
    recorrencias.append(recorrencia)
    return recorrencia


def pausar_recorrencia(
    dados: dict[str, Any], recorrencia_id: str, mes_inicio: str
) -> None:
    _mes_data(mes_inicio)
    if mes_inicio < date.today().strftime("%Y-%m"):
        raise ValueError("A pausa deve começar neste mês ou em um mês futuro.")
    recorrencia = _obter_recorrencia(dados, recorrencia_id)
    if recorrencia.get("cancelada_em"):
        raise ValueError("Uma recorrência cancelada não pode ser pausada.")
    pausas = recorrencia.setdefault("pausas", [])
    if not isinstance(pausas, list):
        raise ValueError("O histórico de pausas da recorrência está inválido.")
    for pausa in pausas:
        if not isinstance(pausa, Mapping):
            raise ValueError("Há uma pausa inválida nesta recorrência.")
        inicio = pausa.get("inicio")
        fim = pausa.get("fim")
        _mes_data(inicio)
        if fim is None:
            raise ValueError("Esta recorrência já está pausada.")
        _mes_data(fim)
        if inicio <= mes_inicio < fim:
            raise ValueError("O mês escolhido já está dentro de uma pausa.")
    pausas.append({"inicio": mes_inicio, "fim": None})


def retomar_recorrencia(
    dados: dict[str, Any], recorrencia_id: str, mes_retomada: str
) -> None:
    _mes_data(mes_retomada)
    if mes_retomada < date.today().strftime("%Y-%m"):
        raise ValueError("A retomada deve ocorrer neste mês ou em um mês futuro.")
    recorrencia = _obter_recorrencia(dados, recorrencia_id)
    pausas = recorrencia.get("pausas", [])
    if not isinstance(pausas, list):
        raise ValueError("O histórico de pausas da recorrência está inválido.")
    abertas = [
        pausa for pausa in pausas
        if isinstance(pausa, Mapping) and pausa.get("fim") is None
    ]
    if not abertas:
        raise ValueError("Esta recorrência não está pausada.")
    pausa = abertas[-1]
    if mes_retomada <= pausa["inicio"]:
        raise ValueError("A retomada deve ocorrer depois do início da pausa.")
    pausa["fim"] = mes_retomada


def cancelar_recorrencia(
    dados: dict[str, Any], recorrencia_id: str, mes_cancelamento: str
) -> None:
    _mes_data(mes_cancelamento)
    if mes_cancelamento < date.today().strftime("%Y-%m"):
        raise ValueError(
            "O cancelamento deve começar neste mês ou em um mês futuro."
        )
    recorrencia = _obter_recorrencia(dados, recorrencia_id)
    if recorrencia.get("cancelada_em"):
        raise ValueError("Esta recorrência já foi cancelada.")
    recorrencia["cancelada_em"] = mes_cancelamento


def ajustar_valor_recorrencia(
    dados: dict[str, Any],
    recorrencia_id: str,
    mes_inicio: str,
    valor_mensal: float,
) -> None:
    _mes_data(mes_inicio)
    if mes_inicio < date.today().strftime("%Y-%m"):
        raise ValueError(
            "O reajuste deve começar neste mês ou em um mês futuro."
        )
    valor = _valor_positivo(valor_mensal)
    recorrencia = _obter_recorrencia(dados, recorrencia_id)
    if recorrencia.get("cancelada_em"):
        raise ValueError("Não é possível reajustar uma recorrência cancelada.")
    alteracoes = recorrencia.setdefault("alteracoes", [])
    if not isinstance(alteracoes, list):
        raise ValueError("O histórico de valores da recorrência está inválido.")
    if not all(isinstance(alteracao, Mapping) for alteracao in alteracoes):
        raise ValueError("Há um reajuste inválido nesta recorrência.")
    alteracoes_existentes = [
        alteracao for alteracao in alteracoes
        if alteracao.get("mes_inicio") != mes_inicio
    ]
    alteracoes_existentes.append(
        {"mes_inicio": mes_inicio, "valor_mensal": valor}
    )
    recorrencia["alteracoes"] = sorted(
        alteracoes_existentes, key=lambda alteracao: alteracao["mes_inicio"]
    )


def _mes_lancamento(lancamento: Mapping[str, Any]) -> str:
    mes_ref = lancamento.get("mes_referencia")
    if isinstance(mes_ref, str) and len(mes_ref) == 7:
        return mes_ref
    data_lancamento = lancamento.get("data")
    if isinstance(data_lancamento, str) and len(data_lancamento) >= 7:
        return data_lancamento[:7]
    return ""


def _mes_ativo(recorrencia: Mapping[str, Any], mes_ref: str) -> bool:
    mes_inicio = recorrencia["mes_inicio"]
    if mes_ref < mes_inicio:
        return False

    quantidade_meses = recorrencia.get("quantidade_meses")
    if quantidade_meses is not None:
        limite = somar_meses(_mes_data(mes_inicio), quantidade_meses).strftime(
            "%Y-%m"
        )
        if mes_ref >= limite:
            return False

    cancelada_em = recorrencia.get("cancelada_em")
    if cancelada_em:
        _mes_data(cancelada_em)
        if mes_ref >= cancelada_em:
            return False

    pausas = recorrencia.get("pausas", [])
    if not isinstance(pausas, list):
        raise ValueError("O histórico de pausas da recorrência está inválido.")
    for pausa in pausas:
        if not isinstance(pausa, Mapping):
            raise ValueError("Há uma pausa inválida nesta recorrência.")
        inicio = pausa.get("inicio")
        _mes_data(inicio)
        fim = pausa.get("fim")
        if fim is not None:
            _mes_data(fim)
        if inicio <= mes_ref and (fim is None or mes_ref < fim):
            return False
    return True


def _meses_a_gerar(
    recorrencia: Mapping[str, Any], mes_alvo: str
) -> list[str]:
    inicio = _mes_data(recorrencia["mes_inicio"])
    quantidade = recorrencia.get("quantidade_meses")
    if quantidade is not None:
        if isinstance(quantidade, bool) or not isinstance(quantidade, int) or quantidade < 1:
            raise ValueError("A duração salva da recorrência está inválida.")
        fim = somar_meses(inicio, quantidade - 1)
    else:
        alvo = _mes_data(mes_alvo)
        if alvo < inicio:
            return []
        fim = alvo

    meses = []
    mes = inicio
    while mes <= fim:
        meses.append(mes.strftime("%Y-%m"))
        mes = somar_meses(mes, 1)
    return meses


def _mesma_cobranca(
    lancamento: Mapping[str, Any],
    recorrencia: Mapping[str, Any],
    mes_ref: str,
) -> bool:
    return (
        _mes_lancamento(lancamento) == mes_ref
        and lancamento.get("tipo") == "despesa"
        and str(lancamento.get("descricao") or "—").strip().casefold()
        == str(recorrencia["descricao"]).strip().casefold()
        and lancamento.get("categoria") == recorrencia["categoria"]
        and lancamento.get("forma_pagamento") == recorrencia["forma_pagamento"]
        and lancamento.get("pessoa") == recorrencia["pessoa"]
        and lancamento.get("pagador", lancamento.get("pessoa"))
        == recorrencia.get("pagador", recorrencia.get("pessoa"))
    )


def sincronizar_recorrencias(
    dados: dict[str, Any], mes_alvo: str
) -> bool:
    _mes_data(mes_alvo)
    recorrencias = dados.get("recorrencias", [])
    lancamentos = dados.setdefault("lancamentos", [])
    if not isinstance(recorrencias, list) or not isinstance(lancamentos, list):
        raise ValueError("As recorrências ou os lançamentos estão em formato inválido.")

    mes_atual = date.today().strftime("%Y-%m")
    ocorrencias_esperadas = {}
    ids_recorrencias = set()
    for recorrencia in recorrencias:
        if not isinstance(recorrencia, Mapping):
            raise ValueError("Há uma recorrência em formato inválido.")
        recorrencia_id = recorrencia.get("id")
        if not recorrencia_id:
            raise ValueError("Uma recorrência não possui identificador.")
        if recorrencia_id in ids_recorrencias:
            raise ValueError("Há recorrências com identificadores duplicados.")
        ids_recorrencias.add(recorrencia_id)
        _mes_data(recorrencia.get("mes_inicio"))
        for mes_ref in _meses_a_gerar(recorrencia, mes_alvo):
            if _mes_ativo(recorrencia, mes_ref):
                ocorrencias_esperadas[(recorrencia_id, mes_ref)] = (
                    recorrencia,
                    obter_valor_mensal(recorrencia, mes_ref),
                )

    ocorrencias_existentes = {}
    lancamentos_restantes = []
    alterado = False
    for lancamento in lancamentos:
        recorrencia_id = lancamento.get("recorrencia_id")
        if not recorrencia_id:
            lancamentos_restantes.append(lancamento)
            continue

        mes_ref = _mes_lancamento(lancamento)
        chave = (recorrencia_id, mes_ref)
        recorrencia = next(
            (
                item for item in recorrencias
                if item.get("id") == recorrencia_id
            ),
            None,
        )
        if recorrencia is None:
            lancamentos_restantes.append(lancamento)
            continue

        if not _mes_ativo(recorrencia, mes_ref) and mes_ref >= mes_atual:
            alterado = True
            continue
        if chave in ocorrencias_existentes:
            if mes_ref >= mes_atual:
                alterado = True
                continue
        else:
            ocorrencias_existentes[chave] = lancamento

        esperado = ocorrencias_esperadas.get(chave)
        if esperado and mes_ref >= mes_atual:
            valor_esperado = esperado[1]
            if round(float(lancamento.get("valor", 0.0)) * 100) != round(
                valor_esperado * 100
            ):
                lancamento["valor"] = valor_esperado
                alterado = True
        lancamentos_restantes.append(lancamento)

    for (recorrencia_id, mes_ref), (recorrencia, valor) in (
        ocorrencias_esperadas.items()
    ):
        if (recorrencia_id, mes_ref) in ocorrencias_existentes:
            continue
        lancamento_existente = next(
            (
                lancamento for lancamento in lancamentos_restantes
                if _mesma_cobranca(lancamento, recorrencia, mes_ref)
            ),
            None,
        )
        if lancamento_existente:
            if (
                not lancamento_existente.get("recorrencia_id")
                and mes_ref >= mes_atual
            ):
                lancamento_existente["recorrencia_id"] = recorrencia_id
                lancamento_existente["eh_recorrencia"] = True
                lancamento_existente["classificacao"] = recorrencia[
                    "classificacao"
                ]
                if round(float(lancamento_existente["valor"]) * 100) != round(
                    valor * 100
                ):
                    lancamento_existente["valor"] = valor
                ocorrencias_existentes[(recorrencia_id, mes_ref)] = (
                    lancamento_existente
                )
                alterado = True
            continue

        lancamentos_restantes.append(
            {
                "id": str(uuid.uuid4()),
                "data": f"{mes_ref}-01",
                "tipo": "despesa",
                "valor": valor,
                "categoria": recorrencia["categoria"],
                "classificacao": recorrencia["classificacao"],
                "descricao": recorrencia["descricao"],
                "forma_pagamento": recorrencia["forma_pagamento"],
                "pessoa": recorrencia["pessoa"],
                "pagador": recorrencia["pagador"],
                "eh_parcela": False,
                "eh_recorrencia": True,
                "recorrencia_id": recorrencia_id,
                "mes_referencia": mes_ref,
                "antecipado": False,
                "antecipado_por": None,
            }
        )
        alterado = True

    if alterado:
        dados["lancamentos"] = lancamentos_restantes
    return alterado

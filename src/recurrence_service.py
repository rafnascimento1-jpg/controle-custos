import math
import uuid
from copy import deepcopy
from collections.abc import Mapping
from datetime import date, datetime
from typing import Any

from src.utils import somar_meses

MAX_MESES_FUTUROS = 120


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


def _texto_obrigatorio(valor: Any, campo: str) -> str:
    if not isinstance(valor, str) or not valor.strip():
        raise ValueError(f"Informe {campo}.")
    return valor.strip()


def _validar_quantidade_meses(quantidade_meses: Any) -> None:
    if (
        quantidade_meses is not None
        and (
            isinstance(quantidade_meses, bool)
            or not isinstance(quantidade_meses, int)
            or quantidade_meses < 1
        )
    ):
        raise ValueError("A duração deve ser de pelo menos um mês.")


def _obter_recorrencia(dados: dict[str, Any], recorrencia_id: str) -> dict[str, Any]:
    recorrencias = dados.get("recorrencias", [])
    for recorrencia in recorrencias:
        if recorrencia.get("id") == recorrencia_id:
            return recorrencia
    raise ValueError("A recorrência selecionada não foi encontrada.")


def _identidade_recorrencia(recorrencia: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        str(recorrencia.get("descricao", "")).strip().casefold(),
        recorrencia.get("categoria"),
        recorrencia.get("pessoa"),
        recorrencia.get("forma_pagamento"),
        round(_valor_positivo(recorrencia.get("valor_mensal")) * 100),
    )


def _fim_exclusivo_recorrencia(
    recorrencia: Mapping[str, Any],
) -> str | None:
    quantidade_meses = recorrencia.get("quantidade_meses")
    _validar_quantidade_meses(quantidade_meses)
    fim = None
    if quantidade_meses is not None:
        fim = somar_meses(
            _mes_data(recorrencia.get("mes_inicio")), quantidade_meses
        ).strftime("%Y-%m")

    cancelada_em = recorrencia.get("cancelada_em")
    if cancelada_em:
        _mes_data(cancelada_em)
        if fim is None or cancelada_em < fim:
            fim = cancelada_em
    return fim


def _validar_sobreposicao_recorrencia(
    recorrencias: list[dict[str, Any]],
    candidata: Mapping[str, Any],
    *,
    ignorar_id: str | None = None,
) -> None:
    identidade = _identidade_recorrencia(candidata)
    inicio_novo = candidata["mes_inicio"]
    fim_novo = _fim_exclusivo_recorrencia(candidata)

    for existente in recorrencias:
        if existente.get("id") == ignorar_id:
            continue
        if _identidade_recorrencia(existente) != identidade:
            continue

        inicio_existente = _mes_data(existente.get("mes_inicio")).strftime(
            "%Y-%m"
        )
        fim_existente = _fim_exclusivo_recorrencia(existente)
        intervalo_existente_nao_vazio = (
            fim_existente is None or inicio_existente < fim_existente
        )
        intervalos_sobrepostos = (
            intervalo_existente_nao_vazio
            and (fim_existente is None or inicio_novo < fim_existente)
            and (fim_novo is None or inicio_existente < fim_novo)
        )
        if intervalos_sobrepostos:
            raise ValueError(
                "Já existe uma cobrança recorrente igual em um ou mais meses."
            )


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
    _validar_quantidade_meses(quantidade_meses)
    descricao = _texto_obrigatorio(
        descricao, "a descrição da cobrança recorrente."
    )
    forma_pagamento = _texto_obrigatorio(
        forma_pagamento, "a forma de pagamento."
    )
    categoria = _texto_obrigatorio(categoria, "a categoria.")
    pessoa = _texto_obrigatorio(pessoa, "o membro.")
    pagador = _texto_obrigatorio(pagador, "o pagador.")
    classificacao = _texto_obrigatorio(classificacao, "a classificação.")

    recorrencias = dados.setdefault("recorrencias", [])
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
    _validar_sobreposicao_recorrencia(recorrencias, recorrencia)
    recorrencias.append(recorrencia)
    return recorrencia


def editar_recorrencia(
    dados: dict[str, Any],
    recorrencia_id: str,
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
    _validar_quantidade_meses(quantidade_meses)
    atualizada = {
        "descricao": _texto_obrigatorio(
            descricao, "a descrição da cobrança recorrente."
        ),
        "valor_mensal": _valor_positivo(valor_mensal),
        "mes_inicio": mes_inicio,
        "quantidade_meses": quantidade_meses,
        "forma_pagamento": _texto_obrigatorio(
            forma_pagamento, "a forma de pagamento."
        ),
        "categoria": _texto_obrigatorio(categoria, "a categoria."),
        "pessoa": _texto_obrigatorio(pessoa, "o membro."),
        "pagador": _texto_obrigatorio(pagador, "o pagador."),
        "classificacao": _texto_obrigatorio(
            classificacao, "a classificação."
        ),
    }

    recorrencia = _obter_recorrencia(dados, recorrencia_id)
    candidata = {**recorrencia, **atualizada}
    _validar_sobreposicao_recorrencia(
        dados.get("recorrencias", []),
        candidata,
        ignorar_id=recorrencia_id,
    )

    mes_efetivo_valor = max(
        date.today().replace(day=1),
        _mes_data(atualizada["mes_inicio"]),
    ).strftime("%Y-%m")
    valor_aplicado = obter_valor_mensal(recorrencia, mes_efetivo_valor)
    alteracoes = list(recorrencia.get("alteracoes", []))
    valor_base_anterior = _valor_positivo(recorrencia.get("valor_mensal"))
    if round(valor_base_anterior * 100) != round(
        atualizada["valor_mensal"] * 100
    ):
        mes_inicio_anterior = _mes_data(recorrencia["mes_inicio"]).strftime(
            "%Y-%m"
        )
        if (
            mes_inicio_anterior < mes_efetivo_valor
            and not any(
                alteracao["mes_inicio"] <= mes_inicio_anterior
                for alteracao in alteracoes
            )
        ):
            alteracoes.append(
                {
                    "mes_inicio": mes_inicio_anterior,
                    "valor_mensal": valor_base_anterior,
                }
            )

        if round(valor_aplicado * 100) != round(
            atualizada["valor_mensal"] * 100
        ):
            alteracoes = [
                alteracao for alteracao in alteracoes
                if alteracao["mes_inicio"] < mes_efetivo_valor
            ]
            alteracoes.append(
                {
                    "mes_inicio": mes_efetivo_valor,
                    "valor_mensal": atualizada["valor_mensal"],
                }
            )
        atualizada["alteracoes"] = sorted(
            alteracoes, key=lambda alteracao: alteracao["mes_inicio"]
        )

    recorrencia.update(atualizada)
    return recorrencia


def excluir_recorrencia(
    dados: dict[str, Any],
    recorrencia_id: str,
    remover_lancamentos_futuros: bool = True,
    remover_lancamentos_passados: bool = False,
) -> None:
    if not isinstance(remover_lancamentos_futuros, bool) or not isinstance(
        remover_lancamentos_passados, bool
    ):
        raise ValueError("As opções de remoção dos lançamentos são inválidas.")

    recorrencia = _obter_recorrencia(dados, recorrencia_id)
    mes_atual = date.today().strftime("%Y-%m")
    dados["recorrencias"].remove(recorrencia)

    lancamentos_restantes = []
    for lancamento in dados.get("lancamentos", []):
        if lancamento.get("recorrencia_id") != recorrencia_id:
            lancamentos_restantes.append(lancamento)
            continue

        mes_lancamento = _mes_lancamento(lancamento)
        try:
            _mes_data(mes_lancamento)
        except ValueError:
            mes_lancamento = ""

        remover = (
            mes_lancamento >= mes_atual
            and remover_lancamentos_futuros
        ) or (
            bool(mes_lancamento)
            and mes_lancamento < mes_atual
            and remover_lancamentos_passados
        )
        if remover:
            continue

        lancamento.pop("recorrencia_id", None)
        lancamento.pop("eh_recorrencia", None)
        lancamentos_restantes.append(lancamento)

    dados["lancamentos"] = lancamentos_restantes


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


def _chave_cobranca(lancamento: Mapping[str, Any]) -> tuple[Any, ...]:
    return (
        _mes_lancamento(lancamento),
        lancamento.get("tipo"),
        str(lancamento.get("descricao") or "—").strip().casefold(),
        lancamento.get("categoria"),
        lancamento.get("forma_pagamento"),
        lancamento.get("pessoa"),
        lancamento.get("pagador", lancamento.get("pessoa")),
    )


def _chave_cobranca_recorrencia(
    recorrencia: Mapping[str, Any], mes_ref: str
) -> tuple[Any, ...]:
    return (
        mes_ref,
        "despesa",
        str(recorrencia["descricao"]).strip().casefold(),
        recorrencia["categoria"],
        recorrencia["forma_pagamento"],
        recorrencia["pessoa"],
        recorrencia.get("pagador", recorrencia.get("pessoa")),
    )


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


def sincronizar_recorrencias(
    dados: dict[str, Any], mes_alvo: str
) -> bool:
    mes_alvo_data = _mes_data(mes_alvo)
    mes_atual_data = date.today().replace(day=1)
    mes_limite_futuro = somar_meses(
        mes_atual_data, MAX_MESES_FUTUROS
    )
    if mes_alvo_data > mes_limite_futuro:
        raise ValueError(
            "O mês escolhido ultrapassa o limite de "
            f"{MAX_MESES_FUTUROS} meses no futuro "
            f"({mes_limite_futuro.strftime('%Y-%m')})."
        )

    recorrencias = dados.get("recorrencias", [])
    lancamentos = deepcopy(dados.setdefault("lancamentos", []))
    if not isinstance(recorrencias, list) or not isinstance(lancamentos, list):
        raise ValueError("As recorrências ou os lançamentos estão em formato inválido.")

    mes_atual = date.today().strftime("%Y-%m")
    ocorrencias_esperadas = {}
    ids_recorrencias = set()
    recorrencias_por_id = {}
    for recorrencia in recorrencias:
        if not isinstance(recorrencia, Mapping):
            raise ValueError("Há uma recorrência em formato inválido.")
        recorrencia_id = recorrencia.get("id")
        if not recorrencia_id:
            raise ValueError("Uma recorrência não possui identificador.")
        if recorrencia_id in ids_recorrencias:
            raise ValueError("Há recorrências com identificadores duplicados.")
        ids_recorrencias.add(recorrencia_id)
        recorrencias_por_id[recorrencia_id] = recorrencia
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
        recorrencia = recorrencias_por_id.get(recorrencia_id)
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
            recorrencia_esperada, valor_esperado = esperado
            campos_esperados = {
                "descricao": recorrencia_esperada["descricao"],
                "categoria": recorrencia_esperada["categoria"],
                "forma_pagamento": recorrencia_esperada["forma_pagamento"],
                "pessoa": recorrencia_esperada["pessoa"],
                "pagador": recorrencia_esperada["pagador"],
                "classificacao": recorrencia_esperada["classificacao"],
                "eh_recorrencia": True,
            }
            for campo, valor_campo in campos_esperados.items():
                if lancamento.get(campo) != valor_campo:
                    lancamento[campo] = valor_campo
                    alterado = True
            if round(float(lancamento.get("valor", 0.0)) * 100) != round(
                valor_esperado * 100
            ):
                lancamento["valor"] = valor_esperado
                alterado = True
        lancamentos_restantes.append(lancamento)

    lancamentos_por_cobranca = {}
    for lancamento in lancamentos_restantes:
        lancamentos_por_cobranca.setdefault(
            _chave_cobranca(lancamento), lancamento
        )

    for (recorrencia_id, mes_ref), (recorrencia, valor) in (
        ocorrencias_esperadas.items()
    ):
        if (recorrencia_id, mes_ref) in ocorrencias_existentes:
            continue
        chave_cobranca = _chave_cobranca_recorrencia(
            recorrencia, mes_ref
        )
        lancamento_existente = lancamentos_por_cobranca.get(chave_cobranca)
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

        lancamento_novo = {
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
        lancamentos_restantes.append(lancamento_novo)
        lancamentos_por_cobranca[chave_cobranca] = lancamento_novo
        ocorrencias_existentes[(recorrencia_id, mes_ref)] = lancamento_novo
        alterado = True

    if alterado:
        dados["lancamentos"] = lancamentos_restantes
    return alterado

import copy
import json
import math
from collections.abc import Mapping
from datetime import date, datetime, timezone
from io import BytesIO
from typing import Any

import pandas as pd


def _validate_month(month: str) -> None:
    try:
        parsed_month = datetime.strptime(month, "%Y-%m")
    except (TypeError, ValueError) as error:
        raise ValueError("O mês deve estar no formato YYYY-MM.") from error
    if parsed_month.strftime("%Y-%m") != month:
        raise ValueError("O mês deve estar no formato YYYY-MM.")


def _is_valid_month(month: Any) -> bool:
    if not isinstance(month, str):
        return False
    try:
        parsed_month = datetime.strptime(month, "%Y-%m")
    except ValueError:
        return False
    return parsed_month.strftime("%Y-%m") == month


def _month_from_transaction(transaction: Mapping[str, Any]) -> str:
    month_reference = transaction.get("mes_referencia")
    if month_reference:
        return str(month_reference)

    transaction_date = transaction.get("data")
    if isinstance(transaction_date, datetime):
        return transaction_date.strftime("%Y-%m")
    if isinstance(transaction_date, date):
        return transaction_date.strftime("%Y-%m")
    if isinstance(transaction_date, str):
        try:
            return date.fromisoformat(transaction_date[:10]).strftime("%Y-%m")
        except ValueError:
            return ""
    return ""


def _collect_transactions(data: Mapping[str, Any], month: str) -> list[dict[str, Any]]:
    return [
        copy.deepcopy(dict(transaction))
        for transaction in data.get("lancamentos", [])
        if isinstance(transaction, Mapping)
        and _month_from_transaction(transaction) == month
    ]


def _collect_income(data: Mapping[str, Any], month: str) -> dict[str, Any]:
    income_by_month = data.get("rendas", {})
    income = income_by_month.get(month, {}) if isinstance(income_by_month, Mapping) else {}
    return copy.deepcopy(dict(income)) if isinstance(income, Mapping) else {}


def _resolve_month_target(
    data: Mapping[str, Any], month: str, category: str
) -> float:
    targets = data.get("metas", {})
    if not isinstance(targets, Mapping):
        targets = {}

    target_for_month = targets.get(month, {})
    if isinstance(target_for_month, Mapping) and category in target_for_month:
        return float(target_for_month[category])

    prior_months = sorted(
        target_month
        for target_month, values in targets.items()
        if _is_valid_month(target_month)
        and target_month < month
        and isinstance(values, Mapping)
        and category in values
    )
    if prior_months:
        return float(targets[prior_months[-1]][category])

    if category == "despesa_total":
        return float(data.get("meta_mensal", 0.0))
    base_budgets = data.get("orcamentos", {})
    return float(base_budgets.get(category, 0.0)) if isinstance(
        base_budgets, Mapping
    ) else 0.0


def _collect_month_targets(
    data: Mapping[str, Any], month: str
) -> dict[str, Any]:
    targets = data.get("metas", {})
    explicit_targets = targets.get(month, {}) if isinstance(targets, Mapping) else {}
    categories = data.get("categorias", [])
    if not isinstance(categories, list):
        categories = []

    return {
        "metas_explicitas_mes": copy.deepcopy(
            dict(explicit_targets) if isinstance(explicit_targets, Mapping) else {}
        ),
        "meta_total_despesas_aplicavel": _resolve_month_target(
            data, month, "despesa_total"
        ),
        "orcamentos_categoria_aplicaveis": {
            str(category): _resolve_month_target(data, month, str(category))
            for category in categories
        },
    }


def _collect_settlements(data: Mapping[str, Any], month: str) -> list[dict[str, Any]]:
    return [
        copy.deepcopy(dict(settlement))
        for settlement in data.get("acertos", [])
        if isinstance(settlement, Mapping) and settlement.get("mes") == month
    ]


def _collect_obligations(data: Mapping[str, Any]) -> dict[str, list[dict[str, Any]]]:
    obligations: dict[str, list[dict[str, Any]]] = {}
    for collection in ("contratos", "dividas", "financiamentos"):
        records = data.get(collection, [])
        obligations[collection] = [
            copy.deepcopy(dict(record))
            for record in records
            if isinstance(record, Mapping)
        ]
    return obligations


def collect_monthly_export(
    data: Mapping[str, Any], month: str
) -> dict[str, Any]:
    _validate_month(month)
    if not isinstance(data, Mapping):
        raise ValueError("Os dados do workspace não estão em um formato válido.")

    transactions = _collect_transactions(data, month)
    income = _collect_income(data, month)
    settlements = _collect_settlements(data, month)

    totals_by_type: dict[str, float] = {}
    for index, transaction in enumerate(transactions, start=1):
        transaction_type = str(transaction.get("tipo") or "Não informado")
        try:
            amount = float(transaction.get("valor", 0.0) or 0.0)
        except (TypeError, ValueError) as error:
            raise ValueError(
                f"O valor do lançamento {index} não é numérico."
            ) from error
        if not math.isfinite(amount):
            raise ValueError(f"O valor do lançamento {index} não é finito.")
        totals_by_type[transaction_type] = (
            totals_by_type.get(transaction_type, 0.0) + amount
        )

    try:
        total_income = sum(float(value or 0.0) for value in income.values())
        pending_settlements = sum(
            float(settlement.get("valor", 0.0) or 0.0)
            for settlement in settlements
            if settlement.get("status") == "Pendente"
        )
    except (TypeError, ValueError) as error:
        raise ValueError(
            "Há valores de renda ou acerto não numéricos no mês selecionado."
        ) from error

    members = data.get("membros", [])
    export_data = {
        "metadata": {
            "schema_version": 1,
            "mes_referencia": month,
            "gerado_em_utc": datetime.now(timezone.utc).isoformat(),
        },
        "resumo": {
            "quantidade_lancamentos": len(transactions),
            "valores_lancamentos_por_tipo": totals_by_type,
            "renda_cadastrada_total": total_income,
            "quantidade_acertos": len(settlements),
            "total_acertos_pendentes": pending_settlements,
        },
        "lancamentos": transactions,
        "rendas": income,
        "metas_orcamentos": _collect_month_targets(data, month),
        "acertos": settlements,
        "obrigacoes_snapshot": _collect_obligations(data),
        "configuracao": {
            "membros": copy.deepcopy(members),
            "modo_divisao_padrao": data.get("modo_divisao_padrao", "50/50"),
            "porcentagem_manual_p1": data.get("porcentagem_manual_p1", 50.0),
        },
    }
    return export_data


def monthly_export_json(export_data: Mapping[str, Any]) -> bytes:
    return json.dumps(
        export_data,
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
    ).encode("utf-8")


def _excel_value(value: Any) -> Any:
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(value, ensure_ascii=False, allow_nan=False)
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def _records_frame(
    records: list[Mapping[str, Any]], empty_columns: list[str]
) -> pd.DataFrame:
    rows = [
        {str(key): _excel_value(value) for key, value in record.items()}
        for record in records
    ]
    return pd.DataFrame(rows, columns=empty_columns if not rows else None)


def monthly_export_xlsx(export_data: Mapping[str, Any]) -> bytes:
    output = BytesIO()
    summary = export_data["resumo"]
    month = export_data["metadata"]["mes_referencia"]

    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"Indicador": "Mês de referência", "Valor": month},
                {
                    "Indicador": "Quantidade de lançamentos",
                    "Valor": summary["quantidade_lancamentos"],
                },
                {
                    "Indicador": "Valores de lançamentos por tipo",
                    "Valor": _excel_value(summary["valores_lancamentos_por_tipo"]),
                },
                {
                    "Indicador": "Renda cadastrada total",
                    "Valor": summary["renda_cadastrada_total"],
                },
                {
                    "Indicador": "Quantidade de acertos",
                    "Valor": summary["quantidade_acertos"],
                },
                {
                    "Indicador": "Total de acertos pendentes",
                    "Valor": summary["total_acertos_pendentes"],
                },
            ]
        ).to_excel(writer, sheet_name="Resumo", index=False)
        _records_frame(
            export_data["lancamentos"],
            [
                "id", "data", "tipo", "valor", "categoria", "descricao",
                "forma_pagamento", "pessoa", "eh_parcela", "mes_referencia",
                "pagador", "classificacao", "antecipado", "antecipado_por",
            ],
        ).to_excel(
            writer, sheet_name="Lancamentos", index=False
        )
        pd.DataFrame(
            [
                {"Membro": member, "Valor": _excel_value(amount)}
                for member, amount in export_data["rendas"].items()
            ],
            columns=["Membro", "Valor"],
        ).to_excel(writer, sheet_name="Rendas", index=False)

        targets = export_data["metas_orcamentos"]
        target_rows = [
            {
                "Categoria": "Despesas (total)",
                "Valor aplicável": targets["meta_total_despesas_aplicavel"],
                "Meta explícita no mês": targets["metas_explicitas_mes"].get(
                    "despesa_total"
                ),
            }
        ]
        target_rows.extend(
            {
                "Categoria": category,
                "Valor aplicável": amount,
                "Meta explícita no mês": targets["metas_explicitas_mes"].get(
                    category
                ),
            }
            for category, amount in targets[
                "orcamentos_categoria_aplicaveis"
            ].items()
        )
        pd.DataFrame(target_rows).to_excel(
            writer, sheet_name="Metas e orçamentos", index=False
        )
        _records_frame(
            export_data["acertos"],
            [
                "id", "mes", "devedor", "credor", "valor", "status",
                "data_registro", "data_pagamento", "observacao",
            ],
        ).to_excel(
            writer, sheet_name="Acertos", index=False
        )

        obligation_rows = [
            {"Tipo": collection, **record}
            for collection, records in export_data[
                "obrigacoes_snapshot"
            ].items()
            for record in records
        ]
        _records_frame(
            obligation_rows,
            [
                "Tipo", "id", "empresa", "objeto", "valor", "vencimento",
                "antecedencia_dias", "observacoes", "pessoa", "valor_total",
                "valor_parcela", "prazo", "pagas", "amortizacao_extra",
                "recebidas", "observacao",
            ],
        ).to_excel(
            writer, sheet_name="Obrigações", index=False
        )
        pd.DataFrame(
            [
                {"Parâmetro": "Membros", "Valor": _excel_value(
                    export_data["configuracao"]["membros"]
                )},
                {
                    "Parâmetro": "Modo de divisão padrão",
                    "Valor": _excel_value(
                        export_data["configuracao"]["modo_divisao_padrao"]
                    ),
                },
                {
                    "Parâmetro": "Porcentagem manual da pessoa 1",
                    "Valor": export_data["configuracao"][
                        "porcentagem_manual_p1"
                    ],
                },
            ]
        ).to_excel(writer, sheet_name="Configuração", index=False)

    return output.getvalue()

import json
from collections.abc import Mapping
from datetime import date, datetime
from io import BytesIO
from typing import Any

import pandas as pd

from src.monthly_export import collect_monthly_export


def _json_default(value: Any) -> str:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    raise TypeError(f"Tipo não serializável no backup: {type(value).__name__}")


def gerar_json_backup_completo(dados: Mapping[str, Any]) -> bytes:
    if not isinstance(dados, Mapping):
        raise ValueError("Os dados do workspace não estão em um formato válido.")
    return json.dumps(
        dict(dados),
        ensure_ascii=False,
        indent=2,
        allow_nan=False,
        default=_json_default,
    ).encode("utf-8")


def _valor_excel(value: Any) -> Any:
    if isinstance(value, (dict, list, tuple)):
        value = json.dumps(
            value,
            ensure_ascii=False,
            allow_nan=False,
            default=_json_default,
        )
    elif isinstance(value, (date, datetime)):
        value = value.isoformat()
    if isinstance(value, str) and value.lstrip().startswith(("=", "+", "-", "@")):
        return f"'{value}"
    return value


def _registros_df(
    records: list[Mapping[str, Any]], colunas_vazias: list[str]
) -> pd.DataFrame:
    rows = [
        {str(key): _valor_excel(value) for key, value in record.items()}
        for record in records
    ]
    return pd.DataFrame(rows, columns=colunas_vazias if not rows else None)


def gerar_excel_backup_mensal(
    dados: Mapping[str, Any], mes_ref: str
) -> bytes:
    export = collect_monthly_export(dados, mes_ref)
    resumo = export["resumo"]
    totais = resumo["valores_lancamentos_por_tipo"]
    metas = export["metas_orcamentos"]
    renda_rows = [
        {"Pessoa": _valor_excel(pessoa), "Valor": _valor_excel(valor)}
        for pessoa, valor in export["rendas"].items()
    ]
    metas_rows = [
        {
            "Categoria": _valor_excel("Despesas (total)"),
            "Meta aplicável": metas["meta_total_despesas_aplicavel"],
            "Meta explícita no mês": metas["metas_explicitas_mes"].get(
                "despesa_total"
            ),
        },
        *[
            {
                "Categoria": _valor_excel(categoria),
                "Meta aplicável": valor,
                "Meta explícita no mês": metas["metas_explicitas_mes"].get(
                    categoria
                ),
            }
            for categoria, valor in metas[
                "orcamentos_categoria_aplicaveis"
            ].items()
        ],
    ]

    output = BytesIO()
    with pd.ExcelWriter(output, engine="openpyxl") as writer:
        pd.DataFrame(
            [
                {"Indicador": "Mês de referência", "Valor": mes_ref},
                {
                    "Indicador": "Quantidade de lançamentos",
                    "Valor": resumo["quantidade_lancamentos"],
                },
                {
                    "Indicador": "Total de despesas",
                    "Valor": totais.get("despesa", 0.0),
                },
                {
                    "Indicador": "Total de receitas",
                    "Valor": totais.get("receita", 0.0),
                },
                {
                    "Indicador": "Renda cadastrada total",
                    "Valor": resumo["renda_cadastrada_total"],
                },
                {
                    "Indicador": "Quantidade de acertos",
                    "Valor": resumo["quantidade_acertos"],
                },
                {
                    "Indicador": "Total de acertos pendentes",
                    "Valor": resumo["total_acertos_pendentes"],
                },
            ]
        ).to_excel(writer, sheet_name="Resumo_Mensal", index=False)
        _registros_df(
            export["lancamentos"],
            [
                "id", "data", "tipo", "valor", "categoria", "descricao",
                "forma_pagamento", "pessoa", "eh_parcela", "mes_referencia",
                "pagador", "classificacao", "antecipado", "antecipado_por",
            ],
        ).to_excel(writer, sheet_name="Lancamentos", index=False)
        pd.DataFrame(renda_rows, columns=["Pessoa", "Valor"]).to_excel(
            writer, sheet_name="Rendas", index=False
        )
        pd.DataFrame(metas_rows).to_excel(
            writer, sheet_name="Orcamentos_Metas", index=False
        )
        _registros_df(
            export["acertos"],
            [
                "id", "mes", "devedor", "credor", "valor", "status",
                "data_registro", "data_pagamento", "observacao",
            ],
        ).to_excel(writer, sheet_name="Acertos", index=False)

        nomes_abas = {
            "contratos": "Contratos",
            "financiamentos": "Financiamentos",
            "dividas": "Emprestimos",
        }
        for colecao, nome_aba in nomes_abas.items():
            registros = export["obrigacoes_snapshot"][colecao]
            if registros:
                _registros_df(registros, []).to_excel(
                    writer, sheet_name=nome_aba, index=False
                )

    return output.getvalue()

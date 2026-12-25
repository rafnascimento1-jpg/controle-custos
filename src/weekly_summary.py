"""Resumo semanal somente leitura, com agregados e sem descrições individuais.

Este módulo é puro (somente biblioteca padrão) para poder rodar fora do
Streamlit, por exemplo em um workflow agendado, e ser testado com dados
sintéticos. Ele nunca recebe credenciais: quem chama entrega o dicionário do
workspace já descriptografado em memória.
"""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Mapping
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

MARKER_PREFIX = "controle-custos:resumo-semanal"


def week_containing(day: date) -> tuple[date, date]:
    """Retorna (segunda, domingo) da semana que contém ``day``."""
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


def previous_week(today: date) -> tuple[date, date]:
    """Retorna a semana completa anterior (segunda a domingo)."""
    this_monday, _ = week_containing(today)
    start = this_monday - timedelta(days=7)
    return start, start + timedelta(days=6)


def issue_marker(week_start: date) -> str:
    return f"<!-- {MARKER_PREFIX}:{week_start.isoformat()} -->"


def issue_title(week_start: date, week_end: date) -> str:
    return (
        "Resumo semanal — "
        f"{week_start.strftime('%d/%m/%Y')} a {week_end.strftime('%d/%m/%Y')}"
    )


def find_existing_issue(
    issues: list[Mapping[str, Any]], title: str, marker: str
) -> Mapping[str, Any] | None:
    """Localiza a issue da semana para a publicação ser idempotente.

    Aceita o marcador oculto no corpo ou, como reserva, o título exato.
    Pull requests (que a API de issues também lista) são ignorados.
    """
    for issue in issues:
        if not isinstance(issue, Mapping) or "pull_request" in issue:
            continue
        body = issue.get("body") or ""
        if marker in body or issue.get("title") == title:
            return issue
    return None


def _parse_date(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip()[:10])
        except ValueError:
            return None
    return None


def _parse_month_start(value: Any) -> date | None:
    if not isinstance(value, str):
        return None
    try:
        parsed = datetime.strptime(value.strip(), "%Y-%m").date()
    except ValueError:
        return None
    if parsed.strftime("%Y-%m") != value.strip():
        return None
    return parsed.replace(day=1)


def effective_date(lancamento: Mapping[str, Any]) -> date | None:
    """Data em que o lançamento pesa no resumo semanal.

    O app grava compras no crédito, parcelas e recorrências com
    ``mes_referencia`` futuro: elas pesam na fatura daquele mês, não na
    semana da compra. Por isso a data efetiva é a maior entre ``data`` e o
    primeiro dia de ``mes_referencia``. Nos demais casos, é a própria
    ``data``.
    """
    data = _parse_date(lancamento.get("data"))
    if data is None:
        return None
    mes_inicio = _parse_month_start(lancamento.get("mes_referencia"))
    if mes_inicio is not None and mes_inicio > data:
        return mes_inicio
    return data


def _parse_amount(value: Any) -> Decimal | None:
    if isinstance(value, bool):
        return None
    try:
        amount = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(amount) or amount <= 0:
        return None
    return Decimal(str(amount))


def _label(value: Any, fallback: str) -> str:
    if isinstance(value, str) and value.strip():
        return value.strip()
    return fallback


def _records(dados: Mapping[str, Any], field: str) -> list[Mapping[str, Any]]:
    records = dados.get(field, [])
    if not isinstance(records, list):
        return []
    return [record for record in records if isinstance(record, Mapping)]


def _week_totals(
    lancamentos: list[Mapping[str, Any]], start: date, end: date
) -> dict[str, Any]:
    receitas = Decimal("0")
    despesas = Decimal("0")
    count = 0
    categorias_despesa: defaultdict[str, Decimal] = defaultdict(Decimal)
    categorias_receita: defaultdict[str, Decimal] = defaultdict(Decimal)
    membros_despesa: defaultdict[str, Decimal] = defaultdict(Decimal)
    membros_receita: defaultdict[str, Decimal] = defaultdict(Decimal)

    for lancamento in lancamentos:
        when = effective_date(lancamento)
        if when is None or not (start <= when <= end):
            continue
        amount = _parse_amount(lancamento.get("valor"))
        tipo = str(lancamento.get("tipo") or "").strip().casefold()
        if amount is None or tipo not in {"despesa", "receita"}:
            continue
        count += 1
        categoria = _label(lancamento.get("categoria"), "Sem categoria")
        pessoa = _label(lancamento.get("pessoa"), "Não informado")
        if tipo == "despesa":
            despesas += amount
            categorias_despesa[categoria] += amount
            membros_despesa[pessoa] += amount
        else:
            receitas += amount
            categorias_receita[categoria] += amount
            membros_receita[pessoa] += amount

    return {
        "receitas": receitas,
        "despesas": despesas,
        "saldo": receitas - despesas,
        "quantidade_lancamentos": count,
        "despesas_por_categoria": dict(categorias_despesa),
        "receitas_por_categoria": dict(categorias_receita),
        "despesas_por_membro": dict(membros_despesa),
        "receitas_por_membro": dict(membros_receita),
    }


def _count_invalid_lancamentos(lancamentos: list[Mapping[str, Any]]) -> int:
    invalid = 0
    for lancamento in lancamentos:
        tipo = str(lancamento.get("tipo") or "").strip().casefold()
        if (
            effective_date(lancamento) is None
            or _parse_amount(lancamento.get("valor")) is None
            or tipo not in {"despesa", "receita"}
        ):
            invalid += 1
    return invalid


def _active_installments(
    records: list[Mapping[str, Any]], paid_field: str
) -> tuple[int, Decimal]:
    """Conta financiamentos/dívidas em aberto e soma a parcela mensal.

    Esses cadastros não têm dia de vencimento no app, então não dá para
    afirmar que vencem nos próximos 7 dias; o resumo mostra o compromisso
    mensal em aberto, separado das obrigações com data.
    """
    count = 0
    monthly = Decimal("0")
    for record in records:
        try:
            prazo = int(record.get("prazo"))
            pagas = int(record.get(paid_field))
        except (TypeError, ValueError):
            continue
        if prazo <= 0 or pagas >= prazo:
            continue
        count += 1
        parcela = _parse_amount(record.get("valor_parcela"))
        if parcela is not None:
            monthly += parcela
    return count, monthly


def build_weekly_summary(
    dados: Mapping[str, Any], week_start: date
) -> dict[str, Any]:
    """Agrega a semana que começa em ``week_start`` (uma segunda-feira)."""
    if week_start.weekday() != 0:
        week_start, _ = week_containing(week_start)
    week_end = week_start + timedelta(days=6)
    prior_start = week_start - timedelta(days=7)
    prior_end = week_start - timedelta(days=1)
    upcoming_start = week_end + timedelta(days=1)
    upcoming_end = upcoming_start + timedelta(days=6)

    if not isinstance(dados, Mapping):
        dados = {}
    lancamentos = _records(dados, "lancamentos")
    current = _week_totals(lancamentos, week_start, week_end)
    prior = _week_totals(lancamentos, prior_start, prior_end)

    contratos_vencendo = 0
    contratos_total = Decimal("0")
    for contrato in _records(dados, "contratos"):
        vencimento = _parse_date(contrato.get("vencimento"))
        if vencimento is not None and upcoming_start <= vencimento <= upcoming_end:
            contratos_vencendo += 1
            valor = _parse_amount(contrato.get("valor"))
            if valor is not None:
                contratos_total += valor

    futuros = _week_totals(lancamentos, upcoming_start, upcoming_end)
    financiamentos_ativos, financiamentos_parcela = _active_installments(
        _records(dados, "financiamentos"), "pagas"
    )
    dividas_ativas, dividas_parcela = _active_installments(
        _records(dados, "dividas"), "recebidas"
    )

    acertos_pendentes = 0
    acertos_total = Decimal("0")
    for acerto in _records(dados, "acertos"):
        if str(acerto.get("status") or "").strip().casefold() != "pendente":
            continue
        acertos_pendentes += 1
        valor = _parse_amount(acerto.get("valor"))
        if valor is not None:
            acertos_total += valor

    return {
        "semana_inicio": week_start,
        "semana_fim": week_end,
        "atual": current,
        "anterior": {
            "receitas": prior["receitas"],
            "despesas": prior["despesas"],
            "saldo": prior["saldo"],
            "quantidade_lancamentos": prior["quantidade_lancamentos"],
        },
        "proximos_7_dias": {
            "inicio": upcoming_start,
            "fim": upcoming_end,
            "contratos_vencendo": contratos_vencendo,
            "contratos_total": contratos_total,
            "lancamentos_cadastrados": futuros["quantidade_lancamentos"],
            "despesas_cadastradas": futuros["despesas"],
            "receitas_cadastradas": futuros["receitas"],
        },
        "compromissos_mensais": {
            "financiamentos_ativos": financiamentos_ativos,
            "financiamentos_parcela_mensal": financiamentos_parcela,
            "dividas_ativas": dividas_ativas,
            "dividas_parcela_mensal": dividas_parcela,
        },
        "acertos_pendentes": {
            "quantidade": acertos_pendentes,
            "total": acertos_total,
        },
        "lancamentos_ignorados": _count_invalid_lancamentos(lancamentos),
    }


def _money(value: Decimal) -> str:
    sign = "-" if value < 0 else ""
    formatted = f"{abs(value):,.2f}".replace(",", "X").replace(".", ",")
    return f"{sign}R$ {formatted.replace('X', '.')}"


def _delta(current: Decimal, prior: Decimal) -> str:
    diff = current - prior
    sign = "+" if diff > 0 else ""
    text = f"{sign}{_money(diff)} vs. semana anterior"
    if prior != 0:
        percent = (diff / abs(prior)) * 100
        text += f" ({percent:+.1f}%)".replace(".", ",")
    return text


def _escape(value: str) -> str:
    return value.replace("|", "\\|").replace("\n", " ").strip()


def _table(title: str, values: Mapping[str, Decimal]) -> list[str]:
    if not values:
        return []
    lines = [f"### {title}", "", "| Item | Total |", "|---|---:|"]
    for name, total in sorted(values.items(), key=lambda item: -item[1]):
        lines.append(f"| {_escape(name)} | {_money(total)} |")
    lines.append("")
    return lines


def render_markdown(summary: Mapping[str, Any]) -> str:
    start: date = summary["semana_inicio"]
    end: date = summary["semana_fim"]
    current = summary["atual"]
    prior = summary["anterior"]
    upcoming = summary["proximos_7_dias"]
    monthly = summary["compromissos_mensais"]
    settlements = summary["acertos_pendentes"]

    lines = [
        issue_marker(start),
        f"## Resumo semanal — {start.strftime('%d/%m/%Y')} a "
        f"{end.strftime('%d/%m/%Y')}",
        "",
        "Somente agregados: nenhuma descrição de lançamento individual "
        "entra neste resumo.",
        "",
        "| Indicador | Semana | Comparação |",
        "|---|---:|---|",
        f"| Receitas | {_money(current['receitas'])} | "
        f"{_delta(current['receitas'], prior['receitas'])} |",
        f"| Despesas | {_money(current['despesas'])} | "
        f"{_delta(current['despesas'], prior['despesas'])} |",
        f"| Saldo (receitas − despesas) | {_money(current['saldo'])} | "
        f"{_delta(current['saldo'], prior['saldo'])} |",
        f"| Lançamentos na semana | {current['quantidade_lancamentos']} | "
        f"semana anterior: {prior['quantidade_lancamentos']} |",
        "",
    ]
    lines += _table("Despesas por categoria", current["despesas_por_categoria"])
    lines += _table("Receitas por categoria", current["receitas_por_categoria"])
    lines += _table("Despesas por membro", current["despesas_por_membro"])
    lines += _table("Receitas por membro", current["receitas_por_membro"])

    lines += [
        "### Próximos 7 dias "
        f"({upcoming['inicio'].strftime('%d/%m/%Y')} a "
        f"{upcoming['fim'].strftime('%d/%m/%Y')})",
        "",
        f"- Contratos com vencimento no período: "
        f"{upcoming['contratos_vencendo']} "
        f"({_money(upcoming['contratos_total'])})",
        f"- Lançamentos já cadastrados com efeito no período: "
        f"{upcoming['lancamentos_cadastrados']} "
        f"(despesas {_money(upcoming['despesas_cadastradas'])}; "
        f"receitas {_money(upcoming['receitas_cadastradas'])})",
        "",
        "### Compromissos mensais em aberto",
        "",
        "Financiamentos e dívidas não têm dia de vencimento cadastrado no "
        "app, então aparecem como compromisso mensal, sem somar com os "
        "itens datados acima (evita contagem dupla com parcelas já "
        "lançadas).",
        "",
        f"- Financiamentos ativos: {monthly['financiamentos_ativos']} "
        f"(parcelas de {_money(monthly['financiamentos_parcela_mensal'])}/mês)",
        f"- Empréstimos concedidos em aberto: {monthly['dividas_ativas']} "
        f"(parcelas de {_money(monthly['dividas_parcela_mensal'])}/mês a receber)",
        "",
        "### Acertos pendentes",
        "",
        f"- {settlements['quantidade']} acerto(s) pendente(s), "
        f"totalizando {_money(settlements['total'])}",
    ]
    if summary.get("lancamentos_ignorados"):
        lines += [
            "",
            f"> {summary['lancamentos_ignorados']} lançamento(s) com data, "
            "tipo ou valor inválido foram ignorados na agregação.",
        ]
    lines += [
        "",
        "_Gerado automaticamente pelo workflow `resumo-semanal` "
        "(somente leitura)._",
        "",
    ]
    return "\n".join(lines)

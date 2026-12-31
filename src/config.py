from textwrap import dedent

import plotly.express as px
import pytz
import streamlit as st

FUSO = pytz.timezone("America/Sao_Paulo")
CATEGORIAS_PADRAO = [
    "Alimentação", "Transporte", "Moradia", "Lazer", "Saúde",
    "Educação", "Compras", "Contas", "Outros",
]
FORMAS_PAGAMENTO = ["Crédito", "PIX", "Débito", "Dinheiro", "Boleto", "Transferência"]
CLASSIFICACOES = ["Essencial", "Não Essencial"]


def aplicar_estilos():
    px.defaults.template = "plotly_dark"
    px.defaults.color_discrete_sequence = [
        "#10b981", "#60a5fa", "#f59e0b", "#a78bfa", "#f87171", "#22d3ee"
    ]
    st.markdown(dedent("""
    <style>
    :root {
        color-scheme: dark;
        --slate-bg: #0f172a;
        --slate-surface: #1e293b;
        --slate-border: #334155;
        --slate-text: #f8fafc;
        --slate-muted: #94a3b8;
        --slate-sidebar: #111c31;
        --slate-secondary: #cbd5e1;
        --slate-subtle: #64748b;
        --slate-elevated: #26364c;
        --slate-alternate: #202f45;
        --slate-hover: #29384f;
        --emerald: #10b981;
        --emerald-hover: #059669;
        --emerald-soft: rgba(16, 185, 129, 0.11);
        --emerald-border: rgba(16, 185, 129, 0.42);
        --blue-soft: rgba(59, 130, 246, 0.12);
        --blue-border: rgba(147, 197, 253, 0.28);
        --blue-text: #bfdbfe;
        --status-success: var(--emerald);
        --status-success-soft: rgba(16, 185, 129, 0.12);
        --status-success-border: rgba(16, 185, 129, 0.4);
        --status-warning: #f59e0b;
        --status-warning-soft: rgba(245, 158, 11, 0.12);
        --status-warning-border: rgba(245, 158, 11, 0.4);
        --status-danger: #ef4444;
        --status-danger-strong: #f87171;
        --status-danger-soft: rgba(239, 68, 68, 0.1);
        --status-danger-border: rgba(239, 68, 68, 0.5);
        --alert-radius: 11px;
    }
    .stApp {
        background-color: var(--slate-bg);
        color: var(--slate-text);
    }
    [data-testid="stHeader"] {
        background-color: rgba(15, 23, 42, 0.88);
    }
    [data-testid="stSidebar"] {
        background-color: var(--slate-sidebar);
        border-right: 1px solid var(--slate-border);
    }
    [data-testid="stSidebar"] > div:first-child {
        background-color: transparent;
    }
    [data-testid="stSidebar"] .stSelectbox,
    [data-testid="stSidebar"] .stTextInput {
        margin-bottom: 0.35rem;
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] {
        margin-top: 0.25rem;
        background-color: rgba(30, 41, 59, 0.58);
    }
    [data-testid="stSidebar"] [data-testid="stExpander"] summary {
        font-weight: 600;
    }
    .app-heading {
        display: flex;
        align-items: center;
        justify-content: space-between;
        gap: 1.25rem;
        margin-bottom: 1.15rem;
    }
    .app-brand {
        min-width: 0;
    }
    .main-title {
        font-size: clamp(1.6rem, 3.4vw, 2.2rem) !important;
        font-weight: 700 !important;
        color: var(--slate-text) !important;
        margin-bottom: 0 !important;
        display: inline-block !important;
    }
    .brand-icon {
        color: var(--emerald);
    }
    .subtitle {
        color: var(--slate-muted);
        font-size: 0.9rem;
        margin-top: -5px;
        margin-bottom: 0;
        line-height: 1.5;
    }
    .active-month-badge {
        display: inline-flex;
        align-items: center;
        gap: 0.35rem;
        flex: 0 0 auto;
        padding: 0.48rem 0.78rem;
        border: 1px solid var(--blue-border);
        border-radius: 999px;
        background: var(--blue-soft);
        color: var(--blue-text);
        font-size: 0.82rem;
        font-weight: 600;
        white-space: nowrap;
    }
    .page-breadcrumb {
        display: flex;
        align-items: center;
        flex-wrap: wrap;
        gap: 0.5rem;
        margin: 0.25rem 0 0.85rem;
        color: var(--slate-muted);
        font-size: 0.82rem;
        line-height: 1.4;
    }
    .page-breadcrumb strong {
        color: var(--slate-secondary);
        font-weight: 600;
    }
    .breadcrumb-separator {
        color: var(--slate-subtle);
    }
    [data-testid="stMetric"] {
        background: linear-gradient(
            145deg,
            rgba(30, 41, 59, 0.98),
            rgba(23, 35, 54, 0.98)
        );
        border: 1px solid var(--slate-border);
        padding: 1rem 1.15rem;
        border-radius: 12px;
        box-shadow: 0 4px 14px rgba(2, 6, 23, 0.16);
        overflow: visible !important;
        min-width: 0 !important;
        min-height: 7rem;
        transition: border-color 0.18s ease, box-shadow 0.18s ease,
                    transform 0.18s ease;
    }
    [data-testid="stMetric"]:hover {
        border-color: var(--emerald-border);
        box-shadow: 0 7px 18px rgba(2, 6, 23, 0.24);
        transform: translateY(-1px);
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.82rem;
        font-weight: 550;
        color: var(--slate-muted);
        white-space: normal !important;
        line-height: 1.4;
    }
    [data-testid="stMetricValue"] {
        font-size: clamp(1.25rem, 2vw, 1.65rem);
        font-weight: 650;
        color: var(--slate-text);
        white-space: normal !important;
        overflow-wrap: anywhere !important;
        word-break: break-word !important;
        line-height: 1.25 !important;
        margin-top: 0.15rem;
    }
    [data-testid="stMetricDelta"] {
        font-size: 0.8rem;
    }
    .stButton > button {
        box-sizing: border-box;
        border-radius: 9px;
        font-weight: 550;
        min-height: 2.6rem;
        padding: 0.45rem 0.85rem;
        transition: background-color 0.18s ease, border-color 0.18s ease,
                    box-shadow 0.18s ease, transform 0.18s ease;
    }
    [data-testid="column"] .stButton > button {
        width: 100%;
    }
    .stButton > button:not([kind="primary"]) {
        background-color: var(--slate-surface);
        border: 1px solid var(--slate-border);
        color: var(--slate-text);
    }
    .stButton > button:not([kind="primary"]):hover {
        background-color: var(--slate-hover);
        border-color: var(--slate-border);
        box-shadow: 0 3px 10px rgba(2, 6, 23, 0.24);
        transform: translateY(-1px);
    }
    .stButton > button:focus-visible {
        outline: 2px solid var(--emerald);
        outline-offset: 2px;
    }
    .stButton > button[kind="primary"] {
        background: linear-gradient(135deg, var(--emerald), var(--emerald-hover));
        border: none;
        color: var(--slate-text);
    }
    .stButton > button[kind="primary"]:hover {
        background: linear-gradient(135deg, #34d399, var(--emerald));
        box-shadow: 0 4px 14px rgba(16, 185, 129, 0.2);
        transform: translateY(-1px);
    }
    [data-testid="stExpander"] {
        border: 1px solid var(--slate-border);
        border-radius: 12px;
        background-color: var(--slate-surface);
    }
    [data-testid="stVerticalBlockBorderWrapper"] {
        border-color: var(--slate-border);
        border-radius: 12px;
    }
    .stTextInput input,
    .stNumberInput input,
    .stDateInput input,
    .stTextArea textarea {
        border-radius: 9px !important;
        background-color: var(--slate-surface) !important;
        color: var(--slate-text) !important;
        border-color: var(--slate-border) !important;
    }
    .stTextInput input:focus,
    .stNumberInput input:focus,
    .stDateInput input:focus,
    .stTextArea textarea:focus {
        border-color: var(--emerald) !important;
        box-shadow: 0 0 0 1px var(--emerald) !important;
    }
    .stTextInput input::placeholder,
    .stNumberInput input::placeholder,
    .stDateInput input::placeholder,
    .stTextArea textarea::placeholder {
        color: var(--slate-muted) !important;
    }
    [data-baseweb="select"] > div {
        border-radius: 9px !important;
        background-color: var(--slate-surface) !important;
        border-color: var(--slate-border) !important;
        color: var(--slate-text) !important;
    }
    [data-baseweb="popover"] [role="listbox"],
    [data-baseweb="popover"] [role="option"] {
        background-color: var(--slate-surface);
        color: var(--slate-text);
    }
    [data-baseweb="popover"] [role="option"]:hover,
    [data-baseweb="popover"] [aria-selected="true"] {
        background-color: var(--slate-hover);
    }
    hr {
        margin: 1.35rem 0;
        border: none;
        border-top: 1px solid var(--slate-border);
    }
    [data-testid="stAlert"] {
        border-radius: var(--alert-radius);
    }
    [data-testid="stSegmentedControl"] {
        margin-bottom: 0.75rem;
        padding: 4px;
        border: 1px solid var(--slate-border);
        border-radius: 11px;
        background-color: var(--slate-surface);
    }
    [data-testid="stSegmentedControl"] button {
        min-height: 2.55rem;
        border-radius: 8px;
        color: var(--slate-muted);
        transition: color 0.18s ease, background-color 0.18s ease;
    }
    [data-testid="stSegmentedControl"] button[aria-checked="true"] {
        background-color: var(--emerald) !important;
        color: #052e25 !important;
        font-weight: 650;
    }
    [data-testid="stTabs"] [role="tab"] {
        color: var(--slate-muted);
    }
    [data-testid="stTabs"] [role="tab"][aria-selected="true"] {
        color: var(--emerald);
    }
    [data-testid="stTabs"] [data-baseweb="tab-highlight"] {
        background-color: var(--emerald);
    }
    [data-testid="stTable"],
    [data-testid="stDataFrame"] {
        border: 1px solid var(--slate-border);
        border-radius: 10px;
        overflow: hidden;
    }
    table {
        color: var(--slate-text);
    }
    thead tr th {
        background-color: var(--slate-elevated) !important;
        color: var(--slate-text) !important;
        border-bottom: 1px solid var(--slate-border) !important;
    }
    tbody tr {
        background-color: var(--slate-surface);
        color: var(--slate-text);
    }
    tbody tr:nth-child(even) {
        background-color: var(--slate-alternate);
    }
    .tab-header {
        background: linear-gradient(120deg, var(--emerald-soft), rgba(30, 41, 59, 0.72));
        padding: 1.1rem 1.25rem;
        border: 1px solid var(--slate-border);
        border-left: 4px solid var(--emerald);
        border-radius: 12px;
        margin-bottom: 1rem;
    }
    .tab-header-title {
        font-size: 1.3rem;
        font-weight: 650;
        color: var(--slate-text);
    }
    .tab-header-description {
        color: var(--slate-muted);
        font-size: 0.9rem;
        line-height: 1.5;
        margin-top: 0.3rem;
    }
    .orcamento-resumo {
        background: var(--slate-surface);
        border: 1px solid var(--slate-border);
        border-radius: 12px;
        box-sizing: border-box;
        height: 100%;
        min-width: 0;
        overflow: hidden;
        padding: 12px 14px;
    }
    .orcamento-resumo-label {
        color: var(--slate-muted);
        font-size: 0.78rem;
        margin-bottom: 6px;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
    }
    .orcamento-resumo-valor {
        color: var(--slate-text);
        font-size: 1.05rem;
        font-weight: 700;
        overflow: hidden;
        text-overflow: ellipsis;
        white-space: nowrap;
    }
    .orcamento-resumo-alerta {
        background: var(--status-danger-soft);
        border-color: var(--status-danger-border);
    }
    .orcamento-resumo-valor--negativo {
        color: var(--status-danger-strong);
    }
    .orcamento-card {
        background: var(--slate-surface);
        border: 1px solid var(--slate-border);
        border-radius: 12px;
        box-sizing: border-box;
        display: flex;
        flex-direction: column;
        height: 100%;
        justify-content: space-between;
        min-height: 190px;
        padding: 14px 16px;
        width: 100%;
    }
    .orcamento-card-titulo {
        align-items: center;
        color: var(--slate-text);
        display: flex;
        flex-wrap: wrap;
        gap: 8px;
        justify-content: space-between;
        font-size: 1rem;
        font-weight: 700;
        margin-bottom: 10px;
    }
    .orcamento-card-status {
        border-radius: 999px;
        font-size: 0.74rem;
        font-weight: 650;
        line-height: 1.35;
        padding: 3px 10px;
        white-space: nowrap;
    }
    .orcamento-card-status--success {
        background: var(--status-success-soft);
        border: 1px solid var(--status-success-border);
        color: var(--status-success);
    }
    .orcamento-card-status--warning {
        background: var(--status-warning-soft);
        border: 1px solid var(--status-warning-border);
        color: var(--status-warning);
    }
    .orcamento-card-status--danger {
        background: var(--status-danger-soft);
        border: 1px solid var(--status-danger-border);
        color: var(--status-danger-strong);
    }
    .orcamento-card-detalhes {
        color: var(--slate-secondary);
        display: flex;
        flex-wrap: wrap;
        gap: 6px 18px;
        font-size: 0.85rem;
        margin-bottom: 10px;
    }
    .orcamento-card-detalhes strong,
    .orcamento-card-percentual {
        color: var(--slate-text);
    }
    .orcamento-card-percentual {
        font-size: 1rem;
        font-weight: 750;
    }
    .orcamento-barra-fundo {
        background: var(--slate-border);
        border-radius: 999px;
        height: 10px;
        overflow: hidden;
        width: 100%;
    }
    .orcamento-barra {
        border-radius: 999px;
        height: 100%;
    }
    .orcamento-barra--success {
        background: var(--status-success);
    }
    .orcamento-barra--warning {
        background: var(--status-warning);
    }
    .orcamento-barra--danger {
        background: var(--status-danger);
    }
    @media (max-width: 640px) {
        .app-heading {
            align-items: flex-start;
            flex-direction: column;
            gap: 0.65rem;
            margin-bottom: 1rem;
        }
        .main-title {
            font-size: 1.55rem !important;
        }
        .subtitle {
            font-size: 0.82rem;
        }
        .active-month-badge {
            padding: 0.4rem 0.68rem;
            font-size: 0.76rem;
        }
        [data-testid="stMetric"] {
            padding: 0.8rem !important;
            min-height: 6rem;
        }
        [data-testid="stMetricLabel"] {
            font-size: 0.72rem !important;
        }
        [data-testid="stMetricValue"] {
            font-size: 1.1rem !important;
            overflow-wrap: anywhere !important;
            word-break: break-word !important;
        }
        [data-testid="stHorizontalBlock"]:has(
            > [data-testid="column"] [data-testid="stMetric"]
        ):not(:has(> [data-testid="column"] .stButton)) {
            flex-wrap: wrap !important;
        }
        [data-testid="stHorizontalBlock"]:has(
            > [data-testid="column"] [data-testid="stMetric"]
        ):not(:has(> [data-testid="column"] .stButton))
        > [data-testid="column"] {
            flex: 1 1 calc(50% - 0.5rem) !important;
            min-width: calc(50% - 0.5rem) !important;
        }
        [data-testid="stHorizontalBlock"]:has(
            > [data-testid="column"] .stButton
        ) {
            flex-wrap: nowrap !important;
            overflow-x: auto;
            overscroll-behavior-x: contain;
        }
        [data-testid="stHorizontalBlock"]:has(
            > [data-testid="column"] .stButton
        )
        > [data-testid="column"] {
            flex: 0 0 auto !important;
            min-width: 5.5rem !important;
        }
        [data-testid="stMetricValue"] > div {
            overflow-wrap: anywhere !important;
            word-break: break-word !important;
        }
        .stButton > button {
            min-height: 2.6rem;
            padding-inline: 0.35rem;
        }
        .tab-header {
            padding: 0.9rem 1rem;
        }
        .page-breadcrumb {
            margin-bottom: 0.65rem;
            font-size: 0.76rem;
        }
    }
    @media (hover: none) {
        [data-testid="stMetric"]:hover {
            transform: none;
        }
    }
    @media (prefers-reduced-motion: reduce) {
        *,
        *::before,
        *::after {
            transition-duration: 0.01ms !important;
            scroll-behavior: auto !important;
        }
    }
    </style>
    """), unsafe_allow_html=True)

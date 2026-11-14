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
        --emerald: #10b981;
        --emerald-hover: #059669;
    }
    .stApp {
        background-color: var(--slate-bg);
        color: var(--slate-text);
    }
    [data-testid="stHeader"] {
        background-color: rgba(15, 23, 42, 0.88);
    }
    [data-testid="stSidebar"] {
        background-color: #111c31;
        border-right: 1px solid var(--slate-border);
    }
    [data-testid="stSidebar"] > div:first-child {
        background-color: transparent;
    }
    .main-title {
        font-size: 2.2rem !important;
        font-weight: 700 !important;
        color: var(--slate-text) !important;
        margin-bottom: 0 !important;
        display: inline-block !important;
    }
    .subtitle {
        color: var(--slate-muted);
        font-size: 0.9rem;
        margin-top: -5px;
        margin-bottom: 1.25rem;
    }
    [data-testid="stMetric"] {
        background-color: var(--slate-surface);
        border: 1px solid var(--slate-border);
        padding: 1rem 1.15rem;
        border-radius: 12px;
        box-shadow: 0 4px 14px rgba(2, 6, 23, 0.16);
        overflow: visible !important;
        min-width: 0 !important;
        min-height: 7rem;
    }
    [data-testid="stMetricLabel"] {
        font-size: 0.82rem;
        font-weight: 500;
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
        background-color: #29384f;
        border-color: #475569;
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
        background-color: #29384f;
    }
    hr {
        margin: 1.35rem 0;
        border: none;
        border-top: 1px solid var(--slate-border);
    }
    [data-testid="stAlert"] {
        border-radius: 11px;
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
        background-color: #26364c !important;
        color: var(--slate-text) !important;
        border-bottom: 1px solid var(--slate-border) !important;
    }
    tbody tr {
        background-color: var(--slate-surface);
        color: var(--slate-text);
    }
    tbody tr:nth-child(even) {
        background-color: #202f45;
    }
    .tab-header {
        background: linear-gradient(120deg, rgba(16, 185, 129, 0.11), rgba(30, 41, 59, 0.72));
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
    @media (max-width: 640px) {
        .main-title, div[style*="font-size: 2.2rem"] {
            font-size: 1.5rem !important;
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
        [data-testid="column"] {
            min-width: 48% !important;
            flex: 1 1 48% !important;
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

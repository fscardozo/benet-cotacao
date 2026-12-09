"""
estilo.py
Visual do precificador (cartões, KPIs, barras e etiquetas), igual ao protótipo
aprovado. Só gera CSS/HTML; nenhuma regra de negócio mora aqui.
"""

from __future__ import annotations

import html
import re

import streamlit as st

CSS = """
<style>
.block-container{max-width:1060px;padding-top:1.6rem}
header[data-testid="stHeader"]{background:transparent}
h1.pb-title{font-size:22px;margin:0 0 2px;font-weight:700}
.pb-sub{color:#6a7380;font-size:13px;margin-bottom:6px}
.pb-badge{display:inline-block;background:#fdf0dc;color:#b45309;border-radius:6px;padding:2px 8px;font-size:12px;font-weight:600;margin-left:8px;vertical-align:middle}
div[data-baseweb="tab-list"]{gap:6px;border-bottom:1px solid #e3e6eb}
button[data-baseweb="tab"]{font-weight:600;color:#6a7380;padding:10px 16px}
button[data-baseweb="tab"][aria-selected="true"]{color:#0b5fff}
div[data-baseweb="tab-highlight"]{background:#0b5fff}
div[data-testid="stSelectbox"] label p,div[data-testid="stTextInput"] label p,div[data-testid="stMultiSelect"] label p{font-size:12px;font-weight:600;color:#6a7380}
.pb-kpis{display:grid;grid-template-columns:repeat(auto-fit,minmax(125px,1fr));gap:10px;margin:14px 0}
.pb-card{background:#fff;border:1px solid #e3e6eb;border-radius:12px;padding:16px}
.pb-kpi .l{font-size:12px;color:#6a7380;font-weight:600}
.pb-kpi .v{font-size:20px;white-space:nowrap;font-weight:700;margin-top:2px;font-variant-numeric:tabular-nums;color:#14181f}
.pb-kpi .s{font-size:12px;color:#6a7380}
.pb-kpi.reco{background:#e8f0ff;border-color:transparent}.pb-kpi.reco .v{color:#0b5fff}
.pb-kpi.bad .v{color:#c0262d}.pb-kpi.warn .v{color:#b45309}.pb-kpi.ok .v{color:#12805c}
.pb-card h3{margin:0 0 10px;font-size:14px;font-weight:700;padding:0}
.pb-card ul{margin:0;padding-left:18px}.pb-card li{margin:6px 0;font-size:15px}
.pb-bar{display:flex;align-items:center;gap:8px;margin:5px 0;font-size:12px;color:#6a7380}.pb-bar .t{flex:1;min-width:0}.pb-bar span{white-space:nowrap;min-width:78px}
.pb-bar i{display:block;height:14px;background:#0b5fff;border-radius:3px;min-width:2px}
.pb-bar b{color:#14181f;font-weight:600;min-width:30px}
.pb-hint{font-size:12px;color:#6a7380;margin-top:8px}
.pb-pill{display:inline-block;border-radius:999px;padding:2px 9px;font-size:12px;font-weight:600}
.pb-ac{background:#fbe6e7;color:#c0262d}.pb-ab{background:#fdf0dc;color:#b45309}.pb-ok{background:#e3f5ee;color:#12805c}.pb-na{background:#e3e6eb;color:#6a7380}
div[data-testid="stButton"] button{background:#0b5fff;color:#fff;border:0;border-radius:8px;font-weight:600}
div[data-testid="stButton"] button:disabled{background:#c8d3ea;color:#fff}
</style>
"""


def aplicar() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


def cabecalho(titulo: str, sub: str) -> None:
    st.markdown(f'<h1 class="pb-title">{html.escape(titulo)}</h1><div class="pb-sub">{html.escape(sub)}</div>', unsafe_allow_html=True)


def kpis(itens: list[tuple]) -> None:
    """itens: (rótulo, valor, subtítulo|None, classe|None) com classe em reco/bad/warn/ok."""
    partes = []
    for it in itens:
        l, v, s, c = (list(it) + [None, None])[:4]
        sub = f'<div class="s">{html.escape(str(s))}</div>' if s else ""
        partes.append(f'<div class="pb-card pb-kpi {c or ""}"><div class="l">{html.escape(str(l))}</div><div class="v">{html.escape(str(v))}</div>{sub}</div>')
    st.markdown(f'<div class="pb-kpis">{"".join(partes)}</div>', unsafe_allow_html=True)


def negrito(txt: str) -> str:
    """Converte **x** em <b>x</b> (escapando o resto)."""
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", html.escape(txt, quote=False))


def card_lista(titulo: str, itens: list[str]) -> str:
    lis = "".join(f"<li>{negrito(i)}</li>" for i in itens)
    return f'<div class="pb-card"><h3>{html.escape(titulo)}</h3><ul>{lis}</ul></div>'


def card_barras(titulo: str, pares: list[tuple[str, float, str]], dica: str = "") -> str:
    """pares: (rótulo, valor, texto_do_valor)."""
    mx = max([p[1] for p in pares] + [1])
    linhas = "".join(
        f'<div class="pb-bar"><b>{html.escape(t)}</b><div class="t"><i style="width:{v / mx * 100:.1f}%"></i></div><span>{html.escape(r)}</span></div>'
        for r, v, t in pares
    )
    d = f'<div class="pb-hint">{html.escape(dica)}</div>' if dica else ""
    return f'<div class="pb-card"><h3>{html.escape(titulo)}</h3>{linhas}{d}</div>'


def histograma(precos: list[float], faixas: int = 6) -> list[tuple[str, float, str]]:
    lo, hi = min(precos), max(precos)
    passo = (hi - lo) / faixas or 1
    cont = [0] * faixas
    for p in precos:
        cont[min(faixas - 1, int((p - lo) / passo))] += 1
    def brl(v: float) -> str:
        return "R$ " + f"{round(v / 100) * 100:,.0f}".replace(",", ".")
    return [(brl(lo + passo * i), c, str(c)) for i, c in enumerate(cont)]


def pill(status: str) -> str:
    cls = {"Acima do mercado": "ac", "Abaixo do mercado": "ab", "Alinhado": "ok"}.get(status, "na")
    return f'<span class="pb-pill pb-{cls}">{html.escape(status)}</span>'


COR_STATUS = {
    "Acima do mercado": "background-color:#fbe6e7;color:#c0262d;font-weight:600",
    "Abaixo do mercado": "background-color:#fdf0dc;color:#b45309;font-weight:600",
    "Alinhado": "background-color:#e3f5ee;color:#12805c;font-weight:600",
}

"""
app.py
Precificador da Benet (Streamlit), com duas abas:

1. Cotação de compra: escolhe marca/modelo/ano e vê FIPE, mediana de mercado,
   máximo, mínimo, quantidade de anúncios, preço de venda recomendado e insights.
2. Estoque atual: sobe a planilha de estoque e compara o preço anunciado de
   cada carro com a mediana de mercado.

A referência de mercado é a MEDIANA (ignora anúncios extremos), não a média.

Rodar localmente:
    streamlit run src/app.py
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from consultar_veiculo import consultar_veiculo
from estoque import classificar, ler_estoque
import estilo
from fipe_client import FipeClient

st.set_page_config(page_title="Precificador - Benet", page_icon="🚗", layout="wide")

estilo.aplicar()
estilo.cabecalho("Precificador Benet Veículos", "Consulte o mercado antes de comprar e confira se o estoque está bem precificado. Referência: mediana dos anúncios.")


def brl(v: float | None, casas: int = 0) -> str:
    if v is None or pd.isna(v):
        return "–"
    s = f"{v:,.{casas}f}"
    return "R$ " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def pct(v: float | None) -> str:
    if v is None or pd.isna(v):
        return "–"
    return f"{v:+.1f}%".replace(".", ",")


# ------------------------------------------------------------------
# Caches: a FIPE muda uma vez por mês; o mercado guardamos por 6 horas
# para não gastar crédito do Apify a cada clique.
# ------------------------------------------------------------------
@st.cache_data(ttl=86400)
def carregar_marcas() -> list[dict]:
    return FipeClient(use_cache=False).listar_marcas()


@st.cache_data(ttl=86400)
def carregar_modelos(codigo_marca: str) -> list[dict]:
    return FipeClient(use_cache=False).listar_modelos(codigo_marca)


@st.cache_data(ttl=86400)
def carregar_anos(codigo_marca: str, codigo_modelo: str) -> list[dict]:
    return FipeClient(use_cache=False).listar_anos(codigo_marca, codigo_modelo)


@st.cache_data(ttl=6 * 3600, show_spinner=False)
def consultar_cacheado(marca: str, modelo: str, ano: int, estado: str, cm=None, cmo=None, ca=None):
    return consultar_veiculo(
        marca=marca, modelo=modelo, ano=ano, estado=estado,
        codigo_marca=cm, codigo_modelo=cmo, codigo_ano=ca,
    )


aba_compra, aba_estoque = st.tabs(["Cotação de compra", "Estoque atual"])

# ==================================================================
# ABA 1 - COTAÇÃO DE COMPRA
# ==================================================================
def render_compra() -> None:
    try:
        marcas = carregar_marcas()
    except Exception as e:
        st.error(f"Não consegui carregar a lista de marcas da FIPE. Detalhe técnico: {e}")
        return

    c1, c2 = st.columns([3, 1])
    with c1:
        nome_marca = st.selectbox("Marca", [m["name"] for m in marcas], index=None, placeholder="Escolha a marca")
    with c2:
        estado = st.selectbox("UF dos anúncios", ["sp", "sc", "rj", "mg", "pr", "rs", "ba", "go", "pe", "ce", "df"], index=0)

    nome_modelo = nome_ano = None
    codigo_marca = codigo_modelo = codigo_ano = None

    if nome_marca:
        codigo_marca = next(m["code"] for m in marcas if m["name"] == nome_marca)
        modelos = carregar_modelos(codigo_marca)
        nome_modelo = st.selectbox("Modelo / versão", [m["name"] for m in modelos], index=None, placeholder="Escolha o modelo")
    if nome_modelo:
        codigo_modelo = next(m["code"] for m in modelos if m["name"] == nome_modelo)
        anos = carregar_anos(codigo_marca, codigo_modelo)
        nome_ano = st.selectbox("Ano", [a["name"] for a in anos], index=None, placeholder="Escolha o ano")
    if nome_ano:
        codigo_ano = next(a["code"] for a in anos if a["name"] == nome_ano)

    pedido_txt = st.text_input("Valor pedido pelo vendedor (opcional)", placeholder="Ex.: 62.000")

    if st.button("Consultar", use_container_width=True, disabled=not (nome_marca and nome_modelo and nome_ano)):
        st.session_state["compra"] = dict(
            marca=nome_marca, modelo=nome_modelo, ano=int(codigo_ano.split("-")[0]),
            estado=estado, cm=codigo_marca, cmo=codigo_modelo, ca=codigo_ano,
        )

    q = st.session_state.get("compra")
    if q:
        with st.spinner("Consultando FIPE e anúncios de mercado..."):
            try:
                r = consultar_cacheado(q["marca"], q["modelo"], q["ano"], q["estado"], q["cm"], q["cmo"], q["ca"])
            except Exception as e:
                st.error(
                    "Não consegui completar a consulta. Confira se o APIFY_TOKEN e os actors "
                    f"(APIFY_ACTOR_WEBMOTORS / APIFY_ACTOR_OLX) estão configurados.\n\nDetalhe técnico: {e}"
                )
                return

        st.subheader(f"{r.marca} {r.modelo} {r.ano}")
        if r.valor_fipe is None:
            st.warning("Valor FIPE não encontrado.")

        if not r.quantidade_anuncios:
            st.warning("Nenhum anúncio comparável encontrado no mercado para esse ano/modelo.")
        else:
            estilo.kpis([
                ("Tabela FIPE", brl(r.valor_fipe), f"{r.marca} {r.modelo} {r.ano}"),
                ("Mediana dos anúncios", brl(r.preco_mediano), (pct(r.gap_mediano_percentual) + " vs FIPE · ignora extremos") if r.gap_mediano_percentual is not None else "ignora extremos"),
                ("Máximo", brl(r.preco_maximo)),
                ("Mínimo", brl(r.preco_minimo)),
                ("Anúncios", r.quantidade_anuncios, "mesmo modelo e ano"),
                ("Preço de venda recomendado", brl(r.preco_recomendado), f"2% abaixo da mediana ({brl(r.preco_mediano)})", "reco"),
            ])

            ins = [
                f"Há **{r.quantidade_anuncios}** anúncios de {r.modelo} {r.ano} e **{r.quantidade_modelo_todos_anos}** "
                f"do mesmo modelo em todos os anos encontrados."
            ]
            if r.gap_mediano_percentual is not None:
                sinal = "acima" if r.gap_mediano_percentual >= 0 else "abaixo"
                ins.append(f"O mercado pede, em mediana, **{abs(r.gap_mediano_percentual):.1f}% {sinal}** da FIPE.".replace(".", ","))
            ins.append(
                f"Faixa competitiva (25% mais baratos): até **{brl(r.preco_p25)}**. "
                f"Acima de {brl(r.preco_maximo)} o carro seria o mais caro da lista."
            )
            ins.append(
                "Oferta baixa: pouca concorrência, dá para segurar o preço perto da mediana."
                if r.quantidade_anuncios < 10
                else "Oferta alta: muita concorrência, preço agressivo ajuda a girar mais rápido."
            )
            digitos = "".join(ch for ch in pedido_txt if ch.isdigit())
            if digitos:
                pedido = float(digitos)
                margem = r.preco_recomendado - pedido
                ins.append(
                    f"Pelo valor pedido de **{brl(pedido)}**, a margem bruta até o preço recomendado seria de "
                    f"**{brl(margem)}** ({pct(margem / pedido * 100)})."
                    + (f" Em relação à FIPE, o pedido está {pct((pedido - r.valor_fipe) / r.valor_fipe * 100)}." if r.valor_fipe else "")
                )
            col_i, col_d = st.columns([1.3, 1])
            col_i.markdown(estilo.card_lista("Insights", ins), unsafe_allow_html=True)
            col_d.markdown(
                estilo.card_barras("Distribuição de preços", estilo.histograma([a.preco for a in r.anuncios]), "Anúncios por faixa de preço."),
                unsafe_allow_html=True,
            )
            if r.anos_modelo:
                st.markdown(
                    estilo.card_barras(
                        "Anúncios do modelo por ano",
                        [(str(ano), n, str(n)) for ano, n in r.anos_modelo.items()],
                    ),
                    unsafe_allow_html=True,
                )

            st.markdown("<h3 style=\"font-size:14px;margin-top:14px\">Anúncios concorrentes</h3>", unsafe_allow_html=True)
            df = pd.DataFrame(
                [
                    {"Portal": a.portal, "Preço": a.preco, "KM": a.km, "Gap vs. FIPE (%)": a.gap_percentual, "Link": a.url}
                    for a in sorted(r.anuncios, key=lambda x: x.preco)
                ]
            )
            st.dataframe(df, use_container_width=True, hide_index=True, column_config={"Link": st.column_config.LinkColumn("Link")})



with aba_compra:
    render_compra()

# ==================================================================
# ABA 2 - ESTOQUE ATUAL
# ==================================================================
with aba_estoque:
    st.markdown("Suba a planilha de estoque (Google Sheets: **Arquivo > Fazer download > CSV ou Excel**) ou configure um link.")
    arquivo = st.file_uploader("Planilha de estoque", type=["csv", "xlsx"])
    url_padrao = ""
    try:
        url_padrao = st.secrets.get("ESTOQUE_CSV_URL", "")
    except Exception:
        pass
    url = st.text_input("…ou link do CSV publicado", value=url_padrao, help="Google Sheets > Arquivo > Compartilhar > Publicar na Web > CSV")

    est = None
    try:
        if arquivo is not None:
            est = ler_estoque(arquivo.getvalue(), arquivo.name)
        elif url.strip():
            est = ler_estoque(url.strip())
    except Exception as e:
        st.error(f"Não consegui ler a planilha: {e}")

    if est is None:
        st.info("Aguardando a planilha de estoque.")
    else:
        f1, f2, f3 = st.columns(3)
        emp = f1.multiselect("Empresa", sorted(est["empresa"].unique()))
        mar = f2.multiselect("Marca", sorted(est["marca"].unique()))
        cat = f3.multiselect("Categoria Uber", sorted(c for c in est["categoria"].unique() if c))
        vis = est.copy()
        if emp:
            vis = vis[vis["empresa"].isin(emp)]
        if mar:
            vis = vis[vis["marca"].isin(mar)]
        if cat:
            vis = vis[vis["categoria"].isin(cat)]

        desconto = (vis["preco"] - vis["anuncio"]).dropna()
        estilo.kpis([
            ("Carros", len(vis), f"{int((vis['empresa'] == 'BENET').sum())} Benet · {int((vis['empresa'] == 'NEXT').sum())} Next"),
            ("Valor anunciado (soma)", brl(vis["preco_ref"].sum())),
            ("Desconto médio preço → anúncio", brl(desconto.mean() if len(desconto) else None)),
            ("Modelos distintos", vis.groupby(["marca", "carro_busca", "ano_modelo"]).ngroups),
        ])
        por_marca = vis["marca"].value_counts()
        st.markdown(
            estilo.card_barras("Carros por marca", [(k, v, str(v)) for k, v in por_marca.items()]),
            unsafe_allow_html=True,
        )

        # ---- Comparação com o mercado (consome crédito do Apify) ----
        grupos = (
            vis.dropna(subset=["ano_modelo"])
            .groupby(["marca", "carro_busca", "ano_modelo"]).size().reset_index(name="qtd")
        )
        rotulos = [f"{g.marca} {g.carro_busca} {int(g.ano_modelo)} ({g.qtd}x)" for g in grupos.itertuples()]
        st.markdown("#### Comparar com o mercado")
        st.caption(
            "Cada modelo/ano consulta a FIPE e os anúncios de mercado (usa crédito do Apify). "
            "Os resultados ficam guardados por 6 horas. Escolha só o que quer analisar agora."
        )
        todos = st.checkbox(f"Selecionar todos os {len(rotulos)} modelos/anos filtrados")
        escolhidos = st.multiselect("Modelos a comparar", rotulos, default=rotulos if todos else [], key=f"sel_{todos}_{len(rotulos)}")
        uf = st.selectbox("UF dos anúncios", ["sp", "sc", "rj", "mg", "pr", "rs", "ba", "go", "pe", "ce", "df"], index=0, key="uf_estoque")

        if st.button("Analisar estoque", use_container_width=True, disabled=not escolhidos):
            ref: dict[tuple, dict] = {}
            barra = st.progress(0.0, text="Consultando mercado...")
            for i, rot in enumerate(escolhidos):
                g = grupos.iloc[rotulos.index(rot)]
                chave = (g.marca, g.carro_busca, int(g.ano_modelo))
                try:
                    r = consultar_cacheado(g.marca, g.carro_busca, int(g.ano_modelo), uf)
                    ref[chave] = dict(fipe=r.valor_fipe, mediana=r.preco_mediano, reco=r.preco_recomendado, n=r.quantidade_anuncios)
                except Exception as e:
                    ref[chave] = dict(fipe=None, mediana=None, reco=None, n=0, erro=str(e))
                barra.progress((i + 1) / len(escolhidos), text=f"{i + 1}/{len(escolhidos)}: {rot}")
            barra.empty()
            st.session_state["ref_estoque"] = ref

        ref = st.session_state.get("ref_estoque", {})
        linhas = []
        for x in vis.itertuples():
            d = ref.get((x.marca, x.carro_busca, int(x.ano_modelo) if pd.notna(x.ano_modelo) else None), {})
            status, dif = classificar(x.preco_ref, d.get("mediana")) if d else ("Não analisado", None)
            linhas.append(
                {
                    "Empresa": x.empresa, "Carro": f"{x.marca} {x.carro}", "Placa": x.placa, "Ano": f"{x.ano_fab or ''}/{x.ano_modelo or ''}",
                    "KM": x.km, "Preço": x.preco, "Anúncio": x.anuncio, "Cat.": x.categoria,
                    "FIPE": d.get("fipe"), "Mediana mercado": d.get("mediana"), "Anúncios": d.get("n"),
                    "Dif. vs mediana (%)": None if dif is None else round(dif, 1),
                    "Recomendado": d.get("reco"), "Status": status,
                }
            )
        tabela = pd.DataFrame(linhas)
        if ref:
            a = tabela["Status"].value_counts()
            estilo.kpis([
                ("Acima do mercado", int(a.get("Acima do mercado", 0)), "anúncio > 5% da mediana", "bad"),
                ("Alinhados", int(a.get("Alinhado", 0)), None, "ok"),
                ("Abaixo do mercado", int(a.get("Abaixo do mercado", 0)), "possível margem perdida", "warn"),
            ])
            tabela = tabela.sort_values("Dif. vs mediana (%)", ascending=False, na_position="last")
        exibe = tabela.copy()
        for c in ["Preço", "Anúncio", "FIPE", "Mediana mercado", "Recomendado"]:
            exibe[c] = exibe[c].map(brl)
        exibe["KM"] = exibe["KM"].map(lambda v: "–" if pd.isna(v) else f"{v:,.0f}".replace(",", "."))
        exibe["Dif. vs mediana (%)"] = exibe["Dif. vs mediana (%)"].map(pct)
        exibe["Anúncios"] = exibe["Anúncios"].map(lambda v: "–" if pd.isna(v) else f"{v:.0f}")
        exibe["Cat."] = exibe["Cat."].replace("", "–")
        estilizada = exibe.style.map(lambda v: estilo.COR_STATUS.get(v, ""), subset=["Status"])
        st.dataframe(estilizada, use_container_width=True, hide_index=True)

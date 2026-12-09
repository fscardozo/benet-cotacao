"""
estoque.py
Lê a planilha de estoque da Benet/Next (exportada do Google Sheets em CSV ou
XLSX, ou lida direto de um link CSV) e a transforma numa tabela limpa:

    empresa, marca, carro, carro_busca, placa, cor, ano_fab, ano_modelo,
    km, preco, anuncio, categoria

A planilha tem linhas de título por marca (FIAT, CHEVROLET, ...) no meio dos
dados; elas viram a coluna `marca` das linhas seguintes.
"""

from __future__ import annotations

import io
import re

import pandas as pd

# Nomes de coluna esperados na planilha (comparação sem acento/maiúscula)
_COL = {
    "empresa": ["5h10", "empresa"],
    "carro": ["carro"],
    "placa": ["placa"],
    "cor": ["cor"],
    "ano": ["ano/mod", "ano mod", "ano"],
    "km": ["km"],
    "preco": ["preco", "preço"],
    "anuncio": ["anuncio", "anúncio"],
    "categoria": ["categoria uber", "categoria"],
}


def _norm(txt: object) -> str:
    return re.sub(r"\s+", " ", str(txt or "")).strip().lower()


def _para_numero(v: object) -> float | None:
    """'R$ 98.990,00' -> 98990.0 ; '47.435' -> 47435.0 ; vazio/ZERO KM -> None."""
    if v is None or (isinstance(v, float) and pd.isna(v)):
        return None
    if isinstance(v, (int, float)):
        return float(v)
    t = re.sub(r"[^\d,.-]", "", str(v))
    if not t:
        return None
    if "," in t:  # formato brasileiro
        t = t.replace(".", "").replace(",", ".")
    elif t.count(".") >= 1 and len(t.split(".")[-1]) == 3:  # 47.435 (milhar)
        t = t.replace(".", "")
    try:
        return float(t)
    except ValueError:
        return None


def limpar_nome_carro(nome: str) -> str:
    """
    Tira do nome o que não é do carro: 'IPVA 2027', datas (07/12) e nomes de
    quem reservou (palavras só em minúsculas, como 'isabela', 'jef').
    'ONIX PLUS LT 1.0 FLEX MEC isabela 07/12' -> 'ONIX PLUS LT 1.0 FLEX MEC'
    """
    t = re.sub(r"\bIPVA\s*\d{4}\b", " ", str(nome), flags=re.I)
    t = re.sub(r"\b\d{1,2}/\d{1,2}\b", " ", t)
    tokens = [x for x in t.split() if not (x.isalpha() and x.islower())]
    return re.sub(r"\s+", " ", " ".join(tokens)).strip()


def _achar_cabecalho(df: pd.DataFrame) -> int:
    for i in range(min(len(df), 15)):
        linha = [_norm(x) for x in df.iloc[i].tolist()]
        if "carro" in linha and "placa" in linha:
            return i
    raise ValueError("Não encontrei a linha de cabeçalho (colunas CARRO e PLACA) na planilha.")


def _mapear_colunas(cabecalho: list[object]) -> dict[str, int]:
    nomes = [_norm(c) for c in cabecalho]
    mapa: dict[str, int] = {}
    for chave, opcoes in _COL.items():
        for op in opcoes:
            if op in nomes:
                mapa[chave] = nomes.index(op)
                break
    for obrigatoria in ("carro", "placa", "ano", "preco"):
        if obrigatoria not in mapa:
            raise ValueError(f"Coluna obrigatória não encontrada na planilha: {obrigatoria.upper()}")
    return mapa


def ler_estoque(fonte: bytes | str, nome_arquivo: str = "estoque.csv") -> pd.DataFrame:
    """
    `fonte`: bytes de um arquivo enviado (CSV ou XLSX) ou uma URL de CSV
    publicado do Google Sheets (Arquivo > Compartilhar > Publicar na Web > CSV).
    """
    if isinstance(fonte, str):
        bruto = pd.read_csv(fonte, header=None, dtype=str, keep_default_na=False)
    elif nome_arquivo.lower().endswith((".xlsx", ".xls")):
        bruto = pd.read_excel(io.BytesIO(fonte), header=None, dtype=str).fillna("")
    else:
        texto = fonte.decode("utf-8-sig", errors="replace")
        sep = ";" if texto.splitlines()[0].count(";") > texto.splitlines()[0].count(",") else ","
        bruto = pd.read_csv(io.StringIO(texto), header=None, dtype=str, keep_default_na=False, sep=sep)

    i_cab = _achar_cabecalho(bruto)
    col = _mapear_colunas(bruto.iloc[i_cab].tolist())

    def pega(linha: pd.Series, chave: str) -> str:
        return str(linha.iloc[col[chave]]).strip() if chave in col else ""

    registros, marca_atual = [], ""
    for _, linha in bruto.iloc[i_cab + 1 :].iterrows():
        carro = pega(linha, "carro")
        if not carro:
            continue
        preco = _para_numero(pega(linha, "preco"))
        anuncio = _para_numero(pega(linha, "anuncio"))
        ano_txt = pega(linha, "ano")
        # Linha de título de marca: tem só o nome, sem preço/ano/placa
        if preco is None and anuncio is None and not ano_txt and not pega(linha, "placa"):
            if _norm(carro) not in ("última atualização em:", "ultima atualização em:"):
                marca_atual = carro.upper() if len(carro) <= 3 else carro.title()
            continue
        if preco is None:
            continue
        anos = re.findall(r"\d{4}", ano_txt)
        registros.append(
            {
                "empresa": pega(linha, "empresa") or "–",
                "marca": marca_atual,
                "carro": re.sub(r"\s+", " ", carro),
                "carro_busca": limpar_nome_carro(carro),
                "placa": pega(linha, "placa"),
                "cor": pega(linha, "cor").title(),
                "ano_fab": int(anos[0]) if anos else None,
                "ano_modelo": int(anos[-1]) if anos else None,
                "km": _para_numero(pega(linha, "km")),
                "preco": preco,
                "anuncio": anuncio,
                "categoria": pega(linha, "categoria"),
            }
        )
    df = pd.DataFrame(registros)
    if df.empty:
        raise ValueError("Nenhum carro encontrado na planilha.")
    # Preço de referência para comparar com o mercado: o anunciado, ou a tabela se não houver anúncio
    df["preco_ref"] = df["anuncio"].fillna(df["preco"])
    return df


def classificar(preco_ref: float, mediana: float | None, tolerancia: float = 0.05) -> tuple[str, float | None]:
    """Devolve (status, diferença % vs mediana). Tolerância de ±5%."""
    if not mediana:
        return "Sem referência", None
    dif = (preco_ref - mediana) / mediana * 100
    if dif > tolerancia * 100:
        return "Acima do mercado", dif
    if dif < -tolerancia * 100:
        return "Abaixo do mercado", dif
    return "Alinhado", dif

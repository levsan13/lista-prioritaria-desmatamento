"""Figuras do projeto (matplotlib, fundo claro, cores checadas para daltonismo)."""

from __future__ import annotations

from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

AZUL, LARANJA, VERDE_AGUA = "#257de0", "#f47230", "#00b894"
TEXTO, TEXTO_2, GRADE, CINZA = "#191919", "#666666", "#e6e6e6", "#d9d9d9"
# Rampa ordinal azul (do mais claro ao mais escuro) para o ano de entrada
RAMPA = ["#0e3d7e", "#1b64be", "#338ced", "#84b9f3"]

plt.rcParams.update({
    "font.size": 10, "axes.edgecolor": TEXTO_2, "axes.labelcolor": TEXTO,
    "xtick.color": TEXTO_2, "ytick.color": TEXTO_2, "axes.titlecolor": TEXTO,
    "axes.spines.top": False, "axes.spines.right": False, "figure.dpi": 150,
})


def _grade(ax):
    ax.grid(axis="y", color=GRADE, linewidth=0.8)
    ax.set_axisbelow(True)


def _espalhar(valores: list[float], distancia: float) -> list[float]:
    """Afasta posições de rótulos para que fiquem a pelo menos `distancia` entre si."""
    ordem = np.argsort(valores)
    pos = np.array(valores, dtype=float)[ordem]
    for i in range(1, len(pos)):
        pos[i] = max(pos[i], pos[i - 1] + distancia)
    out = np.empty_like(pos)
    out[ordem] = pos
    return list(out)


def serie_por_grupo(painel: pd.DataFrame, destino: Path) -> pd.DataFrame:
    """Desmatamento anual (km²) por grupo de municípios, com rótulos diretos."""
    grupo = np.select(
        [painel["ano_entrada"].eq(2008).fillna(False).astype(bool),
         painel["ano_entrada"].notna()],
        ["Lista de 2008 (36 municípios)", "Entraram de 2009 a 2024 (56)"],
        default="Nunca listados",
    )
    tab = (painel.assign(grupo=grupo).groupby(["ano", "grupo"])["desmat_km2"].sum()
           .unstack())
    ordem = ["Lista de 2008 (36 municípios)", "Entraram de 2009 a 2024 (56)", "Nunca listados"]
    cores = [AZUL, LARANJA, VERDE_AGUA]
    fig, ax = plt.subplots(figsize=(8, 4.2))
    ultimo = tab.index[-1]
    alturas = _espalhar([tab[n].iloc[-1] for n in ordem], distancia=330)
    for nome, cor, h in zip(ordem, cores, alturas):
        ax.plot(tab.index, tab[nome], color=cor, linewidth=2, marker="o", markersize=3.5)
        ax.annotate(nome, (ultimo, tab[nome].iloc[-1]), xytext=(ultimo + 0.4, h),
                    textcoords="data", va="center", fontsize=9, color=TEXTO)
    _grade(ax)
    ax.set_xlim(tab.index.min() - 0.5, tab.index.max() + 5.2)
    ax.set_ylim(0, None)
    ax.set_xticks(range(2008, 2027, 2))
    ax.set_ylabel("Desmatamento anual (km²)")
    ax.set_xlabel("Ano PRODES (agosto a julho)")
    ax.set_title("Desmatamento anual na Amazônia Legal por grupo de municípios",
                 loc="left", fontsize=11)
    fig.text(0.01, 0.01, "Fonte: PRODES/INPE (TerraBrasilis); lista do MMA (Seixas, 2026).",
             fontsize=8, color=TEXTO_2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(destino, bbox_inches="tight")
    plt.close(fig)
    return tab


def estudo_evento(resultados: dict[str, pd.DataFrame], destino: Path) -> None:
    """Efeitos por ano relativo à entrada, com IC de 95% (bootstrap)."""
    cores = [LARANJA, AZUL]
    fig, ax = plt.subplots(figsize=(8, 4.4))
    desloc = np.linspace(-0.12, 0.12, len(resultados))
    for (nome, ev), cor, dx in zip(resultados.items(), cores, desloc):
        ev = pd.concat([ev, pd.DataFrame({"e": [-1], "att": [0.0], "ic_inf": [0.0],
                                          "ic_sup": [0.0]})]).sort_values("e")
        x = ev["e"] + dx
        ax.vlines(x, ev["ic_inf"], ev["ic_sup"], color=cor, linewidth=2)
        ax.plot(x, ev["att"], "o", color=cor, markersize=6, label=nome,
                markeredgecolor="white", markeredgewidth=1)
    ax.axhline(0, color=TEXTO_2, linewidth=1)
    ax.axvline(-0.5, color=TEXTO_2, linewidth=1, linestyle="--")
    ax.text(-0.4, ax.get_ylim()[1] * 0.95, "entrada na lista", fontsize=8.5,
            color=TEXTO_2, va="top")
    _grade(ax)
    ax.set_xticks(range(-6, 6))
    ax.set_xlabel("Anos em relação ao primeiro ano PRODES após a entrada na lista")
    ax.set_ylabel("Efeito em log(1 + hectares)")
    ax.set_title("Estudo de evento: municípios que entraram na lista de 2009 a 2024",
                 loc="left", fontsize=11)
    ax.legend(frameon=False, loc="lower right", fontsize=9)
    fig.text(0.01, 0.01, "Barras: IC de 95% por bootstrap por município (999 réplicas). Ano -1 é a "
             "referência; na especificação completa, -3 e -2 são zero por construção.",
             fontsize=8, color=TEXTO_2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(destino, bbox_inches="tight")
    plt.close(fig)


def mapa_entradas(malha, painel: pd.DataFrame, contorno, destino: Path) -> None:
    """Mapa dos municípios pelo ano de entrada na lista (rampa ordinal)."""
    import geopandas as gpd

    # Só os municípios cujo interior cai na Amazônia Legal (o Maranhão é dividido)
    pontos = malha.copy()
    pontos["geometry"] = malha.geometry.representative_point()
    dentro = gpd.sjoin(pontos, contorno.to_crs(malha.crs), predicate="within")["code_muni"]
    malha = malha[malha["code_muni"].isin(dentro)]
    entrada = painel.groupby("code_muni")["ano_entrada"].first()
    faixas = pd.cut(entrada.astype(float), bins=[2007, 2008, 2012, 2018, 2024],
                    labels=["2008", "2009–2012", "2017–2018", "2021–2024"])
    m = malha.join(faixas.rename("faixa"), on="code_muni")
    fig, ax = plt.subplots(figsize=(7.5, 6.5))
    m.plot(ax=ax, color="#f2f2f2", edgecolor="white", linewidth=0.2)
    for rotulo, cor in zip(["2008", "2009–2012", "2017–2018", "2021–2024"], RAMPA):
        sel = m[m["faixa"] == rotulo]
        sel.plot(ax=ax, color=cor, edgecolor="white", linewidth=0.3,
                 label=f"{rotulo} ({len(sel)})")
    contorno.boundary.plot(ax=ax, color=TEXTO_2, linewidth=0.8)
    ax.set_axis_off()
    from matplotlib.patches import Patch
    alcas = [Patch(facecolor=c, label=f"{r} ({int((m['faixa'] == r).sum())})")
             for r, c in zip(["2008", "2009–2012", "2017–2018", "2021–2024"], RAMPA)]
    alcas.append(Patch(facecolor="#f2f2f2", edgecolor=CINZA, label="Nunca listados"))
    ax.legend(handles=alcas, title="Ano de entrada na lista", frameon=False,
              loc="lower left", fontsize=9, title_fontsize=9)
    ax.set_title("Municípios prioritários contra o desmatamento na Amazônia, 2008–2024",
                 loc="left", fontsize=11)
    fig.text(0.01, 0.01, "Fonte: lista do MMA (Seixas, 2026); malha municipal IBGE 2020 (geobr).",
             fontsize=8, color=TEXTO_2)
    fig.tight_layout(rect=(0, 0.03, 1, 1))
    fig.savefig(destino, bbox_inches="tight")
    plt.close(fig)

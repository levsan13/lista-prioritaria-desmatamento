"""Montagem do painel município × ano usado na análise."""

from __future__ import annotations

import numpy as np
import pandas as pd

from .data import ANO_ACUMULADO, UFS_AMAZONIA_LEGAL


def montar_painel(prodes: pd.DataFrame, lista: pd.DataFrame,
                  area: pd.DataFrame | None = None) -> pd.DataFrame:
    """Junta o PRODES por município com a data de entrada na lista prioritária.

    - `ano` é o ano PRODES (agosto do ano anterior a julho do ano).
    - `g` é o primeiro ano PRODES inteiramente posterior à entrada na lista: um
      município listado em 2017 tem g = 2018. As portarias saíram em datas diferentes
      ao longo do ano, então o ano da entrada é tratado como ano-base.
    - `y` = log(1 + desmatamento em hectares).
    - `acum_2007_ha` é o desmatamento acumulado até julho de 2007.
    """
    df = prodes.copy()
    df = df[(df["code_muni"] // 100000).isin(UFS_AMAZONIA_LEGAL)]
    acum = (df[df["ano"] == ANO_ACUMULADO].set_index("code_muni")["desmat_ha"]
            .rename("acum_2007_ha"))
    df = df[df["ano"] > ANO_ACUMULADO].copy()
    df = df.join(acum, on="code_muni")

    entrada = lista.set_index("code_muni")["primeiro_ano"].astype("Int64")
    df["ano_entrada"] = df["code_muni"].map(entrada).astype("Int64")
    df["g"] = (df["ano_entrada"] + 1).astype(float)
    df["uf"] = (df["code_muni"] // 100000).map(UFS_AMAZONIA_LEGAL)
    df["desmat_km2"] = df["desmat_ha"] / 100
    df["y"] = np.log1p(df["desmat_ha"])
    if area is not None:
        df = df.join(area.set_index("code_muni")["area_km2"], on="code_muni")
    return df.sort_values(["code_muni", "ano"]).reset_index(drop=True)


def amostra_comparavel(painel: pd.DataFrame, ano_ref: int = 2008,
                       minimo_ha: int = 100) -> pd.DataFrame:
    """Mantém municípios com desmatamento relevante antes de qualquer entrada analisada.

    O critério usa só o ano `ano_ref` (2008), anterior a todas as coortes da análise
    principal, para não selecionar a amostra com informação pós-tratamento.
    """
    ref = painel.loc[painel["ano"] == ano_ref].set_index("code_muni")["desmat_ha"]
    manter = ref[ref >= minimo_ha].index
    return painel[painel["code_muni"].isin(manter)].copy()

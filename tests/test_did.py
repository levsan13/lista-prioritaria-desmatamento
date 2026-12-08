import numpy as np
import pandas as pd
import pytest

from listaprio.did import callaway_santanna, em_porcentagem


def _painel_simulado(efeito=-0.5, n_nunca=200, coortes=(2012, 2015, 2018), n_por=40,
                     tendencia_tratados=0.0, semente=1):
    """Painel com efeito constante após a entrada e choques comuns por ano."""
    rng = np.random.default_rng(semente)
    anos = np.arange(2008, 2024)
    choque_ano = rng.normal(0, 0.3, len(anos))
    linhas = []
    gs = [np.nan] * n_nunca + [g for g in coortes for _ in range(n_por)]
    for i, g in enumerate(gs):
        a_i = rng.normal(5, 1)
        for j, t in enumerate(anos):
            y = a_i + choque_ano[j] + rng.normal(0, 0.2)
            if not np.isnan(g):
                y += tendencia_tratados * (t - 2008)
                if t >= g:
                    y += efeito
            linhas.append((i, t, y, g))
    return pd.DataFrame(linhas, columns=["code_muni", "ano", "y", "g"])


def test_recupera_efeito_conhecido():
    df = _painel_simulado(efeito=-0.5)
    r = callaway_santanna(df, n_boot=99)
    assert r.agregado["att_pos"] == pytest.approx(-0.5, abs=0.05)
    lo, hi = r.agregado["att_pos_ic"]
    assert lo < -0.5 < hi
    # sem efeito antes da entrada
    assert abs(r.agregado["media_pre"]) < 0.05


def test_efeito_zero_quando_nao_ha_tratamento():
    df = _painel_simulado(efeito=0.0, semente=3)
    r = callaway_santanna(df, n_boot=99)
    lo, hi = r.agregado["att_pos_ic"]
    assert lo < 0 < hi


def test_ajuste_por_trajetoria_reduz_vies_de_tendencia():
    # Tratados com tendência própria: o DiD simples erra, o ajuste por defasagens corrige em parte
    df = _painel_simulado(efeito=0.0, tendencia_tratados=0.1, semente=5)
    simples = callaway_santanna(df, n_boot=49)
    assert simples.agregado["media_pre"] < -0.2  # tendência aparece antes da entrada
    ajustado = callaway_santanna(df, n_boot=49, defasagens=(1, 2, 3), pre=(-6, -4))
    # e = -2 e e = -3 são zero por construção com essas defasagens
    ev = ajustado.evento.set_index("e")
    assert abs(ev.loc[-2, "att"]) < 1e-8 and abs(ev.loc[-3, "att"]) < 1e-8


def test_celula_igual_a_diferenca_de_medias_manual():
    df = _painel_simulado(semente=7)
    r = callaway_santanna(df, n_boot=9)
    cel = r.att_gt.query("g == 2015 and t == 2016").iloc[0]
    largo = df.pivot(index="code_muni", columns="ano", values="y")
    g = df.groupby("code_muni")["g"].first()
    d = largo[2016] - largo[2014]
    trat = g == 2015
    ctrl = g.isna() | (g > 2016)
    esperado = d[trat].mean() - d[ctrl].mean()
    assert cel["att"] == pytest.approx(esperado)
    assert cel["n_controles"] == ctrl.sum()


def test_covariavel_categorica_vira_indicadoras():
    df = _painel_simulado(semente=11)
    df["uf"] = np.where(df["code_muni"] % 2 == 0, "PA", "MT")
    r = callaway_santanna(df, n_boot=19, covariaveis=("uf",))
    assert r.agregado["att_pos"] == pytest.approx(-0.5, abs=0.06)


def test_painel_desbalanceado_e_recusado():
    df = _painel_simulado().iloc[:-1]
    with pytest.raises(ValueError):
        callaway_santanna(df, n_boot=9)


def test_em_porcentagem():
    assert em_porcentagem(0.0) == 0.0
    assert em_porcentagem(np.log(1.5)) == pytest.approx(50.0)

"""Diferenças em diferenças com adoção escalonada (Callaway e Sant'Anna, 2021).

Implementação enxuta e sem covariáveis, escrita para ser lida:

    ATT(g, t) = E[Y_t - Y_{g-1} | G = g] - E[Y_t - Y_{g-1} | C_{g,t}]

em que G é o primeiro ano tratado do município e o grupo de comparação C_{g,t} reúne
os municípios ainda não tratados em max(t, g-1) (incluindo os nunca tratados). Todos
os efeitos usam o mesmo ano-base g-1 (base "universal"), inclusive os de antes do
tratamento, que servem de teste de tendências paralelas.

A inferência usa bootstrap por município (reamostragem de unidades com reposição),
o que respeita a correlação serial dentro de cada município.

Referência: Callaway, B.; Sant'Anna, P. H. C. (2021). Difference-in-differences with
multiple time periods. Journal of Econometrics, 225(2), 200-230.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

NUNCA = np.inf


@dataclass
class ResultadoDiD:
    att_gt: pd.DataFrame        # g, t, e, att, n_tratados, n_controles
    evento: pd.DataFrame        # e, att, ic_inf, ic_sup, n_coortes
    agregado: dict              # efeito médio pós e média dos pré, com IC
    reps_evento: np.ndarray     # B × len(evento): réplicas do bootstrap


def _matrizes(painel: pd.DataFrame, unidade: str, tempo: str, y: str, coorte: str,
              covariaveis: tuple[str, ...] = ()):
    largo = painel.pivot(index=unidade, columns=tempo, values=y).sort_index()
    if largo.isna().any().any():
        raise ValueError("O painel precisa ser balanceado (sem valores faltando).")
    por_unidade = painel.groupby(unidade).first().reindex(largo.index)
    g = por_unidade[coorte].astype(float).fillna(NUNCA)
    if covariaveis:
        Z = pd.get_dummies(por_unidade[list(covariaveis)], drop_first=True, dtype=float)
        Z = Z.to_numpy(float)
    else:
        Z = np.empty((len(largo), 0))
    return largo.to_numpy(float), g.to_numpy(float), np.array(largo.columns, dtype=int), Z


def _celulas(G: np.ndarray, anos: np.ndarray, controle: str,
             defasagens: tuple[int, ...] = ()) -> list[tuple]:
    """Lista as células (g, t) estimáveis com os índices de colunas e máscaras.

    Com `defasagens`, cada célula leva também os índices das colunas y_{g-k}
    usadas como covariáveis; coortes sem esses anos observados ficam de fora.
    """
    pos = {a: i for i, a in enumerate(anos)}
    coortes = sorted(c for c in np.unique(G) if np.isfinite(c))
    celulas = []
    for g in coortes:
        base = int(g) - 1
        if base not in pos:
            continue  # sem período pré-tratamento observado
        if any(int(g) - k not in pos for k in defasagens):
            continue
        ix = [pos[int(g) - k] for k in defasagens]
        trat = G == g
        for t in anos:
            if t == base:
                continue
            ultimo = max(int(t), base)
            if controle == "ainda_nao_tratados":
                ctrl = (G > ultimo) & (G != g)
            elif controle == "nunca_tratados":
                ctrl = ~np.isfinite(G)
            else:
                raise ValueError(controle)
            if ctrl.sum() == 0:
                continue
            celulas.append((int(g), int(t), pos[t], pos[base], trat, ctrl, ix))
    return celulas


def _att_celulas(Y: np.ndarray, celulas: list[tuple], pesos: np.ndarray,
                 Z: np.ndarray | None = None) -> np.ndarray:
    """ATT de cada célula com pesos de unidade (contagens do bootstrap).

    Sem covariáveis, é a diferença de médias das variações. Com defasagens, usa o
    ajuste por regressão de Callaway e Sant'Anna: a variação dos controles é
    regredida (MQO ponderado) nas defasagens, e o contrafactual dos tratados é a
    previsão dessa regressão.
    """
    out = np.empty(len(celulas))
    for k, (_, _, it, ib, trat, ctrl, ix) in enumerate(celulas):
        d = Y[:, it] - Y[:, ib]
        wt, wc = pesos * trat, pesos * ctrl
        st, sc = wt.sum(), wc.sum()
        if st == 0 or sc == 0:
            out[k] = np.nan
            continue
        sem_cov = Z is None or Z.shape[1] == 0
        if not ix and sem_cov:
            out[k] = (wt @ d) / st - (wc @ d) / sc
            continue
        partes = [np.ones(len(d))] + [Y[:, j] for j in ix]
        if not sem_cov:
            partes.append(Z)
        X = np.column_stack(partes)
        sw = np.sqrt(wc)
        beta, *_ = np.linalg.lstsq(X * sw[:, None], d * sw, rcond=None)
        out[k] = (wt @ (d - X @ beta)) / st
    return out


def _agregar_evento(att: np.ndarray, celulas: list[tuple], n_trat: np.ndarray,
                    eventos: np.ndarray) -> np.ndarray:
    """Média dos ATT(g, t) por tempo relativo e = t - g, ponderada pelo tamanho da coorte."""
    e_cel = np.array([t - g for g, t, *_ in celulas])
    out = np.full(len(eventos), np.nan)
    for i, e in enumerate(eventos):
        m = (e_cel == e) & np.isfinite(att)
        if m.any():
            out[i] = np.average(att[m], weights=n_trat[m])
    return out


def callaway_santanna(painel: pd.DataFrame, *, unidade: str = "code_muni",
                      tempo: str = "ano", y: str = "y", coorte: str = "g",
                      controle: str = "ainda_nao_tratados", janela: tuple[int, int] = (-6, 5),
                      pos: tuple[int, int] = (0, 4), pre: tuple[int, int] = (-6, -2),
                      defasagens: tuple[int, ...] = (), covariaveis: tuple[str, ...] = (),
                      n_boot: int = 999, semente: int = 42) -> ResultadoDiD:
    """Estima ATT(g, t), o estudo de evento e o efeito médio, com IC de 95% por bootstrap.

    `coorte` traz o primeiro ano tratado de cada unidade (NaN para nunca tratadas).
    O efeito médio pós-tratamento é a média simples dos efeitos de evento em
    e = pos[0], ..., pos[1]; a média pré é o mesmo para e = pre[0], ..., pre[1].

    `defasagens` = (1, 2, 3) compara cada coorte com controles de trajetória parecida
    antes da entrada, condicionando em y_{g-1}, y_{g-2} e y_{g-3}. Nesse caso os efeitos
    pré em e = -2 e e = -3 são zero por construção, e só e <= -4 testa algo.

    `covariaveis` são colunas fixas por unidade (por exemplo a UF) que entram na
    mesma regressão; colunas de texto viram variáveis indicadoras.
    """
    Y, G, anos, Z = _matrizes(painel, unidade, tempo, y, coorte, tuple(covariaveis))
    celulas = _celulas(G, anos, controle, tuple(defasagens))
    if not celulas:
        raise ValueError("Nenhuma célula (g, t) estimável.")
    um = np.ones(len(G))
    n_trat = np.array([c[4].sum() for c in celulas], dtype=float)
    att = _att_celulas(Y, celulas, um, Z)

    eventos = np.arange(janela[0], janela[1] + 1)
    eventos = eventos[eventos != -1]  # e = -1 é o ano-base (efeito zero por construção)
    es = _agregar_evento(att, celulas, n_trat, eventos)

    def resumos(es_vec):
        mp = (eventos >= pos[0]) & (eventos <= pos[1])
        mq = (eventos >= pre[0]) & (eventos <= pre[1])
        return np.nanmean(es_vec[mp]), np.nanmean(es_vec[mq])

    rng = np.random.default_rng(semente)
    reps = np.empty((n_boot, len(eventos)))
    reps_res = np.empty((n_boot, 2))
    n = len(G)
    for b in range(n_boot):
        pesos = np.bincount(rng.integers(0, n, n), minlength=n).astype(float)
        att_b = _att_celulas(Y, celulas, pesos, Z)
        reps[b] = _agregar_evento(att_b, celulas, n_trat, eventos)
        reps_res[b] = resumos(reps[b])

    ic = np.nanpercentile(reps, [2.5, 97.5], axis=0)
    e_cel = np.array([t - g for g, t, *_ in celulas])
    n_coortes = [int(((e_cel == e) & np.isfinite(att)).astype(bool).sum()) for e in eventos]
    evento = pd.DataFrame({"e": eventos, "att": es, "ic_inf": ic[0], "ic_sup": ic[1],
                           "n_coortes": n_coortes})

    pos_hat, pre_hat = resumos(es)
    ic_pos = np.nanpercentile(reps_res[:, 0], [2.5, 97.5])
    ic_pre = np.nanpercentile(reps_res[:, 1], [2.5, 97.5])
    agregado = {
        "att_pos": float(pos_hat), "att_pos_ic": [float(ic_pos[0]), float(ic_pos[1])],
        "media_pre": float(pre_hat), "media_pre_ic": [float(ic_pre[0]), float(ic_pre[1])],
        "janela_pos": list(pos), "janela_pre": list(pre), "n_boot": n_boot,
        "controle": controle, "defasagens": list(defasagens),
        "covariaveis": list(covariaveis),
        "n_municipios": int(n),
        "coortes_usadas": {int(g): int((G == g).sum()) for g in sorted({c[0] for c in celulas})},
    }
    agregado["n_tratados"] = int(sum(agregado["coortes_usadas"].values()))
    att_gt = pd.DataFrame({"g": [c[0] for c in celulas], "t": [c[1] for c in celulas],
                           "e": e_cel, "att": att, "n_tratados": n_trat.astype(int),
                           "n_controles": [int(c[5].sum()) for c in celulas]})
    return ResultadoDiD(att_gt=att_gt, evento=evento, agregado=agregado, reps_evento=reps)


def em_porcentagem(x: float) -> float:
    """Converte um efeito em log(1 + y) na variação percentual aproximada."""
    return float(np.expm1(x) * 100)

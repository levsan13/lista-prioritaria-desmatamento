"""Roda a análise de ponta a ponta e grava resultados e figuras.

Uso:
    python scripts/rodar_analise.py            # usa os dados processados em data/processed
    python scripts/rodar_analise.py --baixar   # baixa os dados brutos de novo e confere

A malha municipal (geobr) é baixada para data/raw na primeira execução.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd

RAIZ = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(RAIZ / "src"))

from listaprio import data, graficos  # noqa: E402
from listaprio.did import callaway_santanna, em_porcentagem  # noqa: E402
from listaprio.painel import amostra_comparavel, montar_painel  # noqa: E402

PROC = RAIZ / "data" / "processed"
BRUTO = RAIZ / "data" / "raw"
FIG = RAIZ / "figures"
RES = RAIZ / "results"

COVS_FRONTEIRA = ("uf", "frac_desmat_2007", "log_area")
TRAJETORIA = (1, 2, 3)
PRE_TRAJ = (-6, -4)  # com y_{g-1..g-3} como covariáveis, só e <= -4 testa tendências


def atualizar_processados() -> None:
    """Baixa os brutos, refaz os processados e informa diferenças com a versão gravada."""
    caminhos = data.baixar_dados_brutos(BRUTO, forcar=True)
    prodes = data.ler_prodes_arquivos(caminhos["prodes"], caminhos["prodes_nomes"])
    lista = data.resumir_lista(pd.read_csv(caminhos["lista"], dtype={"portaria": str}))
    for nome, novo in [("prodes_municipios_ha.csv", prodes),
                       ("lista_prioritaria_amazonia.csv", lista)]:
        destino = PROC / nome
        if destino.exists():
            antigo = pd.read_csv(destino)
            igual = antigo.astype(str).equals(novo.astype(str).reset_index(drop=True))
            print(f"{nome}: {'igual à versão gravada' if igual else 'MUDOU em relação à versão gravada'}")
        novo.to_csv(destino, index=False)


def carregar_painel() -> tuple[pd.DataFrame, object, object]:
    caminhos = data.baixar_malha(BRUTO)  # só baixa o que faltar
    malha = data.ler_malha(BRUTO)
    import geopandas as gpd
    contorno = gpd.read_file(caminhos["amazonia_legal"])
    prodes = pd.read_csv(PROC / "prodes_municipios_ha.csv")
    lista = pd.read_csv(PROC / "lista_prioritaria_amazonia.csv")
    painel = montar_painel(prodes, lista, area=malha[["code_muni", "area_km2"]])
    painel["frac_desmat_2007"] = (painel["acum_2007_ha"] / 100) / painel["area_km2"]
    painel["log_area"] = np.log(painel["area_km2"])
    return painel, malha, contorno


def linha(nome: str, r, escala: str = "log") -> dict:
    a = r.agregado
    d = {"especificacao": nome, "municipios": a["n_municipios"], "tratados": a["n_tratados"],
         "efeito_pos": a["att_pos"], "ic95_inf": a["att_pos_ic"][0], "ic95_sup": a["att_pos_ic"][1],
         "media_pre": a["media_pre"], "pre_ic95_inf": a["media_pre_ic"][0],
         "pre_ic95_sup": a["media_pre_ic"][1], "janela_pre": f"{a['janela_pre'][0]} a {a['janela_pre'][1]}"}
    if escala == "log":
        d["efeito_pos_pct"] = em_porcentagem(a["att_pos"])
        d["ic95_pct"] = [em_porcentagem(a["att_pos_ic"][0]), em_porcentagem(a["att_pos_ic"][1])]
    d["escala"] = escala
    return d


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--baixar", action="store_true", help="baixa os dados brutos de novo")
    ap.add_argument("--n-boot", type=int, default=999)
    args = ap.parse_args()
    FIG.mkdir(exist_ok=True)
    RES.mkdir(exist_ok=True)
    if args.baixar:
        atualizar_processados()

    t0 = time.time()
    painel, malha, contorno = carregar_painel()
    comparavel = amostra_comparavel(painel)
    # A lista de 2008 não tem ano PRODES anterior à entrada nesta série (começa em 2008),
    # então fica fora da estimação: sem período pré, não há como checar tendências.
    principal = comparavel[comparavel["g"] != 2009]
    completo = painel[painel["g"] != 2009]
    nb = args.n_boot

    especs = [
        ("1. Sem ajuste", principal, {}),
        ("2. Mesma UF", principal, {"covariaveis": ("uf",)}),
        ("3. Mesma UF e fronteira parecida", principal, {"covariaveis": COVS_FRONTEIRA}),
        ("4. Trajetória parecida antes da entrada", principal,
         {"defasagens": TRAJETORIA, "pre": PRE_TRAJ}),
        ("5. Completa (UF, fronteira e trajetória)", principal,
         {"defasagens": TRAJETORIA, "covariaveis": COVS_FRONTEIRA, "pre": PRE_TRAJ}),
        ("6. Completa, só nunca listados como controle", principal,
         {"defasagens": TRAJETORIA, "covariaveis": COVS_FRONTEIRA, "pre": PRE_TRAJ,
          "controle": "nunca_tratados"}),
        ("7. Completa, todos os municípios", completo,
         {"defasagens": TRAJETORIA, "covariaveis": COVS_FRONTEIRA, "pre": PRE_TRAJ}),
    ]
    tabela, eventos = [], {}
    for nome, dados, kw in especs:
        r = callaway_santanna(dados, n_boot=nb, **kw)
        tabela.append(linha(nome, r))
        eventos[nome] = r.evento
        r.evento.to_csv(RES / f"estudo_evento_{nome.split('.')[0]}.csv", index=False)
        print(f"{nome}: {r.agregado['att_pos']:+.3f} {np.round(r.agregado['att_pos_ic'], 3)}")

    # Mesma especificação completa com o desmatamento em km² (escala original)
    niveis = principal.assign(y=principal["desmat_km2"])
    r = callaway_santanna(niveis, n_boot=nb, defasagens=TRAJETORIA,
                          covariaveis=COVS_FRONTEIRA, pre=PRE_TRAJ)
    tabela.append(linha("8. Completa, em km² por ano", r, escala="km2"))

    tab = pd.DataFrame(tabela)
    tab.to_csv(RES / "tabela_especificacoes.csv", index=False)
    principal_r = callaway_santanna(principal, n_boot=nb, defasagens=TRAJETORIA,
                                    covariaveis=COVS_FRONTEIRA, pre=PRE_TRAJ)
    principal_r.att_gt.to_csv(RES / "att_gt_especificacao_completa.csv", index=False)

    serie = graficos.serie_por_grupo(painel, FIG / "serie_desmatamento.png")
    serie.to_csv(RES / "serie_por_grupo_km2.csv")
    graficos.estudo_evento({"Sem ajuste": eventos["1. Sem ajuste"],
                            "Completa (UF, fronteira e trajetória)":
                                eventos["5. Completa (UF, fronteira e trajetória)"]},
                           FIG / "estudo_evento.png")
    graficos.mapa_entradas(malha, painel, contorno, FIG / "mapa_entradas.png")

    total = serie.sum(axis=1)
    resumo = {
        "periodo": [int(painel["ano"].min()), int(painel["ano"].max())],
        "municipios_painel": int(painel["code_muni"].nunique()),
        "municipios_amostra_comparavel": int(comparavel["code_muni"].nunique()),
        "municipios_ja_listados": int(painel.groupby("code_muni")["ano_entrada"].first().notna().sum()),
        "participacao_lista2008": {int(a): float(serie.loc[a, "Lista de 2008 (36 municípios)"] / total[a])
                                   for a in (2008, 2026)},
        "desmatamento_total_km2": {int(a): float(total[a]) for a in (2008, 2021, 2026)},
        "especificacoes": tabela,
        "principal": principal_r.agregado,
        "n_boot": nb,
        "segundos": round(time.time() - t0, 1),
    }
    with open(RES / "resultados.json", "w", encoding="utf-8") as f:
        json.dump(resumo, f, ensure_ascii=False, indent=2, default=float)
    print(json.dumps({k: resumo[k] for k in ("participacao_lista2008", "desmatamento_total_km2",
                                              "segundos")}, indent=1))


if __name__ == "__main__":
    main()

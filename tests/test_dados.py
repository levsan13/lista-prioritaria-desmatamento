import json
from pathlib import Path

import pandas as pd

from listaprio.data import ler_prodes, resumir_lista
from listaprio.painel import amostra_comparavel, montar_painel

FIX = Path(__file__).parent / "fixtures"


def test_ler_prodes_formato_terrabrasilis():
    dados = json.loads((FIX / "prodes_mini.json").read_text(encoding="utf-8"))
    nomes = json.loads((FIX / "prodes_mini_loinames.json").read_text(encoding="utf-8"))
    df = ler_prodes(dados, nomes)
    assert list(df.columns) == ["code_muni", "ano", "desmat_ha"]
    tab = df.set_index(["code_muni", "ano"])["desmat_ha"]
    # áreas em km² viram hectares, com soma de feições repetidas no mesmo ano
    assert tab[(1500602, 2007)] == 591607
    assert tab[(1500602, 2009)] == 3889  # duas feições: 38,88 km² + 0,007 km²
    # município sem registro no ano recebe zero
    assert tab[(1100015, 2009)] == 0
    # recortes que não são município (UF) ficam de fora
    assert set(df["code_muni"]) == {1100015, 1500602}


def test_resumir_lista_formato_zenodo():
    lista = pd.read_csv(FIX / "priority_list_mini.csv")
    r = resumir_lista(lista).set_index("code_muni")
    assert r.loc[1505502, "primeiro_ano"] == 2008        # Paragominas
    assert r.loc[1505502, "primeiro_ano_monitorado"] == 2010
    assert r.loc[1505502, "ultimo_ano"] == 2024          # voltou à lista em 2024
    assert r.loc[1503606, "primeiro_ano"] == 2017        # Itaituba
    assert pd.isna(r.loc[1503606, "primeiro_ano_monitorado"])
    assert 5200000 not in r.index                        # linha do Cerrado ignorada


def test_montar_painel_define_coorte_e_amostra():
    prodes = pd.DataFrame({
        "code_muni": [1500602] * 4 + [1100015] * 4 + [5220207] * 4,
        "ano": [2007, 2008, 2009, 2010] * 3,
        "desmat_ha": [1000, 500, 400, 300, 800, 50, 60, 70, 0, 0, 0, 0],
    })
    lista = pd.DataFrame({"code_muni": [1500602], "primeiro_ano": [2008]})
    p = montar_painel(prodes, lista)
    assert 5220207 not in set(p["code_muni"])            # Goiás não é Amazônia Legal
    assert set(p["ano"]) == {2008, 2009, 2010}            # 2007 vira o acumulado
    linha = p[(p.code_muni == 1500602) & (p.ano == 2009)].iloc[0]
    assert linha["g"] == 2009 and linha["acum_2007_ha"] == 1000
    assert p[p.code_muni == 1100015]["g"].isna().all()
    s = amostra_comparavel(p, minimo_ha=100)
    assert set(s["code_muni"]) == {1500602}

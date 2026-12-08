"""Download e leitura dos dados públicos usados no projeto.

Fontes:
- PRODES/INPE (TerraBrasilis): incremento anual de desmatamento por município na
  Amazônia Legal, o mesmo arquivo que alimenta o painel oficial do TerraBrasilis.
- Lista de municípios prioritários do MMA, compilada a partir das portarias publicadas
  no DOU (Seixas, 2026, Zenodo, doi:10.5281/zenodo.24092794, licença MIT).
- Malha municipal do IBGE (2020), distribuída pelo pacote geobr (Ipea).
"""

from __future__ import annotations

import json
import urllib.request
from pathlib import Path

import numpy as np
import pandas as pd

PRODES_BASE = "https://terrabrasilis.dpi.inpe.br/app/prodes/dashboard/deforestation/files"
PRODES_DATA_URL = f"{PRODES_BASE}/data/prodes_legal_amazon.json"
PRODES_NAMES_URL = f"{PRODES_BASE}/config/loinames/prodes_legal_amazon.json"
PRIORITY_URL = "https://zenodo.org/records/24092794/files/priority_list.csv?download=1"
GEOBR_URL = "https://github.com/ipeaGIT/geobr/releases/download/v1.7.0/{name}"

# Estados da Amazônia Legal (códigos IBGE de UF)
UFS_AMAZONIA_LEGAL = {11: "RO", 12: "AC", 13: "AM", 14: "RR", 15: "PA", 16: "AP",
                      17: "TO", 21: "MA", 51: "MT"}

# Identificador do recorte "município" no arquivo do TerraBrasilis
_LOI_MUNICIPIO = 2
# Primeiro ano com incremento anual por município; o período anterior é o acumulado até 2007
ANO_ACUMULADO = 2007


def _baixar(url: str, destino: Path, forcar: bool = False) -> Path:
    destino.parent.mkdir(parents=True, exist_ok=True)
    if destino.exists() and not forcar:
        return destino
    req = urllib.request.Request(url, headers={"User-Agent": "lista-prioritaria-desmatamento"})
    with urllib.request.urlopen(req, timeout=120) as resp:
        destino.write_bytes(resp.read())
    return destino


def baixar_malha(pasta: Path, forcar: bool = False) -> dict[str, Path]:
    """Baixa a malha municipal 2020 dos estados da Amazônia Legal e o contorno da região."""
    pasta = Path(pasta)
    caminhos = {}
    for uf in UFS_AMAZONIA_LEGAL:
        nome = f"{uf}municipality_2020_simplified.gpkg"
        caminhos[f"malha_{uf}"] = _baixar(GEOBR_URL.format(name=nome), pasta / nome, forcar)
    nome = "amazonia_legal_simplified.gpkg"
    caminhos["amazonia_legal"] = _baixar(GEOBR_URL.format(name=nome), pasta / nome, forcar)
    return caminhos


def baixar_dados_brutos(pasta: Path, forcar: bool = False) -> dict[str, Path]:
    """Baixa todos os arquivos brutos para `pasta` e devolve os caminhos."""
    pasta = Path(pasta)
    caminhos = {
        "prodes": _baixar(PRODES_DATA_URL, pasta / "prodes_legal_amazon.json", forcar),
        "prodes_nomes": _baixar(PRODES_NAMES_URL, pasta / "prodes_legal_amazon_loinames.json", forcar),
        "lista": _baixar(PRIORITY_URL, pasta / "priority_list.csv", forcar),
    }
    caminhos.update(baixar_malha(pasta, forcar))
    return caminhos


def _arredondar_ha(area_km2: float) -> int:
    """km² para hectares inteiros, arredondando metade para cima (como Math.round)."""
    return int(np.floor(area_km2 * 100 + 0.5))


def ler_prodes(dados: dict, nomes: dict) -> pd.DataFrame:
    """Converte o JSON do TerraBrasilis em painel longo município × ano.

    Devolve as colunas code_muni, ano e desmat_ha. O ano é o ano em que termina o
    período PRODES (agosto a julho): 2009 cobre ago/2008 a jul/2009. A linha de
    ano 2007 traz o desmatamento acumulado até julho de 2007. Municípios sem
    registro num ano recebem 0.
    """
    recorte = next(l for l in nomes["lois"] if l["gid"] == _LOI_MUNICIPIO)
    ibge = {n["gid"]: int(n["codibge"]) for n in recorte["loinames"]}

    soma: dict[tuple[int, int], float] = {}
    anos: set[int] = set()
    for periodo in dados["periods"]:
        ano = int(periodo["endDate"]["year"])
        anos.add(ano)
        for f in periodo["features"]:
            if f["loi"] != _LOI_MUNICIPIO:
                continue
            chave = (ibge[f["loiname"]], ano)
            soma[chave] = soma.get(chave, 0.0) + sum(a["area"] for a in f["areas"])

    codigos = sorted({c for c, _ in soma})
    linhas = [(c, a, _arredondar_ha(soma.get((c, a), 0.0)))
              for c in codigos for a in sorted(anos)]
    return pd.DataFrame(linhas, columns=["code_muni", "ano", "desmat_ha"])


def ler_prodes_arquivos(caminho_dados: Path, caminho_nomes: Path) -> pd.DataFrame:
    with open(caminho_dados, encoding="utf-8") as f:
        dados = json.load(f)
    with open(caminho_nomes, encoding="utf-8") as f:
        nomes = json.load(f)
    return ler_prodes(dados, nomes)


def resumir_lista(lista: pd.DataFrame, bioma: str = "Amazônia") -> pd.DataFrame:
    """Resume a série anual da lista em um registro por município.

    `lista` segue o formato de priority_list.csv (uma linha por município e ano em
    que ele aparece em alguma das listas). Devolve o primeiro e o último ano como
    prioritário e o primeiro ano na lista de desmatamento monitorado e sob controle.
    """
    df = lista[lista["biome"] == bioma].copy()
    for col in ("year", "priority", "monitored"):
        df[col] = pd.to_numeric(df[col]).astype(int)
    prio = df[df["priority"] == 1].groupby("code_muni")["year"].agg(["min", "max"])
    mon = df[df["monitored"] == 1].groupby("code_muni")["year"].min()
    info = df.groupby("code_muni")[["uf", "name_muni"]].first()
    out = info.join(prio).join(mon.rename("primeiro_ano_monitorado"))
    out = out.rename(columns={"name_muni": "nome", "min": "primeiro_ano", "max": "ultimo_ano"})
    out = out.reset_index()
    for col in ("primeiro_ano", "ultimo_ano", "primeiro_ano_monitorado"):
        out[col] = out[col].astype("Int64")
    return out[["code_muni", "uf", "nome", "primeiro_ano", "ultimo_ano", "primeiro_ano_monitorado"]]


def ler_malha(pasta: Path) -> "geopandas.GeoDataFrame":  # noqa: F821
    """Lê a malha municipal 2020 dos estados da Amazônia Legal e calcula a área em km²."""
    import geopandas as gpd

    partes = [gpd.read_file(Path(pasta) / f"{uf}municipality_2020_simplified.gpkg")
              for uf in UFS_AMAZONIA_LEGAL]
    malha = pd.concat(partes, ignore_index=True)
    malha = gpd.GeoDataFrame(malha, geometry="geom" if "geom" in malha else "geometry",
                             crs=partes[0].crs)
    malha["code_muni"] = malha["code_muni"].astype(int)
    # Albers cônica equivalente usada pelo IBGE para o Brasil (área em km²)
    albers = ("+proj=aea +lat_0=-12 +lon_0=-54 +lat_1=-2 +lat_2=-22 "
              "+x_0=5000000 +y_0=10000000 +ellps=GRS80 +units=m +no_defs")
    malha["area_km2"] = malha.to_crs(albers).area / 1e6
    return malha[["code_muni", "name_muni", "abbrev_state", "area_km2", malha.geometry.name]]

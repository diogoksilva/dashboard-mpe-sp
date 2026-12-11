"""Filtra os dados de CNPJ para SP, classifica os pequenos negócios e agrega por município.

Uso:
    python -m src.etl.transform            # reaproveita a etapa pesada já processada
    python -m src.etl.transform --refazer  # relê os arquivos brutos da RFB

Saídas em data/processed/ (as quatro últimas são as que o dashboard lê):
    estabelecimentos_sp.parquet   estabelecimentos ativos de SP com porte, MEI e CNAE
    pequenos_negocios.parquet     contagem por município x categoria x seção CNAE
    municipios_sp.parquet         código IBGE, nome, regiões (IBGE e DRS) e população
    malha_sp.geojson              malha municipal simplificada
    malha_drs.geojson             contorno dos 17 Departamentos Regionais de Saúde

Unidade de contagem: estabelecimento ativo (cada CNPJ completo, matriz ou filial),
localizado no município. Uma empresa com filiais em várias cidades conta em cada uma.
"""

import argparse
from typing import Callable

import pandas as pd
import requests

from . import config, regioes_saude
from .utils import categoria_pequeno_negocio, normaliza_nome, secao_cnae

ARQUIVO_BASE = config.PROCESSED_DIR / "estabelecimentos_sp.parquet"
ARQUIVO_AGREGADO = config.PROCESSED_DIR / "pequenos_negocios.parquet"
ARQUIVO_MUNICIPIOS = config.PROCESSED_DIR / "municipios_sp.parquet"
ARQUIVO_MALHA = config.PROCESSED_DIR / "malha_sp.geojson"

COLUNAS_BASE = ["cnpj_basico", "municipio_rfb", "cnae_fiscal_principal", "porte", "opcao_mei"]

# Nomes da RFB que não batem com o IBGE mesmo após normalizar (preencher se surgir algum).
ALIASES_MUNICIPIOS: dict[str, str] = {}


def _ler_particionado(
    prefixo: str,
    colunas: list[str],
    usar: list[str],
    filtro: Callable[[pd.DataFrame], pd.DataFrame],
) -> pd.DataFrame:
    """Lê em blocos, mantendo só as colunas e linhas úteis para caber na memória."""
    partes = []
    for i in range(config.ARQUIVOS_PARTICIONADOS[prefixo]):
        caminho = config.RAW_DIR / f"{prefixo}{i}"
        if not caminho.exists():
            raise FileNotFoundError(f"{caminho} não encontrado; rode python -m src.etl.download")
        partes.extend(filtro(bloco) for bloco in _ler_blocos(caminho, colunas, usar))
    return pd.concat(partes, ignore_index=True)


def _ler_blocos(caminho, colunas: list[str], usar: list[str]):
    return pd.read_csv(
        caminho,
        sep=";",
        header=None,
        names=colunas,
        usecols=usar,
        encoding="latin1",
        dtype=str,
        chunksize=1_000_000,
    )


def _ler_unico(nome: str, colunas: list[str]) -> pd.DataFrame:
    return pd.read_csv(
        config.RAW_DIR / nome,
        sep=";",
        header=None,
        names=colunas,
        encoding="latin1",
        dtype=str,
    )


def montar_base_sp() -> pd.DataFrame:
    """Estabelecimentos ativos em SP, com porte da empresa e opção pelo MEI."""
    estabelecimentos = _ler_particionado(
        "Estabelecimentos",
        config.COLUNAS_ESTABELECIMENTOS,
        ["cnpj_basico", "situacao_cadastral", "cnae_fiscal_principal", "uf", "municipio"],
        lambda bloco: bloco[
            (bloco["uf"] == config.UF_ALVO)
            & (bloco["situacao_cadastral"] == config.SITUACAO_ATIVA)
        ],
    )
    cnpjs_sp = set(estabelecimentos["cnpj_basico"])

    empresas = _ler_particionado(
        "Empresas",
        config.COLUNAS_EMPRESAS,
        ["cnpj_basico", "porte"],
        lambda bloco: bloco[bloco["cnpj_basico"].isin(cnpjs_sp)],
    )
    simples = pd.concat(
        bloco[bloco["cnpj_basico"].isin(cnpjs_sp)]
        for bloco in _ler_blocos(
            config.RAW_DIR / "Simples", config.COLUNAS_SIMPLES, ["cnpj_basico", "opcao_mei"]
        )
    )

    base = (
        estabelecimentos.merge(empresas.drop_duplicates("cnpj_basico"), on="cnpj_basico", how="left")
        .merge(simples.drop_duplicates("cnpj_basico"), on="cnpj_basico", how="left")
        .rename(columns={"municipio": "municipio_rfb"})
    )
    return base[COLUNAS_BASE]


def carregar_municipios_ibge() -> pd.DataFrame:
    """Municípios de SP com regiões do IBGE e estimativa de população mais recente."""
    resposta = requests.get(config.URL_MUNICIPIOS_IBGE, timeout=60)
    resposta.raise_for_status()
    municipios = pd.DataFrame(resposta.json()).rename(
        columns={
            "municipio-id": "code_muni",
            "municipio-nome": "municipio",
            "regiao-intermediaria-nome": "regiao_intermediaria",
            "regiao-imediata-nome": "regiao_imediata",
        }
    )[["code_muni", "municipio", "regiao_intermediaria", "regiao_imediata"]]
    municipios["code_muni"] = municipios["code_muni"].astype(str)

    resposta = requests.get(config.URL_POPULACAO_IBGE, timeout=60)
    resposta.raise_for_status()
    populacao = pd.DataFrame(resposta.json()[1:])  # a 1ª linha é o cabeçalho do SIDRA
    populacao = populacao.rename(columns={"D1C": "code_muni", "V": "populacao", "D3N": "ano_populacao"})
    populacao["populacao"] = pd.to_numeric(populacao["populacao"], errors="raise").astype(int)
    populacao["ano_populacao"] = populacao["ano_populacao"].astype(int)

    return municipios.merge(
        populacao[["code_muni", "populacao", "ano_populacao"]], on="code_muni", how="left", validate="1:1"
    )


def depara_rfb_ibge(municipios_ibge: pd.DataFrame) -> pd.DataFrame:
    """Código de município da RFB -> código IBGE, casando pelo nome normalizado."""
    rfb = pd.read_csv(
        config.RAW_DIR / "Municipios",
        sep=";",
        header=None,
        names=config.COLUNAS_MUNICIPIOS,
        encoding="latin1",
        dtype=str,
    )
    rfb["chave"] = rfb["nome_municipio"].map(normaliza_nome).replace(ALIASES_MUNICIPIOS)
    ibge = municipios_ibge.assign(chave=municipios_ibge["municipio"].map(normaliza_nome))
    return rfb.merge(ibge[["chave", "code_muni"]], on="chave", how="inner")[
        ["codigo_municipio_rfb", "code_muni"]
    ]


def agregar(base: pd.DataFrame, depara: pd.DataFrame) -> pd.DataFrame:
    """Conta estabelecimentos por município, categoria (MEI/ME/EPP) e seção CNAE."""
    dados = base.assign(
        categoria=categoria_pequeno_negocio(base["porte"], base["opcao_mei"]),
        secao=secao_cnae(base["cnae_fiscal_principal"]).fillna("Sem CNAE"),
    )
    dados = dados[dados["categoria"].notna()]
    dados = dados.merge(
        depara, left_on="municipio_rfb", right_on="codigo_municipio_rfb", how="left"
    )
    sem_codigo = dados["code_muni"].isna()
    if sem_codigo.any():
        codigos = sorted(dados.loc[sem_codigo, "municipio_rfb"].unique())
        raise ValueError(
            f"{sem_codigo.sum()} estabelecimentos em municípios da RFB sem código IBGE: {codigos}. "
            "Inclua o nome em ALIASES_MUNICIPIOS."
        )
    return (
        dados.groupby(["code_muni", "categoria", "secao"], as_index=False)
        .size()
        .rename(columns={"size": "estabelecimentos"})
    )


def validar(agregado: pd.DataFrame, municipios: pd.DataFrame, base: pd.DataFrame) -> None:
    """Checagens que impedem salvar um resultado inconsistente."""
    problemas = []
    if len(municipios) != 645:
        problemas.append(f"esperados 645 municípios em SP, vieram {len(municipios)}")
    if municipios["populacao"].isna().any() or (municipios["populacao"] <= 0).any():
        problemas.append("município sem população")
    total_base = categoria_pequeno_negocio(base["porte"], base["opcao_mei"]).notna().sum()
    if agregado["estabelecimentos"].sum() != total_base:
        problemas.append("total agregado difere da base de estabelecimentos")
    faltando = set(municipios["code_muni"]) - set(agregado["code_muni"])
    if faltando:
        problemas.append(f"municípios sem nenhum pequeno negócio: {sorted(faltando)}")
    if not set(agregado["categoria"]) <= set(config.CATEGORIAS):
        problemas.append("categoria inesperada")
    if problemas:
        raise ValueError("Validação falhou: " + "; ".join(problemas))


def salvar_malha() -> None:
    """Baixa a malha municipal de SP (IBGE, via geobr), simplifica e salva em GeoJSON.

    O dashboard lê esse arquivo pronto, sem depender do geobr em produção.
    """
    import geobr  # só é necessário no ETL

    gdf = geobr.read_municipality(code_muni=config.UF_ALVO, year=2020)
    gdf["code_muni"] = gdf["code_muni"].astype(int).astype(str)
    gdf = gdf[["code_muni", "geometry"]]
    gdf["geometry"] = gdf.geometry.simplify(0.005, preserve_topology=True)
    gdf.to_file(ARQUIVO_MALHA, driver="GeoJSON")


def executar(refazer: bool = False) -> None:
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    if refazer or not ARQUIVO_BASE.exists() or _colunas(ARQUIVO_BASE) != COLUNAS_BASE:
        print("Lendo arquivos brutos da RFB (demora)...")
        base = montar_base_sp()
        base.to_parquet(ARQUIVO_BASE, index=False)
    else:
        base = pd.read_parquet(ARQUIVO_BASE)

    municipios = carregar_municipios_ibge()
    municipios["drs"] = regioes_saude.municipios_drs(municipios, regioes_saude.baixar_relacao())
    agregado = agregar(base, depara_rfb_ibge(municipios))
    validar(agregado, municipios, base)

    agregado.to_parquet(ARQUIVO_AGREGADO, index=False)
    municipios.to_parquet(ARQUIVO_MUNICIPIOS, index=False)
    salvar_malha()
    regioes_saude.salvar_malha_drs(municipios, ARQUIVO_MALHA)

    por_categoria = agregado.groupby("categoria")["estabelecimentos"].sum()
    print(f"{len(base):,} estabelecimentos ativos em SP".replace(",", "."))
    for categoria in config.CATEGORIAS:
        print(f"  {categoria}: {por_categoria.get(categoria, 0):,}".replace(",", "."))
    print(f"População: estimativa IBGE {municipios['ano_populacao'].iloc[0]}")


def _colunas(caminho) -> list[str]:
    import pyarrow.parquet as pq

    return pq.read_schema(caminho).names


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--refazer", action="store_true", help="relê os arquivos brutos da RFB")
    executar(refazer=parser.parse_args().refazer)

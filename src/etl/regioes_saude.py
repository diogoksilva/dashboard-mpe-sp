"""Departamentos Regionais de Saúde (DRS): município -> DRS e contorno de cada DRS.

Uso (atualiza só as regiões, sem reprocessar os dados da Receita):
    python -m src.etl.regioes_saude

A relação vem do PDF de uma deliberação da CIB/SP (ver config.URL_DRS), que lista os
645 municípios com código IBGE de 6 dígitos e DRS. O texto é extraído do PDF e cada
código é associado à primeira menção "DRS <romano>" que vem depois dele na mesma linha
da tabela. O Anexo II é ignorado: lá a coluna DRS vem antes do código.
"""

import io
import re

import pandas as pd
import requests

from . import config

ARQUIVO_MALHA_DRS = config.PROCESSED_DIR / "malha_drs.geojson"

_CODIGO = re.compile(r"\b35\d{4}\b")
_DRS = re.compile(r"DRS\s+([IVX]+)\s*[-–]")


def extrair_texto_pdf(conteudo: bytes) -> str:
    from pypdf import PdfReader  # só é necessário no ETL

    leitor = PdfReader(io.BytesIO(conteudo))
    return "\n".join(pagina.extract_text() for pagina in leitor.pages)


def ler_relacao(texto: str) -> pd.DataFrame:
    """Texto da deliberação -> DataFrame [codigo6, drs] (drs em algarismos romanos)."""
    inicio_anexo2, fim_anexo2 = texto.find("ANEXO II "), texto.find("ANEXO III")
    if 0 <= inicio_anexo2 < fim_anexo2:
        texto = texto[:inicio_anexo2] + texto[fim_anexo2:]

    posicoes = [(m.start(), m.group()) for m in _CODIGO.finditer(texto)]
    linhas = []
    for i, (inicio, codigo) in enumerate(posicoes):
        fim = posicoes[i + 1][0] if i + 1 < len(posicoes) else len(texto)
        achado = _DRS.search(texto[inicio:fim])
        linhas.append({"codigo6": codigo, "drs": achado.group(1) if achado else None})
    return pd.DataFrame(linhas, columns=["codigo6", "drs"])


def rotulo_drs(romano: str) -> str:
    return f"DRS {romano} – {config.DRS_NOMES[romano]}"


def municipios_drs(municipios: pd.DataFrame, relacao: pd.DataFrame) -> pd.Series:
    """Rótulo do DRS de cada município (mesma ordem de `municipios`). Para com erro se faltar algum."""
    if relacao["codigo6"].duplicated().any():
        raise ValueError("município repetido na relação de DRS")
    if relacao["drs"].isna().any() or not set(relacao["drs"]) <= set(config.DRS_NOMES):
        raise ValueError("município sem DRS reconhecido na relação")
    por_codigo = relacao.set_index("codigo6")["drs"]
    drs = municipios["code_muni"].str[:6].map(por_codigo)
    if drs.isna().any():
        faltando = municipios.loc[drs.isna(), "municipio"].tolist()
        raise ValueError(f"municípios sem DRS: {faltando}")
    if drs.nunique() != len(config.DRS_NOMES):
        raise ValueError(f"esperados {len(config.DRS_NOMES)} DRS, vieram {drs.nunique()}")
    return drs.map(rotulo_drs)


def baixar_relacao() -> pd.DataFrame:
    resposta = requests.get(config.URL_DRS, timeout=120)
    resposta.raise_for_status()
    return ler_relacao(extrair_texto_pdf(resposta.content))


def salvar_malha_drs(municipios: pd.DataFrame, malha_municipios) -> None:
    """Junta os municípios de cada DRS num contorno só (usado como linha sobre os mapas)."""
    import geopandas as gpd  # só é necessário no ETL
    from shapely.geometry import MultiPolygon, Polygon

    def sem_frestas(geometria):
        # A malha municipal já simplificada deixa frestas entre vizinhos; ao juntar,
        # elas viram "buracos" e ilhotas. Um DRS não tem buracos: fica só o contorno
        # externo de cada parte que não seja minúscula (ilhas como Ilhabela ficam).
        partes = getattr(geometria, "geoms", [geometria])
        externas = [Polygon(p.exterior) for p in partes if p.area >= 0.0005]
        return externas[0] if len(externas) == 1 else MultiPolygon(externas)

    gdf = gpd.read_file(malha_municipios)
    gdf = gdf.merge(municipios[["code_muni", "drs"]], on="code_muni", how="left", validate="1:1")
    contornos = gdf.dissolve(by="drs", as_index=False)[["drs", "geometry"]]
    contornos["geometry"] = contornos.geometry.map(sem_frestas).simplify(0.004, preserve_topology=True)
    contornos.to_file(ARQUIVO_MALHA_DRS, driver="GeoJSON")


def executar() -> None:
    """Acrescenta a coluna drs em municipios_sp.parquet e gera malha_drs.geojson."""
    from .transform import ARQUIVO_MALHA, ARQUIVO_MUNICIPIOS

    municipios = pd.read_parquet(ARQUIVO_MUNICIPIOS)
    municipios["drs"] = municipios_drs(municipios, baixar_relacao())
    municipios.to_parquet(ARQUIVO_MUNICIPIOS, index=False)
    salvar_malha_drs(municipios, ARQUIVO_MALHA)
    print(municipios.groupby("drs").size().to_string())


if __name__ == "__main__":
    executar()

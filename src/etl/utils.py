import pandas as pd
import unicodedata


def normaliza_nome(nome: str) -> str:
    """Remove acentos e padroniza caixa para casar nomes de município entre fontes."""
    nome = unicodedata.normalize("NFKD", str(nome)).encode("ascii", "ignore").decode()
    # A RFB às vezes usa hífen onde o IBGE usa espaço (ex.: "BIRITIBA-MIRIM").
    nome = nome.replace("-", " ")
    return " ".join(nome.split()).upper()


_MINUSCULAS = {"da", "das", "de", "do", "dos", "e"}


def formata_nome_municipio(nome: str) -> str:
    """'São Bernardo Do Campo' -> 'São Bernardo do Campo' (a malha do geobr vem com tudo capitalizado)."""
    palavras = str(nome).split()
    return " ".join(
        p.lower() if i > 0 and p.lower() in _MINUSCULAS else p for i, p in enumerate(palavras)
    )


def _mapa_divisao_secao() -> dict[int, str]:
    from . import config

    return {
        divisao: secao
        for secao, inicio, fim, _ in config.SECOES_CNAE
        for divisao in range(inicio, fim + 1)
    }


def secao_cnae(cnae: pd.Series) -> pd.Series:
    """'4763602' -> 'G'. CNAE vazio ou fora das faixas oficiais vira NaN."""
    divisao = pd.to_numeric(cnae.astype("string").str.zfill(7).str[:2], errors="coerce")
    return divisao.map(_mapa_divisao_secao())


def categoria_pequeno_negocio(porte: pd.Series, opcao_mei: pd.Series) -> pd.Series:
    """MEI tem prioridade sobre o porte; fora de MEI/ME/EPP vira NaN (não é pequeno negócio)."""
    from . import config

    categoria = porte.map({"01": config.ME, "03": config.EPP})
    return categoria.mask(opcao_mei.eq("S"), config.MEI)

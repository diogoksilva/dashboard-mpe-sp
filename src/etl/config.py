"""Constantes e schemas do pipeline de ETL de dados abertos de CNPJ."""

from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT_DIR / "data" / "raw"
PROCESSED_DIR = ROOT_DIR / "data" / "processed"

UF_ALVO = "SP"

# Atualize para o mês/ano da base que deseja baixar.
# Pastas disponíveis: https://arquivos.receitafederal.gov.br/index.php/s/YggdBLfdninEJX9
BASE_URL = "https://arquivos.receitafederal.gov.br/public.php/webdav"
# Token público do compartilhamento, usado como usuário (sem senha) no WebDAV.
TOKEN_COMPARTILHAMENTO = "YggdBLfdninEJX9"
REFERENCIA = "2026-10"  # AAAA-MM

# Grupos de arquivo e quantidade de partes (0 a N-1) de cada um na pasta da RFB.
# Os nomes/partes mudam ocasionalmente; conferir na listagem antes de rodar o download.
ARQUIVOS_PARTICIONADOS = {
    "Empresas": 10,
    "Estabelecimentos": 10,
}
ARQUIVOS_UNICOS = [
    "Cnaes",
    "Municipios",
    "Simples",  # opção pelo Simples Nacional e pelo MEI, por cnpj_basico
]

# Layout oficial dos arquivos (separador ';', sem cabeçalho, encoding latin1)
COLUNAS_EMPRESAS = [
    "cnpj_basico",
    "razao_social",
    "natureza_juridica",
    "qualificacao_responsavel",
    "capital_social",
    "porte",
    "ente_federativo_responsavel",
]

COLUNAS_ESTABELECIMENTOS = [
    "cnpj_basico",
    "cnpj_ordem",
    "cnpj_dv",
    "identificador_matriz_filial",
    "nome_fantasia",
    "situacao_cadastral",
    "data_situacao_cadastral",
    "motivo_situacao_cadastral",
    "nome_cidade_exterior",
    "pais",
    "data_inicio_atividade",
    "cnae_fiscal_principal",
    "cnae_fiscal_secundaria",
    "tipo_logradouro",
    "logradouro",
    "numero",
    "complemento",
    "bairro",
    "cep",
    "uf",
    "municipio",
    "ddd1",
    "telefone1",
    "ddd2",
    "telefone2",
    "ddd_fax",
    "fax",
    "correio_eletronico",
    "situacao_especial",
    "data_situacao_especial",
]

COLUNAS_MUNICIPIOS = ["codigo_municipio_rfb", "nome_municipio"]
COLUNAS_CNAES = ["codigo_cnae", "descricao_cnae"]

# Códigos oficiais de situação cadastral (layout RFB)
SITUACAO_ATIVA = "02"

# Portes considerados MPE: microempresa e empresa de pequeno porte.
PORTES_MPE = ["01", "03"]

PORTE_LABELS = {
    "00": "Não informado",
    "01": "Micro Empresa",
    "03": "Empresa de Pequeno Porte",
    "05": "Demais",
}

COLUNAS_SIMPLES = [
    "cnpj_basico",
    "opcao_simples",
    "data_opcao_simples",
    "data_exclusao_simples",
    "opcao_mei",
    "data_opcao_mei",
    "data_exclusao_mei",
]

# Categorias de pequeno negócio usadas no dashboard (mesma divisão do Sebrae).
# A RFB classifica o MEI com porte "01" (micro); ele é separado pela opção no
# arquivo do Simples (opcao_mei == "S").
MEI = "MEI"
ME = "Microempresa"
EPP = "Pequeno porte"
CATEGORIAS = [MEI, ME, EPP]

# --- Fontes do IBGE ------------------------------------------------------------
CODIGO_UF_IBGE = 35
# Municípios com a regionalização oficial (regiões imediatas e intermediárias).
URL_MUNICIPIOS_IBGE = (
    "https://servicodados.ibge.gov.br/api/v1/localidades/estados/"
    f"{CODIGO_UF_IBGE}/municipios?view=nivelado"
)
# Estimativa de população residente (SIDRA, tabela 6579, variável 9324), ano mais recente.
URL_POPULACAO_IBGE = (
    "https://apisidra.ibge.gov.br/values/t/6579/n6/in%20n3%20"
    f"{CODIGO_UF_IBGE}/v/9324/p/last"
)

# --- Departamentos Regionais de Saúde (DRS) da SES-SP -----------------------------
# A Secretaria de Estado da Saúde divide SP em 17 DRS. Não há tabela aberta em CSV;
# a relação município -> DRS (com código IBGE) vem dos anexos da Deliberação CIB nº 36,
# de 28/04/2025 (DOE de 29/04/2025), que listam os 645 municípios.
URL_DRS = (
    "https://saude.sp.gov.br/resources/ses/perfil/gestor/assistencia-farmaceutica/"
    "pactuacoes-relativas-a-assistencia-farmaceutica/e_dl-cib-36_280425.pdf"
)
DRS_NOMES = {
    "I": "Grande São Paulo",
    "II": "Araçatuba",
    "III": "Araraquara",
    "IV": "Baixada Santista",
    "V": "Barretos",
    "VI": "Bauru",
    "VII": "Campinas",
    "VIII": "Franca",
    "IX": "Marília",
    "X": "Piracicaba",
    "XI": "Presidente Prudente",
    "XII": "Registro",
    "XIII": "Ribeirão Preto",
    "XIV": "São João da Boa Vista",
    "XV": "São José do Rio Preto",
    "XVI": "Sorocaba",
    "XVII": "Taubaté",
}

# --- CNAE 2.0: divisão (2 primeiros dígitos) -> seção ---------------------------
# Faixas oficiais de divisões de cada seção (IBGE/CONCLA).
SECOES_CNAE = [
    # (seção, primeira divisão, última divisão, nome curto)
    ("A", 1, 3, "Agropecuária e pesca"),
    ("B", 5, 9, "Indústrias extrativas"),
    ("C", 10, 33, "Indústria de transformação"),
    ("D", 35, 35, "Eletricidade e gás"),
    ("E", 36, 39, "Água, esgoto e resíduos"),
    ("F", 41, 43, "Construção"),
    ("G", 45, 47, "Comércio e reparação de veículos"),
    ("H", 49, 53, "Transporte e correio"),
    ("I", 55, 56, "Alojamento e alimentação"),
    ("J", 58, 63, "Informação e comunicação"),
    ("K", 64, 66, "Finanças e seguros"),
    ("L", 68, 68, "Atividades imobiliárias"),
    ("M", 69, 75, "Atividades profissionais e técnicas"),
    ("N", 77, 82, "Serviços administrativos"),
    ("O", 84, 84, "Administração pública"),
    ("P", 85, 85, "Educação"),
    ("Q", 86, 88, "Saúde e serviços sociais"),
    ("R", 90, 93, "Artes, cultura e esporte"),
    ("S", 94, 96, "Outros serviços"),
    ("T", 97, 97, "Serviços domésticos"),
    ("U", 99, 99, "Organismos internacionais"),
]

# Agrupamento das seções nos cinco grandes setores (padrão IBGE/Sebrae).
SETOR_POR_SECAO = {
    "A": "Agropecuária",
    "B": "Indústria",
    "C": "Indústria",
    "D": "Indústria",
    "E": "Indústria",
    "F": "Construção",
    "G": "Comércio",
}
SETOR_PADRAO = "Serviços"  # seções H a U
SETORES = ["Comércio", "Serviços", "Indústria", "Construção", "Agropecuária"]

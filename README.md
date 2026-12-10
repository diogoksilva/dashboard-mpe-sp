# Pequenos negócios por município — Estado de São Paulo

Dashboard interativo sobre os pequenos negócios ativos (MEIs, microempresas e
empresas de pequeno porte) nos 645 municípios de São Paulo, a partir dos dados
abertos de CNPJ da Receita Federal e da estimativa de população do IBGE.

**Acesse o dashboard:** https://mpe-sp.streamlit.app/

## O que o dashboard mostra

- **Mapa por faixas** (quintis) de pequenos negócios **por mil habitantes** ou em
  número total, com busca e destaque de município.
- **Filtros** por região (regiões intermediárias do IBGE), grande setor e porte.
- **Ranking** dos 15 maiores municípios no indicador escolhido.
- **Composição** por porte (MEI, ME, EPP), por grande setor e pelas principais
  seções da CNAE.
- **Tabela** por município, com download em CSV.

Alguns números (Receita Federal, outubro de 2026):

| Indicador | Valor |
|---|---|
| Pequenos negócios ativos em SP | 7,21 milhões de estabelecimentos |
| MEIs | 4,00 milhões (55,5%) |
| Microempresas | 2,68 milhões (37,1%) |
| Empresas de pequeno porte | 0,53 milhão (7,4%) |
| Pequenos negócios por mil habitantes | 156,2 no estado; de 31 a 288 entre os municípios |

## Fontes de dados

- **Dados abertos do CNPJ** (Receita Federal): estabelecimentos, empresas (porte),
  Simples Nacional (opção pelo MEI), municípios e CNAEs. Atualização mensal.
  https://dados.gov.br/dados/conjuntos-dados/cadastro-nacional-da-pessoa-juridica---cnpj
- **Estimativa de população** do IBGE (SIDRA, tabela 6579), ano mais recente.
- **Municípios e regiões geográficas** do IBGE (API de localidades).
- **Malha municipal** do IBGE, via pacote [`geobr`](https://github.com/ipeaGIT/geobr).

## Tratamento dos dados

- **Unidade de contagem:** estabelecimento ativo (cada CNPJ completo, matriz ou
  filial) no município. Uma empresa com filiais em várias cidades conta em cada uma.
- **MEI separado da microempresa:** a Receita classifica o MEI com porte "micro";
  o ETL o identifica pela opção pelo MEI no arquivo do Simples Nacional. Empresas de
  porte "demais" ficam de fora.
- **Setor:** a atividade principal (CNAE 2.0) é convertida em seção pela divisão
  (dois primeiros dígitos) e agrupada nos cinco grandes setores do IBGE.
- **Município:** o código próprio da Receita é convertido no código do IBGE. O ETL
  para com erro se algum município não for encontrado.
- **Validações** antes de salvar: 645 municípios, população presente, total
  agregado igual ao da base e só categorias esperadas.

## Estrutura do projeto

```
dashboard-mpe-sp/
├── data/
│   ├── raw/          # arquivos brutos baixados da RFB (não versionado)
│   └── processed/    # tabelas tratadas; só as usadas pelo dashboard são versionadas
├── src/
│   ├── etl/
│   │   ├── config.py      # caminhos, layouts da RFB, fontes do IBGE e tabela CNAE
│   │   ├── download.py    # baixa e extrai os arquivos abertos de CNPJ
│   │   ├── transform.py   # filtra SP, classifica, agrega e valida
│   │   └── utils.py       # nomes de município, seção CNAE e categoria de porte
│   └── dashboard/
│       └── app.py         # aplicação Streamlit
└── tests/
    └── test_etl.py        # testes das regras de classificação e agregação
```

## Como rodar

1. Crie um ambiente virtual e instale as dependências:

   ```
   python -m venv .venv
   .venv\Scripts\activate
   pip install -r requirements-etl.txt
   ```

2. Confira no [compartilhamento de dados abertos do CNPJ](https://arquivos.receitafederal.gov.br/index.php/s/YggdBLfdninEJX9)
   qual é o mês de referência mais recente e ajuste `REFERENCIA` em
   `src/etl/config.py` se necessário.

3. Baixe e processe os dados. A base completa tem cerca de 25 GB descompactada;
   o processamento leva uns 15 minutos.

   ```
   python -m src.etl.download
   python -m src.etl.transform --refazer
   ```

4. Rode os testes e o dashboard:

   ```
   python -m unittest discover -s tests -t .
   streamlit run src/dashboard/app.py
   ```

## Roadmap

- [x] Deploy no Streamlit Community Cloud
- [x] Separar MEI, microempresa e empresa de pequeno porte
- [x] Indicador por mil habitantes, filtros por região, setor e porte
- [ ] Série histórica de abertura e fechamento de empresas por município
- [ ] Expandir para outras UFs

## Licença

MIT.

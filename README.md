# Pequenos negócios por município — Estado de São Paulo

Dashboard interativo sobre os pequenos negócios ativos (MEIs, microempresas e
empresas de pequeno porte) nos 645 municípios de São Paulo, a partir dos dados
abertos de CNPJ da Receita Federal e da estimativa de população do IBGE.

**Acesse o dashboard:** https://mpe-sp.streamlit.app/

## O que o dashboard mostra

**Painel**
- **Mapa por faixas** (quintis) de pequenos negócios **por mil habitantes** ou em
  número total, com busca e destaque de município e o contorno dos DRS.
- **Filtros** por região (Departamento Regional de Saúde, DRS), grande setor e porte.
- **Ranking** dos 15 maiores municípios no indicador escolhido.
- **Composição** por porte (MEI, ME, EPP), por grande setor e pelas principais
  seções da CNAE.
- **Tabela** por município, com download em CSV.

**Análise**
- **Principais conclusões**, calculadas a partir dos dados.
- **Regiões do estado:** densidade, composição setorial e resumo por região, com a
  opção de ver os **17 DRS** da Secretaria da Saúde ou as **11 regiões intermediárias** do IBGE.
- **Onde está cada setor:** mapa do perfil de especialização de cada município e
  mapas da fatia de comércio, serviços, indústria, construção e agropecuária.

## Principais conclusões

1. **Os pequenos negócios se concentram ainda mais que a população.** A DRS da Grande
   São Paulo reúne 51,5% dos pequenos negócios e 46,7% da população; só a capital tem
   33,1% dos negócios e 25,8% dos moradores.
2. **Cidade maior, mais negócios por habitante:** 184,8 por mil habitantes nos municípios
   com mais de 500 mil habitantes, contra 100,4 nos de até 10 mil.
3. **Densidade por região:** a Grande SP lidera (172,1 por mil hab.); fora dela, Campinas
   (158,2) tem a maior e Registro (100,5) a menor. Média do estado: 156,2.
4. **O MEI pesa mais no litoral:** 55,5% dos pequenos negócios do estado são MEIs; na
   Baixada Santista, 69,0%, e em Registro, 65,7%.
5. **Serviços são 60,8% dos pequenos negócios do estado, mas longe da capital o comércio
   pesa mais:** 36,0% na DRS de Franca, contra 24,2% no estado. Franca também tem a maior
   fatia de indústria (11,8%).
6. **Cada parte do estado tem uma vocação:** a indústria se destaca no eixo Campinas–Piracicaba
   e em polos como Ibitinga (bordados), Birigui e Jaú (calçados) e Santa Bárbara d'Oeste
   (têxtil); serviços marcam a Grande SP e o litoral; comércio e agropecuária, o oeste e o norte do estado.

Os números se referem a estabelecimentos de pequenos negócios, não a empregos nem a
faturamento: uma cidade com poucas fábricas grandes pode ter pouca "indústria" aqui.

## Escolhas de análise

- **Por mil habitantes, não total.** O total quase só repete o mapa da população; a taxa
  compara municípios e regiões de tamanhos diferentes.
- **Perfil de especialização, não "maior setor".** Serviços é o maior setor em 628 dos
  645 municípios, então colorir pelo maior setor daria um mapa quase todo azul. Para cada
  município e setor calcula-se (fatia do setor − mediana dos municípios) ÷ desvio-padrão;
  o perfil é o setor com o maior valor, se ele for de pelo menos 0,5, ou "equilibrado".
  Dividir pelo desvio-padrão põe setores grandes e pequenos na mesma régua (sem isso, a
  agropecuária, com fatias minúsculas, "venceria" em quase todo o interior).
- **Ranking de setor só com municípios de 50 mil habitantes ou mais**, para que cidades
  muito pequenas, com poucos negócios, não dominem a lista.
- **DRS como divisão regional principal.** São 17 regiões, um meio-termo entre as 11
  regiões intermediárias e as 53 imediatas do IBGE, e uma divisão conhecida em todo o estado.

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
- **Departamentos Regionais de Saúde (DRS)**: relação de municípios da Deliberação CIB
  nº 36/2025 da Secretaria de Estado da Saúde de SP (PDF; o ETL extrai a tabela e valida
  os 645 municípios e os 17 DRS).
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
│   │   ├── regioes_saude.py  # município -> DRS (PDF da SES-SP) e contorno dos DRS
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

   Para atualizar só os DRS, sem reprocessar a Receita: `python -m src.etl.regioes_saude`.

4. Rode os testes e o dashboard:

   ```
   python -m unittest discover -s tests -t .
   streamlit run src/dashboard/app.py
   ```

## Roadmap

- [x] Deploy no Streamlit Community Cloud
- [x] Separar MEI, microempresa e empresa de pequeno porte
- [x] Indicador por mil habitantes, filtros por região, setor e porte
- [x] Aba de análise com DRS e mapa de especialização setorial
- [ ] Série histórica de abertura e fechamento de empresas por município
- [ ] Expandir para outras UFs

## Licença

MIT.

"""Dashboard de pequenos negócios (MEI, ME e EPP) por município no estado de São Paulo.

Uso:
    streamlit run src/dashboard/app.py
"""

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

# Permite rodar com "streamlit run src/dashboard/app.py" a partir da raiz do projeto
# (é assim que o Streamlit Community Cloud executa o app).
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from src.etl import config  # noqa: E402
from src.etl.regioes_saude import rotulo_drs  # noqa: E402

# Cores validadas (contraste e daltonismo) com o validador de paletas do projeto.
# Mapa: 5 faixas de uma rampa azul, do claro (menos) ao escuro (mais).
CORES_FAIXAS = ["#84b9f3", "#519ced", "#2370cd", "#1757ac", "#0e3d7e"]
COR_BARRA = "#257de0"
CORES_CATEGORIA = {config.MEI: "#257de0", config.ME: "#f47230", config.EPP: "#00b894"}
TEXTO_SECUNDARIO = "#666666"
# Perfil setorial no mapa: 5 cores validadas em todos os pares (vizinhos no mapa podem
# ter qualquer combinação), mais um cinza neutro para "equilibrado".
CORES_SETOR = {
    "Serviços": "#257de0",
    "Comércio": "#f2a600",
    "Indústria": "#ec4647",
    "Construção": "#00b894",
    "Agropecuária": "#008a17",
}
EQUILIBRADO = "Equilibrado"
COR_EQUILIBRADO = "#d4d4d4"
COR_CONTORNO = "#3d3d3d"
# Um município só ganha um perfil se a fatia do setor estiver pelo menos 0,5 desvio-padrão
# acima da mediana dos municípios; abaixo disso, nenhum setor se destaca.
LIMIAR_PERFIL = 0.5
POP_MINIMA_RANKING = 50_000
N_FAIXAS = len(CORES_FAIXAS)
# Sem zoom pela rodinha do mouse: rolar a página por cima do mapa não deve mexer nele.
CONFIG_PLOTLY = {"scrollZoom": False, "displaylogo": False, "locale": "pt-BR"}

POR_MIL = "Por mil habitantes"
TOTAL = "Total de estabelecimentos"
TODO_ESTADO = "Todo o estado"
PERFIL = "Perfil de especialização"
ORDEM_DRS = [rotulo_drs(romano) for romano in config.DRS_NOMES]
DIVISOES = {
    "17 DRS (Secretaria da Saúde)": "drs",
    "11 regiões intermediárias (IBGE)": "regiao_intermediaria",
}

NOME_SECAO = {secao: nome for secao, _, _, nome in config.SECOES_CNAE}

st.set_page_config(page_title="Pequenos negócios em SP", layout="wide")


# --- Formatação pt-BR --------------------------------------------------------------
def fmt_int(valor: float) -> str:
    return f"{valor:,.0f}".replace(",", ".")


def fmt_dec(valor: float, casas: int = 1) -> str:
    return f"{valor:,.{casas}f}".replace(",", "X").replace(".", ",").replace("X", ".")


def fmt_pct(fracao: float) -> str:
    return fmt_dec(fracao * 100) + "%"


# --- Dados ---------------------------------------------------------------------------
ARQUIVOS_DADOS = ["pequenos_negocios.parquet", "municipios_sp.parquet", "malha_sp.geojson", "malha_drs.geojson"]


def versao_dos_dados() -> str:
    """Muda sempre que algum arquivo de dados muda; entra na chave do cache."""
    partes = []
    for nome in ARQUIVOS_DADOS:
        info = (config.PROCESSED_DIR / nome).stat()
        partes.append(f"{nome}:{info.st_mtime_ns}:{info.st_size}")
    return "|".join(partes)


def linhas_contorno(malha: dict) -> tuple[list, list]:
    """Contornos dos DRS como uma linha só (lon/lat separados por None), para Scattergeo."""
    lon, lat = [], []
    for feicao in malha["features"]:
        geometria = feicao["geometry"]
        poligonos = geometria["coordinates"] if geometria["type"] == "MultiPolygon" else [geometria["coordinates"]]
        for poligono in poligonos:
            for anel in poligono:
                lon += [p[0] for p in anel] + [None]
                lat += [p[1] for p in anel] + [None]
    return lon, lat


@st.cache_data(max_entries=1)
def carregar(versao: str) -> tuple[pd.DataFrame, pd.DataFrame, dict, tuple[list, list]]:
    negocios = pd.read_parquet(config.PROCESSED_DIR / "pequenos_negocios.parquet")
    negocios["setor"] = negocios["secao"].map(config.SETOR_POR_SECAO).fillna(config.SETOR_PADRAO)
    negocios.loc[negocios["secao"] == "Sem CNAE", "setor"] = "Sem CNAE"
    municipios = pd.read_parquet(config.PROCESSED_DIR / "municipios_sp.parquet")
    with open(config.PROCESSED_DIR / "malha_sp.geojson", encoding="utf-8") as f:
        malha = json.load(f)
    with open(config.PROCESSED_DIR / "malha_drs.geojson", encoding="utf-8") as f:
        contorno = linhas_contorno(json.load(f))
    return negocios, municipios, malha, contorno


def por_municipio(negocios: pd.DataFrame, municipios: pd.DataFrame) -> pd.DataFrame:
    """Uma linha por município da seleção, com total, densidade e quebra por categoria."""
    quebra = negocios.pivot_table(
        index="code_muni", columns="categoria", values="estabelecimentos", aggfunc="sum", fill_value=0
    ).reindex(columns=config.CATEGORIAS, fill_value=0)
    tabela = municipios.merge(quebra, left_on="code_muni", right_index=True, how="left").fillna(
        {c: 0 for c in config.CATEGORIAS}
    )
    tabela["total"] = tabela[config.CATEGORIAS].sum(axis=1)
    tabela["por_mil"] = tabela["total"] / tabela["populacao"] * 1000
    return tabela


def faixas(valores: pd.Series, indicador: str) -> tuple[pd.Series, list[str]]:
    """Divide os municípios em faixas de mesmo tamanho (quintis) e devolve rótulos legíveis."""
    n = min(N_FAIXAS, valores.nunique())
    codigos, limites = pd.qcut(valores, q=n, labels=False, retbins=True, duplicates="drop")
    fmt = (lambda v: fmt_dec(v)) if indicador == POR_MIL else fmt_int
    rotulos = [f"{fmt(limites[i])} a {fmt(limites[i + 1])}" for i in range(len(limites) - 1)]
    return codigos.map(lambda i: rotulos[int(i)]), rotulos


# --- Gráficos ------------------------------------------------------------------------
def layout_base(fig: go.Figure, altura: int) -> go.Figure:
    fig.update_layout(
        height=altura,
        margin=dict(l=0, r=0, t=10, b=0),
        hoverlabel=dict(bgcolor="white", font_size=13),
        separators=",.",
    )
    return fig


def adicionar_contorno(fig: go.Figure, contorno: tuple[list, list]) -> None:
    fig.add_trace(
        go.Scattergeo(
            lon=contorno[0],
            lat=contorno[1],
            mode="lines",
            line=dict(color=COR_CONTORNO, width=1.2),
            hoverinfo="skip",
            showlegend=False,
        )
    )


def grafico_mapa(
    tabela: pd.DataFrame, malha: dict, indicador: str, destaque: str | None, contorno: tuple[list, list]
) -> go.Figure:
    coluna = "por_mil" if indicador == POR_MIL else "total"
    dados = tabela.copy()
    dados["faixa"], rotulos = faixas(dados[coluna], indicador)
    dados["posicao"] = dados[coluna].rank(ascending=False, method="min").astype(int)
    dados["txt_total"] = dados["total"].map(fmt_int)
    dados["txt_por_mil"] = dados["por_mil"].map(fmt_dec)
    dados["txt_pop"] = dados["populacao"].map(fmt_int)
    cores = dict(zip(rotulos, CORES_FAIXAS[len(CORES_FAIXAS) - len(rotulos):]))

    fig = px.choropleth(
        dados,
        geojson=malha,
        locations="code_muni",
        featureidkey="properties.code_muni",
        color="faixa",
        category_orders={"faixa": rotulos},
        color_discrete_map=cores,
        custom_data=["municipio", "drs", "txt_total", "txt_por_mil", "txt_pop", "posicao"],
    )
    fig.update_traces(
        marker_line_color="white",
        marker_line_width=0.6,
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>%{customdata[1]}<br><br>"
            "Pequenos negócios: %{customdata[2]}<br>"
            "Por mil habitantes: %{customdata[3]}<br>"
            "População: %{customdata[4]}<br>"
            f"Posição: %{{customdata[5]}}º de {len(dados)}<extra></extra>"
        ),
    )
    adicionar_contorno(fig, contorno)
    if destaque:
        fig.add_trace(
            go.Choropleth(
                geojson=malha,
                featureidkey="properties.code_muni",
                locations=dados.loc[dados["municipio"] == destaque, "code_muni"],
                z=[1],
                colorscale=[[0, "rgba(0,0,0,0)"], [1, "rgba(0,0,0,0)"]],
                showscale=False,
                marker_line_color="#191919",
                marker_line_width=3,
                hoverinfo="skip",
            )
        )
    fig.update_geos(fitbounds="locations", visible=False)
    fig.update_layout(
        legend=dict(
            title_text=indicador,
            orientation="h",
            yanchor="bottom",
            y=1.0,
            x=0,
            itemclick=False,
            itemdoubleclick=False,
        )
    )
    return layout_base(fig, 520)


def grafico_ranking(tabela: pd.DataFrame, indicador: str) -> go.Figure:
    coluna = "por_mil" if indicador == POR_MIL else "total"
    top = tabela.nlargest(15, coluna).sort_values(coluna)
    texto = top[coluna].map(fmt_dec if indicador == POR_MIL else fmt_int)
    fig = go.Figure(
        go.Bar(
            x=top[coluna],
            y=top["municipio"],
            orientation="h",
            marker=dict(color=COR_BARRA, cornerradius=4),
            text=texto,
            textposition="outside",
            cliponaxis=False,
            customdata=top[["populacao"]].map(fmt_int),
            hovertemplate="<b>%{y}</b><br>" + indicador + ": %{text}<br>População: %{customdata[0]}<extra></extra>",
        )
    )
    fig.update_xaxes(visible=False, range=[0, top[coluna].max() * 1.12])
    fig.update_yaxes(tickfont=dict(size=12))
    fig.update_layout(bargap=0.3)
    return layout_base(fig, 460)


def grafico_categorias(tabela: pd.DataFrame, categorias: list[str]) -> go.Figure:
    totais = tabela[categorias].sum()
    participacao = totais / totais.sum()
    fig = go.Figure()
    for categoria in categorias:
        fig.add_trace(
            go.Bar(
                x=[participacao[categoria]],
                y=[""],
                orientation="h",
                name=categoria,
                marker=dict(color=CORES_CATEGORIA[categoria], line=dict(color="white", width=2)),
                text=[fmt_pct(participacao[categoria]) if participacao[categoria] < 0.15 else f"{categoria} · {fmt_pct(participacao[categoria])}"]
                if participacao[categoria] >= 0.05
                else [""],
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(color="white", size=13),
                hovertemplate=f"<b>{categoria}</b><br>{fmt_int(totais[categoria])} estabelecimentos"
                f"<br>{fmt_pct(participacao[categoria])} do total<extra></extra>",
            )
        )
    fig.update_layout(
        barmode="stack",
        showlegend=True,
        legend=dict(orientation="h", y=-0.25, x=0, traceorder="normal", itemclick=False, itemdoubleclick=False),
    )
    fig.update_xaxes(visible=False, range=[0, 1])
    fig.update_yaxes(visible=False)
    return layout_base(fig, 130)


def grafico_setores(negocios: pd.DataFrame) -> go.Figure:
    por_setor = negocios.groupby("setor")["estabelecimentos"].sum().sort_values()
    total = por_setor.sum()
    fig = go.Figure(
        go.Bar(
            x=por_setor.values,
            y=por_setor.index,
            orientation="h",
            marker=dict(color=COR_BARRA, cornerradius=4),
            text=[fmt_pct(v / total) for v in por_setor.values],
            textposition="outside",
            cliponaxis=False,
            customdata=[fmt_int(v) for v in por_setor.values],
            hovertemplate="<b>%{y}</b><br>%{customdata} estabelecimentos (%{text})<extra></extra>",
        )
    )
    fig.update_xaxes(visible=False, range=[0, por_setor.max() * 1.15])
    fig.update_layout(bargap=0.3)
    return layout_base(fig, 230)


def grafico_secoes(negocios: pd.DataFrame) -> go.Figure:
    por_secao = negocios.groupby("secao")["estabelecimentos"].sum().sort_values(ascending=False)
    total = por_secao.sum()
    principais = por_secao.head(10)
    resto = por_secao.iloc[10:].sum()
    nomes = [NOME_SECAO.get(s, s) for s in principais.index]
    valores = list(principais.values)
    if resto:
        nomes.append("Demais atividades")
        valores.append(resto)
    serie = pd.Series(valores, index=nomes)[::-1]
    fig = go.Figure(
        go.Bar(
            x=serie.values,
            y=serie.index,
            orientation="h",
            marker=dict(color=COR_BARRA, cornerradius=4),
            text=[fmt_pct(v / total) for v in serie.values],
            textposition="outside",
            cliponaxis=False,
            customdata=[fmt_int(v) for v in serie.values],
            hovertemplate="<b>%{y}</b><br>%{customdata} estabelecimentos (%{text})<extra></extra>",
        )
    )
    fig.update_xaxes(visible=False, range=[0, serie.max() * 1.12])
    fig.update_layout(bargap=0.3)
    return layout_base(fig, 460)


# --- Análise: cálculos -----------------------------------------------------------------
def participacao_setores(negocios: pd.DataFrame, chave: str = "code_muni") -> pd.DataFrame:
    """Fatia de cada grande setor no total de pequenos negócios (linhas: município ou região)."""
    contagem = negocios.pivot_table(
        index=chave, columns="setor", values="estabelecimentos", aggfunc="sum", fill_value=0
    ).reindex(columns=config.SETORES, fill_value=0)
    return contagem.div(contagem.sum(axis=1), axis=0)


def perfil_setorial(fatias: pd.DataFrame) -> tuple[pd.Series, pd.DataFrame]:
    """Setor em que cada município mais se destaca em relação aos demais municípios.

    Compara a fatia de cada setor com a dos outros municípios (distância à mediana, em
    desvios-padrão). Comparar fatias brutas não funciona: Serviços é o maior setor em
    quase todos os municípios. Se nenhum setor fica acima do limiar, o perfil é "equilibrado".
    """
    destaque = (fatias - fatias.median()) / fatias.std()
    perfil = destaque.idxmax(axis=1).where(destaque.max(axis=1) >= LIMIAR_PERFIL, EQUILIBRADO)
    return perfil, destaque


def resumo_regional(negocios: pd.DataFrame, municipios: pd.DataFrame, nivel: str) -> pd.DataFrame:
    dados = negocios.merge(municipios[["code_muni", nivel]], on="code_muni")
    tabela = pd.DataFrame(
        {
            "municipios": municipios.groupby(nivel).size(),
            "populacao": municipios.groupby(nivel)["populacao"].sum(),
            "total": dados.groupby(nivel)["estabelecimentos"].sum(),
        }
    )
    tabela["por_mil"] = tabela["total"] / tabela["populacao"] * 1000
    tabela["fatia_negocios"] = tabela["total"] / tabela["total"].sum()
    tabela["fatia_populacao"] = tabela["populacao"] / tabela["populacao"].sum()
    mei = dados[dados["categoria"] == config.MEI].groupby(nivel)["estabelecimentos"].sum()
    tabela["mei"] = mei.reindex(tabela.index, fill_value=0) / tabela["total"]
    tabela = tabela.join(participacao_setores(dados, nivel))
    return tabela


def por_faixa_populacao(tabela: pd.DataFrame) -> pd.Series:
    faixas_pop = pd.cut(
        tabela["populacao"],
        [0, 10_000, 50_000, 100_000, 500_000, float("inf")],
        labels=["Até 10 mil", "10 a 50 mil", "50 a 100 mil", "100 a 500 mil", "Mais de 500 mil"],
        right=False,
    )
    grupos = tabela.groupby(faixas_pop, observed=True)
    return grupos["total"].sum() / grupos["populacao"].sum() * 1000


# --- Análise: gráficos -----------------------------------------------------------------
def grafico_barras_regioes(dados: pd.DataFrame) -> go.Figure:
    fig = go.Figure(
        go.Bar(
            x=dados["por_mil"],
            y=dados.index,
            orientation="h",
            marker=dict(color=COR_BARRA, cornerradius=4),
            text=dados["por_mil"].map(fmt_dec),
            textposition="outside",
            cliponaxis=False,
            customdata=dados[["total"]].map(fmt_int),
            hovertemplate="<b>%{y}</b><br>%{text} por mil habitantes<br>"
            "%{customdata[0]} pequenos negócios<extra></extra>",
        )
    )
    fig.update_xaxes(visible=False, range=[0, dados["por_mil"].max() * 1.15])
    fig.update_yaxes(tickfont=dict(size=12))
    fig.update_layout(bargap=0.3)
    return layout_base(fig, altura_regioes(dados))


def altura_regioes(dados: pd.DataFrame) -> int:
    return 30 * len(dados) + 50


def grafico_setores_regioes(dados: pd.DataFrame) -> go.Figure:
    """Barras 100% empilhadas: composição setorial de cada região (mesma ordem do gráfico ao lado)."""
    fig = go.Figure()
    for setor in config.SETORES:
        fig.add_trace(
            go.Bar(
                x=dados[setor],
                y=dados.index,
                orientation="h",
                name=setor,
                marker=dict(color=CORES_SETOR[setor], line=dict(color="white", width=1)),
                text=[fmt_pct(v) if v >= 0.05 else "" for v in dados[setor]],
                textposition="inside",
                insidetextanchor="middle",
                textfont=dict(color="#0b0b0b" if setor == "Comércio" else "white", size=11),
                customdata=dados[setor].map(fmt_pct),
                hovertemplate="<b>%{y}</b><br>" + setor + ": %{customdata}<extra></extra>",
            )
        )
    fig.update_layout(
        barmode="stack",
        bargap=0.3,
        legend=dict(
            orientation="h", y=1.0, yanchor="bottom", x=0, traceorder="normal",
            itemclick=False, itemdoubleclick=False,
        ),
    )
    fig.update_xaxes(visible=False, range=[0, 1])
    fig.update_yaxes(showticklabels=False)
    layout_base(fig, altura_regioes(dados))
    fig.update_layout(margin=dict(l=0, r=0, t=10, b=0))
    return fig


def grafico_faixa_populacao(densidade: pd.Series) -> go.Figure:
    fig = go.Figure(
        go.Bar(
            x=densidade.index.astype(str),
            y=densidade.values,
            marker=dict(color=COR_BARRA, cornerradius=4),
            text=[fmt_dec(v) for v in densidade.values],
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>Municípios com %{x} habitantes</b><br>%{text} pequenos negócios por mil hab.<extra></extra>",
        )
    )
    fig.update_yaxes(visible=False, range=[0, densidade.max() * 1.18])
    fig.update_xaxes(tickfont=dict(size=12))
    fig.update_layout(bargap=0.35)
    return layout_base(fig, 260)


def grafico_mapa_setores(
    municipios: pd.DataFrame,
    fatias: pd.DataFrame,
    perfil: pd.Series,
    escolha: str,
    malha: dict,
    contorno: tuple[list, list],
    fatias_estado: pd.Series,
) -> go.Figure:
    dados = municipios.set_index("code_muni").join(fatias).join(perfil.rename("perfil")).reset_index()
    for setor in config.SETORES:
        dados[f"txt_{setor}"] = dados[setor].map(fmt_pct)
    detalhe = "<br>".join(
        f"{setor}: %{{customdata[{i + 3}]}} (estado: {fmt_pct(fatias_estado[setor])})"
        for i, setor in enumerate(config.SETORES)
    )
    custom = ["municipio", "drs", "perfil", *[f"txt_{s}" for s in config.SETORES]]

    if escolha == PERFIL:
        ordem = [*config.SETORES, EQUILIBRADO]
        cores = {**CORES_SETOR, EQUILIBRADO: COR_EQUILIBRADO}
        fig = px.choropleth(
            dados, geojson=malha, locations="code_muni", featureidkey="properties.code_muni",
            color="perfil", category_orders={"perfil": ordem}, color_discrete_map=cores, custom_data=custom,
        )
        titulo_legenda = "Setor em que o município se destaca"
        cabecalho = "Destaque: %{customdata[2]}<br><br>"
    else:
        dados["faixa"], rotulos = faixas_percentuais(dados[escolha])
        cores = dict(zip(rotulos, CORES_FAIXAS[len(CORES_FAIXAS) - len(rotulos):]))
        fig = px.choropleth(
            dados, geojson=malha, locations="code_muni", featureidkey="properties.code_muni",
            color="faixa", category_orders={"faixa": rotulos}, color_discrete_map=cores, custom_data=custom,
        )
        titulo_legenda = f"{escolha}: fatia dos pequenos negócios"
        cabecalho = ""
    fig.update_traces(
        marker_line_color="white",
        marker_line_width=0.5,
        hovertemplate="<b>%{customdata[0]}</b><br>%{customdata[1]}<br>" + cabecalho
        + "Fatia dos pequenos negócios por setor:<br>" + detalhe + "<extra></extra>",
    )
    adicionar_contorno(fig, contorno)
    fig.update_geos(fitbounds="locations", visible=False)
    fig.update_layout(
        legend=dict(
            title_text=titulo_legenda, orientation="h", yanchor="bottom", y=1.0, x=0,
            itemclick=False, itemdoubleclick=False,
        )
    )
    return layout_base(fig, 520)


def faixas_percentuais(valores: pd.Series) -> tuple[pd.Series, list[str]]:
    codigos, limites = pd.qcut(valores, q=N_FAIXAS, labels=False, retbins=True, duplicates="drop")
    rotulos = [f"{fmt_pct(limites[i])} a {fmt_pct(limites[i + 1])}" for i in range(len(limites) - 1)]
    return codigos.map(lambda i: rotulos[int(i)]), rotulos


def grafico_perfis(perfil: pd.Series) -> go.Figure:
    ordem = [*config.SETORES, EQUILIBRADO]
    contagem = perfil.value_counts().reindex(ordem, fill_value=0)[::-1]
    cores = [{**CORES_SETOR, EQUILIBRADO: COR_EQUILIBRADO}[p] for p in contagem.index]
    fig = go.Figure(
        go.Bar(
            x=contagem.values,
            y=contagem.index,
            orientation="h",
            marker=dict(color=cores, cornerradius=4),
            text=contagem.values,
            textposition="outside",
            cliponaxis=False,
            hovertemplate="<b>%{y}</b><br>%{x} municípios<extra></extra>",
        )
    )
    fig.update_xaxes(visible=False, range=[0, contagem.max() * 1.15])
    fig.update_layout(bargap=0.3)
    return layout_base(fig, 250)


def grafico_top_setor(municipios: pd.DataFrame, fatias: pd.DataFrame, setor: str) -> go.Figure:
    dados = municipios.set_index("code_muni").join(fatias[[setor]])
    dados = dados[dados["populacao"] >= POP_MINIMA_RANKING].nlargest(10, setor).sort_values(setor)
    fig = go.Figure(
        go.Bar(
            x=dados[setor],
            y=dados["municipio"],
            orientation="h",
            marker=dict(color=COR_BARRA, cornerradius=4),
            text=dados[setor].map(fmt_pct),
            textposition="outside",
            cliponaxis=False,
            customdata=dados[["drs"]],
            hovertemplate="<b>%{y}</b><br>%{customdata[0]}<br>" + setor + ": %{text} dos pequenos negócios<extra></extra>",
        )
    )
    fig.update_xaxes(visible=False, range=[0, dados[setor].max() * 1.15])
    fig.update_layout(bargap=0.3)
    return layout_base(fig, 360)


# --- Página --------------------------------------------------------------------------
def aba_painel(negocios: pd.DataFrame, municipios: pd.DataFrame, malha: dict, contorno) -> None:
    # Filtros, numa linha acima de tudo.
    f1, f2, f3, f4 = st.columns([1.2, 1.6, 1.2, 1.2])
    regiao = f1.selectbox("Região (DRS)", [TODO_ESTADO] + ORDEM_DRS)
    setores = f2.pills("Setor", config.SETORES, selection_mode="multi", default=config.SETORES)
    categorias = f3.pills("Porte", config.CATEGORIAS, selection_mode="multi", default=config.CATEGORIAS)
    indicador = f4.segmented_control("Indicador do mapa", [POR_MIL, TOTAL], default=POR_MIL)

    categorias = [c for c in config.CATEGORIAS if c in (categorias or [])] or config.CATEGORIAS
    setores = setores or config.SETORES
    indicador = indicador or POR_MIL

    if regiao != TODO_ESTADO:
        municipios = municipios[municipios["drs"] == regiao]
    filtro = (
        negocios["code_muni"].isin(municipios["code_muni"])
        & negocios["categoria"].isin(categorias)
        & negocios["setor"].isin(setores)
    )
    selecao = negocios[filtro]
    tabela = por_municipio(selecao, municipios)
    categorias_tabela = [c for c in config.CATEGORIAS if c in categorias]

    # Números de destaque.
    total = tabela["total"].sum()
    populacao = tabela["populacao"].sum()
    lider = tabela.loc[tabela["por_mil"].idxmax()]
    maior = tabela.loc[tabela["total"].idxmax()]
    k1, k2, k3, k4 = st.columns(4)
    k1.metric("Pequenos negócios ativos", fmt_int(total))
    k2.metric("Por mil habitantes", fmt_dec(total / populacao * 1000))
    k3.metric(
        "Maior concentração",
        lider["municipio"],
        f"{fmt_dec(lider['por_mil'])} por mil hab.",
        delta_color="off",
        delta_arrow="off",
    )
    k4.metric(
        "Maior número absoluto",
        maior["municipio"],
        f"{fmt_pct(maior['total'] / total)} do total",
        delta_color="off",
        delta_arrow="off",
    )

    # Mapa + ranking.
    col_mapa, col_rank = st.columns([3, 2])
    with col_mapa:
        st.subheader("Onde estão os pequenos negócios")
        destaque = st.selectbox(
            "Destacar município",
            sorted(tabela["municipio"]),
            index=None,
            placeholder="Digite o nome de um município",
        )
        st.plotly_chart(
            grafico_mapa(tabela, malha, indicador, destaque, contorno), width="stretch", config=CONFIG_PLOTLY
        )
        st.caption(
            f"Cada faixa reúne cerca de 1/{N_FAIXAS} dos municípios da seleção; as linhas escuras "
            "marcam os DRS. "
            + (
                "O indicador por mil habitantes compara cidades de tamanhos diferentes; "
                "o total tende a reproduzir o mapa da população."
                if indicador == POR_MIL
                else "O total acompanha o tamanho da população; veja também o indicador por mil habitantes."
            )
        )
    with col_rank:
        st.subheader(f"15 maiores: {indicador.lower()}")
        st.plotly_chart(grafico_ranking(tabela, indicador), width="stretch", config=CONFIG_PLOTLY)
        if indicador == POR_MIL:
            st.caption(
                "Municípios pequenos e turísticos podem aparecer no topo: poucos habitantes "
                "e muitos negócios voltados a visitantes."
            )

    # Composição.
    col_cat, col_set = st.columns([2, 3])
    with col_cat:
        st.subheader("Composição por porte")
        st.plotly_chart(grafico_categorias(tabela, categorias_tabela), width="stretch", config=CONFIG_PLOTLY)
        st.caption(
            "Categorias da Lei Complementar 123/2006, definidas pelo faturamento anual. "
            "Os percentuais consideram só os portes selecionados no filtro."
        )
        st.subheader("Grandes setores")
        st.plotly_chart(grafico_setores(selecao), width="stretch", config=CONFIG_PLOTLY)
    with col_set:
        st.subheader("Principais atividades (seções da CNAE)")
        st.plotly_chart(grafico_secoes(selecao), width="stretch", config=CONFIG_PLOTLY)

    # Tabela.
    st.subheader("Dados por município")
    exibir = tabela[
        ["municipio", "drs", "regiao_intermediaria", "populacao", "total", "por_mil", *categorias_tabela]
    ].sort_values("por_mil" if indicador == POR_MIL else "total", ascending=False)
    exibir["por_mil"] = exibir["por_mil"].round(1)
    exibir = exibir.rename(
        columns={
            "municipio": "Município",
            "drs": "DRS",
            "regiao_intermediaria": "Região (IBGE)",
            "populacao": "População",
            "total": "Pequenos negócios",
            "por_mil": "Por mil hab.",
        }
    )
    # Formato brasileiro fixo (2.933 / 288,4), independente do idioma do navegador.
    # O Styler muda só o texto exibido: ordenar pela coluna continua usando o número.
    colunas_inteiras = ["População", "Pequenos negócios", *categorias_tabela]
    tabela_formatada = exibir.style.format(fmt_int, subset=colunas_inteiras).format(
        fmt_dec, subset=["Por mil hab."]
    )
    st.dataframe(tabela_formatada, hide_index=True, width="stretch")
    st.download_button(
        "Baixar tabela (CSV)",
        exibir.to_csv(index=False, sep=";", decimal=",").encode("utf-8-sig"),
        file_name="pequenos_negocios_sp.csv",
        mime="text/csv",
    )


def conclusoes(
    negocios: pd.DataFrame,
    municipios: pd.DataFrame,
    tabela: pd.DataFrame,
    drs: pd.DataFrame,
    perfil: pd.Series,
    densidade_porte: pd.Series,
) -> list[str]:
    total = tabela["total"].sum()
    capital = tabela.loc[tabela["municipio"] == "São Paulo"].iloc[0]
    fatias_estado = participacao_setores(negocios.assign(uf="SP"), "uf").iloc[0]
    mei_estado = negocios.loc[negocios["categoria"] == config.MEI, "estabelecimentos"].sum() / total

    grande_sp = drs.loc[rotulo_drs("I")]
    resto = drs.drop(index=rotulo_drs("I"))
    topo, base = resto["por_mil"].idxmax(), resto["por_mil"].idxmin()
    mais_mei = drs["mei"].nlargest(2)

    industria = drs["Indústria"].idxmax()
    comercio = drs["Comércio"].nlargest(3).index

    dados_perfil = municipios.set_index("code_muni").join(perfil.rename("perfil"))
    def exemplos(setor: str, n: int = 3) -> str:
        cidades = dados_perfil[dados_perfil["perfil"] == setor].nlargest(n, "populacao")["municipio"]
        return ", ".join(cidades)
    por_drs = pd.crosstab(dados_perfil["drs"], dados_perfil["perfil"])
    agro_drs = (por_drs["Agropecuária"] / por_drs.sum(axis=1)).idxmax()
    ind_drs = (por_drs["Indústria"] / por_drs.sum(axis=1)).idxmax()

    def curto(rotulo: str) -> str:
        return rotulo.split(" – ")[1]

    return [
        f"**Os pequenos negócios se concentram ainda mais que a população.** A DRS da Grande "
        f"São Paulo reúne {fmt_pct(grande_sp['fatia_negocios'])} dos pequenos negócios do estado e "
        f"{fmt_pct(grande_sp['fatia_populacao'])} da população. Só a capital tem "
        f"{fmt_pct(capital['total'] / total)} dos negócios e "
        f"{fmt_pct(capital['populacao'] / tabela['populacao'].sum())} dos moradores.",
        f"**Cidade maior, mais negócios por habitante.** Nos municípios com mais de 500 mil habitantes "
        f"há {fmt_dec(densidade_porte.iloc[-1])} pequenos negócios por mil habitantes; nos de até 10 mil, "
        f"{fmt_dec(densidade_porte.iloc[0])}. Mercado consumidor maior sustenta mais empresas de "
        "serviço e comércio.",
        f"**A Grande SP tem a maior densidade ({fmt_dec(grande_sp['por_mil'])} por mil hab.).** "
        f"Fora dela, a maior está na DRS de {curto(topo)} ({fmt_dec(resto.loc[topo, 'por_mil'])}) e a "
        f"menor na de {curto(base)} ({fmt_dec(resto.loc[base, 'por_mil'])}). A média do estado é "
        f"{fmt_dec(total / tabela['populacao'].sum() * 1000)}.",
        f"**O MEI pesa mais no litoral.** No estado, {fmt_pct(mei_estado)} dos pequenos negócios são MEIs; "
        f"nas DRS de {curto(mais_mei.index[0])} e {curto(mais_mei.index[1])}, são "
        f"{fmt_pct(mais_mei.iloc[0])} e {fmt_pct(mais_mei.iloc[1])}. Uma hipótese é o peso do turismo e "
        "dos serviços pessoais, em que o negócio de uma pessoa só é comum."
        if {curto(i) for i in mais_mei.index} <= {"Baixada Santista", "Registro", "Taubaté"}
        else f"**Onde o MEI pesa mais:** {curto(mais_mei.index[0])} ({fmt_pct(mais_mei.iloc[0])}) e "
        f"{curto(mais_mei.index[1])} ({fmt_pct(mais_mei.iloc[1])}), contra {fmt_pct(mei_estado)} no estado.",
        f"**Serviços são {fmt_pct(fatias_estado['Serviços'])} dos pequenos negócios do estado, mas longe "
        f"da capital o comércio pesa mais.** O comércio chega a "
        + ", ".join(f"{fmt_pct(drs.loc[c, 'Comércio'])} na DRS de {curto(c)}" for c in comercio)
        + f", contra {fmt_pct(fatias_estado['Comércio'])} no estado. A maior fatia de indústria também "
        f"está em {curto(industria)} ({fmt_pct(drs.loc[industria, 'Indústria'])}), polo calçadista."
        if curto(industria) == "Franca"
        else f"**Serviços são {fmt_pct(fatias_estado['Serviços'])} dos pequenos negócios do estado.** "
        f"A maior fatia de indústria está em {curto(industria)} ({fmt_pct(drs.loc[industria, 'Indústria'])}).",
        f"**Cada parte do estado tem uma vocação.** Pelo perfil de especialização, a indústria se destaca "
        f"em municípios como {exemplos('Indústria')} e é mais frequente na DRS de {curto(ind_drs)}; "
        f"o comércio, em {exemplos('Comércio')}; a agropecuária é mais frequente na DRS de {curto(agro_drs)}. "
        f"Serviços marcam as grandes cidades: {exemplos('Serviços')}.",
    ]


def aba_analise(negocios: pd.DataFrame, municipios: pd.DataFrame, malha: dict, contorno) -> None:
    tabela = por_municipio(negocios, municipios)
    drs = resumo_regional(negocios, municipios, "drs").reindex(ORDEM_DRS)
    fatias = participacao_setores(negocios)
    perfil, _ = perfil_setorial(fatias)
    densidade_porte = por_faixa_populacao(tabela)
    fatias_estado = participacao_setores(negocios.assign(uf="SP"), "uf").iloc[0]

    st.subheader("Principais conclusões")
    itens = conclusoes(negocios, municipios, tabela, drs, perfil, densidade_porte)
    st.markdown("\n".join(f"{i}. {texto}" for i, texto in enumerate(itens, start=1)))
    st.caption(
        "Esta aba usa todos os pequenos negócios (MEI, ME e EPP) de todos os setores; "
        "os filtros do painel não se aplicam aqui."
    )

    # Regiões.
    st.subheader("Regiões do estado")
    escolha = st.segmented_control(
        "Divisão regional", list(DIVISOES), default=list(DIVISOES)[0], label_visibility="collapsed"
    ) or list(DIVISOES)[0]
    nivel = DIVISOES[escolha]
    regioes = resumo_regional(negocios, municipios, nivel)
    if nivel == "drs":
        regioes = regioes.reindex(ORDEM_DRS)
    media_estado = tabela["total"].sum() / tabela["populacao"].sum() * 1000

    ordenado = regioes.sort_values("por_mil")
    col_barras, col_setores = st.columns([1, 1])
    with col_barras:
        st.markdown(f"**Pequenos negócios por mil habitantes** (estado: {fmt_dec(media_estado)})")
        st.plotly_chart(grafico_barras_regioes(ordenado), width="stretch", config=CONFIG_PLOTLY)
    with col_setores:
        st.markdown("**Composição por grande setor**")
        st.plotly_chart(grafico_setores_regioes(ordenado), width="stretch", config=CONFIG_PLOTLY)

    exibir = regioes.reset_index(names="Região").rename(
        columns={
            "municipios": "Municípios",
            "populacao": "População",
            "total": "Pequenos negócios",
            "por_mil": "Por mil hab.",
            "fatia_negocios": "% do estado",
            "mei": "% MEI",
        }
    ).drop(columns=["fatia_populacao"])
    colunas_pct = ["% do estado", "% MEI", *config.SETORES]
    st.dataframe(
        exibir.style.format(fmt_int, subset=["Municípios", "População", "Pequenos negócios"])
        .format(fmt_dec, subset=["Por mil hab."])
        .format(fmt_pct, subset=colunas_pct),
        hide_index=True,
        width="stretch",
        height=min(35 * (len(exibir) + 1) + 3, 650),
    )
    st.caption(
        "\"% do estado\": fatia dos pequenos negócios do estado que fica na região. Setores: fatia de cada "
        "grande setor nos pequenos negócios da região. Os DRS são a divisão da Secretaria de Estado da "
        "Saúde; as regiões intermediárias são a divisão do IBGE."
    )

    # Setores no mapa.
    st.subheader("Onde está cada setor")
    opcoes = [PERFIL, *config.SETORES]
    escolha_setor = st.segmented_control(
        "Setor no mapa", opcoes, default=PERFIL, label_visibility="collapsed"
    ) or PERFIL
    col_mapa, col_lado = st.columns([3, 2])
    with col_mapa:
        st.plotly_chart(
            grafico_mapa_setores(municipios, fatias, perfil, escolha_setor, malha, contorno, fatias_estado),
            width="stretch",
            config=CONFIG_PLOTLY,
        )
    with col_lado:
        if escolha_setor == PERFIL:
            st.markdown("**Municípios por perfil**")
            st.plotly_chart(grafico_perfis(perfil), width="stretch", config=CONFIG_PLOTLY)
            st.markdown(
                "**Como ler.** Serviços é o maior setor em quase todo município, então pintar pelo "
                "maior setor deixaria o mapa quase todo de uma cor só. Aqui cada município recebe o "
                "setor em que ele **mais se destaca em relação aos outros municípios**: a fatia do "
                "setor é comparada com a mediana do estado, em desvios-padrão. Se nenhum setor fica "
                f"pelo menos {fmt_dec(LIMIAR_PERFIL)} desvio-padrão acima, o perfil é *equilibrado*."
            )
        else:
            st.markdown(
                f"**{escolha_setor}: maiores fatias entre municípios com "
                f"{fmt_int(POP_MINIMA_RANKING)} habitantes ou mais**"
            )
            st.plotly_chart(grafico_top_setor(municipios, fatias, escolha_setor), width="stretch", config=CONFIG_PLOTLY)
            st.caption(
                f"No estado, {escolha_setor.lower()} é {fmt_pct(fatias_estado[escolha_setor])} dos pequenos "
                "negócios. O corte de população evita que cidades muito pequenas, com poucos negócios, "
                "dominem a lista."
            )
    st.caption(
        "Atenção: a base cobre só pequenos negócios e conta estabelecimentos, não empregos nem faturamento. "
        "Uma cidade com poucas fábricas grandes pode ter pouca indústria aqui."
    )


def aba_metodologia(ano_pop: int) -> None:
    st.markdown(
        f"""
- **Unidade:** estabelecimento ativo (cada CNPJ completo, matriz ou filial) no município.
  Uma empresa com filiais em várias cidades conta uma vez em cada uma.
- **Porte:** a Receita classifica o MEI como microempresa; aqui ele é separado pela opção
  pelo MEI no cadastro do Simples Nacional. Empresas de porte "demais" ficam de fora.
- **Setor:** pela atividade principal (CNAE 2.0), agrupada em seções e nos cinco grandes
  setores do IBGE.
- **Por mil habitantes:** compara municípios e regiões de tamanhos diferentes. O total absoluto
  quase só repete o mapa da população.
- **Perfil de especialização:** para cada município e setor, a fatia do setor nos pequenos negócios
  é comparada com a dos demais municípios: (fatia − mediana) ÷ desvio-padrão. O perfil é o setor
  com o maior valor, desde que seja de pelo menos {fmt_dec(LIMIAR_PERFIL)}; senão, *equilibrado*.
  Usar o desvio-padrão de cada setor põe setores grandes (serviços) e pequenos (agropecuária) na
  mesma régua.
- **Regiões:** os 17 Departamentos Regionais de Saúde (DRS) da Secretaria de Estado da Saúde,
  conforme a relação de municípios da Deliberação CIB nº 36/2025, e as 11 regiões geográficas
  intermediárias do IBGE (2017).
- **População:** estimativa do IBGE para {ano_pop} (SIDRA, tabela 6579).
- Código-fonte e ETL: [github.com/diogoksilva/dashboard-mpe-sp](https://github.com/diogoksilva/dashboard-mpe-sp).
"""
    )


def main() -> None:
    try:
        negocios, municipios, malha, contorno = carregar(versao_dos_dados())
    except FileNotFoundError:
        st.warning(
            "Nenhum dado processado encontrado. Rode o ETL antes de abrir o dashboard:\n\n"
            "```\npython -m src.etl.download\npython -m src.etl.transform\n```"
        )
        st.stop()

    ano_pop = int(municipios["ano_populacao"].iloc[0])
    st.title("Pequenos negócios no estado de São Paulo")
    st.caption(
        f"Estabelecimentos ativos de MEIs, microempresas e empresas de pequeno porte por município. "
        f"Fontes: dados abertos do CNPJ da Receita Federal ({config.REFERENCIA}) e estimativa de "
        f"população do IBGE ({ano_pop})."
    )

    painel, analise, metodologia = st.tabs(["Painel", "Análise", "Metodologia"])
    with painel:
        aba_painel(negocios, municipios, malha, contorno)
    with analise:
        aba_analise(negocios, municipios, malha, contorno)
    with metodologia:
        aba_metodologia(ano_pop)


if __name__ == "__main__":
    main()

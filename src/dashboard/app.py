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

# Cores validadas (contraste e daltonismo) com o validador de paletas do projeto.
# Mapa: 5 faixas de uma rampa azul, do claro (menos) ao escuro (mais).
CORES_FAIXAS = ["#84b9f3", "#519ced", "#2370cd", "#1757ac", "#0e3d7e"]
COR_BARRA = "#257de0"
CORES_CATEGORIA = {config.MEI: "#257de0", config.ME: "#f47230", config.EPP: "#00b894"}
TEXTO_SECUNDARIO = "#666666"
N_FAIXAS = len(CORES_FAIXAS)
# Sem zoom pela rodinha do mouse: rolar a página por cima do mapa não deve mexer nele.
CONFIG_PLOTLY = {"scrollZoom": False, "displaylogo": False, "locale": "pt-BR"}

POR_MIL = "Por mil habitantes"
TOTAL = "Total de estabelecimentos"
TODO_ESTADO = "Todo o estado"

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
@st.cache_data
def carregar() -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    negocios = pd.read_parquet(config.PROCESSED_DIR / "pequenos_negocios.parquet")
    negocios["setor"] = negocios["secao"].map(config.SETOR_POR_SECAO).fillna(config.SETOR_PADRAO)
    negocios.loc[negocios["secao"] == "Sem CNAE", "setor"] = "Sem CNAE"
    municipios = pd.read_parquet(config.PROCESSED_DIR / "municipios_sp.parquet")
    with open(config.PROCESSED_DIR / "malha_sp.geojson", encoding="utf-8") as f:
        malha = json.load(f)
    return negocios, municipios, malha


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


def grafico_mapa(tabela: pd.DataFrame, malha: dict, indicador: str, destaque: str | None) -> go.Figure:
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
        custom_data=["municipio", "regiao_intermediaria", "txt_total", "txt_por_mil", "txt_pop", "posicao"],
    )
    fig.update_traces(
        marker_line_color="white",
        marker_line_width=0.6,
        hovertemplate=(
            "<b>%{customdata[0]}</b><br>Região de %{customdata[1]}<br><br>"
            "Pequenos negócios: %{customdata[2]}<br>"
            "Por mil habitantes: %{customdata[3]}<br>"
            "População: %{customdata[4]}<br>"
            f"Posição: %{{customdata[5]}}º de {len(dados)}<extra></extra>"
        ),
    )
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


# --- Página --------------------------------------------------------------------------
def main() -> None:
    try:
        negocios, municipios, malha = carregar()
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

    # Filtros, numa linha acima de tudo.
    f1, f2, f3, f4 = st.columns([1.2, 1.6, 1.2, 1.2])
    regioes = [TODO_ESTADO] + sorted(municipios["regiao_intermediaria"].unique())
    regiao = f1.selectbox("Região (IBGE)", regioes)
    setores = f2.pills("Setor", config.SETORES, selection_mode="multi", default=config.SETORES)
    categorias = f3.pills("Porte", config.CATEGORIAS, selection_mode="multi", default=config.CATEGORIAS)
    indicador = f4.segmented_control("Indicador do mapa", [POR_MIL, TOTAL], default=POR_MIL)

    categorias = [c for c in config.CATEGORIAS if c in (categorias or [])] or config.CATEGORIAS
    setores = setores or config.SETORES
    indicador = indicador or POR_MIL

    if regiao != TODO_ESTADO:
        municipios = municipios[municipios["regiao_intermediaria"] == regiao]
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
        st.plotly_chart(grafico_mapa(tabela, malha, indicador, destaque), width="stretch", config=CONFIG_PLOTLY)
        st.caption(
            f"Cada faixa reúne cerca de 1/{N_FAIXAS} dos municípios da seleção. "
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
        ["municipio", "regiao_intermediaria", "populacao", "total", "por_mil", *categorias_tabela]
    ].sort_values("por_mil" if indicador == POR_MIL else "total", ascending=False)
    exibir["por_mil"] = exibir["por_mil"].round(1)
    exibir = exibir.rename(
        columns={
            "municipio": "Município",
            "regiao_intermediaria": "Região",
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

    with st.expander("Metodologia"):
        st.markdown(
            f"""
- **Unidade:** estabelecimento ativo (cada CNPJ completo, matriz ou filial) no município.
  Uma empresa com filiais em várias cidades conta uma vez em cada uma.
- **Porte:** a Receita classifica o MEI como microempresa; aqui ele é separado pela opção
  pelo MEI no cadastro do Simples Nacional. Empresas de porte "demais" ficam de fora.
- **Setor:** pela atividade principal (CNAE 2.0), agrupada em seções e nos cinco grandes
  setores do IBGE.
- **Regiões:** regiões geográficas intermediárias do IBGE (2017).
- **População:** estimativa do IBGE para {ano_pop} (SIDRA, tabela 6579).
- Código-fonte e ETL: [github.com/diogoksilva/dashboard-mpe-sp](https://github.com/diogoksilva/dashboard-mpe-sp).
"""
        )


if __name__ == "__main__":
    main()

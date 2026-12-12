
# ETAPA 7 - FRONTEND - CHAMPION x CHALLENGER (POLÍTICA DE CRÉDITO PJ)
# Para abrir o painel, rode no terminal (dentro da pasta do projeto):
     # streamlit run app/painel.py
# O painel só LÊ as tabelas-resumo geradas pelos scripts anteriores.

from pathlib import Path
import sqlite3
import pandas as pd
import streamlit as st
import plotly.graph_objects as go

# o banco fica uma pasta acima de "app", dentro de "dados"
BANCO = Path(__file__).parent.parent / "dados" / "champion_challenger.db"

# configuração da página: título da aba do navegador e largura total
st.set_page_config(page_title="Champion x Challenger PJ", layout="wide")

# ---------------------------------------------------------------------
# VISUAL DO PAINEL (cores e formato dos cartões e dos painéis)
# ---------------------------------------------------------------------
# CSS é a linguagem que define a aparência de uma página da web.
# Aqui ele cria o "cartão com degradê" e a moldura dos gráficos.
st.markdown("""
<style>
.cartao {
    border-radius: 6px;                 /* cantos arredondados */
    padding: 18px 20px;                 /* espaço interno */
    color: white;
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);   /* sombra suave */
    margin-bottom: 18px;
}
.cartao .valor  { font-size: 1.9rem; font-weight: 700; line-height: 1.2; }
.cartao .rotulo { font-size: 0.8rem; letter-spacing: 0.08em;
                  text-transform: uppercase; opacity: 0.9; }
.cartao .extra  { font-size: 0.85rem; margin-top: 10px; opacity: 0.95; }

/* painel em volta de cada gráfico */
[data-testid="stPlotlyChart"] {
    border-radius: 6px;
    overflow: hidden;                   /* corta o gráfico nos cantos arredondados */
    box-shadow: 0 4px 14px rgba(0, 0, 0, 0.25);
}
</style>
""", unsafe_allow_html=True)


def cartao(rotulo, valor, extra, cor):
    """Desenha um cartão colorido: a cor começa forte e escurece para a direita."""
    st.markdown(f"""
    <div class="cartao" style="background: linear-gradient(90deg, {cor} 0%, #16181f 100%);">
        <div class="valor">{valor}</div>
        <div class="rotulo">{rotulo}</div>
        <div class="extra">{extra}</div>
    </div>
    """, unsafe_allow_html=True)


def br(numero, casas=2):
    """Escreve o número no padrão brasileiro: 1.234,56"""
    texto = f"{numero:,.{casas}f}"
    return texto.replace(",", "X").replace(".", ",").replace("X", ".")


@st.cache_data                      # guarda o resultado para não reler o banco a cada clique
def ler_tabela(consulta):
    """Roda uma consulta no banco e devolve uma tabela (DataFrame)."""
    conn = sqlite3.connect(BANCO)
    tabela = pd.read_sql(consulta, conn)
    conn.close()
    return tabela


# PARTE DOS DADOS
grupo = ler_tabela("SELECT * FROM resultado_grupo").set_index("grupo_teste")
mensal = ler_tabela("SELECT * FROM resultado_mensal ORDER BY safra")
safra = ler_tabela("SELECT * FROM resultado_safra ORDER BY safra")
faixa = ler_tabela("SELECT * FROM resultado_faixa ORDER BY faixa_score")
cenarios = ler_tabela("SELECT * FROM cenarios")
desvios = ler_tabela("SELECT * FROM aderencia_resumo")

champ = grupo.loc["CHAMPION"]
chall = grupo.loc["CHALLENGER"]

# CABEÇALHO
st.title("Champion x Challenger | Política de Crédito PJ")
inicio = pd.to_datetime(mensal["safra"].min()).strftime("%m/%Y")
fim = pd.to_datetime(mensal["safra"].max()).strftime("%m/%Y")
st.caption(f"Propostas de {inicio} a {fim}  |  Dados simulados para estudo")

# INDICADORES PRINCIPAIS (os "cartões" do topo)
col1, col2, col3, col4 = st.columns(4)

var_aprov = chall["aprovacao_pct"] - champ["aprovacao_pct"]
var_over30 = chall["over30_mob3_pct"] - champ["over30_mob3_pct"]
auditoria = ler_tabela("""
    SELECT SUM(flag_fora_politica)                AS desvios,
           100.0 * (1 - AVG(flag_fora_politica))   AS aderencia_pct
    FROM propostas_auditadas
    WHERE grupo_teste = 'CHALLENGER'
""").iloc[0]
qtd_desvios = int(auditoria["desvios"])
aderencia = auditoria["aderencia_pct"]


# seta para cima ou para baixo, conforme a variação
def seta(variacao):
    return "▲" if variacao > 0 else "▼"


with col1:
    cartao("Propostas no teste",
           br(champ["propostas"] + chall["propostas"], 0),
           f"Champion {br(champ['propostas'], 0)} | Challenger {br(chall['propostas'], 0)}",
           "#17b6c9")                   # verde-água
with col2:
    cartao("Aprovação do challenger",
           f"{br(chall['aprovacao_pct'])}%",
           f"{seta(var_aprov)} {br(var_aprov)} p.p. sobre o champion ({br(champ['aprovacao_pct'])}%)",
           "#ff8a3d")                   # laranja (mesma cor do challenger nos gráficos)
with col3:
    cartao("Over 30 MOB 3 do challenger",
           f"{br(chall['over30_mob3_pct'])}%",
           f"{seta(var_over30)} {br(var_over30)} p.p. sobre o champion ({br(champ['over30_mob3_pct'])}%)",
           "#f0556a")                   # vermelho (atraso)
with col4:
    cartao("Aderência do challenger",
           f"{br(aderencia)}%",
           f"{br(qtd_desvios, 0)} propostas decididas fora da política",
           "#8b5cf6")                   # roxo

# CORES DOS GRÁFICOS
PAINEL = "#16181f"      # fundo dos gráficos (um tom mais claro que a página)
AZUL = "#4c8dff"        # champion
LARANJA = "#ff8a3d"     # challenger
VERMELHO = "#f0556a"    # linha do teto de risco
GRUPOS = [("CHAMPION", "Champion", AZUL), ("CHALLENGER", "Challenger", LARANJA)]


def grafico_linhas(tabela, coluna, sufixo_hover):
    """Gráfico de linhas com uma série por grupo (champion e challenger)."""
    figura = go.Figure()
    for codigo, nome, cor in GRUPOS:
        serie = tabela[tabela["grupo_teste"] == codigo]
        rotulos = pd.to_datetime(serie["safra"]).dt.strftime("%m/%Y")   # "2026-03" vira "03/2026"
        figura.add_trace(go.Scatter(
            x=rotulos, y=serie[coluna], name=nome,
            mode="lines+markers",
            line=dict(color=cor, width=3, shape="spline"), marker=dict(size=8),
            hovertemplate="%{y:.2f}" + sufixo_hover + "<extra>" + nome + "</extra>",
        ))
        # rótulo direto no último ponto de cada linha
        figura.add_annotation(
            x=rotulos.iloc[-1], y=serie[coluna].iloc[-1],
            text=f"{nome}: {br(serie[coluna].iloc[-1])}%",
            showarrow=False, xanchor="left", xshift=10,
        )
    figura.update_layout(
        height=360,
        margin=dict(l=20, r=150, t=20, b=20),
        paper_bgcolor=PAINEL, plot_bgcolor=PAINEL,
        hovermode="x unified",
        legend=dict(orientation="h", y=1.12),
        yaxis=dict(ticksuffix="%", rangemode="tozero"),
    )
    return figura


# EVOLUÇÃO: APROVAÇÃO E ATRASO
col_esq, col_dir = st.columns(2)
with col_esq:
    st.subheader("Taxa de aprovação por mês")
    st.plotly_chart(grafico_linhas(mensal, "aprovacao_pct", "%"), width="stretch")
with col_dir:
    st.subheader("Over 30 MOB 3 por safra")
    st.plotly_chart(grafico_linhas(safra, "over30_mob3_pct", "%"), width="stretch")
    st.caption("Só entram as safras que já completaram 3 meses de vida.")

# RESULTADO POR FAIXA DE SCORE
st.subheader("Recomendação por faixa de score")

colunas = st.columns(len(faixa))
for coluna, (_, f) in zip(colunas, faixa.iterrows()):
    texto = f"**Faixa {f['faixa_score']}: {f['recomendacao']}**  \n{f['motivo']}"
    with coluna:
        if f["recomendacao"] == "ADOTAR CHALLENGER":
            st.success(texto, icon="🟢")
        elif f["recomendacao"] == "MANTER CHAMPION":
            st.error(texto, icon="🔴")
        elif f["recomendacao"] == "AGUARDAR":
            st.warning(texto, icon="🟡")
        else:
            st.info(texto, icon="⚪")

# barras: atraso de cada grupo por faixa, com a linha do teto de risco
TETO = 6.0   # mesmo teto usado no 05_resultado_teste.py
barras = go.Figure()
for codigo, nome, cor in GRUPOS:
    col_valor = f"over30_{codigo.lower()}_pct"
    barras.add_trace(go.Bar(
        x=[f"Faixa {f}" for f in faixa["faixa_score"]], y=faixa[col_valor], name=nome,
        marker_color=cor,
        text=faixa[col_valor].map(lambda v: "" if pd.isna(v) else f"{br(v)}%"),
        textposition="outside",
        hovertemplate="%{y:.2f}%<extra>" + nome + "</extra>",
    ))
barras.add_hline(y=TETO, line=dict(color=VERMELHO, dash="dash"),
                 annotation_text=f"Teto de risco: {br(TETO, 1)}%", annotation_position="top left")
barras.update_layout(
    height=380, barmode="group", bargap=0.3,
    margin=dict(l=20, r=20, t=30, b=20),
    paper_bgcolor=PAINEL, plot_bgcolor=PAINEL,
    legend=dict(orientation="h", y=1.12),
    yaxis=dict(ticksuffix="%", title="Over 30 MOB 3"),
)
st.plotly_chart(barras, width="stretch")
st.caption("Faixa sem barra = a política não aprova a faixa, então não há atraso para medir.")

# CENÁRIOS
st.subheader("Cenários de política")
st.caption("Como ficaria a carteira se cada política fosse aplicada a todas as propostas, "
           "com o mesmo mix de faixas do teste.")
st.dataframe(cenarios.rename(columns={
                 "cenario": "Cenário", "faixas_challenger": "Faixas com regra do challenger",
                 "aprovacao_pct": "Aprovação (%)", "volume_mes_mi": "Volume aprovado por mês (R$ mi)",
                 "over30_mob3_pct": "Over 30 MOB 3 (%)"}),
             hide_index=True, width="stretch")

# ABAS DE DETALHE
st.subheader("Detalhes")
aba_faixa, aba_aderencia, aba_qualidade = st.tabs(
    ["Números por faixa", "Aderência à política", "Qualidade dos dados"])

# ----- ABA 1: a tabela completa da comparação por faixa -----
with aba_faixa:
    st.dataframe(faixa, hide_index=True, width="stretch")
    st.caption("p-valor abaixo de 0,05 = diferença de atraso estatisticamente significativa "
               "(teste z para duas proporções).")

# ----- ABA 2: desvios da esteira em relação à política -----
with aba_aderencia:
    if desvios.empty:
        st.success("Nenhum desvio: a esteira seguiu a política em todas as propostas.")
    else:
        st.markdown("**Propostas decididas fora da política** (ficam fora da comparação)")
        st.dataframe(desvios, hide_index=True, width="stretch")
        st.markdown("**Atraso desses contratos**")
        st.dataframe(ler_tabela("SELECT * FROM desempenho_desvios"),
                     hide_index=True, width="stretch")

# ----- ABA 3: ocorrências de qualidade e controle das cargas -----
with aba_qualidade:
    st.markdown("**Ocorrências encontradas e tratadas**")
    st.dataframe(ler_tabela("SELECT * FROM qualidade_ocorrencias ORDER BY ref_carga"),
                 hide_index=True, width="stretch")

    st.markdown("**Controle das cargas**")
    st.dataframe(ler_tabela("""
        SELECT tabela,
               COUNT(DISTINCT referencia) AS meses_carregados,
               SUM(linhas)                AS linhas,
               MAX(data_carga)            AS ultima_carga
        FROM controle_cargas
        GROUP BY tabela
    """), hide_index=True, width="stretch")

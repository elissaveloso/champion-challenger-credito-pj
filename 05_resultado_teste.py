# RESULTADO DO TESTE CHAMPION x CHALLENGER
# Rotina: depois da auditoria (04), este script:
    # A. monta a base válida do teste (sem propostas sem grupo e sem desvios de política);
    # B. calcula aprovação, volume e prazo de decisão por mês e grupo;
    # C. calcula o Over 30 no 3º mês de vida (Over 30 MOB 3) por safra e grupo;
    # D. compara os grupos por faixa de score, com teste estatístico, e recomenda;
    # E. estima como ficaria a carteira em cada cenário de política.
# O painel lê as tabelas-resumo gravadas aqui.

from pathlib import Path
from math import sqrt
from statistics import NormalDist    # distribuição normal (já vem no Python)
import sqlite3
import pandas as pd

BANCO = Path(__file__).parent / "dados" / "champion_challenger.db"
conn = sqlite3.connect(BANCO)

# ---- CRITÉRIOS DE DECISÃO (definidos ANTES de olhar o resultado: mude aqui, e só aqui) ----
MOB_REFERENCIA = 3        # mês de vida em que meço o atraso
TOLERANCIA_PIORA = 1.0    # piora máxima aceita no Over 30 MOB 3, em pontos percentuais
TETO_OVER30 = 6.0         # Over 30 MOB 3 máximo aceito em qualquer faixa (apetite de risco)
MIN_CONTRATOS = 300       # contratos maduros mínimos no challenger para decidir
CONFIANCA = 0.95          # nível de confiança do teste estatístico


def teste_proporcoes(sucessos_1, total_1, sucessos_2, total_2):
    """Teste z para duas proporções. Devolve o p-valor (bicaudal).
    p-valor baixo (< 0,05) = a diferença dificilmente é obra do acaso."""
    if total_1 == 0 or total_2 == 0:
        return None
    p_comum = (sucessos_1 + sucessos_2) / (total_1 + total_2)
    erro = sqrt(p_comum * (1 - p_comum) * (1 / total_1 + 1 / total_2))
    if erro == 0:
        return None
    z = (sucessos_2 / total_2 - sucessos_1 / total_1) / erro
    return round(2 * (1 - NormalDist().cdf(abs(z))), 4)


# PARTE A - BASE VÁLIDA DO TESTE
# fica de fora:
#   - proposta sem grupo (não dá para saber qual política valia);
#   - TODAS as propostas dos dias em que houve desvio de política, nos DOIS grupos.
# Por que tirar os dois grupos: se eu tirasse só as propostas erradas do challenger,
# sobrariam naquele período só as que a política aprovaria, e a aprovação do
# challenger ficaria inflada. Tirando o dia inteiro dos dois lados, o sorteio continua justo.
conn.execute("DROP TABLE IF EXISTS base_teste")
conn.execute("""
CREATE TABLE base_teste AS
SELECT p.*
FROM tratada_propostas p
WHERE p.flag_sem_grupo = 0
  AND p.data_proposta NOT IN (SELECT DISTINCT data_proposta
                              FROM propostas_auditadas
                              WHERE flag_fora_politica = 1)
""")
conn.execute("CREATE INDEX IF NOT EXISTS ix_base_id ON base_teste (id_proposta)")
conn.commit()
print("propostas válidas para o teste:", conn.execute("SELECT COUNT(*) FROM base_teste").fetchone()[0])
print("dias fora do teste por desvio de política:", conn.execute("""
    SELECT COUNT(DISTINCT data_proposta) FROM propostas_auditadas
    WHERE flag_fora_politica = 1""").fetchone()[0])

# quanto atrasaram os contratos aprovados FORA da política? (ficam fora do teste)
desvios = pd.read_sql("""
    SELECT a.tipo_desvio,
           COUNT(*)                                             AS contratos_maduros,
           ROUND(100.0 * AVG(d.dias_atraso > 30), 2)            AS over30_mob3_pct
    FROM propostas_auditadas a
    JOIN tratada_desempenho d ON d.id_proposta = a.id_proposta
    WHERE a.flag_fora_politica = 1
      AND d.mob = ?
    GROUP BY a.tipo_desvio
""", conn, params=(MOB_REFERENCIA,))
desvios.to_sql("desempenho_desvios", conn, if_exists="replace", index=False)
print("desempenho dos desvios:")
print(desvios.to_string(index=False))

# PARTE B - RESULTADO MENSAL (aprovação, volume e prazo de decisão)
resultado_mensal = pd.read_sql("""
    SELECT
        safra,
        grupo_teste,
        COUNT(*)                                                         AS propostas,
        SUM(decisao = 'APROVADA')                                        AS aprovadas,
        ROUND(100.0 * SUM(decisao = 'APROVADA') / COUNT(*), 2)           AS aprovacao_pct,
        ROUND(SUM(valor_aprovado) / 1e6, 2)                              AS valor_aprovado_mi,
        ROUND(SUM(valor_aprovado) / NULLIF(SUM(decisao = 'APROVADA'), 0), 0) AS ticket_medio,
        ROUND(AVG(dias_decisao), 2)                                      AS prazo_decisao_dias
    FROM base_teste
    GROUP BY safra, grupo_teste
    ORDER BY safra, grupo_teste
""", conn)
resultado_mensal.to_sql("resultado_mensal", conn, if_exists="replace", index=False)
print("linhas em resultado_mensal:", len(resultado_mensal))

# PARTE C - OVER 30 MOB 3 POR SAFRA
# contrato "maduro" = já tem a fotografia do 3º mês de vida
# "mau" = mais de 30 dias de atraso nessa fotografia
consulta_mob = """
    SELECT
        b.safra,
        b.grupo_teste,
        b.faixa_score,
        d.id_proposta,
        b.valor_aprovado,
        CASE WHEN d.dias_atraso > 30 THEN 1 ELSE 0 END AS mau
    FROM tratada_desempenho d
    JOIN base_teste b ON b.id_proposta = d.id_proposta
    WHERE d.mob = ?
      AND d.flag_sem_aprovacao = 0
"""
maduros = pd.read_sql(consulta_mob, conn, params=(MOB_REFERENCIA,))

resultado_safra = (maduros.groupby(["safra", "grupo_teste"])
                   .agg(contratos_maduros=("id_proposta", "count"), maus=("mau", "sum"))
                   .reset_index())
resultado_safra["over30_mob3_pct"] = (100 * resultado_safra["maus"]
                                      / resultado_safra["contratos_maduros"]).round(2)
resultado_safra.to_sql("resultado_safra", conn, if_exists="replace", index=False)
print("safras maduras:", resultado_safra["safra"].nunique())

# PARTE D - COMPARAÇÃO POR FAIXA DE SCORE
# junta, para cada faixa e grupo, a aprovação (todas as propostas)
# e o atraso (só os contratos maduros)
aprovacao_faixa = pd.read_sql("""
    SELECT grupo_teste, faixa_score,
           COUNT(*)                                     AS propostas,
           SUM(decisao = 'APROVADA')                    AS aprovadas,
           SUM(valor_aprovado)                          AS valor_aprovado
    FROM base_teste
    GROUP BY grupo_teste, faixa_score
""", conn)
atraso_faixa = (maduros.groupby(["grupo_teste", "faixa_score"])
                .agg(maduros=("id_proposta", "count"), maus=("mau", "sum"))
                .reset_index())
faixa = aprovacao_faixa.merge(atraso_faixa, on=["grupo_teste", "faixa_score"], how="left").fillna(0)

# uma linha por faixa, com as colunas do champion e do challenger lado a lado
champ = faixa[faixa["grupo_teste"] == "CHAMPION"].set_index("faixa_score")
chall = faixa[faixa["grupo_teste"] == "CHALLENGER"].set_index("faixa_score")


def pct(parte, total):
    """Percentual com 2 casas; devolve None quando não há base para calcular."""
    return round(100 * parte / total, 2) if total > 0 else None


linhas = []
for f in sorted(champ.index):
    a, b = champ.loc[f], chall.loc[f]
    linha = {
        "faixa_score": int(f),
        "propostas_champion": int(a["propostas"]),
        "propostas_challenger": int(b["propostas"]),
        "aprovacao_champion_pct": pct(a["aprovadas"], a["propostas"]),
        "aprovacao_challenger_pct": pct(b["aprovadas"], b["propostas"]),
        "ticket_champion": round(a["valor_aprovado"] / a["aprovadas"]) if a["aprovadas"] else None,
        "ticket_challenger": round(b["valor_aprovado"] / b["aprovadas"]) if b["aprovadas"] else None,
        "maduros_champion": int(a["maduros"]),
        "maduros_challenger": int(b["maduros"]),
        "over30_champion_pct": pct(a["maus"], a["maduros"]),
        "over30_challenger_pct": pct(b["maus"], b["maduros"]),
        "p_valor_over30": teste_proporcoes(a["maus"], a["maduros"], b["maus"], b["maduros"]),
    }
    # a diferença de atraso entre os grupos é estatisticamente significativa?
    p = linha["p_valor_over30"]
    linha["diferenca_significativa"] = "-" if p is None else ("Sim" if p < 1 - CONFIANCA else "Não")

    # regra de recomendação: a ordem dos testes importa
    o_champ, o_chall = linha["over30_champion_pct"], linha["over30_challenger_pct"]
    if a["aprovadas"] == 0 and b["aprovadas"] == 0:
        rec, motivo = "SEM APROVAÇÃO", "Nenhuma das duas políticas aprova esta faixa"
    elif b["maduros"] < MIN_CONTRATOS:
        rec, motivo = "AGUARDAR", f"Menos de {MIN_CONTRATOS} contratos maduros no challenger"
    elif o_chall > TETO_OVER30:
        rec, motivo = "MANTER CHAMPION", f"Over 30 de {o_chall:.2f}% acima do teto de {TETO_OVER30:.1f}%".replace(".", ",")
    elif o_champ is not None and o_chall - o_champ > TOLERANCIA_PIORA:
        rec, motivo = "MANTER CHAMPION", f"Piora de {o_chall - o_champ:.2f} p.p., acima da tolerância".replace(".", ",", 1)
    else:
        ganho = linha["aprovacao_challenger_pct"] - linha["aprovacao_champion_pct"]
        rec, motivo = "ADOTAR CHALLENGER", f"Aprovação {ganho:+.1f} p.p. com Over 30 dentro da tolerância".replace(".", ",", 1)
    linha["recomendacao"], linha["motivo"] = rec, motivo
    linhas.append(linha)

resultado_faixa = pd.DataFrame(linhas)
resultado_faixa.to_sql("resultado_faixa", conn, if_exists="replace", index=False)
print("\n--- resultado por faixa ---")
print(resultado_faixa[["faixa_score", "aprovacao_champion_pct", "aprovacao_challenger_pct",
                       "over30_champion_pct", "over30_challenger_pct",
                       "p_valor_over30", "recomendacao"]].to_string(index=False))

# RESULTADO GERAL DE CADA GRUPO (com o teste estatístico da aprovação e do atraso)
geral = faixa.groupby("grupo_teste")[["propostas", "aprovadas", "valor_aprovado", "maduros", "maus"]].sum()
c, d = geral.loc["CHAMPION"], geral.loc["CHALLENGER"]
resultado_grupo = pd.DataFrame({
    "grupo_teste": ["CHAMPION", "CHALLENGER"],
    "propostas": [int(c["propostas"]), int(d["propostas"])],
    "aprovacao_pct": [pct(c["aprovadas"], c["propostas"]), pct(d["aprovadas"], d["propostas"])],
    "ticket_medio": [round(c["valor_aprovado"] / c["aprovadas"]), round(d["valor_aprovado"] / d["aprovadas"])],
    "contratos_maduros": [int(c["maduros"]), int(d["maduros"])],
    "over30_mob3_pct": [pct(c["maus"], c["maduros"]), pct(d["maus"], d["maduros"])],
})
resultado_grupo["p_valor_aprovacao"] = teste_proporcoes(c["aprovadas"], c["propostas"], d["aprovadas"], d["propostas"])
resultado_grupo["p_valor_over30"] = teste_proporcoes(c["maus"], c["maduros"], d["maus"], d["maduros"])
resultado_grupo.to_sql("resultado_grupo", conn, if_exists="replace", index=False)
print("\n--- resultado geral ---")
print(resultado_grupo.to_string(index=False))

# PARTE E - CENÁRIOS DE POLÍTICA
# Pergunta: se eu aplicar a política X em TODAS as propostas, como fica?
# Uso o mix de faixas de todas as propostas do teste e, em cada faixa,
# a aprovação, o ticket e o atraso medidos no grupo que usa aquela regra.
mix = faixa.groupby("faixa_score")["propostas"].sum() / faixa["propostas"].sum()
# média de propostas por mês: uso todas as propostas recebidas (não só a base válida)
total_recebidas = conn.execute("SELECT COUNT(*) FROM tratada_propostas").fetchone()[0]
propostas_mes = total_recebidas / resultado_mensal["safra"].nunique()

escolha_recomendada = {r["faixa_score"]: ("CHALLENGER" if r["recomendacao"] == "ADOTAR CHALLENGER"
                                          else "CHAMPION") for r in linhas}
cenarios = {
    "Champion em todas as faixas": {f: "CHAMPION" for f in mix.index},
    "Challenger em todas as faixas": {f: "CHALLENGER" for f in mix.index},
    "Recomendado (por faixa)": escolha_recomendada,
}

base = faixa.set_index(["grupo_teste", "faixa_score"])
resumo_cenarios = []
for nome, escolha in cenarios.items():
    aprov, valor, maus_pond, maduros_pond = 0, 0, 0, 0
    for f, peso in mix.items():
        r = base.loc[(escolha[f], f)]
        taxa_f = r["aprovadas"] / r["propostas"]
        aprov += peso * taxa_f                                   # aprovação ponderada pelo mix
        if r["aprovadas"] > 0:
            valor += peso * r["valor_aprovado"] / r["propostas"]  # valor aprovado por proposta
        if r["maduros"] > 0:
            maus_pond += peso * taxa_f * r["maus"] / r["maduros"]  # maus por proposta
            maduros_pond += peso * taxa_f
    resumo_cenarios.append({
        "cenario": nome,
        "faixas_challenger": ", ".join(str(f) for f in mix.index if escolha[f] == "CHALLENGER") or "-",
        "aprovacao_pct": round(100 * aprov, 2),
        "volume_mes_mi": round(valor * propostas_mes / 1e6, 2),
        "over30_mob3_pct": round(100 * maus_pond / maduros_pond, 2),
    })

cenarios_df = pd.DataFrame(resumo_cenarios)
cenarios_df.to_sql("cenarios", conn, if_exists="replace", index=False)
print("\n--- cenários ---")
print(cenarios_df.to_string(index=False))

conn.close()

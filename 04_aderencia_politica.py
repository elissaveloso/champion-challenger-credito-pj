# AUDITORIA DE ADERÊNCIA À POLÍTICA
# Rotina: depois do tratamento (03), este script confere se a esteira decidiu
# do jeito que a política manda, proposta por proposta:
    # A. carrega o arquivo de políticas (champion e challenger) no banco;
    # B. recalcula a decisão e o limite que a política mandaria dar;
    # C. compara com o que a esteira fez e marca os desvios.
# Por que isso vem antes do resultado: se a esteira aplicou a regra errada,
# o teste não está medindo a política que eu quero avaliar.

from pathlib import Path
import sqlite3
import pandas as pd

PASTA = Path(__file__).parent
BANCO = PASTA / "dados" / "champion_challenger.db"
ARQ_POLITICAS = PASTA / "politicas" / "politicas_credito.csv"
conn = sqlite3.connect(BANCO)

# PARTE A - POLÍTICAS NO BANCO
# o arquivo é a "fonte oficial" das regras: mudou o arquivo, muda a auditoria
politicas = pd.read_csv(ARQ_POLITICAS)
politicas.to_sql("politicas", conn, if_exists="replace", index=False)
print("regras de política carregadas:", len(politicas))

# PARTE B e C - DECISÃO ESPERADA x DECISÃO DA ESTEIRA
# Propostas sem grupo ficam de fora: não dá para saber qual política valia.
TOLERANCIA_VALOR = 100   # R$ de folga por causa do arredondamento do limite

conn.execute("DROP TABLE IF EXISTS propostas_auditadas")
conn.execute(f"""
CREATE TABLE propostas_auditadas AS
WITH esperado AS (
    SELECT
        p.id_proposta,
        p.safra,
        p.data_proposta,
        p.grupo_teste,
        p.faixa_score,
        p.renda_presumida,
        p.decisao,
        p.valor_aprovado,
        -- o que a política manda fazer
        CASE
            WHEN r.aprova = 'N'                     THEN 'REPROVADA'
            WHEN p.renda_presumida < r.renda_minima THEN 'REPROVADA'
            ELSE 'APROVADA'
        END                                                        AS decisao_esperada,
        -- limite da política: o menor entre o múltiplo da renda e o teto da faixa
        MIN(r.multiplo_renda * p.renda_presumida, r.valor_maximo)  AS limite_politica
    FROM tratada_propostas p
    JOIN politicas r
      ON r.politica = p.grupo_teste
     AND r.faixa_score = p.faixa_score
    WHERE p.flag_sem_grupo = 0
)
SELECT
    *,
    CASE
        WHEN decisao = 'APROVADA'  AND decisao_esperada = 'REPROVADA' THEN 'Aprovada fora da política'
        WHEN decisao = 'REPROVADA' AND decisao_esperada = 'APROVADA'  THEN 'Reprovada dentro da política'
        WHEN decisao = 'APROVADA'  AND valor_aprovado > limite_politica + {TOLERANCIA_VALOR}
                                                                      THEN 'Valor acima do limite'
    END                                                            AS tipo_desvio,
    CASE
        WHEN decisao <> decisao_esperada THEN 1
        WHEN decisao = 'APROVADA' AND valor_aprovado > limite_politica + {TOLERANCIA_VALOR} THEN 1
        ELSE 0
    END                                                            AS flag_fora_politica
FROM esperado
""")
conn.execute("CREATE INDEX IF NOT EXISTS ix_aud_id ON propostas_auditadas (id_proposta)")
conn.commit()

# aderência geral de cada grupo (quanto mais perto de 100%, melhor)
print("\n--- aderência por grupo ---")
print(pd.read_sql("""
    SELECT grupo_teste,
           COUNT(*)                                            AS propostas,
           SUM(flag_fora_politica)                             AS desvios,
           ROUND(100.0 * (1 - AVG(flag_fora_politica)), 2)     AS aderencia_pct
    FROM propostas_auditadas
    GROUP BY grupo_teste
""", conn).to_string(index=False))

# RESUMO DOS DESVIOS - quando, onde e quanto
# a primeira e a última data mostram o período em que a regra ficou errada
conn.execute("DROP TABLE IF EXISTS aderencia_resumo")
conn.execute("""
CREATE TABLE aderencia_resumo AS
SELECT
    grupo_teste,
    tipo_desvio,
    faixa_score,
    COUNT(*)                                AS propostas,
    ROUND(SUM(valor_aprovado) / 1e6, 2)     AS valor_aprovado_mi,
    MIN(data_proposta)                      AS primeira_data,
    MAX(data_proposta)                      AS ultima_data
FROM propostas_auditadas
WHERE flag_fora_politica = 1
GROUP BY grupo_teste, tipo_desvio, faixa_score
ORDER BY grupo_teste, faixa_score
""")
conn.commit()

print("\n--- desvios encontrados ---")
desvios = pd.read_sql("SELECT * FROM aderencia_resumo", conn)
if desvios.empty:
    print("nenhum desvio: a esteira seguiu a política em todas as propostas.")
else:
    print(desvios.to_string(index=False))

conn.close()

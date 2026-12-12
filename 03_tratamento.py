# TRATAMENTO E QUALIDADE (camada tratada)
# Rotina: depois da carga (02), este script:
    # 1. cria a tratada_propostas: limpa, corrige o que dá e marca (flag) o resto
    # 2. cria a tratada_desempenho: posição mensal com o mês de vida (MOB) de cada contrato
    # 3. registra os problemas encontrados na qualidade_ocorrencias
# Regra de ouro: nada é apagado. A bruta fica como chegou; a tratada marca os problemas.

from pathlib import Path
import sqlite3

BANCO = Path(__file__).parent / "dados" / "champion_challenger.db"
conn = sqlite3.connect(BANCO)          # conecta (cria o arquivo se não existir)

# TRATADA_PROPOSTAS - as propostas limpas
# Regras de tratamento (sem mexer na base bruta)
#   1. duplicadas       -> fica uma linha por proposta
#   2. faixa divergente -> faixa recalculada pelo score (mesmos cortes da política)
#   3. sem grupo        -> marcada com flag e fora da comparação do teste
#   4. data inválida    -> decisão antes da proposta: marcada e fora do prazo de decisão
conn.execute("DROP TABLE IF EXISTS tratada_propostas")

conn.execute("""
CREATE TABLE tratada_propostas AS
WITH sem_duplicadas AS (
    -- DISTINCT elimina as linhas repetidas idênticas
    SELECT DISTINCT * FROM bruta_propostas
),
com_faixa AS (
    SELECT
        *,
        -- faixa pelo score: 1 = melhor, 5 = pior
        CASE
            WHEN score_bureau >= 800 THEN 1
            WHEN score_bureau >= 650 THEN 2
            WHEN score_bureau >= 500 THEN 3
            WHEN score_bureau >= 350 THEN 4
            ELSE 5
        END AS faixa_calculada
    FROM sem_duplicadas
)
SELECT
    ref_carga,
    id_proposta,
    id_empresa,
    data_proposta,
    SUBSTR(data_proposta, 1, 7)                     AS safra,     -- mês da proposta (aaaa-mm)
    score_bureau,
    faixa_score                                     AS faixa_original,   -- guarda como veio
    faixa_calculada                                 AS faixa_score,
    renda_presumida,
    valor_solicitado,
    grupo_teste,
    decisao,
    motivo_reprovacao,
    valor_aprovado,
    prazo_meses,
    data_decisao,
    -- dias entre a proposta e a decisão (vazio quando a data é inválida)
    CASE WHEN data_decisao >= data_proposta
         THEN CAST(JULIANDAY(data_decisao) - JULIANDAY(data_proposta) AS INTEGER)
    END                                             AS dias_decisao,
    CASE WHEN faixa_score <> faixa_calculada THEN 1 ELSE 0 END AS flag_faixa_corrigida,
    CASE WHEN grupo_teste IS NULL            THEN 1 ELSE 0 END AS flag_sem_grupo,
    CASE WHEN data_decisao < data_proposta   THEN 1 ELSE 0 END AS flag_data_invalida
FROM com_faixa
""")
conn.execute("CREATE INDEX IF NOT EXISTS ix_prop_id ON tratada_propostas (id_proposta)")
conn.commit()      # confirma a gravação no arquivo do banco

# conferência da tratada_propostas
print("--- tratada_propostas ---")
print("linhas na bruta:  ", conn.execute("SELECT COUNT(*) FROM bruta_propostas").fetchone()[0])
print("linhas na tratada:", conn.execute("SELECT COUNT(*) FROM tratada_propostas").fetchone()[0])
print("ainda duplicadas: ", conn.execute("""
    SELECT COUNT(*) FROM (SELECT 1 FROM tratada_propostas
                          GROUP BY id_proposta HAVING COUNT(*) > 1)""").fetchone()[0])
print("flags (faixa, sem grupo, data):", conn.execute("""
    SELECT SUM(flag_faixa_corrigida), SUM(flag_sem_grupo), SUM(flag_data_invalida)
    FROM tratada_propostas""").fetchone())

# TRATADA_DESEMPENHO - a posição mensal com o mês de vida do contrato
# MOB (month on book) = quantos meses se passaram entre a safra e a data-base.
# Posição de proposta que não foi aprovada não deveria existir: marcada e fora dos indicadores.
conn.execute("DROP TABLE IF EXISTS tratada_desempenho")

conn.execute("""
CREATE TABLE tratada_desempenho AS
SELECT
    d.ref_carga,
    d.data_base,
    d.id_proposta,
    d.saldo_devedor,
    d.dias_atraso,
    p.safra,
    p.grupo_teste,
    p.faixa_score,
    -- MOB: (ano e mês da data-base) menos (ano e mês da safra), em meses
    (CAST(SUBSTR(d.data_base, 1, 4) AS INTEGER) * 12 + CAST(SUBSTR(d.data_base, 6, 2) AS INTEGER))
  - (CAST(SUBSTR(p.safra, 1, 4) AS INTEGER) * 12 + CAST(SUBSTR(p.safra, 6, 2) AS INTEGER)) AS mob,
    CASE WHEN p.decisao = 'APROVADA' THEN 0 ELSE 1 END AS flag_sem_aprovacao
FROM bruta_desempenho d
LEFT JOIN tratada_propostas p ON p.id_proposta = d.id_proposta
""")
conn.execute("CREATE INDEX IF NOT EXISTS ix_des_id ON tratada_desempenho (id_proposta)")
conn.execute("CREATE INDEX IF NOT EXISTS ix_des_mob ON tratada_desempenho (mob)")
conn.commit()

print("\n--- tratada_desempenho ---")
print("linhas na bruta:  ", conn.execute("SELECT COUNT(*) FROM bruta_desempenho").fetchone()[0])
print("linhas na tratada:", conn.execute("SELECT COUNT(*) FROM tratada_desempenho").fetchone()[0])
print("flag sem aprovação:", conn.execute(
    "SELECT SUM(flag_sem_aprovacao) FROM tratada_desempenho").fetchone()[0])

# QUALIDADE_OCORRENCIAS - o registro do que foi encontrado e tratado
# Cada item: (problema, tratamento, consulta que devolve mês e nº de linhas)
checagens = [
    ("Propostas duplicadas", "Mantida uma linha por proposta",
     """SELECT ref_carga, COUNT(*) - COUNT(DISTINCT id_proposta)
        FROM bruta_propostas GROUP BY ref_carga
        HAVING COUNT(*) > COUNT(DISTINCT id_proposta)"""),
    ("Faixa de score diferente do score", "Faixa recalculada pelo score",
     """SELECT ref_carga, COUNT(*) FROM tratada_propostas
        WHERE flag_faixa_corrigida = 1 GROUP BY ref_carga"""),
    ("Proposta sem grupo do teste", "Marcada com flag e fora da comparação",
     """SELECT ref_carga, COUNT(*) FROM tratada_propostas
        WHERE flag_sem_grupo = 1 GROUP BY ref_carga"""),
    ("Decisão com data anterior à proposta", "Marcada com flag e fora do prazo de decisão",
     """SELECT ref_carga, COUNT(*) FROM tratada_propostas
        WHERE flag_data_invalida = 1 GROUP BY ref_carga"""),
    ("Posição de proposta não aprovada", "Marcada com flag e fora dos indicadores",
     """SELECT ref_carga, COUNT(*) FROM tratada_desempenho
        WHERE flag_sem_aprovacao = 1 GROUP BY ref_carga"""),
]

conn.execute("DROP TABLE IF EXISTS qualidade_ocorrencias")
conn.execute("""CREATE TABLE qualidade_ocorrencias (
                    problema TEXT, ref_carga TEXT, linhas INTEGER, tratamento TEXT)""")

for problema, tratamento, consulta in checagens:
    for ref_carga, linhas in conn.execute(consulta).fetchall():
        conn.execute("INSERT INTO qualidade_ocorrencias VALUES (?, ?, ?, ?)",
                     (problema, ref_carga, linhas, tratamento))
conn.commit()

print("\n--- qualidade_ocorrencias ---")
for linha in conn.execute("SELECT problema, ref_carga, linhas FROM qualidade_ocorrencias"):
    print(linha)

conn.close()

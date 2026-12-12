# BASE BRUTA
# Rotina: todo mês a esteira entrega arquivos novos em dados/entrada/aaaa-mm.
# etapas:
    # 1. criar o banco champion_challenger.db
    # 2. carregar o cadastro das empresas
    # 3. carregar cada mês que ainda não foi carregado
    # 4. registrar tudo na tabela de controle
# camada bruta: os arquivos entram como chegaram, sem nenhuma alteração

from pathlib import Path
from datetime import datetime
import sqlite3
import pandas as pd

# configuração

PASTA = Path(__file__).parent
PASTA_ENTRADA = PASTA / "dados" / "entrada"
BANCO = PASTA / "dados" / "champion_challenger.db"

conn = sqlite3.connect(BANCO)          # conecta (cria o arquivo se não existir)

# Tabela de conferência / controle
# Cada linha registra: qual mês, qual arquivo, em qual tabela entrou,
# quantas linhas e quando a carga foi feita.

conn.execute("""
    CREATE TABLE IF NOT EXISTS controle_cargas (
        referencia  TEXT,
        arquivo     TEXT,
        tabela      TEXT,
        linhas      INTEGER,
        data_carga  TEXT
    )
""")


def registrar(referencia, arquivo, tabela, linhas):
    """Grava uma linha no log de cargas."""
    agora = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    conn.execute("INSERT INTO controle_cargas VALUES (?, ?, ?, ?, ?)",
                 (referencia, arquivo, tabela, linhas, agora))


def ja_carregado(referencia):
    """Responde True se aquele mês já está no log."""
    cursor = conn.execute(
        "SELECT COUNT(*) FROM controle_cargas WHERE referencia = ?", (referencia,))
    return cursor.fetchone()[0] > 0

# Cadastro de empresas
if not ja_carregado("cadastro"):
    empresas = pd.read_csv(PASTA_ENTRADA / "empresas_cadastro.csv")
    empresas.to_sql("bruta_empresas", conn, if_exists="replace", index=False)
    registrar("cadastro", "empresas_cadastro.csv", "bruta_empresas", len(empresas))
    conn.commit()
    print(f"Cadastro carregado: {len(empresas):,} empresas")
else:
    print("Cadastro: já carregado antes, pulando.")

# carga de cada mês
# lista as pastas de mês (2026-01, 2026-02, ...) em ordem

pastas_mes = sorted(p for p in PASTA_ENTRADA.iterdir() if p.is_dir())
meses_novos = 0                                       # quantos meses entraram nesta rodada

for pasta in pastas_mes:
    ref = pasta.name.replace("-", "")                 # "2026-01" -> "202601"
    arq_propostas = pasta / f"propostas_{ref}.csv"
    arq_desempenho = pasta / f"desempenho_{ref}.csv"

    # mês já carregado? pula (evita duplicar os dados)
    if ja_carregado(ref):
        print(f"{ref}: já carregado antes, pulando.")
        continue

    # algum arquivo faltando? avisa e NÃO carrega o mês pela metade
    faltando = [a.name for a in (arq_propostas, arq_desempenho) if not a.exists()]
    if faltando:
        print(f"{ref}: ATENÇÃO! Arquivo(s) faltando: {faltando}. Mês não carregado.")
        continue

    # ler os arquivos e marcar de qual mês vieram
    propostas = pd.read_csv(arq_propostas)
    desempenho = pd.read_csv(arq_desempenho)
    propostas["ref_carga"] = ref
    desempenho["ref_carga"] = ref

    # gravar no banco (append = acrescentar ao que já existe)
    propostas.to_sql("bruta_propostas", conn, if_exists="append", index=False)
    desempenho.to_sql("bruta_desempenho", conn, if_exists="append", index=False)

    # registrar no log e confirmar a gravação
    registrar(ref, arq_propostas.name, "bruta_propostas", len(propostas))
    registrar(ref, arq_desempenho.name, "bruta_desempenho", len(desempenho))
    conn.commit()
    meses_novos += 1
    print(f"{ref}: carregado ({len(propostas):,} propostas | {len(desempenho):,} posições)")

# resumo final
resumo = pd.read_sql("""
    SELECT tabela, COUNT(DISTINCT referencia) AS meses, SUM(linhas) AS linhas
    FROM controle_cargas
    GROUP BY tabela
""", conn)
print(f"\nMeses novos nesta rodada: {meses_novos}")
print("Resumo do banco:")
print(resumo.to_string(index=False))

conn.close()

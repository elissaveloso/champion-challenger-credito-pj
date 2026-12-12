# Criando bases - Objetivo estudo de política de crédito PJ (champion x challenger)
# ETAPA 1A - GERAR O CADASTRO DE EMPRESAS (PROPONENTES PJ)
# São as empresas que vão pedir crédito ao longo do teste.
# ATENÇÃO: dados 100% SIMULADOS. Nenhuma empresa é real.

from pathlib import Path    # montar caminhos de pastas e arquivos
import numpy as np          # gerar números aleatórios
import pandas as pd         # montar e salvar tabelas

# 1. configurações
PASTA = Path(__file__).parent                    # pasta do projeto
PASTA_ENTRADA = PASTA / "dados" / "entrada"      # onde os arquivos chegam
PASTA_ENTRADA.mkdir(parents=True, exist_ok=True) # cria as pastas que faltarem

rng = np.random.default_rng(42)  # sorteador com semente 42: os dados saem iguais em todas as execuções

N_EMPRESAS = 25000  # quantidade de empresas que vou simular

# 2. Tabela de empresas (proponentes)
setores = ["Comércio", "Serviços", "Indústria", "Construção", "Agronegócio", "Transporte", "Tecnologia"]
peso_setores = [0.30, 0.25, 0.15, 0.10, 0.08, 0.07, 0.05]  # soma = 1

ufs = ["SP", "MG", "RJ", "PR", "RS", "SC", "BA", "PE", "GO", "CE"]
peso_ufs = [0.32, 0.12, 0.10, 0.09, 0.08, 0.07, 0.07, 0.06, 0.05, 0.04]

empresas = pd.DataFrame({
    # ID SEQUENCIAL: EMP00001, EMP00002, ...
    "id_empresa": [f"EMP{i:05d}" for i in range(1, N_EMPRESAS + 1)],
    "setor": rng.choice(setores, size=N_EMPRESAS, p=peso_setores),
    "uf": rng.choice(ufs, size=N_EMPRESAS, p=peso_ufs),
    # anos de atividade: muitas empresas novas e poucas antigas
    "anos_atividade": np.clip(rng.exponential(7, N_EMPRESAS), 0.5, 40).round(1),
    # renda presumida MENSAL em R$ (faturamento mensal estimado pelo bureau)
    # distribuição assimétrica: muitas empresas pequenas e poucas grandes
    "renda_presumida": np.round(rng.lognormal(10.45, 0.85, N_EMPRESAS), -2),
})

# porte da empresa pela renda presumida anual (classificação simplificada para estudo)
empresas["porte"] = pd.cut(
    empresas["renda_presumida"] * 12,
    bins=[0, 360_000, 4_800_000, 50_000_000, np.inf],
    labels=["Micro", "Pequena", "Média", "Grande"],
).astype(str)

# score de bureau de 0 a 1000: maior = melhor pagador
# empresas mais antigas e com renda maior tendem a ter score maior
base_score = (
    470
    + 9 * np.minimum(empresas["anos_atividade"], 20)
    + 45 * (np.log10(empresas["renda_presumida"]) - 4)
    + rng.normal(0, 125, N_EMPRESAS)
)
empresas["score_bureau"] = np.clip(base_score, 0, 1000).round(0).astype(int)

# 3. Salvar cadastro
arquivo = PASTA_ENTRADA / "empresas_cadastro.csv"
empresas.to_csv(arquivo, index=False, encoding="utf-8-sig")

print(empresas.head(3))
print(empresas["porte"].value_counts())
print("score médio:", round(empresas["score_bureau"].mean()))
print("cadastro salvo em:", arquivo)

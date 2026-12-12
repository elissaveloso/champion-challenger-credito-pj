# =====================================================================
# ETAPA 1B - SIMULAR A "ESTEIRA DE CRÉDITO" (SISTEMA DE ORIGEM)
# ---------------------------------------------------------------------
# No trabalho, a esteira recebe as propostas, sorteia o grupo do teste
# (CHAMPION = política atual / CHALLENGER = política nova), aplica a
# política do grupo e decide. Todo mês ela entrega dois arquivos:
#   - propostas_aaaamm.csv  : propostas do mês, com decisão e datas
#   - desempenho_aaaamm.csv : fotografia de fim de mês dos contratos
#                             aprovados (saldo e dias de atraso)
# Aqui, este script faz o papel da esteira.
#
# Período do teste: propostas de jan/2026 a nov/2026 (11 safras).
#
# Como usar:
#   python 01b_simular_esteira.py            -> entrega todos os meses
#   python 01b_simular_esteira.py 2026-10    -> entrega só até out/2026
# O segundo jeito serve para testar a rotina com um mês novo de verdade:
# entrego até outubro, rodo a rotina, depois entrego novembro e rodo de novo.
#
# ATENÇÃO: dados 100% SIMULADOS. Nenhuma empresa ou proposta é real.
# Pré-requisito: rodar antes o 01_base_empresas.py.
# =====================================================================

from pathlib import Path
import sys
import numpy as np
import pandas as pd

# ---------------------------------------------------------------------
# 1. CONFIGURAÇÕES
# ---------------------------------------------------------------------
PASTA = Path(__file__).parent
PASTA_ENTRADA = PASTA / "dados" / "entrada"
ARQ_POLITICAS = PASTA / "politicas" / "politicas_credito.csv"

rng = np.random.default_rng(2026)          # semente fixa: resultado reprodutível

PROPOSTAS_POR_MES = 6000                   # média de propostas novas por mês
PERC_CHALLENGER = 0.20                     # 20% das propostas vão para a política nova
INICIO = pd.Period("2026-01", freq="M")    # 1º mês do teste
FIM = pd.Period("2026-11", freq="M")       # último mês simulado

# último mês que a esteira "entrega" (argumento opcional na linha de comando)
if len(sys.argv) > 1:
    ULTIMO_ENTREGUE = pd.Period(sys.argv[1], freq="M")
else:
    ULTIMO_ENTREGUE = FIM

meses = pd.period_range(INICIO, FIM, freq="M")   # lista de todos os meses
N_MESES = len(meses)                             # 11 meses

# ---------------------------------------------------------------------
# 2. LER O CADASTRO (etapa 1A) E AS POLÍTICAS DE CRÉDITO
# ---------------------------------------------------------------------
empresas = pd.read_csv(PASTA_ENTRADA / "empresas_cadastro.csv")
politicas = pd.read_csv(ARQ_POLITICAS)
N_EMP = len(empresas)

# ---------------------------------------------------------------------
# 3. CRIAR TODAS AS PROPOSTAS (jan/2026 a nov/2026)
# ---------------------------------------------------------------------
# quantidade de propostas de cada mês (varia um pouco em volta da média)
qtd_mes = rng.integers(PROPOSTAS_POR_MES - 400, PROPOSTAS_POR_MES + 400, N_MESES)
mes_prop = np.repeat(np.arange(N_MESES), qtd_mes)   # mês da proposta (0..10)
N = len(mes_prop)

idx_emp = rng.choice(N_EMP, size=N)                  # empresa que pediu
emp = empresas.iloc[idx_emp].reset_index(drop=True)

# dia da proposta dentro do mês (1 a 24, para a decisão não virar o mês)
datas_prop = (meses[mes_prop].to_timestamp()
              + pd.to_timedelta(rng.integers(0, 24, N), unit="D"))

# score consultado no dia da proposta (o bureau oscila um pouco)
score = np.clip(emp["score_bureau"].values + rng.normal(0, 25, N), 0, 1000).round(0).astype(int)

# 5 faixas de score: 1 = melhor, 5 = pior (mesmos cortes do arquivo de políticas)
faixa = pd.cut(score, bins=[-1, 349, 499, 649, 799, 1000],
               labels=[5, 4, 3, 2, 1]).astype(int)

renda = emp["renda_presumida"].values

# valor pedido: de 0,5 a 4 vezes a renda presumida mensal, mínimo R$ 5 mil
valor_solicitado = np.maximum(renda * rng.uniform(0.5, 4.0, N), 5000).round(-3)

# sorteio do grupo do teste: é o sorteio que torna a comparação justa
grupo = np.where(rng.random(N) < PERC_CHALLENGER, "CHALLENGER", "CHAMPION")

propostas = pd.DataFrame({
    "id_proposta": [f"PRP{i:07d}" for i in range(1, N + 1)],
    "id_empresa": emp["id_empresa"].values,
    "data_proposta": datas_prop,
    "score_bureau": score,
    "faixa_score": faixa,
    "renda_presumida": renda,
    "valor_solicitado": valor_solicitado,
    "grupo_teste": grupo,
})

# ---------------------------------------------------------------------
# 4. APLICAR A POLÍTICA DE CADA GRUPO (o que a esteira faz)
# ---------------------------------------------------------------------
# junta cada proposta com a regra da sua política e da sua faixa
regra = propostas.merge(
    politicas, left_on=["grupo_teste", "faixa_score"],
    right_on=["politica", "faixa_score"], how="left")

fora_faixa = regra["aprova"] == "N"
renda_baixa = regra["renda_presumida"] < regra["renda_minima"]

# ERRO DE PARAMETRIZAÇÃO (embutido para a auditoria DESCOBRIR):
# de 11/05 a 24/05/2026 a trava de renda mínima do CHALLENGER ficou desligada
erro_param = ((regra["grupo_teste"] == "CHALLENGER")
              & (regra["data_proposta"] >= "2026-05-11")
              & (regra["data_proposta"] <= "2026-05-24"))
renda_baixa = renda_baixa & ~erro_param

aprovada = ~fora_faixa & ~renda_baixa

propostas["decisao"] = np.where(aprovada, "APROVADA", "REPROVADA")
propostas["motivo_reprovacao"] = np.select(
    [fora_faixa, renda_baixa],
    ["Faixa de score fora da política", "Renda presumida abaixo do mínimo"],
    default="")

# limite: o menor entre o pedido, o múltiplo da renda e o teto da faixa
limite = np.minimum(regra["multiplo_renda"] * regra["renda_presumida"], regra["valor_maximo"])
propostas["valor_aprovado"] = np.where(
    aprovada, np.minimum(regra["valor_solicitado"], limite).round(-2), 0)

# prazo do capital de giro: 12, 18 ou 24 meses (só para aprovadas)
propostas["prazo_meses"] = np.where(aprovada, rng.choice([12, 18, 24], size=N), 0)

# data da decisão: quase tudo no mesmo dia ou no dia seguinte;
# faixa 4 do CHALLENGER passa pela mesa de crédito (1 a 4 dias)
dias_decisao = rng.integers(0, 2, N)
mesa = (propostas["grupo_teste"] == "CHALLENGER") & (propostas["faixa_score"] == 4)
dias_decisao[mesa] = rng.integers(1, 5, mesa.sum())
propostas["data_decisao"] = propostas["data_proposta"] + pd.to_timedelta(dias_decisao, unit="D")

print("propostas criadas:", f"{N:,}".replace(",", "."))
print(propostas.groupby("grupo_teste")["decisao"].value_counts(normalize=True).round(3))

# ---------------------------------------------------------------------
# 5. DESEMPENHO DOS APROVADOS (chance de atrasar a cada mês)
# ---------------------------------------------------------------------
# Regras de negócio embutidas na simulação (é o que a análise deve DESCOBRIR):
risco_faixa = {1: -1.6, 2: -0.8, 3: 0.0, 4: 1.1, 5: 1.8}
risco_setor = {"Comércio": 0.2, "Serviços": 0.1, "Indústria": -0.1,
               "Construção": 0.5, "Agronegócio": -0.4, "Transporte": 0.3,
               "Tecnologia": 0.0}

aprov = propostas[propostas["decisao"] == "APROVADA"].reset_index(drop=True)
emp_aprov = empresas.set_index("id_empresa").loc[aprov["id_empresa"]].reset_index()
NA = len(aprov)

# alavancagem: quanto o crédito aprovado representa da renda mensal
alavancagem = aprov["valor_aprovado"] / aprov["renda_presumida"]

logit = (-3.45
         + aprov["faixa_score"].map(risco_faixa).values
         + emp_aprov["setor"].map(risco_setor).values
         + 0.35 * alavancagem.values                        # crédito alto para a renda = mais risco
         - 0.60 * (np.log10(aprov["renda_presumida"].values) - 4.5)
         - 0.03 * np.minimum(emp_aprov["anos_atividade"].values, 15))
chance_atraso = 1 / (1 + np.exp(-logit))   # prob. mensal de sair de "em dia"

# mês de vida (MOB) em que o contrato atrasa pela 1ª vez: 1, 2, 3, ...
mob_atraso = rng.geometric(chance_atraso)
# parte dos que atrasam regulariza no mês seguinte e volta a ficar em dia
curou = rng.random(NA) < 0.40
dia_atraso = rng.integers(1, 31, NA)       # dias de atraso no 1º mês (1 a 30)

mes_lib = pd.PeriodIndex(aprov["data_decisao"], freq="M")
idx_lib = np.array([meses.get_loc(m) for m in mes_lib])   # mês de liberação (0..10)
valor = aprov["valor_aprovado"].values
prazo = aprov["prazo_meses"].values

# ---------------------------------------------------------------------
# 6. FOTOGRAFIA DE FIM DE MÊS (um arquivo de desempenho por mês)
# ---------------------------------------------------------------------
fotos = {}
for i, mes in enumerate(meses):
    vivos = idx_lib <= i                          # contratos já liberados
    mob = i - idx_lib[vivos]                      # meses de vida na data-base
    t = mob_atraso[vivos]
    em_atraso = (mob >= t) & ~(curou[vivos] & (mob > t))
    dias = np.where(em_atraso, 30 * (mob - t) + dia_atraso[vivos], 0)

    # saldo: amortiza todo mês; quem atrasou para de amortizar
    meses_pagos = np.where(em_atraso, t - 1, mob)
    saldo = valor[vivos] * np.maximum(0, 1 - meses_pagos / prazo[vivos])

    foto = pd.DataFrame({
        "data_base": mes.to_timestamp(how="end").strftime("%Y-%m-%d"),
        "id_proposta": aprov["id_proposta"].values[vivos],
        "saldo_devedor": saldo.round(2),
        "dias_atraso": dias.astype(int),
    })
    fotos[str(mes)] = foto[foto["saldo_devedor"] > 0]   # liquidados saem da foto

# ---------------------------------------------------------------------
# 7. PROBLEMAS DE QUALIDADE (embutidos para o tratamento DESCOBRIR)
# ---------------------------------------------------------------------
propostas["mes"] = propostas["data_proposta"].dt.to_period("M").astype(str)
propostas["data_proposta"] = propostas["data_proposta"].dt.strftime("%Y-%m-%d")
propostas["data_decisao"] = propostas["data_decisao"].dt.strftime("%Y-%m-%d")

# 7.1 mar/2026: 120 propostas enviadas duas vezes no arquivo
mar = propostas[propostas["mes"] == "2026-03"].sample(120, random_state=1)
propostas = pd.concat([propostas, mar], ignore_index=True)

# 7.2 jul/2026: 45 propostas com a faixa errada no arquivo (a decisão foi certa)
jul = propostas[(propostas["mes"] == "2026-07") & (propostas["faixa_score"] <= 4)].sample(45, random_state=2).index
propostas.loc[jul, "faixa_score"] = propostas.loc[jul, "faixa_score"] + 1

# 7.3 set/2026: 30 propostas sem o grupo do teste
setb = propostas[propostas["mes"] == "2026-09"].sample(30, random_state=3).index
propostas.loc[setb, "grupo_teste"] = None

# 7.4 out/2026: 20 propostas com data de decisão ANTES da data da proposta
out = propostas[propostas["mes"] == "2026-10"].sample(20, random_state=4).index
propostas.loc[out, "data_decisao"] = (pd.to_datetime(propostas.loc[out, "data_proposta"])
                                      - pd.Timedelta(days=3)).dt.strftime("%Y-%m-%d")

# 7.5 ago/2026: 15 posições de propostas que foram REPROVADAS (não deveriam existir)
reprov = propostas[(propostas["decisao"] == "REPROVADA")
                   & (propostas["mes"] <= "2026-07")].sample(15, random_state=5)
extra = pd.DataFrame({"data_base": "2026-08-31", "id_proposta": reprov["id_proposta"].values,
                      "saldo_devedor": reprov["valor_solicitado"].values, "dias_atraso": 0})
fotos["2026-08"] = pd.concat([fotos["2026-08"], extra], ignore_index=True)

# ---------------------------------------------------------------------
# 8. ENTREGAR OS ARQUIVOS (uma pasta por mês: dados/entrada/aaaa-mm)
# ---------------------------------------------------------------------
for mes in meses:
    if mes > ULTIMO_ENTREGUE:
        break                                   # a esteira ainda não entregou este mês
    pasta_mes = PASTA_ENTRADA / str(mes)
    ref = str(mes).replace("-", "")             # "2026-01" -> "202601"
    if pasta_mes.exists():
        print(f"{ref}: já entregue antes, pulando.")
        continue
    pasta_mes.mkdir(parents=True)

    do_mes = propostas[propostas["mes"] == str(mes)].drop(columns="mes")
    do_mes.to_csv(pasta_mes / f"propostas_{ref}.csv", index=False, encoding="utf-8-sig")
    fotos[str(mes)].to_csv(pasta_mes / f"desempenho_{ref}.csv", index=False, encoding="utf-8-sig")
    print(f"{ref}: entregue ({len(do_mes):,} propostas | {len(fotos[str(mes)]):,} posições)"
          .replace(",", "."))

# Champion x Challenger | Política de Crédito PJ

Projeto de estudo que reproduz um teste de política de crédito PJ no formato champion x challenger: a política atual (champion) e uma política nova (challenger) rodam ao mesmo tempo na esteira, com as propostas sorteadas entre as duas. Todo mês a rotina recebe os arquivos da esteira, confere a qualidade dos dados, audita se a esteira seguiu cada política e mede aprovação, volume e atraso de cada grupo, até chegar a uma recomendação por faixa de score.

> **Os dados são 100% simulados.** Nenhuma empresa, proposta ou valor é real. Os números servem para praticar o método, não para tirar conclusões sobre o mercado.

![Painel do projeto](img/painel.png)

## O problema

A área de crédito quer aprovar mais sem aumentar demais o risco. A política nova afrouxa algumas regras, e antes de trocar a política de toda a carteira é preciso responder:

1. A esteira aplicou as duas políticas do jeito certo?
2. Quanto a política nova aprova a mais, e com qual volume?
3. Quanto ela piora o atraso dos contratos aprovados?
4. Em quais faixas de score vale adotar a política nova, e em quais não?

## As políticas em teste

As regras ficam em um único arquivo, `politicas/politicas_credito.csv`. A esteira simulada e a auditoria leem o mesmo arquivo.

| Faixa de score | Score | Champion (atual) | Challenger (nova) |
|---|---|---|---|
| 1 | 800 a 1000 | Aprova; renda mínima R$ 10 mil; limite de 3,0x a renda (até R$ 300 mil) | Aprova; renda mínima R$ 8 mil; limite de 3,5x a renda (até R$ 350 mil) |
| 2 | 650 a 799 | Aprova; renda mínima R$ 15 mil; limite de 2,0x (até R$ 200 mil) | Aprova; renda mínima R$ 12 mil; limite de 2,5x (até R$ 250 mil) |
| 3 | 500 a 649 | Aprova; renda mínima R$ 25 mil; limite de 1,0x (até R$ 100 mil) | Aprova; renda mínima R$ 20 mil; limite de 1,5x (até R$ 150 mil) |
| 4 | 350 a 499 | Reprova | Aprova; renda mínima R$ 40 mil; limite de 0,5x (até R$ 50 mil); passa pela mesa de crédito |
| 5 | 0 a 349 | Reprova | Reprova |

Renda = renda presumida mensal da empresa. O limite aprovado é o menor valor entre o pedido, o múltiplo da renda e o teto da faixa. O sorteio manda 80% das propostas para o champion e 20% para o challenger.

## Como o projeto está organizado

| Arquivo | O que faz |
|---|---|
| `01_base_empresas.py` | Gera o cadastro simulado de 25.000 empresas |
| `01b_simular_esteira.py` | Faz o papel da esteira: sorteia o grupo, aplica a política, decide e gera os arquivos mensais de propostas e de desempenho |
| `02_carga_mensal.py` | Carrega os arquivos no banco (camada bruta) e registra cada carga |
| `03_tratamento.py` | Limpa os dados, marca os problemas e registra as ocorrências (camada tratada) |
| `04_aderencia_politica.py` | Recalcula a decisão que cada política mandaria e marca as propostas decididas fora da política |
| `05_resultado_teste.py` | Calcula aprovação, volume, atraso, teste estatístico, recomendação por faixa e cenários (camada resumo) |
| `06_rotina_mensal.py` | Roda os scripts 02, 03, 04 e 05 em sequência, com um comando só |
| `app/painel.py` | Painel em Streamlit que lê as tabelas-resumo |
| `politicas/politicas_credito.csv` | Regras do champion e do challenger por faixa de score |
| `.streamlit/config.toml` | Tema (cores) do painel |

Os dados passam por três camadas:

- **Bruta**: os arquivos como chegaram, sem alteração.
- **Tratada**: os mesmos dados, limpos e com marcações (flags) nos registros problemáticos. Nada é apagado.
- **Resumo**: tabelas pequenas, prontas para o painel.

## Como rodar

Pré-requisitos: Python com as bibliotecas do `requirements.txt` (`pip install -r requirements.txt`).

Primeira vez (gera os dados simulados):

```
python 01_base_empresas.py
python 01b_simular_esteira.py
```

Rotina do mês (carga, tratamento, aderência e resultado):

```
python 06_rotina_mensal.py
```

Painel:

```
streamlit run app/painel.py
```

Todos os comandos são executados de dentro da pasta do projeto.

**Para ver a rotina processando um mês novo:** gere os dados com `python 01b_simular_esteira.py 2026-10` (a esteira entrega só até outubro) e rode a rotina. Depois rode `python 01b_simular_esteira.py` sem o mês (a esteira entrega novembro) e rode a rotina de novo. A carga pula os meses que já estão no banco e processa só o mês novo.

## A base

| Item | Volume |
|---|---|
| Empresas | 25.000 |
| Safras de propostas | 11 (de 01/2026 a 11/2026) |
| Propostas (bruta) | 65.561 |
| Propostas (tratada) | 65.441 |
| Propostas válidas para o teste | 61.939 (49.513 champion e 12.426 challenger) |
| Linhas de desempenho | 201.706 |
| Safras com 3 meses de vida | 8 (de 01/2026 a 08/2026) |

## Qualidade dos dados

Cinco problemas foram encontrados nas cargas. Cada um foi registrado na tabela `qualidade_ocorrencias` com o tratamento aplicado.

| Problema | Mês | Linhas | Tratamento |
|---|---|---|---|
| Propostas duplicadas | 03/2026 | 120 | Mantida uma linha por proposta |
| Faixa de score diferente do score | 07/2026 | 45 | Faixa recalculada pelo score |
| Posição de proposta não aprovada | 08/2026 | 15 | Marcada com flag e fora dos indicadores |
| Proposta sem grupo do teste | 09/2026 | 30 | Marcada com flag e fora da comparação |
| Decisão com data anterior à proposta | 10/2026 | 20 | Marcada com flag e fora do prazo de decisão |

## Aderência à política

O `04_aderencia_politica.py` recalcula, proposta por proposta, a decisão e o limite que a política do grupo mandaria dar, e compara com o que a esteira fez.

| Grupo | Propostas auditadas | Fora da política | Aderência |
|---|---|---|---|
| Champion | 52.262 | 0 | 100,00% |
| Challenger | 13.149 | 224 | 98,30% |

Os 224 desvios são todos do mesmo tipo: **propostas do challenger aprovadas com renda abaixo do mínimo**, concentradas entre 11/05/2026 e 24/05/2026 (faixas 1 a 4, R$ 2,97 milhões aprovados). O padrão é de trava de renda mínima desligada na esteira nesse período. Esses contratos tiveram Over 30 MOB 3 de 9,38%.

Como isso afeta o teste: todas as propostas desses 14 dias (3.472, nos dois grupos) ficam fora da comparação. Se saíssem só as propostas erradas do challenger, sobrariam naquele período apenas as que a política aprovaria, e a aprovação do challenger ficaria inflada. Tirando os dias inteiros dos dois lados, o sorteio continua justo.

## Indicadores

| Indicador | Regra usada neste projeto |
|---|---|
| Taxa de aprovação | Propostas aprovadas dividido pelas propostas do grupo |
| Ticket médio | Valor aprovado dividido pela quantidade de aprovadas |
| Over 30 MOB 3 | Dos contratos que já completaram 3 meses de vida, percentual com mais de 30 dias de atraso na fotografia do 3º mês |
| Prazo de decisão | Dias entre a data da proposta e a data da decisão |
| p-valor | Teste z para duas proporções; abaixo de 0,05 a diferença entre os grupos é estatisticamente significativa |

Safra = mês da proposta. O Over 30 MOB 3 é calculado por **quantidade de contratos**.

## Critérios de decisão

Os critérios foram definidos antes de olhar o resultado e ficam em um único lugar, no início do `05_resultado_teste.py`.

| Critério | Limite |
|---|---|
| Teto de risco: Over 30 MOB 3 máximo aceito em qualquer faixa | 6,0% |
| Tolerância: piora máxima do Over 30 MOB 3 do challenger sobre o champion | 1,0 ponto percentual |
| Amostra mínima: contratos maduros do challenger na faixa | 300 |

Regra da recomendação, por faixa: sem aprovação nas duas políticas, **SEM APROVAÇÃO**; amostra abaixo do mínimo, **AGUARDAR**; acima do teto ou piora acima da tolerância, **MANTER CHAMPION**; caso contrário, **ADOTAR CHALLENGER**.

Os limites foram escolhidos para o estudo. Em uma instituição real, eles viriam do apetite de risco e da política de crédito.

## Resultados (data-base 30/11/2026)

**Resultado geral**

| Indicador | Champion | Challenger | Diferença |
|---|---|---|---|
| Taxa de aprovação | 47,74% | 63,50% | +15,76 p.p. (p-valor < 0,001) |
| Ticket médio | R$ 73.491 | R$ 76.828 | +R$ 3.337 |
| Over 30 MOB 3 | 3,48% | 4,80% | +1,32 p.p. (p-valor < 0,001) |
| Contratos maduros | 16.797 | 5.536 | |
| Prazo médio de decisão | 0,50 dia | 1,07 dia | Faixa 4 do challenger passa pela mesa (2,51 dias) |

**Resultado por faixa de score**

| Faixa | Aprovação champion | Aprovação challenger | Over 30 MOB 3 champion | Over 30 MOB 3 challenger | p-valor | Recomendação |
|---|---|---|---|---|---|---|
| 1 | 96,40% | 99,17% | 2,07% | 0,90% | 0,152 | ADOTAR CHALLENGER |
| 2 | 87,49% | 92,60% | 2,50% | 3,42% | 0,042 | ADOTAR CHALLENGER |
| 3 | 65,06% | 73,48% | 4,37% | 4,34% | 0,962 | ADOTAR CHALLENGER |
| 4 | 0,00% | 38,96% | - | 9,70% | - | MANTER CHAMPION |
| 5 | 0,00% | 0,00% | - | - | - | SEM APROVAÇÃO |

Na faixa 2 a piora de 0,92 p.p. ficou dentro da tolerância, mas é estatisticamente significativa (p-valor 0,042). Na faixa 4, o Over 30 de 9,70% fica acima do teto de 6,0%.

**Cenários de política** (mesmo mix de faixas do teste aplicado a todas as propostas)

| Cenário | Faixas com regra do challenger | Aprovação | Volume aprovado por mês | Over 30 MOB 3 |
|---|---|---|---|---|
| Champion em todas as faixas | - | 47,77% | R$ 208,66 mi | 3,48% |
| Challenger em todas as faixas | 1 a 5 | 63,49% | R$ 290,42 mi | 4,80% |
| Recomendado (por faixa) | 1, 2 e 3 | 52,30% | R$ 267,17 mi | 3,75% |

**Teste da rotina mensal**

A rotina foi testada com a chegada de um mês novo: com a esteira entregando até 10/2026, a carga processou 10 meses e o resultado tinha 7 safras maduras. Depois da entrega de 11/2026, a carga pulou os 10 meses já carregados, processou só o 202611, e o resultado passou a ter 8 safras maduras.

## Minhas Leituras e Comentários

O challenger aprovou 15,76 p.p. a mais que o champion (63,50% contra 47,74%), mas o Over 30 MOB 3 subiu de 3,48% para 4,80%. Olhando por faixa, a piora não é igual em todas: quase toda ela vem da faixa 4, que o champion não aprova e que no challenger ficou com 9,70% de Over 30, acima do teto de 6%. No cenário sem a faixa 4, o Over 30 cai de 4,80% para 3,75%. Ou seja, dos 1,32 p.p. de piora, cerca de 1,05 p.p. vem da faixa 4 e só 0,27 p.p. das faixas 1 a 3.
Nas faixas 1 a 3 o ganho vem de duas mudanças: renda mínima menor (na faixa 3 a aprovação subiu de 65,06% para 73,48%) e limite maior (o ticket médio da faixa 3 foi de R$ 56.023 para R$ 71.544). No cenário recomendado, o volume aprovado por mês sobe de R$ 208,66 mi para R$ 267,17 mi, com Over 30 de 3,75% contra 3,48% do champion.

O que eu faria: adotar a regra do challenger nas faixas 1, 2 e 3 e manter o champion nas faixas 4 e 5. A faixa 4 não fecha nem com renda mínima de R$ 40 mil, limite de 0,5x a renda e mesa de crédito, e a mesa ainda aumenta o prazo de decisão para 2,51 dias.

**Pontos de atenção**

A faixa 2 piorou 0,92 p.p. (de 2,50% para 3,42%). Ficou dentro da tolerância de 1 p.p., mas a diferença é estatisticamente significativa (p-valor 0,042). Eu adotaria a mudança com acompanhamento safra a safra, e voltaria para a regra do champion se a piora passasse da tolerância.
Na faixa 1 o challenger atrasou menos (0,90% contra 2,07%), mas a diferença não é significativa (p-valor 0,152) e a amostra tem só 334 contratos maduros. Não leio isso como melhora; leio como "não piorou".

**O desvio de maio**

A auditoria mostrou que, entre 11/05 e 24/05, a esteira aprovou 224 propostas do challenger abaixo da renda mínima (R$ 2,97 mi). Esses contratos tiveram Over 30 MOB 3 de 9,38%. Não dá para atribuir tudo à renda, porque 141 deles eram da faixa 4, mas o episódio mostra por que a aderência precisa ser conferida antes de medir o teste: sem essa checagem, o resultado do challenger estaria misturado com uma regra que ninguém aprovou.

**Ressalvas**

O MOB 3 é cedo para contratos de 12 a 24 meses. Antes de levar a recomendação adiante, eu acompanharia as mesmas safras no MOB 6. A base também não tem receita nem perda, então volume maior não significa resultado maior: limite maior é mais exposição.

## Limitações

- Os dados são simulados: os padrões encontrados foram embutidos pelo gerador e não representam o mercado.
- O atraso é medido no 3º mês de vida. Um contrato de 12 a 24 meses pode piorar depois disso; o resultado precisa ser acompanhado em safras mais maduras (MOB 6, MOB 12).
- A base não tem receita, custo de captação nem perda efetiva, então não é possível dizer qual política dá mais resultado financeiro. "Volume aprovado" não é lucro.
- O cenário recomendado é uma estimativa: usa o mix de faixas do teste e supõe que cada faixa se comporta igual com ou sem a outra regra.
- A faixa 1 do challenger tem 334 contratos maduros, pouco acima da amostra mínima; o resultado dela é o menos estável.
- A safra 05/2026 tem menos contratos nos dois grupos, porque 14 dias saíram da comparação; o resultado dessa safra é menos estável.

## Dicionário de dados

**bruta_empresas** (cadastro)

| Coluna | Significado |
|---|---|
| id_empresa | Identificador da empresa |
| setor | Setor de atividade |
| uf | Estado |
| anos_atividade | Tempo de atividade, em anos |
| renda_presumida | Renda presumida mensal (faturamento estimado), em R$ |
| porte | Micro, Pequena, Média ou Grande |
| score_bureau | Score de 0 a 1000; quanto maior, melhor |

**tratada_propostas**

| Coluna | Significado |
|---|---|
| ref_carga | Mês do arquivo de origem (AAAAMM) |
| id_proposta | Identificador da proposta |
| id_empresa | Empresa que pediu o crédito |
| data_proposta | Data em que a proposta entrou |
| safra | Mês da proposta (AAAA-MM) |
| score_bureau | Score consultado no dia da proposta |
| faixa_original | Faixa de score como veio no arquivo |
| faixa_score | Faixa recalculada pelo score, de 1 (melhor) a 5 (pior) |
| renda_presumida | Renda presumida mensal, em R$ |
| valor_solicitado | Valor pedido, em R$ |
| grupo_teste | CHAMPION ou CHALLENGER (sorteado pela esteira) |
| decisao | APROVADA ou REPROVADA |
| motivo_reprovacao | Motivo da reprovação |
| valor_aprovado | Valor aprovado, em R$ |
| prazo_meses | Prazo do contrato, em meses |
| data_decisao | Data da decisão |
| dias_decisao | Dias entre a proposta e a decisão |
| flag_faixa_corrigida | 1 se a faixa do arquivo não batia com o score |
| flag_sem_grupo | 1 se a proposta veio sem grupo do teste |
| flag_data_invalida | 1 se a decisão veio com data anterior à proposta |

**tratada_desempenho** (fotografia mensal dos contratos aprovados)

| Coluna | Significado |
|---|---|
| ref_carga | Mês do arquivo de origem (AAAAMM) |
| data_base | Último dia do mês da fotografia |
| id_proposta | Proposta aprovada que virou contrato |
| saldo_devedor | Saldo devedor na data-base, em R$ |
| dias_atraso | Dias de atraso na data-base |
| safra, grupo_teste, faixa_score | Copiados da proposta |
| mob | Meses de vida do contrato na data-base |
| flag_sem_aprovacao | 1 se a posição é de uma proposta que não foi aprovada |

**Auditoria e tabelas-resumo**

| Tabela | Conteúdo |
|---|---|
| politicas | Regras do champion e do challenger por faixa |
| propostas_auditadas | Decisão esperada, limite da política e tipo de desvio de cada proposta |
| aderencia_resumo | Desvios por grupo, tipo e faixa, com o período em que aconteceram |
| base_teste | Propostas válidas para a comparação |
| resultado_mensal | Propostas, aprovação, volume, ticket e prazo de decisão por safra e grupo |
| resultado_safra | Over 30 MOB 3 por safra e grupo |
| resultado_faixa | Comparação por faixa, p-valor e recomendação |
| resultado_grupo | Resultado geral de cada grupo |
| cenarios | Aprovação, volume e atraso estimados em cada cenário de política |
| desempenho_desvios | Atraso dos contratos aprovados fora da política |
| qualidade_ocorrencias | Problemas de qualidade encontrados e o tratamento aplicado |
| controle_cargas | Registro de cada arquivo carregado |

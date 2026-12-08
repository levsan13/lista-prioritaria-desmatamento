# Lista de municípios prioritários e desmatamento na Amazônia

Este projeto avalia se entrar na lista de municípios prioritários do Ministério do Meio Ambiente mudou o desmatamento dos municípios da Amazônia Legal. Ele cruza três bases públicas: o PRODES/INPE (TerraBrasilis), a lista do MMA compilada das portarias do DOU e a malha municipal do IBGE. A estimação usa diferenças em diferenças com adoção escalonada (Callaway e Sant'Anna, 2021).

**Resultado principal.** Considerei os municípios que entraram na lista de 2011 a 2024 (49 municípios em oito levas). Comparei cada um com municípios do mesmo estado, com fronteira de desmatamento parecida e com trajetória parecida nos três anos anteriores à entrada. Nos cinco primeiros anos depois da entrada, o efeito médio estimado é de **+13%** no desmatamento anual, com intervalo de confiança de 95% de **−9% a +36%**. Os dados não distinguem um efeito pequeno de nenhum efeito.

A comparação sem ajuste sugere um aumento de 26%, mas falha no teste de tendências paralelas. Os municípios entram na lista depois de anos de alta do desmatamento, porque esse é o critério de entrada, e por isso não servem de comparação direta com o resto da Amazônia.

![Mapa dos municípios por ano de entrada na lista](figures/mapa_entradas.png)

## Pergunta e contexto

Desde o Decreto nº 6.321/2007, o MMA publica por portaria uma lista de municípios que concentram o desmatamento da Amazônia. A partir de 2023 a lista segue o Decreto nº 11.687/2023. Municípios listados passam a ter fiscalização prioritária e regras mais rígidas de cadastro e licenciamento ambiental. Desde 2023 também têm acesso a programas de apoio como o União com Municípios.

Os critérios de entrada levam em conta três coisas:

- a área total desmatada;
- o desmatamento dos últimos três anos;
- o aumento da taxa em pelo menos três dos últimos cinco anos.

Os estudos sobre a primeira lista, de 2008, encontraram queda do desmatamento nos municípios listados (Assunção e Rocha, 2019; Cisneros, Zhou e Börner, 2015). Este projeto olha para as entradas seguintes, de 2009 a 2024, com dados até o PRODES 2026.

![Desmatamento anual por grupo de municípios](figures/serie_desmatamento.png)

Os 36 municípios da lista de 2008 responderam por 36% do desmatamento medido pelo PRODES na Amazônia Legal em 2008 e por 32% em 2026. No total, o desmatamento anual medido caiu de 13.269 km² em 2008 para 3.467 km² em 2026, depois de um pico de 12.406 km² em 2021.

## Dados

| Base | O que traz | Fonte |
|---|---|---|
| PRODES/INPE | Desmatamento anual por município na Amazônia Legal, de 2008 a 2026, e o acumulado até 2007. O ano PRODES vai de agosto a julho. | Arquivo do painel oficial do [TerraBrasilis](https://terrabrasilis.dpi.inpe.br/app/dashboard/deforestation/biomes/legal_amazon/increments) |
| Lista de municípios prioritários | Situação de cada município em cada ano de 2008 a 2026, compilada das portarias do MMA no DOU | Seixas (2026), [doi:10.5281/zenodo.24092794](https://doi.org/10.5281/zenodo.24092794), licença MIT |
| Malha municipal IBGE 2020 | Limites e área dos municípios e contorno da Amazônia Legal | IBGE, via [geobr](https://github.com/ipeaGIT/geobr) (Ipea) |

O PRODES por município está salvo em `data/processed/prodes_municipios_ha.csv`, em hectares inteiros. A lista resumida, com o primeiro e o último ano de cada município, está em `data/processed/lista_prioritaria_amazonia.csv`. O comando `python scripts/rodar_analise.py --baixar` baixa tudo de novo das fontes e informa se algo mudou.

## Método

**Unidade e período.** São 673 municípios da Amazônia Legal com registro no PRODES, de 2008 a 2026. A variável de resultado é log(1 + desmatamento em hectares), e os efeitos são lidos como variação percentual aproximada.

**Tratamento.** O tratamento é a primeira entrada na lista, mantida como absorvente, ou seja, como intenção de tratar. As saídas para a lista de "desmatamento monitorado e sob controle" e os retornos não mudam a classificação. As portarias saíram em meses diferentes do ano, então o ano da entrada serve de ano-base e o primeiro ano tratado é o seguinte. Um município listado em 2017 é tratado a partir do PRODES 2018.

**Por que a lista de 2008 fica de fora.** A série anual por município começa no PRODES 2008, que vai de agosto de 2007 a julho de 2008 e já se sobrepõe à primeira portaria, de janeiro de 2008. Não existe, nesta série, nenhum ano limpo antes da entrada desses 36 municípios.

**Estimador.** O estimador é o de Callaway e Sant'Anna (2021), implementado em `src/listaprio/did.py` e testado com dados simulados. Cada efeito ATT(g, t) compara a variação desde o ano-base g−1 entre os municípios que entraram no ano g e os que ainda não tinham entrado. Os efeitos são agregados por ano relativo à entrada, com peso pelo tamanho de cada leva. O efeito médio pós é a média dos anos 0 a 4. Os intervalos de confiança vêm de bootstrap por município (999 réplicas), o que respeita a correlação ao longo do tempo dentro de cada município.

**Amostra comparável.** A amostra principal fica com os municípios que desmataram pelo menos 1 km² no PRODES 2008, ano anterior a todas as entradas analisadas. São 447 municípios, 56 deles listados de 2009 a 2024. A especificação 7 mostra o que acontece com a amostra inteira.

**Ajustes.** As especificações acrescentam, em etapas, os ajustes de regressão do estimador:

- **estado:** indicadoras de UF;
- **fronteira:** fração da área do município já desmatada até 2007 e log da área;
- **trajetória:** o desmatamento nos três anos antes da entrada.

Com a trajetória no ajuste, os anos −3 e −2 ficam iguais a zero por construção. O teste de tendências paralelas passa a usar os anos −6 a −4. Essa exigência de três anos anteriores também tira da conta a leva de 2009, que não tem três anos PRODES anteriores à entrada.

## Resultados

![Estudo de evento](figures/estudo_evento.png)

Nas especificações em log, a variação percentual aproximada é exp(efeito) − 1.

| Especificação | Municípios | Listados | Efeito pós (log) | IC 95% | Efeito pós (%) | Média pré (log) [anos] |
|---|---:|---:|---:|---|---:|---|
| 1. Sem ajuste | 447 | 56 | 0,229 | −0,009 a 0,471 | +26% | **−0,364** [−6 a −2] |
| 2. Mesma UF | 447 | 56 | 0,166 | −0,066 a 0,397 | +18% | **−0,303** [−6 a −2] |
| 3. Mesma UF e fronteira parecida | 447 | 56 | 0,061 | −0,175 a 0,281 | +6% | −0,246 [−6 a −2] |
| 4. Trajetória parecida antes da entrada | 447 | 49 | **0,287** | 0,057 a 0,490 | +33% | −0,095 [−6 a −4] |
| **5. Completa (UF, fronteira e trajetória)** | 447 | 49 | **0,123** | −0,098 a 0,311 | **+13%** | −0,132 [−6 a −4] |
| 6. Completa, só nunca listados como controle | 447 | 49 | 0,184 | −0,051 a 0,390 | +20% | −0,126 [−6 a −4] |
| 7. Completa, todos os municípios | 637 | 49 | **0,399** | 0,189 a 0,623 | +49% | −0,185 [−6 a −4] |
| 8. Completa, em km² por ano | 447 | 49 | −3,1 km² | −18,9 a 13,5 km² | — | **−8,3 km²** [−6 a −4] |

Em negrito, estimativas cujo intervalo de 95% não inclui zero. A tabela completa, com os efeitos ATT(g, t) por leva e ano, está em `results/`.

**O que a tabela mostra.**

1. **A comparação simples falha no teste.** Nas especificações 1 e 2, a média dos efeitos antes da entrada é negativa e significativa. Em relação ao ano-base, os municípios listados desmatavam bem menos seis a quatro anos antes da entrada, ou seja, o desmatamento deles vinha subindo. A mediana dos listados passa de 24 km² seis anos antes para 87 km² dois anos antes da entrada.
2. **O efeito positivo vem da comparação com municípios diferentes.** Comparar só pela trajetória (especificação 4) ou usar a amostra inteira (especificação 7) dá efeitos positivos e significativos. Quando a comparação é feita dentro do mesmo estado e com fronteira parecida (especificações 3 e 5), o efeito some. Entre os municípios nunca listados, a fração da área já desmatada até 2007 era maior que entre os listados (no Pará, mediana de 57% contra 34%). Os nunca listados do Maranhão e do Tocantins tiveram queda forte do desmatamento de 2008–2010 para 2019–2021. Comparar com eles faz os listados parecerem piores do que são.
3. **Na especificação completa não há efeito detectável.** O teste de tendências nos anos −6 a −4 não rejeita, e o efeito médio fica entre −9% e +36%. Em km², o efeito médio é de −3 km² por ano, com intervalo de −19 a +14 km², mas essa escala dá peso aos municípios maiores e ainda mostra resíduo de tendência antes da entrada.

## Limitações

- **Poder estatístico.** São 49 municípios tratados em oito levas, e as mais recentes (2023 e 2024) têm só um a três anos depois da entrada. Um efeito de 10% para menos ou para mais não seria detectado.
- **A lista de 2008 não é avaliada.** É a leva com mais municípios e a que recebeu o pacote mais forte de fiscalização. Avaliá-la exige a série municipal anterior a 2008 (PRODES Digital), que o TerraBrasilis não publica no mesmo formato.
- **Contaminação entre vizinhos.** Se a fiscalização empurra o desmatamento para municípios vizinhos não listados, o grupo de comparação é afetado e o efeito fica viesado para zero.
- **Políticas que valem para todos.** Políticas do bioma inteiro, como a restrição de crédito de 2008, a moratória da soja e a variação na fiscalização federal entre 2019 e 2022, ficam absorvidas pelos anos. Não dá para separar delas o efeito específico de estar na lista.
- **Momento da fronteira.** O ajuste por trajetória usa só três anos. Se a lista seleciona municípios cuja fronteira acelera por razões não observadas, como estradas ou valorização da terra, o efeito estimado ainda carrega esse viés.

## Como reproduzir

```bash
python -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
python scripts/rodar_analise.py            # cerca de 2 minutos; gera figures/ e results/
python scripts/rodar_analise.py --baixar   # refaz data/processed a partir das fontes
pytest                                      # testes do estimador e da leitura dos dados
```

A malha municipal (cerca de 8 MB) é baixada em `data/raw` na primeira execução. O notebook `notebooks/analise.ipynb` refaz as estimativas principais passo a passo.

## Estrutura

```
src/listaprio/data.py      download e leitura do PRODES, da lista e da malha do IBGE
src/listaprio/painel.py    painel município × ano, levas de entrada e amostra comparável
src/listaprio/did.py       estimador de Callaway e Sant'Anna com ajuste por regressão e bootstrap
src/listaprio/graficos.py  figuras
scripts/rodar_analise.py   análise de ponta a ponta
tests/                     testes com dados simulados e trechos no formato das fontes
data/processed/            PRODES por município (ha) e lista resumida
results/                   tabela de especificações, estudos de evento, ATT(g, t) e resumo em JSON
```

## Referências

- Assunção, J.; Rocha, R. (2019). Getting greener by going black: the effect of blacklisting municipalities on Amazon deforestation. *Environment and Development Economics*, 24(2), 115–137.
- Callaway, B.; Sant'Anna, P. H. C. (2021). Difference-in-differences with multiple time periods. *Journal of Econometrics*, 225(2), 200–230.
- Cisneros, E.; Zhou, S. L.; Börner, J. (2015). Naming and shaming for conservation: evidence from the Brazilian Amazon. *PLOS ONE*, 10(9), e0136402.
- INPE. Projeto PRODES: monitoramento do desmatamento da floresta amazônica brasileira por satélite. TerraBrasilis.
- Pereira, R. H. M.; Gonçalves, C. N. et al. geobr: download official spatial data sets of Brazil. Ipea.
- Seixas, H. T. (2026). Lista de municípios prioritários no combate ao desmatamento na Amazônia e Cerrado (versão 2.0.0). Zenodo. doi:10.5281/zenodo.24092794.

## Autor

Sergio Levy Nobre dos Santos, físico (mestre e doutorando em Física da Matéria Condensada pela UFC). Contato: levy@fisica.ufc.br.

Código sob licença MIT.

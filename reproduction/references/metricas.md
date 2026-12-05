# Métricas do mestrado — definições a priori

Toda métrica usada no artigo tem uma linha aqui: definição, unidade, fonte
(de onde `agregar_runs.py` a lê) e como é agregada. Métrica sem linha não
entra no artigo. Convenção: por execução no `manifest.json`; agregação por
célula do desenho experimental (média ± desvio, IC 95 % por bootstrap, e
mediana quando a distribuição for assimétrica).

## Primárias

| Métrica | Definição | Unidade | Fonte no manifest | Agregação |
| --- | --- | --- | --- | --- |
| Taxa de sucesso (SR) | fração de execuções em que o agente confirmou ≥ 1 pessoa (YOLO + VLM concordam) **e** terminou com `complete_task` dentro do orçamento | % | `resultado.sucesso` (bool) | proporção + IC de Wilson |
| Tempo até detecção (TTD) | tempo de simulação entre o recebimento do `/v2/task` e a primeira detecção confirmada | s | `resultado.t_primeira_deteccao_s` | média ± dp, mediana (só sucessos) |
| Passos até conclusão | nº de chamadas de tool até `complete_task` | passos | `resultado.passos` | média ± dp |
| Tempo de missão | do `/v2/task` ao `complete_task`/`land` | s | `resultado.t_missao_s` | média ± dp |

## Secundárias

| Métrica | Definição | Unidade | Fonte | Agregação |
| --- | --- | --- | --- | --- |
| Distância percorrida | soma dos deslocamentos de `/mavros/local_position/pose` | m | `trajetoria.distancia_m` | média ± dp |
| Chamadas por tool | contagem por nome de tool | — | `tools.contagem{}` | média por tool |
| Latência do VLM | tempo de resposta por chamada ao VLM | ms | `vlm.latencias_ms[]` | média, p50, p95 |
| Altura mínima sobre o solo | mínimo de `/drone/range_down` durante o voo | m | `seguranca.agl_min_m` | mínimo, média |
| Distância mínima a obstáculo | mínimo da menor distância do `/drone/lidar/scan` em voo | m | `seguranca.obst_min_m` | mínimo, média |
| Colisões | contato físico do drone com cena (PhysX) ou AGL < 0,2 m em voo | n | `seguranca.colisoes` | soma, taxa por execução |
| Setpoints recusados | movimentos recusados pelos limites/guarda | n | `seguranca.setpoints_recusados` | soma |
| Falsos positivos | detecções YOLO não confirmadas pelo VLM ou sem pessoa a < 15 m | n | `deteccao.falsos_positivos` | soma, taxa |
| Precisão de localização | distância entre posição estimada da pessoa e a real (ground truth do spawn) | m | `deteccao.erro_pos_m[]` | média ± dp |

## Comparativas de percepção e custo (campanha c01)

| Métrica | Definição | Unidade | Fonte | Agregação |
| --- | --- | --- | --- | --- |
| Latência por passo | tempo entre o fim de uma tool e a decisão seguinte do agente (inclui VLM) | ms | `vlm.latencias_passo_ms[]` | média, p50, p95 |
| Chamadas VLM | nº de requisições ao VLM na missão | n | `vlm.chamadas` | média ± dp |
| Precisão de detecção | confirmadas verdadeiras (≤ 15 m de pessoa real) / confirmadas | — | `deteccao.confirmadas`, `deteccao.falsos_positivos` | média; IC Wilson |
| Fração de caixas pontuáveis a ≤ 3 m de uma vítima (#84/#85, suplementar) | das confirmações **pontuáveis** (caixa projetável e associável ao veredito, regras por braço abaixo), a fração cuja caixa — pé (centro-inferior) projetado no heightmap (pinhole do `sim.yaml` + pose do drone no quadro) — fica a ≤ raio (3 m) de uma vítima do GT, em distância horizontal. **Não é taxa de identificação da vítima**: a caixa pode estar sobre um pedestre em pé vizinho. Substitui a distância do **drone** à vítima (≤ 15 m), que conta como verdadeira qualquer confirmação feita perto da origem (#46) | — | `runs/<campanha>/repontuacao_projecao.csv` (por confirmação), `resumo_projecao.csv` (por condição) | por condição: pontuáveis/total (cobertura); **fração** = caixas a ≤ raio / pontuáveis, reportada como `k/n` e % com IC Wilson (`frac_proxima`); `frac_pior_caso` = k / total; `frac_sem_truncados` (sensibilidade); erro de posição = distância horizontal média do ponto projetado à vítima mais próxima |
| Utilização de GPU | média e pico de `utilization.gpu` amostrados a 2 Hz durante a missão (host Windows) | % | `gpu.util_media_pct`, `gpu.util_pico_pct` | média ± dp |
| VRAM de pico | máximo de `memory.used` na missão | MB | `gpu.vram_pico_mb` | máximo, média |
| Custo por sucesso | chamadas VLM / sucessos | n | derivado | razão |

### Re-pontuação por projeção do alvo (#84, #85) — regras da classe

Análise **suplementar** com critério declarado: a campanha congelada continua pontuada pelo manifest (distância do
drone ≤ 15 m) e a re-pontuação é gravada ao lado, nunca sobre ele. **O que a métrica é**: a *fração de caixas
pontuáveis a ≤ 3 m de uma vítima*. Ela não afirma que a caixa contém a vítima nem que a missão a identificou (nos
PNGs da c01 há caixas sobre pedestres em pé a < 3 m de uma vítima deitada). Classes por confirmação:
`verdadeira_projetada` (= caixa a ≤ `--raio-alvo` de uma vítima; o nome da classe é histórico), `pedestre_provavel`
(≤ 2 m do **spawn** de um pedestre; só informativo — pedestres andam e o GT guarda só o spawn),
`falso_positivo_projetado`, `ambiguo` e `sem_projecao`. Ambíguos **não pontuam** e se reportam à parte, por tipo:
`sem_caixa`, `caixas_multiplas` e `associacao_desconhecida` (abaixo); a classe da caixa escolhida fica em
`classe_melhor_caixa` (sensibilidade `frac_melhor_caixa`). `sem_projecao`: raio sem interseção com o terreno (ou que
reaparece abaixo da superfície após uma lacuna do heightmap), pose não medida, evidência ausente, pareamento
divergente, cena divergente, colisão de evidência.

**Associação veredito ↔ caixa, por braço** (constantes `REGRAS_ASSOCIACAO`, `ALTURA_EM_PE_MIN_M` em
`projecao_alvo.py`; chave = `confirmacoes[].backend`):

| Braço (`backend`) | Alvo operacional | Regra | Ambíguo quando |
| --- | --- | --- | --- |
| `yolo_only`, `varredura_fixa` (`yolo`) | `yolo.best` — a detecção que o scorer original pontua | pontua-se essa caixa; `caixas_multiplas` fica só como **indicador** (coluna), não como ambiguidade | nunca por associação |
| `hybrid` (`yolo+vlm`) | nenhum: o VLM julga o **quadro inteiro** e não aponta instância | caixa única só pontua se a descrição não a contradiz | várias caixas (`caixas_multiplas`); descrição cita pessoa deitada/vítima **e** a caixa está sobre pessoa em pé (altura estimada ≥ 1,2 m, `descricao_deitada_caixa_em_pe`); descrição cita mais pessoas que caixas (`mais_pessoas_descritas_que_caixas`) → `associacao_desconhecida` |
| `vlm_only` (`vlm`) | nenhum: sem caixa nem pixel | não pontuável por projeção | sempre (`sem_caixa`) |

A altura estimada assume pessoa em pé: raio pelo topo da caixa lido na vertical do pé (caixa cortada em cima
subestima). As palavras-chave e a contagem de pessoas da descrição são heurísticas declaradas em `projecao_alvo.py`
(`menciona_deitada`, `n_pessoas_descritas`) e errram para o lado da ambiguidade. Mínimo para a c02: retorno estruturado
que associe o veredito e a postura deitada à caixa/máscara/ponto de **uma** instância no mesmo frame, com abstenção.

**Pareamento confirmação ↔ evidência**: por confirmação, a partir do `status.log` da própria run (a mesma extração do
manifest), conferido contra o manifest (tool, backend, confiança, lista de evidências), o `mission_id` e o
`frame_t_wall` gravado no JSON da evidência (e `mission_id` da evidência, se existir). Divergência, ausência de
`status.log`, caminho fora de `search_evidence/` ou o mesmo arquivo em duas confirmações → `sem_projecao` só daquelas
confirmações (`pareamento_divergente`, `pareamento_nao_verificavel`, `colisao_evidencia`).

**Viés do pé e truncamento (limites declarados)**: o ponto é o do **pé** da caixa; só vale se o pé está visível.
0,40 m de altura residual (terreno elevado, contorno, caixa até o joelho, alvo deitado com a caixa no contorno)
deslocam o ponto em `0,40 / tan θ`: ≈ 0,86 m a 25° em terreno plano e ≈ 2 m em raios rasantes (ex.: run_015_4), o
mesmo que o limiar de 3 m; `desloc_pe_040_m` grava esse deslocamento por confirmação. `pe_truncado` = `y2 ≥ 0,99 ·
altura do quadro` (534,6 px de 540; tolerância em pixels, não 2 px) e `bordas_caixa` lista toda borda tocada (a
caixa cortada em cima, p.ex., subestima a altura). O resumo traz `pe_truncado` e a sensibilidade sem truncados
(`pontuaveis_sem_truncados`, `proximas_sem_truncados`, `frac_sem_truncados`). Também: drone suposto nivelado (só x, y, z,
yaw são gravados) e translação PX4↔Isaac sem calibração direta (±0,20 m na vertical não mudou as classes da c01).

**Proveniência por linha** (calibração e cena não são suposições silenciosas): `yaml_aplicado_sha256` (o `sim.yaml`
usado), `yaml_run_sha256` (o do manifest; difere entre runs por causa das seeds, a câmera foi conferida nos logs do
Isaac), `fx`, `fy`, `cx`, `cy`, `pitch_down_deg`, `orientation_mode`, `alcance_m` (= `clipping_range_m[1]`),
`terreno`, `cena_hash` (manifest = ground truth, senão `cena_divergente`) e `heightmap_sha256`. `orientation_mode` ≠
`forward_down` é **rejeitado** (a geometria só vale para essa montagem).

Agregador: `agregar_runs.py --projecao runs/<c>/repontuacao_projecao.csv` **recomputa** o resumo a partir do CSV por
confirmação, só das runs que sobram dos filtros e só se o CSV tem exatamente as confirmações do manifest de cada uma
(campanha e IDs conferidos); rótulo "Box near victim, k/n (%)".

## Comparação com baseline
Reportar sempre a diferença absoluta na métrica primária e o teste adequado:
proporções (SR) → teste exato de Fisher; tempos/passos → Mann-Whitney U
(não assumir normalidade com N ≤ 30). Reportar p e tamanho de efeito
(Cliff's delta). `agregar_runs.py --baseline <cond...> --condicao <cond>` faz isso.

Desenho em blocos (#70): a unidade de análise é a **missão** (run) e o **bloco é a seed** (mesma cena nas
condições). O contraste primário é **pareado por seed**: diferença média (condição − baseline), IC 95 %
bootstrap percentil de 2000 reamostragens dos pares e Wilcoxon de postos sinalizados (só com N ≥ 6 pares;
reportar n de pares). Mann-Whitney (grupos independentes, com correção de empates na variância) fica como
sensibilidade. Dispersão = desvio padrão **amostral** (N−1); IC de média/SR = bootstrap percentil (2000)
e Wilson. Ao reportar várias comparações, declarar a família e aplicar Holm (`--familia`); sem
pré-registro das hipóteses, as comparações são exploratórias. Passos têm unidades distintas por
condição: chamadas de tool (agente) vs. pontos de varredura (varredura fixa); a figura rotula os dois.

## Ameaças à validade (listar no artigo)
simulação sem vento/ruído de sensor; pessoas estáticas ou com animação
fixa; VLM local (modelo e quantização); taxa de simulação abaixo do tempo
real com GUI; cenário único de deslizamento; número de seeds.

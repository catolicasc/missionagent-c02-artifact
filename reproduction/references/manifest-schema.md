# Schema do `manifest.json` por execução

Caminho: `runs/<campanha>/run_<NNN>_<seed>/manifest.json`. Escrito ao fim da
missão pelo gravador (`v2_recorder`, a criar com `escrever-codigo`) ou pelo
script de campanha. `agregar_runs.py` valida estes campos; os marcados
**obrig.** faltando invalidam a execução.

```json
{
  "schema": 1,
  "campanha": "c01_busca_deslizamento",            // obrig.
  "run": "run_003_7",                              // obrig.
  "seed": 7,                                       // obrig.
  "valida": true,                                  // obrig.; false = falha de infra (ver diario.md)
  "motivo_invalida": "",
  "inicio": "2026-12-03T14:02:11-03:00",           // obrig.
  "fim": "2026-12-03T14:05:40-03:00",
  "commit_tracking": "4fa6f4c",                    // obrig.
  "config": {
    "terrain": "cenario_deslizamento",
    "people_count": 10, "victims_count": 5,
    "vlm_model": "Inkling-2-Mini", "yolo_model": "yolov8n.pt",
    "limites": {"min_alt_m": 0.5, "max_alt_m": 10.0, "max_radius_m": 15.0},
    "sim_yaml_sha256": "..."
  },
  "tarefa": "take off, scan for people by rotating the drone, and notify me when you find one",  // obrig.
  "condicao": "missionagent",                      // obrig.: missionagent | baseline_varredura | baseline_sem_memoria | ...
  "resultado": {
    "sucesso": true,                               // obrig.
    "criterio": "deteccao_confirmada_e_complete_task_em_25_passos",
    "passos": 7,
    "t_primeira_deteccao_s": 48.2,
    "t_missao_s": 131.5,
    "termino": "complete_task"                     // complete_task | timeout_passos | timeout_tempo | land_seguranca | erro
  },
  "tools": {"contagem": {"takeoff": 1, "scan_for_people": 2, "goto_relative": 1, "complete_task": 1}},
  "vlm": {"chamadas": 9, "latencias_ms": [812, 790, 1210]},
  "trajetoria": {"distancia_m": 23.4, "arquivo": "pose.csv"},
  "seguranca": {"agl_min_m": 1.9, "obst_min_m": 3.2, "colisoes": 0, "setpoints_recusados": 0},
  "deteccao": {
    "confirmadas": 1, "falsos_positivos": 0,
    "evidencias": ["search_evidence/target_step_002.json"],
    "erro_pos_m": [2.7]
  },
  "arquivos": ["pose.csv", "range_down.csv", "status.log", "search_evidence/"]
}
```

Notas
- Tempos em **tempo de simulação** (`/clock` ou carimbo do PX4), não de
  parede; registre também a taxa média sim/parede em `config.sim_rate` para
  auditoria.
- `erro_pos_m` exige ground truth: posição real da pessoa (spawn) salva pelo
  app Isaac em `runs/ground_truth/ground_truth_<cenario>_<seed>.json` (ver
  "Ground truth" abaixo e `protocolo-c01.md`).
- Uma execução por diretório; nunca sobrescreva — se repetir, novo `run_NNN`.

## Campos aditivos (todos opcionais para o agregador)

Fonte da verdade: `npl-drone-tracking/ros2_ws/src/v2_vlm_drone/v2_vlm_drone/run_manifest.py`
(`build_manifest`), `run_recorder_core.py` e `docs/gravacao_runs.md`. Os campos nascem
em tempos diferentes; manifest antigo simplesmente não os tem e **continua válido**
(`agregar_runs.py --validar` só reprova tipo/vocabulário errado, nunca ausência).
Exemplo executável: `reproduction/analysis/exemplos/c00_exemplo/`
(gerado por `gerar_exemplo.py` com o `build_manifest` real).

### Mudanças de semântica (2026-12-03, #47–#50 — revisão independente de código #41/#26)
- **`resultado.sucesso` agora exige `resultado.criterio_tempo == "ok"`.** Run com `config.relogio=parede`
  (nunca houve `/clock`) continua `valida=true`, mas tem `sucesso=false`, `criterio_tempo="nao_verificavel"` e
  `criterio` terminado em `|tempo_nao_verificavel`; use `sucesso_sem_tempo` para analisá-las **à parte** (não comparáveis
  às runs `relogio=sim`). A duração do orçamento é comparada **sem arredondar** (600,004 s simulados = fora).
- `deteccao.pessoas_reais` / alvos que pontuam: cenário B (terreno configurado) = só `victims`; A = `victims` + `people_static`.
  `deteccao.pessoas_animadas` = pedestres IRA **compostos** (não o pedido). GT degradado (IRA falhou) ou de outra
  sessão/cena (`cena_hash`) = run inválida.
- `deteccao.confirmacoes[].dist_m` é só saída arredondada; a classe usa a distância bruta (15,0004 m ≠ ≤ 15).
- `finished`/`error` sem `mission_id` não fecha run identificado (vai para `diagnostico.jsonl`); `backend=null` +
  `erro_percepcao` quando nenhum detector rodou; LAND recusado no `timeout_tempo` do baseline = run inválida (`infra`).

### Gravados pelo `v2_run_recorder` (2026-12-03, #4)
`resultado.sucesso_agente` (o que o VLM declarou; `sucesso` segue o critério do
protocolo com ground truth), `resultado.t_missao_parede_s`, `resultado.resumo_agente`,
`config.max_steps`, `config.perception_mode`, `config.tempo_base`,
`seguranca.setpoints_clampados`, `deteccao.verdadeiras`, `deteccao.sem_ground_truth`,
`deteccao.raio_fp_m`, `deteccao.pessoas_reais`, `trajetoria.amostras`. `termino` ganha
`sem_tool_call`, `falha_decolagem`, `abort_nao_confirmado` e `abort_recusado` (ver abaixo).

### Rigor da pontuação, tempo e percepção (#33, #34, #35)
| Campo | Tipo | Origem | Quando é `null`/ausente |
| --- | --- | --- | --- |
| `mission_id` | str | `started.mission_id` (agente/baseline) | `null` em log antigo sem correlação por missão |
| `config.perception_mode` | `"yolo_only"` \| `"vlm_only"` \| `"hybrid"` | `started.perception_mode` (param. do agente / env `PERCEPTION_MODE`) | `""` se `started` não trouxe (e então nenhuma confirmação é elegível) |
| `config.yolo_conf` | float | `started.yolo_conf` (limiar efetivo; padrão 0,5) | `null` se não registrado → run inválida quando há `yolo_conf_min` e o modo usa YOLO |
| `config.yolo_conf_min` | float ou `null` | **#66:** piso do protocolo usado pelo recorder (`-p yolo_conf_min:=`; 0,5 na c01); `null` = checagem desligada (pilotos c00). A reconstrução o lê em vez de assumir 0,5 | ausente em manifest anterior à #66 (a reconstrução assume 0,5 e registra `config.reconstrucao.yolo_conf_min_de="padrao_protocolo"`) |
| `config.ground_truth.problema` | str | **#66:** problema do GT decidido pelo recorder antes do builder (`""` = GT valeu; senão o texto de `ground_truth: <problema>` em `motivo_invalida`) | ausente em manifest anterior à #66 (a reconstrução lê o prefixo `ground_truth: ` de `motivo_invalida`) |
| `config.vlm_pool` | lista de `{nome, api_base, model, chaves}` | `started.vlm_pool` (#38) | `null` em runs anteriores ao pool; **nunca** traz valores de chave |
| `config.amostragem` | objeto | **#89:** parâmetros efetivos de amostragem da missão: `camera_hz` e `render_hz` (do `sim.yaml`, lidos pelo recorder) + `settle_sec_padrao`, `step_deg_padrao`, `search_timeout_sec`, `max_steps`, `image_max_age_s`, `setpoint_rate_hz`, `pose_dt_max_s`, `camera_info_dt_max_s` (**#102**: tolerâncias de associação do quadro, padrões 0,1 s e 0,5 s), `espera_gt_s` (**#107**: espera, em s de simulação, do casamento quadro × GT por instância, padrão 2 s; escrito pelo gravador, fonte única `run_recorder_core`; define `casado` × `expirado`, logo instância × projeção; **#110:** o valor do gravador prevalece sobre `started.amostragem.espera_gt_s` e o agregador exige finito e ≥ 0 quando presente), `yolo_model`, `yolo_conf`, `vlm_model`, `vlm_pool` (de `started.amostragem`, preenchido pelo agente; o evento vence). A reconstrução preserva o que o manifest anterior tinha. O agregador valida tipos (`validar_aditivos`); campo desconhecido é aceito | ausente em manifest anterior à #89 (aceito) |
| `config.topico_instancias` | str | **#107:** o tópico do GT por instância que o gravador **assinou de fato** (`-p instances_topic:=` > `sim.yaml` efetivo via `cena_dinamica.topico_instancias` > padrão `/drone/camera/instances`), não o do `sim.yaml` quando diferem; `run_recorder_core` o grava, o gravador avisa no log quando cai no padrão por `sim.yaml` ilegível | ausente em run anterior à #104/#107 (aceito); `agregar_runs.py --validar` exige texto começando por `/` ou null |
| `config.yolo_confirm_vlm` | bool | `started.yolo_confirm_vlm` | `null` em run antigo |
| `config.detector` | objeto `{modelo, pesos, sha256, imgsz, conf, iou_nms, tiling, device, ultralytics_version, torch_version, treino: {dataset, seeds, commit}}` | **#114:** o detector de pessoa que a run usou, montado UMA vez por `detector_info.montar_config_detector` (via `yolo_detector.descricao_detector`) e publicado por agente e baseline em `ready`/`started.detector`; o manifest o copia de `started` (sem ele vale o de um manifest anterior, a reconstrução preserva). `pesos` = caminho relativo à raiz do projeto (nunca absoluto), `sha256` = hash dos pesos (identifica o detector; `null` = arquivo não encontrado), `tiling` = `null` (sem) ou `{linhas, colunas, sobreposicao}`, `device` = `cpu`/`0`/`auto`, `treino` = proveniência (sidecar `<pesos>.treino.json`; `{dataset, seeds, commit}` todos `null` se não informada). **`null` em run anterior à #114 e em `vlm_only`** (nenhum detector roda). O agregador (`--validar`) exige tipos e todos os campos quando presente, confere a **homogeneidade da campanha** (`sha256` igual em todas as runs válidas que usam detector; senão **aviso forte**, não reprova) e a coluna `detector` (`<modelo>@<8 primeiros hex do sha256>`) do `resumo.csv` | `null` em run anterior à #114 ou `vlm_only` |
| `config.orcamento_s` | float | param. `orcamento_s` do recorder (600 s no c01) | sempre presente nas runs novas |
| `config.tempo_base` | `"simulacao(/clock)"` \| `"parede"` \| `"indeterminado"` | `avaliar_clock` | nunca `null`; `indeterminado` torna `t_*_s` `null` e invalida a run |
| `config.sim_rate` / `config.clock` | float / `{mensagens, regressoes, congelado_s, pausa_max_s, problema}` | `/clock` observado; `problema` ∈ `""`, `regressivo`, `sem_avanco`, `congelado`, `pausa_no_meio`, `sem_telemetria` (`run_manifest.PROBLEMAS_CLOCK`; o agregador valida) | `sim_rate=null` sem `/clock` utilizável |
| `config.clock.reconstruido_sem_telemetria` | bool | **#68:** só em manifest **reconstruído** (`scripts/reconstruir_manifest.py`) sem a telemetria original do `/clock`; implica `problema="sem_telemetria"`, `tempo_base=indeterminado`, run inválida; preservado em reconstruções seguintes. **Não é** `vlm.telemetria_ausente` (sem `mission_stats`) | ausente em run gravada e em reconstrução com a telemetria |

| `config.reconstrucao` | `{script, em, config_de, clock_de, gt_problema_de, yolo_conf_min_de}` | **#75:** só em manifest **reconstruído** (`scripts/reconstruir_manifest.py`); `script` é o caminho do script, `em` o instante ISO 8601. Cada `*_de` diz de onde veio a informação (constantes `ORIGEM_*` do script): `config_de` ∈ `manifest_anterior`, `started`; `clock_de` ∈ `manifest_anterior`, `sem_telemetria`; `gt_problema_de` ∈ `manifest_anterior` (`config.ground_truth.problema`), `motivo_invalida` (manifest anterior à #66); `yolo_conf_min_de` ∈ `argumento`, `manifest_anterior`, `padrao_protocolo`. O agregador **avisa** (não reprova) em `--validar` | ausente em run como gravada pelo recorder; presente nos manifests reescritos da c01 (ex. `run_011_3`, `run_022_6`) |
| `resultado.t_primeira_deteccao_s` | float s | 1ª confirmação **elegível** (verdadeira ou FP), instante do frame (`frame_t_sim`/`frame_t_wall`), na `tempo_base` da run | `null` sem confirmação elegível ou com `tempo_base=indeterminado` |
| `resultado.t_primeira_verdadeira_s` | float s | 1ª confirmação **verdadeira** (≤ `deteccao.raio_fp_m` de pessoa estática real), mesma base | `null` sem confirmação verdadeira; **é o TTD a usar na análise**, `t_primeira_deteccao_s` pode ser de um FP |
| `resultado.t_primeira_deteccao_parede_s` | float s | idem, em tempo de parede | `null` sem confirmação elegível |
| `resultado.t_primeira_deteccao_sim_s` / `resultado.t_primeira_deteccao_sim_motivo_nulo` | float s / str \| `null` | TTD da 1ª confirmação elegível em tempo simulado (`frame_t_sim − t0_sim`) / **#56 C5:** por que o primeiro é `null` havendo confirmação elegível com `config.relogio=sim`: `frame_sem_t_sim` (frame sem `frame_t_sim`) \| `t0_sim_ausente` (run sem `t0_sim`; ramo defensivo, ver `gravacao_runs.md`) | `null` em ambos sem confirmação ou com `relogio≠sim`; `motivo_nulo=null` quando o TTD simulado existe; ausente em manifest anterior a #56. `agregar_runs.py --validar` reprova valor fora do vocabulário |
| `resultado.t_missao_sim_s` | float s | `/clock` (fim − início) | `null` sem `/clock` |
| `resultado.criterio_tempo` | str | **#50:** `ok` \| `fora_do_orcamento` (só base `simulacao(/clock)`, comparação com a duração **bruta**) \| `nao_verificavel` (`config.relogio=parede` ou `indeterminado`: o orçamento de 600 s é em segundos simulados) | presente nas runs novas |
| `resultado.sucesso_sem_tempo` | bool | **#50:** o critério de sucesso **sem** o de tempo (válida, `complete_task` ok, ≥ 1 confirmação verdadeira) | presente nas runs novas |
| `config.clock.pausa_max_s` | float s | **#50:** maior intervalo sem avanço do `/clock` **dentro** da run, valor bruto sem arredondar; **≥ 10 s** (limite inclusivo, #55 C10) = `clock.problema="pausa_no_meio"`, `tempo_base=indeterminado`, run inválida | `null`/ausente em runs antigas |
| `resultado.termino` | str | resultado (`ok`) das tools, não o nome | vocabulário: `complete_task`, `land_seguranca`, `abort_nao_confirmado`, `abort_recusado`, `falha_decolagem`, `timeout_passos`, `timeout_tempo`, `sem_tool_call`, `erro` (`run_manifest.TERMINOS`; o agregador valida). `land_seguranca` = `safe_abort` com RTL/LAND **confirmado** em `/mavros/state` (desde #63); `abort_nao_confirmado` = nenhum modo confirmado, mas ≥ 1 comando aceito pelo serviço; `abort_recusado` = nenhum aceito (recusado ou exceção do serviço) |
| `deteccao.nao_verificaveis` | int | confirmação > `raio_fp_m` em cenário **com** pedestres IRA (regra provisória #36: nem TP nem FP) | `0` no cenário sem pedestres |
| `deteccao.pessoas_animadas` | int | `people_animated_count` do GT = pedestres IRA **efetivamente compostos** no stage (#47; nunca o número pedido) | `0` sem IRA ou com IRA degradado |
| `deteccao.sem_pose_medida` / `candidatos_nao_pontuados` | int | confirmação sem pose medida / candidato sem evidência do backend previsto | `0` |
| `deteccao.confirmacoes[]` | lista `{t_s, tool, classe, dist_m, backend, conf_yolo, mission_id, frame_t_wall, frame_t_sim, evidencia}` | uma por observação positiva elegível. **#86 (aditivo):** `mission_id` (do evento da tool), `frame_t_wall`/`frame_t_sim` (carimbo do **frame** como veio da tool, sem fallback para o tempo do evento) e `evidencia` (`meta_path` da evidência **dessa** confirmação) são a chave de pareamento confirmação ↔ evidência da re-pontuação por projeção; `deteccao.evidencias` segue como lista compacta das `evidencia` não nulas, na mesma ordem | `[]`; `classe` ∈ `verdadeira`, `falso_positivo`, `nao_verificavel`, `sem_pose_medida`, `sem_ground_truth`; `dist_m=null` sem pose/GT; as quatro chaves novas `null` quando a tool não as trouxe; **ausentes** em manifest anterior a #86 (a re-pontuação usa o `status.log`); `agregar_runs.py --validar` confere o tipo (`texto`/`número`/`null`) e reprova manifest com só parte das chaves |
| `deteccao.confirmacoes[]` (campos da **confirmação estruturada, #92 / c02**) | `{posture, box, box_origem, abstain, classe_instancia, criterio_classe}` + `instancia_prim`, `iou_instancia` | **aditivos**, só quando a tool devolveu `confirmacao`. `posture` ∈ `lying`/`standing`/`unknown` (toda confirmação elegível é `lying` com `abstain=false` e `box`); `box` = `[x1,y1,x2,y2]` em pixels do quadro; `box_origem` ∈ `yolo`/`vlm` (o `perception_mode` decide só a fonte da caixa); `criterio_classe` ∈ `instancia` (a tool trouxe `instancias` = GT por frame `[{prim, classe, bbox}]`, issue #93: `classe` pela instância de maior IoU ≥ 0,5, `iou_instancia` sem arredondar; `classe_instancia` ∈ `vitima` → `verdadeira`, `pedestre`/`nenhuma` → `falso_positivo`, `empate_iou` (classes diferentes empatam no maior IoU; vítima só prevalece com IoU estritamente maior) → `nao_verificavel`, `gt_invalido`/`sem_caixa` → `sem_ground_truth`) \| `projecao` (**#96**: sem `instancias`: `classe_instancia=sem_gt_por_frame`; o pé da caixa é projetado no heightmap e a vítima mais próxima a ≤ 3 m → `verdadeira`, > 3 m → `falso_positivo`, sem projeção confiável → `nao_verificavel`; `dist_proj_m` (null se não verificável) e `motivo_projecao` (**#102:** `pose_nao_associada` / `calibracao_indisponivel` quando pose ou `CameraInfo` não são do instante do quadro — mesma base temporal e atraso ≤ tolerância —, sempre `nao_verificavel`; campos aditivos `associacao`, `calibracao` ∈ `origem`/`indisponivel`, `base_origem`, `pose_dt_s`, `camera_info_dt_s`, `motivo_associacao`); a posição do drone nunca pontua; `config.projecao_alvo` registra câmera/heightmap) \| `distancia_pose` (legado: o builder não o emite mais; o validador ainda o aceita) | ausentes em manifest da c01 (aceito); `agregar_runs.py --validar` confere vocabulário, tipos e a semântica única |
| `deteccao.abstencoes` | int | observações em que a percepção se absteve (`confirmacao.abstain`; abstenção = não confirmação) | ausente em manifest da c01 |
| `deteccao.gt_por_frame` | `{analisados, casados, perdidos, expirados}` + `reinicios` (**#112**) | **#104:** cobertura do GT por instância nos quadros **analisados** (carimbo distinto + um `perdido` por análise sem carimbo). O gravador casa cada quadro (`instancias_chave_ns` do `tool_result`) com `/drone/camera/instances` do mesmo carimbo, espera limitada de tempo de simulação (`espera_gt_s`, padrão 2 s); `casado` = instâncias do carimbo (lista vazia é válida), `expirado` = a espera esgotou sem elas, `perdido` = carimbo mais antigo que a retenção do gravador ou quadro sem carimbo; `analisados = casados + perdidos + expirados`. Quadro sem GT casado é pontuado pela projeção (`sem_gt_por_frame`). Persistido em `gt_frames.jsonl`. **#112:** `reinicios` (aditivo, fora da soma) = descartes de época do pareador (buffer de GT, pendentes e desfechos) desde o fechamento da run anterior até o fechamento desta — `started` de missão com `mission_id` diferente da anterior (ou sem `mission_id`), `started` depois de um `ready` (agente novo) ou carimbo de GT que recuou mais de 10 s; 0 numa run em gravador novo; fonte única `status_events.GT_FRAMES_REINICIOS`, contado por `pareamento_gt.PareadorGt`; a reconstrução o preserva do manifest anterior | ausente em run anterior à #104 (aceito); `agregar_runs.py --validar` confere tipos e a soma |
| `anomalias.recuo_clock` | lista de `{t_antes_s, t_depois_s}` | **#112:** cada recuo do `/clock` **dentro da run** (a mesma missão): as duas leituras do `/clock` em s de simulação absolutos (arredondadas a ms), no máximo 20 registros (`status_events.RECUO_CLOCK_MAX_REGISTROS`; a contagem total fica em `config.clock.regressoes`). Lista vazia = o gravador mediu e não houve recuo. Fonte única `status_events` (`ANOMALIAS_CAMPO`, `ANOMALIA_RECUO_CLOCK`, `RECUO_CLOCK_CAMPOS`), escrito por `RunRecorderCore.on_clock`. Não invalida a run por si (a regressão já marca `config.clock.problema = regressivo`); o recuo ENTRE missões não entra aqui: ele reinicia a época do pareamento (`gt_por_frame.reinicios`). A reconstrução preserva a lista do manifest anterior | bloco `anomalias` ausente em run anterior à #112 (aceito); `agregar_runs.py --validar` confere tipos (`t_depois_s < t_antes_s`) e marca a run com recuo como **SUSPEITA** no relatório de avisos, sem reprová-la nem excluí-la |
| `config.amostragem` (regra da confirmação) | `razao_deitada_min`, `razao_em_pe_max`, `fracao_borda`, `lado_min_norm`, `area_max_norm`, `iou_instancia_min`; **#111:** `politica_postura_sem_vlm` (`classificador` \| `qualquer_pessoa`), `altura_pe_min_m`, `extensao_deitada_min_m`, `extensao_deitada_max_m`, `camera_pitch_down_deg`; **Emenda 2 (#130):** `baseline_regra_parada` (`grade_completa` \| `primeira_deteccao`; só a `varredura_fixa`; em manifest de outra condição o validador c02 reprova a presença da chave; a ausência só vale nas 12 `varredura_fixa` pré-emenda declaradas); **Emenda 2, rodada 4 (#130):** `baseline_grade` = `{alturas_m, yaw_step_deg, pontos, pontos_percorridos}` (só a `varredura_fixa`): a grade EFETIVA (alturas na ordem da grade, passo de yaw, total de pontos; vêm do `started.amostragem`) e **quantos pontos foram percorridos** (`finished.grade_pontos_percorridos`, juntado pelo gravador em `run_manifest._campo_amostragem`; nunca preenchido com 0 por omissão). É a medida do item (iii) da Emenda 2 (quantos dos 24 pontos couberam nos 600 s). O validador `--protocolo c02`: **exige** o campo na `varredura_fixa` pós-emenda (só as 12 pré-emenda declaradas o dispensam; ausência fora delas reprova); a grade declarada tem de ser a do protocolo (24 pontos, 3/6/9 m, passo de 45°) e coerente (`pontos` = alturas distintas × yaws do passo); `pontos_percorridos` tem de ser **inteiro** (não `true`, `24.0` ou `"24"`), 0 ≤ valor ≤ `pontos`, e em run válida ≥ 1; run com `valida: false` não trava a campanha por ausência ou zero, mas valor incoerente reprova sempre; em manifest de outra condição o campo reprova. **Rodada 5:** as 12 pré-emenda **não têm** o campo e tê-lo reprova; `alturas_m` com repetição reprova; a falha de decolagem e todo aborto antes do 1º ponto saem `valida: false` por `infra` (`finished.infra`); e a `varredura_fixa` com `valida: false` (queda sem `finished`: `vlm.telemetria_ausente=true`, contadores `null`, sem `pontos_percorridos`) não reprova a campanha por AUSÊNCIA de telemetria, só por valor incoerente ou uso do VLM | **#92:** parâmetros efetivos da postura por caixa / validação da caixa do VLM / IoU, registrados pelo agente e pelo baseline em `started.amostragem`; **#111:** a política dos braços sem VLM (b classificador, a qualquer pessoa) e a geometria do classificador | ausentes em manifest anterior |
| `deteccao.candidatos[]` | lista `{t_s, tool, motivo, backend}` | positivos sem a evidência exigida (ex.: caixa YOLO sem `vlm_confirmed`) | `[]` |

**`backend`** (em `deteccao.confirmacoes[]`/`candidatos[]` e nas saídas das tools de detecção):
o que **executou**, não o configurado — `yolo` | `yolo+vlm` | `vlm` | `null` (nada rodou).
`config.perception_mode` é o **configurado**. Em `hybrid`, `yolo` sozinho com
`vlm_confirmed=false` é candidato, não confirmação.

**`confirmado_px4`** (`land`, `safe_abort`): campo do **resultado da tool** (evento
`tool_result` em `status.log`), **não** é copiado para o manifest. `ok` = comando
*aceito* pelo serviço MAVROS; `confirmado_px4` (`true`/`false`) = modo visto em
`/mavros/state` dentro do timeout de confirmação da tool; `safe_abort` traz `rtl_confirmado_px4` e
`land_confirmado_px4` (`null` se o LAND nem foi tentado porque o RTL foi confirmado). O
manifest decide `termino=land_seguranca` (RTL ou LAND **confirmado**, desde #63; antes era "aceito") ×
`abort_nao_confirmado` (≥ 1 aceito pelo serviço, nenhum confirmado: `rtl_aceito`/`land_aceito`) ×
`abort_recusado` (nenhum aceito). Para auditar a confirmação, leia `status.log`.

### Bloco `vlm` (telemetria; #33, #38)
| Campo | Tipo | Origem (`mission_stats` do agente) | Quando é `null` |
| --- | --- | --- | --- |
| `chamadas` | int | **tentativas HTTP** (sucesso, erro, timeout, resposta inválida) | `null` se faltou `mission_stats` (≠ 0 chamadas) |
| `latencias_ms` | lista de float | latência por tentativa | `[]` sem telemetria |
| `chamadas_planejamento` / `chamadas_visao` | int | laço do agente (texto) × tools que enviam imagem | `null` sem telemetria; **`yolo_only` exige `chamadas_visao=0`** |
| `latencias_planejamento_ms` / `latencias_visao_ms` | lista | idem | `[]` |
| `erros` | `{desfecho: n}` | ex.: `{"http_429": 2}` | `{}` |
| `telemetria_ausente` | bool | `true` se não houve `mission_stats` | nunca `null` |
| `backend_trocado` | bool | `true` se alguma resposta veio de backend de **fallback** (modelo ≠ protocolo) | `null` sem telemetria; `false` = só o backend principal (trocar de **chave** no mesmo modelo não conta) |
| `backend_usado` | str | nome do último backend (`primary`, `fallback_0`, ...) | `null` sem telemetria ou sem resposta |
| `modelos_usados` | lista str | modelos que responderam | `[]` |
| `trocas_chave` / `trocas_backend` | int | rotações 429/401 / trocas de provedor | `null` sem telemetria (`0` = nenhuma) |
| `chaves_usadas` | lista int | **índices** das chaves (nunca valores) | `[]` |
| `erros_por_chave` | `{"<backend>:<i>": {desfecho: n}}` | | `{}` |
| `eventos_pool` | lista | `backend_trocado`/`chave_trocada` com índices | `[]` |

- `backend_trocado=true` **não invalida** a run (`valida` segue true): a análise deve
  **excluir ou separar** (`agregar_runs.py --backend-trocado separar|excluir`).
- **Tokens e `vlm_attempts`**: `mission_stats.vlm_attempts` (por tentativa: `kind`,
  `outcome`, `ms`, `backend`, `key`, `model`) existe no evento, **não** no manifest, e o
  cliente atual **não registra tokens** (`usage`). O agregador soma
  `vlm.tokens_prompt|tokens_completion|tokens_total` **se** um recorder futuro os
  gravar; hoje imprime "tokens: nao gravados no manifest". Não estime tokens por fora.

### Ground truth e validade
- `config.cena_hash` (aditivo, #49) = sha256 do bloco `people` do `sim.yaml` + `heightmap.json`
  calculado pelo recorder; o GT só vale se o seu `cena_hash` for igual (mesma seed com cena diferente =
  GT recusado). `people.seed` é obrigatória no cenário B.
- `config.ground_truth` = `{arquivo, session_id, seed, seed_origem, seeds, cena_hash, terrain, gerado_em, problema}`
  (`run_recorder_core` + `ground_truth.proveniencia`): de qual snapshot a run foi
  pontuada. `seed_origem` ∈ `people.victims.seed` | `people.seed`. Com GT ausente,
  `session_id=""`, `seed=null`, `arquivo=""` e a run é inválida. Runs anteriores a #32 não
  têm o bloco (o agregador avisa, não reprova). O snapshot usado é copiado para
  `ground_truth.json` dentro do run.
- `yolo_conf_min` é o parâmetro ROS do recorder (`-p yolo_conf_min:=0.5`, padrão 0,5 do c01; `0.0` desliga a
  checagem) e, desde a #66, **também** o campo aditivo `config.yolo_conf_min` (`null` = desligado). Efeito: com
  `config.yolo_conf` < mínimo, ou não registrado, a run sai `valida=false` com
  `motivo_invalida="yolo_conf: ..."` (exceto `vlm_only`). Pilotos c00 com limiar menor
  usam `0.0`.
- `valida=false` + `motivo_invalida` (string, motivos separados por `; `): GT
  ausente/legado/incompleto/de outra seed-terreno-sessão (a sessão é a **ativa** do Isaac,
  publicada em `sessao_atual.json`; snapshot de boot anterior é recusado, #47), spawn
  incompleto ou **degradado no cenário B** (IRA falhou, pessoas estáticas substitutas), sequência de eventos
  incompleta, `finished.infra`, VLM indisponível (#62: `infra: vlm indisponivel (<desfecho>)`, com `<desfecho>` =
  `http_5xx`/`timeout`/`url_error`, ou `http_429`/`quarentena` quando o pool de chaves esgotou a cota, #123; o agregador a lista no grupo "re-executar" e, na c02, reprova `termino=erro` com `valida=true`), `/clock`
  regressivo/congelado/sem telemetria na reconstrução (`clock_sim: sem_telemetria`, #63), `yolo_conf`, isolamento
  violado (`yolo_only` com chamada de visão; baseline com chamada ao VLM). Excluída da
  agregação; o `--validar` lista o motivo como aviso.

### Ground truth (arquivo)
`runs/ground_truth/ground_truth_<cenario>_<seed>.json` (`<cenario>` = `world.terrain` ou
`plano`) com `session_id`, `completo`, `terrain`, `seed`, `seed_origem`, `victims[]`,
`people_static[]` (x, y, z no frame do mundo **lidos do stage**, só prims com geometria composta,
com o índice original do prim; `plano`, `geometria`; `classe` ∈ `vitima`, `pessoa_estatica`,
`pedestre_substituto`), `people_animated_count` (pedestres IRA compostos) e `spawn`
(pedidas × criadas; `pedestres_pedidos`/`pedestres_efetivos`, `degradado`,
`degradado_motivo`, `incompleto`, `diagnostico`), mais `drone_spawn` (posição **efetiva** aplicada, #48) e `drone_spawn_configurado`,
`pedestrians_spawn[]` (`pedido`, `efetivo`, `composto`, `x/y/z` = efetivo; #48) e `sessao_atual.json` no mesmo
diretório (sessão ativa do Isaac, `completo=false` até o snapshot final). **Alvos que
pontuam** (`pessoas_reais`): cenário B (`terrain` configurado) = só `victims`; cenário A
(plano) = `victims` + `people_static`. Detalhes de proveniência em `protocolo-c01.md`.

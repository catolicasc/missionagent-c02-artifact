#!/usr/bin/env python3
"""Agrega manifests de uma campanha (runs/<campanha>/run_*/manifest.json).

  agregar_runs.py runs/c01 --validar
  agregar_runs.py runs/c02_deslizamento --validar --protocolo c02   # + rotulo x modo efetivo, sem tiling, hibrido com VLM (#118)
  agregar_runs.py runs/c01 --saida artigo/results/c01 --latex --csv --figuras
  agregar_runs.py runs/c01 --baseline baseline_varredura --condicao missionagent
  agregar_runs.py runs/c01 --baseline varredura_fixa vlm_only --condicao hibrido --familia --saida out
  agregar_runs.py runs/c01 --backend-trocado excluir     # ou: separar (padrao) | incluir
  agregar_runs.py runs/c01 --relogio separar             # ou: sim (padrao) | incluir
  agregar_runs.py runs/c01 --latex --saida out --projecao runs/c01/repontuacao_projecao.csv   # + coluna "near-victim box"
  agregar_runs.py runs/c02_deslizamento --protocolo c02 --saida out --latex --csv --figuras    # plano PRE-REGISTRADO da c02 (#119)

Runs com `vlm.backend_trocado=true` (fallback de provedor declarado, nao invalidante)
sao SEPARADAS por padrao (condicao `<cond>[fallback]`); `excluir` as retira; `incluir`
as mistura (so para diagnostico).

Relogio (#50/#52): `config.relogio` e `sim` (orcamento/TTD em segundos de simulacao via /clock),
`parede` (sem /clock) ou `indeterminado`. Em `parede` o criterio de tempo nao e verificavel
(`sucesso=false`, `sucesso_sem_tempo` separado), logo SR de bases diferentes nunca se somam:
`--relogio sim` (padrao) agrega so runs `sim` e lista as excluidas; `separar` cria
`<cond>[parede]`; `incluir` mistura (so diagnostico; a saida avisa). Manifest anterior a #50 sem
`config.relogio` tem a base derivada de `config.tempo_base` (aviso); sem nenhum dos dois = `desconhecido`.
O bloco `vlm` e agregado por condicao (chamadas,
latencia, tokens se existirem, trocas de chave/backend, backend das confirmacoes).
Detector (#114): `config.detector` (modelo, pesos, sha256, imgsz, conf, NMS, tiling, dispositivo, versoes, treino) e validado em
`--validar`, que AVISA FORTE se as runs validas que usam detector (nao `vlm_only`) da campanha tem `sha256` de pesos diferentes (ou umas com
e outras sem o campo); `resumo.csv` ganha a coluna `detector` (`<modelo>@<8 primeiros hex do sha256>`). Campanha anterior a #114: so informativo.
Campos aditivos do manifest: reproduction/references/manifest-schema.md.
Manifests antigos (sem bloco `vlm`/`config.ground_truth`) continuam validos.

Estatistica (#70): unidade de analise = missao (run); bloco = seed (mesma cena nas condicoes). DP = amostral
(divisor N-1). `--baseline X... --condicao Y` imprime, por baseline, Fisher (SR), Mann-Whitney (grupos
independentes, variancia com correcao de empates) e o contraste PAREADO por seed (diferenca media Y-X, IC 95 %
bootstrap percentil de 2000 reamostragens dos pares, Wilcoxon de postos sinalizados quando N >= 6 pares) e
exporta `contrastes.csv` com --saida. `--familia` aplica Holm a todos os p listados (exploratorio).

Plano pre-registrado da c02 (#119, #120; protocolo.md §1 e erratas 3-4): `--protocolo c02` (so manifests com `config.perfil_cenario=c02`)
troca a analise exploratoria acima por contrastes pareados por seed em DUAS familias. CONFIRMATORIA (Holm FECHADA, k=4 mesmo sem dados,
alfa 0,05): H1a = SR(hibrido) >= SR(vlm_only) - 10 p.p. (nao inferioridade pareada exata incondicional, escore de Tango, margem 10 p.p.),
H1b = tentativas de visao (`vlm.chamadas_visao`) hibrido < vlm_only (Wilcoxon exato unilateral), H2 = FP hibrido < yolo_only, H3 = SR
hibrido > varredura_fixa (McNemar exato unilateral); H1 = H1a E H1b. EXPLORATORIA (S1-S7: SR, FP, TTD e abstencoes; bilaterais): p BRUTO,
rotulo `exploratoria`, SEM ajuste e SEM decisao (nunca entram no Holm). Pares incompletos saem (listados); n < 6 pares = insuficiente
(p = 1 na familia confirmatoria; sem p na exploratoria). TTD = 1a confirmacao VERDADEIRA (`resultado.t_primeira_verdadeira_s`, nunca a
elegivel); sem verdadeira ate 600 s = censurada em 600 s (tempo restrito); tabela e figura mostram so quem alcancou, com k/n. Exporta
`plano_c02.csv` (nao `contrastes.csv`). Sem a flag a saida da c01 e identica byte a byte.

Emenda 2 (#130): a `varredura_fixa` pos-emenda (percorre a grade inteira; `config.amostragem.baseline_regra_parada = grade_completa` e/ou `inicio` >=
`EMENDA2_VIGENCIA`) vira a condicao `varredura_fixa[emenda2]`, FORA de H3 e da familia k=4 (nao se mistura com a varredura pre-emenda, que continua sendo a
`varredura_fixa` do plano). O braco e determinado POSITIVAMENTE (rodada 2 da #130): a validacao c02 reprova `inicio` ausente/ilegivel/sem fuso (indeterminavel nunca
e "antes"), regra x data discordando nos dois sentidos, regra de baseline em manifest de outra condicao e regra ausente/nula em `varredura_fixa` que nao seja uma das 12
pre-emenda declaradas (`VARREDURA_PRE_EMENDA_C02`: lista fechada, `run` + `mission_id`); duas runs validas no mesmo (seed, condicao, braco) tambem reprovam. FAMILIA
CONFIRMATORIA PROPRIA k=1 (decisao de 2026-12-04, antes de qualquer missao pos-emenda): H3e2 = SR(hibrido) > SR(varredura_fixa[emenda2]) (McNemar exato unilateral,
alfa 0,05, n >= 6 pares), linha `confirmatoria_emenda2` no `plano_c02.csv`; nao entra no Holm de k=4 e nao altera H1a, H1b, H2, H3 nem S1-S7. Sem run pos-emenda a saida e
identica byte a byte.

Reescoragem exploratoria do `vlm_only` (#129): `--reescoragem-y` (exige `--saida`) grava `reescoragem_y.csv`, ANALISE SECUNDARIA fora das familias: para cada
confirmacao com `box_origem = vlm` recalcula o IoU com y1 e y2 divididos por 10 (x intacto; "reescoragem com y/10"). So LE as runs: nunca altera o
resumo, o `runs.csv` nem os testes H1-H3/S1-S7, e nao existe opcao que troque o criterio pre-registrado (IoU >= 0,5 como veio).

Projecao do alvo (#84, #85): `--projecao <repontuacao_projecao.csv>` (POR CONFIRMACAO, gerado por
`npl-drone-tracking/scripts/repontuar_projecao.py`; analise SUPLEMENTAR, o criterio do protocolo continua sendo o do manifest).
O resumo por condicao e RECOMPUTADO aqui so sobre as runs que sobram dos filtros (`--relogio`, `--backend-trocado`) e so se o CSV
tem exatamente as confirmacoes do manifest de cada uma (campanha e IDs de run conferidos; senao erro): nunca ha denominadores
de campanhas ou amostras diferentes na mesma linha. A metrica e a "fracao de caixas pontuaveis a <= raio de uma vitima" (nao e
identificacao da vitima): junta ao `tabela.tex` a coluna "Near-victim box" (k/n e %) e, com `--latex --saida`, exporta
`tabela_projecao.tex` (pontuaveis, fracao, erro de posicao, ambiguos por tipo, pes truncados).

Metricas e agregacoes: reproduction/references/metricas.md.
Sem dependencias alem da stdlib; matplotlib e opcional para --figuras.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import random
import statistics as st
import sys
from datetime import datetime
from functools import lru_cache
from pathlib import Path

OBRIG = ["campanha", "run", "seed", "valida", "inicio", "commit_tracking", "tarefa", "condicao", "resultado"]
METRICAS = {  # nome: (caminho no manifest, unidade, so_sucessos)
    "ttd_s": (("resultado", "t_primeira_deteccao_s"), "s", True),  # 1a confirmacao elegivel (pode ser FP)
    "ttd_verdadeira_s": (("resultado", "t_primeira_verdadeira_s"), "s", True),  # 1a confirmacao verdadeira
    "passos": (("resultado", "passos"), "passos", False),
    "t_missao_s": (("resultado", "t_missao_s"), "s", False),
    "distancia_m": (("trajetoria", "distancia_m"), "m", False),
    "agl_min_m": (("seguranca", "agl_min_m"), "m", False),
    "obst_min_m": (("seguranca", "obst_min_m"), "m", False),
    "colisoes": (("seguranca", "colisoes"), "n", False),
    "falsos_positivos": (("deteccao", "falsos_positivos"), "n", False),
}
# Medida da baseline pos-Emenda 2 (rodada 4 da #130): quantos pontos da grade a varredura percorreu no orcamento de 600 s. So existe em manifest que traz
# `config.amostragem.baseline_grade`; sem nenhuma run com o campo ela NAO aparece (resumo.csv, runs.csv e a saida de campanhas anteriores ficam identicos).
METRICAS_GRADE = {"grade_pontos_percorridos": (("config", "amostragem", "baseline_grade", "pontos_percorridos"), "pontos", False)}
BACKENDS_PERCEPCAO = {"yolo", "yolo+vlm", "vlm"}  # deteccao.confirmacoes[].backend (None = nada rodou)
MODOS_PERCEPCAO = {"yolo_only", "vlm_only", "hybrid"}  # config.perception_mode
# Condicao rotulada -> `config.perception_mode` que ela exige (#118; espelha o `case` de `rodar_condicao` em scripts/win/campanha.sh:
# a varredura fixa roda o baseline em yolo_only). A condicao do manifest e o rotulo; o modo e o tratamento EFETIVO.
MODO_POR_CONDICAO = {"hibrido": "hybrid", "yolo_only": "yolo_only", "vlm_only": "vlm_only", "varredura_fixa": "yolo_only"}
VLM_PRIMARIO_C02 = "gemini-2.5-flash"   # protocolo c02 §0 "Modelo VLM" (errata 5, #121)
FALLBACK_C02 = "glm-4.6v"               # fallback declarado desde a EMENDA 1 (#124; Z.ai, API OpenAI-compativel); analisado a parte: troca de backend = `[fallback]`
# Campos de `vlm` (manifest) que a baseline `varredura_fixa` NAO pode ter (#122, rodada 3): por definicao do protocolo ela nao usa o VLM, e as 12
# da c02 registram todos zerados/vazios (`chamadas: 0`, `modelos_usados: []`, `backend_trocado: false`, `backend_usado: null`...). Qualquer um
# nao-vazio/verdadeiro e sinal de que houve chamada ao VLM: a run e do braco com agente com o rotulo da baseline.
CAMPOS_USO_VLM = ("chamadas", "chamadas_planejamento", "chamadas_visao", "latencias_ms", "latencias_planejamento_ms", "latencias_visao_ms",
                  "erros", "modelos_usados", "backend_trocado", "backend_usado", "trocas_chave", "trocas_backend", "chaves_usadas",
                  "erros_por_chave", "eventos_pool")
# Contadores que ATESTAM a ausencia de uso (#122, rodadas 4 e 5): sem contador VALIDO (inteiro >= 0, `_contador_valido`) nao ha atestado. Ausente, nulo
# ou malformado (`"0"`, `[0]`, `true`, `false`, `0.0`, texto, objeto, negativo) = `nao_verificavel` (reprova no estrito, aviso forte pelo perfil),
# igual ao bloco `vlm` ausente; as 12 baselines reais trazem os tres em 0. Contador malformado NAO e prova de uso: so contador positivo valido ou
# outro campo de `CAMPOS_USO_VLM` com conteudo afirma uso.
CONTADORES_ATESTAM_AUSENCIA_VLM = ("chamadas", "chamadas_planejamento", "chamadas_visao")
FALLBACK_C02_ANTERIOR = "gpt-5-mini"    # fallback declarado ate a emenda 1 (OpenAI respondeu 429 por billing em 2026-12-04): so vale para runs iniciadas antes
# Vigencia da emenda 1 = data/hora do commit dela no tracking (protocolo.md, tabela de erratas/emendas). Run com `inicio` ANTERIOR ainda pode
# citar `FALLBACK_C02_ANTERIOR` (nao reprova a seed 1 nem as validas ja gravadas); a partir dela so `FALLBACK_C02`. `inicio` ausente, ilegivel ou
# sem fuso = nao e anterior (conservador: exige o fallback novo).
EMENDA1_VIGENCIA = "2026-12-04T09:29:00-03:00"
# EMENDA 2 (#130): a `varredura_fixa` deixa de parar na primeira confirmacao e percorre a grade inteira (24 pontos, 3/6/9 m). Muda um valor do §0/§4
# do protocolo congelado, entao e emenda (nao errata). Vigencia = data/hora a partir da qual as missoes iniciadas obedecem a regra nova; a regra
# efetiva vem tambem gravada no manifest (`config.amostragem.baseline_regra_parada`, espelha `baseline.REGRA_PARADA_*` do tracking). As 12 runs
# `varredura_fixa` pre-emenda seguem validas e sao o braco pre-emenda (a `varredura_fixa` do plano pre-registrado: H3 e S3/S6 nao mudam); as
# novas viram `varredura_fixa[emenda2]`, em linha propria (fora do plano e da familia).
EMENDA2_VIGENCIA = "2026-12-05T00:00:00-03:00"
REGRA_PARADA_GRADE_COMPLETA = "grade_completa"
REGRA_PARADA_PRIMEIRA_DETECCAO = "primeira_deteccao"
REGRAS_PARADA_BASELINE = (REGRA_PARADA_GRADE_COMPLETA, REGRA_PARADA_PRIMEIRA_DETECCAO)
SUFIXO_EMENDA2 = "[emenda2]"
# BRACO PRE-EMENDA = LISTA FECHADA (Emenda 2, item (ix); rodada 2 da #130). As 12 `varredura_fixa` validas que pararam na primeira confirmacao NAO
# trazem `config.amostragem.baseline_regra_parada` (o campo nasceu com a Emenda 2) e, por isso, "campo ausente" NAO prova que uma run e antiga: uma
# copia sem o campo e sem data verificavel entrava no braco pre-emenda e movia o H3 (11 pares, p Holm 0,000967 -> 0,0015) com `--validar` em verde.
# Politica (a mesma da Emenda 1 para `inicio`): INDETERMINAVEL NUNCA E "ANTES". Uma `varredura_fixa` da c02 so e pre-emenda se for uma destas 12
# (diretorio = `run` do manifest, `mission_id` coincidente) E tiver `inicio` com fuso anterior a vigencia; so e pos-emenda com `inicio` com fuso
# >= vigencia E regra `grade_completa`; qualquer outra coisa reprova. {diretorio da run: mission_id}.
VARREDURA_PRE_EMENDA_C02 = {
    "run_001_1": "01baa8d9c18c", "run_007_2": "4db7dd37c5a2", "run_009_3": "8eb28b58926e", "run_015_4": "6278144d1426",
    "run_019_5": "d8bde71a3a37", "run_021_6": "7494e770bb6d", "run_025_7": "d4909aafa970", "run_031_8": "194614f3fe13",
    "run_035_9": "bb9015e33d03", "run_036_10": "3367d029c4f3", "run_043_11": "1060d0af2710", "run_047_12": "47fa849f0c68",
}
# IDENTIDADE RESERVADA (Emenda 2, rodada 3 da #130): os `run` e os `mission_id` da lista fechada pertencem, em TODA a campanha, a essas 12 missoes e a
# nada mais: nem a outra condicao, nem a `varredura_fixa` pos-emenda, nem a outro diretorio. A rodada 2 so conferia a identidade no ramo "varredura_fixa
# pre-emenda"; fora dele a campanha a ignorava (12 clones relabelados como pos-emenda satisfaziam a familia H3e2 sem uma missao nova).
MISSION_IDS_PRE_EMENDA_C02 = frozenset(VARREDURA_PRE_EMENDA_C02.values())
# GRADE DA BASELINE NO MANIFEST (Emenda 2, rodada 4 da #130): `config.amostragem.baseline_grade` = {alturas_m, yaw_step_deg, pontos, pontos_percorridos} (espelha
# `baseline.descricao_grade` + `finished.grade_pontos_percorridos` do tracking). As 12 pre-emenda NAO o trazem (o campo nasceu com a rodada 4) e seguem validas;
# a `varredura_fixa` pos-emenda o EXIGE. A grade declarada tem de ser a do protocolo (§2: 24 pontos, 3/6/9 m, passo de 45 graus).
CAMPO_BASELINE_GRADE = "baseline_grade"
GRADE_PROTOCOLO_C02 = {"alturas_m": [3.0, 6.0, 9.0], "yaw_step_deg": 45.0, "pontos": 24}
PROTOCOLOS = ("c02",)   # `--protocolo`: validacoes adicionais que o protocolo congelado exige (#118)
MODOS_BACKEND_TROCADO = ("separar", "excluir", "incluir")
SUFIXO_FALLBACK = "[fallback]"
RELOGIOS = {"sim", "parede", "indeterminado"}  # config.relogio
AMOSTRAGEM_NUMEROS = ("camera_hz", "render_hz", "settle_sec_padrao", "step_deg_padrao", "search_timeout_sec", "max_steps",
                     "image_max_age_s", "setpoint_rate_hz", "yolo_conf",
                     # regra da confirmacao por instancia (#92), registrada pelo agente e pelo baseline
                     "razao_deitada_min", "razao_em_pe_max", "fracao_borda", "lado_min_norm", "area_max_norm",
                     "iou_instancia_min",
                     # classificador de postura dos bracos sem VLM (#111): limiares da geometria e inclinacao da camera usada
                     "altura_pe_min_m", "extensao_deitada_min_m", "extensao_deitada_max_m", "camera_pitch_down_deg",
                     # tolerancias de associacao do quadro x pose / CameraInfo (#102), registradas pelo agente e pelo baseline
                     "pose_dt_max_s", "camera_info_dt_max_s",
                     # espera do casamento quadro x GT por instancia, registrada pelo gravador (#107): decide casado x expirado
                     "espera_gt_s")  # config.amostragem (#89, #92, #102, #107): numero ou null
AMOSTRAGEM_TEXTOS = ("yolo_model", "vlm_model",
                     "politica_postura_sem_vlm", "baseline_regra_parada")                  # config.amostragem (#89, #111): texto
AMOSTRAGEM_NAO_NEGATIVOS = ("espera_gt_s",)                      # config.amostragem (#110): se presente, finito E >= 0 (o pareador recusa < 0)
# resultado.t_primeira_deteccao_sim_motivo_nulo (run_manifest.build_manifest, #56 C5): por que o TTD simulado e null
# quando HA confirmacao e a base e o /clock; null = nao ha o que explicar. Espelha as literais do run_manifest.
MOTIVOS_TTD_SIM_NULO = {"frame_sem_t_sim", "t0_sim_ausente"}
MODOS_RELOGIO = ("sim", "separar", "incluir")
# Prefixo do `motivo_invalida` de falha de infraestrutura do VLM (#62/#63): espelha `run_manifest.MOTIVO_INFRA_VLM`
# (teste cruzado em npl-drone-tracking/tests/test_run_manifest.py). Essas runs vao ao grupo "re-executar".
PREFIXO_INFRA_VLM = "infra: vlm indisponivel"
# `motivo_invalida` = motivos unidos por este separador; os do GT comecam por `PREFIXO_MOTIVO_GT` (espelham
# `run_manifest.SEPARADOR_MOTIVOS`/`PREFIXO_MOTIVO_GT`; teste cruzado em npl-drone-tracking/tests/test_run_manifest.py).
SEPARADOR_MOTIVOS = "; "
PREFIXO_MOTIVO_GT = "ground_truth: "
# `config.detector` (aditivo, #114): o detector que a run usou. Espelha `detector_info` do tracking (teste cruzado em
# `npl-drone-tracking/tests/test_detector_info.py`): campos, validacao e o rotulo da coluna `detector` do `resumo.csv`.
# `null`/ausente = run anterior a #114 ou `vlm_only` (nenhum detector roda).
DETECTOR_CAMPOS = ("modelo", "pesos", "sha256", "imgsz", "conf", "iou_nms", "tiling", "device", "ultralytics_version",
                   "torch_version", "treino")
DETECTOR_TILING_CAMPOS = ("linhas", "colunas", "sobreposicao")
DETECTOR_TREINO_CAMPOS = ("dataset", "seeds", "commit")
DETECTOR_SHA256_HEX = 64
# config.clock.problema (espelha `run_manifest.PROBLEMAS_CLOCK`) e resultado.termino (espelha `run_manifest.TERMINOS`)
PROBLEMAS_CLOCK = {"", "regressivo", "sem_avanco", "congelado", "pausa_no_meio", "sem_telemetria"}
TERMINOS = {"complete_task", "land_seguranca", "abort_recusado", "abort_nao_confirmado", "falha_decolagem", "timeout_passos",
            "timeout_tempo", "sem_tool_call", "erro"}


def _get(d: dict, path: tuple, default=None):
    for k in path:
        if not isinstance(d, dict) or k not in d:
            return default
        d = d[k]
    return d


def _contador_valido(v) -> bool:
    """Contador de chamadas do manifest: inteiro >= 0 (o esquema ja exige inteiro em `vlm.chamadas`). `bool`, float (`0.0`), texto, lista e objeto nao."""
    return isinstance(v, int) and not isinstance(v, bool) and v >= 0


def _num(v) -> bool:
    if not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    try:
        return math.isfinite(v)
    except OverflowError:       # inteiro gigante nao converte para float: nao e numero finito
        return False


def relogio_da_run(j: dict) -> tuple[str, str]:
    """(base de relogio, origem). origem: 'manifest' (config.relogio), 'tempo_base' (derivado, manifest
    anterior a #50; mesma regra de run_manifest.relogio_do_manifest) ou 'ausente' (-> 'desconhecido')."""
    r = _get(j, ("config", "relogio"))
    if r in RELOGIOS:
        return r, "manifest"
    tb = _get(j, ("config", "tempo_base"))
    if isinstance(tb, str) and tb:
        return ("sim" if tb == "simulacao(/clock)" else "indeterminado" if tb == "indeterminado" else "parede"), "tempo_base"
    return "desconhecido", "ausente"


def _fora_do_vocabulario(valor: object, vocabulario) -> bool:
    """Tipo antes de vocabulario (#73): lista/dict nao sao hasheaveis e nunca estao no vocabulario de textos."""
    return not isinstance(valor, str) or valor not in vocabulario


# Confirmacao estruturada por instancia (#92, c02). Espelha tool_defs (POSTURA_*, BOX_ORIGEM_*) e status_events
# (CLASSES_INSTANCIA, CRITERIO_CLASSE_*); `npl-drone-tracking/tests/test_manifest_confirmacao.py` confere as copias.
POSTURAS = {"lying", "standing", "unknown"}                      # deteccao.confirmacoes[].posture
BOX_ORIGENS = {"yolo", "vlm"}                                    # deteccao.confirmacoes[].box_origem
CLASSES_INSTANCIA = {"vitima", "pedestre", "nenhuma", "sem_gt_por_frame", "sem_caixa", "gt_invalido", "empate_iou"}
CRITERIOS_CLASSE = {"instancia", "projecao", "distancia_pose"}   # `distancia_pose` = legado (#96: o builder nao o emite mais)
CAMPOS_CONFIRMACAO_ESTRUTURADA = ("posture", "box", "box_origem", "abstain", "classe_instancia", "criterio_classe")
# Associacao do quadro (#102): como pose e CameraInfo foram casadas com a imagem. Espelha `frame_pose.ASSOCIACOES_QUADRO`,
# `status_events.MOTIVOS_PROJECAO_ASSOCIACAO` e `run_manifest.CAMPOS_ASSOCIACAO` (teste cruzado em `tests/test_agregador_associacao.py`).
ASSOCIACOES_QUADRO = {"origem", "indisponivel"}                  # deteccao.confirmacoes[].associacao / .calibracao
MOTIVOS_PROJECAO_ASSOCIACAO = {"pose_nao_associada", "calibracao_indisponivel"}   # motivo_projecao quando a associacao falha
CAMPOS_ASSOCIACAO = ("associacao", "calibracao", "base_origem", "pose_dt_s", "camera_info_dt_s", "motivo_associacao")

# Cobertura do GT por instancia nos quadros analisados (#104): `deteccao.gt_por_frame`. Espelha `status_events.GT_POR_FRAME_CAMPOS`
# (`npl-drone-tracking/tests/test_gt_pareado_gravador.py` confere a copia); analisados = casados + perdidos + expirados.
GT_POR_FRAME_CAMPOS = ("analisados", "casados", "perdidos", "expirados")
# Aditivo da #112 (espelha `status_events.GT_POR_FRAME_CAMPOS_ADITIVOS`): descartes de epoca do pareador na run; fora da soma.
GT_POR_FRAME_CAMPOS_ADITIVOS = ("reinicios",)
# `anomalias.recuo_clock` (#112): espelha `status_events.ANOMALIAS_CAMPO`/`ANOMALIA_RECUO_CLOCK`/`RECUO_CLOCK_CAMPOS`
# (`npl-drone-tracking/tests/test_recuo_clock_112.py` confere a copia). Run com recuo e SUSPEITA (aviso), nao invalida.
RECUO_CLOCK_CAMPOS = ("t_antes_s", "t_depois_s")

CHAVES_PAREAMENTO_TEXTO = ("mission_id", "evidencia")          # str | null
CHAVES_PAREAMENTO_NUMERO = ("frame_t_wall", "frame_t_sim")       # numero | null


def _validar_chaves_de_pareamento(confirmacoes: list) -> list[str]:
    """Chaves de pareamento confirmacao <-> evidencia (#86; aditivas). Todas ausentes = manifest antigo (aceito);
    tipo errado, ou so parte delas nas confirmacoes (escritor novo grava as quatro), e problema."""
    todas = CHAVES_PAREAMENTO_TEXTO + CHAVES_PAREAMENTO_NUMERO
    cs = [c for c in confirmacoes if isinstance(c, dict)]
    prob: list[str] = []
    if any(all(k not in c for k in todas) for c in cs) and any(any(k in c for k in todas) for c in cs):
        prob.append("deteccao.confirmacoes[]: chaves de pareamento so em parte das confirmacoes")
    for c in cs:
        for k in todas:
            v = c.get(k)
            if v is None:
                continue
            if (k in CHAVES_PAREAMENTO_TEXTO and not isinstance(v, str)) or (k in CHAVES_PAREAMENTO_NUMERO and not _num(v)):
                prob.append(f"deteccao.confirmacoes[].{k}: esperado {'texto' if k in CHAVES_PAREAMENTO_TEXTO else 'numero'} ou null")
                return prob
        if any(k in c for k in todas) and any(k not in c for k in todas):
            prob.append("deteccao.confirmacoes[]: confirmacao com so parte das chaves de pareamento "
                        f"({', '.join(todas)})")
            return prob
    return prob


def _caixa_valida(box) -> bool:
    """`box` = null ou [x1, y1, x2, y2] com 4 numeros e x2 > x1, y2 > y1 (pixels do quadro)."""
    if box is None:
        return True
    return (isinstance(box, list) and len(box) == 4 and all(_num(v) for v in box) and box[2] > box[0] and box[3] > box[1])


def _caixa_px_valida(box) -> bool:
    """Espelho (stdlib) de `confirmacao_instancia.caixa_px_valida` sem limites de quadro: 4 numeros finitos, x2>x1, y2>y1."""
    return _caixa_valida(box) and box is not None


def confirmacao_conta(c) -> bool:
    """Espelho de `confirmacao_instancia.confirmacao_conta` (teste cruzado em `tests/test_agregador_confirmacao.py`):
    `found` (quando o registro o traz: a lista do manifest so tem confirmacoes elegiveis e nao o grava), posture=lying,
    abstain booleano False e caixa valida. Uma confirmacao que nao conta nao pode estar em `deteccao.confirmacoes[]`."""
    if not isinstance(c, dict) or c.get("found", True) is not True:
        return False
    return c.get("posture") == "lying" and c.get("abstain") is False and _caixa_px_valida(c.get("box"))


def _validar_associacao_quadro(c: dict) -> list[str]:
    """Associacao pose/CameraInfo x quadro de UMA confirmacao estruturada (#102). Campos ausentes = manifest anterior
    (aceito); presentes exigem vocabulario/tipos certos. Regra de coerencia: `classe` verdadeira ou falso_positivo por
    PROJECAO exige pose e calibracao `origem` (mesma base temporal, dentro da tolerancia); sem isso o builder grava
    `nao_verificavel` e o motivo `pose_nao_associada`/`calibracao_indisponivel`."""
    prob: list[str] = []
    for k in ("associacao", "calibracao"):
        if c.get(k) is not None and c[k] not in ASSOCIACOES_QUADRO:
            prob.append(f"deteccao.confirmacoes[].{k}: {c[k]!r} fora de {sorted(ASSOCIACOES_QUADRO)}")
    for k in ("pose_dt_s", "camera_info_dt_s"):
        if c.get(k) is not None and not _num(c[k]):
            prob.append(f"deteccao.confirmacoes[].{k}: esperado numero ou null")
    for k in ("base_origem", "motivo_associacao"):
        if c.get(k) is not None and not isinstance(c[k], str):
            prob.append(f"deteccao.confirmacoes[].{k}: esperado texto ou null")
    if c.get("criterio_classe") == "projecao" and c.get("classe") in ("verdadeira", "falso_positivo") and (
            c.get("associacao") != "origem" or c.get("calibracao") != "origem"):
        prob.append("deteccao.confirmacoes[]: classe por projecao exige pose e calibracao associadas ao quadro "
                    "(associacao=origem e calibracao=origem); sem isso e nao_verificavel (#102)")
    if c.get("motivo_projecao") in MOTIVOS_PROJECAO_ASSOCIACAO and c.get("classe") != "nao_verificavel":
        prob.append(f"deteccao.confirmacoes[].motivo_projecao={c['motivo_projecao']!r} exige classe nao_verificavel")
    return prob


def _validar_confirmacao_estruturada(j: dict) -> list[str]:
    """Campos aditivos da confirmacao por instancia (#92): ausentes = manifest da c01 (aceito); presentes exigem
    vocabulario/tipo certos, e vem juntos (escritor novo grava os seis); `deteccao.abstencoes` inteiro >= 0."""
    cs = [c for c in (_get(j, ("deteccao", "confirmacoes"), []) or []) if isinstance(c, dict)]
    prob: list[str] = []
    com = [c for c in cs if any(k in c for k in CAMPOS_CONFIRMACAO_ESTRUTURADA)]
    if com and len(com) != len(cs):
        prob.append("deteccao.confirmacoes[]: campos da confirmacao estruturada so em parte das confirmacoes")
    for c in com:
        faltam = [k for k in CAMPOS_CONFIRMACAO_ESTRUTURADA if k not in c]
        if faltam:
            prob.append(f"deteccao.confirmacoes[]: confirmacao estruturada incompleta (faltam {', '.join(faltam)})")
            return prob
        if c["posture"] not in POSTURAS:
            prob.append(f"deteccao.confirmacoes[].posture: {c['posture']!r} fora de {sorted(POSTURAS)}")
        if c["box_origem"] not in BOX_ORIGENS:
            prob.append(f"deteccao.confirmacoes[].box_origem: {c['box_origem']!r} fora de {sorted(BOX_ORIGENS)}")
        if not _caixa_valida(c["box"]):
            prob.append("deteccao.confirmacoes[].box: esperado null ou [x1, y1, x2, y2] numerico com x2>x1, y2>y1")
        if not isinstance(c["abstain"], bool):
            prob.append("deteccao.confirmacoes[].abstain: esperado booleano")
        if c["classe_instancia"] not in CLASSES_INSTANCIA:
            prob.append(f"deteccao.confirmacoes[].classe_instancia: {c['classe_instancia']!r} fora de {sorted(CLASSES_INSTANCIA)}")
        if c["criterio_classe"] not in CRITERIOS_CLASSE:
            prob.append(f"deteccao.confirmacoes[].criterio_classe: {c['criterio_classe']!r} fora de {sorted(CRITERIOS_CLASSE)}")
        if c.get("iou_instancia") is not None and not _num(c["iou_instancia"]):
            prob.append("deteccao.confirmacoes[].iou_instancia: esperado numero ou null")
        if c.get("instancia_prim") is not None and not isinstance(c["instancia_prim"], str):
            prob.append("deteccao.confirmacoes[].instancia_prim: esperado texto ou null")
        if c.get("dist_proj_m") is not None and not _num(c["dist_proj_m"]):
            prob.append("deteccao.confirmacoes[].dist_proj_m: esperado numero ou null")
        if c.get("motivo_projecao") is not None and not isinstance(c["motivo_projecao"], str):
            prob.append("deteccao.confirmacoes[].motivo_projecao: esperado texto ou null")
        prob += _validar_associacao_quadro(c)
        if not confirmacao_conta(c):
            prob.append("deteccao.confirmacoes[]: confirmacao elegivel exige posture=lying, abstain=false e box (semantica unica da c02)")
        if prob:
            return prob
    ab = _get(j, ("deteccao", "abstencoes"))
    if ab is not None and not (isinstance(ab, int) and not isinstance(ab, bool) and ab >= 0):
        prob.append("deteccao.abstencoes: esperado inteiro >= 0 ou null")
    return prob


def _validar_gt_por_frame(j: dict) -> list[str]:
    """`deteccao.gt_por_frame` (aditivo, #104): ausente = run anterior ao casamento no gravador (aceito); presente exige
    objeto com os quatro contadores inteiros >= 0 e `analisados` = `casados` + `perdidos` + `expirados`."""
    g = _get(j, ("deteccao", "gt_por_frame"))
    if g is None:
        return []
    if not isinstance(g, dict):
        return ["deteccao.gt_por_frame: nao e objeto"]
    faltam = [k for k in GT_POR_FRAME_CAMPOS if k not in g]
    if faltam:
        return [f"deteccao.gt_por_frame: faltam {', '.join(faltam)}"]
    ruins = [k for k in GT_POR_FRAME_CAMPOS if not (isinstance(g[k], int) and not isinstance(g[k], bool) and g[k] >= 0)]
    if ruins:
        return [f"deteccao.gt_por_frame.{k}: esperado inteiro >= 0" for k in ruins]
    if g["analisados"] != g["casados"] + g["perdidos"] + g["expirados"]:
        return ["deteccao.gt_por_frame: analisados != casados + perdidos + expirados"]
    ruins = [k for k in GT_POR_FRAME_CAMPOS_ADITIVOS if k in g and not (isinstance(g[k], int) and not isinstance(g[k], bool) and g[k] >= 0)]
    return [f"deteccao.gt_por_frame.{k}: esperado inteiro >= 0" for k in ruins]


def _validar_anomalias(j: dict) -> tuple[list[str], list[str]]:
    """`anomalias` (aditivo, #112): ausente = run anterior a #112 (aceito). Presente: objeto; `recuo_clock`, se presente, e
    lista de `{t_antes_s, t_depois_s}` numericos com `t_depois_s < t_antes_s` (um recuo). Run com recuo do `/clock` DENTRO
    da missao e SUSPEITA: vira aviso (nao reprova nem invalida; a invalidez vem de `config.clock.problema`)."""
    an = j.get("anomalias")
    if an is None:
        return [], []
    if not isinstance(an, dict):
        return ["anomalias: nao e objeto"], []
    recuos = an.get("recuo_clock")
    if recuos is None:
        return [], []
    if not isinstance(recuos, list):
        return ["anomalias.recuo_clock: esperado lista"], []
    for r in recuos:
        if not (isinstance(r, dict) and all(_num(r.get(k)) for k in RECUO_CLOCK_CAMPOS) and r["t_depois_s"] < r["t_antes_s"]):
            return [f"anomalias.recuo_clock[]: esperado {{t_antes_s, t_depois_s}} numericos com t_depois_s < t_antes_s (veio {r!r})"], []
    if not recuos:
        return [], []
    quando = ", ".join(f"{r['t_antes_s']:g} -> {r['t_depois_s']:g} s" for r in recuos[:3]) + (", ..." if len(recuos) > 3 else "")
    return [], [f"SUSPEITA: /clock recuou {len(recuos)}x dentro da run ({quando}); revisar a run (pareamento GT, TTD e orcamento "
                f"dependem do relogio), nao invalida sozinha"]


def _validar_amostragem(am) -> list[str]:
    """`config.amostragem` (aditivo, #89): ausente = manifest anterior; presente exige objeto, numeros/textos nos campos
    conhecidos e `vlm_pool` lista. Campo desconhecido e aceito."""
    if am is None:
        return []
    if not isinstance(am, dict):
        return ["config.amostragem: nao e objeto"]
    prob = [f"config.amostragem.{k}: esperado numero ou null" for k in AMOSTRAGEM_NUMEROS if am.get(k) is not None and not _num(am[k])]
    prob += [f"config.amostragem.{k}: esperado texto ou null" for k in AMOSTRAGEM_TEXTOS if am.get(k) is not None and not isinstance(am[k], str)]
    prob += [f"config.amostragem.{k}: esperado numero >= 0 ou null (veio {am[k]!r})" for k in AMOSTRAGEM_NAO_NEGATIVOS
             if _num(am.get(k)) and am[k] < 0]
    if am.get("vlm_pool") is not None and not isinstance(am["vlm_pool"], list):
        prob.append("config.amostragem.vlm_pool: esperado lista ou null")
    prob += _validar_baseline_grade(am.get(CAMPO_BASELINE_GRADE))
    return prob


def _passos_de_yaw(passo: float) -> int:
    """Quantos yaws a grade do tracking gera para `passo` (multiplos do passo, arredondados a 6 casas, estritamente < 360): espelha `baseline.grade_varredura`."""
    n = 0
    while round(n * passo, 6) < 360.0:
        n += 1
    return n


def _validar_baseline_grade(g) -> list[str]:
    """`config.amostragem.baseline_grade` (aditivo, Emenda 2 rodada 4 da #130; so a varredura_fixa): ausente = run anterior ao campo (aceito aqui; o que
    EXIGE o campo e `_validar_grade_c02`). Presente: objeto com `alturas_m` (lista nao vazia de numeros > 0), `yaw_step_deg` (numero em [0,01, 360]),
    `pontos` (inteiro > 0 igual a `len(alturas distintas)` x yaws do passo) e, se houver, `pontos_percorridos` INTEIRO (nao `True`, nao `24.0`, nao `"24"`)
    com 0 <= valor <= `pontos`. Vale em qualquer campanha: um valor incoerente com a grade declarada e forja ou bug do gravador."""
    if g is None:
        return []
    if not isinstance(g, dict):
        return [f"config.amostragem.{CAMPO_BASELINE_GRADE}: nao e objeto"]
    pre, prob = f"config.amostragem.{CAMPO_BASELINE_GRADE}", []
    alt, passo, pontos, perc = g.get("alturas_m"), g.get("yaw_step_deg"), g.get("pontos"), g.get("pontos_percorridos")
    alt_ok = isinstance(alt, list) and bool(alt) and all(_num(x) and x > 0 for x in alt)
    passo_ok = _num(passo) and 0.01 <= passo <= 360.0
    pontos_ok = _inteiro(pontos) and pontos > 0
    if not alt_ok:
        prob.append(f"{pre}.alturas_m: esperado lista nao vazia de numeros > 0 (veio {alt!r})")
    elif len(set(alt)) != len(alt):
        # a grade nunca repete altura (`baseline.descricao_grade` deduplica): `[3, 3, 6, 9]` com `pontos=24` fechava a conta (`len(set)` x yaws) sem ser a grade que rodou
        prob.append(f"{pre}.alturas_m={alt!r} com altura repetida: a grade que rodou tem alturas distintas (rodada 5 da #130)")
    if not passo_ok:
        prob.append(f"{pre}.yaw_step_deg: esperado numero em [0,01, 360] (veio {passo!r})")
    if not pontos_ok:
        prob.append(f"{pre}.pontos: esperado inteiro > 0 (veio {pontos!r})")
    if alt_ok and passo_ok and pontos_ok and pontos != len(set(alt)) * _passos_de_yaw(passo):
        prob.append(f"{pre}.pontos={pontos} incoerente com a grade declarada ({len(set(alt))} altura(s) distinta(s) x {_passos_de_yaw(passo)} yaws de {passo:g} graus "
                    f"= {len(set(alt)) * _passos_de_yaw(passo)})")
    if perc is not None:
        if not _inteiro(perc) or perc < 0:
            prob.append(f"{pre}.pontos_percorridos: esperado inteiro >= 0 (veio {perc!r}, {type(perc).__name__})")
        elif pontos_ok and perc > pontos:
            prob.append(f"{pre}.pontos_percorridos={perc} maior que o total da grade ({pontos}): nao se percorre mais pontos do que a grade tem")
    return prob


def _fracao(v, aberto_em_1: bool = False) -> bool:
    return _num(v) and 0.0 <= v and (v < 1.0 if aberto_em_1 else v <= 1.0)


def _texto_ou_nulo(v) -> bool:
    return v is None or (isinstance(v, str) and bool(v.strip()))


def _inteiro_positivo(v) -> bool:
    return isinstance(v, int) and not isinstance(v, bool) and v > 0


def _validar_tiling(t) -> list[str]:
    if t is None:
        return []
    if not isinstance(t, dict) or any(k not in t for k in DETECTOR_TILING_CAMPOS):
        return [f"tiling: esperado objeto {list(DETECTOR_TILING_CAMPOS)} ou null"]
    prob = [f"tiling.{k}: esperado inteiro >= 1 (veio {t[k]!r})" for k in ("linhas", "colunas") if not _inteiro_positivo(t[k])]
    if not _fracao(t["sobreposicao"], aberto_em_1=True):
        prob.append(f"tiling.sobreposicao: esperado numero em [0, 1) (veio {t['sobreposicao']!r})")
    return prob


def _validar_treino(tr) -> list[str]:
    if not isinstance(tr, dict) or any(k not in tr for k in DETECTOR_TREINO_CAMPOS):
        return [f"treino: esperado objeto {list(DETECTOR_TREINO_CAMPOS)}"]
    prob = [f"treino.{k}: esperado texto nao vazio ou null (veio {tr[k]!r})" for k in ("dataset", "commit") if not _texto_ou_nulo(tr[k])]
    seeds = tr["seeds"]
    if seeds is not None and not (isinstance(seeds, list) and all(isinstance(s, int) and not isinstance(s, bool) for s in seeds)):
        prob.append(f"treino.seeds: esperado lista de inteiros ou null (veio {seeds!r})")
    return prob


def _validar_detector(d) -> list[str]:
    """`config.detector` (aditivo, #114): `null`/ausente = run anterior a #114 ou `vlm_only` (aceito). Presente: objeto com TODOS os
    `DETECTOR_CAMPOS` e os tipos de `detector_info.validar_config_detector` (espelhado)."""
    if d is None:
        return []
    if not isinstance(d, dict):
        return ["config.detector: esperado objeto ou null"]
    faltam = [k for k in DETECTOR_CAMPOS if k not in d]
    if faltam:
        return [f"config.detector: faltam campos {faltam}"]
    prob = [f"config.detector.{k}: esperado texto nao vazio (veio {d[k]!r})" for k in ("modelo", "pesos", "device")
            if not (isinstance(d[k], str) and d[k].strip())]
    sha = d["sha256"]
    if sha is not None and not (isinstance(sha, str) and len(sha) == DETECTOR_SHA256_HEX and set(sha) <= set("0123456789abcdef")):
        prob.append(f"config.detector.sha256: esperado {DETECTOR_SHA256_HEX} hex minusculos ou null (veio {sha!r})")
    if not _inteiro_positivo(d["imgsz"]):
        prob.append(f"config.detector.imgsz: esperado inteiro > 0 (veio {d['imgsz']!r})")
    prob += [f"config.detector.{k}: esperado numero em [0, 1] (veio {d[k]!r})" for k in ("conf", "iou_nms") if not _fracao(d[k])]
    prob += [f"config.detector.{p}" for p in _validar_tiling(d["tiling"])]
    prob += [f"config.detector.{k}: esperado texto ou null (veio {d[k]!r})" for k in ("ultralytics_version", "torch_version")
             if not _texto_ou_nulo(d[k])]
    prob += [f"config.detector.{p}" for p in _validar_treino(d["treino"])]
    return prob


def rotulo_detector(d) -> str:
    """Coluna `detector` do `resumo.csv`: `<modelo>@<8 primeiros hex do sha256>` (`sem_sha` sem hash); vazio sem `config.detector`.
    Espelha `detector_info.rotulo_detector`."""
    if not isinstance(d, dict) or not d.get("modelo"):
        return ""
    sha = d.get("sha256")
    return f"{d['modelo']}@{sha[:8] if isinstance(sha, str) and sha else 'sem_sha'}"


def detector_da_run(j: dict):
    """`config.detector` da run, ou None (ausente, null ou malformado: o validador ja o reprovou)."""
    d = _get(j, ("config", "detector"))
    return d if isinstance(d, dict) else None


def usa_detector(j: dict) -> bool:
    """A condicao da run roda o YOLO (`config.perception_mode` != `vlm_only`); sem o campo (run antiga) conta como sim."""
    return _get(j, ("config", "perception_mode")) != "vlm_only"


def homogeneidade_detector(runs: list[dict]) -> list[str]:
    """AVISOS FORTES sobre o detector da campanha (#114): todas as runs VALIDAS que usam detector (nao `vlm_only`) devem ter o MESMO
    `sha256` dos pesos (as 4 condicoes comparam o efeito do braco, nao de um detector diferente). Avisa quando (a) ha mais de um
    `sha256` (lista cada um com suas runs), (b) runs com detector e sem (mistura de runs anteriores a #114) ou (c) `sha256` ausente
    (pesos nao encontrados: o detector nao e verificavel). Campanha inteira sem `config.detector` = informativo (c01), nao forte."""
    usam = [r for r in runs if r.get("valida", True) and usa_detector(r)]
    com = [r for r in usam if detector_da_run(r)]
    avisos: list[str] = []
    if not com:
        if usam:
            avisos.append(f"sem config.detector em {len(usam)} run(s) validas (anteriores a #114): o detector nao esta rastreado no manifest")
        return avisos
    por_sha: dict = {}
    for r in com:
        por_sha.setdefault(detector_da_run(r)["sha256"], []).append(r["_dir"])
    if len(por_sha) > 1:
        partes = "; ".join(f"{(sha or 'sem sha256')[:12]}: {len(d)} run(s) ({', '.join(d[:4])}{', ...' if len(d) > 4 else ''})"
                           for sha, d in sorted(por_sha.items(), key=lambda kv: str(kv[0])))
        avisos.append(f"AVISO FORTE: detector HETEROGENEO na campanha ({len(por_sha)} sha256 de pesos diferentes: {partes}); "
                      f"as condicoes nao comparam o mesmo detector")
    elif None in por_sha:
        avisos.append(f"AVISO FORTE: pesos do detector sem sha256 em {len(por_sha[None])} run(s) (arquivo nao encontrado): detector nao verificavel")
    sem = [r["_dir"] for r in usam if not detector_da_run(r)]
    if sem:
        avisos.append(f"AVISO FORTE: {len(sem)} run(s) valida(s) sem config.detector junto de {len(com)} com ele "
                      f"(mistura de manifests anteriores a #114): {', '.join(sem[:6])}{', ...' if len(sem) > 6 else ''}")
    return avisos


def validar_aditivos(j: dict) -> tuple[list[str], list[str]]:
    """(problemas, avisos) dos campos aditivos. Ausente e sempre aceito (manifest antigo);
    so tipo/vocabulario errado e problema. Avisos nao reprovam a validacao."""
    prob: list[str] = []
    av: list[str] = []
    vlm = j.get("vlm")
    if vlm is None:
        av.append("sem bloco vlm (manifest antigo)")
    elif not isinstance(vlm, dict):
        prob.append("vlm: nao e objeto")
    else:
        if vlm.get("chamadas") is not None and not (isinstance(vlm["chamadas"], int) and not isinstance(vlm["chamadas"], bool)):
            prob.append("vlm.chamadas: esperado inteiro ou null")
        if vlm.get("backend_trocado") not in (True, False, None):
            prob.append("vlm.backend_trocado: esperado booleano ou null")
        lat = vlm.get("latencias_ms", [])
        if not isinstance(lat, list) or not all(_num(x) for x in lat):
            prob.append("vlm.latencias_ms: esperado lista de numeros")
        for k in ("tokens_prompt", "tokens_completion", "tokens_total"):
            if vlm.get(k) is not None and not _num(vlm[k]):
                prob.append(f"vlm.{k}: esperado numero ou null")
        if vlm.get("backend_trocado") is True:
            av.append(f"backend_trocado=true (backend_usado={vlm.get('backend_usado')!r}): separar/excluir da analise")
        if vlm.get("telemetria_ausente"):
            av.append("vlm.telemetria_ausente=true (sem mission_stats)")
    prob += _validar_amostragem(_get(j, ("config", "amostragem")))
    prob += _validar_detector(_get(j, ("config", "detector")))   # ausente/null = anterior a #114 ou vlm_only (aceito)
    topico = _get(j, ("config", "topico_instancias"))   # ausente = anterior a #104 (aceito); presente = o topico ASSINADO (#107)
    if topico is not None and not (isinstance(topico, str) and topico.startswith("/")):
        prob.append("config.topico_instancias: esperado texto com nome de topico absoluto ('/...') ou null")
    modo = _get(j, ("config", "perception_mode"))
    if modo not in (None, "") and modo not in MODOS_PERCEPCAO:
        prob.append(f"config.perception_mode: {modo!r} fora de {sorted(MODOS_PERCEPCAO)}")
    for c in _get(j, ("deteccao", "confirmacoes"), []) or []:
        b = c.get("backend") if isinstance(c, dict) else None
        if b is not None and b not in BACKENDS_PERCEPCAO:
            prob.append(f"deteccao.confirmacoes[].backend: {b!r} fora de {sorted(BACKENDS_PERCEPCAO)}")
            break
    prob += _validar_chaves_de_pareamento(_get(j, ("deteccao", "confirmacoes"), []) or [])
    prob += _validar_confirmacao_estruturada(j)
    prob += _validar_gt_por_frame(j)
    prob_an, av_an = _validar_anomalias(j)
    prob += prob_an
    av += av_an
    tv = _get(j, ("resultado", "t_primeira_verdadeira_s"))
    if tv is not None and not _num(tv):
        prob.append("resultado.t_primeira_verdadeira_s: esperado numero ou null")
    motivo_ttd = _get(j, ("resultado", "t_primeira_deteccao_sim_motivo_nulo"))  # ausente = manifest anterior a #56
    if motivo_ttd is not None:
        if _fora_do_vocabulario(motivo_ttd, MOTIVOS_TTD_SIM_NULO):
            prob.append(f"resultado.t_primeira_deteccao_sim_motivo_nulo: {motivo_ttd!r} fora de "
                        f"{sorted(MOTIVOS_TTD_SIM_NULO)} ou null")
        elif _get(j, ("resultado", "t_primeira_deteccao_sim_s")) is not None:
            prob.append("resultado.t_primeira_deteccao_sim_motivo_nulo preenchido com t_primeira_deteccao_sim_s "
                        "nao nulo (o motivo so existe quando o TTD simulado e null)")
    relog = _get(j, ("config", "relogio"))
    if relog is not None and _fora_do_vocabulario(relog, RELOGIOS):
        prob.append(f"config.relogio: {relog!r} fora de {sorted(RELOGIOS)}")
    elif relog is None:
        if "criterio_tempo" in (j.get("resultado") or {}):  # schema atual (#50): o campo e obrigatorio
            prob.append("config.relogio ausente em manifest com resultado.criterio_tempo (schema atual, #50)")
        else:
            base, origem = relogio_da_run(j)
            av.append(f"sem config.relogio (anterior a #50): base {base!r}"
                      + (" derivada de config.tempo_base" if origem == "tempo_base" else ""))
    if relog in RELOGIOS and relog != "sim":
        av.append(f"config.relogio={relog}: criterio de tempo nao verificavel (sucesso_sem_tempo="
                  f"{_get(j, ('resultado', 'sucesso_sem_tempo'))}); excluida da agregacao por padrao (--relogio sim)")
    gt = _get(j, ("config", "ground_truth"))
    if gt is None:
        av.append("sem config.ground_truth (run anterior a #32: GT sem sessao)")
    elif not isinstance(gt, dict):
        prob.append("config.ground_truth: nao e objeto")
    elif not gt.get("session_id"):
        av.append("config.ground_truth.session_id vazio (GT legado/incompleto)")
    problema_gt = gt.get("problema") if isinstance(gt, dict) else None  # #66; ausente = manifest anterior
    if problema_gt is not None:
        if not isinstance(problema_gt, str):
            prob.append("config.ground_truth.problema: esperado texto (\"\" se o GT valeu)")
        elif problema_gt and (j.get("valida", True) or f"{PREFIXO_MOTIVO_GT}{problema_gt}" not in str(j.get("motivo_invalida") or "")):
            prob.append("config.ground_truth.problema preenchido sem a run invalida por ele "
                        "(esperado `ground_truth: <problema>` em motivo_invalida e valida=false)")
    clock = _get(j, ("config", "clock"))
    if isinstance(clock, dict):
        if _fora_do_vocabulario(clock.get("problema", ""), PROBLEMAS_CLOCK):
            prob.append(f"config.clock.problema: {clock.get('problema')!r} fora de {sorted(PROBLEMAS_CLOCK)}")
        recon = clock.get("reconstruido_sem_telemetria")  # #68; ausente = run gravada ou reconstruida com telemetria
        if recon is not None and not isinstance(recon, bool):
            prob.append("config.clock.reconstruido_sem_telemetria: esperado bool")
    termino = _get(j, ("resultado", "termino"))
    if termino is not None and _fora_do_vocabulario(termino, TERMINOS):
        prob.append(f"resultado.termino: {termino!r} fora de {sorted(TERMINOS)}")
    piso = _get(j, ("config", "yolo_conf_min"))  # #66; null = checagem desligada (pilotos); ausente = anterior
    if piso is not None and not (_num(piso) and piso >= 0):
        prob.append("config.yolo_conf_min: esperado numero >= 0 ou null")
    if not j.get("valida", True) and j.get("motivo_invalida"):
        av.append(f"invalida: {j['motivo_invalida']}")
    return prob, av


def _anterior_a_emenda1(inicio: object) -> bool:
    """`inicio` ISO 8601 (com fuso) < `EMENDA1_VIGENCIA`. Ausente, ilegivel ou sem fuso -> False."""
    try:
        t = datetime.fromisoformat(str(inicio).replace("Z", "+00:00"))
    except ValueError:
        return False
    return t.tzinfo is not None and t < datetime.fromisoformat(EMENDA1_VIGENCIA)


def _instante_absoluto(inicio: object) -> datetime | None:
    """`inicio` ISO 8601 COM fuso como instante absoluto. Ausente, nao textual, ilegivel ou SEM fuso -> None (indeterminavel; nao e um instante)."""
    if not isinstance(inicio, str):
        return None
    try:
        t = datetime.fromisoformat(inicio.replace("Z", "+00:00"))
    except ValueError:
        return None
    return t if t.tzinfo is not None else None


def _inicio_desde(inicio: object, vigencia: str) -> bool:
    """`inicio` ISO 8601 (com fuso) >= `vigencia`. ATENCAO: False NAO quer dizer "anterior": e o mesmo False para data anterior e para data
    indeterminavel (ausente, ilegivel, sem fuso). Quem classifica o braco da Emenda 2 usa `_instante_absoluto` (tres estados); isto so responde "posterior e verificavel"."""
    t = _instante_absoluto(inicio)
    return t is not None and t >= datetime.fromisoformat(vigencia)


def regra_parada_baseline(j: dict):
    """`config.amostragem.baseline_regra_parada` (Emenda 2; None = ausente ou nula)."""
    am = _get(j, ("config", "amostragem"))
    return am.get("baseline_regra_parada") if isinstance(am, dict) else None


def varredura_emenda2(j: dict) -> bool:
    """A run e da `varredura_fixa` pos-Emenda 2: percorreu a grade inteira (regra gravada `grade_completa`) ou comecou na/apos a vigencia. Os dois
    sinais discordarem e problema de validacao (`_validar_emenda2_c02`); aqui, qualquer um basta para NAO misturar a run com a pre-emenda."""
    if j.get("condicao") != "varredura_fixa" or _get(j, ("config", "perfil_cenario")) != "c02":
        return False
    return regra_parada_baseline(j) == REGRA_PARADA_GRADE_COMPLETA or _inicio_desde(j.get("inicio"), EMENDA2_VIGENCIA)


def _identidade_pre_emenda(j: dict, nome_dir: str | None) -> str:
    """"" se a run e uma das 12 `varredura_fixa` pre-emenda declaradas (`VARREDURA_PRE_EMENDA_C02`): o `run` do manifest esta na lista, o `mission_id`
    e o declarado e, quando se conhece o diretorio onde ela esta (`carregar`), ele e o proprio `run` (uma COPIA do manifest em outro diretorio nao herda
    a identidade). Senao, o motivo."""
    run, mid = j.get("run"), j.get("mission_id")
    if not isinstance(run, str) or run not in VARREDURA_PRE_EMENDA_C02:
        return f"run={run!r} nao esta entre as 12 declaradas"
    if mid != VARREDURA_PRE_EMENDA_C02[run]:
        return f"mission_id={mid!r} difere do declarado para {run}"
    if nome_dir is not None and nome_dir != run:
        return f"o manifest de {run} esta no diretorio {nome_dir!r} (copia)"
    return ""


def _validar_emenda2_c02(j: dict, prob: list[str], nome_dir: str | None = None) -> None:
    """Emenda 2 (#130), so `varredura_fixa` da c02: o braco (pre ou pos-emenda) tem de ser POSITIVAMENTE determinado; o que nao for, reprova.
    (i) regra gravada desconhecida; (ii) `inicio` ausente, ilegivel ou sem fuso: braco indeterminavel, e indeterminavel nunca e "antes"; (iii) `inicio`
    >= vigencia SEM `grade_completa` (a regra velha depois da emenda: o codigo antigo rodou, ou o campo faltou); (iv) `grade_completa` ANTES da
    vigencia (a regra nova antes da data declarada); (v) `inicio` anterior a vigencia com regra ausente, nula ou `primeira_deteccao` numa run que NAO e
    uma das 12 pre-emenda declaradas (`VARREDURA_PRE_EMENDA_C02`: ausencia de campo nunca prova que a run e antiga). As 12 pre-emenda passam."""
    regra = regra_parada_baseline(j)
    if regra is not None and regra not in REGRAS_PARADA_BASELINE:
        prob.append(f"c02: config.amostragem.baseline_regra_parada={regra!r} (esperado {' | '.join(REGRAS_PARADA_BASELINE)})")
        return
    t = _instante_absoluto(j.get("inicio"))
    if t is None:
        prob.append(f"c02: varredura_fixa com inicio ausente, ilegivel ou sem fuso (inicio={j.get('inicio')!r}): o braco da Emenda 2 "
                    f"(vigencia {EMENDA2_VIGENCIA}) e indeterminavel, e indeterminavel nunca e anterior")
        return
    posterior = t >= datetime.fromisoformat(EMENDA2_VIGENCIA)
    if posterior and regra != REGRA_PARADA_GRADE_COMPLETA:
        prob.append(f"c02: varredura_fixa iniciada na/apos a vigencia da Emenda 2 ({EMENDA2_VIGENCIA}) exige "
                    f"config.amostragem.baseline_regra_parada={REGRA_PARADA_GRADE_COMPLETA!r} (veio {regra!r})")
    elif regra == REGRA_PARADA_GRADE_COMPLETA and not posterior:
        prob.append(f"c02: varredura_fixa com baseline_regra_parada={REGRA_PARADA_GRADE_COMPLETA!r} iniciada ANTES da vigencia da Emenda 2 "
                    f"({EMENDA2_VIGENCIA}; inicio={j.get('inicio')!r}): a regra nova antes da data declarada")
    elif not posterior:
        motivo = _identidade_pre_emenda(j, nome_dir)
        if motivo:
            prob.append(f"c02: varredura_fixa iniciada antes da vigencia da Emenda 2 ({EMENDA2_VIGENCIA}) com baseline_regra_parada={regra!r} "
                        f"e FORA das 12 runs pre-emenda declaradas ({motivo}): so essas 12 sao o braco pre-emenda; ausencia da regra nao prova "
                        f"que a run e antiga")
    # rodada 4: a grade efetiva e os pontos percorridos. Dispensa o campo SO quem e, positivamente, uma das 12 pre-emenda (mesmo criterio de identidade
    # da rodada 3); qualquer outra `varredura_fixa` o exige, e um clone de run pre-emenda rotulado pos-emenda nao o tem.
    pre_emenda_declarada = (not posterior) and regra != REGRA_PARADA_GRADE_COMPLETA and not _identidade_pre_emenda(j, nome_dir)
    _validar_grade_c02(j, prob, exigir=not pre_emenda_declarada)


def _inteiro(v: object) -> bool:
    """Inteiro de verdade: `True` (bool) e `1.0` (float) nao sao, e `"1"` (texto) tambem nao."""
    return isinstance(v, int) and not isinstance(v, bool)


def _validar_grade_c02(j: dict, prob: list[str], exigir: bool) -> None:
    """GRADE DA BASELINE (Emenda 2, rodada 4 da #130), so `varredura_fixa` da c02. `exigir` = a run NAO e uma das 12 pre-emenda declaradas (identidade
    + `inicio` anterior a vigencia + regra nao `grade_completa`): so essas 12 podem nao ter o campo; ausencia em qualquer outra reprova (um clone de run
    pre-emenda tem o campo ausente, e um valor forjado tem de ser coerente com a grade). Presente, a grade declarada tem de ser a do protocolo
    (`GRADE_PROTOCOLO_C02`) e `pontos_percorridos`, em run VALIDA, tem de existir e ser >= 1 (zero ponto = a varredura nao rodou: invalidar e re-executar).
    Run com `valida == false` nao entra na analise: nela o campo ausente ou zero nao reprova a campanha (o que vier tem de ser coerente: `_validar_baseline_grade`).
    Rodada 5: as 12 pre-emenda (`exigir=False`) sao anteriores ao campo e NAO o tem; ter o campo nelas (valido ou nulo) reprova (injecao em `runs.csv`/`resumo.csv`)."""
    am = _get(j, ("config", "amostragem"))
    g = am.get(CAMPO_BASELINE_GRADE) if isinstance(am, dict) else None
    onde = f"config.amostragem.{CAMPO_BASELINE_GRADE}"
    invalida = j.get("valida") is False
    if not exigir:
        # as 12 pre-emenda sao anteriores ao campo (rodada 4): NAO o tem, e te-lo (valido, nulo ou o que for) e injecao: poluiria `runs.csv` e `resumo.csv` da
        # `varredura_fixa` com pontos percorridos de uma run que parou no passo 1, sem tocar o `plano_c02` (rodada 5 da #130)
        if isinstance(am, dict) and CAMPO_BASELINE_GRADE in am:
            prob.append(f"c02: {onde}={g!r} numa das 12 varredura_fixa pre-emenda declaradas: elas sao anteriores ao campo e nao o tem (ter o campo, "
                        f"valido ou nulo, e injecao)")
        return
    if g is None:
        if not invalida:
            prob.append(f"c02: varredura_fixa pos-Emenda 2 sem {onde}: o manifest tem de dizer a grade efetiva e quantos pontos foram percorridos (so as 12 runs "
                        f"pre-emenda declaradas dispensam o campo; ausencia fora delas e forja ou gravador anterior a rodada 4)")
        return
    if not isinstance(g, dict):
        return       # `validar_aditivos` ja reprova o tipo
    declarada = {k: g.get(k) for k in GRADE_PROTOCOLO_C02}
    if declarada != GRADE_PROTOCOLO_C02:
        prob.append(f"c02: {onde}={declarada!r} difere da grade do protocolo {GRADE_PROTOCOLO_C02!r} (§2: 24 pontos, 3/6/9 m, passo de 45 graus)")
    perc = g.get("pontos_percorridos")
    if perc is None:
        if not invalida:
            prob.append(f"c02: {onde}.pontos_percorridos ausente numa run valida: sem ele o artigo nao tem quantos pontos da grade a varredura percorreu")
    elif _inteiro(perc) and perc == 0 and not invalida:
        prob.append(f"c02: {onde}.pontos_percorridos=0 numa run valida: uma varredura valida percorre ao menos um ponto (sem nenhum, a missao nao rodou: "
                    f"invalidar e re-executar)")


def _validar_tipos_pareamento_c02(j: dict, prob: list[str]) -> None:
    """TIPOS dos campos que o pareamento por seed e a pontuacao leem (Emenda 2, rodada 3 da #130; valem em TODA condicao e dos DOIS lados da vigencia).
    A rodada 2 comparava `seed` por igualdade de Python, e `"1"` != `1` tirava uma run copiada da rede de duplicatas e do pareamento; `valida` textual
    (`"false"`) e verdadeiro para o agregador; `sucesso` fora de booleano pontua 0 em silencio. Chave ausente nao e problema aqui (o `carregar` exige
    `seed`, `valida` e `resultado.sucesso`; os contadores faltam em manifest anterior ao campo); chave PRESENTE com o tipo errado e."""
    for campo, ok, esperado in (("seed", _inteiro, "inteiro"), ("valida", lambda v: isinstance(v, bool), "booleano"),
                                ("condicao", lambda v: isinstance(v, str), "texto")):
        if campo in j and not ok(j[campo]):
            prob.append(f"c02: {campo}={j[campo]!r} ({type(j[campo]).__name__}): esperado {esperado} (o pareamento por seed e o filtro de validas "
                        f"comparam o valor exato: '1' nao e 1)")
    res = j.get("resultado")
    if isinstance(res, dict) and "sucesso" in res and not isinstance(res["sucesso"], bool):
        prob.append(f"c02: resultado.sucesso={res['sucesso']!r} ({type(res['sucesso']).__name__}): esperado booleano")
    # `vlm.chamadas_visao` da `varredura_fixa` fica de fora: la ele e um dos tres contadores que ATESTAM a ausencia de uso do VLM, e o malformado ja tem regra
    # propria (`_validar_sem_vlm_c02`: "nao verificavel", nunca prova de uso; so aviso pelo perfil). Nos bracos com agente ele e a metrica `visao` do pareamento.
    campos = [("resultado", "t_primeira_verdadeira_s"), ("deteccao", "falsos_positivos"), ("deteccao", "abstencoes")]
    if j.get("condicao") != "varredura_fixa":
        campos.append(("vlm", "chamadas_visao"))
    for caminho in campos:
        x = _get(j, caminho)
        if x is not None and not _num(x):
            prob.append(f"c02: {'.'.join(caminho)}={x!r} ({type(x).__name__}): esperado numero finito ou null (a metrica sairia do pareamento em silencio)")


def _validar_identidade_c02(j: dict, nome_dir: str, prob: list[str]) -> None:
    """IDENTIDADE da run na c02 (Emenda 2, rodada 3 da #130), em TODA condicao e dos DOIS lados da vigencia. (i) `run` e texto IGUAL ao nome do
    diretorio (um manifest copiado ou renomeado leva o `run` da original); (ii) `mission_id` e texto nao vazio (ausente, nulo ou nao textual reprova);
    (iii) a identidade das 12 `varredura_fixa` pre-emenda (`run` ou `mission_id` de `VARREDURA_PRE_EMENDA_C02`, ou diretorio com esse nome) so existe
    NELAS: `varredura_fixa`, diretorio = `run`, `mission_id` declarado e `inicio` determinado e ANTERIOR a vigencia. Aquelas 12 sao pre-emenda por
    definicao; a identidade delas do outro lado da vigencia (ou em outra condicao) e relabel de dado velho. A unicidade do `mission_id` na campanha
    inteira e conferida no `carregar` (`mission_ids_repetidos_c02`)."""
    run, mid, cond = j.get("run"), j.get("mission_id"), j.get("condicao")
    if not isinstance(run, str) or not run:
        prob.append(f"c02: run={run!r}: esperado texto igual ao nome do diretorio ({nome_dir!r})")
    elif run != nome_dir:
        prob.append(f"c02: run={run!r} difere do diretorio {nome_dir!r}: o manifest foi copiado ou renomeado (o diretorio e a identidade da run)")
    if not (isinstance(mid, str) and mid.strip()):
        prob.append(f"c02: mission_id={mid!r}: esperado texto nao vazio (ausente, nulo ou nao textual: a missao nao tem identidade)")
    reservada = (isinstance(run, str) and run in VARREDURA_PRE_EMENDA_C02) or nome_dir in VARREDURA_PRE_EMENDA_C02 \
        or (isinstance(mid, str) and mid in MISSION_IDS_PRE_EMENDA_C02)
    if not reservada:
        return
    motivo = _identidade_pre_emenda(j, nome_dir)
    if not motivo and cond != "varredura_fixa":
        motivo = f"condicao {cond!r}, nao varredura_fixa"
    if not motivo:
        t = _instante_absoluto(j.get("inicio"))
        if t is None or t >= datetime.fromisoformat(EMENDA2_VIGENCIA):
            motivo = f"inicio={j.get('inicio')!r} indeterminavel ou na/apos a vigencia {EMENDA2_VIGENCIA}"
    if motivo:
        prob.append(f"c02: identidade RESERVADA das 12 varredura_fixa pre-emenda (run={run!r}, mission_id={mid!r}) fora do seu lugar ({motivo}): essas 12 "
                    f"sao pre-emenda por definicao e a identidade delas nao existe em outra condicao, em outro diretorio nem depois da vigencia")


def avisar_emenda2(nomes: list[str]) -> None:
    """Uma linha na saida quando ha varredura_fixa pos-Emenda 2 (sem elas, nada e impresso: a saida da c02 pre-emenda fica identica)."""
    if nomes:
        print(f"  Emenda 2 (#130): {len(nomes)} run(s) da varredura_fixa pos-emenda separadas em 'varredura_fixa{SUFIXO_EMENDA2}' "
              f"(fora de H3 e da familia k=4; so entram na familia propria H3e2, k=1; nao se misturam com a varredura pre-emenda): {nomes}")


def separar_emenda2(runs: list[dict]) -> tuple[list[dict], list[str]]:
    """Emenda 2: as `varredura_fixa` pos-emenda saem da condicao `varredura_fixa` e viram `varredura_fixa[emenda2]` (fora do plano e da
    familia; analise descritiva a parte). Retorna (runs, nomes das separadas). Sem run pos-emenda devolve a MESMA lista, intocada."""
    nomes = [r["_dir"] for r in runs if varredura_emenda2(r)]
    if not nomes:
        return runs, []
    return [({**r, "condicao": r["condicao"] + SUFIXO_EMENDA2} if varredura_emenda2(r) else r) for r in runs], nomes


def fallbacks_aceitos_c02(j: dict) -> tuple[str, ...]:
    """Fallbacks declarados que o protocolo aceita NESTA run: `FALLBACK_C02`; `gpt-5-mini` so se a run comecou antes da emenda 1 (#124)."""
    return (FALLBACK_C02, FALLBACK_C02_ANTERIOR) if _anterior_a_emenda1(j.get("inicio")) else (FALLBACK_C02,)


def _validar_sem_vlm_c02(j: dict, nao_verificavel, prob: list[str]) -> None:
    """`varredura_fixa` (baseline sem agente) nao usa o VLM (#122, rodada 3). O rotulo escolhe a regra (o modo nao distingue: `varredura_fixa` e
    `yolo_only` tem o mesmo `perception_mode`); sem este conferir o inverso, uma run COM agente rotulada `varredura_fixa` escapava de toda a validacao do
    VLM (modelo, troca de backend, corpo). Reprova quando a telemetria `vlm` mostra qualquer uso (`CAMPOS_USO_VLM`); bloco `vlm` ausente ou
    `telemetria_ausente` = `nao_verificavel` (nao ha como afirmar que o VLM nao foi chamado). Rodada 4: o mesmo vale para contador que atesta a ausencia
    de uso (`CONTADORES_ATESTAM_AUSENCIA_VLM`) ausente, nulo ou malformado: `vlm={}` e `vlm={"chamadas": null}` nao atestam nada. Evidencia de uso
    reprova sempre, com ou sem contador. Rodada 5: contador MALFORMADO (`_contador_valido` falso: `"0"`, `[0]`, `true`, `0.0`, texto, objeto) e
    "nao verificavel", nunca prova de uso: fica FORA de `usos`, que so cita contador positivo valido e os demais campos de `CAMPOS_USO_VLM`; a
    mensagem de uso afirma o que existe (evidencia), a de contador malformado diz que nao ha como verificar.
    Rodada 5 da #130: run com `valida == false` NAO entra na analise (nem em `resumo.csv`, nem em `plano_c02.csv`), entao nela a AUSENCIA de telemetria
    (bloco `vlm` ausente, contador ausente ou nulo, `telemetria_ausente=true`) nao reprova a campanha: e o que o gravador escreve quando a baseline cai sem
    `finished` (kill, crash, `timeout 1800`: sem `mission_stats`, `telemetria_ausente=true`, contadores `null`), e exigir a prova ali bloqueava a exportacao de
    TODA a campanha por causa de uma run descartada (o mesmo principio da grade, `_validar_grade_c02`). O que NAO se isenta: valor incoerente (contador textual,
    booleano, float ou negativo; `telemetria_ausente` nao booleano; bloco `vlm` que nao e objeto) e qualquer evidencia de uso do VLM reprovam em run invalida tambem."""
    invalida = j.get("valida") is False
    vlm = j.get("vlm")
    if not isinstance(vlm, dict):
        if not (invalida and vlm is None):     # run invalida SEM bloco `vlm` (None): telemetria inexistente, descartada; qualquer outro tipo e valor incoerente
            nao_verificavel("c02: bloco vlm ausente numa varredura_fixa (nao e verificavel que a baseline nao chamou o VLM)")
        return
    ausente = vlm.get("telemetria_ausente")
    if invalida and ausente is not None and not isinstance(ausente, bool):
        nao_verificavel(f"c02: vlm.telemetria_ausente={ausente!r} ({type(ausente).__name__}) numa varredura_fixa invalida: esperado booleano (valor incoerente)")
    elif ausente and not invalida:
        nao_verificavel("c02: vlm.telemetria_ausente=true numa varredura_fixa (sem mission_stats: nao e verificavel que a baseline nao chamou o VLM)")
    sem_contador = [c for c in CONTADORES_ATESTAM_AUSENCIA_VLM if not _contador_valido(vlm.get(c))]
    # run invalida: contador AUSENTE ou NULO e ausencia de telemetria (isento); o que veio e nao e inteiro >= 0 e valor incoerente (reprova)
    a_reprovar = [c for c in sem_contador if not invalida or vlm.get(c) is not None]
    if a_reprovar:
        nao_verificavel(f"c02: vlm.{', vlm.'.join(a_reprovar)} ausente, nulo ou malformado (esperado inteiro >= 0) numa varredura_fixa: contador "
                        f"nao verificavel (sem contador valido nao ha atestado de que a baseline nao chamou o VLM)")
    usos = [f"vlm.{c}={vlm[c]!r}" for c in CAMPOS_USO_VLM if vlm.get(c) and c not in sem_contador]   # contador malformado nao e prova de uso
    if usos:
        prob.append(f"c02: varredura_fixa com uso do VLM ({', '.join(usos)}): a baseline nao usa o VLM; run de braco com agente rotulada como baseline")


def _validar_vlm_c02(j: dict, nao_verificavel, prob: list[str]) -> None:
    """VLM do protocolo da c02 (errata 5, #121; errata 7, #122) nos bracos com agente (`hibrido`, `yolo_only`, `vlm_only`; `varredura_fixa` segue `_validar_sem_vlm_c02`): `config.amostragem.vlm_model` tem de ser o
    primario do protocolo (`VLM_PRIMARIO_C02`); ausente = `nao_verificavel`. Se o manifest registra o pool (`config.amostragem.vlm_pool`), o
    backend `primary` e o primario e todo outro e o fallback declarado (`fallbacks_aceitos_c02`: `FALLBACK_C02`; o anterior so em run iniciada antes da emenda 1). `config.vlm_model` (gravador) e os
    `vlm.modelos_usados` tambem so podem citar os dois modelos do protocolo (o fallback so entra como troca registrada de backend)."""
    modelo = _get(j, ("config", "amostragem", "vlm_model"))
    if modelo in (None, ""):
        nao_verificavel("c02: config.amostragem.vlm_model ausente num braco com VLM (o modelo efetivo nao e verificavel)")
    elif modelo != VLM_PRIMARIO_C02:
        prob.append(f"c02: config.amostragem.vlm_model={modelo!r} (o protocolo fixa o VLM primario {VLM_PRIMARIO_C02!r})")
    grava = _get(j, ("config", "vlm_model"))
    if grava not in (None, "") and grava != VLM_PRIMARIO_C02:
        prob.append(f"c02: config.vlm_model={grava!r} (o protocolo fixa o VLM primario {VLM_PRIMARIO_C02!r})")
    pool = _get(j, ("config", "amostragem", "vlm_pool"))
    fallbacks = fallbacks_aceitos_c02(j)
    for b in (pool if isinstance(pool, list) else []):
        if not isinstance(b, dict):
            continue
        primario = b.get("nome") == "primary"
        aceitos = (VLM_PRIMARIO_C02,) if primario else fallbacks
        if b.get("model") not in aceitos:
            prob.append(f"c02: config.amostragem.vlm_pool[{b.get('nome')!r}].model={b.get('model')!r} "
                        f"(o protocolo fixa o {'primario' if primario else 'fallback'} {aceitos[0]!r}"
                        f"{'' if primario or len(aceitos) == 1 else f' ou, ate a emenda 1, {aceitos[1]!r}'})")
    for onde, lista in (("config.vlm_pool", _get(j, ("config", "vlm_pool"))), ("config.amostragem.vlm_pool", pool)):
        _validar_corpo_do_pool_c02(onde, lista, prob)
    usados = _get(j, ("vlm", "modelos_usados"))
    usados = usados if isinstance(usados, list) else []
    fora = sorted({str(m) for m in usados if m not in (VLM_PRIMARIO_C02, *fallbacks)})
    if fora:
        prob.append(f"c02: vlm.modelos_usados cita {fora} fora do protocolo ({VLM_PRIMARIO_C02!r}; fallback {fallbacks[0]!r})")
    # #122: modelo que nao e o primario (o fallback) so pode ter respondido com a TROCA DE BACKEND declarada; senao a run entraria na
    # condicao principal (`hibrido`, nao `hibrido[fallback]`) com um VLM que o protocolo nao fixa para ela. `backend_trocado` ausente
    # (None) tambem reprova: nao ha como afirmar que o primario respondeu. A vigencia da emenda 1 nao muda isto (vale antes e depois).
    de_fallback = sorted({str(m) for m in usados if m != VLM_PRIMARIO_C02})
    if de_fallback and _get(j, ("vlm", "backend_trocado")) is not True:
        prob.append(f"c02: vlm.modelos_usados cita o modelo de fallback {de_fallback} mas vlm.backend_trocado="
                    f"{_get(j, ('vlm', 'backend_trocado'))!r} (fallback usado sem troca de backend declarada: a run nao pode entrar na condicao principal)")


def _validar_corpo_do_pool_c02(onde: str, pool: object, prob: list[str]) -> None:
    """Metadados do corpo da requisicao (`model_corpo`, `extra_body_chaves`), registrados por backend desde a errata 7 (#122; o manifest nao
    carrega o corpo, so metadados e o hash `corpo_sha256` da parte fixa): `model_corpo` (o `model` do corpo na montagem, no `started`) tem de ser o
    `model` do backend e `extra_body_chaves` tem de ser vazio (o protocolo exporta `LVLM_EXTRA_BODY=` vazio). Campos ausentes = run anterior
    a errata 7 (as 48 da c02): nada a conferir, e o artefato nao permite afirmar mais do que a configuracao."""
    for b in (pool if isinstance(pool, list) else []):
        if not isinstance(b, dict):
            continue
        nome = b.get("nome")
        if "model_corpo" in b and b["model_corpo"] != b.get("model"):
            prob.append(f"c02: {onde}[{nome!r}].model_corpo={b['model_corpo']!r} difere do model={b.get('model')!r} "
                        f"(o corpo da requisicao levou outro modelo que o registrado)")
        if b.get("extra_body_chaves"):
            prob.append(f"c02: {onde}[{nome!r}].extra_body_chaves={b['extra_body_chaves']!r} (o protocolo fixa LVLM_EXTRA_BODY vazio: "
                        f"nenhum campo extra no corpo da requisicao)")


def validar_protocolo_c02(j: dict, protocolo: str | None = None, nome_dir: str | None = None) -> tuple[list[str], list[str]]:
    """(problemas, avisos) do que o protocolo da c02 FIXA e o `.env`/ambiente da maquina poderia ter trocado em silencio (#118).
    Qualquer campanha: a condicao rotulada exige o `config.perception_mode` correspondente (`MODO_POR_CONDICAO`; modo ausente = manifest
    antigo, aceito). Na c02 (`protocolo == "c02"` ou `config.perfil_cenario == "c02"`): condicao entre as quatro; `config.detector.tiling`
    null (SEM tiling: quadro inteiro); hibrido sem `config.yolo_confirm_vlm == false` (em false a inspecao so-YOLO fica candidata); e,
    como AVISO FORTE (nao invalida), confirmacao com caixa cuja `associacao` nao e `origem` (com `MAVROS_USE_SIM_TIME=true` a pose casa
    na origem). Com `--protocolo c02` EXPLICITO o que falta tambem reprova (perfil, modo, `config.detector` nas condicoes com YOLO,
    `yolo_confirm_vlm` no hibrido e `config.amostragem.vlm_model` em hibrido/yolo_only/vlm_only: o tratamento nao e verificavel); so pelo perfil do manifest (ex.: smoke anterior a #114) a falta e aviso.
    Na c02, `resultado.termino == "erro"` com `valida` verdadeira reprova (#123): excecao que encerrou a missao nao e fracasso da condicao.
    `nome_dir` (o diretorio do manifest; `carregar` SEMPRE o passa) entra na IDENTIDADE da run, em toda condicao (Emenda 2, rodada 3 da #130): `run` =
    diretorio, `mission_id` textual e a identidade reservada das 12 `varredura_fixa` pre-emenda (`_validar_identidade_c02`)."""
    cond = j.get("condicao")
    modo = _get(j, ("config", "perception_mode"))
    perfil = _get(j, ("config", "perfil_cenario"))
    esperado = MODO_POR_CONDICAO.get(cond) if isinstance(cond, str) else None   # condicao nao textual: fora das quatro (e `_validar_tipos_pareamento_c02` a aponta)
    estrito = protocolo == "c02"
    prob: list[str] = []
    av: list[str] = []
    if esperado and modo not in (None, "") and modo != esperado:
        prob.append(f"condicao rotulada {cond!r} exige config.perception_mode={esperado!r}, mas o modo efetivo foi {modo!r} "
                    f"(o rotulo nao descreve o tratamento aplicado)")
    if not estrito and perfil != "c02":
        return prob, av

    def nao_verificavel(msg: str) -> None:
        (prob if estrito else av).append(msg if estrito else f"AVISO FORTE: {msg}")

    if _get(j, ("resultado", "termino")) == "erro" and j.get("valida", True) is not False:
        # #123: `termino=erro` (excecao que encerrou a missao) so entra na analise se o manifest a declarou invalida (infra do VLM,
        # etc.); `erro` valida contaria como fracasso da condicao (caso das 23 runs da c02 com HTTP 429 do VLM).
        prob.append("c02: resultado.termino='erro' com valida=true (erro de infraestrutura gravado como fracasso da condicao; "
                    "reconstruir o manifest: scripts/reconstruir_manifest.py)")
    if esperado is None:
        prob.append(f"c02: condicao {cond!r} fora das quatro do protocolo {sorted(MODO_POR_CONDICAO)}")
    _validar_tipos_pareamento_c02(j, prob)      # rodada 3 da #130: tipos do que o pareamento le, em toda condicao
    if nome_dir is not None:                    # `carregar` sempre o conhece; a chamada direta sem diretorio nao tem com o que comparar o `run`
        _validar_identidade_c02(j, nome_dir, prob)
    am = _get(j, ("config", "amostragem"))
    if cond != "varredura_fixa" and isinstance(am, dict) and "baseline_regra_parada" in am:
        # Emenda 2 (rodada 2 da #130): a regra de parada e da `varredura_fixa`; num manifest de outra condicao o rotulo e a regra se contradizem
        # (uma `varredura_fixa` rotulada `yolo_only` escapava de `_validar_emenda2_c02` e entrava no H2)
        prob.append(f"c02: config.amostragem.baseline_regra_parada={am['baseline_regra_parada']!r} numa run rotulada {cond!r}: "
                    f"a regra de parada e so da varredura_fixa (rotulo e regra incoerentes)")
    if cond != "varredura_fixa" and isinstance(am, dict) and CAMPO_BASELINE_GRADE in am:
        prob.append(f"c02: config.amostragem.{CAMPO_BASELINE_GRADE} numa run rotulada {cond!r}: a grade e so da varredura_fixa (rotulo e grade incoerentes)")
    if modo in (None, ""):
        nao_verificavel("c02: config.perception_mode ausente (o braco efetivo nao e verificavel)")
    if perfil != "c02":
        prob.append(f"c02: config.perfil_cenario={perfil!r} (esperado 'c02')")
    det = _get(j, ("config", "detector"))
    if isinstance(det, dict):
        if det.get("tiling") is not None:
            prob.append(f"c02: config.detector.tiling={det['tiling']!r} (o protocolo fixa SEM tiling: quadro inteiro, tiling null)")
    elif "vlm_only" not in (modo, esperado):
        nao_verificavel("c02: config.detector ausente numa condicao com YOLO (tiling e pesos nao verificaveis)")
    if "hybrid" in (modo, esperado):
        confirma = _get(j, ("config", "yolo_confirm_vlm"))
        if confirma is False or (estrito and confirma is not True):
            prob.append(f"c02: hibrido exige config.yolo_confirm_vlm=true (veio {confirma!r}); sem a confirmacao do VLM as caixas YOLO "
                        f"ficam so candidatas")
    # #122 (rodada 2): os TRES bracos com agente (`hibrido`, `yolo_only`, `vlm_only`) chamam o VLM (o `yolo_only` no planejamento: nas 12 runs
    # validas da c02 sao 61 chamadas, todas de planejamento) e por isso o modelo, a troca de backend e o corpo entram na validacao. Decide pelo
    # ROTULO, nao pelo modo: `varredura_fixa` e `yolo_only` tem o mesmo `perception_mode` (yolo_only). Rodada 3: `varredura_fixa` (sem agente) nao
    # chama o VLM, e a telemetria tem de mostrar isso; senao o rotulo seria um escape da validacao do VLM.
    if cond == "varredura_fixa":
        _validar_sem_vlm_c02(j, nao_verificavel, prob)
        _validar_emenda2_c02(j, prob, nome_dir)   # Emenda 2 (#130): braco pre/pos determinado por data com fuso + regra + lista fechada
    elif {"hybrid", "vlm_only", "yolo_only"} & {modo, esperado}:
        _validar_vlm_c02(j, nao_verificavel, prob)
    fora = [c for c in (_get(j, ("deteccao", "confirmacoes"), []) or []) if isinstance(c, dict)
            and _caixa_px_valida(c.get("box")) and c.get("associacao") != "origem"]
    if fora:
        valores = sorted({str(c.get("associacao")) for c in fora})
        av.append(f"AVISO FORTE: {len(fora)} confirmacao(oes) com caixa e associacao != origem ({', '.join(valores)}); "
                  f"o protocolo exige MAVROS_USE_SIM_TIME=true, que associa a pose na origem (base de tempo da pose possivelmente errada)")
    return prob, av


def reexecutar_infra_vlm(runs: list[dict]) -> list[str]:
    """Runs invalidas por VLM indisponivel (motivo comeca com `PREFIXO_INFRA_VLM`), mesmo combinado com outra causa
    (motivos separados por `SEPARADOR_MOTIVOS`): sao as elegiveis a `campanha.sh --retomar`."""
    return [r["_dir"] for r in runs if not r.get("valida", True)
            and any(m.strip().startswith(PREFIXO_INFRA_VLM) for m in str(r.get("motivo_invalida") or "").split(SEPARADOR_MOTIVOS.strip()))]


def carregar(campanha: Path, protocolo: str | None = None) -> tuple[list[dict], list[str], dict[str, list[str]]]:
    runs, problemas, avisos = [], [], {}
    ids_c02: dict[str, list[str]] = {}   # mission_id -> diretorios (TODO manifest da c02 lido, valido ou nao: a copia de um reprovado tambem conta)
    contexto_c02 = protocolo == PROTOCOLO_C02
    dirs = sorted(p for p in campanha.iterdir() if p.is_dir() and p.name.startswith("run_"))
    if not dirs:
        problemas.append(f"nenhum diretorio run_* em {campanha}")
    for d in dirs:
        m = d / "manifest.json"
        if not m.exists():
            problemas.append(f"{d.name}: sem manifest.json")
            continue
        try:
            j = json.loads(m.read_text(encoding="utf-8"))
        except Exception as e:  # noqa: BLE001
            problemas.append(f"{d.name}: manifest invalido ({e})")
            continue
        if not isinstance(j, dict):
            problemas.append(f"{d.name}: manifest invalido (esperado objeto JSON, veio {type(j).__name__})")
            continue
        if protocolo == PROTOCOLO_C02 or _get(j, ("config", "perfil_cenario")) == PERFIL_C02:
            contexto_c02 = True
            if isinstance(j.get("mission_id"), str) and j["mission_id"].strip():
                ids_c02.setdefault(j["mission_id"], []).append(d.name)
        falt = [k for k in OBRIG if k not in j]
        if falt or "sucesso" not in j.get("resultado", {}):
            problemas.append(f"{d.name}: campos obrigatorios faltando: {falt or ['resultado.sucesso']}")
            continue
        prob, av = validar_aditivos(j)
        prob_p, av_p = validar_protocolo_c02(j, protocolo, d.name)   # #118: rotulo x modo efetivo; tiling, confirmacao e pose da c02; identidade da run
        prob, av = prob + prob_p, av + av_p
        if prob:
            problemas.extend(f"{d.name}: {p}" for p in prob)
            continue
        if av:
            avisos[d.name] = av
        j["_dir"] = d.name
        j["_relogio"] = relogio_da_run(j)[0]
        runs.append(j)
    if contexto_c02:   # por `--protocolo c02` OU pelo perfil dos manifests: a rede vale tambem no modo perfil (rodada 3 da #130)
        problemas.extend(mission_ids_repetidos_c02(ids_c02))
        problemas.extend(duplicatas_validas_c02(runs))
    return runs, problemas, avisos


def mission_ids_repetidos_c02(ids: dict[str, list[str]]) -> list[str]:
    """Um `mission_id` por missao (Emenda 2, rodada 3 da #130): o mesmo `mission_id` em dois diretorios da c02 e copia de manifest (a copia leva o id da
    original). Conta TODO manifest da c02 lido, valido ou nao, para que o relabel de um reprovado nao esconda o original."""
    return [f"{dirs[0]}: c02: mission_id={mid!r} repetido em {dirs}: cada missao tem um so mission_id (manifest copiado)"
            for mid, dirs in sorted(ids.items()) if len(dirs) > 1]


def duplicatas_validas_c02(runs: list[dict]) -> list[str]:
    """Rede de seguranca da Emenda 2 (rodadas 2 e 3 da #130): a c02 tem UMA missao valida por (seed, condicao, braco pre/pos-emenda). Duas validas no
    mesmo par (copia de manifest, re-execucao sem `--retomar`) tiram a seed dos pares do plano em silencio; viram problema. A chave NAO separa
    `backend_trocado`: `tem_run_valida` (campanha.sh) considera valida a run com fallback, entao uma segunda valida no mesmo (seed, condicao) nao e
    re-execucao legitima, e o `backend_trocado=true` era a porta para esconder a copia. `seed` e inteiro (conferido por `_validar_tipos_pareamento_c02`:
    `"1"` ja nao chega aqui)."""
    grupos: dict[tuple, list[str]] = {}
    for r in runs:
        if r.get("valida", True) is not False and _get(r, ("config", "perfil_cenario")) == PERFIL_C02:
            grupos.setdefault((r.get("seed"), r.get("condicao"), varredura_emenda2(r)), []).append(r["_dir"])
    return [f"{nomes[0]}: c02: {len(nomes)} runs validas para seed={seed!r}, condicao={cond!r}{' (pos-Emenda 2)' if e2 else ''}: "
            f"{nomes} (esperada uma; a seed sai dos pares do plano)"
            for (seed, cond, e2), nomes in sorted(grupos.items(), key=lambda kv: (str(kv[0][0]), str(kv[0][1]))) if len(nomes) > 1]


# ---------- estatistica (stdlib) ----------
def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float, float]:
    if n == 0:
        return (float("nan"),) * 3
    p = k / n
    den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    h = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return p, c - h, c + h


def bootstrap_ic(x: list[float], f=st.mean, n_boot: int = 2000, seed: int = 0) -> tuple[float, float]:
    if len(x) < 2:
        return (float("nan"), float("nan"))
    rng = random.Random(seed)
    bs = sorted(f([rng.choice(x) for _ in range(len(x))]) for _ in range(n_boot))
    return bs[int(0.025 * n_boot)], bs[int(0.975 * n_boot)]


def desvio_amostral(x: list[float]) -> float:
    """DP amostral (divisor N-1); NaN com N < 2 (indefinido)."""
    return st.stdev(x) if len(x) > 1 else float("nan")


def _postos(valores: list[float]) -> tuple[list[float], list[int]]:
    """Postos medios (1..N) na ordem original e tamanhos dos grupos de empate."""
    ordem = sorted(range(len(valores)), key=lambda i: valores[i])
    ranks = [0.0] * len(valores)
    empates: list[int] = []
    i = 0
    while i < len(ordem):
        j = i
        while j + 1 < len(ordem) and valores[ordem[j + 1]] == valores[ordem[i]]:
            j += 1
        for k in range(i, j + 1):
            ranks[ordem[k]] = (i + j) / 2 + 1
        empates.append(j - i + 1)
        i = j + 1
    return ranks, empates


def _p_normal(z: float) -> float:
    return math.erfc(abs(z) / math.sqrt(2))  # bilateral


def mw_variancia(n1: int, n2: int, empates: list[int]) -> float:
    """Variancia de U com correcao de empates: n1 n2/12 * ((N+1) - sum(t^3-t)/(N(N-1)))."""
    n = n1 + n2
    corr = sum(t ** 3 - t for t in empates) / (n * (n - 1)) if n > 1 else 0.0
    return n1 * n2 / 12 * ((n + 1) - corr)


def mann_whitney(a: list[float], b: list[float]) -> tuple[float, float]:
    """U e p bilateral (aproximacao normal; postos medios e variancia com correcao de empates; continuidade 0,5).
    Grupos independentes: nao usa o pareamento por seed (ver `contraste_pareado`)."""
    n1, n2 = len(a), len(b)
    if n1 == 0 or n2 == 0:
        return float("nan"), float("nan")
    ranks, empates = _postos(list(a) + list(b))
    u1 = sum(ranks[:n1]) - n1 * (n1 + 1) / 2
    u = min(u1, n1 * n2 - u1)
    var = mw_variancia(n1, n2, empates)
    if var <= 0:  # todos os valores iguais
        return u, 1.0
    z = min(0.0, u - n1 * n2 / 2 + 0.5) / math.sqrt(var)
    return u, _p_normal(z)


def wilcoxon_pareado(d: list[float]) -> tuple[float, float, int]:
    """Wilcoxon de postos sinalizados sobre as diferencas `d` (zeros descartados, postos medios nos empates).
    Retorna (W+, p bilateral, n efetivo). p exato (distribuicao condicional nos postos, ate 25 nao nulos)
    ou aproximacao normal com correcao de empates e continuidade."""
    nz = [x for x in d if x != 0]
    n = len(nz)
    if n == 0:
        return 0.0, 1.0, 0
    ranks, empates = _postos([abs(x) for x in nz])
    w = sum(r for r, x in zip(ranks, nz) if x > 0)
    if n <= 25:
        dobro = [int(round(2 * r)) for r in ranks]  # postos x2 sao inteiros
        cont = {0: 1}
        for r in dobro:
            nxt = dict(cont)
            for s_, c in cont.items():
                nxt[s_ + r] = nxt.get(s_ + r, 0) + c
            cont = nxt
        total = sum(dobro)
        obs = abs(2 * int(round(2 * w)) - total)
        p = sum(c for s_, c in cont.items() if abs(2 * s_ - total) >= obs) / 2 ** n
        return w, min(1.0, p), n
    mu = n * (n + 1) / 4
    var = n * (n + 1) * (2 * n + 1) / 24 - sum(t ** 3 - t for t in empates) / 48
    if var <= 0:
        return w, 1.0, n
    z = (abs(w - mu) - 0.5) / math.sqrt(var)
    return w, _p_normal(max(z, 0.0)), n


N_MIN_WILCOXON = 6
N_BOOT = 2000


def contraste_pareado(base: dict, cond: dict) -> dict:
    """Contraste pareado por seed: `base`/`cond` mapeiam seed -> valor. Diferenca = cond - base.
    IC 95 % bootstrap percentil (2000 reamostragens dos pares, semente fixa); Wilcoxon so com >= 6 pares."""
    seeds = sorted(set(base) & set(cond), key=str)
    d = [cond[s_] - base[s_] for s_ in seeds]
    out = {"n_pares": len(d), "dif_media": float("nan"), "ic_lo": float("nan"), "ic_hi": float("nan"),
           "wilcoxon_p": float("nan"), "w_mais": float("nan"), "n_efetivo": 0}
    if not d:
        return out
    out["dif_media"] = st.mean(d)
    out["ic_lo"], out["ic_hi"] = bootstrap_ic(d, n_boot=N_BOOT)
    if len(d) >= N_MIN_WILCOXON:
        out["w_mais"], out["wilcoxon_p"], out["n_efetivo"] = wilcoxon_pareado(d)
    return out


def holm(ps: list[float]) -> list[float]:
    """Ajuste de Holm-Bonferroni (p ajustados, monotonicos, na ordem de entrada). NaN permanece NaN e nao conta."""
    idx = sorted((i for i, p in enumerate(ps) if not math.isnan(p)), key=lambda i: ps[i])
    m = len(idx)
    aj = [float("nan")] * len(ps)
    mx = 0.0
    for r, i in enumerate(idx):
        mx = max(mx, min(1.0, (m - r) * ps[i]))
        aj[i] = mx
    return aj


def fisher_exato(k1: int, n1: int, k2: int, n2: int) -> float:
    """p bilateral para tabela 2x2 [[k1, n1-k1],[k2, n2-k2]]."""
    def hyper(a, b, c, d):
        return math.comb(a + b, a) * math.comb(c + d, c) / math.comb(a + b + c + d, a + c)
    a, b, c, d = k1, n1 - k1, k2, n2 - k2
    p_obs = hyper(a, b, c, d)
    p = 0.0
    for x in range(0, min(a + b, a + c) + 1):
        y = a + c - x
        if y < 0 or y > c + d:
            continue
        px = hyper(x, a + b - x, y, c + d - y)
        if px <= p_obs + 1e-12:
            p += px
    return min(1.0, p)


def cliffs_delta(a: list[float], b: list[float]) -> float:
    if not a or not b:
        return float("nan")
    s = sum((1 if x > y else -1 if x < y else 0) for x in a for y in b)
    return s / (len(a) * len(b))


# ---------- agregacao ----------
def _estat(vals: list[float], unidade: str, seeds: list | None = None) -> dict:
    lo, hi = bootstrap_ic(vals)
    return {"n": len(vals), "media": st.mean(vals), "dp": desvio_amostral(vals),
            "mediana": st.median(vals), "ic_lo": lo, "ic_hi": hi, "unidade": unidade, "valores": vals,
            "seeds": seeds if seeds is not None else [None] * len(vals)}


def _percentil(x: list[float], q: float) -> float:
    xs = sorted(x)
    k = (len(xs) - 1) * q
    f, c = math.floor(k), math.ceil(k)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def backend_trocado(r: dict) -> bool:
    return _get(r, ("vlm", "backend_trocado")) is True


def vlm_resumo(rs: list[dict]) -> dict:
    """Bloco `vlm` agregado por condicao. `chamadas=None` (sem telemetria) fica fora das medias."""
    blocos = [r["vlm"] for r in rs if isinstance(r.get("vlm"), dict)]
    out: dict = {"n_runs": len(rs), "n_com_bloco": len(blocos),
                 "n_sem_telemetria": sum(1 for b in blocos if b.get("chamadas") is None),
                 "n_backend_trocado": sum(1 for r in rs if backend_trocado(r)),
                 "trocas_chave": sum(int(b.get("trocas_chave") or 0) for b in blocos),
                 "trocas_backend": sum(int(b.get("trocas_backend") or 0) for b in blocos),
                 "metricas": {}, "tokens": {}, "confirmacoes_por_backend": {}}
    for nome, chave, un in (("chamadas", "chamadas", "n"), ("chamadas_visao", "chamadas_visao", "n"),
                            ("chamadas_planejamento", "chamadas_planejamento", "n")):
        vals = [float(b[chave]) for b in blocos if b.get(chave) is not None]
        if vals:
            out["metricas"][nome] = _estat(vals, un)
    por_run = [st.mean(b["latencias_ms"]) for b in blocos if b.get("latencias_ms")]
    if por_run:
        out["metricas"]["latencia_media_ms"] = _estat(por_run, "ms")  # media por run, depois entre runs
    todas = [float(x) for b in blocos for x in (b.get("latencias_ms") or [])]
    if todas:
        out["latencia_pooled_ms"] = {"n": len(todas), "p50": _percentil(todas, 0.5), "p95": _percentil(todas, 0.95)}
    for k in ("tokens_prompt", "tokens_completion", "tokens_total"):
        vals = [b[k] for b in blocos if _num(b.get(k))]
        if vals:
            out["tokens"][k] = sum(vals)
    for r in rs:
        for c in _get(r, ("deteccao", "confirmacoes"), []) or []:
            b = str(c.get("backend")) if isinstance(c, dict) else "None"
            out["confirmacoes_por_backend"][b] = out["confirmacoes_por_backend"].get(b, 0) + 1
    return out


def separar_backend_trocado(runs: list[dict], modo: str) -> tuple[list[dict], list[str]]:
    """Aplica a politica para runs com fallback de provedor. Retorna (runs, nomes tratados)."""
    tratadas = [r["_dir"] for r in runs if backend_trocado(r)]
    if modo == "incluir":
        return runs, tratadas
    if modo == "excluir":
        return [r for r in runs if not backend_trocado(r)], tratadas
    return [({**r, "condicao": r["condicao"] + SUFIXO_FALLBACK} if backend_trocado(r) else r) for r in runs], tratadas


def relogio_efetivo(r: dict) -> str:
    return r.get("_relogio") or relogio_da_run(r)[0]


def separar_relogio(runs: list[dict], modo: str) -> tuple[list[dict], list[str]]:
    """Politica por base de relogio. Retorna (runs, nomes das runs com relogio != sim).
    `sim`: so runs sim; `separar`: sufixo `[<base>]` nas demais; `incluir`: mistura (diagnostico)."""
    fora = [r["_dir"] for r in runs if relogio_efetivo(r) != "sim"]
    if modo == "incluir":
        return runs, fora
    if modo == "sim":
        return [r for r in runs if relogio_efetivo(r) == "sim"], fora
    return [({**r, "condicao": f"{r['condicao']}[{relogio_efetivo(r)}]"} if relogio_efetivo(r) != "sim" else r)
            for r in runs], fora


def agregar(runs: list[dict]) -> dict[str, dict]:
    por_cond: dict[str, dict] = {}
    for cond in sorted({r["condicao"] for r in runs}):
        rs = [r for r in runs if r["condicao"] == cond and r.get("valida", True)]
        n = len(rs)
        k = sum(1 for r in rs if r["resultado"]["sucesso"])
        sr, lo, hi = wilson(k, n)
        res = {"n": n, "sucessos": k, "sr": sr, "sr_ic_lo": lo, "sr_ic_hi": hi, "metricas": {}, "vlm": vlm_resumo(rs),
               "relogios": sorted({relogio_efetivo(r) for r in rs}),
               "detector": "+".join(sorted({rotulo_detector(detector_da_run(r)) for r in rs} - {""}))}  # #114; "" = sem config.detector
        for nome, (path, unidade, so_suc) in {**METRICAS, **METRICAS_GRADE}.items():
            pares = [(r.get("seed"), float(v)) for r in rs if (not so_suc or r["resultado"]["sucesso"])
                     for v in [_get(r, path)] if v is not None]
            if pares:
                res["metricas"][nome] = _estat([v for _, v in pares], unidade, [s_ for s_, _ in pares])
        por_cond[cond] = res
    return por_cond


def fmt(x: float, nd: int = 1) -> str:
    return "--" if x is None or (isinstance(x, float) and math.isnan(x)) else f"{x:.{nd}f}"


ROTULO_EIXO_PASSOS = "Tool calls (agent) / scan points (fixed sweep)"
ROTULOS_EN = {"hibrido": "Hybrid", "hybrid": "Hybrid", "vlm_only": "VLM-only",
              "yolo_only": "YOLO-only", "varredura_fixa": "Fixed sweep"}
MODOS_ROTULOS = ("pt", "en")
ROTULOS_PADRAO = "en"  # unico padrao de rotulos (tabela, figuras e CLI)


def rotulo(cond: str, idioma: str = ROTULOS_PADRAO) -> str:
    """Nome legivel da condicao. `pt` mantem o interno; `en` traduz (sufixo `[...]` preservado)."""
    if idioma != "en":
        return cond
    base, sep, sufixo = cond.partition("[")
    return ROTULOS_EN.get(base, base) + (sep + sufixo if sep else "")


def base_relogio(ag: dict[str, dict]) -> str:
    """Base de relogio da tabela: `sim`, `parede`, ... ou `misto(a+b)` (so com --relogio incluir)."""
    bases = sorted({b for r in ag.values() for b in r.get("relogios", [])})
    return bases[0] if len(bases) == 1 else ("misto(" + "+".join(bases) + ")" if bases else "--")


COLUNAS_PROJECAO = ["campanha", "run", "condicao", "idx_confirmacao", "classe_projetada", "ambiguo", "pe_truncado", "dist_vitima_m",
                    "raio_alvo_m"]
CLASSES_PONTUAVEIS_PROJECAO = ("verdadeira_projetada", "pedestre_provavel", "falso_positivo_projetado")
AMBIGUOS_PROJECAO = ("sem_caixa", "caixas_multiplas", "associacao_desconhecida")


def _num_csv(v: str) -> float:
    return float(v) if v not in ("", None) else float("nan")


def resumir_projecao(linhas: list[dict]) -> dict[str, dict]:
    """Linhas do repontuacao_projecao.csv (strings) -> {condicao: resumo}; unidade = confirmacao.

    Mesma conta de `repontuar_projecao.resumir` (teste cruzado em npl-drone-tracking/tests/test_repontuar_projecao.py):
    fracao = caixas a <= raio de uma vitima / confirmacoes pontuaveis (nao e identificacao da vitima), IC de Wilson,
    erro de posicao medio, ambiguos por tipo e sensibilidade sem pes truncados.
    """
    out: dict[str, dict] = {}
    for cond in dict.fromkeys(x["condicao"] for x in linhas):
        ls = [x for x in linhas if x["condicao"] == cond]
        pont = [x for x in ls if x["classe_projetada"] in CLASSES_PONTUAVEIS_PROJECAO]
        k = sum(1 for x in pont if x["classe_projetada"] == "verdadeira_projetada")
        sem_trunc = [x for x in pont if x["pe_truncado"] != "True"]
        k_sem = sum(1 for x in sem_trunc if x["classe_projetada"] == "verdadeira_projetada")
        erros = [float(x["dist_vitima_m"]) for x in pont if x["dist_vitima_m"] not in ("", None)]
        p, lo, hi = wilson(k, len(pont))
        out[cond] = {
            "condicao": cond, "n_runs": len({x["run"] for x in ls}), "n_confirmacoes": float(len(ls)),
            "pontuaveis": float(len(pont)), "cobertura": len(pont) / len(ls), "verdadeira_projetada": float(k),
            "frac_proxima": p, "frac_ic_lo": lo, "frac_ic_hi": hi,
            "erro_medio_pos_m": st.fmean(erros) if erros else float("nan"),
            **{f"ambiguo_{m}": float(sum(1 for x in ls if x["ambiguo"] == m)) for m in AMBIGUOS_PROJECAO},
            "pe_truncado": float(sum(1 for x in ls if x["pe_truncado"] == "True")),
            "pontuaveis_sem_truncados": float(len(sem_trunc)), "proximas_sem_truncados": float(k_sem),
            "frac_sem_truncados": k_sem / len(sem_trunc) if sem_trunc else float("nan"),
            "raio_alvo_m": _num_csv(ls[0]["raio_alvo_m"]),
        }
    return out


def carregar_projecao(caminho: Path, runs: list[dict], campanha: str) -> dict[str, dict]:
    """repontuacao_projecao.csv (por confirmacao) -> resumo por condicao, SO das `runs` filtradas e da `campanha`.

    Falha (ValueError) se faltar coluna, se alguma run filtrada nao tiver no CSV exatamente as confirmacoes do seu manifest
    (`deteccao.confirmacoes`) ou se as linhas do CSV forem de outra campanha: a tabela suplementar nunca mistura
    denominadores. A condicao de cada linha e a da run na agregacao (ex.: `<cond>[fallback]`).
    """
    with caminho.open(encoding="utf-8", newline="") as f:
        leitor = csv.DictReader(f)
        faltam = [c for c in COLUNAS_PROJECAO if c not in (leitor.fieldnames or [])]
        if faltam:
            raise ValueError(f"{caminho}: colunas ausentes {faltam}")
        linhas = list(leitor)
    campanhas = sorted({x["campanha"] for x in linhas})
    if campanha not in campanhas:
        raise ValueError(f"{caminho}: o CSV e da(s) campanha(s) {campanhas}, nao de '{campanha}'")
    por_run: dict[str, list[dict]] = {}
    for x in linhas:
        if x["campanha"] == campanha:
            por_run.setdefault(x["run"], []).append(x)
    escolhidas, problemas = [], []
    for r in runs:
        if not r.get("valida", True):
            continue        # fora da agregacao (e da re-pontuacao)
        esperadas = len((r.get("deteccao") or {}).get("confirmacoes") or [])
        ls = por_run.get(r["_dir"], [])
        if len(ls) != esperadas or sorted(int(x["idx_confirmacao"]) for x in ls) != list(range(esperadas)):
            problemas.append(f"{r['_dir']}: {len(ls)} linha(s) no CSV x {esperadas} confirmacao(oes) no manifest")
        escolhidas += [{**x, "condicao": r["condicao"]} for x in ls]
    if problemas:
        raise ValueError(f"{caminho} nao corresponde as runs filtradas: " + "; ".join(problemas[:6]) + (" ..." if len(problemas) > 6 else ""))
    return resumir_projecao(escolhidas)


def fracao_projecao_txt(p: dict | None) -> str:
    """`12.5 (1/8) [2, 47]`: fracao de caixas pontuaveis a <= raio de uma vitima, k/n e IC de Wilson (%); `--` sem pontuaveis."""
    if not p or not p["pontuaveis"] or math.isnan(p["frac_proxima"]):
        return "--"
    return (f"{100 * p['frac_proxima']:.1f} ({p['verdadeira_projetada']:.0f}/{p['pontuaveis']:.0f}) "
            f"[{100 * max(0.0, p['frac_ic_lo']):.0f}, {100 * p['frac_ic_hi']:.0f}]")


def tabela_projecao_latex(ag: dict[str, dict], projecao: dict[str, dict], campanha: str, rotulos: str = ROTULOS_PADRAO) -> str:
    """tabela_projecao.tex: por condicao, pontuaveis, fracao de caixas a <= raio de uma vitima (k/n, IC), erro, ambiguos e truncados."""
    raios = sorted({p["raio_alvo_m"] for p in projecao.values()})
    raio = f"{raios[0]:g}" if len(raios) == 1 else "/".join(f"{x:g}" for x in raios)
    nome = campanha.replace("_", "\\_")
    linhas = [
        "\\begin{table}[t]",
        f"  \\caption{{Supplementary re-scoring by target projection (campaign \\texttt{{{nome}}}): the box foot is projected "
        f"onto the terrain; the metric is the fraction of scorable boxes within {raio}\\,m of a victim ($k/n$ and 95\\,\\% Wilson CI), "
        "not victim identification (a box may cover a nearby standing pedestrian). Scorable = boxes with a ground hit that are not "
        "ambiguous; ambiguous (nb/mb/ua) = no box / several boxes (hybrid) / box-verdict association unknown (hybrid); the YOLO arms score "
        "\\texttt{yolo.best}. Pos. err. = mean horizontal distance to the nearest victim over scorable boxes; Trunc. = boxes cut "
        "by the bottom frame edge.}",
        f"  \\label{{tab:{campanha}_proj}}",
        "  \\centering",
        "  \\begin{tabular}{lccccrc}",
        "    \\toprule",
        "    Condition & N & Scorable & Box $\\le$ {r}\\,m of victim, $k/n$ (\\%) [CI] & Pos. err. (m) & Ambig. (nb/mb/ua) & Trunc. \\\\".replace("{r}", raio),
        "    \\midrule",
    ]
    for cond in ag:
        p = projecao.get(cond)
        if p is None:
            continue
        err = "--" if math.isnan(p["erro_medio_pos_m"]) else f"{p['erro_medio_pos_m']:.1f}"
        amb = "/".join(f"{p['ambiguo_' + m]:.0f}" for m in AMBIGUOS_PROJECAO)
        linhas.append("    " + " & ".join([
            rotulo(cond, rotulos).replace("_", "\\_"), f"{p['n_confirmacoes']:.0f}", f"{p['pontuaveis']:.0f}",
            fracao_projecao_txt(p), err, amb, f"{p['pe_truncado']:.0f}"]) + " \\\\")
    linhas += ["    \\bottomrule", "  \\end{tabular}", "\\end{table}"]
    return "\n".join(linhas) + "\n"


def tabela_latex(ag: dict[str, dict], campanha: str, rotulos: str = ROTULOS_PADRAO, projecao: dict[str, dict] | None = None,
                 ttd_metrica: str = "ttd_s", nota_extra: str = "") -> str:
    base = base_relogio(ag)
    nota = ("simulation seconds (\\texttt{/clock})" if base == "sim" else
            "wall-clock; time criterion not verifiable, SR not comparable to simulation-clock runs" if base == "parede" else
            f"MIXED clock bases ({base[6:-1]}); SR not comparable across bases" if base.startswith("misto") else
            f"{base.replace('_', ' ')}; SR not comparable to simulation-clock runs")
    cols = [m for m in (ttd_metrica, "passos", "t_missao_s", "distancia_m", "obst_min_m") if any(m in c["metricas"] for c in ag.values())]
    cab = {"ttd_s": "TTD (s)", TTD_C02: "TTD (s)", "passos": "Steps", "t_missao_s": "Mission (s)", "distancia_m": "Path (m)", "obst_min_m": "Min. obst. (m)"}
    linhas = [
        "\\begin{table}[t]",
        f"  \\caption{{Results per condition (campaign \\texttt{{{campanha.replace('_', chr(92) + '_')}}}; mean $\\pm$ sample s.d. ($N{{-}}1$); SR with 95\\,\\% Wilson CI; clock basis: {nota}{nota_extra}).}}",
        f"  \\label{{tab:{campanha}}}",
        "  \\centering",
        "  \\begin{tabular}{l" + "c" * (2 + bool(projecao) + len(cols)) + "}",
        "    \\toprule",
        "    Condition & N & SR (\\%) & " + ("Box near victim, $k/n$ (\\%) & " if projecao else "") + " & ".join(cab[c] for c in cols) + " \\\\",
        "    \\midrule",
    ]
    for cond, r in ag.items():
        celulas = [rotulo(cond, rotulos).replace("_", "\\_"), str(r["n"]), f"{100 * r['sr']:.0f} [{100 * r['sr_ic_lo']:.0f}, {100 * r['sr_ic_hi']:.0f}]"]
        if projecao:
            celulas.append(fracao_projecao_txt(projecao.get(cond)))
        for c in cols:
            m = r["metricas"].get(c)
            celulas.append((f"{fmt(m['media'])} $\\pm$ {fmt(m['dp'])}" if not math.isnan(m["dp"]) else fmt(m["media"])) if m else "--")
            if c == TTD_C02 and r.get("ttd_alcance"):   # c02: k/n runs que alcancaram a 1a confirmacao verdadeira (as demais, censuradas)
                celulas[-1] += f" ({r['ttd_alcance'][0]}/{r['ttd_alcance'][1]})"
        linhas.append("    " + " & ".join(celulas) + " \\\\")
    linhas += ["    \\bottomrule", "  \\end{tabular}", "\\end{table}"]
    return "\n".join(linhas) + "\n"


METRICAS_COMPARAR = ("ttd_s", "passos", "t_missao_s", "distancia_m")


def _por_seed(m: dict) -> tuple[dict, int]:
    """(seed -> valor, n de seeds descartadas). Seeds repetidas na mesma condicao nao tem pareamento
    unico e ficam de fora; o segundo valor conta quantas seeds distintas foram descartadas assim."""
    cont: dict = {}
    for s_, v in zip(m["seeds"], m["valores"]):
        cont.setdefault(s_, []).append(v)
    usadas = {s_: vs[0] for s_, vs in cont.items() if s_ is not None and len(vs) == 1}
    return usadas, sum(1 for s_, vs in cont.items() if s_ is not None and len(vs) > 1)


def contrastes(ag: dict[str, dict], cond: str, base: str) -> list[dict]:
    """Linhas de comparacao `cond` vs `base`: SR (Fisher) e, por metrica, Mann-Whitney (independente) +
    contraste pareado por seed. `p_familia` = p que entra na familia Holm: Wilcoxon pareado quando N >= 6
    pares; senao Mann-Whitney (e o teste e rotulado em `teste_familia`)."""
    a, b = ag[cond], ag[base]
    nan = float("nan")
    sr = {"baseline": base, "condicao": cond, "metrica": "sr", "n_base": b["n"], "n_cond": a["n"],
          "media_base": b["sr"], "media_cond": a["sr"], "n_pares": "", "dif_media": a["sr"] - b["sr"],
          "ic_lo": nan, "ic_hi": nan, "wilcoxon_p": nan, "mw_u": nan, "mw_p": nan, "cliffs_delta": nan,
          "fisher_p": fisher_exato(a["sucessos"], a["n"], b["sucessos"], b["n"])}
    sr["p_familia"], sr["teste_familia"] = sr["fisher_p"], "fisher"
    linhas = [sr]
    for m in METRICAS_COMPARAR:
        if m not in a["metricas"] or m not in b["metricas"]:
            continue
        x, y = a["metricas"][m], b["metricas"][m]
        u, pu = mann_whitney(x["valores"], y["valores"])  # grupos independentes
        (sy, fy), (sx, fx) = _por_seed(y), _por_seed(x)
        c = contraste_pareado(sy, sx)
        l = {"baseline": base, "condicao": cond, "metrica": m, "n_base": y["n"], "n_cond": x["n"],
             "media_base": y["media"], "media_cond": x["media"], "n_pares": c["n_pares"], "seeds_fora": fy + fx, "dif_media": c["dif_media"],
             "ic_lo": c["ic_lo"], "ic_hi": c["ic_hi"], "wilcoxon_p": c["wilcoxon_p"], "mw_u": u, "mw_p": pu,
             "cliffs_delta": cliffs_delta(x["valores"], y["valores"]), "fisher_p": nan}
        l["p_familia"], l["teste_familia"] = ((c["wilcoxon_p"], "wilcoxon") if not math.isnan(c["wilcoxon_p"])
                                             else (pu, "mann-whitney"))
        linhas.append(l)
    return linhas


def aplicar_holm(linhas: list[dict]) -> None:
    for l, pa in zip(linhas, holm([l["p_familia"] for l in linhas])):
        l["p_holm"] = pa


def formatar_contrastes(linhas: list[dict], familia: bool) -> str:
    """Texto dos contrastes (puro: devolve a string; Holm so aparece com `familia`)."""
    out: list[str] = []
    for l in linhas:
        if l["metrica"] == "sr":
            out.append(f"== {l['condicao']} vs {l['baseline']}")
            out.append(f"SR: {100 * l['media_cond']:.0f}% (n={l['n_cond']}) vs {100 * l['media_base']:.0f}% (n={l['n_base']})  Fisher p={l['fisher_p']:.4f}")
            continue
        out.append(f"{l['metrica']}: {l['media_cond']:.1f} vs {l['media_base']:.1f}  Mann-Whitney U={l['mw_u']:.0f} p={l['mw_p']:.4f}"
              f" (grupos independentes, empates corrigidos)  Cliff's delta={l['cliffs_delta']:+.2f}")
        if l["n_pares"]:
            wp = "n/d (N<6)" if math.isnan(l["wilcoxon_p"]) else f"{l['wilcoxon_p']:.4f}"
            fora = f" ({l.get('seeds_fora', 0)} seeds repetidas fora)"
            out.append(f"    pareado por seed: n_pares={l['n_pares']}{fora} dif.media (cond-baseline)={l['dif_media']:+.2f} "
                       f"IC95 bootstrap=[{fmt(l['ic_lo'], 2)}, {fmt(l['ic_hi'], 2)}] Wilcoxon p={wp}")
        else:
            out.append("    pareado por seed: sem pares")
    if familia:
        out.append("  familia (Holm) -- EXPLORATORIO:")
        for l in linhas:
            out.append(f"    {l['baseline']}->{l['condicao']} {l['metrica']:11s} {l['teste_familia']:12s} "
                  f"p={l['p_familia']:.4f} p_holm={fmt(l['p_holm'], 4)}")
    return "\n".join(out)


def imprimir_contrastes(linhas: list[dict], familia: bool) -> None:
    print(formatar_contrastes(linhas, familia))


def comparar(ag: dict[str, dict], cond: str, base: str) -> str:
    """Texto da comparacao (sem Holm)."""
    if cond not in ag or base not in ag:
        return f"condicao '{cond}' ou baseline '{base}' ausente (tem: {list(ag)})"
    return formatar_contrastes(contrastes(ag, cond, base), False)


COLUNAS_CONTRASTES = ["baseline", "condicao", "metrica", "n_base", "n_cond", "media_base", "media_cond", "n_pares",
                      "dif_media", "ic_lo", "ic_hi", "wilcoxon_p", "mw_u", "mw_p", "cliffs_delta", "fisher_p",
                      "teste_familia", "p_familia", "p_holm"]


def _cel(v) -> str:
    if isinstance(v, float):
        return "" if math.isnan(v) else f"{v:.4f}"
    return str(v)


def escrever_contrastes(linhas: list[dict], destino: Path) -> None:
    with destino.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUNAS_CONTRASTES)
        for l in linhas:
            w.writerow([_cel(l.get(c, "")) for c in COLUNAS_CONTRASTES])


LEGENDA_BOX = ("box: IQR", "line: median", "whiskers: 1.5 IQR", "circles: outliers")


def _legenda_boxplot(ax) -> None:
    from matplotlib.lines import Line2D
    from matplotlib.patches import Patch
    h = [Patch(facecolor="none", edgecolor="black", label=LEGENDA_BOX[0]),
         Line2D([], [], color="#d95f02", label=LEGENDA_BOX[1]),
         Line2D([], [], color="black", linewidth=0.8, label=LEGENDA_BOX[2]),
         Line2D([], [], color="black", marker="o", markerfacecolor="none", linestyle="", markersize=3, label=LEGENDA_BOX[3])]
    ax.legend(handles=h, loc="best", fontsize=5.5, frameon=False, handlelength=1.4)


def _rotulo_figura(cond: str, idioma: str) -> str:
    from textwrap import fill

    base, sep, sufixo = rotulo(cond, idioma).partition("[")
    linhas = [fill(base.replace("_", " "), width=9, break_on_hyphens=False)]
    if sep:
        linhas.append(fill(sep + sufixo, width=12, break_on_hyphens=False))
    return "\n".join(linhas)


def figuras(ag: dict[str, dict], saida: Path, campanha: str, rotulos: str = ROTULOS_PADRAO,
            ttd_metrica: str = "ttd_s", ttd_rotulo: str = "Time to detection (s)") -> list[str]:
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception as e:  # noqa: BLE001
        return [f"matplotlib indisponivel ({e}); figuras nao geradas"]
    plt.rcParams.update({"font.size": 8, "pdf.fonttype": 42, "figure.figsize": (4.2, 2.65)})
    feitos = []
    conds = list(ag)
    fig, ax = plt.subplots()
    srs = [100 * ag[c]["sr"] for c in conds]
    err = [[100 * (ag[c]["sr"] - ag[c]["sr_ic_lo"]) for c in conds], [100 * (ag[c]["sr_ic_hi"] - ag[c]["sr"]) for c in conds]]
    ax.bar([_rotulo_figura(c, rotulos) for c in conds], srs, yerr=err, capsize=3, color="#4C72B0")
    ax.set_ylabel("Success rate (%)"); ax.set_ylim(0, 100)
    fig.tight_layout(); f = saida / f"{campanha}_sr.pdf"; fig.savefig(f); plt.close(fig); feitos.append(str(f))
    for m, rot in ((ttd_metrica, ttd_rotulo), ("passos", ROTULO_EIXO_PASSOS)):
        dados = [ag[c]["metricas"][m]["valores"] for c in conds if m in ag[c]["metricas"]]
        if not dados:
            continue
        fig, ax = plt.subplots()
        nomes = [_rotulo_figura(c, rotulos) + (f"\n({ag[c]['ttd_alcance'][0]}/{ag[c]['ttd_alcance'][1]})" if m == TTD_C02 and ag[c].get("ttd_alcance") else "")
                 for c in conds if m in ag[c]["metricas"]]
        try:
            ax.boxplot(dados, tick_labels=nomes)  # matplotlib >= 3.9
        except TypeError:
            ax.boxplot(dados, labels=nomes)
        ax.set_ylabel(rot.replace(" / ", " /\n"), fontsize=7 if len(rot) > 30 else 8)  # duas linhas: cabe em coluna IEEE
        _legenda_boxplot(ax)
        fig.tight_layout()
        f = saida / f"{campanha}_{m}.pdf"; fig.savefig(f); plt.close(fig); feitos.append(str(f))
    return feitos


CAMPOS_VLM_CSV = [
    ("perception_mode", ("config", "perception_mode")),
    ("vlm_chamadas", ("vlm", "chamadas")),
    ("vlm_chamadas_visao", ("vlm", "chamadas_visao")),
    ("vlm_backend_trocado", ("vlm", "backend_trocado")),
    ("vlm_backend_usado", ("vlm", "backend_usado")),
    ("gt_session_id", ("config", "ground_truth", "session_id")),
]
COLUNAS_VLM = [n for n, _ in CAMPOS_VLM_CSV] + ["vlm_latencia_media_ms"]


def _lat_media(r: dict):
    lat = _get(r, ("vlm", "latencias_ms"))
    return f"{st.mean(lat):.1f}" if isinstance(lat, list) and lat else ""


def imprimir_vlm(v: dict) -> None:
    if not v["n_com_bloco"]:
        print("  vlm: sem bloco vlm nas runs (manifests antigos)")
        return
    print(f"  vlm: runs={v['n_runs']} sem_telemetria={v['n_sem_telemetria']} backend_trocado={v['n_backend_trocado']} "
          f"trocas_chave={v['trocas_chave']} trocas_backend={v['trocas_backend']}")
    for m, x in v["metricas"].items():
        print(f"    {m:22s} n={x['n']:3d} media={x['media']:.2f} dp={fmt(x['dp'], 2)} IC95=[{fmt(x['ic_lo'], 2)}, {fmt(x['ic_hi'], 2)}] {x['unidade']}")
    if "latencia_pooled_ms" in v:
        lp = v["latencia_pooled_ms"]
        print(f"    latencia (todas as chamadas) n={lp['n']} p50={lp['p50']:.0f} ms p95={lp['p95']:.0f} ms")
    print("    tokens: " + (", ".join(f"{k}={x:g}" for k, x in v["tokens"].items()) if v["tokens"] else "nao gravados no manifest"))
    if v["confirmacoes_por_backend"]:
        print("    confirmacoes por backend: " + ", ".join(f"{k}={n}" for k, n in sorted(v["confirmacoes_por_backend"].items())))


def _contrastes_pedidos(ag: dict, condicao: str, baselines: list[str], familia: bool) -> list[dict]:
    """Linhas de contraste de `condicao` contra cada baseline pedido (avisa e pula os ausentes)."""
    linhas: list[dict] = []
    for base in baselines:
        if condicao not in ag or base not in ag:
            print(f"\ncondicao '{condicao}' ou baseline '{base}' ausente (tem: {list(ag)})")
            continue
        print()
        linhas += contrastes(ag, condicao, base)
    if linhas and familia:
        aplicar_holm(linhas)
    return linhas


def _exportar(a: argparse.Namespace, ag: dict, runs: list[dict], linhas_contr: list[dict]) -> None:
    """Grava CSV/contrastes/tex/figuras em `a.saida` conforme as flags."""
    saida = a.saida
    saida.mkdir(parents=True, exist_ok=True)
    nome = a.campanha.name
    if a.csv:
        with (saida / "resumo.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["condicao", "n", "sucessos", "sr", "sr_ic_lo", "sr_ic_hi", "metrica", "n_metrica", "media", "dp", "mediana", "ic_lo", "ic_hi", "unidade", "relogio", "detector"])
            for cond, r in ag.items():
                if not r["metricas"]:
                    w.writerow([cond, r["n"], r["sucessos"], f"{r['sr']:.4f}", f"{r['sr_ic_lo']:.4f}", f"{r['sr_ic_hi']:.4f}"] + [""] * 8 + ["+".join(r["relogios"]), r["detector"]])
                for m, v in r["metricas"].items():
                    w.writerow([cond, r["n"], r["sucessos"], f"{r['sr']:.4f}", f"{r['sr_ic_lo']:.4f}", f"{r['sr_ic_hi']:.4f}", m, v["n"], f"{v['media']:.4f}", _cel(v["dp"]), f"{v['mediana']:.4f}", f"{v['ic_lo']:.4f}", f"{v['ic_hi']:.4f}", v["unidade"], "+".join(r["relogios"]), r["detector"]])
        with (saida / "runs.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            # coluna da grade da baseline (rodada 4 da #130): so quando ALGUMA run a traz; sem ela o runs.csv e o de antes, byte a byte
            grade = {m: c for m, c in METRICAS_GRADE.items() if any(_get(r, c[0]) is not None for r in runs)}
            w.writerow(["run", "condicao", "seed", "valida", "relogio", "sucesso", "sucesso_sem_tempo", "termino"] + list(METRICAS) + list(grade) + COLUNAS_VLM)
            for r in runs:
                w.writerow([r["_dir"], r["condicao"], r["seed"], r.get("valida", True), relogio_efetivo(r), r["resultado"]["sucesso"],
                           r["resultado"].get("sucesso_sem_tempo", ""), r["resultado"].get("termino", "")]
                           + [_get(r, METRICAS[m][0], "") for m in METRICAS]
                           + [_get(r, grade[m][0], "") for m in grade]
                           + [_get(r, caminho, "") for _, caminho in CAMPOS_VLM_CSV] + [_lat_media(r)])
        with (saida / "vlm.csv").open("w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["condicao", "n_runs", "n_sem_telemetria", "n_backend_trocado", "trocas_chave", "trocas_backend",
                        "metrica", "n", "media", "dp", "ic_lo", "ic_hi", "unidade", "tokens_prompt", "tokens_completion", "tokens_total"])
            for cond, r in ag.items():
                v = r["vlm"]
                tk = [v["tokens"].get(k, "") for k in ("tokens_prompt", "tokens_completion", "tokens_total")]
                base = [cond, v["n_runs"], v["n_sem_telemetria"], v["n_backend_trocado"], v["trocas_chave"], v["trocas_backend"]]
                for m, x in v["metricas"].items():
                    w.writerow(base + [m, x["n"], f"{x['media']:.4f}", _cel(x["dp"]), f"{x['ic_lo']:.4f}", f"{x['ic_hi']:.4f}", x["unidade"]] + tk)
                if not v["metricas"]:
                    w.writerow(base + [""] * 7 + tk)
        print(f"csv: {saida / 'resumo.csv'}, {saida / 'runs.csv'}, {saida / 'vlm.csv'}")
    if linhas_contr:
        escrever_contrastes(linhas_contr, saida / "contrastes.csv")
        print(f"contrastes: {saida / 'contrastes.csv'}")
    if getattr(a, "plano_c02", None) is not None:
        escrever_plano_c02(a.plano_c02, saida / "plano_c02.csv")
        print(f"plano c02: {saida / 'plano_c02.csv'}")
    if a.latex:
        projecao = getattr(a, "projecao_dados", None)
        c02 = getattr(a, "plano_c02", None) is not None   # c02: TTD pela 1a confirmacao VERDADEIRA, com censura declarada (#119)
        (saida / "tabela.tex").write_text(tabela_latex(ag, nome, a.rotulos, projecao, *((TTD_C02, NOTA_TTD_C02) if c02 else ())), encoding="utf-8")
        print(f"latex: {saida / 'tabela.tex'}")
        if projecao:
            (saida / "tabela_projecao.tex").write_text(tabela_projecao_latex(ag, projecao, nome, a.rotulos), encoding="utf-8")
            print(f"latex: {saida / 'tabela_projecao.tex'}")
    if a.figuras:
        for f in figuras(ag, saida, nome, a.rotulos, *((TTD_C02, ROTULO_TTD_C02) if getattr(a, "plano_c02", None) is not None else ())):
            print("figura:", f)


# ---------- reescoragem exploratoria do vlm_only: "y/10" (#129) ----------
# ANALISE SECUNDARIA DECLARADA, fora das familias (protocolo.md §0, politica (b'): "fica como analise secundaria/futura, fora do protocolo"; mesmo
# padrao da reescoragem por projecao da c01). NUNCA substitui o criterio pre-registrado (IoU >= 0,5 contra a instancia de uma vitima, como veio):
# so LE as runs e grava um CSV proprio. Nada aqui e chamado pela analise confirmatoria, e nao ha opcao que a troque.
# Fato verificado (#129): nas 10 confirmacoes do vlm_only o eixo x casa com a vitima em 1 a 4 px e o y emitido e ~10x o y real quando a vitima
# esta no topo do quadro; `confirmacao_instancia.py` converte `norm * h` sem fator (o `raw_answer` guardado prova que o proprio modelo emitiu o
# valor). A reescoragem divide y1 e y2 por 10 e mantem x: e uma hipotese de leitura do padrao ("reescoragem com y/10"), NAO um fato sobre o
# mecanismo interno do modelo.
Y_DIVISOR_REESCORAGEM = 10.0
IOU_INSTANCIA_MIN_REESCORAGEM = 0.5       # = run_manifest.IOU_INSTANCIA_MIN (o limiar pre-registrado)
TOL_EMPATE_IOU_REESCORAGEM = 1e-9         # = confirmacao_instancia.TOL_EMPATE_IOU
ALTURA_QUADRO_PX_C02 = 540.0              # camera 960x540 (protocolo §2): so para as colunas normalizadas; o IoU independe dela
LARGURA_QUADRO_PX_C02 = 960.0
ARQUIVO_GT_FRAMES = "gt_frames.jsonl"
ROTULO_REESCORAGEM_Y = "exploratoria_secundaria"
CABECALHO_REESCORAGEM_Y = (
    "# ANALISE EXPLORATORIA SECUNDARIA (#129), FORA das familias confirmatoria e exploratoria do protocolo c02: NAO substitui o criterio pre-registrado.",
    "# O resultado pre-registrado e o das colunas `*_como_veio` (IoU >= 0,5 contra a instancia de uma vitima, sem reescorar); resumo.csv, runs.csv e H1-H3/S1-S7 nao usam este arquivo.",
    f"# Reescoragem com y/10: y1 e y2 da caixa do VLM divididos por {Y_DIVISOR_REESCORAGEM:g}, x intacto, IoU recalculado contra as instancias do GT do MESMO quadro (gt_frames.jsonl).",
    "# Hipotese de leitura do padrao observado (x casa, y ~10x); nao e afirmacao sobre o mecanismo interno do modelo.",
    "# `passa_alguma_leitura` escolhe, por confirmacao, a melhor das duas leituras COM acesso ao GT: e um LIMITE SUPERIOR descritivo, nao uma estimativa de SR.",
)
COLUNAS_REESCORAGEM_Y = [
    "analise", "run", "seed", "condicao", "confirmacao", "frame_t_sim", "classe_como_veio", "iou_como_veio", "iou_vitima_como_veio",
    "passa_como_veio", "iou_vitima_reescorado_y10", "classe_reescorada_y10", "passa_reescorado_y10", "passa_alguma_leitura",
    "y1_modelo_px", "y1_modelo_norm", "y1_vitima_px", "y1_vitima_norm", "fator_y1_modelo_sobre_vitima", "vitima_referencia",
    "confere_manifest", "motivo",
]


def _iou_caixas(a: list[float], b: list[float]) -> float:
    """IoU de duas caixas [x1, y1, x2, y2] em pixels (espelha `confirmacao_instancia.iou_xyxy`)."""
    iw = min(a[2], b[2]) - max(a[0], b[0])
    ih = min(a[3], b[3]) - max(a[1], b[1])
    if iw <= 0 or ih <= 0:
        return 0.0
    inter = iw * ih
    uniao = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / uniao if uniao > 0 else 0.0


def _sobreposicao_x(a: list[float], b: list[float]) -> float:
    """IoU unidimensional em x: desempata a vitima de referencia quando o IoU 2D e 0 nas duas leituras."""
    inter = min(a[2], b[2]) - max(a[0], b[0])
    uniao = max(a[2], b[2]) - min(a[0], b[0])
    return inter / uniao if inter > 0 and uniao > 0 else 0.0


def reescorar_caixa_y(box: list[float], divisor: float = Y_DIVISOR_REESCORAGEM) -> list[float]:
    """Caixa com y1 e y2 divididos por `divisor`; x1 e x2 intactos."""
    return [box[0], box[1] / divisor, box[2], box[3] / divisor]


def _classe_pela_regra(caixa: list[float], instancias: list[dict]) -> tuple[str, float]:
    """(classe, iou maximo) pela MESMA regra de producao (`confirmacao_instancia.instancia_da_caixa`): a instancia de maior IoU decide se IoU >= 0,5;
    abaixo disso `nenhuma`; instancias de classes diferentes empatadas no topo = `empate_iou` (nao pontua como vitima)."""
    ious = [(_iou_caixas(caixa, i["bbox"]), i) for i in instancias]
    iou = max((v for v, _ in ious), default=0.0)
    if not ious or iou < IOU_INSTANCIA_MIN_REESCORAGEM:
        return "nenhuma", iou
    topo = [i for v, i in ious if iou - v <= TOL_EMPATE_IOU_REESCORAGEM]
    if len({str(i["classe"]) for i in topo}) > 1:
        return "empate_iou", iou
    return str(min(topo, key=lambda i: str(i["prim"]))["classe"]), iou


@lru_cache(maxsize=256)
def _gt_frames_da_run(caminho: str) -> dict[int, list[dict]] | None:
    """{chave_ns: instancias} dos quadros `casado` de `gt_frames.jsonl` (None se o arquivo nao existe ou nao le)."""
    try:
        linhas = Path(caminho).read_text(encoding="utf-8").splitlines()
    except OSError:
        return None
    out: dict[int, list[dict]] = {}
    for ln in linhas:
        if not ln.strip():
            continue
        try:
            q = json.loads(ln)
        except ValueError:
            return None
        if isinstance(q, dict) and q.get("estado") == "casado" and isinstance(q.get("chave_ns"), int) and isinstance(q.get("instancias"), list):
            out[q["chave_ns"]] = q["instancias"]
    return out


def _instancias_do_quadro(frames: dict[int, list[dict]] | None, frame_t_sim: object) -> list[dict] | None:
    """Instancias do GT do quadro da confirmacao: `chave_ns` = `header.stamp` do `image_raw` em ns = `frame_t_sim` em s (tolerancia 1 us)."""
    if frames is None or not _num(frame_t_sim):
        return None
    chave = int(round(float(frame_t_sim) * 1e9))
    for c in (chave, *(chave + d for d in range(-1000, 1001, 1))):
        if c in frames:
            inst = frames[c]
            ok = all(isinstance(i, dict) and _caixa_px_valida(i.get("bbox")) and "classe" in i and "prim" in i for i in inst)
            return inst if ok else None
    return None


def _vitima_de_referencia(box_resc: list[float], vitimas: list[dict]) -> dict | None:
    """Vitima do quadro mais proxima da caixa reescorada: maior IoU 2D e, no empate (ex.: 0), maior sobreposicao em x; depois o menor `prim`."""
    if not vitimas:
        return None
    return max(vitimas, key=lambda v: (_iou_caixas(box_resc, v["bbox"]), _sobreposicao_x(box_resc, v["bbox"]), [-ord(ch) for ch in str(v["prim"])]))


def _fmt_num(v, nd: int = 4):
    return "" if v is None else round(float(v), nd)


def linhas_reescoragem_y(runs: list[dict], campanha: Path) -> list[dict]:
    """Uma linha por confirmacao com `box_origem = vlm` das runs validas. NAO altera `runs`. Sem GT do quadro: linha com `motivo` e sem IoU."""
    linhas: list[dict] = []
    for r in runs:
        if not r.get("valida", True):
            continue
        confs = _get(r, ("deteccao", "confirmacoes"), []) or []
        frames = _gt_frames_da_run(str(campanha / r["_dir"] / ARQUIVO_GT_FRAMES)) if any(
            isinstance(c, dict) and c.get("box_origem") == "vlm" for c in confs) else None
        for k, c in enumerate(confs):
            if not isinstance(c, dict) or c.get("box_origem") != "vlm":
                continue
            box = c.get("box")
            linha: dict = {"analise": ROTULO_REESCORAGEM_Y, "run": r["_dir"], "seed": r.get("seed"), "condicao": r["condicao"], "confirmacao": k,
                           "frame_t_sim": c.get("frame_t_sim"), "classe_como_veio": c.get("classe_instancia"),
                           "iou_como_veio": c.get("iou_instancia"), "passa_como_veio": c.get("classe_instancia") == "vitima"}
            if not _caixa_px_valida(box):
                linhas.append({**linha, "motivo": "sem_caixa_valida"})
                continue
            inst = _instancias_do_quadro(frames, c.get("frame_t_sim"))
            if inst is None:
                linhas.append({**linha, "y1_modelo_px": _fmt_num(box[1], 2), "motivo": "sem_gt_do_quadro"})
                continue
            resc = reescorar_caixa_y([float(x) for x in box])
            vitimas = [i for i in inst if i["classe"] == "vitima"]
            ref = _vitima_de_referencia(resc, vitimas)
            classe0, iou_max0 = _classe_pela_regra([float(x) for x in box], inst)
            classe1, _ = _classe_pela_regra(resc, inst)
            iou_v0 = max((_iou_caixas([float(x) for x in box], v["bbox"]) for v in vitimas), default=0.0)
            iou_v1 = max((_iou_caixas(resc, v["bbox"]) for v in vitimas), default=0.0)
            passa1 = classe1 == "vitima"
            # `iou_instancia` do manifest e o maximo sobre TODAS as instancias; o recomputado tem de bater (confere o pareamento quadro x GT)
            confere = (c.get("iou_instancia") is None) or (_num(c.get("iou_instancia")) and abs(float(c["iou_instancia"]) - iou_max0) < 1e-6)
            y1v = float(ref["bbox"][1]) if ref else None
            linhas.append({**linha, "iou_vitima_como_veio": _fmt_num(iou_v0), "iou_vitima_reescorado_y10": _fmt_num(iou_v1),
                           "classe_reescorada_y10": classe1, "passa_reescorado_y10": passa1,
                           "passa_alguma_leitura": bool(linha["passa_como_veio"] or passa1),
                           "y1_modelo_px": _fmt_num(box[1], 2), "y1_modelo_norm": _fmt_num(float(box[1]) / ALTURA_QUADRO_PX_C02),
                           "y1_vitima_px": _fmt_num(y1v, 2), "y1_vitima_norm": _fmt_num(None if y1v is None else y1v / ALTURA_QUADRO_PX_C02),
                           "fator_y1_modelo_sobre_vitima": _fmt_num(float(box[1]) / y1v, 2) if y1v else "",
                           "vitima_referencia": ref["prim"] if ref else "", "confere_manifest": bool(confere),
                           "motivo": "" if classe0 == c.get("classe_instancia") or c.get("classe_instancia") is None else "classe_recomputada_difere_do_manifest"})
    return linhas


def resumo_reescoragem_y(linhas: list[dict]) -> str:
    """Contagens por confirmacao e por run (so descritivo; o SR pre-registrado e o do `resumo.csv`)."""
    n = len(linhas)
    com_gt = [l for l in linhas if "passa_reescorado_y10" in l]
    runs_conf = sorted({l["run"] for l in linhas})
    como_veio = sorted({l["run"] for l in linhas if l["passa_como_veio"] is True})
    y10 = sorted({l["run"] for l in com_gt if l["passa_reescorado_y10"] is True})
    qualquer = sorted({l["run"] for l in com_gt if l["passa_alguma_leitura"] is True} | set(como_veio))
    return (f"  reescoragem y/10 (EXPLORATORIA, #129; nao substitui o pre-registrado): {n} confirmacao(oes) com box_origem=vlm em {len(runs_conf)} run(s); "
            f"{len(com_gt)} com GT do quadro; passam o limiar como veio: {len(como_veio)} run(s); com y/10: {len(y10)} run(s); "
            f"em alguma das duas leituras (limite superior): {len(qualquer)} run(s)")


def adicionar_flag_reescoragem_y(ap: argparse.ArgumentParser) -> None:
    """A UNICA opcao da CLI sobre a reescoragem: so GRAVA um CSV adicional; nenhuma troca o criterio pre-registrado."""
    ap.add_argument("--reescoragem-y", action="store_true", dest="reescoragem_y",
                    help="ANALISE SECUNDARIA EXPLORATORIA (#129; exige --saida): grava reescoragem_y.csv com o IoU de cada confirmacao `box_origem=vlm` "
                         "recalculado com y/10 (x intacto). So le as runs; nunca altera resumo, runs.csv nem H1-H3/S1-S7 e nao troca o criterio "
                         "pre-registrado")


def emitir_reescoragem_y(runs: list[dict], campanha: Path, saida: Path) -> None:
    """Calcula, grava `reescoragem_y.csv` em `saida` e imprime o resumo. So LE `runs`; e a UNICA chamada da reescoragem na CLI (teste confere)."""
    linhas = linhas_reescoragem_y(runs, campanha)
    escrever_reescoragem_y(linhas, saida / "reescoragem_y.csv")
    print(f"reescoragem exploratoria (y/10): {saida / 'reescoragem_y.csv'}")
    print(resumo_reescoragem_y(linhas))


def escrever_reescoragem_y(linhas: list[dict], destino: Path) -> None:
    """`reescoragem_y.csv`: cabecalho de comentarios `#` (rotulo exploratorio) + a tabela; uma coluna `analise` em toda linha."""
    destino.parent.mkdir(parents=True, exist_ok=True)
    with destino.open("w", newline="", encoding="utf-8") as f:
        for ln in CABECALHO_REESCORAGEM_Y:
            f.write(ln + "\n")
        f.write("# resumo: " + resumo_reescoragem_y(linhas).strip() + "\n")
        w = csv.DictWriter(f, fieldnames=COLUNAS_REESCORAGEM_Y, extrasaction="raise", lineterminator="\n")
        w.writeheader()
        for l in linhas:
            w.writerow({c: ("" if l.get(c) is None else l[c]) for c in COLUNAS_REESCORAGEM_Y})


# ---------- plano pre-registrado da c02 (#119; runs/c02_deslizamento/protocolo.md §1 e errata 3) ----------
# So roda com `--protocolo c02`. Sem a flag nada daqui e chamado e a saida da c01 e identica byte a byte (teste de regressao).
PROTOCOLO_C02 = "c02"
PERFIL_C02 = "c02"                    # config.perfil_cenario das runs da c02
ALFA_C02 = 0.05                       # nivel da familia confirmatoria Holm (unilateral nas hipoteses direcionais)
FAMILIA_CONF_C02 = "confirmatoria"    # H1a, H1b, H2, H3: Holm fechada, decisao (errata 4, #120)
FAMILIA_EXPL_C02 = "exploratoria"     # S1-S7: p bruto, sem ajuste e sem decisao (errata 4, #120)
MARGEM_SR_C02 = 0.10                  # H1: margem de nao inferioridade do SR (10 p.p.)
N_MIN_PARES_C02 = 6                   # abaixo disso o contraste e INSUFICIENTE: sem p; na familia confirmatoria conta como p=1 (k fixo)
ORCAMENTO_S_C02 = 600.0               # TTD restrito: runs sem confirmacao verdadeira ate aqui sao censuradas neste valor
SEEDS_PLANEJADAS_C02 = 12
CONDICOES_C02 = ("hibrido", "vlm_only", "yolo_only", "varredura_fixa")
METRICAS_C02 = {"sr": "SR", "fp": "falsos positivos por missao", "visao": "tentativas de visao (vlm.chamadas_visao)",
                "abst": "abstencoes", "ttd": "TTD restrito (1a confirmacao verdadeira, censura em 600 s)"}
ALTERNATIVAS_C02 = {"nao_inferior": "H1: dif > -margem", "maior": "cond > base", "menor": "cond < base", "bilateral": "cond != base"}


def _spec_c02(id_: str, hipotese: str, familia: str, metrica: str, cond: str, base: str, alt: str, margem: float | None = None) -> dict:
    return {"id": id_, "hipotese": hipotese, "familia": familia, "metrica": metrica, "cond": cond, "base": base, "alt": alt, "margem": margem}


# Duas familias (errata 4, #120). A confirmatoria e a UNICA com Holm e decisao e e FECHADA: k = numero de contrastes confirmatorios,
# independente de quantos tenham dados (insuficiente = p 1). A exploratoria (S1-S7) nunca entra no Holm.
CONTRASTES_C02 = (
    _spec_c02("H1a", "H1 (SR): SR(hibrido) >= SR(vlm_only) - 10 p.p.", FAMILIA_CONF_C02, "sr", "hibrido", "vlm_only", "nao_inferior", MARGEM_SR_C02),
    _spec_c02("H1b", "H1 (visao): tentativas de visao(hibrido) < (vlm_only)", FAMILIA_CONF_C02, "visao", "hibrido", "vlm_only", "menor"),
    _spec_c02("H2", "H2: FP(hibrido) < FP(yolo_only)", FAMILIA_CONF_C02, "fp", "hibrido", "yolo_only", "menor"),
    _spec_c02("H3", "H3: SR(hibrido) > SR(varredura_fixa)", FAMILIA_CONF_C02, "sr", "hibrido", "varredura_fixa", "maior"),
    _spec_c02("S1", "secundario: SR(hibrido) vs SR(yolo_only)", FAMILIA_EXPL_C02, "sr", "hibrido", "yolo_only", "bilateral"),
    _spec_c02("S2", "secundario: FP(hibrido) vs FP(vlm_only)", FAMILIA_EXPL_C02, "fp", "hibrido", "vlm_only", "bilateral"),
    _spec_c02("S3", "secundario: FP(hibrido) vs FP(varredura_fixa)", FAMILIA_EXPL_C02, "fp", "hibrido", "varredura_fixa", "bilateral"),
    _spec_c02("S4", "secundario: TTD(hibrido) vs TTD(vlm_only)", FAMILIA_EXPL_C02, "ttd", "hibrido", "vlm_only", "bilateral"),
    _spec_c02("S5", "secundario: TTD(hibrido) vs TTD(yolo_only)", FAMILIA_EXPL_C02, "ttd", "hibrido", "yolo_only", "bilateral"),
    _spec_c02("S6", "secundario: TTD(hibrido) vs TTD(varredura_fixa)", FAMILIA_EXPL_C02, "ttd", "hibrido", "varredura_fixa", "bilateral"),
    _spec_c02("S7", "secundario: abstencoes(hibrido) vs abstencoes(vlm_only)", FAMILIA_EXPL_C02, "abst", "hibrido", "vlm_only", "bilateral"),
)
# FAMILIA CONFIRMATORIA PROPRIA DA EMENDA 2 (k = 1; decisao do pesquisador em 2026-12-04, ANTES de existir qualquer missao pos-emenda): H3e2 =
# SR(hibrido) > SR(varredura_fixa[emenda2]); nula: SR(hibrido) <= SR(baseline nova); McNemar exato condicional unilateral, alfa 0,05, pareado por
# seed, n minimo de 6 pares. NAO entra no Holm de k=4 e nao altera nada da familia congelada (H1a, H1b, H2, H3, S1-S7): ficam FORA de
# `CONTRASTES_C02`, e `K_FAMILIA_C02` continua 4. Holm de uma hipotese = o proprio p. So aparece no plano quando ha run `varredura_fixa[emenda2]`.
FAMILIA_CONF_E2_C02 = "confirmatoria_emenda2"
COND_E2_C02 = "varredura_fixa" + SUFIXO_EMENDA2
K_FAMILIA_E2_C02 = 1
CONTRASTE_E2_C02 = _spec_c02("H3e2", "H3e2 (Emenda 2): SR(hibrido) > SR(varredura_fixa[emenda2])", FAMILIA_CONF_E2_C02, "sr", "hibrido", COND_E2_C02, "maior")
K_FAMILIA_C02 = sum(1 for s_ in CONTRASTES_C02 if s_["familia"] == FAMILIA_CONF_C02)    # 4 (H1a, H1b, H2, H3)
N_EXPLORATORIOS_C02 = len(CONTRASTES_C02) - K_FAMILIA_C02                              # 7 (S1-S7)
HIPOTESES_C02 = (("H1", ("H1a", "H1b")), ("H2", ("H2",)), ("H3", ("H3",)))   # H1 e conjuncao (interseccao-uniao)


def _chave_seed(s_) -> tuple:
    """Ordem das seeds: numericas pelo valor (1, 2, ..., 10, 11), as demais pelo texto depois delas."""
    return (0, s_, "") if isinstance(s_, (int, float)) and not isinstance(s_, bool) else (1, 0, str(s_))


def _dist_soma_postos(dobro: list[int]) -> dict[int, int]:
    """Contagem das somas de postos (x2, inteiros) dos subconjuntos: distribuicao nula condicional do Wilcoxon."""
    cont = {0: 1}
    for r in dobro:
        nxt = dict(cont)
        for s_, c in cont.items():
            nxt[s_ + r] = nxt.get(s_ + r, 0) + c
        cont = nxt
    return cont


def wilcoxon_unilateral_p(d: list[float], alternativa: str) -> float:
    """p do Wilcoxon de postos sinalizados sobre as diferencas `d` (zeros descartados; postos medios nos empates).
    `maior`: mediana das diferencas > 0; `menor`: < 0; `bilateral`: `wilcoxon_pareado`. Exato ate 25 nao nulos, senao normal com
    continuidade e correcao de empates. Sem diferenca nao nula = 1,0 (nenhuma evidencia)."""
    nz = [x for x in d if x != 0]
    n = len(nz)
    if n == 0:
        return 1.0
    if alternativa == "bilateral":
        return wilcoxon_pareado(d)[1]
    if alternativa not in ("maior", "menor"):
        raise ValueError(f"alternativa desconhecida: {alternativa!r}")
    ranks, empates = _postos([abs(x) for x in nz])
    w = sum(r for r, x in zip(ranks, nz) if x > 0)
    if n <= 25:
        cont = _dist_soma_postos([int(round(2 * r)) for r in ranks])
        obs = int(round(2 * w))
        p = sum(c for s_, c in cont.items() if (s_ >= obs if alternativa == "maior" else s_ <= obs)) / 2 ** n
        return min(1.0, p)
    mu = n * (n + 1) / 4
    var = n * (n + 1) * (2 * n + 1) / 24 - sum(t ** 3 - t for t in empates) / 48
    if var <= 0:
        return 1.0
    z = ((w - mu - 0.5) if alternativa == "maior" else (mu - w - 0.5)) / math.sqrt(var)
    return min(1.0, 0.5 * math.erfc(z / math.sqrt(2)))


def mcnemar_exato(n10: int, n01: int, alternativa: str) -> float:
    """McNemar exato (condicional nos pares discordantes; Binomial(m, 1/2)). n10 = cond acerta e base falha; n01 = o inverso.
    `maior`: cond > base (P(X >= n10)); `menor`: P(X <= n10); `bilateral`: min(1, 2 min(caudas)). Sem discordantes = 1,0."""
    m = n10 + n01
    if m == 0:
        return 1.0
    ge = sum(math.comb(m, k) for k in range(n10, m + 1)) / 2 ** m
    le = sum(math.comb(m, k) for k in range(0, n10 + 1)) / 2 ** m
    if alternativa == "maior":
        return min(1.0, ge)
    if alternativa == "menor":
        return min(1.0, le)
    if alternativa == "bilateral":
        return min(1.0, 2 * min(ge, le))
    raise ValueError(f"alternativa desconhecida: {alternativa!r}")


def _escore_nao_inferioridade(a: int, b: int, n: int, margem: float) -> float:
    """Estatistica de escore de Tango para H0: p10 - p01 = -margem, com a variancia estimada pela maxima verossimilhanca RESTRITA a H0
    (p10 = t, p01 = t + margem, p00 = 1 - 2t - margem; t = raiz positiva de 2n t^2 - K t - a margem (1 - margem) = 0)."""
    u, c = 1.0 - margem, n - a - b
    k = a * (u - 2 * margem) + b * u - 2 * c * margem
    t = (k + math.sqrt(k * k + 8 * n * a * margem * u)) / (4 * n)
    t = min(max(t, 0.0), u / 2)
    return ((a - b) + n * margem) / math.sqrt(n * (2 * t + margem - margem * margem))


@lru_cache(maxsize=16)
def _p_nao_inferioridade(n: int, margem: float, passos: int = 2000) -> dict:
    """{(n10, n01): p} do teste exato incondicional de nao inferioridade: ordena as saidas (n10, n01) pelo escore de Tango e, para cada
    saida, toma o SUP sobre o parametro de perturbacao t (grade de `passos`+1 pontos) da probabilidade, na fronteira da nula
    (p10 = t, p01 = t + margem), de uma saida com escore >= o observado (empates de escore juntos)."""
    saidas = [(a, b) for a in range(n + 1) for b in range(n - a + 1)]
    escore = {s_: round(_escore_nao_inferioridade(s_[0], s_[1], n, margem), 9) for s_ in saidas}
    grupos: list[list[tuple[int, int]]] = []
    for s_ in sorted(saidas, key=lambda x: -escore[x]):
        if grupos and escore[grupos[-1][0]] == escore[s_]:
            grupos[-1].append(s_)
        else:
            grupos.append([s_])
    coef = {(a, b): math.comb(n, a) * math.comb(n - a, b) for a, b in saidas}
    sup = {s_: 0.0 for s_ in saidas}
    hi = (1.0 - margem) / 2
    for i in range(passos + 1):
        t = hi * i / passos
        p10, p01, p00 = t, t + margem, max(0.0, 1.0 - 2 * t - margem)
        acc = 0.0
        for g in grupos:
            for a, b in g:
                acc += coef[(a, b)] * p10 ** a * p01 ** b * p00 ** (n - a - b)
            for s_ in g:
                if acc > sup[s_]:
                    sup[s_] = acc
    return {s_: min(1.0, v) for s_, v in sup.items()}


def nao_inferioridade_pareada_exata(n10: int, n01: int, n: int, margem: float = MARGEM_SR_C02) -> float:
    """p unilateral EXATO (incondicional) da nao inferioridade do SR pareado por seed: H0 dif <= -margem contra H1 dif > -margem,
    dif = (n10 - n01) / n (n10 = cond acerta e base falha; n01 = o inverso). Saidas ordenadas pelo escore de Tango (variancia restrita
    a H0); p = sup, sobre a frequencia de discordantes (parametro de perturbacao), da probabilidade de uma saida tao extrema na
    fronteira da nula. Nao e o McNemar (que testa dif = 0 e condiciona nos discordantes: com margem != 0 a lei dos discordantes
    depende do parametro de perturbacao, por isso o sup). Tudo concordante NAO rejeita com n pequeno: ver `resolucao_*`."""
    if not 0 < margem < 1:
        raise ValueError("margem deve estar em (0, 1)")
    if n < 1 or n10 < 0 or n01 < 0 or n10 + n01 > n:
        raise ValueError(f"contagens invalidas: n10={n10} n01={n01} n={n}")
    return _p_nao_inferioridade(n, margem)[(n10, n01)]


def resolucao_nao_inferioridade(n: int, margem: float = MARGEM_SR_C02, alfa: float = ALFA_C02) -> dict[int, int]:
    """Resolucao do teste com `n` pares: {n01: menor n10 com p < alfa} (so os n01 em que alguma saida rejeita; {} = nenhuma saida rejeita).
    O que fica fora e INCONCLUSIVO, nunca 'equivalente'. Ex. (n=12, margem 10 p.p., alfa 0,05): n01 = 0 exige n10 >= 2."""
    tabela = _p_nao_inferioridade(n, margem)
    out: dict[int, int] = {}
    for b in range(n + 1):
        a = next((a for a in range(n - b + 1) if tabela[(a, b)] < alfa), None)
        if a is not None:
            out[b] = a
    return out


def plano_c02_series(runs: list[dict]) -> dict[str, dict]:
    """Valores por seed e condicao das runs VALIDAS: {cond: {"series": {metrica: {seed: valor}}, "evento": {seed: bool},
    "repetidas": [seeds], "seeds": [seeds], "n": n_runs}}. Seeds com mais de uma run valida na condicao ficam fora (sem
    pareamento unico; listadas); valor ausente (ex.: sem telemetria do VLM) deixa a seed fora SO daquela metrica."""
    por_cond: dict[str, dict] = {}
    for r in runs:
        if r.get("valida", True):
            por_cond.setdefault(r["condicao"], []).append(r)
    out: dict[str, dict] = {}
    for cond, rs in por_cond.items():
        por_seed: dict = {}
        for r in rs:
            por_seed.setdefault(r.get("seed"), []).append(r)
        series: dict[str, dict] = {m: {} for m in METRICAS_C02}
        evento: dict = {}
        repetidas = sorted((s_ for s_, v in por_seed.items() if len(v) > 1), key=_chave_seed)
        for s_, v in por_seed.items():
            if s_ is None or len(v) != 1:
                continue
            r = v[0]
            series["sr"][s_] = 1.0 if r["resultado"].get("sucesso") is True else 0.0
            for m, caminho in (("fp", ("deteccao", "falsos_positivos")), ("visao", ("vlm", "chamadas_visao")),
                               ("abst", ("deteccao", "abstencoes"))):
                x = _get(r, caminho)
                if _num(x):
                    series[m][s_] = float(x)
            tv = _get(r, ("resultado", "t_primeira_verdadeira_s"))
            alcancou = _num(tv) and 0 <= tv <= ORCAMENTO_S_C02
            series["ttd"][s_] = float(tv) if alcancou else ORCAMENTO_S_C02
            evento[s_] = bool(alcancou)
        out[cond] = {"series": series, "evento": evento, "repetidas": repetidas,
                     "seeds": sorted((s_ for s_ in por_seed if s_ is not None), key=_chave_seed), "n": len(rs)}
    return out


def plano_c02_testar(spec: dict, dados: dict[str, dict]) -> dict:
    """Um contraste do plano: pares COMPLETOS por seed (cond e base com valor valido), diferenca cond - base, IC 95 % bootstrap
    percentil (2000 reamostragens dos pares, semente fixa) e o teste da `spec`. Menos de `N_MIN_PARES_C02` pares = insuficiente."""
    nan = float("nan")
    cond, base, met = spec["cond"], spec["base"], spec["metrica"]
    out = {**spec, "n_pares": 0, "seeds_fora": [], "media_cond": nan, "media_base": nan, "dif_media": nan, "ic_lo": nan, "ic_hi": nan,
           "teste": "", "p_bruto": nan, "p_holm": nan, "suficiente": False, "n10": "", "n01": ""}
    ausentes = [c for c in (cond, base) if c not in dados]
    visto: set = set()
    for c in (cond, base):
        if c in dados:
            visto |= set(dados[c]["seeds"]) | set(dados[c]["repetidas"])
    if ausentes:
        out["teste"] = f"condicao ausente: {', '.join(ausentes)}"
        out["seeds_fora"] = sorted(visto, key=_chave_seed)
        return out
    a, b = dados[cond]["series"][met], dados[base]["series"][met]
    comuns = sorted(set(a) & set(b), key=_chave_seed)
    out["seeds_fora"] = sorted(visto - set(comuns), key=_chave_seed)
    out["n_pares"] = len(comuns)
    if comuns:
        d = [a[s_] - b[s_] for s_ in comuns]
        out["media_cond"], out["media_base"] = st.mean(a[s_] for s_ in comuns), st.mean(b[s_] for s_ in comuns)
        out["dif_media"] = st.mean(d)
        out["ic_lo"], out["ic_hi"] = bootstrap_ic(d, n_boot=N_BOOT)
    if len(comuns) < N_MIN_PARES_C02:
        out["teste"] = f"INSUFICIENTE (n_pares={len(comuns)} < {N_MIN_PARES_C02}): sem teste"
        return out
    out["suficiente"] = True
    alt = spec["alt"]
    if met == "sr":
        n10 = sum(1 for s_ in comuns if a[s_] == 1 and b[s_] == 0)
        n01 = sum(1 for s_ in comuns if a[s_] == 0 and b[s_] == 1)
        out["n10"], out["n01"] = n10, n01
        if alt == "nao_inferior":
            out["p_bruto"] = nao_inferioridade_pareada_exata(n10, n01, len(comuns), spec["margem"])
            out["teste"] = f"nao inferioridade pareada exata (margem -{100 * spec['margem']:.0f} p.p.)"
        else:
            out["p_bruto"] = mcnemar_exato(n10, n01, alt)
            out["teste"] = f"McNemar exato ({alt})"
    else:
        out["p_bruto"] = wilcoxon_unilateral_p(d, alt)
        out["teste"] = f"Wilcoxon pareado exato ({alt})"
    return out


def resumo_grade_baseline(runs: list[dict]) -> dict:
    """Pontos da grade que a `varredura_fixa[emenda2]` percorreu (rodada 4 da #130), das runs VALIDAS da condicao: {n, total, por_missao {run: pontos},
    min, mediana, max, completas, sem_campo [runs]}. E a medida REAL que substitui a estimativa de ~78 s do item (iii) da Emenda 2: quantos dos
    24 pontos couberam no orcamento de 600 s. `total` e o `pontos` declarado no manifest (None sem nenhum). Run sem o campo vai em `sem_campo`."""
    rs = [r for r in runs if r.get("condicao") == COND_E2_C02 and r.get("valida", True)]
    por_missao, sem_campo, totais = {}, [], set()
    for r in rs:
        perc = _get(r, METRICAS_GRADE["grade_pontos_percorridos"][0])
        total = _get(r, ("config", "amostragem", CAMPO_BASELINE_GRADE, "pontos"))
        if _inteiro(perc):
            por_missao[r.get("_dir", r.get("run"))] = perc
            if _inteiro(total):
                totais.add(total)
        else:
            sem_campo.append(r.get("_dir", r.get("run")))
    total = max(totais) if totais else None
    v = sorted(por_missao.values())
    return {"n": len(rs), "total": total, "por_missao": por_missao, "min": v[0] if v else None, "max": v[-1] if v else None,
            "mediana": st.median(v) if v else None, "completas": sum(1 for x in v if total is not None and x >= total), "sem_campo": sem_campo}


def plano_c02(runs: list[dict]) -> dict:
    """Executa o plano pre-registrado sobre as `runs` ja filtradas: {contrastes, hipoteses, k, cobertura, dados}.
    Holm so sobre os `K_FAMILIA_C02` contrastes CONFIRMATORIOS, SEMPRE (insuficiente entra com p = 1: o tamanho da familia nao depende
    dos dados). Os exploratorios (S1-S7) ficam com p bruto, `p_holm` NaN e nao geram decisao."""
    dados = plano_c02_series(runs)
    linhas = [plano_c02_testar(s_, dados) for s_ in CONTRASTES_C02]
    conf = [l for l in linhas if l["familia"] == FAMILIA_CONF_C02]
    aj = holm([l["p_bruto"] if l["suficiente"] else 1.0 for l in conf])
    for l, pa in zip(conf, aj):
        l["p_holm"] = pa if l["suficiente"] else float("nan")
    por_id = {l["id"]: l for l in conf}
    hipoteses = []
    for h, ids in HIPOTESES_C02:
        comp = [por_id[i] for i in ids]
        if not all(c["suficiente"] for c in comp):
            veredito = f"dados insuficientes (n_pares < {N_MIN_PARES_C02} em {', '.join(c['id'] for c in comp if not c['suficiente'])})"
        elif all(c["p_holm"] < ALFA_C02 for c in comp):
            veredito = "SUPORTADA"
        else:
            veredito = "NAO DEMONSTRADA (inconclusiva)"
        hipoteses.append({"hipotese": h, "componentes": list(ids), "veredito": veredito,
                          "p_holm_max": max((c["p_holm"] for c in comp if c["suficiente"]), default=float("nan"))})
    if COND_E2_C02 in dados:   # familia propria da Emenda 2 (k=1): so existe com run da baseline nova; nada acima depende dela
        e2 = plano_c02_testar(CONTRASTE_E2_C02, dados)
        e2["p_holm"] = e2["p_bruto"] if e2["suficiente"] else float("nan")   # Holm de k=1: o proprio p
        linhas.append(e2)
        if not e2["suficiente"]:
            ve = f"dados insuficientes (n_pares < {N_MIN_PARES_C02} em {e2['id']})"
        else:
            ve = "SUPORTADA" if e2["p_holm"] < ALFA_C02 else "NAO DEMONSTRADA (inconclusiva)"
        hipoteses.append({"hipotese": e2["id"], "componentes": [e2["id"]], "veredito": ve, "p_holm_max": e2["p_holm"] if e2["suficiente"] else float("nan")})
    todas = [set(dados[c]["seeds"]) for c in CONDICOES_C02 if c in dados]
    completas = sorted(set.intersection(*todas), key=_chave_seed) if len(todas) == len(CONDICOES_C02) else []
    cobertura = {"n_por_condicao": {c: dados[c]["n"] for c in dados}, "seeds_com_as_4_condicoes": completas,
                 "planejadas": SEEDS_PLANEJADAS_C02, "repetidas": {c: dados[c]["repetidas"] for c in dados if dados[c]["repetidas"]},
                 "fora_do_plano": sorted(c for c in dados if c not in CONDICOES_C02 and c != COND_E2_C02)}
    out = {"contrastes": linhas, "hipoteses": hipoteses, "k": K_FAMILIA_C02, "cobertura": cobertura, "dados": dados}
    if COND_E2_C02 in dados:   # so com run da baseline nova: sem ela o relatorio e o de antes
        out["grade_e2"] = resumo_grade_baseline(runs)
    return out


def plano_c02_ajustar_ttd(ag: dict[str, dict], dados: dict[str, dict]) -> None:
    """Acrescenta a `ag` a metrica `ttd_verdadeira_evento_s` (descritiva) e `ttd_alcance` = (k, n): TTD da 1a confirmacao VERDADEIRA
    (nunca a elegivel) das runs que a tiveram, k de n; as censuradas ficam fora da media/mediana e sao contadas em n - k."""
    for cond, r in ag.items():
        dc = dados.get(cond)
        if not dc:
            continue
        pares = [(s_, dc["series"]["ttd"][s_]) for s_ in dc["series"]["ttd"] if dc["evento"].get(s_)]
        r["ttd_alcance"] = (len(pares), len(dc["series"]["ttd"]))
        if pares:
            r["metricas"][TTD_C02] = _estat([v for _, v in pares], "s", [s_ for s_, _ in pares])


TTD_C02 = "ttd_verdadeira_evento_s"
ROTULO_TTD_C02 = "Time to first true confirmation (s)"
NOTA_TTD_C02 = ("; TTD = first TRUE confirmation of the runs that reached it ($k/n$), runs without one are right-censored at "
                f"the {ORCAMENTO_S_C02:.0f}\\,s budget and left out of the mean")


def _fmt_p(p: float) -> str:
    return "n/d" if isinstance(p, float) and math.isnan(p) else f"{p:.4f}"


def resolucao_h1a_holm_c02(n: int, k: int = K_FAMILIA_C02) -> dict[int, dict[int, int]]:
    """Resolucao da H1a com `n` pares sob Holm de `k` contrastes: {m: {n01: menor n10 que rejeita}}, `m` = multiplicador de Holm da H1a
    (1 = e a ultima a ser testada: as outras k-1 ja rejeitaram; k = e a de menor p). Rejeita quando p_bruto < alfa / m; m = k e o
    limiar GARANTIDO (vale qualquer que seja o resultado das outras hipoteses). {} em m = nenhuma saida rejeita."""
    return {m: resolucao_nao_inferioridade(n, alfa=ALFA_C02 / m) for m in range(1, k + 1)}


def resolucao_txt_c02(n: int) -> str:
    """Tabela (texto) da resolucao da H1a com `n` pares e k=`K_FAMILIA_C02` (Holm): menor n10 que rejeita, por n01 e por multiplicador."""
    tab = resolucao_h1a_holm_c02(n)
    cols = sorted({b for res in tab.values() for b in res})[:4]
    out = [f"resolucao da H1a com {n} pares, Holm k={K_FAMILIA_C02} (alfa={ALFA_C02:g}; n10 = hibrido acerta e vlm_only falha, n01 = o inverso): "
           "menor n10 que REJEITA a nula, por n01 e pelo multiplicador de Holm m da H1a (rejeita se p bruto < alfa/m)"]
    if not cols:
        out.append("  nenhuma saida rejeita a nula (sempre inconclusivo)")
        return "\n".join(out)
    out.append("  " + f"{'m (posicao da H1a no Holm)':<64}" + "".join(f"{'n01=' + str(b):>8}" for b in cols))
    for m in range(1, K_FAMILIA_C02 + 1):
        nome = (f"ultima, as outras {K_FAMILIA_C02 - 1} rejeitam" if m == 1 else "garantido, qualquer resultado das outras"
                if m == K_FAMILIA_C02 else "intermediaria")
        rot = f"m={m} (alfa/m={ALFA_C02 / m:.4f}; {nome})"
        out.append("  " + f"{rot:<64}" + "".join(f"{('n10>=' + str(tab[m][b])) if b in tab[m] else '--':>8}" for b in cols))
    out.append(f"  tudo concordante (n10=n01=0) tem p={nao_inferioridade_pareada_exata(0, 0, n):.2f}: INCONCLUSIVO, nunca 'equivalente'; '--' = nenhuma saida rejeita")
    return "\n".join(out)


def _bloco_contraste_c02(l: dict, rodape: str) -> list[str]:
    sr = l["metrica"] == "sr"
    esc = 100.0 if sr else 1.0
    un = " p.p." if sr else ""
    out = [f"[{l['id']}] ({l['familia']}) {l['hipotese']}", f"    metrica={METRICAS_C02[l['metrica']]}; teste: {l['teste']}"]
    if l["n_pares"]:
        fora = f"; seeds fora dos pares: {l['seeds_fora']}" if l["seeds_fora"] else ""
        ic = f"IC95 bootstrap=[{fmt(esc * l['ic_lo'], 2)}, {fmt(esc * l['ic_hi'], 2)}]" if not math.isnan(l["ic_lo"]) else "IC95 n/d (n<2)"
        disc = f"; discordantes: cond+ {l['n10']} / base+ {l['n01']}" if sr and l["suficiente"] else ""
        out.append(f"    n_pares={l['n_pares']}{fora}; cond={fmt(esc * l['media_cond'], 2)} base={fmt(esc * l['media_base'], 2)} "
                   f"dif(cond-base)={esc * l['dif_media']:+.2f}{un} {ic}{disc}")
    else:
        out.append(f"    n_pares=0{'; seeds fora dos pares: ' + str(l['seeds_fora']) if l['seeds_fora'] else ''}")
    out.append(rodape)
    return out


def _linhas_grade_e2(g: dict) -> list[str]:
    """Quantos pontos da grade a `varredura_fixa[emenda2]` percorreu, por missao e em resumo (medida registrada no manifest; descritiva, fora de qualquer teste)."""
    tot = g["total"]
    out = [f"  grade da baseline pos-Emenda 2 (medida REAL em config.amostragem.baseline_grade.pontos_percorridos; descritiva, fora dos testes; "
           f"substitui a estimativa de ~78 s): {g['n']} run(s) valida(s)"]
    if not g["por_missao"]:
        out.append("    nenhuma run valida traz o campo: a medida nao existe")
    else:
        d = f"/{tot}" if tot is not None else ""
        out.append(f"    pontos percorridos{d}: min {g['min']}, mediana {fmt(float(g['mediana']), 1)}, max {g['max']}; grade completa em "
                   f"{g['completas']} de {len(g['por_missao'])} run(s) com o campo")
        out.append("    por missao: " + ", ".join(f"{k}={v}" for k, v in sorted(g["por_missao"].items())))
    if g["sem_campo"]:
        out.append(f"    ! run(s) valida(s) SEM o campo (fora da medida): {sorted(g['sem_campo'])}")
    return out


def formatar_plano_c02(plano: dict) -> str:
    """Texto do relatorio do plano: cobertura e as DUAS familias em tabelas separadas: confirmatoria (p bruto, p Holm k=4, vereditos,
    resolucao da H1a) e exploratoria (p bruto, rotulo exploratorio, sem ajuste nem decisao)."""
    cob = plano["cobertura"]
    out = ["", "== PLANO PRE-REGISTRADO c02 (protocolo.md §1 e erratas 3-4; #119, #120) ==",
           f"duas familias: CONFIRMATORIA (H1a, H1b, H2, H3; Holm FECHADA k={plano['k']}, alfa={ALFA_C02:g}) e EXPLORATORIA "
           f"(S1-S7; p bruto, sem ajuste, sem decisao); margem H1a={100 * MARGEM_SR_C02:.0f} p.p.; n minimo={N_MIN_PARES_C02} pares "
           f"(abaixo disso: insuficiente; p=1 na confirmatoria); TTD restrito a {ORCAMENTO_S_C02:.0f} s (censuradas = {ORCAMENTO_S_C02:.0f} s)",
           f"cobertura: runs validas por condicao {cob['n_por_condicao']}; seeds com as 4 condicoes: "
           f"{len(cob['seeds_com_as_4_condicoes'])} de {cob['planejadas']} planejadas {cob['seeds_com_as_4_condicoes']}"]
    if cob["repetidas"]:
        out.append(f"  ! seeds com mais de uma run valida na condicao (FORA dos pares): {cob['repetidas']}")
    if cob["fora_do_plano"]:
        out.append(f"  condicoes fora do plano (nao entram nos contrastes): {cob['fora_do_plano']}")
    out += ["", f"-- FAMILIA CONFIRMATORIA (Holm fechada, k={plano['k']}, alfa={ALFA_C02:g}) --"]
    for l in plano["contrastes"]:
        if l["familia"] == FAMILIA_CONF_C02:
            out += _bloco_contraste_c02(l, f"    p bruto={_fmt_p(l['p_bruto'])}  p Holm (k={plano['k']})={_fmt_p(l['p_holm'])}")
    out.append("")
    out.append("hipoteses (decisao por p Holm < alfa; H1 = H1a E H1b):")
    for h in plano["hipoteses"]:
        if h["hipotese"] != CONTRASTE_E2_C02["id"]:   # H3e2 e de OUTRA familia (k=1): bloco proprio abaixo, nunca na lista do Holm de k=4
            out.append(f"  {h['hipotese']} ({'+'.join(h['componentes'])}): {h['veredito']}")
    out.append(resolucao_txt_c02(cob["planejadas"]))
    obs = len(cob["seeds_com_as_4_condicoes"])
    if obs and obs != cob["planejadas"] and obs >= N_MIN_PARES_C02:
        out.append(resolucao_txt_c02(obs))
    out += ["", f"-- FAMILIA EXPLORATORIA (S1-S7; p BRUTO, sem ajuste, sem decisao: nao sao hipoteses do §1) --"]
    for l in plano["contrastes"]:
        if l["familia"] == FAMILIA_EXPL_C02:
            out += _bloco_contraste_c02(l, f"    p bruto={_fmt_p(l['p_bruto'])}  [exploratorio: sem ajuste, sem decisao]")
    for l in plano["contrastes"]:
        if l["familia"] == FAMILIA_CONF_E2_C02:   # so com run `varredura_fixa[emenda2]`; sem ela o texto acima e identico byte a byte
            out += ["", f"-- FAMILIA CONFIRMATORIA PROPRIA DA EMENDA 2 (k={K_FAMILIA_E2_C02}, alfa={ALFA_C02:g}; decidida em 2026-12-04 ANTES de qualquer "
                        f"missao pos-emenda; independente da familia k={plano['k']}, que nao muda) --"]
            out += _bloco_contraste_c02(l, f"    p bruto={_fmt_p(l['p_bruto'])}  p Holm (k={K_FAMILIA_E2_C02})={_fmt_p(l['p_holm'])}")
            h = next(h for h in plano["hipoteses"] if h["hipotese"] == l["id"])
            out.append(f"  hipotese da familia propria (k={K_FAMILIA_E2_C02}; decisao por p Holm < alfa so desta familia, fora do k={plano['k']}): "
                       f"{h['hipotese']}: {h['veredito']}")
    if plano.get("grade_e2"):
        out += _linhas_grade_e2(plano["grade_e2"])
    return "\n".join(out)


COLUNAS_PLANO_C02 = ["id", "familia", "hipotese", "metrica", "condicao", "baseline", "alternativa", "margem", "n_pares", "seeds_fora",
                     "media_cond", "media_base", "dif_media", "ic_lo", "ic_hi", "n10", "n01", "teste", "suficiente", "p_bruto", "p_holm",
                     "k_familia"]


def escrever_plano_c02(plano: dict, destino: Path) -> None:
    with destino.open("w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(COLUNAS_PLANO_C02)
        for l in plano["contrastes"]:
            conf = l["familia"] in (FAMILIA_CONF_C02, FAMILIA_CONF_E2_C02)   # exploratoria: sem p_holm nem k (nunca entra na familia Holm)
            w.writerow([l["id"], l["familia"], l["hipotese"], l["metrica"], l["cond"], l["base"], l["alt"],
                        "" if l["margem"] is None else f"{l['margem']:g}", l["n_pares"], ";".join(str(s_) for s_ in l["seeds_fora"]),
                        _cel(l["media_cond"]), _cel(l["media_base"]), _cel(l["dif_media"]), _cel(l["ic_lo"]), _cel(l["ic_hi"]),
                        l["n10"], l["n01"], l["teste"], l["suficiente"], _cel(l["p_bruto"]),
                        _cel(l["p_holm"]) if conf else "",
                        (K_FAMILIA_E2_C02 if l["familia"] == FAMILIA_CONF_E2_C02 else plano["k"]) if conf else ""])


def runs_fora_do_perfil_c02(runs: list[dict]) -> list[str]:
    """Runs cujo `config.perfil_cenario` nao e `c02` (o plano nao se aplica a elas: a c01 tem outro protocolo)."""
    return [r["_dir"] for r in runs if _get(r, ("config", "perfil_cenario")) != PERFIL_C02]



def imprimir_relatorio_de_carga(a: argparse.Namespace, runs: list[dict], problemas: list[str], avisos: dict[str, list[str]]) -> list[str]:
    """Cabecalho da saida: problemas, invalidas, re-execucoes, backend trocado, avisos, detector e (com `--validar`) relogio != sim. Devolve as `trocadas`."""
    print(f"campanha {a.campanha.name}: {len(runs)} execucoes validas, {len(problemas)} problemas")
    for p in problemas:
        print("  !", p)
    invalidas = [r["_dir"] for r in runs if not r.get("valida", True)]
    if invalidas:
        print(f"  marcadas invalidas (excluidas da agregacao): {invalidas}")
    reexecutar = reexecutar_infra_vlm(runs)
    if reexecutar:
        print(f"  re-executar (infra: VLM indisponivel; elegiveis a campanha.sh --retomar) ({len(reexecutar)}): {reexecutar}")
    trocadas = [r["_dir"] for r in runs if backend_trocado(r)]
    if trocadas:
        print(f"  backend_trocado=true (fallback declarado, nao invalidante): {trocadas}")
    if avisos:
        print(f"  avisos ({sum(len(v) for v in avisos.values())}, nao reprovam):")
        for nome, lst in avisos.items():
            for av in lst:
                print(f"  ~ {nome}: {av}")
    for aviso in homogeneidade_detector(runs):   # #114: o detector e o MESMO em toda a campanha? (sha256 dos pesos)
        print(f"  ~ detector: {aviso}")
    if a.validar:
        nao_sim = {r["_dir"]: relogio_efetivo(r) for r in runs if relogio_efetivo(r) != "sim"}
        if nao_sim:
            print(f"  relogio != sim ({len(nao_sim)}): excluidas da agregacao por padrao (--relogio sim): {nao_sim}")
    return trocadas


def analise_bloqueada_c02(protocolo: str | None, runs: list[dict], problemas: list[str]) -> bool:
    """Rodada 3 da #130: campanha da c02 (`--protocolo c02` OU manifests de perfil c02) com problema de validacao NAO analisa nem exporta. O `carregar`
    tira da lista as runs reprovadas e DEIXA as duplicadas; seguir assim gravava um plano com pares a menos (H3 de 12 para 11) e rc=0 sem nunca rodar
    `--validar`. So a validacao aprovada libera o plano pre-registrado; nada e escrito (nem `plano_c02.csv`, `resumo.csv`, `runs.csv`, `tabela.tex`)."""
    if not problemas or not (protocolo == PROTOCOLO_C02 or any(_get(r, ("config", "perfil_cenario")) == PERFIL_C02 for r in runs)):
        return False
    print(f"analise/exportacao BLOQUEADA: {len(problemas)} problema(s) de validacao numa campanha da c02 (acima): o plano pre-registrado so roda sobre "
          f"campanha que `--validar` aprova; nenhum arquivo foi escrito")
    return True


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("campanha", type=Path)
    ap.add_argument("--validar", action="store_true", help="so valida manifests")
    ap.add_argument("--protocolo", choices=PROTOCOLOS, default=None,
                    help="protocolo congelado da campanha (c02): (i) validacao exige o que ele fixa (#118: perfil, rotulo = modo efetivo, "
                         "sem tiling, hibrido com confirmacao do VLM; sem a opcao a c02 e reconhecida por config.perfil_cenario) e "
                         "(ii) plano de analise PRE-REGISTRADO (#119, #120: H1/H2/H3 pareados por seed, margem -10 p.p., Holm k=4 so nas "
                         "confirmatorias, S1-S7 exploratorias sem ajuste, TTD pela 1a confirmacao verdadeira com censura), "
                         "substituindo --baseline/--familia. Sem a flag: analise exploratoria da c01")
    ap.add_argument("--saida", type=Path, help="diretorio de saida (csv/tex/pdf)")
    ap.add_argument("--latex", action="store_true")
    ap.add_argument("--csv", action="store_true")
    ap.add_argument("--figuras", action="store_true")
    ap.add_argument("--baseline", nargs="+", help="condicao(oes) baseline para comparar com --condicao (pareado por seed)")
    ap.add_argument("--familia", action="store_true",
                    help="aplica Holm a todos os p das comparacoes listadas (SR Fisher; TTD/passos/tempo/caminho) e marca 'exploratorio'")
    ap.add_argument("--condicao", default="missionagent", help="condicao a comparar com o baseline")
    ap.add_argument("--backend-trocado", choices=MODOS_BACKEND_TROCADO, default="separar",
                    help="runs com vlm.backend_trocado=true: separar em '<cond>[fallback]' (padrao), excluir ou incluir")
    ap.add_argument("--relogio", choices=MODOS_RELOGIO, default="sim",
                    help="base de relogio (config.relogio): so 'sim' (padrao, lista as excluidas), separar em '<cond>[parede]' ou incluir (mistura; diagnostico)")
    ap.add_argument("--rotulos", choices=MODOS_ROTULOS, default=ROTULOS_PADRAO,
                    help="nomes das condicoes nas figuras (e na tabela.tex): en (padrao, Hybrid/VLM-only/...) ou pt (internos)")
    adicionar_flag_reescoragem_y(ap)
    ap.add_argument("--projecao", type=Path,
                    help="repontuacao_projecao.csv (por confirmacao; repontuar_projecao.py): recomputa o resumo so das runs filtradas e "
                         "acrescenta a coluna 'box near victim' a tabela.tex e exporta tabela_projecao.tex")
    a = ap.parse_args()
    if a.reescoragem_y and not a.saida:
        ap.error("--reescoragem-y exige --saida (grava reescoragem_y.csv)")
    a.projecao_dados = None
    a.plano_c02 = None

    runs, problemas, avisos = carregar(a.campanha, a.protocolo)
    trocadas = imprimir_relatorio_de_carga(a, runs, problemas, avisos)
    if a.validar or not runs:
        print("validacao: " + ("FALHOU" if (problemas or not runs) else "OK"))
        return 1 if (problemas or not runs) else 0

    if analise_bloqueada_c02(a.protocolo, runs, problemas):
        return 1
    fora_relogio = [r["_dir"] for r in runs if relogio_efetivo(r) != "sim"]
    runs, emenda2 = separar_emenda2(runs)   # ANTES dos sufixos de relogio/backend: depois deles o rotulo nao e mais `varredura_fixa` e as duas eras se misturavam
    runs, _ = separar_relogio(runs, a.relogio)
    runs, _ = separar_backend_trocado(runs, a.backend_trocado)
    avisar_emenda2(emenda2)
    politica = {"separar": "separadas em '<cond>[fallback]'", "excluir": "excluidas", "incluir": "INCLUIDAS (misturadas)"}
    if trocadas:
        print(f"  politica backend_trocado={a.backend_trocado}: {len(trocadas)} run(s) {politica[a.backend_trocado]}")

    if fora_relogio:
        acao = {"sim": "EXCLUIDAS", "separar": "separadas em '<cond>[<base>]'", "incluir": "INCLUIDAS (bases misturadas: SR nao comparavel)"}[a.relogio]
        print(f"  politica relogio={a.relogio}: {len(fora_relogio)} run(s) com relogio != sim {acao}: {fora_relogio}")
    if not runs:
        print("nada a agregar apos a politica de relogio (use --relogio separar|incluir para ver as demais bases)")
        return 1
    if a.projecao:
        try:
            a.projecao_dados = carregar_projecao(a.projecao, runs, a.campanha.name)
        except (OSError, ValueError, KeyError) as e:
            print(f"erro em --projecao: {e}")
            return 2
    if a.protocolo == PROTOCOLO_C02:
        fora = runs_fora_do_perfil_c02(runs)
        if fora:
            print(f"erro em --protocolo c02: runs sem config.perfil_cenario=c02 ({len(fora)}): {fora[:6]}; o plano pre-registrado e so da c02")
            return 2
        if a.baseline or a.familia:
            print("  ! --protocolo c02 substitui --baseline/--familia (contrastes e familia Holm pre-registrados): ignorados")
    elif any(_get(r, ("config", "perfil_cenario")) == PERFIL_C02 for r in runs):
        print("  ! campanha com perfil c02 SEM --protocolo c02: os contrastes abaixo sao a analise exploratoria da c01 (Fisher sem pares nem "
              "margem; TTD pela 1a confirmacao elegivel); o plano pre-registrado exige --protocolo c02 (errata 3)")
    ag = agregar(runs)
    if a.protocolo == PROTOCOLO_C02:
        a.plano_c02 = plano_c02(runs)
        plano_c02_ajustar_ttd(ag, a.plano_c02["dados"])
    print(f"  base de relogio da agregacao: {base_relogio(ag)}")
    for cond, r in ag.items():
        print(f"\n[{cond}] n={r['n']} SR={100 * r['sr']:.0f}% IC95=[{100 * r['sr_ic_lo']:.0f}, {100 * r['sr_ic_hi']:.0f}]")
        for m, v in r["metricas"].items():
            print(f"  {m:18s} n={v['n']:3d} media={v['media']:.2f} dp={fmt(v['dp'], 2)} mediana={v['mediana']:.2f} IC95=[{v['ic_lo']:.2f}, {v['ic_hi']:.2f}] {v['unidade']}")
        imprimir_vlm(r["vlm"])
        if a.projecao_dados is not None:
            p = a.projecao_dados.get(cond)
            print("  caixa a <= raio de vitima (projecao): " + (
                f"{fracao_projecao_txt(p)}% pontuaveis={p['pontuaveis']:.0f}/{p['n_confirmacoes']:.0f} erro_pos={fmt(p['erro_medio_pos_m'])} m"
                if p else "-- (condicao ausente no CSV)"))
    if a.plano_c02 is not None:
        linhas_contr = []
        print(formatar_plano_c02(a.plano_c02))
    else:
        linhas_contr = _contrastes_pedidos(ag, a.condicao, a.baseline or [], a.familia)
        if linhas_contr:
            imprimir_contrastes(linhas_contr, a.familia)
    if a.saida:
        _exportar(a, ag, runs, linhas_contr)
    if a.reescoragem_y:   # #129: saida ADICIONAL; `runs`/`ag` ja foram usados e nada daqui volta para a analise confirmatoria
        emitir_reescoragem_y(runs, a.campanha, a.saida)
    return 0


if __name__ == "__main__":
    sys.exit(main())

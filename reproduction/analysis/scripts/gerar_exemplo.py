#!/usr/bin/env python3
"""Gera manifests de exemplo (campanha `c00_exemplo`) a partir de `tests/test_run_manifest.py` do tracking.

  python3 reproduction/analysis/scripts/gerar_exemplo.py [saida]

Usa o `build_manifest` REAL do submodulo (npl-drone-tracking) com os eventos sinteticos dos
testes dele, sem ROS e sem pytest (um stub minimo de `pytest` e injetado so para importar o
modulo de testes). Serve de fixture de integracao do `agregar_runs.py --validar` e de
`test_agregar_runs.py`. O manifest "antigo" (sem `vlm`/`config.ground_truth`) e escrito a
mao no formato do schema original.

Padrao de saida: reproduction/analysis/exemplos/c00_exemplo
"""
from __future__ import annotations

import importlib.util
import json
import sys
import types
from pathlib import Path

RAIZ = Path(__file__).resolve().parents[3]
TRACKING = RAIZ / "npl-drone-tracking"
PADRAO = Path(__file__).resolve().parents[1] / "exemplos" / "c00_exemplo"


def _carregar_testes():
    """Importa tests/test_run_manifest.py com um `pytest` falso (so approx/mark/skip sao usados no import)."""
    if "pytest" not in sys.modules:
        fake = types.ModuleType("pytest")
        fake.approx = lambda v, **kw: v
        fake.skip = lambda *a, **k: None
        fake.mark = types.SimpleNamespace(parametrize=lambda *a, **k: (lambda f: f))
        sys.modules["pytest"] = fake
    alvo = TRACKING / "tests" / "test_run_manifest.py"
    if not alvo.is_file():
        sys.exit(f"{alvo} ausente: rode `git submodule update --init npl-drone-tracking`")
    spec = importlib.util.spec_from_file_location("tracking_test_run_manifest", alvo)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _gt_proveniencia(seed: int, terreno: str = "cenario_deslizamento") -> dict:
    return {"arquivo": f"runs/ground_truth/ground_truth_{terreno}_{seed}.json", "session_id": f"sess-{terreno[:4]}-{seed:02d}",
            "seed": seed, "seed_origem": "people.victims.seed", "terrain": terreno, "gerado_em": "2026-12-03T10:00:00-03:00"}


def montar() -> dict[str, dict]:
    t = _carregar_testes()
    rm = t.rm
    T0 = t.T0

    def build(nome: str, seed: int, condicao: str, ev: list[dict], gt=t.GT, **kw):
        cfg = {"terrain": "cenario_deslizamento", "ground_truth": _gt_proveniencia(seed)}
        return rm.build_manifest(
            campanha="c00_exemplo", run=nome, seed=seed, condicao=condicao, eventos=ev,
            pose_rows=t.POSES, range_rows=t.RANGES, ground_truth=gt, config=cfg,
            commit_tracking="eb77f28", t0_wall=T0, t1_wall=T0 + 53, **kw,
        )

    def com(obs_list, modo="hybrid", stats=None, start=None):
        ev = t._com_deteccao(obs_list, modo, **(start or {}))
        if stats:
            ev[-2] = {**ev[-2], **stats}
        return ev

    out: dict[str, dict] = {}
    # 1) hibrido, sucesso, backend principal
    out["run_001_7"] = build("run_001_7", 7, "hibrido", com([t.obs(3, True, 4.0, 3.0, backend="yolo+vlm")]))
    # 2) hibrido, sucesso, MAS com fallback de provedor (backend_trocado=true) -> separar/excluir
    ev = com([t.obs(3, True, 4.0, 3.0, backend="yolo+vlm")], start={"vlm_pool": [
        {"nome": "primary", "api_base": "https://g/v1", "model": "gemini", "chaves": 2},
        {"nome": "fallback_0", "api_base": "https://o/v1", "model": "gpt-4o-mini", "chaves": 1}]})
    ev[-2].update(vlm_calls=6, vlm_latencies_ms=[900, 850, 1500, 1600, 700, 640], vlm_backend_trocado=True,
                  vlm_backend_usado="fallback_0", vlm_modelos_usados=["gpt-4o-mini"], vlm_trocas_chave=1,
                  vlm_trocas_backend=1, vlm_chaves_usadas=[0], vlm_erros_por_chave={"primary:0": {"http_429": 2}},
                  vlm_eventos_pool=[{"tipo": "backend_trocado", "de": "primary", "para": "fallback_0", "modelo": "gpt-4o-mini"}])
    out["run_002_8"] = build("run_002_8", 8, "hibrido", ev)
    # 3) hibrido, 2a seed, backend principal, mais chamadas
    ev = com([t.obs(3, True, 4.0, 3.0, backend="yolo+vlm")])
    ev[-2].update(vlm_calls=5, vlm_latencies_ms=[780, 820, 1100, 640, 700], vlm_calls_planning=3, vlm_calls_vision=2,
                  vlm_latencies_planning_ms=[780, 820, 1100], vlm_latencies_vision_ms=[640, 700])
    out["run_003_9"] = build("run_003_9", 9, "hibrido", ev)
    # 4) yolo_only: 0 chamadas de visao, backend "yolo"
    out["run_004_7"] = build("run_004_7", 7, "yolo_only",
                             com([t.obs(3, True, 4.0, 3.0, backend="yolo", vlm_confirmed=False, conf_yolo=0.8)], "yolo_only"))
    # 5) invalida (ground truth ausente): excluida da agregacao
    out["run_005_7"] = build("run_005_7", 7, "hibrido", com([t.obs(3, True, 4.0, 3.0, backend="yolo+vlm")]), gt=None)
    # 6) vlm_only sem sucesso (confirmacao longe: falso positivo)
    out["run_006_8"] = build("run_006_8", 8, "vlm_only",
                             com([t.obs(3, True, -20.0, 20.0, backend="vlm")], "vlm_only", stats={"vlm_calls": 4, "vlm_calls_vision": 1}))
    # 7) manifest ANTIGO (formato do schema original): vlm so com chamadas/latencias, sem config.ground_truth nem t_primeira_verdadeira_s
    out["run_007_7"] = {
        "schema": 1, "campanha": "c00_exemplo", "run": "run_007_7", "seed": 7, "valida": True, "motivo_invalida": "",
        "inicio": "2026-11-20T10:00:00-03:00", "fim": "2026-11-20T10:03:00-03:00", "commit_tracking": "4fa6f4c",
        "config": {"terrain": "cenario_deslizamento", "vlm_model": "Inkling-2-Mini"},
        "tarefa": "take off, search for people", "condicao": "hibrido",
        "resultado": {"sucesso": True, "criterio": "legado", "passos": 7, "t_primeira_deteccao_s": 48.2, "t_missao_s": 131.5,
                      "termino": "complete_task"},
        "tools": {"contagem": {"takeoff": 1, "complete_task": 1}},
        "vlm": {"chamadas": 9, "latencias_ms": [812, 790, 1210]},
        "trajetoria": {"distancia_m": 23.4}, "seguranca": {"agl_min_m": 1.9, "obst_min_m": 3.2, "colisoes": 0},
        "deteccao": {"confirmadas": 1, "falsos_positivos": 0},
    }
    return out


def main() -> int:
    saida = Path(sys.argv[1]) if len(sys.argv) > 1 else PADRAO
    for nome, m in montar().items():
        d = saida / nome
        d.mkdir(parents=True, exist_ok=True)
        (d / "manifest.json").write_text(json.dumps(m, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{len(list(saida.glob('run_*')))} manifests em {saida}")
    return 0


if __name__ == "__main__":
    sys.exit(main())

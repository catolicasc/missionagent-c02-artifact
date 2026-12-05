#!/usr/bin/env python3
"""Testes do agregar_runs.py (stdlib/unittest): bloco `vlm`, backend_trocado e compatibilidade.

  python3 reproduction/analysis/scripts/test_agregar_runs.py

Usa os manifests de `../exemplos/c00_exemplo` (gerados por `gerar_exemplo.py` com o
`build_manifest` real do tracking; regenere se o schema mudar).
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

AQUI = Path(__file__).resolve().parent
sys.path.insert(0, str(AQUI))
import agregar_runs as ar  # noqa: E402

EXEMPLO = AQUI.parent / "exemplos" / "c00_exemplo"

# Identidade das 12 `varredura_fixa` PRE-EMENDA reais (Emenda 2, rodada 2 da #130): o validador so aceita como braco pre-emenda estas 12 (lista fechada
# `VARREDURA_PRE_EMENDA_C02`, diretorio = `run` do manifest + `mission_id`) com `inicio` com fuso anterior a vigencia. Os manifests sinteticos da
# `varredura_fixa` da c02 que representam o braco pre-emenda levam a identidade da run historica da mesma seed (1..12); "campo ausente" nao basta.
INICIO_PRE_EMENDA = "2026-12-04T03:38:57-03:00"      # como as 12 runs da `varredura_fixa` ja gravadas (com fuso, anterior a vigencia)
RUN_PRE_EMENDA_DA_SEED = {int(n.rsplit("_", 1)[1]): n for n in ar.VARREDURA_PRE_EMENDA_C02}


def identidade_pre_emenda(j: dict, seed: int = 1) -> dict:
    """Poe em `j` (manifest da `varredura_fixa`) o `inicio` pre-emenda e a identidade (`run`, `mission_id`) da run historica da seed (so seeds 1..12)."""
    j["inicio"] = INICIO_PRE_EMENDA
    nome = RUN_PRE_EMENDA_DA_SEED.get(seed)
    if nome:
        j["run"], j["mission_id"] = nome, ar.VARREDURA_PRE_EMENDA_C02[nome]
    return j


def rodar(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-X", "utf8", str(AQUI / "agregar_runs.py"), *args],
                          capture_output=True, text=True, encoding="utf-8")


class ValidarCamposAditivos(unittest.TestCase):
    def test_exemplo_valida_com_avisos(self):
        out = rodar(str(EXEMPLO), "--validar")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("backend_trocado=true", out.stdout)
        self.assertIn("run_007_7: sem config.ground_truth", out.stdout)  # manifest antigo: aviso, nao erro
        self.assertIn("validacao: OK", out.stdout)

    def test_manifest_antigo_sem_vlm_e_aceito(self):
        prob, av = ar.validar_aditivos({"resultado": {}, "config": {}})
        self.assertEqual(prob, [])
        self.assertTrue(any("sem bloco vlm" in a for a in av))

    def test_tipos_e_vocabulario_invalidos_reprovam(self):
        casos = {
            "vlm.backend_trocado": {"vlm": {"backend_trocado": "sim"}},
            "vlm.chamadas": {"vlm": {"chamadas": "9"}},
            "vlm.latencias_ms": {"vlm": {"latencias_ms": ["a"]}},
            "perception_mode": {"config": {"perception_mode": "hybrido"}},
            "backend": {"deteccao": {"confirmacoes": [{"backend": "hybrid"}]}},
            "t_primeira_verdadeira_s": {"resultado": {"t_primeira_verdadeira_s": "x"}},
        }
        for nome, j in casos.items():
            with self.subTest(nome):
                prob, _ = ar.validar_aditivos(j)
                self.assertTrue(prob, f"{nome} deveria reprovar")

    def test_manifest_com_tipo_errado_e_barrado_no_validar(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            shutil.copytree(EXEMPLO / "run_001_7", camp / "run_001_7")
            mf = camp / "run_001_7" / "manifest.json"
            j = json.loads(mf.read_text(encoding="utf-8"))
            j["vlm"]["backend_trocado"] = "talvez"
            mf.write_text(json.dumps(j), encoding="utf-8")
            out = rodar(str(camp), "--validar")
            self.assertEqual(out.returncode, 1)
            self.assertIn("vlm.backend_trocado", out.stdout)


SHA_A = "f59b3d833e2ff32e194b5bb8e08d211dc7c5bdf144b90d2c8412c47ccfc83b36"
SHA_B = "0123456789abcdef" * 4


def detector(sha=SHA_A, **extra) -> dict:
    d = {"modelo": "yolov8n", "pesos": "yolov8n.pt", "sha256": sha, "imgsz": 640, "conf": 0.5, "iou_nms": 0.7, "tiling": None,
         "device": "cpu", "ultralytics_version": "8.4.224", "torch_version": "2.15.0",
         "treino": {"dataset": "COCO", "seeds": None, "commit": None}}
    d.update(extra)
    return d


class DetectorDaRun114(unittest.TestCase):
    """`config.detector` (#114): aditivo (ausente/null = anterior a #114 ou vlm_only), validado e conferido na campanha."""

    @staticmethod
    def _prob(det) -> list[str]:
        return ar.validar_aditivos({"resultado": {}, "config": {"detector": det}})[0]

    @staticmethod
    def _run(nome: str, det, *, modo: str = "hybrid", valida: bool = True) -> dict:
        return {"_dir": nome, "valida": valida, "config": {"perception_mode": modo, "detector": det}}

    def test_ausente_e_null_sao_aceitos_e_o_valido_passa(self):
        self.assertEqual(ar.validar_aditivos({"resultado": {}, "config": {}})[0], [])
        self.assertEqual(self._prob(None), [])
        self.assertEqual(self._prob(detector()), [])
        self.assertEqual(self._prob(detector(tiling={"linhas": 2, "colunas": 2, "sobreposicao": 0.2}, sha256=None, device="auto",
                                             treino={"dataset": "x", "seeds": [101, 102], "commit": "abc"})), [])

    def test_tipos_errados_reprovam(self):
        casos = {
            "nao objeto": "yolov8n",
            "falta campo": {k: v for k, v in detector().items() if k != "sha256"},
            "sha curto": detector(sha256="abc"),
            "sha maiusculo": detector(sha256=SHA_A.upper()),
            "imgsz texto": detector(imgsz="640"),
            "imgsz bool": detector(imgsz=True),
            "conf > 1": detector(conf=1.5),
            "iou NaN": detector(iou_nms=float("nan")),
            "tiling incompleto": detector(tiling={"linhas": 2}),
            "tiling sobreposicao 1": detector(tiling={"linhas": 2, "colunas": 2, "sobreposicao": 1.0}),
            "device vazio": detector(device=""),
            "versao numero": detector(ultralytics_version=8),
            "treino nao objeto": detector(treino="coco"),
            "treino seeds texto": detector(treino={"dataset": None, "seeds": ["a"], "commit": None}),
            "pesos null": detector(pesos=None),
        }
        for nome, det in casos.items():
            with self.subTest(nome):
                self.assertTrue(self._prob(det), f"{nome} deveria reprovar")

    def test_rotulo_da_coluna(self):
        self.assertEqual(ar.rotulo_detector(detector()), "yolov8n@f59b3d83")
        self.assertEqual(ar.rotulo_detector(detector(sha256=None)), "yolov8n@sem_sha")
        self.assertEqual(ar.rotulo_detector(None), "")

    def test_homogeneo_nao_avisa(self):
        runs = [self._run("run_1", detector()), self._run("run_2", detector()), self._run("run_3", None, modo="vlm_only")]
        self.assertEqual(ar.homogeneidade_detector(runs), [])        # vlm_only nao usa detector: sem detector nao e mistura

    def test_dois_hashes_na_campanha_dao_aviso_forte(self):
        avisos = ar.homogeneidade_detector([self._run("run_1", detector()), self._run("run_2", detector(sha256=SHA_B))])
        self.assertEqual(len(avisos), 1)
        self.assertIn("AVISO FORTE", avisos[0])
        self.assertIn("HETEROGENEO", avisos[0])
        self.assertIn(SHA_A[:12], avisos[0])
        self.assertIn(SHA_B[:12], avisos[0])

    def test_run_invalida_nao_entra_na_homogeneidade(self):
        runs = [self._run("run_1", detector()), self._run("run_2", detector(sha256=SHA_B), valida=False)]
        self.assertEqual(ar.homogeneidade_detector(runs), [])

    def test_mistura_com_e_sem_detector_avisa_forte(self):
        avisos = ar.homogeneidade_detector([self._run("run_1", detector()), self._run("run_2", None)])
        self.assertEqual(len(avisos), 1)
        self.assertIn("AVISO FORTE", avisos[0])
        self.assertIn("run_2", avisos[0])

    def test_pesos_sem_hash_avisa_forte(self):
        avisos = ar.homogeneidade_detector([self._run("run_1", detector(sha256=None))])
        self.assertTrue(avisos and "AVISO FORTE" in avisos[0] and "sem sha256" in avisos[0])

    def test_campanha_antiga_sem_detector_e_so_informativa(self):
        avisos = ar.homogeneidade_detector([self._run("run_1", None), self._run("run_2", None)])
        self.assertEqual(len(avisos), 1)
        self.assertNotIn("AVISO FORTE", avisos[0])
        self.assertIn("anteriores a #114", avisos[0])

    def _campanha(self, tmp: str, shas: list) -> Path:
        camp = Path(tmp) / "c"
        for i, sha in enumerate(shas, 1):
            shutil.copytree(EXEMPLO / "run_001_7", camp / f"run_{i:03d}_{i}")
            mf = camp / f"run_{i:03d}_{i}" / "manifest.json"
            j = json.loads(mf.read_text(encoding="utf-8"))
            j["config"]["perception_mode"] = "hybrid"
            j["config"]["relogio"] = "sim"
            j["resultado"].update({"criterio_tempo": "ok", "sucesso_sem_tempo": True, "sucesso": True})
            j["config"]["detector"] = None if sha is None else detector(sha256=sha)
            mf.write_text(json.dumps(j), encoding="utf-8")
        return camp

    def test_cli_validar_avisa_heterogeneidade_sem_reprovar_e_o_csv_tem_a_coluna(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = self._campanha(tmp, [SHA_A, SHA_B])
            out = rodar(str(camp), "--validar")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)       # aviso forte, nao reprovacao
            self.assertIn("AVISO FORTE: detector HETEROGENEO", out.stdout)
            out = rodar(str(camp), "--csv", "--saida", str(Path(tmp) / "o"))
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            linhas = (Path(tmp) / "o" / "resumo.csv").read_text(encoding="utf-8").splitlines()
            self.assertTrue(linhas[0].endswith("relogio,detector"))
            self.assertTrue(all(l.endswith(",sim,yolov8n@01234567+yolov8n@f59b3d83") for l in linhas[1:]), linhas)

    def test_cli_detector_malformado_reprova(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = self._campanha(tmp, [SHA_A])
            mf = camp / "run_001_1" / "manifest.json"
            j = json.loads(mf.read_text(encoding="utf-8"))
            j["config"]["detector"]["imgsz"] = "grande"
            mf.write_text(json.dumps(j), encoding="utf-8")
            out = rodar(str(camp), "--validar")
            self.assertEqual(out.returncode, 1)
            self.assertIn("config.detector.imgsz", out.stdout)


class EpocaEAnomalias112(unittest.TestCase):
    """`deteccao.gt_por_frame.reinicios` e `anomalias.recuo_clock` (#112): aditivos; ausentes = run anterior (aceito)."""

    GT = {"analisados": 3, "casados": 2, "perdidos": 0, "expirados": 1}

    @staticmethod
    def _val(**extra) -> tuple[list[str], list[str]]:
        return ar.validar_aditivos({"resultado": {}, "config": {}, **extra})

    def test_manifest_antigo_sem_os_campos_e_aceito(self):
        self.assertEqual(self._val(deteccao={"gt_por_frame": self.GT})[0], [])
        self.assertEqual(self._val()[0], [])

    def test_reinicios_inteiro_nao_negativo(self):
        for ok in (0, 1, 7):
            self.assertEqual(self._val(deteccao={"gt_por_frame": {**self.GT, "reinicios": ok}})[0], [], ok)
        for ruim in (-1, 1.5, "1", True, None):
            prob, _ = self._val(deteccao={"gt_por_frame": {**self.GT, "reinicios": ruim}})
            self.assertTrue(any("reinicios" in p for p in prob), ruim)

    def test_reinicios_nao_entra_na_soma_dos_quadros(self):
        prob, _ = self._val(deteccao={"gt_por_frame": {**self.GT, "reinicios": 5}})
        self.assertEqual(prob, [])

    def test_recuo_do_clock_vira_aviso_de_suspeita_e_nao_reprova(self):
        prob, av = self._val(anomalias={"recuo_clock": [{"t_antes_s": 1005.0, "t_depois_s": 1000.5}]})
        self.assertEqual(prob, [])
        self.assertTrue(any("SUSPEITA" in a and "1005 -> 1000.5" in a for a in av), av)
        self.assertFalse(any("SUSPEITA" in a for a in self._val(anomalias={"recuo_clock": []})[1]))
        self.assertFalse(any("SUSPEITA" in a for a in self._val(anomalias={})[1]))

    def test_muitos_recuos_resumem_o_aviso(self):
        recuos = [{"t_antes_s": 10.0 + i, "t_depois_s": 1.0} for i in range(6)]
        _, av = self._val(anomalias={"recuo_clock": recuos})
        (a,) = [x for x in av if "SUSPEITA" in x]
        self.assertIn("6x", a)
        self.assertIn("...", a)

    def test_anomalias_malformadas_reprovam(self):
        casos = {
            "anomalias: nao e objeto": [],
            "esperado lista": {"recuo_clock": {}},
            "t_depois_s < t_antes_s": {"recuo_clock": [{"t_antes_s": 1.0, "t_depois_s": 2.0}]},
            "numericos": {"recuo_clock": [{"t_antes_s": "9", "t_depois_s": 1.0}]},
        }
        for trecho, an in casos.items():
            with self.subTest(trecho):
                prob, _ = self._val(anomalias=an)
                self.assertTrue(any(trecho in p for p in prob), prob)

    def test_validar_cli_lista_a_suspeita_e_nao_reprova_a_campanha(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            shutil.copytree(EXEMPLO / "run_001_7", camp / "run_001_7")
            mf = camp / "run_001_7" / "manifest.json"
            j = json.loads(mf.read_text(encoding="utf-8"))
            j["anomalias"] = {"recuo_clock": [{"t_antes_s": 30.0, "t_depois_s": 19.0}]}
            mf.write_text(json.dumps(j), encoding="utf-8")
            out = rodar(str(camp), "--validar")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("~ run_001_7: SUSPEITA", out.stdout)
            self.assertIn("validacao: OK", out.stdout)


class ChavesDePareamento(unittest.TestCase):
    """#86: `mission_id`, `frame_t_wall`, `frame_t_sim` e `evidencia` por confirmacao sao aditivos."""

    @staticmethod
    def _val(confirmacoes: list) -> list[str]:
        return ar.validar_aditivos({"config": {"relogio": "sim"}, "resultado": {}, "deteccao": {"confirmacoes": confirmacoes}})[0]

    NOVA = {"backend": "yolo", "mission_id": "m1", "frame_t_wall": 10.5, "frame_t_sim": None, "evidencia": "s/a.json"}

    def test_manifest_antigo_sem_as_chaves_e_aceito(self):
        self.assertEqual(self._val([{"backend": "yolo", "t_s": 1.0}]), [])

    def test_manifest_novo_com_as_quatro_chaves_passa(self):
        self.assertEqual(self._val([self.NOVA, {**self.NOVA, "mission_id": None, "evidencia": None, "frame_t_wall": None}]), [])

    def test_tipo_errado_reprova(self):
        for chave, valor in (("mission_id", 7), ("evidencia", ["a"]), ("frame_t_wall", "x"), ("frame_t_sim", True)):
            with self.subTest(chave):
                prob = self._val([{**self.NOVA, chave: valor}])
                self.assertTrue(any(chave in p for p in prob), prob)

    def test_so_parte_das_chaves_reprova(self):
        parcial = {k: v for k, v in self.NOVA.items() if k != "evidencia"}
        self.assertTrue(any("so parte das chaves" in p for p in self._val([parcial])))
        misturado = self._val([self.NOVA, {"backend": "yolo"}])
        self.assertTrue(any("so em parte das confirmacoes" in p for p in misturado), misturado)


class ConfirmacaoEstruturada(unittest.TestCase):
    """#92: posture/box/box_origem/abstain/classe_instancia/criterio_classe por confirmacao e `deteccao.abstencoes` (aditivos)."""

    BASE = {"backend": "yolo+vlm", "classe": "verdadeira"}
    NOVA = {**BASE, "posture": "lying", "box": [300.0, 300.0, 420.0, 340.0], "box_origem": "yolo", "abstain": False,
            "classe_instancia": "vitima", "criterio_classe": "instancia", "instancia_prim": "/World/Victims/v1",
            "iou_instancia": 0.74}

    @staticmethod
    def _val(confirmacoes: list, **det) -> list[str]:
        return ar.validar_aditivos({"config": {"relogio": "sim"}, "resultado": {},
                                    "deteccao": {"confirmacoes": confirmacoes, **det}})[0]

    def test_manifest_da_c01_sem_os_campos_e_aceito(self):
        self.assertEqual(self._val([self.BASE]), [])
        self.assertEqual(self._val([]), [])

    def test_manifest_c02_completo_passa_com_e_sem_instancia(self):
        self.assertEqual(self._val([self.NOVA], abstencoes=2), [])
        sem_gt = {**self.NOVA, "classe_instancia": "sem_gt_por_frame", "criterio_classe": "distancia_pose"}
        sem_gt.pop("instancia_prim"), sem_gt.pop("iou_instancia")
        self.assertEqual(self._val([sem_gt, {**self.NOVA, "box_origem": "vlm", "box": [240.0, 270.0, 480.0, 324.0]}]), [])
        self.assertEqual(self._val([{**self.NOVA, "iou_instancia": None, "instancia_prim": None}]), [])

    def test_vocabulario_e_tipos_fora_reprovam(self):
        for chave, valor in (("posture", "sitting"), ("box_origem", "radar"), ("classe_instancia", "robo"),
                             ("criterio_classe", "palpite"), ("abstain", "false"), ("box", [1, 2, 3]),
                             ("box", [10, 10, 5, 5]), ("box", "1,2,3,4"), ("iou_instancia", "alto"), ("instancia_prim", 3)):
            with self.subTest(chave=chave, valor=valor):
                prob = self._val([{**self.NOVA, chave: valor}])
                self.assertTrue(any(chave in p for p in prob), prob)

    def test_semantica_unica_confirmacao_elegivel_exige_lying_sem_abstencao_e_com_caixa(self):
        for mudanca in ({"posture": "standing"}, {"posture": "unknown"}, {"abstain": True}, {"box": None}):
            with self.subTest(mudanca=mudanca):
                prob = self._val([{**self.NOVA, **mudanca}])
                self.assertTrue(any("semantica unica" in p for p in prob), prob)

    def test_so_parte_dos_campos_ou_so_parte_das_confirmacoes_reprova(self):
        parcial = {k: v for k, v in self.NOVA.items() if k != "box_origem"}
        self.assertTrue(any("incompleta" in p for p in self._val([parcial])))
        misturado = self._val([self.NOVA, self.BASE])
        self.assertTrue(any("so em parte das confirmacoes" in p for p in misturado), misturado)

    def test_abstencoes_inteiro_nao_negativo(self):
        for ruim in (-1, 1.5, "2", True):
            with self.subTest(ruim=ruim):
                self.assertTrue(any("abstencoes" in p for p in self._val([], abstencoes=ruim)))
        self.assertEqual(self._val([], abstencoes=0), [])
        self.assertEqual(self._val([], abstencoes=None), [])

    def test_amostragem_aceita_a_regra_da_confirmacao_e_reprova_tipo_errado(self):
        def val(am):
            return ar.validar_aditivos({"config": {"relogio": "sim", "amostragem": am}, "resultado": {}})[0]

        self.assertEqual(val({"razao_deitada_min": 1.2, "razao_em_pe_max": 0.8, "iou_instancia_min": 0.5,
                              "fracao_borda": 0.01, "lado_min_norm": 0.01, "area_max_norm": 0.9}), [])
        self.assertTrue(any("razao_deitada_min" in p for p in val({"razao_deitada_min": "1,2"})))

    def test_amostragem_aceita_a_politica_e_a_geometria_da_postura_e_reprova_tipo_errado(self):
        """#111: `politica_postura_sem_vlm` (texto) e os limiares/inclinacao do classificador de postura (numeros ou null)."""
        def val(am):
            return ar.validar_aditivos({"config": {"relogio": "sim", "amostragem": am}, "resultado": {}})[0]

        ok = {"politica_postura_sem_vlm": "qualquer_pessoa", "altura_pe_min_m": 1.2, "extensao_deitada_min_m": 1.0,
              "extensao_deitada_max_m": 2.4, "camera_pitch_down_deg": 25.0}
        self.assertEqual(val(ok), [])
        self.assertEqual(val({**ok, "camera_pitch_down_deg": None}), [])
        self.assertTrue(any("politica_postura_sem_vlm" in p for p in val({"politica_postura_sem_vlm": 1})))
        self.assertTrue(any("camera_pitch_down_deg" in p for p in val({"camera_pitch_down_deg": "25"})))


class AgregacaoVlm(unittest.TestCase):
    def setUp(self):
        runs, prob, _ = ar.carregar(EXEMPLO)
        self.assertEqual(prob, [])
        self.runs = runs

    def test_separar_cria_condicao_fallback(self):
        runs, tratadas = ar.separar_backend_trocado(self.runs, "separar")
        self.assertEqual(tratadas, ["run_002_8"])
        ag = ar.agregar(runs)
        self.assertIn("hibrido[fallback]", ag)
        self.assertEqual(ag["hibrido[fallback]"]["n"], 1)
        self.assertEqual(ag["hibrido"]["vlm"]["n_backend_trocado"], 0)
        self.assertEqual(ag["hibrido[fallback]"]["vlm"]["trocas_backend"], 1)

    def test_excluir_retira_a_run(self):
        runs, _ = ar.separar_backend_trocado(self.runs, "excluir")
        self.assertNotIn("run_002_8", [r["_dir"] for r in runs])
        self.assertNotIn("hibrido[fallback]", ar.agregar(runs))

    def test_incluir_mistura_e_conta(self):
        runs, _ = ar.separar_backend_trocado(self.runs, "incluir")
        ag = ar.agregar(runs)
        self.assertEqual(ag["hibrido"]["n"], 4)  # run invalida (005) fora; 001, 002, 003, 007
        self.assertEqual(ag["hibrido"]["vlm"]["n_backend_trocado"], 1)

    def test_metricas_vlm_do_hibrido(self):
        runs, _ = ar.separar_backend_trocado(self.runs, "separar")
        v = ar.agregar(runs)["hibrido"]["vlm"]
        # chamadas: run_001=4, run_003=5, run_007 (legado)=9
        self.assertAlmostEqual(v["metricas"]["chamadas"]["media"], 6.0)
        # visao so existe nos manifests novos: legado fica fora do n
        self.assertEqual(v["metricas"]["chamadas_visao"]["n"], 2)
        self.assertEqual(v["confirmacoes_por_backend"], {"yolo+vlm": 2})
        self.assertEqual(v["tokens"], {})  # recorder atual nao grava tokens

    def test_tokens_somam_quando_existem(self):
        rs = [{"vlm": {"chamadas": 1, "latencias_ms": [10], "tokens_prompt": 100, "tokens_completion": 20, "tokens_total": 120}},
              {"vlm": {"chamadas": 2, "latencias_ms": [20, 30], "tokens_prompt": 50, "tokens_completion": 5, "tokens_total": 55}},
              {"vlm": {"chamadas": None, "latencias_ms": [], "telemetria_ausente": True}}]
        v = ar.vlm_resumo(rs)
        self.assertEqual(v["tokens"], {"tokens_prompt": 150, "tokens_completion": 25, "tokens_total": 175})
        self.assertEqual(v["n_sem_telemetria"], 1)
        self.assertEqual(v["metricas"]["chamadas"]["n"], 2)  # None (sem telemetria) fora da media, nunca 0

    def test_ttd_verdadeira_separado_de_ttd(self):
        ag = ar.agregar(self.runs)
        self.assertIn("ttd_verdadeira_s", ag["hibrido"]["metricas"])
        self.assertEqual(ag["hibrido"]["metricas"]["ttd_verdadeira_s"]["n"], 3)  # 001, 002, 003; legado nao tem o campo

    def test_csv_tem_colunas_vlm(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = rodar(str(EXEMPLO), "--csv", "--relogio", "incluir", "--saida", tmp)  # exemplo e anterior a #50
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            cab = (Path(tmp) / "runs.csv").read_text(encoding="utf-8").splitlines()[0]
            for col in ("vlm_backend_trocado", "vlm_chamadas", "gt_session_id", "ttd_verdadeira_s"):
                self.assertIn(col, cab)
            self.assertTrue((Path(tmp) / "vlm.csv").is_file())
            self.assertIn("relogio", cab)


def _run(cond: str, nome: str, relogio, sucesso: bool = True, criterio_tempo: bool = True) -> dict:
    """Run sintetica minima (so o que o agregador le). relogio=None omite config.relogio."""
    cfg = {} if relogio is None else {"relogio": relogio}
    res = {"sucesso": sucesso}
    if criterio_tempo:
        res.update({"criterio_tempo": "ok" if relogio == "sim" else "nao_verificavel", "sucesso_sem_tempo": True})
    return {"_dir": nome, "condicao": cond, "valida": True, "config": cfg, "resultado": res,
            "_relogio": ar.relogio_da_run({"config": cfg})[0]}


class Relogio(unittest.TestCase):
    """#52: nunca somar SR de bases de relogio diferentes."""

    def setUp(self):
        self.runs = [_run("hibrido", "r1", "sim"), _run("hibrido", "r2", "sim", sucesso=False),
                     _run("hibrido", "r3", "parede", sucesso=False), _run("yolo_only", "r4", "parede", sucesso=False)]

    def test_politica_sim_exclui_e_lista(self):
        runs, fora = ar.separar_relogio(self.runs, "sim")
        self.assertEqual(fora, ["r3", "r4"])
        ag = ar.agregar(runs)
        self.assertEqual(list(ag), ["hibrido"])
        self.assertEqual(ag["hibrido"]["n"], 2)
        self.assertEqual(ag["hibrido"]["relogios"], ["sim"])
        self.assertEqual(ar.base_relogio(ag), "sim")

    def test_politica_separar_sufixa_nao_sim(self):
        runs, fora = ar.separar_relogio(self.runs, "separar")
        self.assertEqual(fora, ["r3", "r4"])
        ag = ar.agregar(runs)
        self.assertEqual(sorted(ag), ["hibrido", "hibrido[parede]", "yolo_only[parede]"])
        self.assertEqual(ag["hibrido"]["n"], 2)
        self.assertEqual(ag["hibrido[parede]"]["n"], 1)
        self.assertEqual(ag["hibrido[parede]"]["relogios"], ["parede"])

    def test_politica_incluir_mistura_e_marca_misto(self):
        runs, _ = ar.separar_relogio(self.runs, "incluir")
        ag = ar.agregar(runs)
        self.assertEqual(ag["hibrido"]["n"], 3)
        self.assertEqual(ag["hibrido"]["relogios"], ["parede", "sim"])
        self.assertEqual(ar.base_relogio(ag), "misto(parede+sim)")
        self.assertIn("MIXED", ar.tabela_latex(ag, "c"))

    def test_nota_de_relogio_na_tabela(self):
        runs, _ = ar.separar_relogio(self.runs, "sim")
        self.assertIn("clock basis: simulation seconds", ar.tabela_latex(ar.agregar(runs), "c"))
        runs, _ = ar.separar_relogio(self.runs[2:], "separar")
        self.assertIn("wall-clock", ar.tabela_latex(ar.agregar(runs), "c"))

    def test_relogio_derivado_de_tempo_base_e_desconhecido(self):
        self.assertEqual(ar.relogio_da_run({"config": {"relogio": "sim"}}), ("sim", "manifest"))
        self.assertEqual(ar.relogio_da_run({"config": {"tempo_base": "simulacao(/clock)"}}), ("sim", "tempo_base"))
        self.assertEqual(ar.relogio_da_run({"config": {"tempo_base": "parede"}}), ("parede", "tempo_base"))
        self.assertEqual(ar.relogio_da_run({"config": {"tempo_base": "indeterminado"}}), ("indeterminado", "tempo_base"))
        self.assertEqual(ar.relogio_da_run({"config": {}}), ("desconhecido", "ausente"))

    def test_validar_avisa_nao_sim_sem_reprovar(self):
        prob, av = ar.validar_aditivos({"config": {"relogio": "parede"}, "resultado": {"sucesso_sem_tempo": True}})
        self.assertEqual(prob, [])
        self.assertTrue(any("config.relogio=parede" in a and "sucesso_sem_tempo=True" in a for a in av))
        prob, av = ar.validar_aditivos({"config": {"relogio": "sim"}, "resultado": {}})
        self.assertFalse(any("config.relogio" in a for a in av))

    def test_validar_erro_se_falta_em_manifest_atual(self):
        prob, _ = ar.validar_aditivos({"config": {}, "resultado": {"criterio_tempo": "ok"}})
        self.assertTrue(any("config.relogio ausente" in p for p in prob))
        prob, av = ar.validar_aditivos({"config": {"tempo_base": "parede"}, "resultado": {}})  # legado: so aviso
        self.assertEqual(prob, [])
        self.assertTrue(any("derivada de config.tempo_base" in a for a in av))

    def test_config_amostragem_aditivo_e_validado(self):
        """#89: ausente passa; objeto com tipos certos passa; tipo errado ou nao-objeto reprova."""
        def val(am) -> list[str]:
            return ar.validar_aditivos({"config": {"relogio": "sim", "amostragem": am}, "resultado": {}})[0]
        ok = {"camera_hz": 15, "render_hz": 30, "settle_sec_padrao": 1.0, "max_steps": 25, "yolo_model": "yolov8n.pt",
              "vlm_pool": [{"nome": "primary"}], "extra_futuro": 1}
        self.assertEqual(val(ok), [])
        self.assertEqual(ar.validar_aditivos({"config": {"relogio": "sim"}, "resultado": {}})[0], [])  # manifest anterior
        self.assertTrue(any("camera_hz" in p for p in val({"camera_hz": "15"})))
        self.assertTrue(any("yolo_model" in p for p in val({"yolo_model": 3})))
        self.assertTrue(any("vlm_pool" in p for p in val({"vlm_pool": {}})))
        self.assertTrue(any("nao e objeto" in p for p in val([1])))

    def test_espera_gt_s_finita_e_nao_negativa_quando_presente(self):
        """#110: `espera_gt_s` negativa e recusada pelo pareador do gravador, entao o agregador a reprova; 0 e positivos
        passam; ausente (manifest anterior a #107) e null continuam aceitos."""
        def val(am) -> list[str]:
            return ar.validar_aditivos({"config": {"relogio": "sim", "amostragem": am}, "resultado": {}})[0]
        for ok in (0, 0.0, 0.25, 2.0, None):
            self.assertEqual(val({"espera_gt_s": ok}), [], ok)
        self.assertEqual(val({"camera_hz": 15}), [])                        # sem o campo: manifest antigo
        for ruim in (-1.0, -0.001, float("nan"), float("inf"), "0.25", True):
            self.assertTrue(any("espera_gt_s" in p for p in val({"espera_gt_s": ruim})), ruim)

    def test_validar_vocabulario_invalido_reprova(self):
        prob, _ = ar.validar_aditivos({"config": {"relogio": "wall"}, "resultado": {}})
        self.assertTrue(any("config.relogio" in p for p in prob))

    def test_motivo_ttd_sim_nulo_vocabulario(self):
        """#60: `resultado.t_primeira_deteccao_sim_motivo_nulo` ausente/null passa; valor do vocabulario com TTD
        simulado nulo passa; fora do vocabulario ou com TTD simulado preenchido reprova."""
        def val(res: dict) -> list[str]:
            return ar.validar_aditivos({"config": {"relogio": "sim"}, "resultado": res})[0]
        self.assertEqual(val({}), [])  # manifest anterior a #56
        self.assertEqual(val({"t_primeira_deteccao_sim_motivo_nulo": None, "t_primeira_deteccao_sim_s": 12.3}), [])
        for motivo in ("frame_sem_t_sim", "t0_sim_ausente"):
            self.assertEqual(val({"t_primeira_deteccao_sim_motivo_nulo": motivo, "t_primeira_deteccao_sim_s": None}), [], motivo)
        self.assertEqual(ar.MOTIVOS_TTD_SIM_NULO, {"frame_sem_t_sim", "t0_sim_ausente"})
        prob = val({"t_primeira_deteccao_sim_motivo_nulo": "sem_clock", "t_primeira_deteccao_sim_s": None})
        self.assertTrue(any("motivo_nulo" in p and "sem_clock" in p for p in prob), prob)
        prob = val({"t_primeira_deteccao_sim_motivo_nulo": "t0_sim_ausente", "t_primeira_deteccao_sim_s": 5.0})
        self.assertTrue(any("TTD simulado e null" in p for p in prob), prob)

    def test_campos_aditivos_da_66_problema_do_gt_e_piso_do_yolo(self):
        """#66: `config.ground_truth.problema` (str) e `config.yolo_conf_min` (numero >= 0 ou null); ausentes passam."""
        def val(config: dict, **extra) -> list[str]:
            j = {"config": {"relogio": "sim", **config}, "resultado": {}, **extra}
            return ar.validar_aditivos(j)[0]
        self.assertEqual(val({}), [])  # manifest anterior a #66
        gt_ok = {"session_id": "s1", "problema": ""}
        self.assertEqual(val({"ground_truth": gt_ok, "yolo_conf_min": 0.5}), [])
        self.assertEqual(val({"ground_truth": gt_ok, "yolo_conf_min": None}), [])  # piloto: checagem desligada
        invalida = {"valida": False, "motivo_invalida": "ground_truth: sessao desatualizada; yolo_conf: x"}
        self.assertEqual(val({"ground_truth": {"session_id": "s1", "problema": "sessao desatualizada"}}, **invalida), [])
        prob = val({"ground_truth": {"session_id": "s1", "problema": 3}})
        self.assertTrue(any("problema: esperado texto" in p for p in prob), prob)
        prob = val({"ground_truth": {"session_id": "s1", "problema": "sessao desatualizada"}})  # valida=true (default)
        self.assertTrue(any("problema preenchido" in p for p in prob), prob)
        prob = val({"ground_truth": {"session_id": "s1", "problema": "outro"}}, **invalida)  # motivo nao o cita
        self.assertTrue(any("problema preenchido" in p for p in prob), prob)
        for ruim in (-0.1, "0.5", True, float("inf")):
            prob = val({"yolo_conf_min": ruim})
            self.assertTrue(any("yolo_conf_min" in p for p in prob), (ruim, prob))

    def test_campos_aditivos_da_68_clock_reconstruido_e_termino(self):
        """#68: `config.clock.reconstruido_sem_telemetria` (bool), `config.clock.problema` e `resultado.termino` no vocabulario."""
        def val(clock=None, termino=None) -> list[str]:
            cfg = {"relogio": "sim"} if clock is None else {"relogio": "sim", "clock": clock}
            return ar.validar_aditivos({"config": cfg, "resultado": {} if termino is None else {"termino": termino}})[0]
        self.assertEqual(val(), [])  # manifest anterior
        self.assertEqual(val({"problema": "", "mensagens": 3}, "complete_task"), [])
        self.assertEqual(val({"problema": "sem_telemetria", "reconstruido_sem_telemetria": True}, "erro"), [])
        for termino in ("abort_nao_confirmado", "abort_recusado", "land_seguranca"):
            self.assertEqual(val(termino=termino), [], termino)
        self.assertTrue(any("clock.problema" in p for p in val({"problema": "inventado"})))
        # #73: valores nao hasheaveis viram problema reportado, sem traceback
        self.assertTrue(any("clock.problema" in p for p in val({"problema": []})))
        self.assertTrue(any("resultado.termino" in p for p in val(termino={})))
        self.assertTrue(any("reconstruido_sem_telemetria" in p for p in val({"problema": "", "reconstruido_sem_telemetria": "sim"})))
        self.assertTrue(any("resultado.termino" in p for p in val(termino="abortou")))
        self.assertEqual(ar.SEPARADOR_MOTIVOS, "; ")
        # o grupo "re-executar" separa os motivos pelo mesmo separador do escritor
        runs = [{"_dir": "r1", "valida": False, "motivo_invalida": f"ground_truth: ausente{ar.SEPARADOR_MOTIVOS}{ar.PREFIXO_INFRA_VLM} (timeout)"}]
        self.assertEqual(ar.reexecutar_infra_vlm(runs), ["r1"])

    def test_cli_validar_reprova_motivo_ttd_invalido(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            shutil.copytree(EXEMPLO / "run_001_7", camp / "run_001_7")
            mf = camp / "run_001_7" / "manifest.json"
            j = json.loads(mf.read_text(encoding="utf-8"))
            j["resultado"]["t_primeira_deteccao_sim_motivo_nulo"] = "inventado"
            mf.write_text(json.dumps(j), encoding="utf-8")
            out = rodar(str(camp), "--validar")
            self.assertNotEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("t_primeira_deteccao_sim_motivo_nulo", out.stdout + out.stderr)

    def _campanha(self, tmp: str) -> Path:
        camp = Path(tmp) / "c"
        for nome, rel in (("run_001_1", "sim"), ("run_002_1", "parede")):
            shutil.copytree(EXEMPLO / "run_001_7", camp / nome)
            mf = camp / nome / "manifest.json"
            j = json.loads(mf.read_text(encoding="utf-8"))
            j["config"]["relogio"] = rel
            j["resultado"].update({"criterio_tempo": "ok" if rel == "sim" else "nao_verificavel",
                                   "sucesso_sem_tempo": True, "sucesso": rel == "sim"})
            mf.write_text(json.dumps(j), encoding="utf-8")
        return camp

    def test_cli_validar_lista_excluidas_e_agregar_padrao_sim(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = self._campanha(tmp)
            out = rodar(str(camp), "--validar")
            self.assertEqual(out.returncode, 0, out.stdout)
            self.assertIn("run_002_1", out.stdout)
            self.assertIn("relogio != sim (1)", out.stdout)
            out = rodar(str(camp), "--csv", "--latex", "--saida", str(Path(tmp) / "o"))
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn("relogio=sim: 1 run(s)", out.stdout)
            self.assertIn("base de relogio da agregacao: sim", out.stdout)
            self.assertIn("clock basis: simulation", (Path(tmp) / "o" / "tabela.tex").read_text(encoding="utf-8"))
            linhas = (Path(tmp) / "o" / "resumo.csv").read_text(encoding="utf-8").splitlines()
            self.assertTrue(linhas[0].endswith("relogio,detector"))          # #114: coluna do detector (vazia sem config.detector)
            self.assertTrue(all(l.endswith(",sim,") for l in linhas[1:]))
            out = rodar(str(camp), "--relogio", "separar")
            self.assertIn("hibrido[parede]", out.stdout)

    def _run_invalida(self, camp: Path, nome: str, motivo: str) -> None:
        shutil.copytree(EXEMPLO / "run_001_7", camp / nome)
        mf = camp / nome / "manifest.json"
        j = json.loads(mf.read_text(encoding="utf-8"))
        j["valida"], j["motivo_invalida"] = False, motivo
        mf.write_text(json.dumps(j), encoding="utf-8")

    def test_cli_validar_imprime_o_grupo_reexecutar_inclusive_combinado_com_outra_causa(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            self._run_invalida(camp, "run_001_1", f"{ar.PREFIXO_INFRA_VLM} (http_503)")
            self._run_invalida(camp, "run_002_1", f"ground_truth: ausente; {ar.PREFIXO_INFRA_VLM} (timeout)")
            self._run_invalida(camp, "run_003_1", "yolo_conf: limiar efetivo 0.3 < 0.5 do protocolo")
            out = rodar(str(camp), "--validar")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            linha = next(l for l in out.stdout.splitlines() if "re-executar" in l)
            self.assertIn("run_001_1", linha)
            self.assertIn("run_002_1", linha)
            self.assertNotIn("run_003_1", linha)
            self.assertIn("(2)", linha)

    def test_cli_validar_sem_infra_vlm_nao_imprime_reexecutar(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            self._run_invalida(camp, "run_001_1", "yolo_conf: limiar")
            self.assertNotIn("re-executar", rodar(str(camp), "--validar").stdout)

    def test_cli_tudo_parede_no_padrao_sai_com_erro(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = self._campanha(tmp)
            shutil.rmtree(camp / "run_001_1")
            out = rodar(str(camp))
            self.assertEqual(out.returncode, 1)
            self.assertIn("nada a agregar", out.stdout)


class EstatisticaAmostral(unittest.TestCase):
    """#70: DP amostral, Mann-Whitney com empates, contraste pareado por seed, Holm. Valores calculados a mao."""

    def test_dp_amostral_n_menos_1(self):
        # [2,4,4,4,5,5,7,9]: soma dos quadrados dos desvios = 32 -> s = sqrt(32/7); populacional seria 2
        self.assertAlmostEqual(ar.desvio_amostral([2, 4, 4, 4, 5, 5, 7, 9]), (32 / 7) ** 0.5, places=9)
        self.assertTrue(math.isnan(ar.desvio_amostral([3.0])))  # N=1: indefinido, nao 0
        self.assertAlmostEqual(ar._estat([1.0, 3.0], "s")["dp"], 2 ** 0.5, places=9)

    def test_mann_whitney_empates_na_variancia(self):
        # a=[1,2,3], b=[2,3,4]: postos 1; 2,5 2,5; 4,5 4,5; 6 -> R1=8, U1=2, U=min(2,7)=2
        # empates t=(2,2): sum(t^3-t)=12; var = 9/12*(7-12/30)=4,95; z=(2-4,5+0,5)/sqrt(4,95); p=2*(1-Phi(0,8989))=0,3687
        _, emp = ar._postos([1, 2, 3, 2, 3, 4])
        self.assertEqual(sorted(emp), [1, 1, 2, 2])
        self.assertAlmostEqual(ar.mw_variancia(3, 3, emp), 4.95, places=9)
        u, p = ar.mann_whitney([1, 2, 3], [2, 3, 4])
        self.assertEqual(u, 2)
        self.assertAlmostEqual(p, 0.3687, places=3)
        self.assertLess(ar.mw_variancia(3, 3, emp), 3 * 3 * 7 / 12)  # sem correcao seria 5,25

    def test_mann_whitney_tudo_igual(self):
        self.assertEqual(ar.mann_whitney([2, 2, 2], [2, 2, 2])[1], 1.0)

    def test_wilcoxon_exato(self):
        # d=1..6 todos positivos: W+=21, so 2 de 64 sinais atingem o extremo -> p=2/64
        w, p, n = ar.wilcoxon_pareado([1, 2, 3, 4, 5, 6])
        self.assertEqual((w, n), (21, 6))
        self.assertAlmostEqual(p, 2 / 64, places=9)
        # d=[1,2,3,4,5,-6]: W+=15; subconjuntos de {1..6} com soma <=6: 14 (e 14 com soma >=15) -> p=28/64
        w, p, _ = ar.wilcoxon_pareado([1, 2, 3, 4, 5, -6])
        self.assertEqual(w, 15)
        self.assertAlmostEqual(p, 28 / 64, places=9)

    def test_wilcoxon_descarta_zeros(self):
        self.assertEqual(ar.wilcoxon_pareado([0, 0, 0])[1:], (1.0, 0))
        self.assertEqual(ar.wilcoxon_pareado([0, 1, 2, 3, 4, 5, 6])[2], 6)

    def test_holm(self):
        # ordenados .01,.03,.04 com m=3: .03, .06, max(.06, .04)=.06
        for got, esp in zip(ar.holm([0.01, 0.04, 0.03]), [0.03, 0.06, 0.06]):
            self.assertAlmostEqual(got, esp, places=9)
        self.assertEqual(ar.holm([0.5, 0.9]), [1.0, 1.0])  # .5*2=1.0; max(1.0, .9*1)
        self.assertTrue(math.isnan(ar.holm([float("nan"), 0.2])[0]))
        self.assertEqual(ar.holm([float("nan"), 0.2])[1], 0.2)  # NaN nao conta na familia

    def test_contraste_pareado_por_seed(self):
        base = {s: 10.0 for s in range(1, 7)}
        base[99] = 1000.0  # seed sem par: fica de fora
        cond = {s: 10.0 + s for s in range(1, 7)}  # diferencas 1..6
        c = ar.contraste_pareado(base, cond)
        self.assertEqual(c["n_pares"], 6)
        self.assertAlmostEqual(c["dif_media"], 3.5)
        self.assertAlmostEqual(c["wilcoxon_p"], 2 / 64)
        self.assertTrue(1.0 <= c["ic_lo"] <= 3.5 <= c["ic_hi"] <= 6.0)
        self.assertEqual(c, ar.contraste_pareado(base, cond))  # reprodutivel (semente fixa)

    def test_wilcoxon_so_com_6_pares(self):
        c = ar.contraste_pareado({1: 0.0, 2: 0.0, 3: 0.0, 4: 0.0, 5: 0.0}, {1: 1.0, 2: 2.0, 3: 3.0, 4: 4.0, 5: 5.0})
        self.assertEqual(c["n_pares"], 5)
        self.assertTrue(math.isnan(c["wilcoxon_p"]))

    def _runs(self):
        out = []
        for seed in range(1, 7):
            for cond, base in (("varredura_fixa", 20.0), ("hibrido", 20.0 + seed)):
                out.append({"_dir": f"{cond}_{seed}", "condicao": cond, "seed": seed, "valida": True,
                            "config": {"relogio": "sim"}, "_relogio": "sim",
                            "resultado": {"sucesso": True, "passos": base, "t_missao_s": base * 2}})
        return out

    def test_contrastes_e_familia(self):
        ag = ar.agregar(self._runs())
        linhas = ar.contrastes(ag, "hibrido", "varredura_fixa")
        self.assertEqual([l["metrica"] for l in linhas], ["sr", "passos", "t_missao_s"])
        passos = linhas[1]
        self.assertEqual(passos["n_pares"], 6)
        self.assertAlmostEqual(passos["dif_media"], 3.5)
        self.assertEqual(passos["teste_familia"], "wilcoxon")
        ar.aplicar_holm(linhas)
        self.assertGreaterEqual(passos["p_holm"], passos["p_familia"])
        self.assertAlmostEqual(ag["hibrido"]["metricas"]["passos"]["dp"], ar.desvio_amostral([21, 22, 23, 24, 25, 26]))

    def test_cli_contrastes_csv_e_familia(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            camp.mkdir()
            for r in self._runs():
                d = camp / f"run_{r['_dir']}"
                d.mkdir()
                j = {k: v for k, v in r.items() if not k.startswith("_")}
                j.update({"campanha": "c", "run": r["_dir"], "inicio": "x", "commit_tracking": "x", "tarefa": "t"})
                (d / "manifest.json").write_text(json.dumps(j), encoding="utf-8")
            out = Path(tmp) / "out"
            res = rodar(str(camp), "--baseline", "varredura_fixa", "--condicao", "hibrido", "--familia",
                        "--saida", str(out), "--csv", "--latex")
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)
            self.assertIn("EXPLORATORIO", res.stdout)
            self.assertIn("pareado por seed: n_pares=6", res.stdout)
            linhas = (out / "contrastes.csv").read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(linhas), 4)  # cabecalho + sr + passos + t_missao_s
            self.assertIn("p_holm", linhas[0])
            self.assertIn("sample s.d.", (out / "tabela.tex").read_text(encoding="utf-8"))

    def test_rotulo_eixo_passos_e_legenda(self):
        self.assertEqual(ar.ROTULO_EIXO_PASSOS, "Tool calls (agent) / scan points (fixed sweep)")
        self.assertIn("median", " ".join(ar.LEGENDA_BOX))


class TestRotulos(unittest.TestCase):
    def test_mapa_en(self):
        self.assertEqual([ar.rotulo(c) for c in ("hibrido", "vlm_only", "yolo_only", "varredura_fixa")],
                         ["Hybrid", "VLM-only", "YOLO-only", "Fixed sweep"])

    def test_sufixo_preservado_e_desconhecido_intacto(self):
        self.assertEqual(ar.rotulo("hibrido[fallback]", "en"), "Hybrid[fallback]")
        self.assertEqual(ar.rotulo("outra_cond", "en"), "outra_cond")

    def test_pt_preserva_nomes_internos(self):
        for c in ("hibrido", "vlm_only", "yolo_only", "varredura_fixa", "hibrido[fallback]"):
            self.assertEqual(ar.rotulo(c, "pt"), c)

    def test_tabela_usa_rotulos(self):
        ag = ar.agregar([_run("varredura_fixa", "r1", "sim")])
        self.assertIn("Fixed sweep &", ar.tabela_latex(ag, "c", "en"))
        self.assertIn("varredura\\_fixa &", ar.tabela_latex(ag, "c", "pt"))


class FormaDoScript(unittest.TestCase):
    """Forma do codigo (#76): funcoes curtas, formatacao pura, padrao unico de rotulos."""

    def test_funcoes_da_skill_ate_120_linhas(self):
        import ast
        longas = []
        for py in sorted(AQUI.glob("*.py")):
            for n in ast.walk(ast.parse(py.read_text(encoding="utf-8"))):
                if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    tam = n.end_lineno - n.lineno + 1
                    if tam > 120:
                        longas.append(f"{py.name}:{n.name} ({tam})")
        self.assertEqual(longas, [])

    def _ag_contraste(self):
        runs = [_run("hibrido", f"a{i}", "sim") for i in range(3)] + [_run("varredura_fixa", f"b{i}", "sim") for i in range(3)]
        return ar.agregar(runs)

    def test_formatar_contrastes_e_puro_e_igual_ao_print(self):
        import contextlib
        import io
        ag = self._ag_contraste()
        linhas = ar.contrastes(ag, "hibrido", "varredura_fixa")
        texto = ar.formatar_contrastes(linhas, False)
        self.assertIsInstance(texto, str)
        self.assertIn("== hibrido vs varredura_fixa", texto)
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertEqual(ar.formatar_contrastes(linhas, False), texto)
        self.assertEqual(buf.getvalue(), "")  # formatar nao imprime
        with contextlib.redirect_stdout(buf):
            ar.imprimir_contrastes(linhas, False)
        self.assertEqual(buf.getvalue(), texto + "\n")
        self.assertEqual(ar.comparar(ag, "hibrido", "varredura_fixa"), texto)

    def test_por_seed_devolve_descartadas(self):
        usadas, fora = ar._por_seed({"seeds": [1, 1, 2, 3, 3, None], "valores": [1.0, 2.0, 3.0, 4.0, 5.0, 6.0]})
        self.assertEqual(usadas, {2: 3.0})
        self.assertEqual(fora, 2)
        self.assertEqual(ar._por_seed({"seeds": [1, 2], "valores": [1.0, 2.0]}), ({1: 1.0, 2: 2.0}, 0))

    def test_saida_informa_seeds_repetidas_fora(self):
        def mk(cond, vals):
            return {"n": len(vals), "media": sum(vals) / len(vals), "valores": vals, "unidade": "s",
                    "seeds": [1, 1, 2, 3, 4, 5, 6][:len(vals)]}
        base = {"n": 7, "sucessos": 7, "sr": 1.0, "metricas": {"ttd_s": mk("b", [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0])}}
        cond = {"n": 7, "sucessos": 7, "sr": 1.0, "metricas": {"ttd_s": mk("c", [2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 9.0])}}
        linhas = ar.contrastes({"c": cond, "b": base}, "c", "b")
        l = [x for x in linhas if x["metrica"] == "ttd_s"][0]
        self.assertEqual((l["n_pares"], l["seeds_fora"]), (5, 2))  # seed 1 repetida nos dois grupos
        self.assertIn("n_pares=5 (2 seeds repetidas fora)", ar.formatar_contrastes(linhas, False))

    def test_rotulos_padrao_unico(self):
        self.assertEqual(ar.ROTULOS_PADRAO, "en")
        ag = ar.agregar([_run("varredura_fixa", "r1", "sim")])
        self.assertEqual(ar.tabela_latex(ag, "c"), ar.tabela_latex(ag, "c", ar.ROTULOS_PADRAO))
        self.assertIn("Fixed sweep &", ar.tabela_latex(ag, "c"))


CAB_PROJECAO = ("campanha,run,seed,condicao,idx_confirmacao,backend,classe_projetada,ambiguo,pe_truncado,dist_vitima_m,raio_alvo_m")


def _linha_proj(run, cond, classe, ambiguo="", trunc="False", dist="", idx=0, campanha="c00_exemplo"):
    return f"{campanha},{run},1,{cond},{idx},yolo,{classe},{ambiguo},{trunc},{dist},3\n"


def _run_conf(cond: str, nome: str, n_conf: int = 1, relogio: str = "sim") -> dict:
    r = _run(cond, nome, relogio)
    r["deteccao"] = {"confirmacoes": [{"classe": "verdadeira"} for _ in range(n_conf)]}
    return r


class Projecao(unittest.TestCase):
    """#84/#85: --projecao recomputa o resumo do CSV por confirmacao SO das runs filtradas e exporta tabela_projecao.tex."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.csv = Path(self._tmp.name) / "repontuacao_projecao.csv"
        linhas = [
            _linha_proj("run_001_7", "hibrido", "verdadeira_projetada", dist="1.5"),
            _linha_proj("run_002_8", "hibrido", "falso_positivo_projetado", dist="20"),
            _linha_proj("run_003_9", "hibrido", "ambiguo", ambiguo="caixas_multiplas", dist="9"),
            _linha_proj("run_004_7", "yolo_only", "falso_positivo_projetado", trunc="True", dist="10"),
            _linha_proj("run_006_8", "vlm_only", "ambiguo", ambiguo="sem_caixa"),
        ]
        self.csv.write_text(CAB_PROJECAO + "\n" + "".join(linhas), encoding="utf-8")
        self.runs = [_run_conf("hibrido", "run_001_7"), _run_conf("hibrido", "run_002_8"), _run_conf("hibrido", "run_003_9"),
                     _run_conf("yolo_only", "run_004_7"), _run_conf("vlm_only", "run_006_8")]
        self.ag = ar.agregar(self.runs)

    def _carregar(self, runs=None, campanha="c00_exemplo"):
        return ar.carregar_projecao(self.csv, self.runs if runs is None else runs, campanha)

    def test_resumo_por_condicao_a_partir_das_confirmacoes(self):
        p = self._carregar()
        self.assertEqual(sorted(p), ["hibrido", "vlm_only", "yolo_only"])
        h = p["hibrido"]
        self.assertEqual((h["n_confirmacoes"], h["pontuaveis"], h["verdadeira_projetada"], h["ambiguo_caixas_multiplas"]), (3.0, 2.0, 1.0, 1.0))
        self.assertAlmostEqual(h["frac_proxima"], 0.5)
        self.assertAlmostEqual(h["erro_medio_pos_m"], (1.5 + 20) / 2)
        self.assertEqual((p["yolo_only"]["pe_truncado"], p["yolo_only"]["pontuaveis_sem_truncados"]), (1.0, 0.0))
        self.assertTrue(math.isnan(p["yolo_only"]["frac_sem_truncados"]) and math.isnan(p["vlm_only"]["frac_proxima"]))
        self.assertEqual(p["vlm_only"]["ambiguo_sem_caixa"], 1.0)

    def test_so_as_runs_filtradas_entram_nao_ha_denominador_misto(self):
        # o experimento do revisor: filtro deixa 1 run hibrida; a tabela suplementar nao pode mostrar N=3 ao lado de n=1
        so_uma = [r for r in self.runs if r["_dir"] == "run_001_7"]
        p = self._carregar(so_uma)
        self.assertEqual(list(p), ["hibrido"])
        self.assertEqual((p["hibrido"]["n_confirmacoes"], p["hibrido"]["pontuaveis"]), (1.0, 1.0))
        self.assertEqual(ar.agregar(so_uma)["hibrido"]["n"], 1)

    def test_condicao_da_agregacao_manda_na_linha(self):
        runs = [{**r, "condicao": "hibrido[fallback]"} if r["_dir"] == "run_003_9" else r for r in self.runs]
        p = self._carregar(runs)
        self.assertEqual(p["hibrido[fallback]"]["n_confirmacoes"], 1.0)
        self.assertEqual(p["hibrido"]["n_confirmacoes"], 2.0)

    def test_run_filtrada_sem_as_confirmacoes_do_manifest_falha(self):
        runs = self.runs + [_run_conf("hibrido", "run_009_9")]                       # nao esta no CSV
        with self.assertRaisesRegex(ValueError, r"run_009_9: 0 linha\(s\) no CSV x 1"):
            self._carregar(runs)
        com_duas = [_run_conf("hibrido", "run_001_7", n_conf=2)] + self.runs[1:]    # o manifest tem 2, o CSV 1
        with self.assertRaisesRegex(ValueError, r"run_001_7: 1 linha\(s\) no CSV x 2"):
            self._carregar(com_duas)

    def test_csv_de_outra_campanha_falha(self):
        with self.assertRaisesRegex(ValueError, "campanha"):
            self._carregar(campanha="c01_outra")

    def test_run_invalida_nao_exige_linhas(self):
        invalida = {**_run_conf("hibrido", "run_005_7"), "valida": False}
        self.assertEqual(sorted(self._carregar(self.runs + [invalida])), ["hibrido", "vlm_only", "yolo_only"])

    def test_csv_sem_coluna_obrigatoria_falha(self):
        self.csv.write_text("condicao,n_confirmacoes\nhibrido,3\n", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "colunas ausentes"):
            self._carregar()

    def test_fracao_em_texto_traz_k_sobre_n_com_uma_casa(self):
        linhas = [_linha_proj(f"run_{i:03d}_1", "varredura_fixa", "verdadeira_projetada" if i == 0 else "falso_positivo_projetado", dist="5")
                  for i in range(8)]
        self.csv.write_text(CAB_PROJECAO + "\n" + "".join(linhas), encoding="utf-8")
        runs = [_run_conf("varredura_fixa", f"run_{i:03d}_1") for i in range(8)]
        p = self._carregar(runs)
        self.assertEqual(ar.fracao_projecao_txt(p["varredura_fixa"]), "12.5 (1/8) [2, 47]")      # nao "12"
        self.assertEqual(ar.fracao_projecao_txt(None), "--")
        self.assertEqual(ar.fracao_projecao_txt({"pontuaveis": 0.0, "frac_proxima": float("nan")}), "--")   # sem confirmacao pontuavel

    def test_tabela_ganha_a_coluna_so_com_projecao(self):
        sem = ar.tabela_latex(self.ag, "c")
        com = ar.tabela_latex(self.ag, "c", projecao=self._carregar())
        self.assertNotIn("near victim", sem)
        self.assertEqual(sem, ar.tabela_latex(self.ag, "c", projecao=None))
        self.assertIn("Box near victim, $k/n$ (\\%)", com)
        self.assertNotIn("SR (projection)", com)
        linha = [x for x in com.splitlines() if x.lstrip().startswith("Hybrid")][0]
        self.assertIn("50.0 (1/2) [", linha)
        self.assertEqual(com.count("&") - sem.count("&"), len(self.ag) + 1)     # +1 celula por linha de condicao e +1 no cabecalho

    def test_tabela_projecao_tex(self):
        t = ar.tabela_projecao_latex(self.ag, self._carregar(), "c01_x")
        self.assertIn("\\label{tab:c01_x_proj}", t)
        self.assertIn("within 3\\,m of a victim", t)
        self.assertIn("not victim identification", t)
        self.assertIn("Hybrid & 3 & 2 & 50.0 (1/2) [", t)
        self.assertIn("& 10.8 & 0/1/0 & 0 \\\\", t)
        self.assertIn("VLM-only & 1 & 0 & -- & -- & 1/0/0 & 0 \\\\", t)
        self.assertIn("YOLO-only & 1 & 1 & 0.0 (0/1) [", t)
        self.assertEqual(t.count("\\begin{tabular}"), 1)

    def _exemplo_csv(self) -> Path:
        """CSV por confirmacao do exemplo (campanha c00_exemplo): 1 linha por confirmacao de cada run valida."""
        runs, _, _ = ar.carregar(EXEMPLO)
        linhas = "".join(_linha_proj(r["_dir"], r["condicao"], "falso_positivo_projetado", dist="12", idx=i)
                         for r in runs if r.get("valida", True) for i in range(len((r.get("deteccao") or {}).get("confirmacoes") or [])))
        p = Path(self._tmp.name) / "exemplo.csv"
        p.write_text(CAB_PROJECAO + "\n" + linhas, encoding="utf-8")
        return p

    def test_cli_exporta_as_duas_tabelas(self):
        saida = Path(self._tmp.name) / "out"
        out = rodar(str(EXEMPLO), "--relogio", "incluir", "--latex", "--saida", str(saida), "--projecao", str(self._exemplo_csv()))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertTrue((saida / "tabela_projecao.tex").is_file())
        self.assertIn("Box near victim", (saida / "tabela.tex").read_text(encoding="utf-8"))
        self.assertIn("caixa a <= raio de vitima (projecao):", out.stdout)

    def test_cli_sem_projecao_nao_gera_tabela_projecao(self):
        saida = Path(self._tmp.name) / "out"
        out = rodar(str(EXEMPLO), "--relogio", "incluir", "--latex", "--saida", str(saida))
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertFalse((saida / "tabela_projecao.tex").exists())

    def test_cli_csv_invalido_ou_de_outra_campanha_sai_com_erro(self):
        self.csv.write_text("condicao\nx\n", encoding="utf-8")
        out = rodar(str(EXEMPLO), "--relogio", "incluir", "--projecao", str(self.csv))
        self.assertEqual((out.returncode, "erro em --projecao" in out.stdout), (2, True))
        self.csv.write_text(CAB_PROJECAO + "\n" + _linha_proj("run_001_7", "hibrido", "verdadeira_projetada"), encoding="utf-8")
        out = rodar(str(EXEMPLO), "--relogio", "incluir", "--projecao", str(self.csv))       # faltam as outras runs do exemplo
        self.assertEqual((out.returncode, "nao corresponde" in out.stdout), (2, True))

    def test_cli_csv_da_campanha_errada_nao_junta(self):
        errado = Path(self._tmp.name) / "errado.csv"
        errado.write_text(self._exemplo_csv().read_text(encoding="utf-8").replace("c00_exemplo", "c99_outra"), encoding="utf-8")
        out = rodar(str(EXEMPLO), "--relogio", "incluir", "--projecao", str(errado))
        self.assertEqual(out.returncode, 2)
        self.assertIn("c99_outra", out.stdout)


# Telemetria `vlm` da baseline `varredura_fixa` como o gravador a escreve (as 12 da c02): nenhuma chamada, nenhum modelo, nenhuma troca (#122, rodada 3).
VLM_BASELINE = {"chamadas": 0, "latencias_ms": [], "chamadas_planejamento": 0, "chamadas_visao": 0, "latencias_planejamento_ms": [],
                "latencias_visao_ms": [], "erros": {}, "telemetria_ausente": False, "backend_trocado": False, "backend_usado": None,
                "modelos_usados": [], "trocas_chave": 0, "trocas_backend": 0, "chaves_usadas": [], "erros_por_chave": {}, "eventos_pool": []}


class ProtocoloC02_118(unittest.TestCase):
    """#118: o rotulo da condicao tem de ser o tratamento EFETIVO (`config.perception_mode`), a c02 e SEM tiling, o hibrido confirma com o VLM
    e confirmacao com caixa associada fora da `origem` e aviso forte. Manifests sinteticos + os 4 reais da seed 1 (leitura)."""

    CAIXA = [300.0, 300.0, 420.0, 340.0]
    COM_AGENTE = ("hibrido", "yolo_only", "vlm_only")   # #122 (rodada 2): os tres bracos que chamam o VLM; so `varredura_fixa` nao
    REAIS = AQUI.parents[2] / "npl-drone-tracking" / "runs" / "c02_deslizamento"

    @classmethod
    def _m(cls, cond="hibrido", modo=None, *, tiling=None, confirma=True, perfil="c02", associacao="origem", detector_=True,
           vlm_model=ar.VLM_PRIMARIO_C02, **conf) -> dict:
        modo = modo or ar.MODO_POR_CONDICAO[cond]
        cfg = {"perception_mode": modo, "perfil_cenario": perfil, "yolo_confirm_vlm": confirma, **conf}
        if vlm_model is not None and cond != "varredura_fixa" and modo in ("hybrid", "vlm_only", "yolo_only"):   # #121/#122: os 3 bracos com agente registram o modelo efetivo (varredura_fixa nao chama o VLM)
            cfg["amostragem"] = {"vlm_model": vlm_model}
        if detector_ and modo != "vlm_only":
            cfg["detector"] = detector(tiling=tiling)
        j = {"condicao": cond, "config": cfg, "resultado": {}, "deteccao": {"confirmacoes": [{"box": cls.CAIXA, "associacao": associacao}]}}
        if cond == "varredura_fixa":
            j["vlm"] = json.loads(json.dumps(VLM_BASELINE))     # baseline: telemetria do VLM zerada (rodada 3 a confere)
            identidade_pre_emenda(j)                            # braco pre-emenda: `inicio` com fuso + identidade da run_001_1 (rodada 2 da #130)
        return j

    def _val(self, j, protocolo=None):
        return ar.validar_protocolo_c02(j, protocolo)

    def test_os_quatro_tratamentos_corretos_passam_sem_aviso(self):
        for cond in ar.MODO_POR_CONDICAO:
            for protocolo in (None, "c02"):
                with self.subTest(cond=cond, protocolo=protocolo):
                    self.assertEqual(self._val(self._m(cond), protocolo), ([], []))

    def test_rotulo_diferente_do_modo_efetivo_reprova_em_cada_condicao(self):
        for cond, esperado in ar.MODO_POR_CONDICAO.items():
            for modo in sorted(ar.MODOS_PERCEPCAO - {esperado}):
                with self.subTest(cond=cond, modo=modo):
                    prob, _ = self._val(self._m(cond, modo))
                    self.assertTrue(any("exige config.perception_mode" in p and repr(modo) in p for p in prob), prob)

    def test_rotulo_x_modo_vale_fora_da_c02_e_modo_ausente_de_manifest_antigo_e_aceito(self):
        self.assertTrue(self._val({"condicao": "vlm_only", "config": {"perception_mode": "hybrid"}})[0])      # c01: sem perfil, sem flag
        self.assertEqual(self._val({"condicao": "vlm_only", "config": {}}), ([], []))
        self.assertEqual(self._val({"condicao": "missionagent", "config": {"perception_mode": "hybrid"}}), ([], []))   # outro vocabulario

    def test_tiling_no_detector_reprova_na_c02_por_flag_ou_por_perfil_mas_nao_em_outra_campanha(self):
        tiling = {"linhas": 2, "colunas": 2, "sobreposicao": 0.2}
        for cond in ("hibrido", "yolo_only", "varredura_fixa"):
            with self.subTest(cond=cond):
                self.assertTrue(any("tiling" in p for p in self._val(self._m(cond, tiling=tiling), "c02")[0]))
                self.assertTrue(any("tiling" in p for p in self._val(self._m(cond, tiling=tiling))[0]))                  # pelo perfil
                self.assertEqual(self._val(self._m(cond, tiling=tiling, perfil="c01")), ([], []))                         # c01: livre
        # com flag, so o perfil do manifest errado tambem reprova
        self.assertTrue(any("perfil_cenario" in p for p in self._val(self._m(tiling=None, perfil="c01"), "c02")[0]))

    def test_hibrido_sem_confirmacao_do_vlm_reprova_e_os_outros_bracos_ignoram_a_chave(self):
        self.assertTrue(any("yolo_confirm_vlm" in p for p in self._val(self._m("hibrido", confirma=False))[0]))
        self.assertTrue(any("yolo_confirm_vlm" in p for p in self._val(self._m("hibrido", confirma=None), "c02")[0]))
        for cond in ("yolo_only", "vlm_only", "varredura_fixa"):
            self.assertEqual(self._val(self._m(cond, confirma=False), "c02"), ([], []), cond)

    def test_flag_explicita_reprova_o_que_nao_e_verificavel_e_o_perfil_so_avisa(self):
        j = self._m("yolo_only", detector_=False)
        self.assertTrue(any("config.detector ausente" in p for p in self._val(j, "c02")[0]))
        prob, av = self._val(j)                                                                    # smoke anterior a #114 (so o perfil)
        self.assertEqual(prob, [])
        self.assertTrue(any("AVISO FORTE" in a and "config.detector ausente" in a for a in av), av)
        sem_modo = self._m("hibrido")
        del sem_modo["config"]["perception_mode"]
        self.assertTrue(any("perception_mode ausente" in p for p in self._val(sem_modo, "c02")[0]))
        self.assertTrue(any("fora das quatro" in p for p in self._val({**self._m("hibrido"), "condicao": "missionagent"}, "c02")[0]))

    def test_vlm_only_sem_detector_e_o_esperado(self):
        self.assertEqual(self._val(self._m("vlm_only"), "c02"), ([], []))
        com_tiling = self._m("vlm_only")
        com_tiling["config"]["detector"] = detector(tiling={"linhas": 2, "colunas": 2, "sobreposicao": 0.2})   # detector inesperado: vale a regra
        self.assertTrue(any("tiling" in p for p in self._val(com_tiling, "c02")[0]))

    def test_confirmacao_com_caixa_e_associacao_fora_da_origem_e_aviso_forte_e_nao_reprova(self):
        for assoc in ("tolerancia", "indisponivel", None):
            with self.subTest(associacao=assoc):
                prob, av = self._val(self._m("hibrido", associacao=assoc), "c02")
                self.assertEqual(prob, [])
                self.assertEqual(len(av), 1)
                self.assertIn("AVISO FORTE", av[0])
                self.assertIn("MAVROS_USE_SIM_TIME=true", av[0])
        j = self._m("hibrido", associacao="indisponivel")
        j["deteccao"]["confirmacoes"][0]["box"] = None                                              # sem caixa nao ha o que associar
        self.assertEqual(self._val(j, "c02"), ([], []))

    def test_carregar_exclui_a_run_reprovada_e_a_cli_sai_com_erro(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            for i, (cond, modo) in enumerate((("hibrido", "hybrid"), ("vlm_only", "hybrid")), 1):   # a segunda: rotulo vlm_only, modo efetivo hybrid
                shutil.copytree(EXEMPLO / "run_001_7", camp / f"run_{i:03d}_{i}")
                mf = camp / f"run_{i:03d}_{i}" / "manifest.json"
                j = json.loads(mf.read_text(encoding="utf-8"))
                j["condicao"] = cond
                j["config"].update({"perception_mode": modo, "relogio": "sim"})
                j["resultado"].update({"criterio_tempo": "ok", "sucesso_sem_tempo": True, "sucesso": True})
                mf.write_text(json.dumps(j), encoding="utf-8")
            runs, problemas, _ = ar.carregar(camp)
            self.assertEqual([r["_dir"] for r in runs], ["run_001_1"])
            self.assertTrue(any(p.startswith("run_002_2:") and "exige config.perception_mode='vlm_only'" in p for p in problemas), problemas)
            out = rodar(str(camp), "--validar")
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertIn("exige config.perception_mode", out.stdout)

    def test_cli_protocolo_c02_reprova_tiling_e_sem_a_flag_o_perfil_do_manifest_basta(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            shutil.copytree(EXEMPLO / "run_001_7", camp / "run_901_1")
            mf = camp / "run_901_1" / "manifest.json"
            j = json.loads(mf.read_text(encoding="utf-8"))
            j["condicao"] = "yolo_only"
            j["run"], j["mission_id"] = "run_901_1", _mission_id("run_901_1")      # c02: `run` = diretorio e `mission_id` textual (rodada 3 da #130)
            j["config"].update({"perception_mode": "yolo_only", "relogio": "sim", "perfil_cenario": "c02", "vlm_model": ar.VLM_PRIMARIO_C02,
                                "amostragem": {"vlm_model": ar.VLM_PRIMARIO_C02},   # #122: o yolo_only chama o VLM e entra na validacao
                                "detector": detector(tiling={"linhas": 2, "colunas": 2, "sobreposicao": 0.2})})
            j["resultado"].update({"criterio_tempo": "ok", "sucesso_sem_tempo": True, "sucesso": True})
            j["deteccao"] = {"confirmacoes": []}
            mf.write_text(json.dumps(j), encoding="utf-8")
            for args in (("--validar", "--protocolo", "c02"), ("--validar",)):
                out = rodar(str(camp), *args)
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn("config.detector.tiling", out.stdout)
            j["config"]["detector"] = detector()
            mf.write_text(json.dumps(j), encoding="utf-8")
            out = rodar(str(camp), "--validar", "--protocolo", "c02")
            self.assertEqual(out.returncode, 0, out.stdout)

    # ---- termino=erro com valida=true (#123) ----
    def test_termino_erro_valido_reprova_na_c02_e_invalido_ou_outro_termino_nao(self):
        for cond in ar.MODO_POR_CONDICAO:
            for protocolo in (None, "c02"):
                with self.subTest(cond=cond, protocolo=protocolo):
                    j = self._m(cond)
                    j["resultado"] = {"termino": "erro"}
                    prob, _ = self._val({**j, "valida": True}, protocolo)
                    self.assertTrue(any("termino='erro' com valida=true" in p for p in prob), prob)
                    self.assertTrue(any("termino='erro' com valida=true" in p for p in self._val(j, protocolo)[0]))   # valida ausente = verdadeira
                    self.assertEqual(self._val({**j, "valida": False}, protocolo), ([], []))        # invalida por infra: nao e problema
                    j["resultado"] = {"termino": "complete_task"}
                    self.assertEqual(self._val({**j, "valida": True}, protocolo), ([], []))
        fora = {"condicao": "missionagent", "config": {}, "resultado": {"termino": "erro"}, "valida": True}
        self.assertEqual(self._val(fora), ([], []))                                                  # c01 (sem perfil, sem flag): inalterada

    def test_cli_c02_reprova_run_erro_valida_e_aceita_a_mesma_run_invalida_por_infra(self):
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            shutil.copytree(EXEMPLO / "run_001_7", camp / "run_901_1")
            mf = camp / "run_901_1" / "manifest.json"
            j = json.loads(mf.read_text(encoding="utf-8"))
            j["condicao"] = "yolo_only"
            j["run"], j["mission_id"] = "run_901_1", _mission_id("run_901_1")      # c02: `run` = diretorio e `mission_id` textual (rodada 3 da #130)
            j["config"].update({"perception_mode": "yolo_only", "relogio": "sim", "perfil_cenario": "c02", "detector": detector(),
                                "vlm_model": ar.VLM_PRIMARIO_C02, "amostragem": {"vlm_model": ar.VLM_PRIMARIO_C02}})   # #122: yolo_only valida o VLM
            j["resultado"].update({"criterio_tempo": "ok", "sucesso_sem_tempo": False, "sucesso": False, "termino": "erro"})
            j["deteccao"] = {"confirmacoes": []}
            j["valida"], j["motivo_invalida"] = True, ""
            mf.write_text(json.dumps(j), encoding="utf-8")
            for args in (("--validar", "--protocolo", "c02"), ("--validar",)):
                out = rodar(str(camp), *args)
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn("termino='erro' com valida=true", out.stdout)
            j["valida"], j["motivo_invalida"] = False, f"{ar.PREFIXO_INFRA_VLM} (http_429)"
            mf.write_text(json.dumps(j), encoding="utf-8")
            out = rodar(str(camp), "--validar", "--protocolo", "c02")
            self.assertEqual(out.returncode, 0, out.stdout)
            self.assertIn("re-executar", out.stdout)

    # ---- VLM do protocolo (errata 5, #121) ----
    def test_vlm_diferente_do_protocolo_reprova_nos_bracos_com_agente(self):
        for cond in self.COM_AGENTE:
            for protocolo in (None, "c02"):
                with self.subTest(cond=cond, protocolo=protocolo):
                    prob, _ = self._val(self._m(cond, vlm_model="gpt-4o-mini"), protocolo)
                    self.assertTrue(any("vlm_model='gpt-4o-mini'" in p and ar.VLM_PRIMARIO_C02 in p for p in prob), prob)

    def test_vlm_ausente_reprova_com_a_flag_e_so_avisa_pelo_perfil(self):
        for cond in self.COM_AGENTE:
            with self.subTest(cond=cond):
                j = self._m(cond, vlm_model=None)
                self.assertTrue(any("vlm_model ausente" in p for p in self._val(j, "c02")[0]))
                prob, av = self._val(j)
                self.assertEqual(prob, [])
                self.assertTrue(any("AVISO FORTE" in a and "vlm_model ausente" in a for a in av), av)
                j["config"]["amostragem"] = {"vlm_model": ""}                 # vazio vale como ausente
                self.assertTrue(any("vlm_model ausente" in p for p in self._val(j, "c02")[0]))

    def test_vlm_na_varredura_fixa_unico_braco_sem_agente_e_ignorado(self):
        """`varredura_fixa` nao tem agente (0 chamadas, `modelos_usados=[]`): a CONFIGURACAO do VLM e ignorada, a TELEMETRIA e conferida (rodada 3,
        testes abaixo). O `yolo_only` TEM agente: chama o VLM no planejamento (#122, rodada 2)."""
        for cond in ("varredura_fixa",):
            for vlm in (None, "gpt-4o-mini", ar.VLM_PRIMARIO_C02):
                with self.subTest(cond=cond, vlm=vlm):
                    j = self._m(cond, vlm_model=vlm)
                    j["config"]["amostragem"] = {"vlm_model": vlm, "vlm_pool": [{"nome": "primary", "model": "gpt-4o-mini"}]}
                    j["config"]["vlm_model"] = "gpt-4o-mini"      # CONFIGURACAO do VLM nao e uso: a baseline so e reprovada pela telemetria `vlm`
                    self.assertEqual(self._val(j, "c02"), ([], []))

    def test_pool_registrado_exige_primario_e_fallback_do_protocolo(self):
        ok = [{"nome": "primary", "model": "gemini-2.5-flash", "chaves": 1}, {"nome": "fallback_0", "model": ar.FALLBACK_C02, "chaves": 1}]
        for cond in self.COM_AGENTE:
            with self.subTest(cond=cond):
                j = self._m(cond)
                j["config"]["amostragem"]["vlm_pool"] = ok
                self.assertEqual(self._val(j, "c02"), ([], []))
                j["config"]["amostragem"]["vlm_pool"] = [ok[0], {**ok[1], "model": "gpt-4o-mini"}]       # fallback trocado
                prob, _ = self._val(j, "c02")
                self.assertTrue(any("fallback_0" in p and "gpt-4o-mini" in p and ar.FALLBACK_C02 in p for p in prob), prob)
                j["config"]["amostragem"]["vlm_pool"] = [{**ok[0], "model": "gpt-4o-mini"}, ok[1]]       # primario trocado so no pool
                prob, _ = self._val(j, "c02")
                self.assertTrue(any("'primary'" in p and "gpt-4o-mini" in p for p in prob), prob)
                j["config"]["amostragem"]["vlm_pool"] = [ok[0]]                                           # sem fallback registrado: aceito
                self.assertEqual(self._val(j, "c02"), ([], []))

    # ------------------------------------------------ emenda 1 (#124): fallback GLM (Z.ai); gpt-5-mini so em run anterior a ela
    POOL_GPT = [{"nome": "primary", "model": "gemini-2.5-flash", "chaves": 1}, {"nome": "fallback_0", "model": "gpt-5-mini", "chaves": 1}]
    POOL_GLM = [{"nome": "primary", "model": "gemini-2.5-flash", "chaves": 1}, {"nome": "fallback_0", "model": "glm-4.6v", "chaves": 1}]

    def _com(self, inicio, pool, usados=None, cond="hibrido", trocado="auto"):
        """`trocado="auto"`: declara `backend_trocado=true` quando `usados` cita algum modelo alem do primario (#122: o par coerente)."""
        j = self._m(cond)
        if inicio is not None:
            j["inicio"] = inicio
        j["config"]["amostragem"]["vlm_pool"] = pool
        if usados is not None:
            if trocado == "auto":
                trocado = any(m != ar.VLM_PRIMARIO_C02 for m in usados)
            j["vlm"] = {"modelos_usados": usados, "backend_trocado": trocado}
        return j

    def test_constante_unica_do_fallback_e_a_vigencia_da_emenda_1(self):
        self.assertEqual(ar.FALLBACK_C02, "glm-4.6v")
        self.assertEqual(ar.FALLBACK_C02_ANTERIOR, "gpt-5-mini")
        self.assertIsNotNone(ar.datetime.fromisoformat(ar.EMENDA1_VIGENCIA).tzinfo, "a vigencia tem de trazer o fuso")
        self.assertTrue(ar._anterior_a_emenda1("2026-12-04T02:10:27-03:00"))                  # run_002_1 (seed 1) e as validas da c02
        self.assertFalse(ar._anterior_a_emenda1(ar.EMENDA1_VIGENCIA))                         # na hora exata a emenda ja vale (estritamente anterior)

    def test_gpt_5_mini_so_vale_em_run_iniciada_antes_da_emenda_1(self):
        for cond in ("hibrido", "vlm_only"):
            with self.subTest(cond=cond):
                antes = self._com("2026-12-04T02:10:27-03:00", self.POOL_GPT, ["gemini-2.5-flash", "gpt-5-mini"], cond)
                self.assertEqual(self._val(antes, "c02"), ([], []))
                for inicio in (ar.EMENDA1_VIGENCIA, "2026-12-05T00:00:00-03:00", "2026-12-04T23:59:59+00:00"):   # na vigencia, depois, mesmo instante em UTC+0 tardio
                    prob, _ = self._val(self._com(inicio, self.POOL_GPT, ["gemini-2.5-flash", "gpt-5-mini"], cond), "c02")
                    self.assertTrue(any("vlm_pool['fallback_0']" in p and "'glm-4.6v'" in p for p in prob), prob)
                    self.assertTrue(any("modelos_usados" in p and "gpt-5-mini" in p for p in prob), prob)
                for inicio in (None, "", "x", "2026-12-04T02:10:27"):                                         # ausente, ilegivel ou sem fuso: conservador
                    prob, _ = self._val(self._com(inicio, self.POOL_GPT, cond=cond), "c02")
                    self.assertTrue(any("gpt-5-mini" in p for p in prob), (inicio, prob))

    def test_glm_e_aceito_antes_e_depois_da_emenda_1_e_outro_glm_nao(self):
        for inicio in ("2026-12-04T02:10:27-03:00", ar.EMENDA1_VIGENCIA, "2026-12-06T10:00:00-03:00", None):
            with self.subTest(inicio=inicio):
                self.assertEqual(self._val(self._com(inicio, self.POOL_GLM, ["gemini-2.5-flash", "glm-4.6v"]), "c02"), ([], []))
        outro = [self.POOL_GLM[0], {**self.POOL_GLM[1], "model": "glm-4.5v"}]
        prob, _ = self._val(self._com("2026-12-06T10:00:00-03:00", outro, ["glm-4.5v"]), "c02")
        self.assertTrue(any("glm-4.5v" in p and "glm-4.6v" in p for p in prob), prob)
        self.assertTrue(any("modelos_usados" in p and "glm-4.5v" in p for p in prob), prob)

    def test_o_primario_continua_so_o_gemini_mesmo_com_a_emenda(self):
        j = self._com("2026-12-06T10:00:00-03:00", [{**self.POOL_GLM[0], "model": "glm-4.6v"}, self.POOL_GLM[1]])
        prob, _ = self._val(j, "c02")
        self.assertTrue(any("'primary'" in p and "glm-4.6v" in p for p in prob), prob)

    @unittest.skipUnless((REAIS / "run_002_1" / "manifest.json").exists(), "manifests da c02 ausentes neste checkout")
    def test_manifests_reais_ja_gravados_continuam_validos_com_a_emenda_1(self):
        """As runs reais (todas iniciadas antes da emenda; as validas citam `gpt-5-mini` no pool) seguem sem problema em `--protocolo c02`."""
        for m in sorted(self.REAIS.glob("run_*/manifest.json")):
            j = json.loads(m.read_text(encoding="utf-8"))
            if (j.get("config") or {}).get("perfil_cenario") != "c02" or not ar._anterior_a_emenda1(j.get("inicio")):
                continue
            with self.subTest(run=m.parent.name):
                prob, _ = ar.validar_protocolo_c02(j, "c02")
                self.assertEqual([p for p in prob if "vlm" in p], [], prob)

    # ------------------------------------------------ #122: modelo de fallback em `modelos_usados` exige `backend_trocado=true`
    ANTES_EMENDA1 = "2026-12-04T02:10:27-03:00"
    DEPOIS_EMENDA1 = "2026-12-06T10:00:00-03:00"

    def test_fallback_usado_sem_troca_de_backend_declarada_reprova_antes_e_depois_da_emenda_1(self):
        casos = ((self.ANTES_EMENDA1, self.POOL_GPT, "gpt-5-mini"), (self.ANTES_EMENDA1, self.POOL_GLM, "glm-4.6v"),
                 (self.DEPOIS_EMENDA1, self.POOL_GLM, "glm-4.6v"))
        for cond in self.COM_AGENTE:
            for inicio, pool, fallback in casos:
                for trocado in (False, None):
                    with self.subTest(cond=cond, inicio=inicio, fallback=fallback, trocado=trocado):
                        j = self._com(inicio, pool, ["gemini-2.5-flash", fallback], cond, trocado=trocado)
                        prob, _ = self._val(j, "c02")
                        self.assertEqual(len(prob), 1, prob)                                  # so a inconsistencia: o modelo em si e aceito pela vigencia
                        self.assertIn(f"modelo de fallback ['{fallback}']", prob[0])
                        self.assertIn(f"backend_trocado={trocado!r}", prob[0])
                        self.assertIn("sem troca de backend declarada", prob[0])
                        self.assertTrue(any("modelo de fallback" in p for p in self._val(j)[0]), "tambem so pelo perfil do manifest, sem --protocolo")
                # com a troca declarada o mesmo par e aceito (e a analise o separa como `[fallback]`)
                j = self._com(inicio, pool, ["gemini-2.5-flash", fallback], cond, trocado=True)
                self.assertEqual(self._val(j, "c02"), ([], []))

    def test_so_o_fallback_em_modelos_usados_sem_o_primario_tambem_e_inconsistente(self):
        j = self._com(self.DEPOIS_EMENDA1, self.POOL_GLM, ["glm-4.6v"], trocado=False)
        self.assertTrue(any("modelo de fallback ['glm-4.6v']" in p for p in self._val(j, "c02")[0]))

    def test_primario_so_em_modelos_usados_com_backend_nao_trocado_continua_valido(self):
        for trocado in (False, None):
            j = self._com(self.DEPOIS_EMENDA1, self.POOL_GLM, ["gemini-2.5-flash"], trocado=trocado)
            self.assertEqual(self._val(j, "c02"), ([], []))
        self.assertEqual(self._val(self._com(self.DEPOIS_EMENDA1, self.POOL_GLM, []), "c02"), ([], []))          # sem chamadas ao VLM: nada a conferir

    @unittest.skipUnless((REAIS / "run_002_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_copia_do_manifest_real_com_gpt_5_mini_e_backend_trocado_false_nao_entra_na_condicao_principal(self):
        """Sonda da revisão independente de código (rodada 4 da #116): o manifest hibrido real (iniciado ANTES da emenda 1, quando `gpt-5-mini` era o fallback declarado)
        com `gpt-5-mini` em `vlm.modelos_usados` e `backend_trocado=false` passava e entrava em `hibrido`; agora reprova. O mesmo manifest com a
        troca declarada continua aceito (separado como `[fallback]`), e a regra por vigencia da emenda 1 segue valendo."""
        original = json.loads((self.REAIS / "run_002_1" / "manifest.json").read_text(encoding="utf-8"))
        self.assertTrue(ar._anterior_a_emenda1(original["inicio"]))
        self.assertEqual(self._val(original, "c02"), ([], []))
        copia = json.loads(json.dumps(original))
        copia["config"]["amostragem"]["vlm_pool"] = self.POOL_GPT
        copia["vlm"]["modelos_usados"] = ["gemini-2.5-flash", "gpt-5-mini"]
        copia["vlm"]["backend_trocado"] = False
        prob, _ = self._val(copia, "c02")
        self.assertEqual(len(prob), 1, prob)
        self.assertIn("modelo de fallback ['gpt-5-mini']", prob[0])
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            shutil.copytree(self.REAIS / "run_002_1", camp / "run_002_1")
            mf = camp / "run_002_1" / "manifest.json"
            mf.write_text(json.dumps(copia), encoding="utf-8")
            out = rodar(str(camp), "--validar", "--protocolo", "c02")
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertIn("sem troca de backend declarada", out.stdout)
            copia["vlm"]["backend_trocado"] = True
            copia["vlm"]["backend_usado"] = "fallback_0"
            mf.write_text(json.dumps(copia), encoding="utf-8")
            out = rodar(str(camp), "--validar", "--protocolo", "c02")
            self.assertEqual(out.returncode, 0, out.stdout)
        # a regra por vigencia nao mudou: o mesmo gpt-5-mini DEPOIS da emenda 1 continua reprovado por si so
        depois = json.loads(json.dumps(copia))
        depois["inicio"] = ar.EMENDA1_VIGENCIA
        prob, _ = self._val(depois, "c02")
        self.assertTrue(any("modelos_usados" in p and "fora do protocolo" in p and "gpt-5-mini" in p for p in prob), prob)

    @unittest.skipUnless((REAIS / "run_004_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_copia_do_manifest_real_yolo_only_com_gpt_5_mini_passa_a_reprovar_sem_troca_declarada(self):
        """Achado 1 da rodada 2 (revisão independente de código): o `yolo_only` chama o VLM no planejamento (61 chamadas nas 12 validas da c02, todas de planejamento);
        a copia de `run_004_1` com `modelos_usados=["gpt-5-mini"]` e `backend_trocado` false/None PASSAVA porque o filtro so olhava hibrido/vlm_only.
        Com a troca declarada (true) o mesmo manifest e aceito (separado como `[fallback]`); `varredura_fixa` (`modelos_usados=[]`) segue aceita."""
        original = json.loads((self.REAIS / "run_004_1" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((original["condicao"], original["config"]["perception_mode"]), ("yolo_only", "yolo_only"))
        self.assertTrue(ar._anterior_a_emenda1(original["inicio"]))
        self.assertEqual(self._val(original, "c02"), ([], []))
        for trocado in (False, None, True):
            with self.subTest(backend_trocado=trocado), tempfile.TemporaryDirectory() as tmp:
                copia = json.loads(json.dumps(original))
                copia["config"]["amostragem"]["vlm_pool"] = self.POOL_GPT
                copia["vlm"]["modelos_usados"] = ["gpt-5-mini"]
                copia["vlm"]["backend_trocado"] = trocado
                if trocado is None:
                    del copia["vlm"]["backend_trocado"]
                if trocado:
                    copia["vlm"]["backend_usado"] = "fallback_0"
                prob, _ = self._val(copia, "c02")
                camp = Path(tmp) / "c"
                shutil.copytree(self.REAIS / "run_004_1", camp / "run_004_1")
                (camp / "run_004_1" / "manifest.json").write_text(json.dumps(copia), encoding="utf-8")
                out = rodar(str(camp), "--validar", "--protocolo", "c02")
                if trocado:
                    self.assertEqual(prob, [])
                    self.assertEqual(out.returncode, 0, out.stdout)
                else:
                    self.assertEqual(len(prob), 1, prob)
                    self.assertIn("modelo de fallback ['gpt-5-mini']", prob[0])
                    self.assertIn("sem troca de backend declarada", prob[0])
                    self.assertEqual(out.returncode, 1, out.stdout)
                    self.assertIn("sem troca de backend declarada", out.stdout)
        # depois da emenda 1 o gpt-5-mini e reprovado por si so no yolo_only (como no hibrido/vlm_only)
        depois = json.loads(json.dumps(original))
        depois["inicio"] = ar.EMENDA1_VIGENCIA
        depois["vlm"]["modelos_usados"] = ["gpt-5-mini"]
        depois["vlm"]["backend_trocado"] = True
        self.assertTrue(any("modelos_usados" in p and "fora do protocolo" in p for p in self._val(depois, "c02")[0]))

    @unittest.skipUnless((REAIS / "run_001_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_varredura_fixa_real_sem_agente_segue_aceita_com_modelos_usados_vazio(self):
        original = json.loads((self.REAIS / "run_001_1" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((original["condicao"], original["vlm"]["modelos_usados"]), ("varredura_fixa", []))
        self.assertEqual(self._val(original, "c02"), ([], []))
        copia = json.loads(json.dumps(original))                                     # mesmo `perception_mode` do yolo_only, mas sem agente
        copia["config"]["amostragem"] = {"vlm_model": "gpt-4o-mini", "vlm_pool": [{"nome": "primary", "model": "gpt-4o-mini"}]}
        self.assertEqual(self._val(copia, "c02"), ([], []))

    # ------------------------------------------------ #122 (rodada 3): o rotulo `varredura_fixa` nao pode ser escape da validacao do VLM
    USOS_VLM = {"chamadas": 3, "chamadas_planejamento": 3, "chamadas_visao": 1, "latencias_ms": [812.0], "latencias_planejamento_ms": [812.0],
                "latencias_visao_ms": [640.0], "erros": {"http_429": 1}, "backend_trocado": True, "backend_usado": "fallback_0",
                "modelos_usados": ["gpt-5-mini"], "trocas_chave": 1, "trocas_backend": 1, "chaves_usadas": [0], "erros_por_chave": {"primary:0": {"http_429": 1}},
                "eventos_pool": [{"tipo": "backend_trocado"}]}

    def test_cada_sinal_de_uso_do_vlm_reprova_a_varredura_fixa_e_a_baseline_zerada_passa(self):
        self.assertEqual(self._val(self._m("varredura_fixa"), "c02"), ([], []))
        self.assertEqual(set(self.USOS_VLM), set(ar.CAMPOS_USO_VLM) - set())          # o teste cobre TODOS os campos que o validador confere
        for campo, valor in self.USOS_VLM.items():
            for protocolo in ("c02", None):                  # estrito e so pelo perfil do manifest (smoke): o uso reprova nos dois
                with self.subTest(campo=campo, protocolo=protocolo):
                    j = self._m("varredura_fixa")
                    j["vlm"][campo] = valor
                    prob, _ = self._val(j, protocolo)
                    self.assertEqual(len(prob), 1, prob)
                    self.assertIn("varredura_fixa com uso do VLM", prob[0])
                    self.assertIn(f"vlm.{campo}=", prob[0])

    def test_varredura_fixa_sem_bloco_vlm_ou_com_telemetria_ausente_nao_e_verificavel(self):
        sem = self._m("varredura_fixa")
        del sem["vlm"]
        com_ta = self._m("varredura_fixa")
        com_ta["vlm"]["telemetria_ausente"] = True
        for nome, j in (("sem_bloco", sem), ("telemetria_ausente", com_ta)):
            with self.subTest(nome=nome):
                prob, av = self._val(j, "c02")                                   # estrito: reprova
                self.assertTrue(any("varredura_fixa" in p and "verific" in p for p in prob), prob)
                prob, av = self._val(j, None)                                    # so pelo perfil: aviso forte
                self.assertEqual(prob, [])
                self.assertTrue(any("AVISO FORTE" in a and "varredura_fixa" in a for a in av), av)

    # ------------------------------------------------ #122 (rodada 4): contador ausente ou nulo tambem nao atesta ausencia de uso
    def _verificar_nao_verificavel(self, j, nome, contadores):
        prob, av = self._val(j, "c02")                                           # estrito: reprova
        self.assertTrue(any("varredura_fixa" in p and "nao verificavel" in p and all(f"vlm.{c}" in p for c in contadores) for p in prob), (nome, prob))
        self.assertFalse(any("com uso do VLM" in p for p in prob), (nome, prob))         # rodada 5: contador malformado nao e prova de uso
        prob, av = self._val(j, None)                                            # so pelo perfil: aviso forte, sem reprovar
        self.assertEqual(prob, [], nome)
        self.assertTrue(any("AVISO FORTE" in a and "varredura_fixa" in a and "nao verificavel" in a for a in av), (nome, av))
        self.assertFalse(any("com uso do VLM" in x for x in av), (nome, av))

    def test_varredura_fixa_com_vlm_vazio_ou_contador_nulo_ou_ausente_nao_e_verificavel(self):
        contadores = ar.CONTADORES_ATESTAM_AUSENCIA_VLM
        self.assertEqual(contadores, ("chamadas", "chamadas_planejamento", "chamadas_visao"))
        vazio = self._m("varredura_fixa")
        vazio["vlm"] = {}
        self._verificar_nao_verificavel(vazio, "vlm={}", contadores)
        nulo = self._m("varredura_fixa")
        nulo["vlm"] = {"chamadas": None}
        self._verificar_nao_verificavel(nulo, "vlm={chamadas: null}", contadores)
        for c in contadores:                                                     # cada contador faltando (ou nulo, ou nao numerico) isoladamente
            for forma in ("ausente", "nulo", "bool"):
                with self.subTest(contador=c, forma=forma):
                    j = self._m("varredura_fixa")
                    if forma == "ausente":
                        del j["vlm"][c]
                    else:
                        j["vlm"][c] = {"nulo": None, "bool": False}[forma]
                    self._verificar_nao_verificavel(j, f"{c}:{forma}", (c,))

    def test_uso_do_vlm_reprova_mesmo_com_contador_ausente_ou_nulo(self):
        for nome, vlm in (("vazio_com_modelo", {"modelos_usados": ["gpt-5-mini"]}), ("contador_nulo_com_latencia", {"chamadas": None, "latencias_ms": [812.0]}),
                          ("so_planejamento", {"chamadas_planejamento": 2})):
            for protocolo in ("c02", None):
                with self.subTest(caso=nome, protocolo=protocolo):
                    j = self._m("varredura_fixa")
                    j["vlm"] = vlm
                    prob, av = self._val(j, protocolo)
                    self.assertTrue(any("varredura_fixa com uso do VLM" in p for p in prob), prob)     # reprova nos dois modos
                    self.assertTrue(any("nao verificavel" in x for x in (prob if protocolo else av)), (prob, av))

    # ------------------------------------------------ #122 (rodada 5): contador MALFORMADO e "nao verificavel", nunca prova de uso
    MALFORMADOS = {"texto_zero": "0", "lista": [0], "true": True, "false": False, "float": 0.0, "texto": "muitas", "dict": {"n": 0}, "negativo": -1,
                   "texto_vazio": "", "float_positivo": 2.0, "lista_vazia": []}

    def test_contador_malformado_nao_afirma_uso_do_vlm_em_nenhum_dos_tres_contadores(self):
        """Rodada 5: `"0"`, `[0]`, `true`, `false`, `0.0`, texto e objeto entravam em `usos` (ou passavam) e a CLI afirmava uso do VLM. Agora a mensagem
        e de contador nao verificavel (reprova no estrito, aviso forte pelo perfil) e nenhuma afirma uso."""
        for c in ar.CONTADORES_ATESTAM_AUSENCIA_VLM:
            for nome, valor in self.MALFORMADOS.items():
                with self.subTest(contador=c, malformado=nome):
                    j = self._m("varredura_fixa")
                    j["vlm"][c] = valor
                    self._verificar_nao_verificavel(j, f"{c}:{nome}", (c,))
                    prob, av = self._val(j, "c02")
                    self.assertEqual(len(prob), 1, prob)                         # so a de contador; nada de `vlm.<c>=<valor>` como uso
                    self.assertNotIn(f"vlm.{c}={valor!r}", " ".join(prob + av))

    def test_contador_malformado_com_evidencia_independente_de_uso_reprova_por_uso_e_por_nao_verificavel(self):
        """Evidencia independente (modelo usado, contador POSITIVO valido ou outro campo com conteudo) reprova por uso em qualquer modo; o contador
        malformado segue "nao verificavel" e nao entra na lista de usos."""
        evidencias = {"modelos_usados": ["gpt-5-mini"], "latencias_ms": [812.0], "erros": {"http_429": 1}, "backend_trocado": True,
                      "eventos_pool": [{"tipo": "backend_trocado"}], "outro_contador_positivo": 3}
        for c in ar.CONTADORES_ATESTAM_AUSENCIA_VLM:
            outro = next(x for x in ar.CONTADORES_ATESTAM_AUSENCIA_VLM if x != c)
            for evid, valor in evidencias.items():
                for nome, malformado in (("texto_zero", "0"), ("lista", [0]), ("true", True), ("float", 0.0), ("dict", {"n": 0})):
                    for protocolo in ("c02", None):
                        with self.subTest(contador=c, evidencia=evid, malformado=nome, protocolo=protocolo):
                            j = self._m("varredura_fixa")
                            j["vlm"][c] = malformado
                            campo = outro if evid == "outro_contador_positivo" else evid
                            j["vlm"][campo] = valor
                            prob, av = self._val(j, protocolo)
                            usos = [p for p in prob if "varredura_fixa com uso do VLM" in p]
                            self.assertEqual(len(usos), 1, prob)                 # reprova POR USO nos dois modos
                            self.assertIn(f"vlm.{campo}=", usos[0])
                            self.assertNotIn(f"vlm.{c}=", usos[0])               # o malformado nao e citado como uso
                            self.assertTrue(any("nao verificavel" in x and f"vlm.{c}" in x for x in (prob if protocolo else av)), (prob, av))

    def test_contador_positivo_valido_segue_sendo_prova_de_uso_e_zero_valido_nao(self):
        for c in ar.CONTADORES_ATESTAM_AUSENCIA_VLM:
            j = self._m("varredura_fixa")
            j["vlm"][c] = 1
            for protocolo in ("c02", None):
                prob, av = self._val(j, protocolo)
                self.assertEqual(len(prob), 1, prob)
                self.assertIn(f"vlm.{c}=1", prob[0])
                self.assertEqual(av, [])
            j["vlm"][c] = 0
            self.assertEqual(self._val(j, "c02"), ([], []))
        self.assertEqual([ar._contador_valido(v) for v in (0, 1, 10**30, -1, True, False, 0.0, 1.0, "0", [0], {}, None)],
                         [True, True, True, False, False, False, False, False, False, False, False, False])

    def test_esquema_e_regra_c02_concordam_sobre_chamadas_inteiro(self):
        """`validar_aditivos` ja exige inteiro (ou null) em `vlm.chamadas`; a regra da c02 nao a contradiz: o mesmo valor malformado recebe o
        problema de TIPO do esquema e a mensagem de nao verificavel da c02, nunca uma afirmacao de uso."""
        for nome, valor in self.MALFORMADOS.items():
            with self.subTest(malformado=nome):
                j = self._m("varredura_fixa")
                j["vlm"]["chamadas"] = valor
                prob_esquema, _ = ar.validar_aditivos(j)
                # o esquema so exige TIPO inteiro: o negativo (-1) e inteiro e passa por ele; a c02 e mais estrita (contador >= 0) e nao o contradiz
                self.assertEqual(any("vlm.chamadas: esperado inteiro ou null" in p for p in prob_esquema), nome != "negativo", prob_esquema)
                prob, _ = self._val(j, "c02")
                self.assertTrue(any("nao verificavel" in p for p in prob), prob)
                self.assertTrue(all("com uso do VLM" not in p for p in prob), prob)
        for valor in (0, 3):                                                       # inteiro valido: o esquema aceita e a regra nao acusa nao verificavel
            j = self._m("varredura_fixa")
            j["vlm"]["chamadas"] = valor
            self.assertFalse(any("vlm.chamadas:" in p for p in ar.validar_aditivos(j)[0]))
            self.assertFalse(any("nao verificavel" in p for p in self._val(j, "c02")[0]))
        j = self._m("varredura_fixa")                                              # null: o esquema aceita, a c02 nao atesta nada
        j["vlm"]["chamadas"] = None
        self.assertFalse(any("vlm.chamadas:" in p for p in ar.validar_aditivos(j)[0]))
        self.assertTrue(any("nao verificavel" in p for p in self._val(j, "c02")[0]))

    @unittest.skipUnless((REAIS / "run_001_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_baseline_real_com_contador_malformado_nao_afirma_uso_na_cli(self):
        """O furo da revisão independente de código (rodada 5): alterar so `chamadas_planejamento` numa copia de `run_001_1` para `"0"`, `[0]`, `true` ou `0.0` dava rc=1 e
        afirmava uso do VLM pelo perfil. Agora: estrito reprova como nao verificavel; pelo perfil so `AVISO FORTE`; nenhum afirma uso."""
        original = json.loads((self.REAIS / "run_001_1" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((original["condicao"], [original["vlm"][c] for c in ar.CONTADORES_ATESTAM_AUSENCIA_VLM]), ("varredura_fixa", [0, 0, 0]))
        for c in ("chamadas_planejamento", "chamadas_visao"):          # `chamadas` malformado ja e problema de TIPO do esquema (teste acima)
            for nome, valor in (("texto_zero", "0"), ("lista", [0]), ("true", True), ("false", False), ("float", 0.0)):
                copia = json.loads(json.dumps(original))
                copia["vlm"][c] = valor
                with tempfile.TemporaryDirectory() as tmp:
                    camp = Path(tmp) / "c"
                    shutil.copytree(self.REAIS / "run_001_1", camp / "run_001_1")
                    (camp / "run_001_1" / "manifest.json").write_text(json.dumps(copia), encoding="utf-8")
                    estrito = rodar(str(camp), "--validar", "--protocolo", "c02")
                    perfil = rodar(str(camp), "--validar")
                with self.subTest(contador=c, malformado=nome):
                    self.assertEqual(estrito.returncode, 1, estrito.stdout)
                    self.assertIn("nao verificavel", estrito.stdout)
                    self.assertEqual(perfil.returncode, 0, perfil.stdout)
                    self.assertIn("AVISO FORTE", perfil.stdout)
                    self.assertIn("nao verificavel", perfil.stdout)
                    self.assertIn(f"vlm.{c}", perfil.stdout)
                    for saida in (estrito.stdout, perfil.stdout):
                        self.assertNotIn("com uso do VLM", saida)

    @unittest.skipUnless((REAIS / "run_001_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_baseline_real_sem_o_contador_chamadas_reprova_no_estrito_e_avisa_pelo_perfil_na_cli(self):
        """O furo da revisão independente de código (rodada 4): retirar so `vlm.chamadas` de uma baseline real dava rc=0 no estrito e nenhum aviso pelo perfil."""
        original = json.loads((self.REAIS / "run_001_1" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual((original["condicao"], original["vlm"]["chamadas"]), ("varredura_fixa", 0))
        for forma in ("ausente", "nulo"):
            copia = json.loads(json.dumps(original))
            if forma == "ausente":
                del copia["vlm"]["chamadas"]
            else:
                copia["vlm"]["chamadas"] = None
            with tempfile.TemporaryDirectory() as tmp:
                camp = Path(tmp) / "c"
                shutil.copytree(self.REAIS / "run_001_1", camp / "run_001_1")
                (camp / "run_001_1" / "manifest.json").write_text(json.dumps(copia), encoding="utf-8")
                estrito = rodar(str(camp), "--validar", "--protocolo", "c02")
                perfil = rodar(str(camp), "--validar")
            self.assertEqual(estrito.returncode, 1, (forma, estrito.stdout))
            self.assertIn("vlm.chamadas", estrito.stdout)
            self.assertIn("AVISO FORTE", perfil.stdout)
            self.assertIn("vlm.chamadas", perfil.stdout)

    @unittest.skipUnless((REAIS / "run_001_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_todas_as_baselines_reais_da_c02_seguem_aceitas_com_os_tres_contadores_em_zero(self):
        # #137: a contagem e DERIVADA do dado. O dado vivo cresce (as 12 pre-Emenda 2 e, depois, as `varredura_fixa` pos-Emenda 2); o invariante e que
        # TODAS as baselines reais, de qualquer braco, seguem aceitas com os tres contadores do VLM em zero, e que as 12 declaradas estao entre elas.
        baselines = [d for d in sorted(self.REAIS.glob("run_*")) if (d / "manifest.json").exists()
                     and json.loads((d / "manifest.json").read_text(encoding="utf-8")).get("condicao") == "varredura_fixa"]
        if len(baselines) < len(ar.VARREDURA_PRE_EMENDA_C02):
            self.skipTest(f"so {len(baselines)} baselines reais neste checkout")
        self.assertTrue(set(ar.VARREDURA_PRE_EMENDA_C02) <= {d.name for d in baselines})
        for d in baselines:
            with self.subTest(run=d.name):
                j = json.loads((d / "manifest.json").read_text(encoding="utf-8"))
                self.assertEqual([j["vlm"].get(c) for c in ar.CONTADORES_ATESTAM_AUSENCIA_VLM], [0, 0, 0])
                self.assertEqual(self._val(j, "c02"), ([], []))
                self.assertEqual(self._val(j, None), ([], []))

    @unittest.skipUnless((REAIS / "run_004_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_copia_do_manifest_real_com_agente_rotulada_varredura_fixa_reprova_na_cli(self):
        """O furo da revisão independente de código (rodada 3): `run_004_1` (yolo_only, com chamadas ao VLM e gpt-5-mini sem troca declarada) dava rc=1 com o rotulo
        `yolo_only` e rc=0 com o rotulo `varredura_fixa`, porque os dois tem o mesmo `perception_mode`."""
        original = json.loads((self.REAIS / "run_004_1" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(original["condicao"], "yolo_only")
        self.assertGreater(original["vlm"]["chamadas"], 0)
        self.assertEqual(self._val(original, "c02"), ([], []))
        saidas = {}
        for rotulo in ("yolo_only", "varredura_fixa"):
            copia = json.loads(json.dumps(original))
            copia["condicao"] = rotulo
            copia["config"]["amostragem"]["vlm_pool"] = self.POOL_GPT
            copia["vlm"]["modelos_usados"] = ["gpt-5-mini"]                      # sem `backend_trocado`: reprova no yolo_only
            copia["vlm"]["backend_trocado"] = False
            with tempfile.TemporaryDirectory() as tmp:
                camp = Path(tmp) / "c"
                shutil.copytree(self.REAIS / "run_004_1", camp / "run_004_1")
                (camp / "run_004_1" / "manifest.json").write_text(json.dumps(copia), encoding="utf-8")
                out = rodar(str(camp), "--validar", "--protocolo", "c02")
            saidas[rotulo] = out
            self.assertEqual(out.returncode, 1, (rotulo, out.stdout))
        self.assertIn("sem troca de backend declarada", saidas["yolo_only"].stdout)
        self.assertIn("varredura_fixa com uso do VLM", saidas["varredura_fixa"].stdout)
        # so as chamadas (sem modelo nem troca): o rotulo yolo_only passa e o varredura_fixa reprova
        copia = json.loads(json.dumps(original))
        copia["condicao"] = "varredura_fixa"
        self.assertTrue(any("varredura_fixa com uso do VLM" in p and "vlm.chamadas=" in p for p in self._val(copia, "c02")[0]))

    @unittest.skipUnless((REAIS / "run_001_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_as_varredura_fixa_reais_da_c02_seguem_aceitas_com_zero_chamadas(self):
        reais = [(d.name, json.loads((d / "manifest.json").read_text(encoding="utf-8"))) for d in sorted(self.REAIS.glob("run_*"))
                 if (d / "manifest.json").exists()]
        baseline = [(n, j) for n, j in reais if j.get("condicao") == "varredura_fixa"]
        self.assertGreaterEqual(len(baseline), 1)
        for nome, j in baseline:
            with self.subTest(run=nome):
                self.assertEqual((j["vlm"]["chamadas"], j["vlm"]["modelos_usados"]), (0, []))
                self.assertEqual(self._val(j, "c02"), ([], []))

    # ------------------------------------------------ #122: metadados do corpo da requisicao por backend (errata 7)
    @staticmethod
    def _pool_corpo(**mudancas):
        return [{"nome": "primary", "model": "gemini-2.5-flash", "chaves": 1, "model_corpo": "gemini-2.5-flash",
                 "extra_body_chaves": [], "corpo_sha256": "a" * 64, **mudancas},
                {"nome": "fallback_0", "model": "glm-4.6v", "chaves": 1, "model_corpo": "glm-4.6v", "extra_body_chaves": [], "corpo_sha256": "b" * 64}]

    def test_metadados_do_corpo_coerentes_com_o_modelo_registrado_sao_aceitos_e_a_falta_dos_campos_tambem(self):
        for cond in self.COM_AGENTE:
            j = self._m(cond)
            for onde in ("amostragem", None):
                with self.subTest(cond=cond, onde=onde):
                    (j["config"]["amostragem"] if onde else j["config"])["vlm_pool"] = self._pool_corpo()
                    self.assertEqual(self._val(j, "c02"), ([], []))
            j["config"]["vlm_pool"] = self.POOL_GLM                                          # run anterior a errata 7: sem `model_corpo`
            j["config"]["amostragem"]["vlm_pool"] = self.POOL_GLM
            self.assertEqual(self._val(j, "c02"), ([], []))

    def test_model_corpo_diferente_do_model_registrado_reprova_nos_dois_pools(self):
        """O furo da #122: o `extra_body` trocou o `model` do corpo e o manifest continuava dizendo gemini-2.5-flash."""
        for cond in self.COM_AGENTE:
            for onde in ("config.amostragem.vlm_pool", "config.vlm_pool"):
                with self.subTest(cond=cond, onde=onde):
                    j = self._m(cond)
                    (j["config"]["amostragem"] if onde == "config.amostragem.vlm_pool" else j["config"])["vlm_pool"] = self._pool_corpo(model_corpo="gpt-4o")
                    prob, _ = self._val(j, "c02")
                    self.assertTrue(any(onde in p and "'primary'" in p and "model_corpo='gpt-4o'" in p for p in prob), prob)

    def test_extra_body_nao_vazio_reprova_porque_o_protocolo_fixa_lvlm_extra_body_vazio(self):
        j = self._m("hibrido")
        j["config"]["vlm_pool"] = self._pool_corpo(extra_body_chaves=["chat_template_kwargs"])
        prob, _ = self._val(j, "c02")
        self.assertTrue(any("extra_body_chaves=['chat_template_kwargs']" in p and "LVLM_EXTRA_BODY vazio" in p for p in prob), prob)

    def test_corpo_do_pool_nao_e_conferido_na_varredura_fixa_unico_braco_sem_agente(self):
        for cond in ("varredura_fixa",):
            j = self._m(cond)
            j["config"]["vlm_pool"] = self._pool_corpo(model_corpo="gpt-4o", extra_body_chaves=["x"])
            self.assertEqual(self._val(j, "c02"), ([], []))

    def test_gravador_e_modelos_usados_tambem_nao_podem_citar_outro_modelo(self):
        j = self._m("hibrido")
        j["config"]["vlm_model"] = "gpt-4o-mini"                                                          # a copia que a revisão independente de código usou: so o gravador trocado
        self.assertTrue(any("config.vlm_model='gpt-4o-mini'" in p for p in self._val(j, "c02")[0]))
        j = self._m("hibrido")
        j["vlm"] = {"modelos_usados": ["gemini-2.5-flash", ar.FALLBACK_C02], "backend_trocado": True}     # troca de backend registrada: o fallback do protocolo
        self.assertEqual(self._val(j, "c02"), ([], []))
        j["vlm"] = {"modelos_usados": ["gpt-4o-mini"]}
        self.assertTrue(any("modelos_usados" in p and "gpt-4o-mini" in p for p in self._val(j, "c02")[0]))

    @unittest.skipUnless((REAIS / "run_002_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_copia_do_manifest_hibrido_real_com_gpt_4o_mini_reprova(self):
        """A sonda da revisão independente de código (rodada 3 da #116): o manifest hibrido real com o primario trocado em `config.vlm_model`, `amostragem.vlm_model`,
        no pool e em `vlm.modelos_usados` passava na validacao aditiva e na estrita; agora reprova na estrita e pelo perfil."""
        original = json.loads((self.REAIS / "run_002_1" / "manifest.json").read_text(encoding="utf-8"))
        self.assertEqual(self._val(original, "c02"), ([], []))
        copia = json.loads(json.dumps(original))
        copia["config"]["vlm_model"] = "gpt-4o-mini"
        copia["config"]["amostragem"]["vlm_model"] = "gpt-4o-mini"
        copia["config"]["amostragem"]["vlm_pool"][0]["model"] = "gpt-4o-mini"
        copia["vlm"]["modelos_usados"] = ["gpt-4o-mini"]
        for protocolo in (None, "c02"):
            prob, _ = self._val(copia, protocolo)
            self.assertEqual(len([p for p in prob if "gpt-4o-mini" in p]), 5, prob)   # 4 do #121/#118 + 1 do #122 (modelo de fallback sem backend_trocado)
        with tempfile.TemporaryDirectory() as tmp:
            camp = Path(tmp) / "c"
            shutil.copytree(self.REAIS / "run_002_1", camp / "run_002_1")
            (camp / "run_002_1" / "manifest.json").write_text(json.dumps(copia), encoding="utf-8")
            out = rodar(str(camp), "--validar", "--protocolo", "c02")
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertIn("vlm_model='gpt-4o-mini'", out.stdout)

    @unittest.skipUnless((REAIS / "run_001_1" / "manifest.json").exists(), "manifests da seed 1 da c02 ausentes neste checkout")
    def test_manifests_reais_da_c02_validam_com_e_sem_a_flag(self):
        """Os 4 da seed 1 (lote de fumaca) ou, com as seeds 2-12 gravadas, todos: as runs invalidas por infra (#123) nao sao problema."""
        n = len(list(self.REAIS.glob("run_*/manifest.json")))
        for args in (("--validar",), ("--validar", "--protocolo", "c02")):
            out = rodar(str(self.REAIS), *args)
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertIn(f"{n} execucoes validas, 0 problemas", out.stdout)
            self.assertNotIn("AVISO FORTE", out.stdout)
            self.assertIn("validacao: OK", out.stdout)


# ---------- plano pre-registrado da c02 (#119) ----------
RAIZ_PAI = AQUI.parents[2]
# #137: DUAS fontes, com papeis diferentes. `RUNS_C02` e a FIXTURE VERSIONADA (74 manifests, o estado pre-Emenda 2 congelado do commit f90fc77 do tracking):
# e dela que os testes derivam clones, copias e cenarios com contagem fixa (74 runs, 12 baselines, H3 com 12 pares, p_holm 0,000967). `RUNS_C02_VIVO` e o
# diretorio real, que cresce a cada coleta; so os testes que afirmam algo SOBRE o dado vivo o leem, e sempre por derivacao (nunca `74`/`12` literais).
FIXTURES = AQUI / "fixtures"
RUNS_C02 = FIXTURES / "c02_pre_emenda2" / "c02_deslizamento"
RUNS_C02_VIVO = RAIZ_PAI / "npl-drone-tracking" / "runs" / "c02_deslizamento"
RUNS_C01 = RAIZ_PAI / "npl-drone-tracking" / "runs" / "c01_deslizamento"
RESULTADOS_C01 = RAIZ_PAI / "npl-drone-artigo" / "results" / "c01_deslizamento"
MODO = {"hibrido": "hybrid", "vlm_only": "vlm_only", "yolo_only": "yolo_only", "varredura_fixa": "yolo_only"}


def _mission_id(nome: str) -> str:
    """`mission_id` sintetico, unico por nome de diretorio (12 hex como os reais); a rodada 3 da #130 exige `run` = diretorio e `mission_id` textual e unico."""
    return hashlib.sha256(nome.encode("utf-8")).hexdigest()[:12]


def run_c02(cond: str, seed: int, sucesso: bool = True, verdadeira=None, elegivel=None, fp: int = 0, visao: int = 0,
            abst: int = 0, valida: bool = True, perfil: str = "c02") -> dict:
    """Manifest minimo (valido para o `carregar`) de uma run da c02."""
    r = {"campanha": "c02_sintetica", "run": f"run_{seed:03d}_{cond}", "mission_id": _mission_id(f"run_{seed:03d}_{cond}"), "seed": seed, "valida": valida, "inicio": "2026-12-05T00:00:00",
            "commit_tracking": "abc1234", "tarefa": "t", "condicao": cond, "motivo_invalida": None if valida else "infra",
            "resultado": {"sucesso": sucesso, "passos": 5, "t_primeira_verdadeira_s": verdadeira,
                          "t_primeira_deteccao_s": elegivel if elegivel is not None else verdadeira, "t_missao_s": 30.0},
            "config": {"perfil_cenario": perfil, "relogio": "sim", "orcamento_s": 600.0, "perception_mode": MODO[cond],
                       # #118: o validador --protocolo c02 exige detector nas condicoes com YOLO e confirmacao do VLM no hibrido
                       **({"detector": detector(), "yolo_confirm_vlm": True} if MODO[cond] != "vlm_only" else {}),
                       # #121/#122: os 3 bracos com agente VLM (hibrido, yolo_only, vlm_only) registram o modelo efetivo (o validador reprova se diferir do protocolo)
                       **({"amostragem": {"vlm_model": ar.VLM_PRIMARIO_C02}} if cond in ("hibrido", "yolo_only", "vlm_only") else {})},
            "deteccao": {"falsos_positivos": fp, "abstencoes": abst}, # a baseline sem agente traz os TRES contadores em 0 (#122, rodada 4: contador ausente nao atesta ausencia de uso)
            "vlm": (json.loads(json.dumps(VLM_BASELINE)) if cond == "varredura_fixa" else {"chamadas": visao, "chamadas_visao": visao, "latencias_ms": []}),
            "_dir": f"run_{seed:03d}_{cond}", "_relogio": "sim"}
    if cond == "varredura_fixa":    # braco pre-emenda: a identidade da run historica da seed (a pasta tambem, para o `carregar` a reconhecer)
        identidade_pre_emenda(r, seed)
        if seed in RUN_PRE_EMENDA_DA_SEED:
            r["_dir"] = r["run"]
    return r


def bloco_c02(seeds=range(1, 13), conds=("hibrido", "vlm_only", "yolo_only", "varredura_fixa"), **por_cond) -> list[dict]:
    """Runs sinteticas: `por_cond[cond]` e uma funcao seed -> kwargs de `run_c02` (padrao: sucesso, TTD 20 s, sem FP/visao/abstencao)."""
    runs = []
    for c in conds:
        f = por_cond.get(c, lambda s_: {})
        for s_ in seeds:
            runs.append(run_c02(c, s_, **{"verdadeira": 20.0, **f(s_)}))
    return runs


def contraste(plano: dict, id_: str) -> dict:
    return next(c for c in plano["contrastes"] if c["id"] == id_)


class TestesDeHipoteseC02(unittest.TestCase):
    def test_mcnemar_exato(self):
        self.assertAlmostEqual(ar.mcnemar_exato(6, 0, "maior"), 1 / 64)
        self.assertAlmostEqual(ar.mcnemar_exato(6, 0, "bilateral"), 2 / 64)
        self.assertAlmostEqual(ar.mcnemar_exato(6, 0, "menor"), 1.0)
        self.assertAlmostEqual(ar.mcnemar_exato(3, 1, "bilateral"), 0.625)   # P(X<=1 | m=4) = 5/16, dobro
        self.assertEqual(ar.mcnemar_exato(0, 0, "maior"), 1.0)                # sem discordantes: nenhuma evidencia

    def test_wilcoxon_unilateral_exato(self):
        pos = [1, 2, 3, 4, 5, 6]
        self.assertAlmostEqual(ar.wilcoxon_unilateral_p(pos, "maior"), 1 / 64)
        self.assertAlmostEqual(ar.wilcoxon_unilateral_p([-x for x in pos], "menor"), 1 / 64)
        self.assertAlmostEqual(ar.wilcoxon_unilateral_p(pos, "menor"), 1.0)
        self.assertAlmostEqual(ar.wilcoxon_unilateral_p(pos, "bilateral"), ar.wilcoxon_pareado(pos)[1])
        self.assertEqual(ar.wilcoxon_unilateral_p([0, 0, 0], "menor"), 1.0)   # tudo zero: p = 1
        with self.assertRaises(ValueError):
            ar.wilcoxon_unilateral_p(pos, "x")

    def test_wilcoxon_unilateral_normal_acima_de_25(self):
        d = [float(i) for i in range(1, 31)]
        pm, pn = ar.wilcoxon_unilateral_p(d, "maior"), ar.wilcoxon_unilateral_p(d, "menor")
        self.assertLess(pm, 1e-4)
        self.assertGreater(pn, 0.999)

    def test_nao_inferioridade_margem_de_10pp(self):
        # tudo concordante com 12 pares NAO rejeita (nao e 'equivalente'): p >= P(0 discordantes) na fronteira (0,9^12)
        p00 = ar.nao_inferioridade_pareada_exata(0, 0, 12)
        self.assertGreaterEqual(p00, 0.9 ** 12 - 1e-9)
        self.assertGreater(p00, 0.2)
        # monotonia: mais acertos do hibrido, menor p; mais derrotas, maior p
        ps = [ar.nao_inferioridade_pareada_exata(a, 0, 12) for a in range(0, 8)]
        self.assertEqual(ps, sorted(ps, reverse=True))
        self.assertLess(ar.nao_inferioridade_pareada_exata(2, 0, 12), 0.05)
        self.assertLess(ar.nao_inferioridade_pareada_exata(1, 0, 12), ar.nao_inferioridade_pareada_exata(0, 1, 12) + 1)
        self.assertGreater(ar.nao_inferioridade_pareada_exata(0, 1, 12), p00)
        # a margem importa: com margem maior a mesma saida rejeita mais facilmente
        self.assertLess(ar.nao_inferioridade_pareada_exata(0, 0, 12, 0.30), p00)
        with self.assertRaises(ValueError):
            ar.nao_inferioridade_pareada_exata(0, 0, 12, 0.0)
        with self.assertRaises(ValueError):
            ar.nao_inferioridade_pareada_exata(7, 6, 12)

    def test_resolucao_com_12_pares(self):
        res = ar.resolucao_nao_inferioridade(12)
        self.assertEqual(res[0], 2)               # sem derrotas, 2 vitorias do hibrido bastam
        self.assertNotIn(0, [b for b, a in res.items() if a == 0])   # nunca rejeita sem nenhuma vitoria
        self.assertGreater(res[1], res[0])        # cada derrota exige mais vitorias
        self.assertIn("INCONCLUSIVO", ar.resolucao_txt_c02(12))

    def test_resolucao_da_h1a_com_holm_k4(self):
        # tabela n01 x menor n10 que rejeita, por multiplicador m de Holm (limiar alfa/m); m = 1: H1a e a ultima, m = 4: garantido
        tab = ar.resolucao_h1a_holm_c02(12)
        self.assertEqual(sorted(tab), [1, 2, 3, 4])
        self.assertEqual(tab[1], {0: 2, 1: 4, 2: 6, 3: 8})
        self.assertEqual(tab[4], {0: 4, 1: 6, 2: 9})
        for m in (1, 2, 3):                       # limiar mais frouxo nunca exige mais vitorias
            for b, a in tab[m + 1].items():
                self.assertGreaterEqual(a, tab[m][b])
        # com a familia antiga de 11 contrastes o piso garantido era n10 >= 6 (n01 = 0): a errata 4 o reduz para 4 (2 no melhor caso)
        self.assertEqual(ar.resolucao_nao_inferioridade(12, alfa=ar.ALFA_C02 / 11)[0], 6)
        self.assertLess(tab[4][0], 6)
        txt = ar.resolucao_txt_c02(12)
        self.assertIn("Holm k=4", txt)
        self.assertIn("n10>=2", txt)
        self.assertIn("INCONCLUSIVO", txt)

    def test_holm_com_k_contrastes_fixo(self):
        # so H2 tem diferenca (FP do hibrido 0 contra 1..2 do yolo_only em 12 seeds): p = 1/4096; as demais diferencas sao 0 (p = 1)
        runs = bloco_c02(yolo_only=lambda s_: {"fp": 1 + s_ % 2})
        plano = ar.plano_c02(runs)
        self.assertEqual(plano["k"], 4)
        h2 = contraste(plano, "H2")
        self.assertAlmostEqual(h2["p_bruto"], 1 / 4096)
        self.assertAlmostEqual(h2["p_holm"], 4 / 4096)
        # as outras confirmatorias nao tem evidencia: H1a tem p bruto ~0,28 (tudo concordante), H1b e H3 p = 1
        self.assertAlmostEqual(contraste(plano, "H1a")["p_holm"], 3 * contraste(plano, "H1a")["p_bruto"])
        self.assertTrue(all(contraste(plano, i)["p_holm"] == 1.0 for i in ("H1b", "H3")))
        veredito = {h["hipotese"]: h["veredito"] for h in plano["hipoteses"]}
        self.assertEqual(veredito["H2"], "SUPORTADA")
        self.assertEqual(veredito["H3"], "NAO DEMONSTRADA (inconclusiva)")
        # a familia e FECHADA: sem a condicao varredura_fixa o k continua 4 e o p ajustado de H2 nao melhora
        sem = ar.plano_c02([r for r in runs if r["condicao"] != "varredura_fixa"])
        self.assertEqual(sem["k"], 4)
        self.assertAlmostEqual(contraste(sem, "H2")["p_holm"], 4 / 4096)
        self.assertFalse(contraste(sem, "H3")["suficiente"])
        self.assertEqual(contraste(sem, "H3")["n_pares"], 0)

    def test_familia_cobre_todas_as_metricas_pre_registradas(self):
        ids = [s_["id"] for s_ in ar.CONTRASTES_C02]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual({s_["metrica"] for s_ in ar.CONTRASTES_C02}, {"sr", "ttd", "visao", "fp", "abst"})
        self.assertEqual(ar.K_FAMILIA_C02, 4)
        self.assertEqual(ar.N_EXPLORATORIOS_C02, 7)
        self.assertEqual(ar.K_FAMILIA_C02 + ar.N_EXPLORATORIOS_C02, len(ids))
        for h in ("H1a", "H1b", "H2", "H3"):
            self.assertIn(h, ids)
        fam = {s_["id"]: s_["familia"] for s_ in ar.CONTRASTES_C02}
        self.assertEqual([i for i, f in fam.items() if f == "confirmatoria"], ["H1a", "H1b", "H2", "H3"])
        self.assertEqual([i for i, f in fam.items() if f == "exploratoria"], [f"S{i}" for i in range(1, 8)])
        self.assertEqual(next(s_ for s_ in ar.CONTRASTES_C02 if s_["id"] == "H1a")["margem"], 0.10)

    def test_pareamento_por_seed_e_pares_incompletos(self):
        # hibrido = vlm_only - 1 em CADA seed, com forte variacao entre seeds: o pareado enxerga, o independente nao
        base = {s_: 10.0 * s_ for s_ in range(1, 13)}
        runs = bloco_c02(vlm_only=lambda s_: {"fp": int(base[s_])}, hibrido=lambda s_: {"fp": int(base[s_]) - 1})
        c = contraste(ar.plano_c02(runs), "S2")
        self.assertEqual(c["n_pares"], 12)
        self.assertAlmostEqual(c["dif_media"], -1.0)
        self.assertAlmostEqual(c["p_bruto"], 2 / 4096)
        _, p_mw = ar.mann_whitney([base[s_] - 1 for s_ in base], list(base.values()))
        self.assertGreater(p_mw, 0.5)
        # pares incompletos: so as seeds com valor nas duas pontas; as demais ficam listadas fora
        parcial = [r for r in runs if not (r["condicao"] == "vlm_only" and r["seed"] > 8)]
        c = contraste(ar.plano_c02(parcial), "S2")
        self.assertEqual((c["n_pares"], c["seeds_fora"]), (8, [9, 10, 11, 12]))
        # seed com duas runs validas na condicao nao tem par unico: fica fora e e avisada
        dup = parcial + [run_c02("hibrido", 3, verdadeira=20.0)]
        plano = ar.plano_c02(dup)
        self.assertEqual(contraste(plano, "S2")["n_pares"], 7)
        self.assertIn(3, contraste(plano, "S2")["seeds_fora"])
        self.assertEqual(plano["cobertura"]["repetidas"], {"hibrido": [3]})
        self.assertIn("mais de uma run valida", ar.formatar_plano_c02(plano))

    def test_run_servida_pelo_fallback_fica_fora_da_familia_confirmatoria(self):
        """Emenda 1 (#124): `vlm.backend_trocado=true` (qualquer fallback, GLM ou gpt-5-mini) -> `hibrido[fallback]`, fora de H1-H3 e S1-S7 e do k."""
        base = bloco_c02()
        marcadas = [{**r, "vlm": {**r["vlm"], "backend_trocado": True, "backend_usado": "fallback_0", "modelos_usados": ["glm-4.6v"]}}
                    if (r["condicao"], r["seed"]) in (("hibrido", 3), ("vlm_only", 7)) else r for r in base]
        runs, tratadas = ar.separar_backend_trocado(marcadas, "separar")
        self.assertEqual(sorted(tratadas), ["run_003_hibrido", "run_007_vlm_only"])
        plano = ar.plano_c02(runs)
        self.assertEqual(plano["k"], 4)
        self.assertEqual(plano["cobertura"]["fora_do_plano"], ["hibrido[fallback]", "vlm_only[fallback]"])
        self.assertEqual(plano["cobertura"]["n_por_condicao"]["hibrido"], 11)
        sem = ar.plano_c02([r for r in base if (r["condicao"], r["seed"]) not in (("hibrido", 3), ("vlm_only", 7))])
        for id_ in ("H1a", "H1b", "H2", "H3", "S1", "S2"):
            a, b = contraste(plano, id_), contraste(sem, id_)
            self.assertEqual((a["p_bruto"], a["n_pares"]), (b["p_bruto"], b["n_pares"]), id_)          # o resultado e o de remover as runs
        self.assertTrue(all("[fallback]" not in str(c.get("seeds_fora", "")) for c in plano["contrastes"]))

    def test_run_invalida_nao_entra(self):
        runs = bloco_c02() + [run_c02("hibrido", 99, valida=False)]
        self.assertNotIn(99, contraste(ar.plano_c02(runs), "H1a")["seeds_fora"])
        self.assertEqual(ar.plano_c02(runs)["cobertura"]["n_por_condicao"]["hibrido"], 12)

    def test_h1_margem_inconclusiva_e_suportada(self):
        # 12/12 nas duas pontas: tudo concordante -> p ~ 0,28: NAO demonstra a nao inferioridade, mesmo com H1b (visao) forte
        runs = bloco_c02(vlm_only=lambda s_: {"visao": 3 + s_ % 3}, hibrido=lambda s_: {"visao": 1})
        plano = ar.plano_c02(runs)
        h1a, h1b = contraste(plano, "H1a"), contraste(plano, "H1b")
        self.assertAlmostEqual(h1a["p_bruto"], 0.2824, places=3)
        self.assertEqual((h1a["n10"], h1a["n01"]), (0, 0))
        self.assertLess(h1b["p_holm"], 0.05)
        self.assertEqual({h["hipotese"]: h["veredito"] for h in plano["hipoteses"]}["H1"], "NAO DEMONSTRADA (inconclusiva)")
        # hibrido bem melhor (vlm_only falha em 9 seeds, hibrido em 0): H1a e H1b rejeitam depois do Holm -> H1 suportada
        runs = bloco_c02(vlm_only=lambda s_: {"visao": 3 + s_ % 3, "sucesso": s_ > 9}, hibrido=lambda s_: {"visao": 1})
        plano = ar.plano_c02(runs)
        h1a = contraste(plano, "H1a")
        self.assertEqual((h1a["n10"], h1a["n01"]), (9, 0))
        self.assertLess(h1a["p_holm"], 0.05)
        self.assertEqual({h["hipotese"]: h["veredito"] for h in plano["hipoteses"]}["H1"], "SUPORTADA")
        # hibrido PIOR em 3 seeds (n01 = 3): nao inferioridade nao se sustenta
        runs = bloco_c02(hibrido=lambda s_: {"sucesso": s_ > 3})
        h1a = contraste(ar.plano_c02(runs), "H1a")
        self.assertEqual((h1a["n10"], h1a["n01"]), (0, 3))
        self.assertGreater(h1a["p_bruto"], 0.5)

    def test_h3_superioridade_pareada(self):
        runs = bloco_c02(varredura_fixa=lambda s_: {"sucesso": s_ > 8})   # hibrido acerta as 12; varredura 4: n10 = 8
        h3 = contraste(ar.plano_c02(runs), "H3")
        self.assertEqual((h3["n10"], h3["n01"]), (8, 0))
        self.assertAlmostEqual(h3["p_bruto"], 1 / 256)

    def test_ttd_censurado_pela_primeira_verdadeira(self):
        # o TTD NUNCA e a primeira elegivel: verdadeira None = censurada em 600 s mesmo com elegivel (FP) cedo
        runs = [run_c02("hibrido", 1, verdadeira=30.0, elegivel=10.0), run_c02("vlm_only", 1, sucesso=False, verdadeira=None, elegivel=5.0),
                run_c02("yolo_only", 1, sucesso=False, verdadeira=700.0, elegivel=8.0),   # depois do orcamento: censurada
                run_c02("varredura_fixa", 1, sucesso=False, verdadeira=None)]
        d = ar.plano_c02_series(runs)
        self.assertEqual(d["hibrido"]["series"]["ttd"][1], 30.0)
        self.assertTrue(d["hibrido"]["evento"][1])
        for c in ("vlm_only", "yolo_only", "varredura_fixa"):
            self.assertEqual(d[c]["series"]["ttd"][1], 600.0)
            self.assertFalse(d[c]["evento"][1])
        # 12 seeds: hibrido alcanca em todas, vlm_only em nenhuma -> dif = 20 - 600, p exato bilateral = 2/4096
        runs = bloco_c02(vlm_only=lambda s_: {"sucesso": False, "verdadeira": None, "elegivel": 3.0})
        plano = ar.plano_c02(runs)
        s4 = contraste(plano, "S4")
        self.assertAlmostEqual(s4["dif_media"], -580.0)
        self.assertAlmostEqual(s4["p_bruto"], 2 / 4096)
        # descritivo: censuradas ficam fora da media e entram no n (k/n)
        ag = ar.agregar([r for r in runs if r["condicao"] in ("hibrido", "vlm_only")])
        ar.plano_c02_ajustar_ttd(ag, plano["dados"])
        self.assertEqual(ag["hibrido"]["ttd_alcance"], (12, 12))
        self.assertEqual(ag["vlm_only"]["ttd_alcance"], (0, 12))
        self.assertAlmostEqual(ag["hibrido"]["metricas"][ar.TTD_C02]["media"], 20.0)
        self.assertNotIn(ar.TTD_C02, ag["vlm_only"]["metricas"])
        tex = ar.tabela_latex(ag, "c02_sintetica", "en", None, ar.TTD_C02, ar.NOTA_TTD_C02)
        self.assertIn("(12/12)", tex)
        self.assertIn("(0/12)", tex)
        self.assertIn("right-censored", tex)

    def test_n_insuficiente_entra_na_familia_com_p_1(self):
        runs = bloco_c02(seeds=range(1, 6), yolo_only=lambda s_: {"fp": 2})   # 5 pares < 6
        plano = ar.plano_c02(runs)
        self.assertTrue(all(not c["suficiente"] and math.isnan(c["p_bruto"]) for c in plano["contrastes"]))
        self.assertIn("dados insuficientes", plano["hipoteses"][0]["veredito"])
        runs6 = bloco_c02(seeds=range(1, 7), yolo_only=lambda s_: {"fp": 2})        # 6 pares: calcula (p minimo 1/64)
        h2 = contraste(ar.plano_c02(runs6), "H2")
        self.assertTrue(h2["suficiente"])
        self.assertAlmostEqual(h2["p_bruto"], 1 / 64)
        self.assertAlmostEqual(h2["p_holm"], 4 / 64)    # k = 4 mesmo com contrastes sem dados

    def test_relatorio_lista_cada_contraste_com_p_bruto_e_ajustado(self):
        txt = ar.formatar_plano_c02(ar.plano_c02(bloco_c02(yolo_only=lambda s_: {"fp": 1 + s_ % 2})))
        for s_ in ar.CONTRASTES_C02:
            self.assertIn(f"[{s_['id']}]", txt)
            self.assertIn(s_["hipotese"], txt)
        self.assertIn("p bruto=", txt)
        self.assertIn("p Holm (k=4)=", txt)
        self.assertNotIn("k=11", txt)
        self.assertIn("FAMILIA CONFIRMATORIA (Holm fechada, k=4", txt)

    def test_relatorio_imprime_as_duas_familias_separadas(self):
        txt = ar.formatar_plano_c02(ar.plano_c02(bloco_c02(yolo_only=lambda s_: {"fp": 1 + s_ % 2})))
        conf, expl = txt.index("-- FAMILIA CONFIRMATORIA"), txt.index("-- FAMILIA EXPLORATORIA")
        self.assertLess(conf, expl)
        antes, depois = txt[conf:expl], txt[expl:]
        for i in ("H1a", "H1b", "H2", "H3"):
            self.assertIn(f"[{i}] (confirmatoria)", antes)
            self.assertNotIn(f"[{i}]", depois)
        for i in range(1, 8):
            self.assertIn(f"[S{i}] (exploratoria)", depois)
            self.assertNotIn(f"[S{i}]", antes)
        self.assertNotIn("p Holm", depois)                     # a exploratoria nao tem p ajustado
        self.assertEqual(depois.count("exploratorio: sem ajuste, sem decisao"), 7)
        self.assertIn("resolucao da H1a com 12 pares, Holm k=4", antes)      # resolucao recalculada fica na confirmatoria
        self.assertNotIn("resolucao da H1a", depois)

    def test_exploratorias_nunca_entram_no_holm(self):
        # com S1-S7 muito significativos (FP, TTD, SR e abstencoes do hibrido diferentes em todas as seeds) o Holm das confirmatorias nao muda
        base = bloco_c02(yolo_only=lambda s_: {"fp": 1 + s_ % 2})
        forte = bloco_c02(yolo_only=lambda s_: {"fp": 1 + s_ % 2, "sucesso": False, "verdadeira": None},
                          vlm_only=lambda s_: {"fp": 2 + s_ % 2, "abst": 3, "verdadeira": 90.0 + s_},
                          varredura_fixa=lambda s_: {"fp": 5, "verdadeira": 300.0 + s_})
        pb, pf = ar.plano_c02(base), ar.plano_c02(forte)
        for i in ("S1", "S2", "S3", "S4", "S5", "S6", "S7"):
            self.assertLess(contraste(pf, i)["p_bruto"], 0.01, i)           # exploratorios fortes...
        for plano in (pb, pf):
            self.assertEqual(plano["k"], 4)
            for l in plano["contrastes"]:
                if l["familia"] == "exploratoria":
                    self.assertTrue(math.isnan(l["p_holm"]), l["id"])        # ...mas sem ajuste: nao existe p Holm
                else:
                    self.assertFalse(math.isnan(l["p_holm"]), l["id"])
            self.assertEqual([h["hipotese"] for h in plano["hipoteses"]], ["H1", "H2", "H3"])   # nenhum veredito de S*
            self.assertFalse(any(i.startswith("S") for h in plano["hipoteses"] for i in h["componentes"]))
        # o ajuste de H2 depende so de H1a, H1b, H2, H3: p bruto de H2 e igual nas duas e o p Holm = 4 x p (H2 e o menor)
        self.assertAlmostEqual(contraste(pf, "H2")["p_holm"], 4 * contraste(pf, "H2")["p_bruto"])
        self.assertAlmostEqual(contraste(pb, "H2")["p_holm"], 4 / 4096)

    def test_h1_exige_h1a_e_h1b_ajustadas_abaixo_de_alfa(self):
        veredito = lambda plano: {h["hipotese"]: h["veredito"] for h in plano["hipoteses"]}["H1"]
        # H1a rejeita (vlm_only falha em 9 seeds) mas H1b nao (mesmas tentativas de visao): H1 NAO se sustenta
        runs = bloco_c02(vlm_only=lambda s_: {"sucesso": s_ > 9, "visao": 2}, hibrido=lambda s_: {"visao": 2})
        plano = ar.plano_c02(runs)
        self.assertLess(contraste(plano, "H1a")["p_holm"], 0.05)
        self.assertGreaterEqual(contraste(plano, "H1b")["p_holm"], 0.05)
        self.assertEqual(veredito(plano), "NAO DEMONSTRADA (inconclusiva)")
        # H1b rejeita (menos visao) mas H1a nao (tudo concordante): idem
        runs = bloco_c02(vlm_only=lambda s_: {"visao": 3 + s_ % 3}, hibrido=lambda s_: {"visao": 1})
        plano = ar.plano_c02(runs)
        self.assertLess(contraste(plano, "H1b")["p_holm"], 0.05)
        self.assertGreaterEqual(contraste(plano, "H1a")["p_holm"], 0.05)
        self.assertEqual(veredito(plano), "NAO DEMONSTRADA (inconclusiva)")
        # as duas rejeitam: SUPORTADA
        runs = bloco_c02(vlm_only=lambda s_: {"sucesso": s_ > 9, "visao": 3 + s_ % 3}, hibrido=lambda s_: {"visao": 1})
        plano = ar.plano_c02(runs)
        self.assertLess(max(contraste(plano, i)["p_holm"] for i in ("H1a", "H1b")), 0.05)
        self.assertEqual(veredito(plano), "SUPORTADA")

    def test_poder_k4_h1a_rejeita_com_2_vitorias_onde_k11_nao_rejeitava(self):
        # n01 = 0, n10 = 2 em 12 pares; as outras tres confirmatorias com efeito forte (H1b, H2 e H3 rejeitam com folga)
        runs = bloco_c02(vlm_only=lambda s_: {"sucesso": s_ > 2, "visao": 3 + s_ % 3}, hibrido=lambda s_: {"visao": 1},
                         yolo_only=lambda s_: {"fp": 1 + s_ % 2}, varredura_fixa=lambda s_: {"sucesso": s_ > 8})
        plano = ar.plano_c02(runs)
        h1a = contraste(plano, "H1a")
        self.assertEqual((h1a["n10"], h1a["n01"], h1a["n_pares"]), (2, 0, 12))
        self.assertAlmostEqual(h1a["p_bruto"], ar.nao_inferioridade_pareada_exata(2, 0, 12))
        self.assertLess(h1a["p_holm"], 0.05)                                     # k = 4: rejeita
        self.assertEqual({h["hipotese"]: h["veredito"] for h in plano["hipoteses"]}["H1"], "SUPORTADA")
        # o MESMO conjunto de p brutos na familia antiga (11 contrastes, insuficiente = 1) NAO rejeitava
        p_antigo = ar.holm([l["p_bruto"] if l["suficiente"] else 1.0 for l in plano["contrastes"]])
        self.assertGreaterEqual(p_antigo[[l["id"] for l in plano["contrastes"]].index("H1a")], 0.05)

    def test_runs_fora_do_perfil_c02(self):
        runs = [run_c02("hibrido", 1), run_c02("vlm_only", 1, perfil="outro")]
        self.assertEqual(ar.runs_fora_do_perfil_c02(runs), ["run_001_vlm_only"])


class ProtocoloC02Cli(unittest.TestCase):
    def _campanha(self, runs: list[dict], nome: str = "c02_sintetica") -> Path:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        camp = Path(self._tmp.name) / nome
        for r in runs:
            j = {k: v for k, v in r.items() if not k.startswith("_")}
            j["campanha"] = nome
            d = camp / r["_dir"]
            d.mkdir(parents=True)
            (d / "manifest.json").write_text(json.dumps(j), encoding="utf-8")
        return camp

    def test_cli_sintetica_12_seeds(self):
        camp = self._campanha(bloco_c02(yolo_only=lambda s_: {"fp": 1 + s_ % 2}))
        saida = Path(self._tmp.name) / "out"
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(saida), "--csv", "--latex")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("PLANO PRE-REGISTRADO c02", out.stdout)
        self.assertIn("H2: SUPORTADA", out.stdout.replace("(H2): ", "H2: "))
        linhas = (saida / "plano_c02.csv").read_text(encoding="utf-8").splitlines()
        self.assertTrue(linhas[0].startswith("id,familia,hipotese"))
        self.assertEqual(len(linhas), 1 + ar.K_FAMILIA_C02 + ar.N_EXPLORATORIOS_C02)
        with (saida / "plano_c02.csv").open(newline="", encoding="utf-8") as f:
            por_id = {l["id"]: l for l in csv.DictReader(f)}
        for i in ("H1a", "H1b", "H2", "H3"):
            self.assertEqual((por_id[i]["familia"], por_id[i]["k_familia"]), ("confirmatoria", "4"))
            self.assertNotEqual(por_id[i]["p_holm"], "")
        for i in (f"S{j}" for j in range(1, 8)):
            self.assertEqual((por_id[i]["familia"], por_id[i]["p_holm"], por_id[i]["k_familia"]), ("exploratoria", "", ""))
            self.assertNotEqual(por_id[i]["p_bruto"], "")
        self.assertIn("FAMILIA EXPLORATORIA", out.stdout)
        self.assertFalse((saida / "contrastes.csv").exists())     # o Fisher exploratorio da c01 NAO e emitido com o plano
        self.assertIn("(12/12)", (saida / "tabela.tex").read_text(encoding="utf-8"))
        csv_resumo = (saida / "resumo.csv").read_text(encoding="utf-8")
        self.assertIn(ar.TTD_C02, csv_resumo)

    def test_cli_ignora_baseline_e_familia_com_aviso(self):
        camp = self._campanha(bloco_c02())
        out = rodar(str(camp), "--protocolo", "c02", "--baseline", "vlm_only", "--condicao", "hibrido", "--familia")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("substitui --baseline/--familia", out.stdout)
        self.assertNotIn("Fisher", out.stdout)

    def test_cli_recusa_campanha_de_outro_perfil(self):
        camp = self._campanha([run_c02("hibrido", 1, perfil="c01"), run_c02("vlm_only", 1, perfil="c01")])
        out = rodar(str(camp), "--protocolo", "c02")
        # #118 reprova na validacao (1) antes de o plano recusar o perfil (2): qualquer dos dois e recusa
        self.assertIn(out.returncode, (1, 2), out.stdout + out.stderr)
        self.assertIn("perfil_cenario", out.stdout)

    def test_cli_sem_a_flag_avisa_que_o_plano_nao_foi_aplicado(self):
        camp = self._campanha(bloco_c02(seeds=range(1, 3)))
        out = rodar(str(camp), "--baseline", "vlm_only", "--condicao", "hibrido", "--familia")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertIn("SEM --protocolo c02", out.stdout)
        self.assertIn("Fisher", out.stdout)
        self.assertNotIn("PLANO PRE-REGISTRADO", out.stdout)

    def test_cli_nos_4_manifests_reais_da_seed_1(self):
        if not RUNS_C02_VIVO.is_dir():
            self.skipTest("npl-drone-tracking/runs/c02_deslizamento ausente")
        saida = tempfile.TemporaryDirectory()
        self.addCleanup(saida.cleanup)
        out = rodar(str(RUNS_C02_VIVO), "--protocolo", "c02", "--saida", saida.name, "--csv", "--latex")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        n_runs = len(list(RUNS_C02_VIVO.glob("run_*/manifest.json")))
        self.assertGreaterEqual(n_runs, 4)
        if n_runs == 4:                                           # so a seed 1 gravada (antes das demais seeds)
            self.assertIn("n_pares=1", out.stdout)
            self.assertIn("INSUFICIENTE (n_pares=1 < 6)", out.stdout)
            self.assertIn("dados insuficientes", out.stdout)
            self.assertEqual(out.stdout.count("INSUFICIENTE (n_pares=1"), len(ar.CONTRASTES_C02))   # 4 confirmatorios + 7 exploratorios
            self.assertIn("FAMILIA CONFIRMATORIA (Holm fechada, k=4", out.stdout)
        self.assertTrue((Path(saida.name) / "plano_c02.csv").exists())
        tex = (Path(saida.name) / "tabela.tex").read_text(encoding="utf-8")
        self.assertIn("TTD", tex)

    def test_manifests_reais_de_c02_sao_do_perfil_c02(self):
        if not RUNS_C02_VIVO.is_dir():
            self.skipTest("npl-drone-tracking/runs/c02_deslizamento ausente")
        runs, problemas, _ = ar.carregar(RUNS_C02_VIVO)
        self.assertEqual(problemas, [])
        self.assertEqual(ar.runs_fora_do_perfil_c02(runs), [])


def lf(b: bytes) -> bytes:
    """Fim de linha normalizado: o git guarda LF e o checkout do Windows/WSL traz CRLF (a comparacao e byte a byte do conteudo)."""
    return b.replace(b"\r\n", b"\n")


class RegressaoC01(unittest.TestCase):
    """Sem `--protocolo`, a c01 produz EXATAMENTE os arquivos versionados em `npl-drone-artigo/results/c01_deslizamento/` (#119)."""

    def test_c01_byte_a_byte(self):
        if not (RUNS_C01.is_dir() and RESULTADOS_C01.is_dir()):
            self.skipTest("runs/c01 ou results/c01 ausentes")
        with tempfile.TemporaryDirectory() as tmp:
            out = rodar(str(RUNS_C01), "--saida", tmp, "--latex", "--csv", "--baseline", "varredura_fixa", "vlm_only", "yolo_only",
                        "--condicao", "hibrido", "--familia")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            self.assertNotIn("PLANO PRE-REGISTRADO", out.stdout)
            self.assertFalse((Path(tmp) / "plano_c02.csv").exists())
            for nome in ("runs.csv", "vlm.csv", "contrastes.csv", "tabela.tex"):
                self.assertEqual(lf((Path(tmp) / nome).read_bytes()), lf((RESULTADOS_C01 / nome).read_bytes()), nome)
            # resumo.csv: o arquivo versionado e anterior a coluna `detector` (#114, vazia na c01); o resto e identico
            novo = lf((Path(tmp) / "resumo.csv").read_bytes()).decode("utf-8").splitlines()
            velho = lf((RESULTADOS_C01 / "resumo.csv").read_bytes()).decode("utf-8").splitlines()
            self.assertEqual([l.rsplit(",", 1)[0] for l in novo], velho)
            self.assertTrue(all(l.endswith(",") for l in novo[1:]))


# ---------------------------------------------------------------- Emenda 2 (#130): varredura_fixa pos-emenda em linha propria
POS_EMENDA = "2026-12-05T09:00:00-03:00"      # >= ar.EMENDA2_VIGENCIA
PRE_EMENDA = "2026-12-04T03:38:57-03:00"      # como as 12 runs da `varredura_fixa` ja gravadas


SEM_CAMPO = object()     # a chave nao existe no manifest (diferente de `None`: chave presente e nula)


def grade_baseline(percorridos=24) -> dict:
    """`config.amostragem.baseline_grade` como o gravador do tracking o escreve (rodada 4 da #130): a grade do protocolo + os pontos percorridos."""
    return {"alturas_m": [3.0, 6.0, 9.0], "yaw_step_deg": 45.0, "pontos": 24, "pontos_percorridos": percorridos}


def _varredura(inicio, regra, seed=1, dir_=None, grade=SEM_CAMPO) -> dict:
    """`varredura_fixa` da c02 sintetica com `inicio` e a regra de parada gravada (None = campo ausente, run pre-emenda). Com a regra `grade_completa`
    (run pos-emenda) o manifest traz a grade (rodada 4: o validador a exige); `grade` = dict troca o valor, `None` remove o campo."""
    r = run_c02("varredura_fixa", seed, sucesso=False)
    r["inicio"] = inicio
    if regra is not None:
        r["config"]["amostragem"] = {"baseline_regra_parada": regra}
        if grade is SEM_CAMPO and regra == ar.REGRA_PARADA_GRADE_COMPLETA:
            grade = grade_baseline()
        if isinstance(grade, dict):
            r["config"]["amostragem"]["baseline_grade"] = grade
    if dir_:
        r["_dir"] = dir_
        r["run"], r["mission_id"] = dir_, _mission_id(dir_)    # identidade propria: `run` = diretorio, `mission_id` unico (a da lista fechada e das 12 pre-emenda)
    return r


class Emenda2_130(unittest.TestCase):
    def _val(self, r, protocolo="c02"):
        return ar.validar_protocolo_c02({k: v for k, v in r.items() if not k.startswith("_")}, protocolo)

    def test_run_pre_emenda_sem_o_campo_segue_valida(self):
        self.assertEqual(self._val(_varredura(PRE_EMENDA, None)), ([], []))
        self.assertEqual(self._val(_varredura(PRE_EMENDA, ar.REGRA_PARADA_PRIMEIRA_DETECCAO)), ([], []))   # a regra velha, antes da vigencia

    def test_run_pos_emenda_exige_a_regra_grade_completa(self):
        self.assertEqual(self._val(_varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA)), ([], []))
        for regra in (None, ar.REGRA_PARADA_PRIMEIRA_DETECCAO):
            with self.subTest(regra=regra):
                prob, _ = self._val(_varredura(POS_EMENDA, regra))
                self.assertTrue(any("exige" in p and "grade_completa" in p and "Emenda 2" in p for p in prob), prob)

    def test_regra_nova_antes_da_vigencia_e_valor_desconhecido_reprovam(self):
        prob, _ = self._val(_varredura(PRE_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA))
        self.assertTrue(any("ANTES da vigencia" in p for p in prob), prob)
        prob, _ = self._val(_varredura(POS_EMENDA, "so_a_primeira"))
        self.assertTrue(any("baseline_regra_parada='so_a_primeira'" in p for p in prob), prob)

    def test_inicio_sem_fuso_ou_ilegivel_nao_e_posterior_e_so_a_varredura_da_c02_entra(self):
        self.assertFalse(ar._inicio_desde("2026-12-06T00:00:00", ar.EMENDA2_VIGENCIA))        # sem fuso: conservador
        self.assertFalse(ar._inicio_desde("ontem", ar.EMENDA2_VIGENCIA))
        self.assertFalse(ar._inicio_desde(None, ar.EMENDA2_VIGENCIA))
        self.assertTrue(ar._inicio_desde(POS_EMENDA, ar.EMENDA2_VIGENCIA))
        # os outros bracos e a c01 nao sao afetados
        for cond in ("hibrido", "vlm_only", "yolo_only"):
            r = run_c02(cond, 1)
            r["inicio"] = POS_EMENDA
            self.assertFalse(ar.varredura_emenda2(r), cond)
        self.assertFalse(ar.varredura_emenda2({**_varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA), "config": {"perfil_cenario": "c01"}}))

    def test_a_validacao_estrita_e_a_pelo_perfil_dao_o_mesmo_veredito(self):
        r = _varredura(POS_EMENDA, None)
        self.assertEqual(self._val(r, "c02")[0], self._val(r, None)[0])

    def test_separar_emenda2_muda_so_o_rotulo_das_runs_pos_emenda(self):
        pre = [_varredura(PRE_EMENDA, None, seed=s_, dir_=f"run_pre_{s_}") for s_ in (1, 2)]
        pos = [_varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=s_, dir_=f"run_pos_{s_}") for s_ in (1, 2)]
        outras = [run_c02("hibrido", 1)]
        runs, nomes = ar.separar_emenda2(pre + pos + outras)
        self.assertEqual(nomes, ["run_pos_1", "run_pos_2"])
        self.assertEqual([r["condicao"] for r in runs], ["varredura_fixa"] * 2 + ["varredura_fixa[emenda2]"] * 2 + ["hibrido"])
        self.assertEqual(pos[0]["condicao"], "varredura_fixa")                                  # nao muta as runs de entrada
        ag = ar.agregar(runs)
        self.assertEqual((ag["varredura_fixa"]["n"], ag["varredura_fixa[emenda2]"]["n"]), (2, 2))   # linhas separadas: nunca somadas

    def test_sem_run_pos_emenda_devolve_a_mesma_lista(self):
        runs = bloco_c02(seeds=range(1, 4))
        out, nomes = ar.separar_emenda2(runs)
        self.assertIs(out, runs)
        self.assertEqual(nomes, [])

    def test_os_manifests_reais_pre_emenda_continuam_pre_emenda(self):
        if not RUNS_C02.is_dir():
            self.skipTest("npl-drone-tracking/runs/c02_deslizamento ausente")
        runs, problemas, _ = ar.carregar(RUNS_C02, "c02")
        self.assertEqual(problemas, [])
        self.assertFalse([r["_dir"] for r in runs if ar.varredura_emenda2(r)])
        self.assertTrue(all(ar.regra_parada_baseline(r) is None for r in runs if r["condicao"] == "varredura_fixa"))


class Emenda2Cli_130(ProtocoloC02Cli):
    """Ponta a ponta: a varredura pos-emenda aparece em linha propria e H3/familia nao mudam."""

    def _saida(self, runs, *extra):
        camp = self._campanha(runs)
        saida = Path(self._tmp.name) / "out"
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(saida), "--csv", "--latex", *extra)
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        return out, saida

    def test_pos_emenda_vira_linha_propria_e_nao_muda_o_plano_pre_registrado(self):
        base = bloco_c02(varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})
        for r in base:
            if r["condicao"] == "varredura_fixa":
                r["inicio"] = PRE_EMENDA
        out0, saida0 = self._saida(base)
        plano0 = (saida0 / "plano_c02.csv").read_bytes()
        n0 = out0.stdout.count("varredura_fixa[emenda2]")
        self.assertEqual(n0, 0)
        pos = [_varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=s_, dir_=f"run_pos_{s_:03d}") for s_ in range(1, 13)]
        for r in pos:
            r["resultado"].update(sucesso=(r["seed"] % 2 == 0))
        self._tmp.cleanup()
        out1, saida1 = self._saida(base + pos)
        # H1-H3, Holm e S1-S7: os mesmos. A UNICA diferenca do plano e a linha H3e2 (familia propria k=1, decidida antes de existir run pos-emenda)
        linhas0 = plano0.decode("utf-8").splitlines()
        linhas1 = (saida1 / "plano_c02.csv").read_bytes().decode("utf-8").splitlines()
        self.assertEqual(linhas1[:len(linhas0)], linhas0)                                # as 11 linhas congeladas + cabecalho: byte a byte
        self.assertEqual(len(linhas1), len(linhas0) + 1)
        self.assertTrue(linhas1[-1].startswith("H3e2,confirmatoria_emenda2,"), linhas1[-1])
        self.assertIn("[varredura_fixa[emenda2]] n=12 SR=50%", out1.stdout)              # a linha nova, a parte
        self.assertIn("[varredura_fixa] n=12 SR=0%", out1.stdout)                        # a pre-emenda segue com 0/12
        self.assertIn("Emenda 2 (#130): 12 run(s)", out1.stdout)
        self.assertIn("varredura_fixa[emenda2]", out1.stdout.split("fora do plano")[-1] if "fora do plano" in out1.stdout else out1.stdout)
        resumo = (saida1 / "resumo.csv").read_text(encoding="utf-8")
        self.assertIn("varredura_fixa[emenda2],12,6", resumo)

    def test_validar_reprova_pos_emenda_com_a_regra_velha(self):
        camp = self._campanha([_varredura(POS_EMENDA, ar.REGRA_PARADA_PRIMEIRA_DETECCAO, dir_="run_pos_001")])
        out = rodar(str(camp), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("Emenda 2", out.stdout)


# ---------------------------------------------------------------- Emenda 2, rodada 2 (#130): o braco pre/pos-emenda nunca vem de "ausencia"
VIGENCIA_E2 = "2026-12-05T00:00:00-03:00"


def _manifest_real(nome: str) -> dict:
    return json.loads((RUNS_C02 / nome / "manifest.json").read_text(encoding="utf-8"))


def _com(j: dict, inicio=SEM_CAMPO, regra=SEM_CAMPO, grade=SEM_CAMPO, **topo) -> dict:
    """Copia profunda de `j` com `inicio` (SEM_CAMPO = mantem; `None` = nulo) e `config.amostragem.baseline_regra_parada` (SEM_CAMPO = remove a chave).
    Rodada 4: com a regra `grade_completa` o manifest passa a trazer `config.amostragem.baseline_grade` (a grade do protocolo, 24 de 24) como o gravador novo
    o escreve; `grade` = dict o troca, `None` o remove (o clone que NAO o tem), `SEM_CAMPO` = mantem o que `j` tinha (e acrescenta o padrao com `grade_completa`)."""
    c = json.loads(json.dumps(j))
    if inicio is not SEM_CAMPO:
        c["inicio"] = inicio
    am = c.setdefault("config", {}).setdefault("amostragem", {})
    if regra is SEM_CAMPO:
        am.pop("baseline_regra_parada", None)
    else:
        am["baseline_regra_parada"] = regra
    if isinstance(grade, dict):
        am["baseline_grade"] = grade
    elif grade is None:
        am.pop("baseline_grade", None)
    elif regra == ar.REGRA_PARADA_GRADE_COMPLETA:
        am["baseline_grade"] = grade_baseline()
    c.update(topo)
    return c


def _sem_inicio(j: dict) -> dict:
    c = json.loads(json.dumps(j))
    c.pop("inicio", None)
    return c


@unittest.skipUnless((RUNS_C02 / "run_001_1" / "manifest.json").exists(), "manifests da c02 ausentes neste checkout")
class Emenda2Rodada2_130(unittest.TestCase):
    """Rodada 2 da #130 (a revisão independente de código reprovou a 1): uma copia de `varredura_fixa` com `inicio` sem fuso e sem regra entrava no braco pre-emenda e
    movia o H3. Politica: INDETERMINAVEL NUNCA E "ANTES"; ausencia da regra nao prova que a run e antiga (so as 12 declaradas sao); a regra
    tem de concordar com a data e com a condicao. Cada porta tem teste, com a reproducao do orquestrador entre eles."""

    @classmethod
    def setUpClass(cls):
        cls.base = _manifest_real("run_001_1")          # varredura_fixa real (pre-emenda, sem a regra)

    def _val(self, j, nome_dir=None, protocolo="c02"):
        return ar.validar_protocolo_c02(j, protocolo, nome_dir)

    def _reprova(self, j, trecho, nome_dir=None):
        for protocolo in ("c02", None):    # estrito e pelo perfil do manifest dao o mesmo veredito
            prob, _ = self._val(j, nome_dir, protocolo)
            self.assertTrue(any(trecho in p for p in prob), (protocolo, trecho, prob))

    def _aceita(self, j, nome_dir=None):
        for protocolo in ("c02", None):
            self.assertEqual(self._val(j, nome_dir, protocolo), ([], []), protocolo)

    # ---- porta 1: data indeterminavel nunca e "antes" ----
    def test_inicio_indeterminavel_reprova_com_qualquer_regra_e_qualquer_identidade(self):
        indeterminados = [SEM_CAMPO, None, "lixo", "", "2026-12-05T01:00:00", "2026-12-04T23:59:59", "2026-12-05", 20261205, ["2026-12-05T01:00:00-03:00"]]
        regras = [SEM_CAMPO, None, ar.REGRA_PARADA_PRIMEIRA_DETECCAO, ar.REGRA_PARADA_GRADE_COMPLETA]
        for ini in indeterminados:
            for regra in regras:
                for nome_dir in ("run_001_1", "run_101_1"):    # a historica e uma copia: nenhuma salva uma data indeterminavel
                    with self.subTest(inicio=ini, regra=regra, nome_dir=nome_dir):
                        j = _sem_inicio(_com(self.base, regra=regra)) if ini is SEM_CAMPO else _com(self.base, ini, regra)
                        self._reprova(j, "inicio ausente, ilegivel ou sem fuso", nome_dir)

    def test_a_reproducao_do_orquestrador_copia_sem_fuso_e_sem_regra_reprova(self):
        copia = _com(self.base, "2026-12-05T01:00:00", SEM_CAMPO)
        self._reprova(copia, "indeterminavel nunca e anterior", "run_101_1")
        self._reprova(copia, "indeterminavel nunca e anterior", "run_001_1")

    # ---- porta 2: regra ausente/nula/primeira_deteccao so vale para as 12 declaradas ----
    def test_regra_ausente_nula_ou_primeira_deteccao_fora_das_12_reprova(self):
        for regra in (SEM_CAMPO, None, ar.REGRA_PARADA_PRIMEIRA_DETECCAO):
            for inicio in (INICIO_PRE_EMENDA, "2026-12-04T23:59:59-03:00", "2026-12-05T02:59:59Z"):   # os dois ultimos: um segundo antes da vigencia
                with self.subTest(regra=regra, inicio=inicio):
                    copia = _com(self.base, inicio, regra, run="run_101_1")          # renomeada: nao esta na lista
                    self._reprova(copia, "FORA das 12 runs pre-emenda declaradas", "run_101_1")

    def test_as_12_declaradas_sao_aceitas_so_com_a_identidade_completa(self):
        runs = sorted(ar.VARREDURA_PRE_EMENDA_C02)
        self.assertEqual(len(runs), 12)
        for nome in runs:
            j = _manifest_real(nome)
            self.assertEqual((j["condicao"], j["run"], j["mission_id"]), ("varredura_fixa", nome, ar.VARREDURA_PRE_EMENDA_C02[nome]))
            for regra in (SEM_CAMPO, None, ar.REGRA_PARADA_PRIMEIRA_DETECCAO):
                with self.subTest(run=nome, regra=regra):
                    self._aceita(_com(j, regra=regra), nome)
        # a copia do manifest em outro diretorio, o `run` trocado e o `mission_id` trocado perdem a identidade
        self._reprova(json.loads(json.dumps(self.base)), "esta no diretorio 'run_101_1' (copia)", "run_101_1")
        self._reprova(_com(self.base, run="run_101_1"), "nao esta entre as 12 declaradas", "run_101_1")
        self._reprova(_com(self.base, mission_id="ffffffffffff"), "difere do declarado", "run_001_1")
        self._reprova(_com(self.base, mission_id=None), "difere do declarado", "run_001_1")

    # ---- porta 3: a regra tem de concordar com a data, nos dois sentidos ----
    def test_regra_discordando_da_data_reprova_nos_dois_sentidos_e_na_fronteira(self):
        grade, velha = ar.REGRA_PARADA_GRADE_COMPLETA, ar.REGRA_PARADA_PRIMEIRA_DETECCAO
        casos = [   # (inicio, regra, reprova?, trecho)
            ("2026-12-05T00:00:00-03:00", grade, False, ""),                            # exatamente na vigencia: pos-emenda
            ("2026-12-05T03:00:00Z", grade, False, ""),                                 # o mesmo instante em UTC
            ("2026-12-05T03:00:01Z", grade, False, ""),
            ("2026-12-05T00:00:00-03:00", SEM_CAMPO, True, "exige"),
            ("2026-12-05T00:00:00-03:00", None, True, "exige"),
            ("2026-12-05T00:00:00-03:00", velha, True, "exige"),
            ("2026-12-05T09:00:00-03:00", velha, True, "exige"),
            ("2026-12-04T23:59:59-03:00", grade, True, "ANTES da vigencia"),            # um segundo antes
            ("2026-12-05T02:59:59Z", grade, True, "ANTES da vigencia"),
            (INICIO_PRE_EMENDA, grade, True, "ANTES da vigencia"),
            ("2026-12-05T09:00:00-03:00", "so_a_primeira", True, "baseline_regra_parada='so_a_primeira'"),
            (INICIO_PRE_EMENDA, "so_a_primeira", True, "baseline_regra_parada='so_a_primeira'"),
        ]
        for inicio, regra, reprova, trecho in casos:
            with self.subTest(inicio=inicio, regra=regra):
                j = _com(self.base, inicio, regra, run="run_101_1", mission_id="0123456789ab")      # nova run (nao e uma das 12)
                if reprova:
                    self._reprova(j, trecho, "run_101_1")
                else:
                    self._aceita(j, "run_101_1")

    def test_rotulo_literal_emenda2_no_manifest_reprova(self):
        j = _com(self.base, "2026-12-05T09:00:00-03:00", ar.REGRA_PARADA_GRADE_COMPLETA, condicao="varredura_fixa[emenda2]")
        self._reprova(j, "fora das quatro do protocolo", "run_101_1")

    # ---- porta 4: rotulo e regra incoerentes ----
    def test_regra_de_baseline_em_manifest_de_outra_condicao_reprova(self):
        for nome in ("run_002_1", "run_003_1", "run_004_1"):         # hibrido, vlm_only, yolo_only reais da seed 1
            orig = _manifest_real(nome)
            self.assertEqual(self._val(orig, nome), ([], []), nome)
            for regra in (ar.REGRA_PARADA_GRADE_COMPLETA, ar.REGRA_PARADA_PRIMEIRA_DETECCAO, None, "qualquer"):
                with self.subTest(run=nome, regra=regra):
                    self._reprova(_com(orig, regra=regra), "rotulo e regra incoerentes", nome)

    def test_a_copia_da_baseline_relabelada_yolo_only_com_regra_e_modelo_nao_passa_a_valer_no_h2(self):
        j = _com(self.base, INICIO_PRE_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, condicao="yolo_only")
        j["config"]["amostragem"]["vlm_model"] = ar.VLM_PRIMARIO_C02       # o caso da revisão independente de código: estrito saia 0
        self._reprova(j, "rotulo e regra incoerentes", "run_102_1")

    # ---- ponta a ponta nos dados reais: a reproducao do orquestrador e o que ela movia ----
    def _copia_da_campanha(self, extras: dict[str, dict]) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        camp = Path(tmp.name) / "c02_deslizamento"
        for m in sorted(RUNS_C02.glob("run_*/manifest.json")):
            (camp / m.parent.name).mkdir(parents=True)
            shutil.copy(m, camp / m.parent.name / "manifest.json")
        for nome, j in extras.items():
            (camp / nome).mkdir(parents=True)
            (camp / nome / "manifest.json").write_text(json.dumps(j), encoding="utf-8")
        self._saidas = Path(tmp.name)
        return camp

    def _plano(self, camp: Path, nome: str) -> tuple[bytes, str, dict]:
        saida = self._saidas / nome
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(saida), "--csv")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        runs = list(csv.DictReader((saida / "runs.csv").open(encoding="utf-8", newline="")))
        return (saida / "plano_c02.csv").read_bytes(), out.stdout, {"varredura_fixa": sum(1 for r in runs if r["condicao"] == "varredura_fixa")}

    def test_reproducao_do_orquestrador_nos_dados_reais_reprova_e_nao_move_h3_nem_h2(self):
        ref = self._copia_da_campanha({})
        plano_ref, _, n_ref = self._plano(ref, "ref")
        self.assertEqual(n_ref["varredura_fixa"], 12)
        copia_h3 = _com(self.base, "2026-12-05T01:00:00", SEM_CAMPO)             # a reproducao: `run_101_1`, sem fuso e sem regra
        copia_h2 = _com(self.base, INICIO_PRE_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, condicao="yolo_only", run="run_102_1", mission_id="0123456789ab")
        copia_h2["config"]["amostragem"]["vlm_model"] = ar.VLM_PRIMARIO_C02
        camp = self._copia_da_campanha({"run_101_1": copia_h3, "run_102_1": copia_h2})
        for flags in (("--protocolo", "c02"), ()):           # estrito e pelo perfil
            out = rodar(str(camp), "--validar", *flags)
            self.assertEqual(out.returncode, 1, out.stdout)
            self.assertIn("validacao: FALHOU", out.stdout)
            self.assertIn("run_101_1", out.stdout)
            self.assertIn("run_102_1", out.stdout)
        # EXPECTATIVA MUDADA DE PROPOSITO (rodada 3 da #130, item 6 do orquestrador; confirmada na rodada 4): ate a rodada 2 esta exportacao saia com rc=0 e
        # imprimia o plano de uma campanha que `--validar` reprovava (copias de run/mission_id repetidos), e o teste afirmava rc=0. Isso era o BUG. Campanha
        # que o validador reprova NAO analisa nem exporta: rc=1, "BLOQUEADA" e nenhum arquivo escrito. NAO "conserte" de volta para rc=0.
        saida = self._saidas / "com_copias"
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(saida), "--csv", "--latex")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("BLOQUEADA", out.stdout)
        self.assertFalse(saida.exists() and any(saida.iterdir()))
        runs, problemas, _ = ar.carregar(camp, "c02")
        self.assertTrue(any(p.startswith("run_101_1:") for p in problemas) and any(p.startswith("run_102_1:") for p in problemas), problemas)
        h3 = next(c for c in ar.plano_c02(runs)["contrastes"] if c["id"] == "H3")
        h2 = next(c for c in ar.plano_c02(runs)["contrastes"] if c["id"] == "H2")
        self.assertEqual((h3["n_pares"], h2["n_pares"]), (12, 12))
        self.assertAlmostEqual(h3["p_holm"], 0.0009667431, places=9)
        self.assertAlmostEqual(h2["p_holm"], 0.00390625, places=9)

    def test_duplicata_valida_no_mesmo_par_e_problema_da_validacao_estrita(self):
        orig = _manifest_real("run_002_1")
        nova = json.loads(json.dumps(orig))
        nova["run"], nova["mission_id"] = "run_102_1", _mission_id("run_102_1")     # re-execucao com identidade propria (a copia crua cai na identidade: ver os testes por porta)
        camp = self._copia_da_campanha({"run_102_1": nova})
        out = rodar(str(camp), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("2 runs validas para seed=1, condicao='hibrido'", out.stdout)
        # a invalida por infra repetida NAO e duplicata (so a valida conta)
        inv = json.loads(json.dumps(nova))
        inv.update(valida=False, motivo_invalida="infra: vlm indisponivel (http_429)")
        camp2 = self._copia_da_campanha({"run_102_1": inv})
        out2 = rodar(str(camp2), "--validar", "--protocolo", "c02")
        self.assertEqual(out2.returncode, 0, out2.stdout)

    def test_validador_dos_dados_reais_segue_com_a_mesma_saida(self):
        # #137: "dados reais" = a FIXTURE congelada (os 74 manifests de antes da coleta da Emenda 2); a saida de hoje sobre o dado vivo e coberta em
        # `DadosVivosC02_137` por derivacao. Esta saida (2509 bytes) e a que a #130 fixou antes da campanha: o codigo do validador nao a pode mudar.
        out = rodar(str(RUNS_C02), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 0, out.stdout)
        texto = out.stdout.replace("\r\n", "\n").encode("utf-8")
        self.assertEqual((len(texto), __import__("hashlib").sha256(texto).hexdigest()),
                         (2509, "8a3d1325c52f8f60fd2fcef9e89250081144b29c2730e2950754a24cbcda44d3"))


# ---------------------------------------------------------------- Emenda 2, rodada 2 (#130): familia confirmatoria propria, k = 1
def _pos_e2(seeds, sucessos: dict) -> list[dict]:
    """`varredura_fixa` pos-emenda sinteticas (`sucessos[seed]` = sucesso), ja com o rotulo que `separar_emenda2` poe."""
    out = []
    for s_ in seeds:
        r = _varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=s_, dir_=f"run_pos_{s_:03d}")
        r["resultado"].update(sucesso=bool(sucessos.get(s_)))
        r["resultado"]["t_primeira_verdadeira_s"] = 30.0 if sucessos.get(s_) else None
        out.append(r)
    return ar.separar_emenda2(out)[0]


class FamiliaEmenda2_130(unittest.TestCase):
    """O contraste do hibrido com a `varredura_fixa[emenda2]` e uma familia confirmatoria PROPRIA (k=1), decidida em 2026-12-04 antes de existir
    missao pos-emenda: McNemar exato condicional unilateral, alfa 0,05, pareado por seed, n >= 6; nao toca H1a, H1b, H2, H3 nem o Holm de k=4."""

    def _com_e2(self, ok_seeds):
        base = bloco_c02(varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})
        return base, base + _pos_e2(range(1, 13), {s_: True for s_ in ok_seeds})

    def test_a_hipotese_e_a_familia_estao_declaradas(self):
        self.assertEqual((ar.CONTRASTE_E2_C02["id"], ar.CONTRASTE_E2_C02["familia"], ar.CONTRASTE_E2_C02["metrica"], ar.CONTRASTE_E2_C02["cond"],
                          ar.CONTRASTE_E2_C02["base"], ar.CONTRASTE_E2_C02["alt"]),
                         ("H3e2", "confirmatoria_emenda2", "sr", "hibrido", "varredura_fixa[emenda2]", "maior"))
        self.assertEqual(ar.K_FAMILIA_E2_C02, 1)
        self.assertNotIn(ar.CONTRASTE_E2_C02, ar.CONTRASTES_C02)                       # fora da familia congelada
        self.assertNotIn(ar.FAMILIA_CONF_E2_C02, (ar.FAMILIA_CONF_C02, ar.FAMILIA_EXPL_C02))   # rotulo distinguivel das duas existentes

    def test_mcnemar_exato_unilateral_pareado_por_seed_k1(self):
        _, runs = self._com_e2(ok_seeds=range(1, 5))                 # hibrido 12/12; a baseline nova acerta 4/12: n10 = 8, n01 = 0
        plano = ar.plano_c02(runs)
        e2 = contraste(plano, "H3e2")
        self.assertEqual((e2["familia"], e2["n_pares"], e2["n10"], e2["n01"], e2["suficiente"]), ("confirmatoria_emenda2", 12, 8, 0, True))
        self.assertEqual(e2["teste"], "McNemar exato (maior)")
        self.assertAlmostEqual(e2["p_bruto"], ar.mcnemar_exato(8, 0, "maior"), places=12)
        self.assertAlmostEqual(e2["p_bruto"], 0.5 ** 8, places=12)
        self.assertEqual(e2["p_holm"], e2["p_bruto"])                # Holm de k = 1 e o proprio p
        self.assertEqual({h["hipotese"]: h["veredito"] for h in plano["hipoteses"]}["H3e2"], "SUPORTADA")

    def test_baseline_nova_igual_ou_melhor_nao_e_suportada_e_a_direcao_e_unilateral(self):
        _, runs = self._com_e2(ok_seeds=range(1, 13))                # empate 12/12: nenhuma discordante
        plano = ar.plano_c02(runs)
        self.assertEqual(contraste(plano, "H3e2")["p_bruto"], 1.0)
        self.assertEqual({h["hipotese"]: h["veredito"] for h in plano["hipoteses"]}["H3e2"], "NAO DEMONSTRADA (inconclusiva)")
        # baseline nova ACIMA do hibrido: unilateral, p alto
        base = bloco_c02(hibrido=lambda s_: {"sucesso": False, "verdadeira": None}, varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})
        runs = base + _pos_e2(range(1, 13), {s_: True for s_ in range(1, 13)})
        self.assertGreater(contraste(ar.plano_c02(runs), "H3e2")["p_bruto"], 0.99)

    def test_n_minimo_de_6_pares(self):
        base = bloco_c02(varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})
        runs = base + _pos_e2(range(1, 6), {})                       # 5 seeds com a baseline nova
        plano = ar.plano_c02(runs)
        e2 = contraste(plano, "H3e2")
        self.assertEqual((e2["n_pares"], e2["suficiente"]), (5, False))
        self.assertIn("INSUFICIENTE", e2["teste"])
        self.assertTrue(math.isnan(e2["p_holm"]))
        self.assertIn("dados insuficientes", {h["hipotese"]: h["veredito"] for h in plano["hipoteses"]}["H3e2"])
        runs6 = base + _pos_e2(range(1, 7), {})
        self.assertTrue(contraste(ar.plano_c02(runs6), "H3e2")["suficiente"])

    def test_o_k4_nao_se_move_e_o_h3_pre_emenda_segue_com_os_mesmos_numeros(self):
        for ok in (range(1, 5), range(1, 13), []):
            with self.subTest(ok=len(list(ok))):
                base, runs = self._com_e2(ok)
                a, b = ar.plano_c02(base), ar.plano_c02(runs)
                self.assertEqual((a["k"], b["k"], ar.K_FAMILIA_C02, len(ar.CONTRASTES_C02)), (4, 4, 4, 11))
                n = len(ar.CONTRASTES_C02)
                self.assertEqual(repr(b["contrastes"][:n]), repr(a["contrastes"]))          # H1a, H1b, H2, H3, S1-S7: cada campo igual (p_holm inclusive)
                self.assertEqual(repr(b["hipoteses"][:3]), repr(a["hipoteses"]))
                self.assertEqual([c["id"] for c in b["contrastes"]], [c["id"] for c in a["contrastes"]] + ["H3e2"])
                self.assertEqual(sum(1 for c in b["contrastes"] if c["familia"] == "confirmatoria"), 4)
                h3 = contraste(b, "H3")
                self.assertEqual((h3["base"], h3["n_pares"], h3["n10"]), ("varredura_fixa", 12, 12))   # as 12 pre-emenda, nao as novas
                self.assertEqual(b["cobertura"]["fora_do_plano"], [])                              # a linha nova esta no plano (familia propria)

    def test_sem_run_pos_emenda_o_plano_e_o_texto_sao_identicos(self):
        base = bloco_c02(varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})
        plano = ar.plano_c02(base)
        self.assertEqual([c["id"] for c in plano["contrastes"]], [c["id"] for c in ar.CONTRASTES_C02])
        self.assertEqual([h["hipotese"] for h in plano["hipoteses"]], ["H1", "H2", "H3"])
        self.assertNotIn("EMENDA 2", ar.formatar_plano_c02(plano))
        with tempfile.TemporaryDirectory() as tmp:
            ar.escrever_plano_c02(plano, Path(tmp) / "p.csv")
            self.assertNotIn("H3e2", (Path(tmp) / "p.csv").read_text(encoding="utf-8"))

    def test_csv_e_texto_rotulam_a_familia_com_k1_e_a_data_da_decisao(self):
        _, runs = self._com_e2(ok_seeds=range(1, 5))
        plano = ar.plano_c02(runs)
        with tempfile.TemporaryDirectory() as tmp:
            ar.escrever_plano_c02(plano, Path(tmp) / "p.csv")
            with (Path(tmp) / "p.csv").open(newline="", encoding="utf-8") as f:
                por_id = {l["id"]: l for l in csv.DictReader(f)}
        self.assertEqual((por_id["H3e2"]["familia"], por_id["H3e2"]["k_familia"]), ("confirmatoria_emenda2", "1"))
        self.assertEqual(por_id["H3e2"]["p_holm"], por_id["H3e2"]["p_bruto"])
        self.assertNotEqual(por_id["H3e2"]["p_holm"], "")
        for i in ("H1a", "H1b", "H2", "H3"):
            self.assertEqual((por_id[i]["familia"], por_id[i]["k_familia"]), ("confirmatoria", "4"))
        texto = ar.formatar_plano_c02(plano)
        self.assertIn("FAMILIA CONFIRMATORIA PROPRIA DA EMENDA 2 (k=1", texto)
        self.assertIn("2026-12-04 ANTES de qualquer missao pos-emenda", texto)
        self.assertIn("H3e2: SUPORTADA", texto)


class Emenda2RelogioCli_130(ProtocoloC02Cli):
    """As duas eras da `varredura_fixa` nao se misturam nem com `--relogio separar`: a separacao da Emenda 2 vem ANTES do sufixo de relogio."""

    def test_relogio_separar_nao_junta_pre_e_pos_emenda(self):
        pre = bloco_c02(seeds=[1], conds=("varredura_fixa",))[0]
        pos = _varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=1, dir_="run_pos_001")
        for r in (pre, pos):
            r["config"]["relogio"] = "parede"
            r["config"]["tempo_base"] = "parede"
        camp = self._campanha([pre, pos])
        saida = Path(self._tmp.name) / "out"
        out = rodar(str(camp), "--protocolo", "c02", "--relogio", "separar", "--saida", str(saida), "--csv")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        resumo = (saida / "resumo.csv").read_text(encoding="utf-8")
        self.assertIn("varredura_fixa[parede],1,", resumo)
        self.assertIn("varredura_fixa[emenda2][parede],1,", resumo)


# ---------------------------------------------------------------- reescoragem exploratoria y/10 (#129)
def _inst(prim: str, classe: str, bbox) -> dict:
    return {"prim": prim, "classe": classe, "bbox": [float(x) for x in bbox]}


def _conf_vlm(box, classe_instancia, iou, frame_t_sim, **extra) -> dict:
    return {"t_s": 10.0, "tool": "search_for_target", "classe": "falso_positivo", "backend": "vlm", "conf_yolo": None, "mission_id": "m1", "evidencia": None, "frame_t_wall": 1.0,
            "frame_t_sim": frame_t_sim, "posture": "lying", "box": box, "box_origem": "vlm", "abstain": False,
            "classe_instancia": classe_instancia, "criterio_classe": "instancia", "instancia_prim": None, "iou_instancia": iou,
            "associacao": "origem", "calibracao": "origem", "base_origem": "simulacao", "pose_dt_s": 0.0, "camera_info_dt_s": 0.0,
            "motivo_associacao": "", **extra}


VITIMA_TOPO = [100.0, 27.0, 160.0, 38.0]      # vitima no topo do quadro (y1 = 27 px de 540)
VITIMA_BAIXA = [300.0, 100.0, 360.0, 120.0]   # vitima mais abaixo (y1 = 100 px): o y do modelo veio certo
PEDESTRE = [500.0, 300.0, 540.0, 420.0]
GT_QUADRO_A = [_inst("/World/Victims/victim_1", "vitima", VITIMA_TOPO), _inst("/World/Characters/pedestrians/p_0", "pedestre", PEDESTRE)]
GT_QUADRO_B = [_inst("/World/Victims/victim_2", "vitima", VITIMA_BAIXA), _inst("/World/Characters/pedestrians/p_0", "pedestre", PEDESTRE)]


def _campanha_y(tmp: Path, nome="c02_sintetica", com_gt=True) -> tuple[Path, list[dict]]:
    """Campanha sintetica com duas runs `vlm_only` (uma com y inflado 10x, outra com y certo) e uma `hibrido` (box_origem=yolo)."""
    camp = tmp / nome
    a = run_c02("vlm_only", 1, sucesso=False)      # y x10: [100, 270, 160, 380] -> y/10 = [100, 27, 160, 38] = a vitima
    a["deteccao"]["confirmacoes"] = [_conf_vlm([100.0, 270.0, 160.0, 380.0], "nenhuma", 0.0, 12.345)]
    b = run_c02("vlm_only", 2, sucesso=True)       # y certo: como veio IoU 1; com y/10 a caixa sai do lugar
    b["deteccao"]["confirmacoes"] = [_conf_vlm(VITIMA_BAIXA, "vitima", 1.0, 20.5)]
    h = run_c02("hibrido", 1)
    h["deteccao"]["confirmacoes"] = [{**_conf_vlm([100.0, 270.0, 160.0, 380.0], "nenhuma", 0.0, 12.345), "box_origem": "yolo", "backend": "yolo+vlm"}]
    for r, gt in ((a, GT_QUADRO_A), (b, GT_QUADRO_B), (h, GT_QUADRO_A)):
        r["campanha"] = nome
        d = camp / r["_dir"]
        d.mkdir(parents=True)
        (d / "manifest.json").write_text(json.dumps({k: v for k, v in r.items() if not k.startswith("_")}), encoding="utf-8")
        if com_gt:
            ts = r["deteccao"]["confirmacoes"][0]["frame_t_sim"]
            quadro = {"chave_ns": int(round(ts * 1e9)), "estado": "casado", "instancias": gt}
            (d / "gt_frames.jsonl").write_text(json.dumps({"chave_ns": 1, "estado": "perdido", "instancias": None}) + "\n" +
                                               json.dumps(quadro) + "\n", encoding="utf-8")
    return camp, [a, b, h]


class ReescoragemY_129(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)
        ar._gt_frames_da_run.cache_clear()

    # ---- as contas
    def test_reescorar_divide_so_o_y_e_mantem_x(self):
        self.assertEqual(ar.reescorar_caixa_y([100.0, 270.0, 160.0, 380.0]), [100.0, 27.0, 160.0, 38.0])
        self.assertEqual(ar.Y_DIVISOR_REESCORAGEM, 10.0)

    def test_iou_e_classe_pela_regra_de_producao(self):
        self.assertAlmostEqual(ar._iou_caixas(VITIMA_TOPO, VITIMA_TOPO), 1.0)
        self.assertEqual(ar._iou_caixas([0, 0, 10, 10], [20, 20, 30, 30]), 0.0)
        self.assertEqual(ar._classe_pela_regra(VITIMA_TOPO, GT_QUADRO_A), ("vitima", 1.0))
        self.assertEqual(ar._classe_pela_regra([100.0, 270.0, 160.0, 380.0], GT_QUADRO_A), ("nenhuma", 0.0))
        self.assertEqual(ar._classe_pela_regra(PEDESTRE, GT_QUADRO_A)[0], "pedestre")
        empate = [_inst("/a", "vitima", [0, 0, 10, 10]), _inst("/b", "pedestre", [0, 0, 10, 10])]
        self.assertEqual(ar._classe_pela_regra([0, 0, 10, 10], empate)[0], "empate_iou")        # vitima NAO prevalece no empate
        self.assertEqual(ar._classe_pela_regra([0, 0, 10, 10], [])[0], "nenhuma")

    # ---- as linhas
    def test_linhas_so_das_confirmacoes_do_vlm_com_os_dois_iou_e_os_y1(self):
        camp, runs = _campanha_y(self.tmp)
        antes = json.dumps(runs, sort_keys=True)
        linhas = ar.linhas_reescoragem_y(runs, camp)
        self.assertEqual(json.dumps(runs, sort_keys=True), antes)                                # le, nunca altera as runs
        self.assertEqual([l["run"] for l in linhas], ["001_vlm_only".join(["run_", ""]), "run_002_vlm_only"])   # a do hibrido (box_origem=yolo) fica fora
        a, b = linhas
        self.assertEqual((a["analise"], a["condicao"], a["seed"], a["classe_como_veio"], a["passa_como_veio"]),
                         (ar.ROTULO_REESCORAGEM_Y, "vlm_only", 1, "nenhuma", False))
        self.assertEqual((a["iou_vitima_como_veio"], a["iou_vitima_reescorado_y10"], a["classe_reescorada_y10"]), (0.0, 1.0, "vitima"))
        self.assertTrue(a["passa_reescorado_y10"] and a["passa_alguma_leitura"])
        self.assertEqual((a["y1_modelo_px"], a["y1_vitima_px"], a["fator_y1_modelo_sobre_vitima"]), (270.0, 27.0, 10.0))
        self.assertEqual((a["y1_modelo_norm"], a["y1_vitima_norm"]), (0.5, 0.05))
        self.assertEqual(a["vitima_referencia"], "/World/Victims/victim_1")
        self.assertTrue(a["confere_manifest"] and a["motivo"] == "")
        # a confirmacao que ja estava certa: como veio passa; com y/10 NAO (a caixa sai do lugar); a leitura "alguma" fica verdadeira
        self.assertEqual((b["iou_vitima_como_veio"], b["iou_vitima_reescorado_y10"]), (1.0, 0.0))
        self.assertTrue(b["passa_como_veio"] and not b["passa_reescorado_y10"] and b["passa_alguma_leitura"])

    def test_sem_gt_do_quadro_a_linha_leva_o_motivo_e_nenhum_iou_inventado(self):
        camp, runs = _campanha_y(self.tmp, com_gt=False)
        linhas = ar.linhas_reescoragem_y(runs, camp)
        self.assertEqual([l["motivo"] for l in linhas], ["sem_gt_do_quadro"] * 2)
        self.assertTrue(all("iou_vitima_reescorado_y10" not in l and "passa_reescorado_y10" not in l for l in linhas))

    def test_quadro_de_outro_carimbo_nao_casa(self):
        camp, runs = _campanha_y(self.tmp)
        runs[0]["deteccao"]["confirmacoes"][0]["frame_t_sim"] = 99.0
        ar._gt_frames_da_run.cache_clear()
        self.assertEqual(ar.linhas_reescoragem_y(runs, camp)[0]["motivo"], "sem_gt_do_quadro")

    def test_run_invalida_e_campanha_sem_box_vlm_nao_geram_linha(self):
        camp, runs = _campanha_y(self.tmp)
        runs[0]["valida"] = False
        self.assertEqual([l["run"] for l in ar.linhas_reescoragem_y(runs, camp)], ["run_002_vlm_only"])
        self.assertEqual(ar.linhas_reescoragem_y([run_c02("hibrido", 3)], camp), [])

    # ---- o CSV
    def test_csv_tem_o_cabecalho_exploratorio_e_a_coluna_de_rotulo(self):
        camp, runs = _campanha_y(self.tmp)
        destino = self.tmp / "out" / "reescoragem_y.csv"
        ar.escrever_reescoragem_y(ar.linhas_reescoragem_y(runs, camp), destino)
        texto = destino.read_text(encoding="utf-8")
        cab = [l for l in texto.splitlines() if l.startswith("#")]
        self.assertTrue(any("EXPLORATORIA SECUNDARIA" in l and "NAO substitui o criterio pre-registrado" in l for l in cab), cab)
        self.assertTrue(any("y/10" in l for l in cab) and any("# resumo:" in l for l in cab))
        self.assertFalse(any("perde o zero" in l.lower() or "zero a esquerda" in l.lower() for l in cab))   # nada sobre o mecanismo interno do modelo
        with destino.open(encoding="utf-8", newline="") as f:
            linhas = list(csv.DictReader(l for l in f if not l.startswith("#")))
        self.assertEqual(list(linhas[0].keys()), ar.COLUNAS_REESCORAGEM_Y)
        self.assertEqual({l["analise"] for l in linhas}, {"exploratoria_secundaria"})
        self.assertEqual([l["passa_como_veio"] for l in linhas], ["False", "True"])

    # ---- a analise confirmatoria nao enxerga nada disso
    def _cli(self, camp, nome_saida, *extra):
        saida = self.tmp / nome_saida
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(saida), "--csv", "--latex", *extra)
        return out, saida

    def test_a_flag_acrescenta_o_csv_e_deixa_o_resto_byte_a_byte_igual(self):
        camp, _ = _campanha_y(self.tmp)
        sem, s0 = self._cli(camp, "sem")
        com, s1 = self._cli(camp, "com", "--reescoragem-y")
        self.assertEqual((sem.returncode, com.returncode), (0, 0), sem.stdout + com.stdout + com.stderr)
        self.assertFalse((s0 / "reescoragem_y.csv").exists())
        self.assertTrue((s1 / "reescoragem_y.csv").exists())
        for nome in ("resumo.csv", "runs.csv", "vlm.csv", "plano_c02.csv", "tabela.tex"):
            self.assertEqual((s0 / nome).read_bytes(), (s1 / nome).read_bytes(), nome)          # resultado pre-registrado intacto
        stdout0 = sem.stdout.replace(str(s0), "S")
        stdout1 = com.stdout.replace(str(s1), "S")
        self.assertTrue(stdout1.startswith(stdout0.rstrip()), "a reescoragem so ACRESCENTA linhas ao fim da saida")
        self.assertIn("reescoragem y/10 (EXPLORATORIA, #129; nao substitui o pre-registrado)", stdout1)
        # o SR pre-registrado do vlm_only continua o de antes (1/2: a run com y certo), nao o da reescoragem
        with (s1 / "runs.csv").open(encoding="utf-8", newline="") as f:
            sr = {l["run"]: l["sucesso"] for l in csv.DictReader(f) if l["condicao"] == "vlm_only"}
        self.assertEqual(sr, {"run_001_vlm_only": "False", "run_002_vlm_only": "True"})

    def test_a_flag_exige_saida_e_nao_existe_opcao_que_troque_o_criterio(self):
        camp, _ = _campanha_y(self.tmp)
        out = rodar(str(camp), "--protocolo", "c02", "--reescoragem-y")
        self.assertEqual(out.returncode, 2)
        self.assertIn("--reescoragem-y exige --saida", out.stderr)
        # nenhuma outra flag fala de reescorar/criterio: a unica e a que so GRAVA o CSV adicional
        ajuda = rodar("--help").stdout
        self.assertEqual(sorted({w for w in ajuda.replace(",", " ").split() if "reescor" in w.lower() and w.startswith("--")}), ["--reescoragem-y"])
        self.assertFalse(any("criterio" in w.lower() for w in ajuda.replace(",", " ").split() if w.startswith("--")))

    def test_o_codigo_da_analise_confirmatoria_nao_chama_a_reescoragem(self):
        import inspect
        for f in (ar.agregar, ar.plano_c02, ar.plano_c02_series, ar.plano_c02_testar, ar.contrastes, ar._exportar, ar.carregar, ar.tabela_latex,
                  ar.formatar_plano_c02, ar.escrever_plano_c02):
            src = inspect.getsource(f)
            self.assertNotIn("reescor", src.lower(), f.__name__)
        com_main = inspect.getsource(ar.main)
        self.assertEqual(com_main.count("emitir_reescoragem_y("), 1)       # chamada unica, depois de _exportar, com `runs` ja usado
        self.assertLess(com_main.index("_exportar("), com_main.index("emitir_reescoragem_y("))

    def test_agregar_nao_muda_depois_de_reescorar(self):
        camp, runs = _campanha_y(self.tmp)
        antes = json.dumps(ar.agregar(runs), sort_keys=True, default=str)
        ar.linhas_reescoragem_y(runs, camp)
        self.assertEqual(json.dumps(ar.agregar(runs), sort_keys=True, default=str), antes)

    # ---- os dados reais da c02 (#129)
    def test_c02_real_reproduz_a_tabela_da_129(self):
        if not RUNS_C02_VIVO.is_dir():
            self.skipTest("npl-drone-tracking/runs/c02_deslizamento ausente")
        runs, problemas, _ = ar.carregar(RUNS_C02_VIVO, "c02")
        self.assertEqual(problemas, [])
        runs = [r for r in runs if r.get("valida", True)]
        linhas = {l["run"]: l for l in ar.linhas_reescoragem_y(runs, RUNS_C02_VIVO)}
        esperado = {   # run: (IoU vitima como veio, IoU vitima com y/10) da tabela da #129
            "run_006_2": (0.0, 0.236), "run_011_3": (0.0, 0.673), "run_013_4": (0.0, 0.0), "run_051_5": (0.890, None),
            "run_052_6": (0.0, 0.787), "run_056_7": (0.791, None), "run_058_8": (0.0, 0.691), "run_063_10": (0.0, 0.667),
            "run_071_11": (0.787, None), "run_073_12": (0.0, 0.819)}
        self.assertEqual(set(linhas), set(esperado))
        for run, (veio, y10) in esperado.items():
            l = linhas[run]
            self.assertAlmostEqual(l["iou_vitima_como_veio"], veio, places=3, msg=run)
            if y10 is not None:
                self.assertAlmostEqual(l["iou_vitima_reescorado_y10"], y10, places=3, msg=run)
            self.assertTrue(l["confere_manifest"] and l["motivo"] == "", run)
        passa_veio = sorted(r for r, l in linhas.items() if l["passa_como_veio"])
        self.assertEqual(passa_veio, ["run_051_5", "run_056_7", "run_071_11"])                    # o pre-registrado: 3/12
        self.assertEqual(sorted(r for r, l in linhas.items() if l["passa_reescorado_y10"]),
                         ["run_011_3", "run_052_6", "run_058_8", "run_063_10", "run_073_12"])    # 5 recuperadas
        self.assertEqual(sum(1 for l in linhas.values() if l["passa_alguma_leitura"]), 8)         # limite superior 8/12



# ---------------------------------------------------------------- Emenda 2, rodada 3 (#130): identidade, rotulo e duplicata por POLITICA
# A rodada 2 fechou a identidade so no ramo "varredura_fixa pre-emenda"; o resto da campanha a ignorava (12 clones relabelados como pos-emenda
# satisfaziam a familia H3e2, k=1, sem uma missao nova). Terceira rodada com o mesmo padrao (#122 r3, #117, #130): as invariantes abaixo valem em TODA
# condicao e dos DOIS lados da vigencia; cada uma tem teste por porta, e a fabricacao do orquestrador esta entre eles.
CLONE_POS = "2026-12-05T10:00:00-03:00"          # pos-vigencia
DOZE_PRE_EMENDA = sorted(ar.VARREDURA_PRE_EMENDA_C02)
ARQUIVOS_DO_PLANO = ("plano_c02.csv", "resumo.csv", "runs.csv", "tabela.tex")


def _campanha_real(tmp: Path, extras: dict | None = None, substituir: dict | None = None, nome: str = "c02_deslizamento", origem: Path | None = None) -> Path:
    """Copia dos manifests REAIS da c02 (so o manifest) em `tmp`; `substituir` = {diretorio: manifest} sobrescreve, `extras` = {diretorio: manifest} acrescenta.
    `origem` (#137): por padrao a FIXTURE congelada (`RUNS_C02`, 74 manifests); so os testes do dado vivo passam `RUNS_C02_VIVO`."""
    camp = tmp / nome
    for m in sorted((origem or RUNS_C02).glob("run_*/manifest.json")):
        (camp / m.parent.name).mkdir(parents=True)
        shutil.copy(m, camp / m.parent.name / "manifest.json")
    for d, j in {**(substituir or {}), **(extras or {})}.items():
        (camp / d).mkdir(parents=True, exist_ok=True)
        (camp / d / "manifest.json").write_text(json.dumps(j), encoding="utf-8")
    return camp


def _clone_pos_emenda(nome: str, **topo) -> dict:
    """A fabricacao do orquestrador: o manifest real de `nome` (uma das 12) com `run` e `mission_id` MANTIDOS, `inicio` pos-vigencia e `grade_completa`."""
    j = _com(_manifest_real(nome), CLONE_POS, ar.REGRA_PARADA_GRADE_COMPLETA)
    j.update(topo)
    return j


@unittest.skipUnless((RUNS_C02 / "run_001_1" / "manifest.json").exists() and len(list(RUNS_C02.glob("run_*/manifest.json"))) >= 74,
                     "os 74 manifests da c02 ausentes neste checkout")
class Emenda2Rodada3_130(unittest.TestCase):
    """Rodada 3 da #130 (a segunda revisão independente reprovou a 2): identidade, rotulo e duplicata como POLITICA da campanha, nao como caso tapado."""

    REF_P_HOLM_H3 = 0.0009667431

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    def _val(self, j, nome_dir, protocolo="c02"):
        return ar.validar_protocolo_c02(j, protocolo, nome_dir)

    def _reprova(self, j, nome_dir, trecho):
        for protocolo in ("c02", None):          # estrito e pelo perfil do manifest dao o mesmo veredito
            prob, _ = self._val(j, nome_dir, protocolo)
            self.assertTrue(any(trecho in p for p in prob), (protocolo, trecho, prob))

    def _aceita(self, j, nome_dir):
        for protocolo in ("c02", None):
            self.assertEqual(self._val(j, nome_dir, protocolo), ([], []), protocolo)

    def _exporta(self, camp: Path, *flags: str, saida: str = "out") -> tuple[subprocess.CompletedProcess, Path]:
        destino = self.tmp / saida
        return rodar(str(camp), *flags, "--saida", str(destino), "--csv", "--latex"), destino

    def _sem_arquivos(self, destino: Path):
        for nome in ARQUIVOS_DO_PLANO:
            self.assertFalse((destino / nome).exists(), nome)

    # ---- invariante 1 e 2: a identidade vale em TODA condicao e nos dois lados da vigencia; `run` = diretorio, sempre ----
    def test_run_diferente_do_diretorio_reprova_em_toda_condicao_e_dos_dois_lados_da_vigencia(self):
        originais = {"varredura_fixa": "run_001_1", "hibrido": "run_002_1", "vlm_only": "run_003_1", "yolo_only": "run_004_1"}
        for cond, nome in originais.items():
            j = _manifest_real(nome)
            self.assertEqual(j["condicao"], cond)
            self._aceita(j, nome)
            for outro in ("run_101_1", "run_001_1_clone", "run_zzz"):
                with self.subTest(cond=cond, diretorio=outro):
                    self._reprova(j, outro, "difere do diretorio")
        pos = _com(_manifest_real("run_001_1"), CLONE_POS, ar.REGRA_PARADA_GRADE_COMPLETA, run="run_201_1", mission_id="0123456789ab")
        self._aceita(pos, "run_201_1")                                              # pos-emenda legitima: run = diretorio, mission_id proprio
        for outro in ("run_202_1", "run_201_1_clone"):
            self._reprova(pos, outro, "difere do diretorio")
        for ausente in (SEM_CAMPO, None, "", 7, ["run_201_1"]):                     # `run` ausente, nulo, vazio ou nao textual
            j = json.loads(json.dumps(pos))
            if ausente is SEM_CAMPO:
                del j["run"]
            else:
                j["run"] = ausente
            with self.subTest(run=ausente):
                self._reprova(j, "run_201_1", "run=")

    # ---- invariante 3: mission_id ausente, nulo, nao textual ou repetido reprova, em toda condicao ----
    def test_mission_id_ausente_nulo_ou_nao_textual_reprova_em_toda_condicao_e_dos_dois_lados(self):
        base = {"varredura_fixa": "run_001_1", "hibrido": "run_002_1", "vlm_only": "run_003_1", "yolo_only": "run_004_1"}
        invalidos = [SEM_CAMPO, None, "", "   ", 123, True, ["01baa8d9c18c"], {"id": "x"}]
        for cond, nome in base.items():
            for mid in invalidos:
                j = json.loads(json.dumps(_manifest_real(nome)))
                if mid is SEM_CAMPO:
                    del j["mission_id"]
                else:
                    j["mission_id"] = mid
                with self.subTest(cond=cond, mission_id=mid):
                    self._reprova(j, nome, "mission_id=")
        pos = _com(_manifest_real("run_001_1"), CLONE_POS, ar.REGRA_PARADA_GRADE_COMPLETA, run="run_201_1", mission_id="0123456789ab")
        for mid in invalidos:
            j = json.loads(json.dumps(pos))
            if mid is SEM_CAMPO:
                del j["mission_id"]
            else:
                j["mission_id"] = mid
            with self.subTest(pos_emenda=True, mission_id=mid):
                self._reprova(j, "run_201_1", "mission_id=")

    def test_mission_id_repetido_na_campanha_reprova_com_o_original_valido_ou_invalido_e_em_qualquer_condicao(self):
        orig = _manifest_real("run_002_1")                                           # hibrido valido
        infra = next(n for n in sorted(p.name for p in RUNS_C02.glob("run_*")) if _manifest_real(n)["valida"] is False)
        casos = {
            "copia_de_valida_com_run_novo": {"run_101_1": _com(orig, run="run_101_1")},                          # mesma missao, outro diretorio e `run`
            "copia_em_outra_condicao": {"run_102_1": _com(_manifest_real("run_004_1"), run="run_102_1", mission_id=orig["mission_id"])},
            "copia_de_invalida_por_infra": {"run_103_1": _com(_manifest_real(infra), run="run_103_1")},
        }
        for nome, extras in casos.items():
            camp = _campanha_real(self.tmp / nome, extras)
            mid = next(iter(extras.values()))["mission_id"]
            for flags in (("--protocolo", "c02"), ()):                                # estrito e modo perfil
                out = rodar(str(camp), "--validar", *flags)
                with self.subTest(caso=nome, flags=flags):
                    self.assertEqual(out.returncode, 1, out.stdout)
                    self.assertIn(f"mission_id='{mid}' repetido em", out.stdout)

    # ---- invariante 4: a identidade da lista fechada so existe nas 12 pre-emenda, nunca do outro lado da vigencia nem em outra condicao ----
    def test_as_12_sem_alteracao_seguem_aceitas_e_cada_uma_reprova_fora_do_seu_lugar(self):
        for nome in DOZE_PRE_EMENDA:
            real = _manifest_real(nome)
            self._aceita(real, nome)                                                  # no lugar: aceita
            with self.subTest(run=nome, lugar="pos-emenda no proprio diretorio (sobrescrita)"):
                self._reprova(_clone_pos_emenda(nome), nome, "identidade RESERVADA")
            with self.subTest(run=nome, lugar="pos-emenda em outro diretorio, run e mission_id mantidos"):
                self._reprova(_clone_pos_emenda(nome), nome + "_clone", "identidade RESERVADA")
                self._reprova(_clone_pos_emenda(nome), nome + "_clone", "difere do diretorio")
            with self.subTest(run=nome, lugar="pos-emenda em outro diretorio com run = diretorio, mission_id mantido"):
                self._reprova(_clone_pos_emenda(nome, run="run_900_1"), "run_900_1", "identidade RESERVADA")
            with self.subTest(run=nome, lugar="so o run reservado, mission_id novo"):
                self._reprova(_clone_pos_emenda(nome, mission_id="0123456789ab"), nome + "_clone", "identidade RESERVADA")
            with self.subTest(run=nome, lugar="pos-emenda, run novo, so o mission_id reservado"):
                self._reprova(_clone_pos_emenda(nome, run="run_900_1"), "run_900_1", "identidade RESERVADA")
            for cond, modo in (("yolo_only", "yolo_only"), ("hibrido", "hybrid"), ("vlm_only", "vlm_only")):
                with self.subTest(run=nome, lugar=f"outra condicao ({cond})"):
                    j = _com(real, condicao=cond)
                    j["config"]["perception_mode"] = modo
                    j["config"]["amostragem"].setdefault("vlm_model", ar.VLM_PRIMARIO_C02)
                    self._reprova(j, nome, "identidade RESERVADA")

    def test_identidade_reservada_pre_emenda_com_inicio_indeterminavel_ou_posterior_reprova(self):
        for nome in DOZE_PRE_EMENDA[:3]:
            for inicio in (SEM_CAMPO, None, "lixo", "2026-12-04T03:38:57", CLONE_POS, ar.EMENDA2_VIGENCIA):
                j = _com(_manifest_real(nome), inicio if inicio is not SEM_CAMPO else "x")
                if inicio is SEM_CAMPO:
                    del j["inicio"]
                with self.subTest(run=nome, inicio=inicio):
                    self._reprova(j, nome, "identidade RESERVADA")

    # ---- invariante 5: tipos conferidos (seed inteiro; "1" nao e 1) em todo campo que o pareamento usa ----
    def test_tipos_dos_campos_do_pareamento_reprovam_em_toda_condicao(self):
        base = {"varredura_fixa": "run_001_1", "hibrido": "run_002_1", "vlm_only": "run_003_1", "yolo_only": "run_004_1"}
        casos = [("seed", ("1", True, 1.0, None, [1], "")), ("valida", ("true", "false", 1, 0, None)), ("condicao", (["hibrido"], 7, None))]
        sub = [(("resultado", "sucesso"), ("true", 1, 0, None)), (("resultado", "t_primeira_verdadeira_s"), ("3.5", True, [1])),
               (("deteccao", "falsos_positivos"), ("0", True, 1.5e999, [0])), (("deteccao", "abstencoes"), ("0", False))]
        for cond, nome in base.items():
            real = _manifest_real(nome)
            for campo, valores in casos:
                for v in valores:
                    j = json.loads(json.dumps(real))
                    j[campo] = v
                    with self.subTest(cond=cond, campo=campo, valor=v):
                        for protocolo in ("c02", None):
                            prob, _ = self._val(j, nome, protocolo)
                            self.assertTrue(any(f"{campo}=" in p for p in prob), (protocolo, prob))
            for (g, h), valores in sub:
                for v in valores:
                    j = json.loads(json.dumps(real))
                    j.setdefault(g, {})[h] = v
                    with self.subTest(cond=cond, campo=f"{g}.{h}", valor=v):
                        for protocolo in ("c02", None):
                            prob, _ = self._val(j, nome, protocolo)
                            self.assertTrue(any(f"{g}.{h}=" in p for p in prob), (protocolo, prob))
        for cond, nome in base.items():
            if cond == "varredura_fixa":
                continue                                                              # o contador malformado da baseline tem regra propria (_validar_sem_vlm_c02)
            j = json.loads(json.dumps(_manifest_real(nome)))
            j["vlm"]["chamadas_visao"] = "5"
            with self.subTest(cond=cond, campo="vlm.chamadas_visao"):
                self._reprova(j, nome, "vlm.chamadas_visao=")

    def test_seed_textual_nao_esconde_a_copia_da_rede_de_duplicatas(self):
        """A reproducao (c) do parecer: `seed="1"` (texto) numa copia de `run_001_1` rotulada `yolo_only` inflava `resumo.csv` para n=13."""
        copia = _com(_manifest_real("run_001_1"), CLONE_POS, ar.REGRA_PARADA_GRADE_COMPLETA, run="run_101_1", mission_id="0123456789ab",
                     condicao="yolo_only", seed="1")
        copia["config"]["amostragem"]["vlm_model"] = ar.VLM_PRIMARIO_C02
        camp = _campanha_real(self.tmp, {"run_101_1": copia})
        out = rodar(str(camp), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("seed='1' (str): esperado inteiro", out.stdout)

    # ---- invariante 6: duplicata bloqueia a validacao estrita, o modo perfil E a exportacao ----
    def _duplicata_valida(self, **topo) -> dict:
        """Run valida que repete (seed 1, hibrido), com identidade PROPRIA (a copia crua cai na identidade): so a duplicata e o problema."""
        return {"run_101_1": _com(_manifest_real("run_002_1"), run="run_101_1", mission_id="0123456789ab", **topo)}

    def test_duplicata_reprova_no_estrito_no_modo_perfil_e_nao_exporta_nada(self):
        camp = _campanha_real(self.tmp / "c", self._duplicata_valida())
        for flags in (("--protocolo", "c02"), ()):
            out = rodar(str(camp), "--validar", *flags)
            with self.subTest(validar=flags):
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn("2 runs validas para seed=1, condicao='hibrido'", out.stdout)
        for i, flags in enumerate((("--protocolo", "c02"), ())):     # exportacao SEM `--validar`: antes saia rc=0 e gravava o plano com 11 pares
            out, destino = self._exporta(camp, *flags, saida=f"out{i}")
            with self.subTest(exportar=flags):
                self.assertEqual(out.returncode, 1, out.stdout + out.stderr)
                self.assertIn("BLOQUEADA", out.stdout)
                self._sem_arquivos(destino)
                self.assertFalse(destino.exists() and any(destino.iterdir()))
        out = rodar(str(camp), "--protocolo", "c02")                 # nem na tela: um plano de campanha reprovada nao e para ler
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertNotIn("PLANO PRE-REGISTRADO", out.stdout)

    def test_duplicata_nao_se_esconde_atras_de_backend_trocado_nem_de_seed_textual(self):
        fallback = {"vlm": {**_manifest_real("run_002_1")["vlm"], "backend_trocado": True, "backend_usado": "fallback_0"}}
        camp = _campanha_real(self.tmp / "fb", self._duplicata_valida(**fallback))
        out = rodar(str(camp), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("2 runs validas para seed=1, condicao='hibrido'", out.stdout)    # a chave nao separa [fallback]: `tem_run_valida` conta a run com fallback
        camp = _campanha_real(self.tmp / "txt", self._duplicata_valida(seed="1"))
        out = rodar(str(camp), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("seed='1' (str): esperado inteiro", out.stdout)

    def test_a_invalida_por_infra_repetida_nao_e_duplicata_e_a_campanha_segue_exportando(self):
        infra = _com(_manifest_real("run_002_1"), run="run_101_1", mission_id="0123456789ab", valida=False, motivo_invalida="infra: vlm indisponivel (http_429)")
        camp = _campanha_real(self.tmp / "c", {"run_101_1": infra})
        out, destino = self._exporta(camp, "--protocolo", "c02")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        for nome in ARQUIVOS_DO_PLANO:
            self.assertTrue((destino / nome).exists(), nome)

    # ---- invariante 7: a fabricacao do orquestrador (12 clones relabelados) reprova; sem eles tudo segue como estava ----
    def _plano_csv(self, destino: Path) -> dict[str, dict]:
        with (destino / "plano_c02.csv").open(newline="", encoding="utf-8") as f:
            return {l["id"]: l for l in csv.DictReader(f)}

    def test_os_12_clones_pos_emenda_com_run_e_mission_id_da_lista_fechada_reprovam_em_toda_porta(self):
        clones = {f"{nome}_clone": _clone_pos_emenda(nome) for nome in DOZE_PRE_EMENDA}
        self.assertEqual(len(clones), 12)
        camp = _campanha_real(self.tmp / "fab", clones)
        for flags in (("--protocolo", "c02"), ()):                                    # `--validar` estrito e pelo perfil
            out = rodar(str(camp), "--validar", *flags)
            with self.subTest(validar=flags):
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn("validacao: FALHOU", out.stdout)
                for nome in DOZE_PRE_EMENDA:
                    self.assertIn(f"{nome}_clone: c02: run='{nome}' difere do diretorio '{nome}_clone'", out.stdout)
                    self.assertIn(f"{nome}_clone: c02: identidade RESERVADA", out.stdout)
                    self.assertIn(f"mission_id='{ar.VARREDURA_PRE_EMENDA_C02[nome]}' repetido em ['{nome}', '{nome}_clone']", out.stdout)
        for i, flags in enumerate((("--protocolo", "c02"), ())):                       # exportacao sem `--validar`: nada de H3e2 com 12 pares
            out, destino = self._exporta(camp, *flags, saida=f"exp{i}")
            with self.subTest(exportar=flags):
                self.assertEqual(out.returncode, 1, out.stdout)
                self._sem_arquivos(destino)
        # a mesma fabricacao com `run` = diretorio (so o mission_id da lista fechada mantido): a identidade reservada a pega do mesmo jeito
        so_mid = {f"{nome}_clone": _clone_pos_emenda(nome, run=f"{nome}_clone") for nome in DOZE_PRE_EMENDA}
        out = rodar(str(_campanha_real(self.tmp / "fab2", so_mid)), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertEqual(out.stdout.count("identidade RESERVADA"), 12)

    def test_sem_os_clones_varredura_fixa_segue_12_h3_com_12_pares_e_p_holm_0_000967(self):
        camp = _campanha_real(self.tmp / "ref")
        out, destino = self._exporta(camp, "--protocolo", "c02")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        plano = self._plano_csv(destino)
        self.assertNotIn("H3e2", plano)
        self.assertEqual(len(plano), ar.K_FAMILIA_C02 + ar.N_EXPLORATORIOS_C02)       # 11 linhas
        self.assertEqual((plano["H3"]["n_pares"], plano["H3"]["k_familia"]), ("12", "4"))
        runs, problemas, _ = ar.carregar(camp, "c02")                                  # o CSV arredonda o p (0.001); o numero exato vem do plano
        self.assertEqual(problemas, [])
        h3 = contraste(ar.plano_c02(runs), "H3")
        self.assertEqual((h3["n_pares"], h3["base"]), (12, "varredura_fixa"))
        self.assertAlmostEqual(h3["p_holm"], self.REF_P_HOLM_H3, places=9)
        with (destino / "runs.csv").open(newline="", encoding="utf-8") as f:
            self.assertEqual(sum(1 for r in csv.DictReader(f) if r["condicao"] == "varredura_fixa"), 12)

    def test_sobrescrever_uma_das_12_como_pos_emenda_nao_move_o_h3_de_12_para_11_pares(self):
        camp = _campanha_real(self.tmp / "ov", substituir={"run_001_1": _clone_pos_emenda("run_001_1")})
        out = rodar(str(camp), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("run_001_1: c02: identidade RESERVADA", out.stdout)
        out, destino = self._exporta(camp, "--protocolo", "c02")
        self.assertEqual(out.returncode, 1, out.stdout)
        self._sem_arquivos(destino)

    def test_run_pos_emenda_legitima_com_identidade_propria_continua_aceita(self):
        """A trava nao pode barrar a campanha verdadeira: uma `varredura_fixa` pos-emenda com `run` = diretorio, `mission_id` proprio e `grade_completa`."""
        nova = _com(_manifest_real("run_001_1"), CLONE_POS, ar.REGRA_PARADA_GRADE_COMPLETA, run="run_201_1", mission_id="0123456789ab")
        camp = _campanha_real(self.tmp / "ok", {"run_201_1": nova})
        for flags in (("--protocolo", "c02"), ()):
            out = rodar(str(camp), "--validar", *flags)
            self.assertEqual(out.returncode, 0, out.stdout)
        out, destino = self._exporta(camp, "--protocolo", "c02")
        self.assertEqual(out.returncode, 0, out.stdout)                                # 1 pos-emenda: H3e2 insuficiente (n < 6), nada mais muda
        self.assertEqual(self._plano_csv(destino)["H3"]["n_pares"], "12")

    # ---- a rede nao depende de `--validar`: toda porta de entrada passa por `carregar` com o diretorio ----
    def test_os_dados_reais_seguem_sem_problema_nas_duas_rotas(self):
        # #137: sobre a fixture congelada (74); o dado vivo (86 hoje) e validado em `DadosVivosC02_137`, com a contagem derivada.
        runs, problemas, avisos = ar.carregar(RUNS_C02, "c02")
        self.assertEqual((len(runs), problemas), (74, []))
        runs, problemas, _ = ar.carregar(RUNS_C02)
        self.assertEqual((len(runs), problemas), (74, []))


# ---------------------------------------------------------------- Emenda 2, rodada 3 (#130): H3e2 so no bloco proprio (k=1)
class SaidaTextualH3e2_130(unittest.TestCase):
    """O stdout nao pode sugerir que H3e2 esta no Holm de k=4: bloco proprio, rotulado k=1, impresso uma vez."""

    def _texto(self, ok=range(1, 5)):
        base = bloco_c02(varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})
        return ar.formatar_plano_c02(ar.plano_c02(base + _pos_e2(range(1, 13), {s_: True for s_ in ok})))

    def test_h3e2_nao_aparece_no_bloco_do_k4_e_so_uma_vez(self):
        t = self._texto()
        k4 = t.split("-- FAMILIA CONFIRMATORIA (Holm fechada, k=4")[1].split("-- FAMILIA EXPLORATORIA")[0]
        self.assertNotIn("H3e2", k4)
        self.assertNotIn("H3e2 (H3e2)", t)
        self.assertEqual(t.count("H3e2: SUPORTADA"), 1)
        self.assertEqual(t.count("[H3e2]"), 1)
        proprio = t.split("-- FAMILIA CONFIRMATORIA PROPRIA DA EMENDA 2")[1]
        self.assertIn("(k=1", t.split("-- FAMILIA CONFIRMATORIA PROPRIA DA EMENDA 2")[1].split("\n")[0] or "(k=1")
        self.assertIn("H3e2: SUPORTADA", proprio)
        self.assertIn("familia propria (k=1", proprio)
        for h in ("H1", "H2", "H3"):                                                   # a lista do k=4 segue com as tres hipoteses congeladas
            self.assertIn(f"  {h} (", k4)

    def test_o_bloco_do_k4_e_identico_com_e_sem_run_pos_emenda(self):
        sem = ar.formatar_plano_c02(ar.plano_c02(bloco_c02(varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})))
        com = self._texto()

        def k4(t: str) -> str:
            return t.split("-- FAMILIA CONFIRMATORIA (Holm fechada, k=4")[1].split("-- FAMILIA EXPLORATORIA")[0]

        self.assertEqual(k4(com), k4(sem))                                             # p bruto, p Holm, hipoteses e resolucao do k=4: byte a byte
        self.assertNotIn("EMENDA 2", sem)                                              # sem run pos-emenda o texto nao ganha bloco nenhum


# ---------------------------------------------------------------- Emenda 2, rodada 4 (#130): a grade da baseline e os pontos percorridos chegam ao manifest
def _pos_e2_com_pontos(percorridos: dict) -> list[dict]:
    """`varredura_fixa` pos-emenda sinteticas com `percorridos[seed]` pontos da grade no manifest (None = campo ausente), ja rotuladas `[emenda2]`."""
    out = []
    for s_, n in sorted(percorridos.items()):
        r = _varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=s_, dir_=f"run_pos_{s_:03d}", grade=None if n is None else grade_baseline(n))
        r["resultado"].update(sucesso=False)
        out.append(r)
    return ar.separar_emenda2(out)[0]


class GradeBaselineRodada4_130(unittest.TestCase):
    """Rodada 4 da #130: `config.amostragem.baseline_grade` (alturas, passo de yaw, total de pontos e pontos percorridos). Sem ele o artigo nao tem de onde tirar
    "quantos dos 24 pontos couberam no orcamento de 600 s" e um manifest forjado (run = diretorio, mission_id novo, inicio pos-vigencia) e indistinguivel de uma
    missao nova. O validador o EXIGE da pos-emenda e o confere contra a grade declarada; as 12 pre-emenda (que nasceram sem o campo) seguem validas."""

    def _val(self, j, nome_dir="run_201_1", protocolo="c02"):
        """O que o `carregar` faz com cada manifest: `validar_aditivos` (tipos e coerencia, em toda campanha) + `validar_protocolo_c02` (o que a c02 exige)."""
        prob_a, _ = ar.validar_aditivos(j)                 # (os avisos do sintetico, ex.: sem ground_truth, nao interessam: so os problemas)
        prob_p, av_p = ar.validar_protocolo_c02(j, protocolo, nome_dir)
        return prob_a + prob_p, av_p

    def _nova(self, **kw):
        return _varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=1, dir_="run_201_1", **kw)

    def _limpa(self, r):
        return {k: v for k, v in r.items() if not k.startswith("_")}

    def _reprova(self, r, trecho):
        for protocolo in ("c02", None):          # estrito e pelo perfil do manifest dao o mesmo veredito
            prob, _ = self._val(self._limpa(r), protocolo=protocolo)
            self.assertTrue(any(trecho in p for p in prob), (protocolo, trecho, prob))

    def _aceita(self, r):
        for protocolo in ("c02", None):
            self.assertEqual(self._val(self._limpa(r), protocolo=protocolo), ([], []), protocolo)

    # ---- porta 1: pos-emenda SEM o campo reprova ----
    def test_pos_emenda_sem_o_campo_reprova(self):
        self._aceita(self._nova())                                              # contraprova: com o campo, aceita
        for grade in (None,):
            self._reprova(self._nova(grade=grade), "sem config.amostragem.baseline_grade")
        r = self._nova()
        r["config"]["amostragem"]["baseline_grade"] = None                      # chave presente e nula = ausente
        self._reprova(r, "sem config.amostragem.baseline_grade")

    # ---- porta 2: valor de pontos_percorridos que nao pode existir ----
    def test_pontos_percorridos_que_nao_e_inteiro_positivo_dentro_da_grade_reprova(self):
        casos = [(0, "pontos_percorridos=0 numa run valida"), (-1, "esperado inteiro >= 0"), (25, "maior que o total da grade (24)"),
                 (1000, "maior que o total da grade (24)"), (24.0, "esperado inteiro >= 0"), (1.5, "esperado inteiro >= 0"),
                 ("24", "esperado inteiro >= 0"), (True, "esperado inteiro >= 0"), ([24], "esperado inteiro >= 0"), (None, "pontos_percorridos ausente")]
        for valor, trecho in casos:
            with self.subTest(pontos_percorridos=valor):
                self._reprova(self._nova(grade=grade_baseline(valor)), trecho)
        for ok in (1, 2, 12, 23, 24):                                            # a faixa valida inteira
            with self.subTest(pontos_percorridos=ok):
                self._aceita(self._nova(grade=grade_baseline(ok)))
        r = self._nova()
        del r["config"]["amostragem"]["baseline_grade"]["pontos_percorridos"]   # a grade sem a chave dos percorridos
        self._reprova(r, "pontos_percorridos ausente numa run valida")

    # ---- porta 3: a grade declarada tem de ser coerente e ser a do protocolo ----
    def test_grade_declarada_incoerente_ou_diferente_do_protocolo_reprova(self):
        base = grade_baseline(10)
        casos = [({**base, "pontos": 23}, "incoerente com a grade declarada"),                         # 3 alturas x 8 yaws = 24, nao 23
                 ({**base, "yaw_step_deg": 30.0}, "incoerente com a grade declarada"),                 # 30 graus = 12 yaws x 3 = 36 != 24
                 ({**base, "alturas_m": [3.0, 6.0]}, "incoerente com a grade declarada"),
                 ({**base, "alturas_m": [3.0, 6.0], "pontos": 16}, "difere da grade do protocolo"),    # coerente, mas nao e a do §2
                 ({**base, "alturas_m": [2.0, 5.0, 8.0]}, "difere da grade do protocolo"),
                 ({**base, "yaw_step_deg": 90.0, "pontos": 12}, "difere da grade do protocolo"),
                 ({**base, "alturas_m": []}, "alturas_m: esperado lista nao vazia"),
                 ({**base, "alturas_m": "3,6,9"}, "alturas_m: esperado lista nao vazia"),
                 ({**base, "alturas_m": [3.0, -6.0, 9.0]}, "alturas_m: esperado lista nao vazia"),
                 ({**base, "yaw_step_deg": 0}, "yaw_step_deg: esperado numero"), ({**base, "yaw_step_deg": "45"}, "yaw_step_deg: esperado numero"),
                 ({**base, "pontos": "24"}, "pontos: esperado inteiro > 0"), ({**base, "pontos": 24.0}, "pontos: esperado inteiro > 0"),
                 ({**base, "pontos": 0}, "pontos: esperado inteiro > 0"), ({**base, "pontos": True}, "pontos: esperado inteiro > 0")]
        for g, trecho in casos:
            with self.subTest(grade=g):
                self._reprova(self._nova(grade=g), trecho)
        for nao_objeto in ("24", [24], 24):
            r = self._nova()
            r["config"]["amostragem"]["baseline_grade"] = nao_objeto
            with self.subTest(nao_objeto=nao_objeto):
                self._reprova(r, "baseline_grade: nao e objeto")

    def test_percorridos_acima_do_total_reprova_mesmo_com_a_grade_coerente_e_em_qualquer_campanha(self):
        """`validar_aditivos` (valido em toda campanha, nao so na c02) confere o valor contra a grade que o proprio manifest declara."""
        j = self._limpa(self._nova(grade={**grade_baseline(30), "pontos": 24}))
        prob, _ = ar.validar_aditivos(j)
        self.assertTrue(any("pontos_percorridos=30 maior que o total da grade (24)" in p for p in prob), prob)
        j = self._limpa(self._nova(grade=grade_baseline(24)))
        self.assertEqual(ar.validar_aditivos(j)[0], [])

    # ---- porta 4: as 12 pre-emenda nao tem o campo e seguem validas; o campo so e dispensado a elas ----
    @unittest.skipUnless((RUNS_C02 / "run_001_1" / "manifest.json").exists(), "manifests da c02 ausentes neste checkout")
    def test_as_12_pre_emenda_sem_o_campo_seguem_aceitas_e_a_ausencia_fora_delas_reprova(self):
        for nome in DOZE_PRE_EMENDA:
            j = _manifest_real(nome)
            self.assertNotIn("baseline_grade", j.get("config", {}).get("amostragem", {}) or {}, nome)       # o campo nao existia
            for protocolo in ("c02", None):
                self.assertEqual(self._val(j, nome, protocolo), ([], []), (nome, protocolo))
        # clone da run pre-emenda rotulado pos-emenda (inicio pos-vigencia + grade_completa) com identidade PROPRIA e SEM o campo: reprova so por ele
        clone = _com(_manifest_real("run_001_1"), CLONE_POS, ar.REGRA_PARADA_GRADE_COMPLETA, grade=None, run="run_201_1", mission_id="0123456789ab")
        for protocolo in ("c02", None):
            prob, _ = self._val(clone, "run_201_1", protocolo)
            self.assertEqual(len(prob), 1, prob)
            self.assertIn("sem config.amostragem.baseline_grade", prob[0])
        self.assertEqual(self._val(_com(clone, regra=ar.REGRA_PARADA_GRADE_COMPLETA, grade=grade_baseline(24)), "run_201_1"), ([], []))       # com o campo (e identidade propria), aceita
        # a regra pre-emenda FORA das 12 (campo ausente, run nova antes da vigencia) segue reprovando pela identidade, como na rodada 2
        fora = _com(_manifest_real("run_001_1"), PRE_EMENDA, SEM_CAMPO, run="run_101_1", mission_id="0123456789ab")
        prob, _ = self._val(fora, "run_101_1")
        self.assertTrue(any("FORA das 12 runs pre-emenda declaradas" in p for p in prob), prob)
        # uma das 12 que carregue um campo CORROMPIDO nao passa: o campo e dispensado, nao ignorado
        corrompida = _com(_manifest_real("run_001_1"), regra=SEM_CAMPO, grade=grade_baseline(99))
        prob, _ = self._val(corrompida, "run_001_1")
        self.assertTrue(any("maior que o total da grade" in p for p in prob), prob)

    @unittest.skipUnless((RUNS_C02 / "run_001_1" / "manifest.json").exists() and len(list(RUNS_C02.glob("run_*/manifest.json"))) >= 74,
                         "os 74 manifests da c02 ausentes neste checkout")
    def test_clones_pos_emenda_sem_o_campo_reprovam_a_campanha_e_a_exportacao_com_identidade_propria(self):
        """A fabricacao sofisticada: 12 clones com `run` = diretorio, `mission_id` novo, `inicio` pos-vigencia e `grade_completa`, SEM o campo da grade. Passava a
        validacao (rodada 3 so conferia a identidade) e dava H3e2 'SUPORTADA' com 12 pares; agora cada um reprova e a exportacao e bloqueada."""
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        clones = {f"run_3{i:02d}_1": _com(_manifest_real(nome), CLONE_POS, ar.REGRA_PARADA_GRADE_COMPLETA, grade=None, run=f"run_3{i:02d}_1",
                                          mission_id=_mission_id(f"clone{i}"))
                  for i, nome in enumerate(DOZE_PRE_EMENDA)}
        camp = _campanha_real(tmp / "fab", clones)
        for flags in (("--protocolo", "c02"), ()):
            out = rodar(str(camp), "--validar", *flags)
            with self.subTest(validar=flags):
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn("validacao: FALHOU", out.stdout)
                self.assertEqual(out.stdout.count("sem config.amostragem.baseline_grade"), 12, out.stdout)
        destino = tmp / "exp"
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(destino), "--csv", "--latex")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("BLOQUEADA", out.stdout)
        self.assertFalse(destino.exists() and any(destino.iterdir()))
        # contraprova: os mesmos 12 clones COM a grade coerente passam a validacao (a identidade agora e propria): o campo e a porta, nao o unico trinco
        com_grade = {d: _com(j, regra=ar.REGRA_PARADA_GRADE_COMPLETA, grade=grade_baseline(24)) for d, j in clones.items()}
        out = rodar(str(_campanha_real(tmp / "com_grade", com_grade)), "--validar", "--protocolo", "c02")
        self.assertEqual(out.returncode, 0, out.stdout)

    # ---- porta 5: outras condicoes nao carregam grade; run invalida nao trava a campanha ----
    def test_grade_em_manifest_de_outra_condicao_reprova(self):
        for cond in ("hibrido", "yolo_only", "vlm_only"):
            r = run_c02(cond, 1)
            r.setdefault("config", {}).setdefault("amostragem", {})["baseline_grade"] = grade_baseline(24)
            with self.subTest(cond=cond):
                prob, _ = ar.validar_protocolo_c02(self._limpa(r), "c02", r["_dir"])
                self.assertTrue(any("baseline_grade numa run rotulada" in p and "so da varredura_fixa" in p for p in prob), prob)

    def test_run_invalida_sem_campo_ou_com_zero_ponto_nao_trava_a_campanha_mas_valor_incoerente_sim(self):
        """A run `valida: false` (infra) nao entra na analise: zero ponto (a decolagem que falhou) ou o campo ausente (missao sem `finished`) e o esperado. O que vier
        no campo, porem, tem de ser coerente: 25 de 24 e forja ou bug em qualquer run. ATENCAO (rodada 5): este manifest e FORJADO; ele testa o validador contra a
        entrada, nao afirma o que o gravador escreve. Que o gravador real escreve `valida=false` na falha de decolagem e na queda sem `finished` esta provado em
        `npl-drone-tracking/tests/test_campanha_caminho_real_130.py` (baseline -> `RunRecorderCore` -> disco -> este agregador -> `campanha.sh --retomar`)."""
        for grade in (None, grade_baseline(0)):
            with self.subTest(grade=grade):
                r = self._nova(grade=grade)
                r.update(valida=False, motivo_invalida="infra: decolagem falhou")
                self._aceita(r)
        r = self._nova(grade=grade_baseline(25))
        r.update(valida=False, motivo_invalida="infra: decolagem falhou")
        self._reprova(r, "maior que o total da grade")

    # ---- o que o agregador reporta: por missao e em resumo ----
    def test_resumo_grade_baseline_conta_so_validas_da_condicao_pos_emenda(self):
        runs = _pos_e2_com_pontos({1: 24, 2: 24, 3: 17, 4: 9, 5: None})
        runs.append({**_pos_e2_com_pontos({6: 3})[0], "valida": False})                        # invalida: fora da medida
        runs += bloco_c02(seeds=[1], conds=("hibrido",))                                          # outra condicao: fora
        g = ar.resumo_grade_baseline(runs)
        self.assertEqual((g["n"], g["total"], g["min"], g["mediana"], g["max"], g["completas"]), (5, 24, 9, 20.5, 24, 2))
        self.assertEqual(g["por_missao"], {"run_pos_001": 24, "run_pos_002": 24, "run_pos_003": 17, "run_pos_004": 9})
        self.assertEqual(g["sem_campo"], ["run_pos_005"])
        vazio = ar.resumo_grade_baseline(bloco_c02(seeds=[1]))
        self.assertEqual((vazio["n"], vazio["por_missao"], vazio["total"], vazio["mediana"]), (0, {}, None, None))

    def test_plano_traz_a_medida_por_missao_e_em_resumo_so_com_run_pos_emenda(self):
        base = bloco_c02(varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})
        sem = ar.formatar_plano_c02(ar.plano_c02(base))
        self.assertNotIn("grade da baseline", sem)                                              # sem run pos-emenda o relatorio e o de antes
        self.assertNotIn("grade_e2", ar.plano_c02(base))
        pos = _pos_e2_com_pontos({s_: (24 if s_ <= 5 else 10 + s_) for s_ in range(1, 13)})
        texto = ar.formatar_plano_c02(ar.plano_c02(base + pos))
        bloco = texto.split("grade da baseline pos-Emenda 2")[1]
        self.assertIn("12 run(s) valida(s)", bloco)
        self.assertIn("pontos percorridos/24: min 16, mediana 21.5, max 24; grade completa em 5 de 12", bloco)
        self.assertIn("run_pos_001=24", bloco)
        self.assertIn("run_pos_012=22", bloco)
        self.assertIn("substitui a estimativa de ~78 s", texto)
        self.assertLess(texto.index("FAMILIA CONFIRMATORIA PROPRIA DA EMENDA 2"), texto.index("grade da baseline pos-Emenda 2"))

    def test_csv_ganha_a_coluna_e_a_linha_do_resumo_so_com_o_campo(self):
        base = bloco_c02(varredura_fixa=lambda s_: {"sucesso": False, "verdadeira": None})
        casos = {"sem": base, "com": base + _pos_e2_com_pontos({s_: 24 - s_ for s_ in range(1, 13)})}
        saidas = {}
        for nome, runs in casos.items():
            tmp = Path(tempfile.mkdtemp())
            self.addCleanup(shutil.rmtree, tmp, True)
            camp = tmp / "c02_sintetica"
            for r in runs:
                d = camp / r["_dir"]
                d.mkdir(parents=True)
                j = {k: v for k, v in r.items() if not k.startswith("_")}
                j["campanha"] = "c02_sintetica"
                if j["condicao"].endswith(ar.SUFIXO_EMENDA2):
                    j["condicao"] = "varredura_fixa"                                            # o manifest real traz `varredura_fixa`; o rotulo e do agregador
                (d / "manifest.json").write_text(json.dumps(j), encoding="utf-8")
            saida = tmp / "out"
            out = rodar(str(camp), "--protocolo", "c02", "--saida", str(saida), "--csv")
            self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
            saidas[nome] = (out, saida)
        with (saidas["sem"][1] / "runs.csv").open(newline="", encoding="utf-8") as f:
            self.assertNotIn("grade_pontos_percorridos", next(csv.reader(f)))                  # sem o campo, o runs.csv nao muda
        self.assertNotIn("grade_pontos_percorridos", (saidas["sem"][1] / "resumo.csv").read_text(encoding="utf-8"))
        with (saidas["com"][1] / "runs.csv").open(newline="", encoding="utf-8") as f:
            linhas = {l["run"]: l for l in csv.DictReader(f)}
        self.assertEqual(linhas["run_pos_001"]["grade_pontos_percorridos"], "23")
        self.assertEqual(linhas["run_pos_012"]["grade_pontos_percorridos"], "12")
        self.assertEqual(linhas["run_001_hibrido"]["grade_pontos_percorridos"], "")              # as outras condicoes: coluna vazia
        with (saidas["com"][1] / "resumo.csv").open(newline="", encoding="utf-8") as f:
            linha = next(l for l in csv.DictReader(f) if l["condicao"] == "varredura_fixa[emenda2]" and l["metrica"] == "grade_pontos_percorridos")
        self.assertEqual((linha["n_metrica"], float(linha["media"]), float(linha["mediana"])), ("12", 17.5, 17.5))
        self.assertIn("grade_pontos_percorridos", saidas["com"][0].stdout)
        self.assertIn("grade da baseline pos-Emenda 2", saidas["com"][0].stdout)


# ---------------------------------------------------------------- Emenda 2, rodada 5 (#130): os caminhos de falha da coleta
# O gravador REAL (tracking: `RunRecorderCore`) escreve, para uma baseline que cai sem `finished` (kill, crash, `timeout 1800`), `valida=false`, `baseline_grade` SEM
# `pontos_percorridos` (nunca inventa 0), `termino=erro` e o bloco `vlm` com `telemetria_ausente=true` e os contadores `null`. A fixture abaixo e essa forma, copiada do
# que o gravador escreve (a prova de que e ELE quem a escreve esta em `npl-drone-tracking/tests/test_campanha_caminho_real_130.py`, que passa por
# baseline -> gravador -> disco -> este agregador). Aqui a fixture e usada para o que fixture serve: o validador contra entrada, inclusive hostil.
VLM_DA_QUEDA = {"chamadas": None, "latencias_ms": [], "chamadas_planejamento": None, "chamadas_visao": None, "latencias_planejamento_ms": [],
                "latencias_visao_ms": [], "erros": {}, "telemetria_ausente": True, "backend_trocado": None, "backend_usado": None, "modelos_usados": [],
                "trocas_chave": None, "trocas_backend": None, "chaves_usadas": [], "erros_por_chave": {}, "eventos_pool": []}
GRADE_DA_QUEDA = {k: v for k, v in grade_baseline().items() if k != "pontos_percorridos"}      # a grade declarada no `started`; nada de pontos percorridos


def _queda_sem_finished(base: dict, run: str = "run_075_1", **topo) -> dict:
    """A `varredura_fixa` pos-emenda que o gravador fecha por `shutdown()` (sem `finished`): invalida, sem telemetria do VLM, sem pontos percorridos."""
    j = _com(base, CLONE_POS, ar.REGRA_PARADA_GRADE_COMPLETA, grade=GRADE_DA_QUEDA, run=run, mission_id=_mission_id(run), valida=False,
             motivo_invalida="recorder encerrado antes de finished; sequencia: sem mission_stats (telemetria de VLM/setpoints ausente)")
    j["resultado"] = {**j["resultado"], "termino": "erro", "sucesso": False}
    j["vlm"] = json.loads(json.dumps(VLM_DA_QUEDA))
    j.update(topo)
    return j


class VlmDaRunInvalidaRodada5_130(unittest.TestCase):
    """Grave 2 da revisao da rodada 4: `_validar_sem_vlm_c02` nao isentava `valida: false` de AUSENCIA de telemetria, e uma unica queda sem `finished` bloqueava a
    exportacao da campanha inteira. O principio e o da grade (rodada 4): run que nao entra na analise nao precisa provar telemetria; valor incoerente e evidencia
    de uso do VLM continuam reprovando, inclusive nela."""

    def _run(self, **vlm):
        r = _varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=1, dir_="run_201_1", grade=GRADE_DA_QUEDA)
        r.update(valida=False, motivo_invalida="recorder encerrado antes de finished; sequencia: sem mission_stats (telemetria de VLM/setpoints ausente)")
        r["resultado"] = {**r["resultado"], "termino": "erro", "sucesso": False}
        r["vlm"] = {**json.loads(json.dumps(VLM_DA_QUEDA)), **vlm}
        return {k: v for k, v in r.items() if not k.startswith("_")}

    def _val(self, j, protocolo="c02"):
        prob_a, _ = ar.validar_aditivos(j)
        prob_p, av_p = ar.validar_protocolo_c02(j, protocolo, "run_201_1")
        return prob_a + prob_p, av_p

    def test_queda_sem_finished_e_aceita_no_estrito_e_pelo_perfil(self):
        for protocolo in ("c02", None):
            with self.subTest(protocolo=protocolo):
                self.assertEqual(self._val(self._run(), protocolo), ([], []))

    def test_run_invalida_sem_bloco_vlm_e_aceita_mas_valida_sem_bloco_reprova(self):
        j = self._run()
        del j["vlm"]
        self.assertEqual(self._val(j), ([], []))
        j["vlm"] = None
        self.assertEqual(self._val(j), ([], []))
        j.update(valida=True, motivo_invalida="")                       # contraprova: a mesma ausencia numa run VALIDA continua reprovando
        prob, _ = self._val(j)
        self.assertTrue(any("bloco vlm ausente" in p for p in prob), prob)

    def test_a_mesma_ausencia_numa_run_valida_continua_reprovando(self):
        """O que a rodada 5 NAO afrouxa: telemetria ausente, contador nulo e bloco vlm vazio numa `varredura_fixa` VALIDA (entra na analise)."""
        for vlm in (VLM_DA_QUEDA, {}, {"chamadas": None}, {"telemetria_ausente": True, "chamadas": 0, "chamadas_planejamento": 0, "chamadas_visao": 0}):
            j = self._run()
            j.update(valida=True, motivo_invalida="")
            j["vlm"] = json.loads(json.dumps(vlm))
            with self.subTest(vlm=vlm):
                prob, _ = self._val(j)
                self.assertTrue(any("numa varredura_fixa" in p and "nao e verificavel" in p or "contador nao verificavel" in p for p in prob), prob)

    def test_valor_incoerente_no_vlm_reprova_inclusive_em_run_invalida(self):
        casos = {
            "contador textual": {"chamadas": "0"}, "contador booleano": {"chamadas_planejamento": True}, "contador float": {"chamadas_visao": 0.0},
            "contador negativo": {"chamadas": -1}, "contador lista": {"chamadas": [0]}, "contador objeto": {"chamadas_visao": {}},
            "telemetria_ausente textual": {"telemetria_ausente": "sim"}, "telemetria_ausente numerica": {"telemetria_ausente": 1},
        }
        for nome, vlm in casos.items():
            with self.subTest(nome):
                prob, _ = self._val(self._run(**vlm))
                self.assertTrue(any("c02:" in p and "vlm." in p for p in prob), prob)
        j = self._run()
        j["vlm"] = [0]                                                  # bloco vlm que nao e objeto: incoerente, nao ausente
        prob, _ = self._val(j)
        self.assertTrue(any("bloco vlm ausente" in p for p in prob), prob)

    def test_evidencia_de_uso_do_vlm_reprova_em_run_invalida(self):
        for campo in ar.CAMPOS_USO_VLM:
            with self.subTest(campo=campo):
                prob, _ = self._val(self._run(**{campo: 3 if campo.startswith("chamadas") else ["gemini-2.5-flash"]}))
                self.assertTrue(any("uso do VLM" in p for p in prob), prob)

    def test_run_invalida_com_contadores_validos_e_telemetria_ausente_tambem_passa(self):
        """Contadores 0 com `telemetria_ausente=true` (reconstrucao sem `mission_stats`): ausencia, nao incoerencia (nenhum uso, nenhum valor malformado)."""
        self.assertEqual(self._val(self._run(chamadas=0, chamadas_planejamento=0, chamadas_visao=0)), ([], []))


@unittest.skipUnless((RUNS_C02 / "run_001_1" / "manifest.json").exists() and len(list(RUNS_C02.glob("run_*/manifest.json"))) >= 74,
                     "os 74 manifests da c02 ausentes neste checkout")
class QuedaSemFinishedCliRodada5_130(unittest.TestCase):
    """A campanha REAL da c02 (74 manifests) mais UMA `varredura_fixa` que caiu sem `finished`: a exportacao nao pode ser bloqueada por ela."""

    def _tmp(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        return tmp

    def test_a_campanha_com_uma_queda_valida_e_exporta_os_mesmos_numeros(self):
        tmp = self._tmp()
        ref = rodar(str(_campanha_real(tmp / "ref")), "--protocolo", "c02", "--saida", str(tmp / "out_ref"), "--csv")
        self.assertEqual(ref.returncode, 0, ref.stdout)
        camp = _campanha_real(tmp / "queda", extras={"run_075_1": _queda_sem_finished(_manifest_real("run_001_1"))})
        for flags in (("--protocolo", "c02"), ()):
            val = rodar(str(camp), "--validar", *flags)
            with self.subTest(validar=flags):
                self.assertEqual(val.returncode, 0, val.stdout)
                self.assertIn("validacao: OK", val.stdout)
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(tmp / "out"), "--csv")
        self.assertEqual(out.returncode, 0, out.stdout)
        self.assertNotIn("BLOQUEADA", out.stdout)
        # a run descartada nao move nenhum numero do plano pre-registrado
        self.assertEqual((tmp / "out" / "plano_c02.csv").read_bytes(), (tmp / "out_ref" / "plano_c02.csv").read_bytes())
        linhas = (tmp / "out" / "resumo.csv").read_text(encoding="utf-8").splitlines()
        ref = (tmp / "out_ref" / "resumo.csv").read_text(encoding="utf-8").splitlines()
        extra = [l for l in linhas if l not in ref]
        self.assertEqual([l.split(",")[:3] for l in extra], [["varredura_fixa[emenda2]", "0", "0"]], extra)     # a unica diferenca: o grupo pos-emenda, com 0 runs validas
        self.assertEqual([l for l in linhas if l not in extra], ref)

    def test_a_queda_com_valor_incoerente_no_vlm_bloqueia_a_exportacao(self):
        tmp = self._tmp()
        for nome, vlm in (("contador_textual", {"chamadas": "0"}), ("uso", {"chamadas_visao": 4}), ("telemetria_textual", {"telemetria_ausente": "sim"})):
            run = _queda_sem_finished(_manifest_real("run_001_1"))
            run["vlm"].update(vlm)
            camp = _campanha_real(tmp / nome, extras={"run_075_1": run})
            val = rodar(str(camp), "--validar", "--protocolo", "c02")
            with self.subTest(nome):
                self.assertEqual(val.returncode, 1, val.stdout)
                self.assertIn("validacao: FALHOU", val.stdout)
                out = rodar(str(camp), "--protocolo", "c02", "--saida", str(tmp / f"out_{nome}"), "--csv")
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn("BLOQUEADA", out.stdout)
                self.assertFalse((tmp / f"out_{nome}").exists() and any((tmp / f"out_{nome}").iterdir()))


class GradeRodada5_130(unittest.TestCase):
    """Menores 4 e 5 da revisao da rodada 4."""

    def test_alturas_repetidas_reprovam_em_qualquer_campanha(self):
        """Item 4: `[3, 3, 6, 9]` com `pontos=24` fechava a conta (`len(set)` x yaws) fora da c02 (na c02 ja reprovava por diferir da grade do protocolo)."""
        j = _varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=1, dir_="run_201_1")
        j = {k: v for k, v in j.items() if not k.startswith("_")}
        self.assertEqual(ar.validar_aditivos(j)[0], [])                     # contraprova: a grade do protocolo passa
        for alturas in ([3.0, 3.0, 6.0, 9.0], [3, 3.0, 6.0, 9.0], [9.0, 6.0, 6.0]):
            j["config"]["amostragem"]["baseline_grade"] = {"alturas_m": alturas, "yaw_step_deg": 45.0, "pontos": 24, "pontos_percorridos": 10}
            with self.subTest(alturas=alturas):
                prob = ar.validar_aditivos(j)[0]
                self.assertTrue(any("altura repetida" in p for p in prob), prob)

    def test_alturas_distintas_fora_de_ordem_seguem_validas_fora_da_c02(self):
        """A regra e a repeticao, nao a ordem (a ordem e o que o `GRADE_PROTOCOLO_C02` confere, na c02)."""
        j = {k: v for k, v in _varredura(POS_EMENDA, ar.REGRA_PARADA_GRADE_COMPLETA, seed=1, dir_="run_201_1").items() if not k.startswith("_")}
        j["config"]["amostragem"]["baseline_grade"] = {"alturas_m": [9.0, 3.0, 6.0], "yaw_step_deg": 45.0, "pontos": 24, "pontos_percorridos": 10}
        self.assertEqual(ar.validar_aditivos(j)[0], [])

    @unittest.skipUnless((RUNS_C02 / "run_001_1" / "manifest.json").exists(), "manifests da c02 ausentes neste checkout")
    def test_as_12_pre_emenda_nao_tem_o_campo_e_te_lo_reprova(self):
        """Item 5: `baseline_grade` valido (24/24) ou nulo injetado numa das 12 pre-emenda poluia `runs.csv` e `resumo.csv` da `varredura_fixa` sem tocar o plano."""
        for nome in DOZE_PRE_EMENDA:                                        # as 12 reais: nenhuma tem o campo, e todas passam
            with self.subTest(sem_o_campo=nome):
                self.assertEqual(ar.validar_protocolo_c02(_manifest_real(nome), "c02", nome), ([], []))
        for nome in (DOZE_PRE_EMENDA[0], DOZE_PRE_EMENDA[-1]):
            for grade in (grade_baseline(24), grade_baseline(1), grade_baseline(0), None, {}, {"alturas_m": [3.0, 3.0]}):
                j = _manifest_real(nome)
                j["config"].setdefault("amostragem", {})["baseline_grade"] = grade
                for protocolo in ("c02", None):
                    with self.subTest(nome=nome, grade=grade, protocolo=protocolo):
                        prob, _ = ar.validar_protocolo_c02(j, protocolo, nome)
                        self.assertTrue(any("numa das 12 varredura_fixa pre-emenda" in p and "injecao" in p for p in prob), prob)

    @unittest.skipUnless((RUNS_C02 / "run_001_1" / "manifest.json").exists() and len(list(RUNS_C02.glob("run_*/manifest.json"))) >= 74,
                         "os 74 manifests da c02 ausentes neste checkout")
    def test_pre_emenda_com_o_campo_injetado_reprova_a_campanha_e_bloqueia_a_exportacao(self):
        tmp = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, tmp, True)
        j = _manifest_real("run_001_1")
        j["config"]["amostragem"]["baseline_grade"] = grade_baseline(24)
        camp = _campanha_real(tmp, substituir={"run_001_1": j})
        val = rodar(str(camp), "--validar", "--protocolo", "c02")
        self.assertEqual(val.returncode, 1, val.stdout)
        self.assertIn("run_001_1", val.stdout)
        self.assertIn("injecao", val.stdout)
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(tmp / "out"), "--csv")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("BLOQUEADA", out.stdout)
        self.assertFalse((tmp / "out").exists() and any((tmp / "out").iterdir()))


# ---------------------------------------------------------------- #137: a fixture congelada e o dado vivo
# 9 testes liam `npl-drone-tracking/runs/c02_deslizamento` como fixture e fixavam o estado pre-campanha (74 manifests, 12 baselines, nenhuma run da
# Emenda 2); quebraram quando a campanha pos-emenda entrou no diretorio (86 manifests) e quebrariam de novo a cada coleta. Decisao: (a) o ESTADO HISTORICO
# vive numa fixture versionada (`fixtures/c02_pre_emenda2`, copia byte a byte dos 74 manifests do commit f90fc77 do tracking), de onde os testes antigos
# continuam derivando clones e cenarios SEM nenhuma expectativa alterada; (b) o que se afirma SOBRE o dado vivo e derivado dele, nunca `74`/`12` literais.
class FixtureCongelada_137(unittest.TestCase):
    """A fixture nao pode mudar sem que alguem perceba, e tem de continuar sendo um prefixo fiel do dado real."""

    def _manifests(self) -> list[Path]:
        return sorted(RUNS_C02.glob("run_*/manifest.json"))

    def test_74_manifests_com_a_soma_de_controle_registrada(self):
        registro = (RUNS_C02.parent / "MANIFESTS.sha256").read_text(encoding="utf-8").splitlines()
        esperado = {l.split("  ", 1)[1]: l.split("  ", 1)[0] for l in registro if l.strip()}
        obtido = {f"{m.parent.name}/manifest.json": hashlib.sha256(lf(m.read_bytes())).hexdigest() for m in self._manifests()}
        self.assertEqual(len(obtido), 74)
        self.assertEqual(obtido, esperado)

    def test_a_fixture_e_so_o_estado_pre_emenda2(self):
        runs, problemas, _ = ar.carregar(RUNS_C02, "c02")
        self.assertEqual((len(runs), problemas), (74, []))
        self.assertFalse([r["_dir"] for r in runs if ar.varredura_emenda2(r)])
        self.assertEqual(sorted(r["_dir"] for r in runs if r["condicao"] == "varredura_fixa"), DOZE_PRE_EMENDA)

    @unittest.skipUnless(RUNS_C02_VIVO.is_dir(), "npl-drone-tracking/runs/c02_deslizamento ausente neste checkout")
    def test_os_manifests_historicos_do_dado_vivo_seguem_identicos_a_fixture(self):
        """Pre-registro: um manifest ja gravado nao muda. Se este teste falhar, alguem editou dado historico (ou houve errata deliberada: re-congele a
        fixture e registre a causa no diario)."""
        for m in self._manifests():
            vivo = RUNS_C02_VIVO / m.parent.name / "manifest.json"
            with self.subTest(run=m.parent.name):
                self.assertTrue(vivo.exists())
                self.assertEqual(lf(vivo.read_bytes()), lf(m.read_bytes()))


@unittest.skipUnless(RUNS_C02_VIVO.is_dir() and len(list(RUNS_C02_VIVO.glob("run_*/manifest.json"))) > len(list(RUNS_C02.glob("run_*/manifest.json"))),
                     "dado vivo da c02 sem a coleta pos-Emenda 2 neste checkout")
class DadosVivosC02_137(unittest.TestCase):
    """Os invariantes da campanha REAL de hoje, derivados do dado (nunca contagem literal) e comparados com a fixture congelada: a coleta da Emenda 2
    acrescentou o braco `varredura_fixa[emenda2]` e NAO move a familia confirmatoria original (k=4)."""

    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.tmp = Path(self._tmp.name)

    @staticmethod
    def _plano(origem: Path) -> tuple[list[dict], dict]:
        runs, problemas, _ = ar.carregar(origem, "c02")
        assert problemas == [], problemas
        runs, _ = ar.separar_emenda2(runs)                     # como a CLI: ANTES do plano
        return runs, {c["id"]: c for c in ar.plano_c02(runs)["contrastes"]}

    def test_validador_aceita_o_dado_vivo_nas_duas_rotas_e_conta_o_que_existe(self):
        n = len(list(RUNS_C02_VIVO.glob("run_*/manifest.json")))
        for flags in (("--protocolo", "c02"), ()):
            out = rodar(str(RUNS_C02_VIVO), "--validar", *flags)
            with self.subTest(validar=flags):
                self.assertEqual(out.returncode, 0, out.stdout)
                self.assertIn(f"{n} execucoes validas, 0 problemas", out.stdout)
                self.assertIn("validacao: OK", out.stdout)

    def test_as_baselines_se_dividem_nas_12_declaradas_pre_emenda_e_o_resto_pos_emenda(self):
        runs, problemas, _ = ar.carregar(RUNS_C02_VIVO, "c02")
        self.assertEqual(problemas, [])
        baselines = [r for r in runs if r["condicao"] == "varredura_fixa"]
        pre = sorted(r["_dir"] for r in baselines if not ar.varredura_emenda2(r))
        self.assertEqual(pre, DOZE_PRE_EMENDA)                                              # exatamente as 12 da lista fechada
        pos = [r for r in baselines if ar.varredura_emenda2(r)]
        self.assertTrue(pos)
        self.assertTrue(all(ar.regra_parada_baseline(r) == ar.REGRA_PARADA_GRADE_COMPLETA for r in pos))
        self.assertFalse({r["_dir"] for r in pos} & set(DOZE_PRE_EMENDA))                    # nenhuma pos-emenda reusa uma identidade reservada

    def test_a_coleta_da_emenda2_nao_move_a_familia_k4_e_acrescenta_o_h3e2(self):
        _, antes = self._plano(RUNS_C02)
        runs, agora = self._plano(RUNS_C02_VIVO)
        for id_ in ("H1a", "H1b", "H2", "H3"):
            with self.subTest(contraste=id_):
                self.assertEqual(agora[id_]["n_pares"], antes[id_]["n_pares"])
                self.assertAlmostEqual(agora[id_]["p_holm"], antes[id_]["p_holm"], places=12)
        self.assertNotIn("H3e2", antes)
        n_pos = sum(1 for r in runs if r["condicao"] == "varredura_fixa[emenda2]")
        self.assertGreater(n_pos, 0)
        self.assertEqual(agora["H3e2"]["n_pares"], n_pos)                                    # uma por seed: derivado, nao fixado
        self.assertEqual(agora["H3e2"]["familia"], "confirmatoria_emenda2")
        self.assertEqual(agora["H3"]["base"], "varredura_fixa")                              # H3 segue so nas 12 pre-emenda

    def test_a_exportacao_do_dado_vivo_sai_com_o_plano_da_k4_mais_o_h3e2(self):
        out = rodar(str(RUNS_C02_VIVO), "--protocolo", "c02", "--saida", str(self.tmp / "out"), "--csv", "--latex")
        self.assertEqual(out.returncode, 0, out.stdout + out.stderr)
        self.assertNotIn("BLOQUEADA", out.stdout)
        with (self.tmp / "out" / "plano_c02.csv").open(newline="", encoding="utf-8") as f:
            plano = {l["id"]: l for l in csv.DictReader(f)}
        self.assertEqual(len(plano), ar.K_FAMILIA_C02 + ar.N_EXPLORATORIOS_C02 + 1)          # as 11 do plano original + H3e2
        self.assertEqual((plano["H3"]["n_pares"], plano["H3"]["k_familia"]), ("12", "4"))
        self.assertIn("H3e2", plano)

    def test_a_fabricacao_de_clones_sobre_o_dado_vivo_tambem_reprova_e_nao_exporta(self):
        """O invariante da rodada 3 da #130 no dado de hoje: campanha reprovada pelo validador nao analisa nem exporta."""
        clones = {f"{nome}_clone": _clone_pos_emenda(nome) for nome in DOZE_PRE_EMENDA}
        camp = _campanha_real(self.tmp / "fab", clones, origem=RUNS_C02_VIVO)
        for flags in (("--protocolo", "c02"), ()):
            out = rodar(str(camp), "--validar", *flags)
            with self.subTest(validar=flags):
                self.assertEqual(out.returncode, 1, out.stdout)
                self.assertIn("validacao: FALHOU", out.stdout)
                self.assertEqual(out.stdout.count("identidade RESERVADA"), 12)
        destino = self.tmp / "exp"
        out = rodar(str(camp), "--protocolo", "c02", "--saida", str(destino), "--csv", "--latex")
        self.assertEqual(out.returncode, 1, out.stdout)
        self.assertIn("BLOQUEADA", out.stdout)
        for nome in ARQUIVOS_DO_PLANO:
            self.assertFalse((destino / nome).exists(), nome)


if __name__ == "__main__":
    unittest.main(verbosity=2)

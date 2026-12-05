# MissionAgent: pre-registered campaign `c02_deslizamento` — data, code, and reproduction

Artifact for the article *MissionAgent: A Pre-Registered Comparison of Detector-to-VLM Confirmation for UAV Victim
Search in a Simulated Landslide*. It lets a reader check every number in the article against the recorded
manifests: the frozen protocol, the 86 mission manifests with their per-mission CSV and ground-truth files, the
aggregation script, and the aggregated tables.

This directory is published as **one commit per version**, without development history. Licence: **AGPL-3.0**
(see `LICENSE` and the section "Licence and provenance of components" below).

## What is here

| Path | Content |
| --- | --- |
| `npl-drone-tracking/runs/c02_deslizamento/` | the campaign: `protocolo.md` (the frozen pre-registration with its dated errata and amendments), `diario.md` (the campaign log), `seeds.txt`, `ambiente.env` (model names and URLs only, **no key values**), `lancar.sh`, and 86 mission directories `run_NNN_<seed>/` |
| `npl-drone-tracking/runs/c02_deslizamento/run_*/` | per mission: `manifest.json`, `ground_truth.json`, `gt_frames.jsonl`, `pose.csv`, `pedestres.csv`, `range_down.csv` |
| `npl-drone-tracking/runs/c02_detector/` | detector fine-tuning: scripts, training curves and arguments, evaluation results (no dataset labels) |
| `npl-drone-tracking/models/` | fine-tuned detector weights `c02_yolov8s_person.pt` (sha256 `2331d7a25b6ec377e4ac014110a3bdd00bae91a307af19a556cfd20eaf1f0a5b`, the value in the article) and its training record `c02_yolov8s_person.pt.treino.json`; also `c02_yolov8s_person_sint.pt.treino.json`, the training record of the synthetic-only ablation (its weights are not included; its training curves are in `runs/c02_detector/treino/c02_yolov8s_person_sint/`) |
| `npl-drone-tracking/{apps,ros2_ws,scripts,config,tests,docs}` | the system: agent, tools, detector node, Isaac Sim integration, campaign driver, baseline, analysis helpers, tests |
| `npl-drone-artigo/results/c02_deslizamento/` | the aggregated results the article reports: `resumo.csv`, `runs.csv`, `vlm.csv`, `plano_c02.csv`, `reescoragem_y.csv`, `tabela.tex`, and the figures |
| `reproduction/analysis/scripts/` | `agregar_runs.py` (validator and pre-registered analysis, Python standard library only) and its tests |
| `reproduction/references/` | manifest schema and metric definitions |
| `LICENSE` | the AGPL-3.0 text, with the copyright line of the authors |
| `npl-drone-tracking/scripts/patches/LICENSE.pegasus-simulator.txt` | the BSD-3-Clause text of Pegasus Simulator, which the two `pegasus-*.patch` files partly reproduce (see "Licence and provenance of components") |
| `.gitignore` | keeps what the reproduction commands write (`out/`, `__pycache__/`, `*.pyc`) out of a commit |
| `export_manifest.json` | every file with size and SHA-256, the export's source commits, and the verification result |

The directory layout mirrors the development repositories on purpose, so the commands in the article's
reproducibility appendix work as written.

**Scope: only the `c02_deslizamento` campaign.** The earlier pilot campaign `c01` is not part of this export; the pilot
figures the article quotes cannot be re-checked from here.

**Not distributed: simulator renders.** The development repositories also hold illustration images (the renders in
`docs/img/` and the smoke-batch frames in `runs/c02_deslizamento/evidencias_fumaca/`). They show third-party scene
assets whose terms this export does not settle, and nothing in the aggregation, the protocol, or the manifests depends
on them, so they are left out. The campaign log `diario.md` still mentions `evidencias_fumaca/` in its dated record;
that directory is not part of this export.

## Reproduce the validation and the pre-registered analysis

Python 3.12 and the standard library are enough (`matplotlib` is optional, for `--figuras`). Run from **this
directory** (Git Bash on Windows, or any POSIX shell). Takes under a minute.

**1. Validate the 86 manifests against the protocol**

```bash
python -X utf8 reproduction/analysis/scripts/agregar_runs.py \
    npl-drone-tracking/runs/c02_deslizamento --validar --protocolo c02
```

Expected (first and last lines):

```text
campanha c02_deslizamento: 86 execucoes validas, 0 problemas
...
validacao: OK
```

"86 execucoes validas" is the validator's wording for *86 manifests read, 0 validation problems*. Of the 86
missions, 60 are valid for analysis and 26 are marked invalid for infrastructure failure (23 HTTP 429 quota
exhaustion, 3 network errors) and were re-executed; the 26 are listed as warnings, not problems.

**2. Regenerate the pre-registered analysis plan, tables, and figures**

```bash
mkdir -p out   # git-ignored; better still, run in a copy of this directory
python -X utf8 reproduction/analysis/scripts/agregar_runs.py \
    npl-drone-tracking/runs/c02_deslizamento --protocolo c02 --saida out --latex --csv --figuras
python -X utf8 reproduction/analysis/scripts/agregar_runs.py \
    npl-drone-tracking/runs/c02_deslizamento --protocolo c02 --reescoragem-y --saida out
```

`out/plano_c02.csv` has the 11 rows of the pre-registered plan, **H1a, H1b, H2, H3** (confirmatory, Holm
k = 4) and **S1–S7** (exploratory, raw p, no decision), plus the **H3e2** row of Amendment 2 (its own family,
k = 1). The console output of the first command also prints the Amendment 2 verdict for H3e2.

**3. Compare with the published results**

```bash
for f in plano_c02.csv resumo.csv runs.csv vlm.csv tabela.tex reescoragem_y.csv; do
  diff -q --strip-trailing-cr "out/$f" "npl-drone-artigo/results/c02_deslizamento/$f" && echo "$f: identical"
done
```

All six must print `identical`. (`--strip-trailing-cr`: on Windows the writer may emit CRLF, in the CSV and in
`tabela.tex`, while the published files are stored with LF. The figure PDFs are regenerated but carry a creation timestamp, so compare the CSVs, not the PDF
bytes.) The numbers in the article's tables and text are read from these files.

## What is not reproducible bit for bit

Re-running the **campaign** does not reproduce the numbers exactly: the hosted VLM is not deterministic, and
physics and rendering vary between runs. What is reproducible is the analysis of the recorded data, above. The
campaign needs Isaac Sim 6.2 with Pegasus, PX4 v1.14.4 SITL, MAVROS and ROS 2 Jazzy, an RTX-class GPU, and API
keys for the VLM in an untracked `.env` (copy `npl-drone-tracking/.env.example`); see
`npl-drone-tracking/docs/reproducao_c02.md` and `npl-drone-tracking/docs/setup-windows-wsl.md`. The 3D scene
assets (about 260 MiB) are not included; the scene generators are `npl-drone-tracking/scripts/blender/gen_terrenos.py`
and `gen_cenario.py`. `lancar.sh` has the
original author's machine path in its `cd` line; edit it to your checkout.

## Tests

The aggregation script has its own test suite, run **from this directory**:

```bash
python -X utf8 reproduction/analysis/scripts/test_agregar_runs.py
```

Expected: `Ran 269 tests ... OK (skipped=1)`. The one skip is the c01 regression test, which needs the c01 pilot
data that this export deliberately does not include. The regression tests that read the final campaign data use a
frozen fixture of the 74 manifests that predate Amendment 2
(`reproduction/analysis/scripts/fixtures/c02_pre_emenda2/`, with `MANIFESTS.sha256`).

The tracking tests under `npl-drone-tracking/tests/` need ROS 2 Jazzy and a full simulator toolchain and were **not**
run for this export. Every Python file in this export parses.

## Provenance, redactions, and the record of changes

`protocolo.md` and `diario.md` are the pre-registration and its dated record, and they are published whole. Each
erratum and amendment keeps its **date, round, finding, and effect**. Where the original text credited a finding
to a named review tool or a branch name carried such a tool's name, this export replaces the name with its **role**
(for example "independent code review, round 2", "second independent review"). Branch names get the same treatment: the
prefix that named the tool is dropped or replaced by the role (`review/independente-...`, `review/segunda-...`,
`exec/...`), so they are labels in the text, not refs of a public repository. No finding, cause, number, or date was
removed. The substitution is mechanical and listed per file in `export_manifest.json` (`neutralizacoes`), which
also records, for every file, the SHA-256 of the exported text and of the text it was derived from.
API keys, e-mail addresses, and review correspondence are not part of this export; `ambiente.env` lists model
names and URLs, never key values. The key-like strings that remain in `tests/` are synthetic fixtures for the
redaction tests; each value says so itself (`FICTICIA`, `XXXX`, `ABCDEFGH`, `sintetica`, ...). A secret scanner
may flag them; they are false positives.

## Licence and provenance of components

**This artifact is licensed under the GNU Affero General Public License, version 3 (AGPL-3.0)**; the full text is in
`LICENSE`. Copyright (C) 2026 Luiz Almeida Júnior and Marco Antonio Simões Teixeira, the authors of the article.

- **Code, campaign data, and aggregated results.** The source code, the 86 mission directories (manifests and
  per-mission CSV/JSONL files), the frozen protocol and campaign log, the aggregated CSV/LaTeX tables, the figures, and
  the documentation are the authors' own work and are under the same licence, AGPL-3.0.
- **Detector weights.** `npl-drone-tracking/models/c02_yolov8s_person.pt` (sha256
  `2331d7a25b6ec377e4ac014110a3bdd00bae91a307af19a556cfd20eaf1f0a5b`, the value cited in the article) is a fine-tune
  of **YOLOv8s from Ultralytics, which is AGPL-3.0**. The weights are therefore distributed under AGPL-3.0; the
  artifact's licence follows its origin. `c02_yolov8s_person.pt.treino.json` records how they were trained.
  **The weights file is distributed byte for byte, not edited, and it embeds the author's machine paths**: the training
  arguments pickled inside it (`best/data.pkl`) name the dataset file as `/home/<user>/dados_detector/ds_c02/data.yaml`
  (the author's WSL home directory, user name masked here) and the training output directory under
  `/mnt/c/projs/msc/npl-drone-mestrado/...`. These are paths of the author's machine, **not credentials**. They are
  kept on purpose: the article cites the file's sha256, and changing a byte would break that provenance, which matters
  more than the path. `export_manifest.json` records the acceptance (`caminhos_de_maquina_aceitos`), tied to this exact
  sha256: if the file changes, the export's verification fails.
- **Pegasus patches.** `npl-drone-tracking/scripts/patches/pegasus-*.patch` modify files of Pegasus Simulator
  (BSD-3-Clause, Copyright (c) 2023, Marcelo Fialho Jacinto). The context and removed lines are Pegasus code under its
  licence; the added lines are the authors' (AGPL-3.0). **The full BSD-3-Clause text, with the Pegasus copyright, is in
  `npl-drone-tracking/scripts/patches/LICENSE.pegasus-simulator.txt`** (condition 1 of the licence), taken from the
  Pegasus repository's `LICENSE` file.
- **Package metadata.** `v2_vlm_drone/package.xml` and `setup.py` declare `AGPL-3.0-only`.

### Third-party components

Nothing below is redistributed in this export except where stated: the packages and tools are **referenced** (imported,
or named in setup instructions) and keep their own licences. Python licences are the metadata PyPI reports on
2026-12-05 (the export pins no versions except `numpy>=1.24` and `PySide6>=6.6` in `gui/requirements.txt`); the other
licences were read from each project's licence file or package manifest on the same date.

| Component | Where it appears | Licence | Compatible with AGPL-3.0 |
| --- | --- | --- | --- |
| Ultralytics (`ultralytics`) | `yolo_detector.py` and one more module; YOLOv8s base weights | AGPL-3.0 | yes (same licence) |
| NumPy | 12 modules; `gui/requirements.txt` | BSD-3-Clause AND 0BSD AND MIT AND Zlib AND CC0-1.0 | yes |
| SciPy | not imported by the exported code; named in the context lines of `pegasus-fast-step.patch` (`scipy.spatial.transform.Rotation`, which the patch removes) | BSD-3-Clause | yes |
| PySide6 | `gui/` (8 modules); `gui/requirements.txt` | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only (used under LGPL-3.0) | yes |
| OpenCV (`cv2`, `opencv-python`) | 4 scripts | Apache-2.0 | yes |
| Pillow (`PIL`) | 3 scripts | MIT-CMU | yes |
| PyYAML (`yaml`) | 12 modules | MIT | yes |
| PyTorch (`torch`) | `scripts/export_policy.py` (generator of a TorchScript policy; the binary it writes is not distributed); the serialisation format of `models/c02_yolov8s_person.pt` | BSD-style plus bundled Apache-2.0, BSD-2/3, BSL-1.0 components | yes |
| pytest | tests (58 modules) | MIT | yes |
| setuptools | `setup.py` | MIT | yes |
| matplotlib | optional (`--figuras`) in `agregar_runs.py`; `experiments/analyze.ipynb`; it drew the figures and training curves in this export | matplotlib licence (PSF-based) | yes |
| DejaVu Sans (font) | subsets embedded in the three result PDFs in `npl-drone-artigo/results/c02_deslizamento/` (matplotlib's default font) | Bitstream Vera licence with public-domain additions (permits embedding and redistribution) | yes |
| psycopg | optional: `experiments/metrics.py`, `v2_vlm_drone/v2_experiment_recorder.py`, `experiments/analyze.ipynb` | LGPL-3.0-only | yes |
| pandas | `experiments/analyze.ipynb` | BSD-3-Clause | yes |
| seaborn | `experiments/analyze.ipynb` | BSD-3-Clause | yes |
| pymavlink | setup note only | LGPL-3.0 | yes |
| vLLM | `docs/vlm-local.md` (setup note) | Apache-2.0 | yes |
| Ollama | `docs/v2_quickstart.md`, `docs/requisitos.md`, `docs/v2_architecture.md` (named as one OpenAI-compatible endpoint; setup note only) | MIT | yes |
| ROS 2 Jazzy: `rclpy`, `geometry_msgs`, `sensor_msgs`, `std_msgs`, `rosgraph_msgs`, `vision_msgs` | ROS 2 nodes | Apache-2.0 | yes |
| ROS 2 `launch` | `ros2_ws/launch/simulation.launch.py` | Apache-2.0 | yes |
| ROS 2 `ament_python`, `ament_lint_auto`, `ament_lint_common` | `ros2_ws/src/v2_vlm_drone/package.xml` (build and test dependencies) | Apache-2.0 | yes |
| eProsima Fast DDS | `config/fastdds_wsl_bridge.xml` (an RMW profile that tunes it); `docs/requisitos.md` | Apache-2.0 | yes |
| MAVROS (`mavros`, `mavros_msgs`) | ROS 2 nodes, setup | BSD, GPLv3, LGPLv3 (triple) | yes |
| PX4-Autopilot (SITL v1.14.4) | simulation, not included | BSD-3-Clause | yes |
| Pegasus Simulator | simulation, not included; the two patches reproduce some of its lines (BSD-3-Clause text distributed, see above) | BSD-3-Clause | yes |
| QGroundControl | `docs/qgroundcontrol.md` only | Apache-2.0 (also GPLv3) | yes |
| Blender (`bpy`, `bmesh`, `mathutils`) | `scripts/blender/` run inside Blender; not included | GPL-3.0-or-later (Blender as a whole, per blender.org; its source files carry `GPL-2.0-or-later` headers) | yes (GPL-3.0 and AGPL-3.0 may be combined, section 13 of each) |
| NVIDIA Isaac Sim (`isaacsim`, `omni`, `carb`) | `apps/isaac_app/`, simulation, not included | the software is Apache-2.0; the Omniverse Kit SDK, 3D models and textures it needs are under NVIDIA's "additional software and materials" licence | the code is; the NVIDIA components are **not evaluated** |
| OpenUSD (`pxr`) | `apps/isaac_app/`; ships inside Isaac Sim, not included | Tomorrow Open Source Technology License 1.0 (TOST-1.0): Apache-2.0 with a different section 6 (trademarks) | yes |
| PostgreSQL 16 (Docker image `postgres:16-alpine`) | `infra/postgres/docker-compose.yml` and `experiments/docker-compose.yml`, not included | PostgreSQL License (OSI-approved, permissive); the image also carries Alpine Linux packages under their own licences | yes |

Data and assets with their own terms:

| Item | Where it appears | Terms | Status |
| --- | --- | --- | --- |
| HERIDAL, as Zenodo record 5662351 (a PASCAL VOC conversion of the dataset of Bozic-Stulic et al.) | training data of the detector weights; labels not included | CC BY 3.0 (the Zenodo record's declared licence); attribution given here | record's licence verified; **the original distribution's licence was not checked** |
| COCO 2017 | the YOLOv8s base weights were pre-trained on it; neither images nor annotations are distributed | annotations: CC BY 4.0; images: Flickr Terms of Use and each image's own licence on Flickr | determined; nothing of COCO is redistributed |
| Poly Haven textures | named in `docs/terrenos.md`; terrain scene assets are not included | CC0 (as recorded in `docs/terrenos.md`) | not re-checked at the source |
| VLM responses recorded in the manifests | `run_*/manifest.json` (`vlm.modelos_usados`) | **only `gemini-2.5-flash` produced responses**: it is the only model listed in any manifest's `modelos_usados` (44 of the 86 manifests: 36 valid and 8 invalidated by infrastructure failure; the other 42 list no model: 24 baseline runs, which make no VLM call, and 18 runs invalidated by infrastructure failure). `glm-4.6v` and `gpt-5-mini` appear only as configured fallbacks (`vlm_pool`) and in the protocol text; no response from them is stored. | Google's terms for the Gemini API apply to that text; **not assessed here** (a legal reading, not a technical check) |

The 3D scene assets (generated models, textures) and the simulator renders that show them are **not distributed**: the
export carries the scene generators (`scripts/blender/gen_terrenos.py`, `gen_cenario.py`) and the Isaac Sim
integration code, which call the generators' and NVIDIA's software but embed none of it. Whoever regenerates the
assets is bound by the terms of the generator plan and of the catalogue assets in force at that time.

No component listed here is known to be incompatible with AGPL-3.0. The open items are the ones marked above: the
original HERIDAL distribution, the Poly Haven terms at the source, the NVIDIA components (not distributed), and the
Gemini API terms for the recorded responses.

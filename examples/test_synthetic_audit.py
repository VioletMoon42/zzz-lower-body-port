#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Standalone synthetic self-test suite for zzz-lower-body-port (18 regression scenarios).

Run from package root with ZERO external assets (Python 3.10+ & NumPy only):
  python -B -X utf8 examples/test_synthetic_audit.py

Covers 18 test scenarios:
  1. Clean skn_pelvis_modern synthetic lower-body mesh -> PASS
  2. Multi-defect mesh (FixN, Pelvis_01 overbleed, missing Pelvis_04, Spine bleed,
     L<->R cross-bleed, COLOR.B Bit-5 nonzero) -> FAIL
  3. Duplicate-bone vertex exact sparse L1 math ([1,1,0,0]/[0.5,0.5,0,0] vs
     [1,2,0,0]/[0.5,0.5,0,0] == 1.0) in both unit call & full IB audit
  4. Invalid inputs (empty palette, NaN weight, negative weight, nonexistent --ib,
     --out-json colliding with input path) -> INVALID_INPUT + 0-byte mutation
  5. Legacy pelvis L/R palette (Pelvis_L/R, Thigh_fix01) -> UNSUPPORTED_RIG safe branch
  6. Omitted --ib / --tex -> NOT_EVALUATED explicitly recorded + case-insensitive
     bone side / FixN vs Fix / Spine vs Spine1 vs Spine2 classification tests
  7. Upper-body only mesh (0 vertices in 9 lower zones) -> INCONCLUSIVE (never PASS)
  8. Hardlink --out-json guard -> INVALID_INPUT (exit 2) + original input untouched
  9. Extreme uint32 bone index (4294967295) -> zero OOM, fast unmapped & mapped handling
 10. Separate Skn_L_Pelvis_Fix (Yidhari-style, not FixN) -> WARN (never FAIL)
 11. Profile draw_range single-triangle scoping -> ignores out-of-draw FixN/COLOR.B/NaN,
     and requires --ib (missing --ib -> INVALID_INPUT)
 12. Insufficient sample zones (30 thigh verts only -> NOT_EVALUATED) + raw float64
     Pelvis_04=0.496% -> FAIL + --strict-zero-tier1 Pelvis_01=0.00009 -> FAIL
 13. Malformed profile/IB/palette/CLI/mixed-rig torture tests -> 0 crashes,
     all INVALID_INPUT (exit 2) or UNSUPPORTED_RIG (exit 3) + base_vertex auto-format check
 14. Palette-less --inspect-groups vertex group role estimation -> exit 0 & INSPECT_ONLY_ESTIMATED
 15. Out-of-draw_range coordinate isolation (last vertex Z=30 + FixN + COLOR.B -> 0-bit diff,
     unit_scale & FAIL unchanged; use_full_mesh_landmarks opt-in only)
 16. Corrupt R32 IB [1, 2, 65536] under ib_format=auto -> INVALID_INPUT (exit 2, no R16 misread)
     while valid R16 IBs still PASS
 17. Micro FixN=0.00009 -> FAIL + --strict-zero-tier1 single-vertex message accuracy +
     COLOR.B=1 (6%, Bit5=0%) failure message separation
 18. texcoord_stride=null + tex_stride=20 alias resolution & conflict rejection +
     draw_range typo key (firstIndex) -> INVALID_INPUT + --inspect-groups missing --tex -> INVALID_INPUT
"""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

import numpy as np

PKG_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS_DIR = PKG_ROOT / "scripts"
sys.path.insert(0, str(SCRIPTS_DIR))

import audit_lower_body as alb  # noqa: E402

# 표준 skn_pelvis_modern 합성 팔레트
PALETTE_MODERN: dict[str, str] = {
    "0": "Bip001 Pelvis",
    "1": "Bip001 Spine",
    "2": "Bip001 Spine1",
    "3": "Bip001 Spine2",
    "4": "Skn_L_Pelvis_FixN",
    "5": "Skn_R_Pelvis_FixN",
    "6": "Skn_L_Pelvis_01",
    "7": "Skn_R_Pelvis_01",
    "8": "Skn_L_Pelvis_02",
    "9": "Skn_R_Pelvis_02",
    "10": "Skn_L_Pelvis_03",
    "11": "Skn_R_Pelvis_03",
    "12": "Skn_L_Pelvis_04",
    "13": "Skn_R_Pelvis_04",
    "14": "Skn_L_Thigh_Twist",
    "15": "Skn_R_Thigh_Twist",
    "16": "Skn_L_Thigh_Twist02",
    "17": "Skn_R_Thigh_Twist02",
    "18": "Skn_L_RouTui",
    "19": "Skn_R_RouTui",
    "20": "Skn_L_Thigh_Shake",
    "21": "Skn_R_Thigh_Shake",
    "22": "Bip001 L Thigh",
    "23": "Bip001 R Thigh",
}


def _write_buffers(
    out_dir: Path,
    P_std: np.ndarray,
    I: np.ndarray,
    W: np.ndarray,
    *,
    tris: np.ndarray | None = None,
    ib_dtype: Any = np.uint32,
    COL: np.ndarray | None = None,
    tex_stride: int = 24,
    palette: dict[str, Any] | None = None,
) -> dict[str, Path]:
    """표준 좌표계(+X=좌, -Y=앞, +Y=뒤, +Z=위, m)를 ZZZ 게임 버퍼(X반전)로 인코딩해 기록한다."""
    n = len(P_std)
    flip = np.array([-1.0, 1.0, 1.0], dtype=np.float64)

    # Position.buf (stride 40: float3 pos, float3 nrm, float4 tan)
    pb = np.zeros((n, 10), dtype=np.float32)
    pb[:, 0:3] = (P_std * flip).astype(np.float32)
    pb[:, 4] = 1.0  # normal (0, 1, 0)
    pb[:, 6] = 1.0  # tangent (1, 0, 0, 1)
    pb[:, 9] = 1.0
    pos_path = out_dir / "BodyPosition.buf"
    pos_path.write_bytes(pb.tobytes())

    # Blend.buf (stride 32: float4 weights, uint4 indices)
    bb = np.zeros((n, 32), dtype=np.uint8)
    bb[:, :16] = W.astype(np.float32).view(np.uint8).reshape(n, 16)
    bb[:, 16:] = I.astype(np.uint32).view(np.uint8).reshape(n, 16)
    blend_path = out_dir / "BodyBlend.buf"
    blend_path.write_bytes(bb.tobytes())

    pal_path = out_dir / "Body_palette_to_bone.json"
    pal_obj = PALETTE_MODERN if palette is None else palette
    pal_path.write_text(json.dumps(pal_obj, indent=2), encoding="utf-8")

    paths = {"pos": pos_path, "blend": blend_path, "palette": pal_path}

    if tris is not None:
        ib_path = out_dir / "BodyA.ib"
        ib_path.write_bytes(np.asarray(tris, dtype=ib_dtype).tobytes())
        paths["ib"] = ib_path

    if COL is not None:
        tb = np.zeros((n, tex_stride), dtype=np.uint8)
        tb[:, :4] = COL.astype(np.uint8)
        tex_path = out_dir / "BodyTexcoord.buf"
        tex_path.write_bytes(tb.tobytes())
        paths["tex"] = tex_path

    return paths


def _run_cli(args: list[str]) -> tuple[int, dict[str, Any] | None, str]:
    proc = subprocess.run(
        [sys.executable, "-B", "-X", "utf8", str(SCRIPTS_DIR / "audit_lower_body.py"), *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    parsed: dict[str, Any] | None = None
    if proc.stdout.strip():
        try:
            parsed = json.loads(proc.stdout)
        except Exception:
            parsed = None
    return proc.returncode, parsed, proc.stderr


def _build_clean_lower_mesh() -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """9개 하체 해부학 구역을 모두 포함하는 깨끗한 skn_pelvis_modern 합성 메시를 생성한다."""
    # 기준 랜드마크: z_pelvis = 0.900, z_crotch = 0.805, z_butt_peak = 0.870, y_center = 0.0
    pts: list[list[float]] = []
    idxs: list[list[int]] = []
    wgts: list[list[float]] = []
    tris: list[list[int]] = []

    def add_patch(
        coords: list[tuple[float, float, float]],
        bone_ids: list[int],
        bone_ws: list[float],
    ) -> None:
        base = len(pts)
        for c in coords:
            pts.append([c[0], c[1], c[2]])
            idxs.append(list(bone_ids))
            wgts.append(list(bone_ws))
        for k in range(len(coords) - 2):
            tris.append([base + k, base + k + 1, base + k + 2])

    # 1) 0..15: Pelvis 앵커 + CROTCH_MIDLINE (|X|<5mm, 대칭 L/R + Pelvis 80%)
    mid_pts = [(0.0, -0.04 + 0.004 * (k % 3), 0.82 + 0.006 * k) for k in range(16)]
    add_patch(mid_pts, [0, 14, 15, 1], [0.80, 0.08, 0.08, 0.04])

    # 2) 16..51: CROTCH_FRONT (L: +X, R: -X) — Pelvis_01=0%, FixN=0%, Spine=0%
    cf_L = [(0.04 + 0.006 * (k % 3), -0.065, 0.83 + 0.006 * (k // 3)) for k in range(18)]
    add_patch(cf_L, [0, 14, 18, 16], [0.35, 0.40, 0.15, 0.10])
    cf_R = [(-0.04 - 0.006 * (k % 3), -0.065, 0.83 + 0.006 * (k // 3)) for k in range(18)]
    add_patch(cf_R, [0, 15, 19, 17], [0.35, 0.40, 0.15, 0.10])

    # 3) 52..75: CROTCH_BOTTOM (회음부)
    cb_L = [(0.025 + 0.005 * (k % 2), -0.01, 0.79 + 0.005 * (k // 2)) for k in range(12)]
    add_patch(cb_L, [14, 18, 16, 0], [0.40, 0.30, 0.20, 0.10])
    cb_R = [(-0.025 - 0.005 * (k % 2), -0.01, 0.79 + 0.005 * (k // 2)) for k in range(12)]
    add_patch(cb_R, [15, 19, 17, 0], [0.40, 0.30, 0.20, 0.10])

    # 4) 76..105: BUTT_UPPER (상부 힙)
    bu_L = [(0.05 + 0.008 * (k % 3), 0.085, 0.92 + 0.008 * (k // 3)) for k in range(15)]
    add_patch(bu_L, [0, 12, 10, 1], [0.40, 0.20, 0.20, 0.20])
    bu_R = [(-0.05 - 0.008 * (k % 3), 0.085, 0.92 + 0.008 * (k // 3)) for k in range(15)]
    add_patch(bu_R, [0, 13, 11, 1], [0.40, 0.20, 0.20, 0.20])

    # 5) 106..141: BUTT_MID (엉덩이 중앙 볼 — Pelvis_04 = 25% 보존!)
    bm_L = [(0.05 + 0.008 * (k % 3), 0.105, 0.85 + 0.007 * (k // 3)) for k in range(18)]
    add_patch(bm_L, [14, 12, 0, 18], [0.35, 0.25, 0.25, 0.15])
    bm_R = [(-0.05 - 0.008 * (k % 3), 0.105, 0.85 + 0.007 * (k // 3)) for k in range(18)]
    add_patch(bm_R, [15, 13, 0, 19], [0.35, 0.25, 0.25, 0.15])

    # 6) 142..171: BUTT_FOLD (엉덩이 밑선 — RouTui + Shake = 35% 보존!)
    bf_L = [(0.05 + 0.007 * (k % 3), 0.075, 0.795 + 0.006 * (k // 3)) for k in range(15)]
    add_patch(bf_L, [14, 18, 20, 12], [0.55, 0.25, 0.10, 0.10])
    bf_R = [(-0.05 - 0.007 * (k % 3), 0.075, 0.795 + 0.006 * (k // 3)) for k in range(15)]
    add_patch(bf_R, [15, 19, 21, 13], [0.55, 0.25, 0.10, 0.10])

    # 7) 172..186: BUTT_CLEFT (힙골 중앙 |X|<20mm)
    bc_pts = [(0.004 * ((k % 3) - 1), 0.070, 0.83 + 0.007 * (k // 3)) for k in range(15)]
    add_patch(bc_pts, [0, 12, 13, 14], [0.74, 0.10, 0.10, 0.06])

    # 8) 187..210: TROCHANTER (대전자 외측 |X| ~ 0.145)
    tr_L = [(0.140 + 0.003 * (k % 2), 0.0, 0.83 + 0.007 * (k // 2)) for k in range(12)]
    add_patch(tr_L, [14, 18, 8, 0], [0.45, 0.20, 0.15, 0.20])
    tr_R = [(-0.140 - 0.003 * (k % 2), 0.0, 0.83 + 0.007 * (k // 2)) for k in range(12)]
    add_patch(tr_R, [15, 19, 9, 0], [0.45, 0.20, 0.15, 0.20])

    # 9) 211..240: UPPER_THIGH (허벅지 상부)
    ut_L = [(0.07 + 0.008 * (k % 3), 0.0, 0.68 + 0.01 * (k // 3)) for k in range(15)]
    add_patch(ut_L, [16, 14, 18, 22], [0.35, 0.30, 0.20, 0.15])
    ut_R = [(-0.07 - 0.008 * (k % 3), 0.0, 0.68 + 0.01 * (k // 3)) for k in range(15)]
    add_patch(ut_R, [17, 15, 19, 23], [0.35, 0.30, 0.20, 0.15])

    P = np.array(pts, dtype=np.float64)
    I = np.array(idxs, dtype=np.int64)
    W = np.array(wgts, dtype=np.float64)
    F = np.array(tris, dtype=np.int64)
    # Clean ZZZ COLOR: R=85, G=128 (Z-bias neutral), B=0, A=0
    COL = np.tile(np.array([85, 128, 0, 0], dtype=np.uint8), (len(P), 1))
    return P, I, W, F, COL


def test_1_clean_modern_pass() -> None:
    """Test 1: 정상 skn_pelvis_modern 하체 합성 메시 -> PASS + skipped_checks 0건."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    with tempfile.TemporaryDirectory() as td:
        paths = _write_buffers(Path(td), P, I, W, tris=F, COL=COL, tex_stride=24)
        prof_path = PKG_ROOT / "profiles" / "zzz_layout.example.json"
        rep = alb.audit_lower_body(
            paths["pos"],
            paths["blend"],
            paths["palette"],
            tex_path=paths["tex"],
            ib_path=paths["ib"],
            profile_path=prof_path,
        )
        assert rep["overall_status"] == alb.STATUS_PASS, (
            f"Expected PASS, got {rep['overall_status']}: {rep['issues']} / {rep['warnings']}"
        )
        assert rep["ok"] is True
        assert rep["rig_generation"] == "skn_pelvis_modern"
        assert rep["skipped_checks"] == [], f"Unexpected skipped_checks: {rep['skipped_checks']}"
        assert rep["coverage"]["draw_range_applied"] is False
        assert rep["coverage"]["evaluated_vertex_count"] == len(P)
        assert rep["checks"]["four_bone_density"]["metrics"]["four_bone_ratio_pct"] == 100.0
        assert rep["checks"]["vcolor_lower_hygiene"]["metrics"]["G_127_128_pct"] == 100.0
        assert rep["checks"]["vcolor_lower_hygiene"]["metrics"]["B_gt_0_pct"] == 0.0
        assert rep["checks"]["vcolor_lower_hygiene"]["metrics"]["B_bit5_pct"] == 0.0
        assert rep["checks"]["vcolor_lower_hygiene"]["metrics"]["A_eq_0_pct"] == 100.0
        assert rep["checks"]["edge_l1_gradient"]["metrics"]["mean_l1"] == 0.0
        assert rep["input_hashes"]["pos_sha256"] and len(rep["input_hashes"]["pos_sha256"]) == 64


def test_2_multi_defect_fail() -> None:
    """Test 2: FixN / Pelvis_01 과침투 / Pelvis_04 실종 / Spine 과침투 / L<->R 오염 / COLOR.B Bit5 오염 -> FAIL."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    I[0:16] = [1, 4, 6, 0]
    W[0:16] = [0.50, 0.20, 0.15, 0.15]
    I[16:34] = [6, 1, 15, 0]
    W[16:34] = [0.55, 0.25, 0.15, 0.05]
    I[34:52] = [7, 1, 14, 0]
    W[34:52] = [0.55, 0.25, 0.15, 0.05]
    I[106:124] = [14, 0, 18, 10]
    W[106:124] = [0.40, 0.30, 0.15, 0.15]
    I[124:142] = [15, 0, 19, 11]
    W[124:142] = [0.40, 0.30, 0.15, 0.15]
    I[142:157] = [14, 18, 20, 0]
    W[142:157] = [0.55, 0.25, 0.10, 0.10]
    I[157:172] = [15, 19, 21, 0]
    W[157:172] = [0.55, 0.25, 0.10, 0.10]
    # COLOR.B Bit 5(=0x20=32) 오염
    COL[:, 2] = 0x20

    with tempfile.TemporaryDirectory() as td:
        paths = _write_buffers(Path(td), P, I, W, tris=F, COL=COL)
        rep = alb.audit_lower_body(
            paths["pos"], paths["blend"], paths["palette"], tex_path=paths["tex"], ib_path=paths["ib"]
        )
        assert rep["overall_status"] == alb.STATUS_FAIL, f"Expected FAIL, got {rep['overall_status']}"
        assert rep["ok"] is False
        for ck in (
            "tier1_pelvis_fixn",
            "tier1_pelvis_01",
            "tier2_pelvis_04_volume",
            "spine_lower_bleed",
            "lr_cross_bleed",
            "vcolor_lower_hygiene",
        ):
            assert rep["checks"][ck]["status"] == alb.STATUS_FAIL, (
                f"Check {ck} expected FAIL, got {rep['checks'][ck]}"
            )
        assert rep["checks"]["vcolor_lower_hygiene"]["metrics"]["B_bit5_pct"] == 100.0
        assert "15/15" not in rep["checks"]["tier2_pelvis_04_volume"]["summary"]
        assert "원작 15종 모두 활성 유지" in rep["checks"]["tier2_pelvis_04_volume"]["summary"]


def test_3_duplicate_bone_exact_l1() -> None:
    """Test 3: 중복 본 정점 희소 L1 정확도 ([1,1,0,0]/[0.5,0.5,0,0] vs [1,2,0,0]/[0.5,0.5,0,0] == 1.0)."""
    iu = np.array([1, 1, 0, 0], dtype=np.int64)
    wu = np.array([0.5, 0.5, 0.0, 0.0], dtype=np.float64)
    iv = np.array([1, 2, 0, 0], dtype=np.int64)
    wv = np.array([0.5, 0.5, 0.0, 0.0], dtype=np.float64)
    l1 = float(alb.compute_sparse_l1(iu, wu, iv, wv)[0])
    assert abs(l1 - 1.0) < 1e-9, f"Duplicate bone L1 bug! Expected 1.0, got {l1}"

    l1_b = float(
        alb.compute_sparse_l1(
            np.array([5, 5, 5, 5]), np.array([0.25, 0.25, 0.25, 0.25]),
            np.array([5, 5, 9, 9]), np.array([0.25, 0.25, 0.25, 0.25]),
        )[0]
    )
    assert abs(l1_b - 1.0) < 1e-9, f"Expected 1.0, got {l1_b}"

    P, I, W, _, _ = _build_clean_lower_mesh()
    I[16] = [14, 14, 0, 0]
    W[16] = [0.5, 0.5, 0.0, 0.0]
    I[17] = [14, 18, 0, 0]
    W[17] = [0.5, 0.5, 0.0, 0.0]
    I[18] = [14, 14, 0, 0]
    W[18] = [0.5, 0.5, 0.0, 0.0]
    F_test = np.array([[16, 17, 18]], dtype=np.int64)
    with tempfile.TemporaryDirectory() as td:
        paths = _write_buffers(Path(td), P, I, W, tris=F_test)
        rep = alb.audit_lower_body(paths["pos"], paths["blend"], paths["palette"], ib_path=paths["ib"])
        assert rep["raw_weight_hygiene"]["duplicate_bone_slot_verts"] == 2
        assert abs(rep["checks"]["edge_l1_gradient"]["metrics"]["max_l1"] - 1.0) < 1e-4
        assert abs(rep["checks"]["edge_l1_gradient"]["metrics"]["mean_l1"] - (2.0 / 3.0)) < 1e-3


def test_4_invalid_inputs_and_readonly_guard() -> None:
    """Test 4: 빈 팔레트, NaN, 음수 가중치, 미존재 --ib, --out-json 입력 덮어쓰기 거부 -> INVALID_INPUT."""
    P, I, W, _, _ = _build_clean_lower_mesh()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths = _write_buffers(d, P, I, W, palette={})
        rep = alb.audit_lower_body(paths["pos"], paths["blend"], paths["palette"])
        assert rep["overall_status"] == alb.STATUS_INVALID_INPUT

        W_nan = W.copy()
        W_nan[0, 0] = np.nan
        paths = _write_buffers(d, P, I, W_nan)
        rep = alb.audit_lower_body(paths["pos"], paths["blend"], paths["palette"])
        assert rep["overall_status"] == alb.STATUS_INVALID_INPUT

        W_neg = W.copy()
        W_neg[0, 0] = -0.25
        paths = _write_buffers(d, P, I, W_neg)
        rep = alb.audit_lower_body(paths["pos"], paths["blend"], paths["palette"])
        assert rep["overall_status"] == alb.STATUS_INVALID_INPUT

        paths = _write_buffers(d, P, I, W)
        rep = alb.audit_lower_body(
            paths["pos"], paths["blend"], paths["palette"], ib_path=d / "does_not_exist.ib"
        )
        assert rep["overall_status"] == alb.STATUS_INVALID_INPUT

        before_bytes = paths["palette"].read_bytes()
        rc, out_json, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(paths["palette"]),
            "--out-json", str(paths["palette"]),
        ])
        assert rc == 2, f"Expected exit code 2, got {rc}"
        assert out_json and out_json["overall_status"] == alb.STATUS_INVALID_INPUT
        assert paths["palette"].read_bytes() == before_bytes, "Input file was modified!"


def test_5_legacy_pelvis_lr_unsupported() -> None:
    """Test 5: legacy_pelvis_lr 팔레트 (Pelvis_L/R, Thigh_fix01) -> UNSUPPORTED_RIG 안전 분기."""
    P, _, _, F, COL = _build_clean_lower_mesh()
    n = len(P)
    pal_legacy = {
        "0": "Bip001 Pelvis",
        "1": "Pelvis_L",
        "2": "Pelvis_R",
        "3": "Pelvis_L2",
        "4": "Pelvis_R2",
        "5": "Thigh_fix01",
        "6": "Thigh_fix02",
        "7": "Bip001 L Thigh",
        "8": "Bip001 R Thigh",
    }
    I_leg = np.tile(np.array([0, 1, 5, 7], dtype=np.int64), (n, 1))
    W_leg = np.tile(np.array([0.4, 0.2, 0.2, 0.2], dtype=np.float64), (n, 1))
    with tempfile.TemporaryDirectory() as td:
        paths = _write_buffers(Path(td), P, I_leg, W_leg, tris=F, COL=COL, palette=pal_legacy)
        rep = alb.audit_lower_body(
            paths["pos"], paths["blend"], paths["palette"], tex_path=paths["tex"], ib_path=paths["ib"]
        )
        assert rep["rig_generation"] == "legacy_pelvis_lr", f"Got {rep['rig_generation']}"
        assert rep["overall_status"] == alb.STATUS_UNSUPPORTED_RIG, f"Got {rep['overall_status']}"
        assert rep["ok"] is False
        assert rep["checks"]["tier1_pelvis_01"]["status"] == alb.STATUS_UNSUPPORTED_RIG
        assert rep["checks"]["tier2_pelvis_04_volume"]["status"] == alb.STATUS_UNSUPPORTED_RIG
        assert len(rep["skipped_checks"]) >= 5
        joined_notes = " ".join(rep["notes"])
        assert "Thigh_fix*는 1.000×" in joined_notes and "0.73~1.00×" in joined_notes


def test_6_omitted_optional_and_name_parsing() -> None:
    """Test 6: 미지정 IB/Tex -> NOT_EVALUATED + 대소문자 무관 좌우/FixN vs Fix/Spine0-2 검증."""
    assert alb.bone_side("skn_l_pelvis_01") == "L"
    assert alb.bone_side("SKN_R_THIGH_TWIST") == "R"
    assert alb.bone_side("Bip001 l Thigh") == "L"
    assert alb.bone_side("Bip001_r_Thigh") == "R"
    assert alb.bone_side("Pelvis_L2") == "L"
    assert alb.bone_side("Pelvis_r") == "R"
    assert alb.bone_side("Bip001 Pelvis") == "C"
    assert alb.bone_side("Bip001 Spine1") == "C"

    assert alb.classify_lower_bone("Skn_L_Pelvis_FixN") == "Pelvis_FixN"
    assert alb.classify_lower_bone("Skn_R_Pelvis_FixN_01") == "Pelvis_FixN"
    assert alb.classify_lower_bone("skn_r_pelvis_fix") == "Pelvis_Fix"
    assert alb.classify_lower_bone("Skn_L_Pelvis_Fix01") == "Pelvis_Fix"
    assert alb.classify_lower_bone("Bip001 Spine") == "Bip001_Spine"
    assert alb.classify_lower_bone("Bip001 Spine1") == "Bip001_Spine1"
    assert alb.classify_lower_bone("Bip001 Spine2") == "Bip001_Spine2"

    P, I, W, _, _ = _build_clean_lower_mesh()
    with tempfile.TemporaryDirectory() as td:
        paths = _write_buffers(Path(td), P, I, W)
        rep = alb.audit_lower_body(paths["pos"], paths["blend"], paths["palette"])
        assert rep["overall_status"] == alb.STATUS_PASS
        assert rep["checks"]["edge_l1_gradient"]["status"] == alb.STATUS_NOT_EVALUATED
        assert rep["checks"]["vcolor_lower_hygiene"]["status"] == alb.STATUS_NOT_EVALUATED
        skipped_names = {s["check"] for s in rep["skipped_checks"]}
        assert "edge_l1_gradient" in skipped_names
        assert "vcolor_lower_hygiene" in skipped_names


def test_7_upper_body_only_inconclusive() -> None:
    """Test 7: 하체 9구역 정점 0개(상체 전용 메시) -> INCONCLUSIVE (절대 PASS 금지)."""
    n = 40
    P = np.column_stack([
        np.linspace(-0.12, 0.12, n),
        np.zeros(n),
        np.linspace(1.25, 1.50, n),
    ])
    I = np.tile(np.array([3, 2, 1, 0], dtype=np.int64), (n, 1))
    W = np.tile(np.array([0.85, 0.15, 0.0, 0.0], dtype=np.float64), (n, 1))
    with tempfile.TemporaryDirectory() as td:
        paths = _write_buffers(Path(td), P, I, W)
        rep = alb.audit_lower_body(paths["pos"], paths["blend"], paths["palette"])
        assert rep["overall_status"] == alb.STATUS_INCONCLUSIVE
        assert rep["ok"] is False
        assert rep["coverage"]["lower_9_union_vertices"] == 0


def test_8_hardlink_out_json_guard() -> None:
    """Test 8: 임시 하드링크 생성 후 --out-json 지정 -> INVALID_INPUT (exit 2) & 원본 100% 무손상."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths = _write_buffers(d, P, I, W, tris=F, COL=COL)
        hardlink_path = d / "alias_hardlink_palette.json"
        os.link(paths["palette"], hardlink_path)
        before_bytes = paths["palette"].read_bytes()

        rc, out_json, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(paths["palette"]),
            "--out-json", str(hardlink_path),
        ])
        assert rc == 2, f"Hardlink --out-json expected exit 2, got {rc}"
        assert out_json is not None and out_json["overall_status"] == alb.STATUS_INVALID_INPUT
        assert paths["palette"].read_bytes() == before_bytes, "Original input was mutated via hardlink!"
        assert hardlink_path.read_bytes() == before_bytes, "Hardlink target was mutated!"

        # 8b) 정상 출력 경로에는 원자적 저장(os.replace) 성공 검증
        safe_out = d / "audit_out.json"
        rc_ok, out_ok, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(paths["palette"]),
            "--tex", str(paths["tex"]),
            "--ib", str(paths["ib"]),
            "--out-json", str(safe_out),
        ])
        assert rc_ok == 0 and out_ok and out_ok["overall_status"] == alb.STATUS_PASS
        assert safe_out.is_file()
        saved_obj = json.loads(safe_out.read_text(encoding="utf-8"))
        assert saved_obj["overall_status"] == alb.STATUS_PASS


def test_9_extreme_uint32_bone_index_no_oom() -> None:
    """Test 9: 비정상 uint32 최댓값 본 인덱스(4294967295) -> OOM 없이 빠른 처리 & 정확한 감지."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    max_u32 = 4294967295
    I_corrupt = I.copy()
    I_corrupt[0, 3] = max_u32

    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        # 9a) 팔레트에 미등록된 4294967295 -> OOM 없이 빠르게 unmapped FAIL 감지
        paths = _write_buffers(d, P, I_corrupt, W, tris=F, COL=COL)
        t0 = time.perf_counter()
        rep = alb.audit_lower_body(
            paths["pos"], paths["blend"], paths["palette"], tex_path=paths["tex"], ib_path=paths["ib"]
        )
        dt = time.perf_counter() - t0
        assert dt < 5.0, f"Too slow on uint32 max bone index: {dt:.2f}s"
        assert rep["checks"]["raw_weight_hygiene"]["status"] == alb.STATUS_FAIL
        assert max_u32 in rep["raw_weight_hygiene"]["unmapped_bone_ids"]

        # 9b) 팔레트에 4294967295가 정상 등록된 경우에도 OOM 없이 PASS
        pal_with_max = dict(PALETTE_MODERN)
        pal_with_max[str(max_u32)] = "Bip001 Spine"
        paths_ok = _write_buffers(d, P, I_corrupt, W, tris=F, COL=COL, palette=pal_with_max)
        t1 = time.perf_counter()
        rep_ok = alb.audit_lower_body(
            paths_ok["pos"], paths_ok["blend"], paths_ok["palette"], tex_path=paths_ok["tex"], ib_path=paths_ok["ib"]
        )
        dt2 = time.perf_counter() - t1
        assert dt2 < 5.0, f"Too slow on mapped uint32 max bone index: {dt2:.2f}s"
        assert rep_ok["overall_status"] == alb.STATUS_PASS, f"Expected PASS, got {rep_ok['overall_status']}"


def test_10_pelvis_fix_separate_warn_not_fail() -> None:
    """Test 10: Skn_L_Pelvis_Fix (Yidhari형, FixN 아님) 단독 입력 -> FAIL이 아니라 WARN."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    # FixN 제거, Skn_L_Pelvis_Fix / Skn_R_Pelvis_Fix로 교체
    pal_yidhari = dict(PALETTE_MODERN)
    pal_yidhari["4"] = "Skn_L_Pelvis_Fix"
    pal_yidhari["5"] = "Skn_R_Pelvis_Fix"

    # CROTCH_FRONT 일부 정점에 Skn_L_Pelvis_Fix(4) 가중치 부여 (L쪽이므로 L<->R 오염 없음)
    I_mod = I.copy()
    W_mod = W.copy()
    I_mod[16:22] = [0, 14, 18, 4]
    W_mod[16:22] = [0.30, 0.35, 0.20, 0.15]

    with tempfile.TemporaryDirectory() as td:
        paths = _write_buffers(Path(td), P, I_mod, W_mod, tris=F, COL=COL, palette=pal_yidhari)
        rep = alb.audit_lower_body(
            paths["pos"], paths["blend"], paths["palette"], tex_path=paths["tex"], ib_path=paths["ib"]
        )
        assert rep["rig_generation"] == "skn_pelvis_modern"
        assert rep["overall_status"] == alb.STATUS_WARN, (
            f"Pelvis_Fix (non-FixN) must be WARN, got {rep['overall_status']}: {rep['issues']}"
        )
        assert rep["ok"] is True
        assert rep["checks"]["tier1_pelvis_fixn"]["status"] == alb.STATUS_NOT_EVALUATED
        assert rep["checks"]["pelvis_fix_unverified"]["status"] == alb.STATUS_WARN
        summary = rep["checks"]["pelvis_fix_unverified"]["summary"]
        assert "별도 본 Pelvis_Fix 감지" in summary
        assert "0.059" in summary
        assert rep["issues"] == [], f"Expected 0 FAIL issues, got {rep['issues']}"


def test_11_draw_range_single_triangle_scoping() -> None:
    """Test 11: draw_range 1개 삼각형 지정 시 드로우 밖 정점의 FixN/COLOR.B/NaN 무시 + --ib 필수 검증."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    # 드로우 밖 정점(0..15, 34..240)에 치명적 결함 주입: FixN + COLOR.B=32 + NaN 가중치
    I_dirty = I.copy()
    W_dirty = W.copy()
    COL_dirty = COL.copy()

    # 삼각형 [16, 17, 18] (CROTCH_FRONT L측 3개 정점)만 깨끗하게 유지
    I_dirty[34:52] = [4, 14, 0, 18]
    W_dirty[34:52] = [0.40, 0.30, 0.20, 0.10]
    COL_dirty[:, 2] = 0x20
    COL_dirty[[16, 17, 18], 2] = 0  # 드로우 안 3개 정점만 깨끗
    W_dirty[230, 0] = np.nan  # 드로우 밖 정점에 NaN

    # IB 앞부분에 더미 삼각형 1개, index 3..5에 대상 삼각형 [16, 17, 18] 배치
    F_two = np.array([[34, 35, 36], [16, 17, 18]], dtype=np.int64)

    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths = _write_buffers(d, P, I_dirty, W_dirty, tris=F_two, COL=COL_dirty)
        prof_path = d / "draw_range_profile.json"
        prof_path.write_text(
            json.dumps({
                "draw_range": {"first_index": 3, "index_count": 3, "base_vertex": 0},
            }),
            encoding="utf-8",
        )

        # 11a) draw_range가 있는데 --ib 생략 -> INVALID_INPUT (exit 2)
        rc_noib, rep_noib, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(paths["palette"]),
            "--profile", str(prof_path),
        ])
        assert rc_noib == 2, f"Expected exit 2 without --ib, got {rc_noib}"
        assert rep_noib and rep_noib["overall_status"] == alb.STATUS_INVALID_INPUT

        # 11b) --ib 제공 시 오직 [16, 17, 18] 3정점만 감사 -> 드로우 밖 FixN/COLOR.B/NaN 완전 무시!
        rep = alb.audit_lower_body(
            paths["pos"],
            paths["blend"],
            paths["palette"],
            tex_path=paths["tex"],
            ib_path=paths["ib"],
            profile_path=prof_path,
        )
        assert rep["overall_status"] == alb.STATUS_PASS, (
            f"Expected PASS on clean 1-triangle draw_range, got {rep['overall_status']}: {rep['issues']} / {rep['warnings']}"
        )
        assert rep["coverage"]["draw_range_applied"] is True
        assert rep["coverage"]["evaluated_vertex_count"] == 3
        assert rep["coverage"]["total_vertices"] == len(P)
        assert rep["checks"]["raw_weight_hygiene"]["status"] == alb.STATUS_PASS
        assert rep["checks"]["tier1_pelvis_fixn"]["status"] == alb.STATUS_PASS
        assert rep["checks"]["tier1_pelvis_fixn"]["metrics"]["pelvis_fixn_verts"] == 0
        assert rep["checks"]["vcolor_lower_hygiene"]["status"] == alb.STATUS_PASS
        assert rep["checks"]["vcolor_lower_hygiene"]["metrics"]["B_gt_0_pct"] == 0.0
        assert rep["checks"]["vcolor_lower_hygiene"]["metrics"]["B_bit5_pct"] == 0.0
        assert rep["checks"]["vcolor_lower_hygiene"]["metrics"]["evaluated_verts"] == 3
        assert rep["checks"]["edge_l1_gradient"]["metrics"]["evaluated_edges"] == 3
        # 3정점(<5)이므로 구역 표본 부족 체크는 NOT_EVALUATED
        assert rep["checks"]["tier1_pelvis_01"]["status"] == alb.STATUS_NOT_EVALUATED
        assert rep["checks"]["spine_lower_bleed"]["status"] == alb.STATUS_NOT_EVALUATED
        assert rep["checks"]["tier2_pelvis_04_volume"]["status"] == alb.STATUS_NOT_EVALUATED


def test_12_insufficient_samples_and_raw_float64_precision() -> None:
    """Test 12: 표본 부족 NOT_EVALUATED + Pelvis_04=0.496% 원시값 FAIL + strict-zero-tier1 0.00009 FAIL."""
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)

        # 12a) 허벅지 30정점(UPPER_THIGH)만 존재하는 메시 -> tier1_pelvis_01, spine_lower_bleed, tier2_pelvis_04_volume 모두 NOT_EVALUATED
        ut_L = [(0.07 + 0.008 * (k % 3), 0.0, 0.66 + 0.015 * (k // 3)) for k in range(15)]
        ut_R = [(-0.07 - 0.008 * (k % 3), 0.0, 0.66 + 0.015 * (k // 3)) for k in range(15)]
        P_thigh = np.array(ut_L + ut_R, dtype=np.float64)
        I_thigh = np.vstack([
            np.tile(np.array([16, 14, 18, 22], dtype=np.int64), (15, 1)),
            np.tile(np.array([17, 15, 19, 23], dtype=np.int64), (15, 1)),
        ])
        W_thigh = np.tile(np.array([0.35, 0.30, 0.20, 0.15], dtype=np.float64), (30, 1))
        paths_t = _write_buffers(d, P_thigh, I_thigh, W_thigh)
        rep_t = alb.audit_lower_body(paths_t["pos"], paths_t["blend"], paths_t["palette"])
        assert rep_t["coverage"]["lower_9_union_vertices"] == 30
        assert rep_t["checks"]["tier1_pelvis_01"]["status"] == alb.STATUS_NOT_EVALUATED
        assert rep_t["checks"]["spine_lower_bleed"]["status"] == alb.STATUS_NOT_EVALUATED
        assert rep_t["checks"]["tier2_pelvis_04_volume"]["status"] == alb.STATUS_NOT_EVALUATED
        skipped_names = {s["check"] for s in rep_t["skipped_checks"]}
        assert {"tier1_pelvis_01", "spine_lower_bleed", "tier2_pelvis_04_volume"} <= skipped_names

        # 12b) BUTT_MID Pelvis_04 원시 평균 0.496% (round(..., 2) 시 0.50%지만 원시 float64 < 0.5%) -> FAIL!
        P, I, W, F, COL = _build_clean_lower_mesh()
        I_p04 = I.copy()
        W_p04 = W.copy()
        # BUTT_MID 및 BUTT_MID 경계에 걸치는 BUTT_FOLD 상단 정점(106..171) 모두 0.496%로 설정
        I_p04[106:124] = [14, 12, 0, 18]
        W_p04[106:124] = [0.35, 0.00496, 0.49504, 0.15]
        I_p04[124:142] = [15, 13, 0, 19]
        W_p04[124:142] = [0.35, 0.00496, 0.49504, 0.15]
        I_p04[142:157] = [14, 18, 20, 12]
        W_p04[142:157] = [0.55, 0.25, 0.19504, 0.00496]
        I_p04[157:172] = [15, 19, 21, 13]
        W_p04[157:172] = [0.55, 0.25, 0.19504, 0.00496]
        paths_p04 = _write_buffers(d, P, I_p04, W_p04, tris=F, COL=COL)
        rep_p04 = alb.audit_lower_body(
            paths_p04["pos"], paths_p04["blend"], paths_p04["palette"], tex_path=paths_p04["tex"], ib_path=paths_p04["ib"]
        )
        assert rep_p04["checks"]["tier2_pelvis_04_volume"]["status"] == alb.STATUS_FAIL, (
            f"Pelvis_04=0.496% must FAIL before rounding, got {rep_p04['checks']['tier2_pelvis_04_volume']}"
        )
        bm_pct = rep_p04["checks"]["tier2_pelvis_04_volume"]["metrics"]["butt_mid_pelvis04_pct"]
        assert abs(bm_pct - 0.496) < 1e-3 and bm_pct < 0.5, f"Unexpected bm_pct={bm_pct}"

        # 12c) --strict-zero-tier1 모드에서 Pelvis_01 = 0.00009 (9e-5 > 1e-6) -> 즉시 FAIL!
        I_s = I.copy()
        W_s = W.copy()
        I_s[16:34] = [0, 14, 18, 6]
        W_s[16:34] = [0.35, 0.40, 0.24991, 0.00009]
        I_s[34:52] = [0, 15, 19, 7]
        W_s[34:52] = [0.35, 0.40, 0.24991, 0.00009]
        paths_s = _write_buffers(d, P, I_s, W_s, tris=F, COL=COL)
        rep_s = alb.audit_lower_body(
            paths_s["pos"],
            paths_s["blend"],
            paths_s["palette"],
            tex_path=paths_s["tex"],
            ib_path=paths_s["ib"],
            strict_zero_tier1=True,
        )
        assert rep_s["checks"]["tier1_pelvis_01"]["status"] == alb.STATUS_FAIL, (
            f"strict_zero_tier1 Pelvis_01=0.00009 must FAIL, got {rep_s['checks']['tier1_pelvis_01']}"
        )
        assert rep_s["overall_status"] == alb.STATUS_FAIL


def test_13_malformed_schema_ib_palette_and_mixed_rig() -> None:
    """Test 13: 악성 프로파일·IB·팔레트·CLI·혼합 골격 -> 예외 크래시 0건, 전부 INVALID_INPUT(2) / UNSUPPORTED_RIG(3)."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths = _write_buffers(d, P, I, W, tris=F, COL=COL)

        # 13a) 악성 프로파일 8종
        bad_profiles: list[tuple[str, dict[str, Any]]] = [
            ("thresholds_null", {"thresholds": None}),
            ("thresholds_str", {"thresholds": {"lr_bleed_fail_pct": "five"}}),
            ("color_offset_neg", {"color_offset": -1}),
            ("color_offset_oob", {"texcoord_stride": 20, "color_offset": 18}),
            ("max_edge_str", {"max_valid_edge_m": "x"}),
            ("max_edge_zero", {"max_valid_edge_m": 0}),
            ("ib_format_r8", {"ib_format": "R8_UINT"}),
            ("axis_flip_zero", {"axis_flip": [0, 1, 1]}),
            ("tex_stride_zero", {"tex_stride": 0}),
            ("texcoord_stride_neg", {"texcoord_stride": -24}),
        ]
        for label, obj in bad_profiles:
            pf = d / f"bad_{label}.json"
            pf.write_text(json.dumps(obj), encoding="utf-8")
            rc, rep, stderr = _run_cli([
                "--pos", str(paths["pos"]),
                "--blend", str(paths["blend"]),
                "--palette", str(paths["palette"]),
                "--tex", str(paths["tex"]),
                "--ib", str(paths["ib"]),
                "--profile", str(pf),
            ])
            assert rc == 2, f"[{label}] expected exit 2, got {rc} (stderr={stderr})"
            assert rep and rep["overall_status"] == alb.STATUS_INVALID_INPUT, f"[{label}] got {rep}"

        # 13b) CLI --tex-stride 0 / -4 -> exit 2
        for bad_ts in ("0", "-4"):
            rc, rep, _ = _run_cli([
                "--pos", str(paths["pos"]),
                "--blend", str(paths["blend"]),
                "--palette", str(paths["palette"]),
                "--tex", str(paths["tex"]),
                "--tex-stride", bad_ts,
            ])
            assert rc == 2 and rep and rep["overall_status"] == alb.STATUS_INVALID_INPUT

        # 13c) 활성 본에 매핑된 팔레트 값이 null / 빈 문자열 / 비문자열 -> INVALID_INPUT (exit 2)
        for label, bad_val in [("null", None), ("empty", "   "), ("int", 123)]:
            pal_bad = dict(PALETTE_MODERN)
            pal_bad["0"] = bad_val  # 인덱스 0(Pelvis)은 활성 본!
            pal_file = d / f"bad_pal_{label}.json"
            pal_file.write_text(json.dumps(pal_bad), encoding="utf-8")
            rc, rep, _ = _run_cli([
                "--pos", str(paths["pos"]),
                "--blend", str(paths["blend"]),
                "--palette", str(pal_file),
            ])
            assert rc == 2, f"[bad_pal_{label}] expected exit 2, got {rc}"
            assert rep and rep["overall_status"] == alb.STATUS_INVALID_INPUT

        # 13d) IB 인덱스 4개 (3의 배수 아님) -> INVALID_INPUT (exit 2)
        ib_4 = d / "ib_4_indices.ib"
        ib_4.write_bytes(np.array([0, 1, 2, 3], dtype=np.uint32).tobytes())
        rc, rep, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(paths["palette"]),
            "--ib", str(ib_4),
        ])
        assert rc == 2 and rep and rep["overall_status"] == alb.STATUS_INVALID_INPUT

        # 13e) IB 범위 초과 인덱스 (>= n_verts, 및 65536 R32 위장) -> INVALID_INPUT (exit 2)
        for bad_idx in (len(P), 65536):
            ib_oob = d / f"ib_oob_{bad_idx}.ib"
            ib_oob.write_bytes(np.array([0, 1, bad_idx], dtype=np.uint32).tobytes())
            rc, rep, _ = _run_cli([
                "--pos", str(paths["pos"]),
                "--blend", str(paths["blend"]),
                "--palette", str(paths["palette"]),
                "--ib", str(ib_oob),
            ])
            assert rc == 2, f"[ib_oob_{bad_idx}] expected exit 2, got {rc}"
            assert rep and rep["overall_status"] == alb.STATUS_INVALID_INPUT

        # 13f) IB auto 포맷 판별 시 base_vertex 가산 후 범위 검증:
        #      R16_UINT [0, 1, 2] + base_vertex=16 -> [16, 17, 18] (유효 -> PASS)
        #      R16_UINT [0, 1, 2] + base_vertex=-1 -> [-1, 0, 1] (음수 범위 초과 -> INVALID_INPUT)
        ib_r16 = d / "ib_r16_base.ib"
        ib_r16.write_bytes(np.array([0, 1, 2], dtype=np.uint16).tobytes())
        prof_bv_ok = d / "prof_bv_ok.json"
        prof_bv_ok.write_text(
            json.dumps({"draw_range": {"first_index": 0, "index_count": 3, "base_vertex": 16}}),
            encoding="utf-8",
        )
        rep_bv_ok = alb.audit_lower_body(
            paths["pos"], paths["blend"], paths["palette"], ib_path=ib_r16, profile_path=prof_bv_ok
        )
        assert rep_bv_ok["overall_status"] == alb.STATUS_PASS
        assert rep_bv_ok["checks"]["edge_l1_gradient"]["metrics"]["ib_meta"]["ib_format"] == "R16_UINT"

        prof_bv_neg = d / "prof_bv_neg.json"
        prof_bv_neg.write_text(
            json.dumps({"draw_range": {"first_index": 0, "index_count": 3, "base_vertex": -1}}),
            encoding="utf-8",
        )
        rc, rep_bv_neg, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(paths["palette"]),
            "--ib", str(ib_r16),
            "--profile", str(prof_bv_neg),
        ])
        assert rc == 2 and rep_bv_neg and rep_bv_neg["overall_status"] == alb.STATUS_INVALID_INPUT

        # 13g) 혼합 ZZZ + WWMI 시그니처 팔레트 -> mixed_unsupported / UNSUPPORTED_RIG / exit 3!
        pal_mixed = dict(PALETTE_MODERN)
        pal_mixed["99"] = "Bip001_Leg_L_F"
        pal_mixed_file = d / "mixed_pal.json"
        pal_mixed_file.write_text(json.dumps(pal_mixed), encoding="utf-8")
        rc, rep_mix, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(pal_mixed_file),
        ])
        assert rc == 3, f"Mixed ZZZ+WWMI expected exit 3, got {rc}"
        assert rep_mix is not None
        assert rep_mix["rig_generation"] == "mixed_unsupported"
        assert rep_mix["overall_status"] == alb.STATUS_UNSUPPORTED_RIG
        assert rep_mix["ok"] is False


def test_14_inspect_groups_paletteless_mode() -> None:
    """Test 14: --inspect-groups 무팔레트 정수 버텍스 그룹 ID 추정 모드 -> exit 0 & 추정 역할 출력."""
    P, I, W, F, _ = _build_clean_lower_mesh()
    # Pelvis_01 후보(ID 6)도 추정이 잘 되는지 CROTCH_FRONT L에 15% 부여해 확인
    I_insp = I.copy()
    W_insp = W.copy()
    I_insp[16:34] = [0, 14, 18, 6]
    W_insp[16:34] = [0.30, 0.35, 0.20, 0.15]
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths = _write_buffers(d, P, I_insp, W_insp, tris=F)

        # 14a) --inspect-groups 없이 --palette 생략 -> INVALID_INPUT / exit 2
        rc_miss, rep_miss, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
        ])
        assert rc_miss == 2 and rep_miss and rep_miss["overall_status"] == alb.STATUS_INVALID_INPUT

        # 14b) --inspect-groups (팔레트 없음) -> exit 0 & INSPECT_ONLY_ESTIMATED
        rc, rep, stderr = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--inspect-groups",
        ])
        assert rc == 0, f"--inspect-groups expected exit 0, got {rc} (stderr={stderr})"
        assert rep is not None
        assert rep["status"] == alb.STATUS_INSPECT_ONLY_ESTIMATED
        assert rep["overall_status"] == alb.STATUS_INSPECT_ONLY_ESTIMATED
        assert "블렌더 Weight Paint" in rep["disclaimer"]
        assert rep["coverage"]["has_palette"] is False

        by_gid = {g["group_id"]: g for g in rep["groups"]}
        # ID 0 (Bip001 Pelvis): 중앙 대칭 & Bip001_Pelvis 후보
        assert 0 in by_gid
        assert by_gid[0]["is_symmetric_center"] is True
        assert "Bip001_Pelvis 후보" in by_gid[0]["candidate_roles"]
        # ID 6 (Skn_L_Pelvis_01): 전방 비대칭 좌측 & Pelvis_01 후보
        assert 6 in by_gid
        assert by_gid[6]["is_symmetric_center"] is False
        assert "Pelvis_01 후보" in by_gid[6]["candidate_roles"]
        # ID 12 (Skn_L_Pelvis_04): 비대칭 좌측 & Pelvis_04 후보
        assert 12 in by_gid
        assert by_gid[12]["is_symmetric_center"] is False
        assert by_gid[12]["estimated_side"] == "L"
        assert "Pelvis_04 후보" in by_gid[12]["candidate_roles"]
        # ID 18 (Skn_L_RouTui): RouTui 후보
        assert 18 in by_gid
        assert "RouTui 후보" in by_gid[18]["candidate_roles"]
        # ID 22 (Bip001 L Thigh): Thigh 후보
        assert 22 in by_gid
        assert "Thigh 후보" in by_gid[22]["candidate_roles"]


def test_15_draw_range_out_of_range_coord_isolation() -> None:
    """Test 15: draw_range 밖 마지막 정점 Z=30 변경 시에도 동일 240정점 감사 결과 1비트 불변."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    assert len(P) == 241
    # 0..239 정점만 참조하는 삼각형(F_240) + 드로우 밖 마지막 정점(240)을 참조하는 tail 삼각형
    in_mask = np.all(F < 240, axis=1)
    F_240 = F[in_mask]
    F_tail = F[~in_mask]
    assert len(np.unique(F_240)) == 240 and 240 not in F_240
    assert len(F_tail) > 0
    F_combined = np.vstack([F_240, F_tail])

    # 드로우 안 BUTT_MID(및 경계 걸치는 BUTT_FOLD 상단)에서 Pelvis_04를 제거해 의도적 FAIL 상태 구성
    I_fail = I.copy()
    W_fail = W.copy()
    I_fail[106:124] = [14, 0, 18, 10]
    W_fail[106:124] = [0.40, 0.30, 0.15, 0.15]
    I_fail[124:142] = [15, 0, 19, 11]
    W_fail[124:142] = [0.40, 0.30, 0.15, 0.15]
    I_fail[142:157] = [14, 18, 20, 0]
    W_fail[142:157] = [0.55, 0.25, 0.10, 0.10]
    I_fail[157:172] = [15, 19, 21, 0]
    W_fail[157:172] = [0.55, 0.25, 0.10, 0.10]

    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        prof_240 = d / "prof_240.json"
        prof_240.write_text(
            json.dumps({
                "unit_scale": "auto",
                "draw_range": {"first_index": 0, "index_count": int(len(F_240) * 3), "base_vertex": 0},
            }),
            encoding="utf-8",
        )

        # 15a) 기준 실행: 드로우 밖 정점 240 정상 좌표
        d_a = d / "case_a"
        d_a.mkdir()
        paths_a = _write_buffers(d_a, P, I_fail, W_fail, tris=F_combined, COL=COL)
        rep_a = alb.audit_lower_body(
            paths_a["pos"],
            paths_a["blend"],
            paths_a["palette"],
            tex_path=paths_a["tex"],
            ib_path=paths_a["ib"],
            profile_path=prof_240,
        )
        assert rep_a["overall_status"] == alb.STATUS_FAIL
        assert rep_a["coverage"]["evaluated_vertex_count"] == 240
        assert rep_a["landmarks"]["unit_scale_applied"] == 1.0

        # 15b) 드로우 밖 정점 240에 Z=30.0(과거 auto unit_scale 0.01 오작동 유발값) + FixN + COLOR.B=32 주입
        P_mut = P.copy()
        P_mut[240, 2] = 30.0
        I_mut = I_fail.copy()
        W_mut = W_fail.copy()
        I_mut[240] = [4, 5, 6, 7]
        W_mut[240] = [0.25, 0.25, 0.25, 0.25]
        COL_mut = COL.copy()
        COL_mut[240, 2] = 0x20

        d_b = d / "case_b"
        d_b.mkdir()
        paths_b = _write_buffers(d_b, P_mut, I_mut, W_mut, tris=F_combined, COL=COL_mut)
        rep_b = alb.audit_lower_body(
            paths_b["pos"],
            paths_b["blend"],
            paths_b["palette"],
            tex_path=paths_b["tex"],
            ib_path=paths_b["ib"],
            profile_path=prof_240,
        )
        assert rep_b["overall_status"] == alb.STATUS_FAIL
        assert rep_b["coverage"]["evaluated_vertex_count"] == 240
        assert rep_b["landmarks"]["unit_scale_applied"] == 1.0

        # input_hashes 제외한 전체 감사 결과가 1비트도 변하지 않아야 함
        cmp_a = {k: v for k, v in rep_a.items() if k != "input_hashes"}
        cmp_b = {k: v for k, v in rep_b.items() if k != "input_hashes"}
        assert cmp_a == cmp_b, f"Out-of-draw vertex mutated audit result!\nA={cmp_a}\nB={cmp_b}"

        # 15c) 소형 드로우(1개 삼각형 [16, 17, 18]):
        #      기본값(use_full_mesh_landmarks=false)에서는 밖 정점 Z=30 변경 시 랜드마크 포함 완전 불변,
        #      명시적 use_full_mesh_landmarks=true일 때만 _full_mesh_ref 활성
        F_small = np.array([[16, 17, 18], [238, 239, 240]], dtype=np.int64)
        d_s1 = d / "small_1"
        d_s2 = d / "small_2"
        d_s1.mkdir()
        d_s2.mkdir()
        paths_s1 = _write_buffers(d_s1, P, I, W, tris=F_small, COL=COL)
        P_s2 = P.copy()
        P_s2[0:16, 2] = 30.0  # 드로우 밖 골반 앵커 정점 Z를 30으로 변조
        paths_s2 = _write_buffers(d_s2, P_s2, I, W, tris=F_small, COL=COL)

        prof_small_default = d / "prof_small_default.json"
        prof_small_default.write_text(
            json.dumps({"draw_range": {"first_index": 0, "index_count": 3, "base_vertex": 0}}),
            encoding="utf-8",
        )
        rep_s1 = alb.audit_lower_body(
            paths_s1["pos"], paths_s1["blend"], paths_s1["palette"],
            tex_path=paths_s1["tex"], ib_path=paths_s1["ib"], profile_path=prof_small_default,
        )
        rep_s2 = alb.audit_lower_body(
            paths_s2["pos"], paths_s2["blend"], paths_s2["palette"],
            tex_path=paths_s2["tex"], ib_path=paths_s2["ib"], profile_path=prof_small_default,
        )
        assert rep_s1["overall_status"] == alb.STATUS_PASS
        assert rep_s2["overall_status"] == alb.STATUS_PASS
        assert "_full_mesh_ref" not in rep_s1["landmarks"]["anchor_mode"]
        assert {k: v for k, v in rep_s1.items() if k != "input_hashes"} == {
            k: v for k, v in rep_s2.items() if k != "input_hashes"
        }

        prof_small_optin = d / "prof_small_optin.json"
        prof_small_optin.write_text(
            json.dumps({
                "draw_range": {"first_index": 0, "index_count": 3, "base_vertex": 0},
                "use_full_mesh_landmarks": True,
            }),
            encoding="utf-8",
        )
        rep_optin = alb.audit_lower_body(
            paths_s1["pos"], paths_s1["blend"], paths_s1["palette"],
            tex_path=paths_s1["tex"], ib_path=paths_s1["ib"], profile_path=prof_small_optin,
        )
        assert rep_optin["overall_status"] == alb.STATUS_PASS
        assert rep_optin["landmarks"]["anchor_mode"].endswith("_full_mesh_ref")

        # 비-bool use_full_mesh_landmarks -> INVALID_INPUT (exit 2)
        prof_bad_lm = d / "prof_bad_lm.json"
        prof_bad_lm.write_text(json.dumps({"use_full_mesh_landmarks": "true"}), encoding="utf-8")
        rc_lm, rep_lm, _ = _run_cli([
            "--pos", str(paths_s1["pos"]),
            "--blend", str(paths_s1["blend"]),
            "--palette", str(paths_s1["palette"]),
            "--profile", str(prof_bad_lm),
        ])
        assert rc_lm == 2 and rep_lm and rep_lm["overall_status"] == alb.STATUS_INVALID_INPUT


def test_16_corrupt_r32_ib_no_r16_misread_and_valid_r16_pass() -> None:
    """Test 16: uint32 [1, 2, 65536] 손상 IB + ib_format=auto -> INVALID_INPUT(exit 2) + 정상 R16 IB PASS."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths = _write_buffers(d, P, I, W, COL=COL)

        # 16a) 손상된 R32 IB들 (ib_format=auto) -> 절대 R16으로 폴백 금지, INVALID_INPUT (exit 2)
        corrupt_r32_cases = [
            ("r32_1_2_65536", [1, 2, 65536]),
            ("r32_1_2_65537", [1, 2, 65537]),
            ("r32_6idx_65538", [1, 2, 3, 4, 5, 65538]),
        ]
        for label, arr in corrupt_r32_cases:
            ib_bad = d / f"{label}.ib"
            ib_bad.write_bytes(np.array(arr, dtype=np.uint32).tobytes())
            rc, rep, stderr = _run_cli([
                "--pos", str(paths["pos"]),
                "--blend", str(paths["blend"]),
                "--palette", str(paths["palette"]),
                "--ib", str(ib_bad),
            ])
            assert rc == 2, f"[{label}] expected exit 2, got {rc} (stderr={stderr})"
            assert rep is not None and rep["overall_status"] == alb.STATUS_INVALID_INPUT
            summary = rep["checks"]["input_validation"]["summary"]
            assert "ib_format" in summary and "손상된 R32 IB" in summary, f"[{label}] unexpected msg: {summary}"

        # 16b) 정상 R16 IB (전체 메시 F, 2삼각형 12바이트, 정점 0 공유 팬 24바이트) -> ib_format=auto PASS!
        valid_r16_cases = [
            ("r16_full_mesh", F),
            ("r16_two_tris", np.array([[0, 1, 2], [1, 2, 3]], dtype=np.int64)),
            ("r16_zero_fan", np.array([[0, 1, 2], [0, 2, 3], [0, 3, 4], [0, 4, 5]], dtype=np.int64)),
        ]
        for label, tris in valid_r16_cases:
            ib_ok = d / f"{label}.ib"
            ib_ok.write_bytes(np.asarray(tris, dtype=np.uint16).tobytes())
            rep_ok = alb.audit_lower_body(
                paths["pos"], paths["blend"], paths["palette"], tex_path=paths["tex"], ib_path=ib_ok
            )
            assert rep_ok["overall_status"] == alb.STATUS_PASS, (
                f"[{label}] valid R16 must PASS, got {rep_ok['overall_status']}: {rep_ok['issues']}"
            )
            assert rep_ok["checks"]["edge_l1_gradient"]["metrics"]["ib_meta"]["ib_format"] == "R16_UINT"


def test_17_micro_fixn_strict_msg_and_color_b_msg() -> None:
    """Test 17: 미세 FixN=0.00009 FAIL + --strict-zero-tier1 단일 정점 메시지 + COLOR.B=1(6%) 메시지 정확성."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)

        # 17a) 미세 FixN = 0.00009 (1정점) -> > 1e-6 기준으로 즉시 FAIL!
        I_fixn = I.copy()
        W_fixn = W.copy()
        I_fixn[16] = [0, 14, 18, 4]  # 4 = Skn_L_Pelvis_FixN
        W_fixn[16] = [0.35, 0.40, 0.24991, 0.00009]
        d_a = d / "fixn_micro"
        d_a.mkdir()
        paths_a = _write_buffers(d_a, P, I_fixn, W_fixn, tris=F, COL=COL)
        rep_a = alb.audit_lower_body(
            paths_a["pos"], paths_a["blend"], paths_a["palette"], tex_path=paths_a["tex"], ib_path=paths_a["ib"]
        )
        assert rep_a["overall_status"] == alb.STATUS_FAIL
        assert rep_a["checks"]["tier1_pelvis_fixn"]["status"] == alb.STATUS_FAIL
        assert rep_a["checks"]["tier1_pelvis_fixn"]["metrics"]["pelvis_fixn_verts"] == 1

        # 17b) --strict-zero-tier1 단일 정점 위반 (mean = 0.0001 / 241 <= 1e-6) -> 거짓 부등식 없이 정확한 메시지!
        I_p01 = I.copy()
        W_p01 = W.copy()
        I_p01[16] = [0, 14, 18, 6]  # 6 = Skn_L_Pelvis_01
        W_p01[16] = [0.35, 0.40, 0.2499, 0.0001]
        d_b = d / "strict_single"
        d_b.mkdir()
        paths_b = _write_buffers(d_b, P, I_p01, W_p01, tris=F, COL=COL)
        rep_b = alb.audit_lower_body(
            paths_b["pos"], paths_b["blend"], paths_b["palette"],
            tex_path=paths_b["tex"], ib_path=paths_b["ib"], strict_zero_tier1=True,
        )
        assert rep_b["overall_status"] == alb.STATUS_FAIL
        assert rep_b["checks"]["tier1_pelvis_01"]["status"] == alb.STATUS_FAIL
        p01_sum = rep_b["checks"]["tier1_pelvis_01"]["summary"]
        assert "strict 활성 정점 1개 감지" in p01_sum, f"Unexpected strict summary: {p01_sum}"
        assert "max=0.000100" in p01_sum, f"Missing max in strict summary: {p01_sum}"
        assert "> 1e-6" not in p01_sum, f"False inequality in strict single-vertex summary: {p01_sum}"

        # 17c) COLOR.B=1 (Bit5=0) 6% 이상 주입 (15/241 = 6.224%) -> B>0 실패 사유와 B_bit5 실측값 정확 분리!
        COL_b1 = COL.copy()
        COL_b1[16:31, 2] = 1  # 15정점 = 6.224%, Bit5(0x20) = 0%
        d_c = d / "color_b1_fail"
        d_c.mkdir()
        paths_c = _write_buffers(d_c, P, I, W, tris=F, COL=COL_b1)
        rep_c = alb.audit_lower_body(
            paths_c["pos"], paths_c["blend"], paths_c["palette"], tex_path=paths_c["tex"], ib_path=paths_c["ib"]
        )
        assert rep_c["overall_status"] == alb.STATUS_FAIL
        assert rep_c["checks"]["vcolor_lower_hygiene"]["status"] == alb.STATUS_FAIL
        vc_sum = rep_c["checks"]["vcolor_lower_hygiene"]["summary"]
        assert "B>0=6." in vc_sum and "> 5.0%" in vc_sum, f"Missing B>0 failure reason: {vc_sum}"
        assert "B_bit5=0.000% (실측)" in vc_sum, f"B_bit5 actual value not separated: {vc_sum}"
        assert "B_bit5=0.000% >" not in vc_sum, f"False B_bit5 inequality: {vc_sum}"


def test_18_alias_draw_range_typo_and_inspect_missing_files() -> None:
    """Test 18: texcoord_stride:null + tex_stride:20 별칭, draw_range 오타 키, --inspect-groups 누락 파일 거부."""
    P, I, W, F, COL = _build_clean_lower_mesh()
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        paths = _write_buffers(d, P, I, W, tris=F, COL=COL, tex_stride=20)

        # 18a) texcoord_stride: null + tex_stride: 20 -> tex_stride=20 채택 -> PASS!
        prof_alias = d / "prof_alias_20.json"
        prof_alias.write_text(
            json.dumps({"texcoord_stride": None, "tex_stride": 20}),
            encoding="utf-8",
        )
        rep_alias = alb.audit_lower_body(
            paths["pos"], paths["blend"], paths["palette"],
            tex_path=paths["tex"], ib_path=paths["ib"], profile_path=prof_alias,
        )
        assert rep_alias["overall_status"] == alb.STATUS_PASS, (
            f"Expected PASS for texcoord_stride=null + tex_stride=20, got {rep_alias['overall_status']}: {rep_alias['issues']}"
        )
        assert rep_alias["checks"]["vcolor_lower_hygiene"]["metrics"]["tex_stride"] == 20

        # 18b) texcoord_stride: 24 + tex_stride: 20 충돌 -> INVALID_INPUT (exit 2)!
        prof_conflict = d / "prof_stride_conflict.json"
        prof_conflict.write_text(
            json.dumps({"texcoord_stride": 24, "tex_stride": 20}),
            encoding="utf-8",
        )
        rc_cf, rep_cf, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(paths["palette"]),
            "--tex", str(paths["tex"]),
            "--profile", str(prof_conflict),
        ])
        assert rc_cf == 2 and rep_cf and rep_cf["overall_status"] == alb.STATUS_INVALID_INPUT

        # 18c) draw_range 오타 키(firstIndex / indexCount) -> INVALID_INPUT (exit 2)!
        prof_typo = d / "prof_dr_typo.json"
        prof_typo.write_text(
            json.dumps({"draw_range": {"firstIndex": 0, "indexCount": 3}}),
            encoding="utf-8",
        )
        rc_ty, rep_ty, _ = _run_cli([
            "--pos", str(paths["pos"]),
            "--blend", str(paths["blend"]),
            "--palette", str(paths["palette"]),
            "--ib", str(paths["ib"]),
            "--profile", str(prof_typo),
        ])
        assert rc_ty == 2 and rep_ty and rep_ty["overall_status"] == alb.STATUS_INVALID_INPUT

        # 허용 메타 키(description, _notes) 포함 draw_range는 정상 PASS 확인
        prof_meta = d / "prof_dr_meta.json"
        prof_meta.write_text(
            json.dumps({
                "draw_range": {
                    "first_index": 0,
                    "index_count": 3,
                    "base_vertex": 0,
                    "description": "single tri",
                    "_notes": "allowed metadata",
                }
            }),
            encoding="utf-8",
        )
        rep_meta = alb.audit_lower_body(
            paths["pos"], paths["blend"], paths["palette"], ib_path=paths["ib"], profile_path=prof_meta
        )
        assert rep_meta["overall_status"] == alb.STATUS_PASS

        # 18d) --inspect-groups 모드에서 미존재 --tex / --ib / --profile 지정 -> 즉시 INVALID_INPUT (exit 2)!
        for flag, fname in (
            ("--tex", "absent.buf"),
            ("--ib", "absent.ib"),
            ("--profile", "absent.json"),
        ):
            rc_in, rep_in, _ = _run_cli([
                "--pos", str(paths["pos"]),
                "--blend", str(paths["blend"]),
                "--inspect-groups",
                flag, str(d / fname),
            ])
            assert rc_in == 2, f"--inspect-groups {flag} {fname} expected exit 2, got {rc_in}"
            assert rep_in and rep_in["overall_status"] == alb.STATUS_INVALID_INPUT


def main() -> int:
    tests = [
        ("Test 1: Clean skn_pelvis_modern synthetic mesh -> PASS", test_1_clean_modern_pass),
        ("Test 2: Multi-defect mesh (incl. COLOR.B Bit5) -> FAIL", test_2_multi_defect_fail),
        ("Test 3: Duplicate-bone exact sparse L1 == 1.0", test_3_duplicate_bone_exact_l1),
        ("Test 4: Empty palette / NaN / negative / missing --ib / readonly guard -> INVALID_INPUT", test_4_invalid_inputs_and_readonly_guard),
        ("Test 5: Legacy pelvis L/R palette -> UNSUPPORTED_RIG safe branch", test_5_legacy_pelvis_lr_unsupported),
        ("Test 6: Omitted IB/Tex -> NOT_EVALUATED + case-insensitive parsing", test_6_omitted_optional_and_name_parsing),
        ("Test 7: Upper-body only (0 lower verts) -> INCONCLUSIVE", test_7_upper_body_only_inconclusive),
        ("Test 8: Hardlink --out-json guard -> INVALID_INPUT (exit 2) + untouched input", test_8_hardlink_out_json_guard),
        ("Test 9: Extreme uint32 bone index (4294967295) -> zero OOM & fast handling", test_9_extreme_uint32_bone_index_no_oom),
        ("Test 10: Separate Skn_L_Pelvis_Fix (non-FixN) -> WARN (never FAIL)", test_10_pelvis_fix_separate_warn_not_fail),
        ("Test 11: Profile draw_range single-triangle scoping + --ib requirement", test_11_draw_range_single_triangle_scoping),
        ("Test 12: Insufficient samples NOT_EVALUATED + raw float64 0.496% & strict 0.00009 FAIL", test_12_insufficient_samples_and_raw_float64_precision),
        ("Test 13: Malformed profile/IB/palette/CLI/mixed-rig torture -> 0 crashes", test_13_malformed_schema_ib_palette_and_mixed_rig),
        ("Test 14: Palette-less --inspect-groups role estimation -> exit 0", test_14_inspect_groups_paletteless_mode),
        ("Test 15: Out-of-draw_range Z=30 coord isolation + use_full_mesh_landmarks opt-in", test_15_draw_range_out_of_range_coord_isolation),
        ("Test 16: Corrupt R32 IB [1,2,65536] auto-reject + valid R16 IB PASS", test_16_corrupt_r32_ib_no_r16_misread_and_valid_r16_pass),
        ("Test 17: Micro FixN=0.00009 FAIL + strict single-vert msg + COLOR.B=1(6%) msg", test_17_micro_fixn_strict_msg_and_color_b_msg),
        ("Test 18: tex_stride alias & conflict + draw_range typo + --inspect-groups missing file", test_18_alias_draw_range_typo_and_inspect_missing_files),
    ]
    passed = 0
    for name, fn in tests:
        try:
            fn()
            print(f"[PASS] {name}")
            passed += 1
        except Exception as exc:
            print(f"[FAIL] {name}\n       {exc}")
    print(f"\nSummary: {passed}/{len(tests)} tests passed.")
    return 0 if passed == len(tests) else 1


if __name__ == "__main__":
    raise SystemExit(main())

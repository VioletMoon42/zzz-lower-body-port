#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""ZZZ Lower-Body (Pelvis / Crotch / Glute / Upper Thigh) Read-Only Forensic Auditor v1.1.

Pure Python 3.10+ & NumPy standalone verifier for Zenless Zone Zero
(`skn_pelvis_modern`: Skn_*_Pelvis_01~04 / FixN / RouTui / Thigh_Shake)
character lower-body skin and tight-garment buffers.

Key properties:
  - 100% read-only: NEVER modifies any input file; refuses --out-json matching any input
    path OR samefile/hardlink inode, and writes output atomically via temp file + os.replace().
  - O(V) memory safety: never allocates dense arrays sized by max bone index (safe even for
    corrupt uint32 bone index 4294967295).
  - Strict separation of `Skn_*_Pelvis_FixN` (Tier 1 constant 0.059x collapse -> FAIL) vs
    `Skn_*_Pelvis_Fix` (character-specific unverified bone -> WARN).
  - Consistent `draw_range` scoping across ALL checks (raw weights, zones, bone rules,
    4-bone density, COLOR.RGBA, edge L1).
  - Pre-normalization raw weight hygiene check (NaN/Inf, negative, zero-sum, sum drift,
    duplicate bone slots, unmapped/invalid palette indices).
  - Exact sparse L1 computation after collapsing duplicate bone slots per vertex.
  - Rig signature guard (`skn_pelvis_modern` vs `legacy_pelvis_lr` vs `wwmi_external` vs
    `mixed_unsupported`), preventing modern rules from misfiring on legacy/external/mixed rigs.
  - Raw float64 threshold comparisons (no pre-check rounding bypass) & insufficient-sample
    `NOT_EVALUATED` handling.
  - Palette-less `--inspect-groups` mode for estimating integer vertex group roles.
  - Explicit verdict schema:
    PASS / WARN / FAIL / NOT_EVALUATED / INCONCLUSIVE / INVALID_INPUT / UNSUPPORTED_RIG
    (+ INSPECT_ONLY_ESTIMATED for --inspect-groups).

Usage:
  python -X utf8 scripts/audit_lower_body.py ^
    --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json ^
    [--tex BodyTexcoord.buf] [--ib BodyA.ib] [--profile profiles/zzz_layout.example.json] ^
    [--out-json lower_body_audit.json]

  python -X utf8 scripts/audit_lower_body.py ^
    --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import os
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

SCHEMA_VERSION = "1.1.0"
TOOL_VERSION = "1.1.0"

# 판정 상태 상수
STATUS_PASS = "PASS"
STATUS_WARN = "WARN"
STATUS_FAIL = "FAIL"
STATUS_NOT_EVALUATED = "NOT_EVALUATED"
STATUS_INCONCLUSIVE = "INCONCLUSIVE"
STATUS_INVALID_INPUT = "INVALID_INPUT"
STATUS_UNSUPPORTED_RIG = "UNSUPPORTED_RIG"
STATUS_INSPECT_ONLY_ESTIMATED = "INSPECT_ONLY_ESTIMATED"

VALID_IB_FORMATS = {"auto", "r16_uint", "r32_uint"}
VALID_DRAW_RANGE_KEYS = {"first_index", "index_count", "base_vertex", "description", "_notes"}

# 기본 ZZZ 표준 레이아웃 프로파일 (--profile JSON으로 재정의 가능)
DEFAULT_PROFILE: dict[str, Any] = {
    "axis_flip": [-1.0, 1.0, 1.0],
    "unit_scale": "auto",
    "position_stride": 40,
    "position_offset": 0,
    "normal_offset": 12,
    "blend_stride": 32,
    "weights_offset": 0,
    "indices_offset": 16,
    "texcoord_stride": None,
    "color_offset": 0,
    "ib_format": "auto",
    "draw_range": None,
    "use_full_mesh_landmarks": False,
    "max_valid_edge_m": 0.12,
    "thresholds": {
        "raw_weight_sum_tol": 0.02,
        "crotch_front_pelvis01_warn_pct": 10.0,
        "crotch_front_pelvis01_fail_pct": 25.0,
        "butt_mid_pelvis04_fail_pct": 0.5,
        "butt_mid_pelvis04_warn_pct": 10.0,
        "butt_fold_routui_shake_warn_pct": 5.0,
        "spine_crotch_front_warn_pct": 5.0,
        "spine_crotch_front_fail_pct": 15.0,
        "spine_crotch_midline_warn_pct": 10.0,
        "spine_crotch_midline_fail_pct": 20.0,
        "spine_butt_mid_fail_pct": 15.0,
        "spine_butt_upper_warn_pct": 35.0,
        "lr_bleed_warn_pct": 1.5,
        "lr_bleed_fail_pct": 5.0,
        "four_bone_warn_pct": 45.0,
        "edge_l1_gt06_warn_pct": 0.5,
        "edge_l1_gt06_fail_pct": 2.0,
        "edge_l1_mean_warn": 0.22,
        "color_b_gt0_warn_pct": 0.5,
        "color_b_gt0_fail_pct": 5.0,
        "color_g_127_128_warn_pct": 80.0,
        "color_g_ge250_warn_pct": 25.0,
        "color_a_eq0_warn_pct": 90.0,
        "color_r_high_warn": 160.0,
    },
}

LOWER_9_ZONES = (
    "CROTCH_FRONT",
    "CROTCH_BOTTOM",
    "CROTCH_MIDLINE",
    "BUTT_UPPER",
    "BUTT_MID",
    "BUTT_FOLD",
    "BUTT_CLEFT",
    "TROCHANTER",
    "UPPER_THIGH",
)

KEY_REPORT_CATS = (
    "Bip001_Pelvis",
    "Pelvis_FixN",
    "Pelvis_Fix",
    "Pelvis_01",
    "Pelvis_02",
    "Pelvis_03",
    "Pelvis_04",
    "Bip001_Thigh",
    "Thigh_Twist01",
    "Thigh_Twist02",
    "Thigh_RouTui",
    "Thigh_Shake",
    "Bip001_Spine",
    "Bip001_Spine1",
    "Bip001_Spine2",
)

SKN_PELVIS_MODERN_SIG_CATS = {
    "Pelvis_FixN",
    "Pelvis_Fix",
    "Pelvis_01",
    "Pelvis_02",
    "Pelvis_03",
    "Pelvis_04",
    "Thigh_RouTui",
    "Thigh_Shake",
}
LEGACY_PELVIS_LR_SIG_CATS = {"Pelvis_LR_Legacy", "Pelvis_LR2_Legacy", "Thigh_Fix_Legacy"}
WWMI_EXTERNAL_SIG_CATS = {"WWMI_Leg_Aux", "WWMI_Pelvis_M"}

ALL_CORE_CHECKS = (
    "tier1_pelvis_fixn",
    "pelvis_fix_unverified",
    "tier1_pelvis_01",
    "tier2_pelvis_04_volume",
    "tier4_routui_shake_volume",
    "spine_lower_bleed",
    "lr_cross_bleed",
    "four_bone_density",
    "edge_l1_gradient",
    "vcolor_lower_hygiene",
)


# =============================================================================
# 0. 타입·수치 엄격 검증 유틸리티
# =============================================================================

def _is_strict_int(val: Any) -> bool:
    return isinstance(val, int) and not isinstance(val, bool)


def _is_finite_number(val: Any) -> bool:
    return isinstance(val, (int, float)) and not isinstance(val, bool) and math.isfinite(float(val))


# =============================================================================
# 1. 본 이름 분류 · 대소문자 무관 좌우 판별 · 본 이름 기반 골격 분류
# =============================================================================

def classify_lower_bone(bone_name: str) -> str:
    """ZZZ/외부 본 이름을 하체 기능 카테고리로 정밀 분류한다.

    - `Skn_*_Pelvis_FixN`(이름 끝/토큰에 `FixN` 포함)과 `Skn_*_Pelvis_Fix`(Yidhari 등)를 완전 분리.
    - `Bip001_Spine` / `Bip001_Spine1` / `Bip001_Spine2`를 별도 카테고리로 분리.
    - 구형 계열(`Pelvis_L/R`, `Pelvis_L2/R2`, `Thigh_fix*`) 및 WWMI(`Leg_L_B/F/M`, `Bone_Pelvis_M`) 식별.
    """
    nl = bone_name.strip().lower()
    if not nl:
        return "Other"

    # skn_pelvis_modern Tier 1~2 골반 보조본 (FixN vs Fix 엄격 분리)
    if re.search(r"pelvis_fixn(?:$|_|\d|\b)", nl) or re.search(r"pelvis.*(?:^|_)fixn(?:$|_|\d|\b)", nl):
        return "Pelvis_FixN"
    if re.search(r"pelvis_fix(?!n)(?:$|_|\d|\w*\b)", nl):
        return "Pelvis_Fix"
    if re.search(r"pelvis_0?1\b", nl):
        return "Pelvis_01"
    if re.search(r"pelvis_0?2\b", nl):
        return "Pelvis_02"
    if re.search(r"pelvis_0?3\b", nl):
        return "Pelvis_03"
    if re.search(r"pelvis_0?4\b", nl):
        return "Pelvis_04"

    # legacy_pelvis_lr 계열 (Pelvis_L/R, Pelvis_L2/R2, Thigh_fix*)
    if re.search(r"(?:^|[\s_])pelvis_[lr]2\b", nl):
        return "Pelvis_LR2_Legacy"
    if re.search(r"(?:^|[\s_])pelvis_[lr]\b", nl):
        return "Pelvis_LR_Legacy"
    if re.search(r"(?:^|[\s_])thigh_fix\d*\b", nl):
        return "Thigh_Fix_Legacy"

    # 타 게임(WWMI 등) 하체 보조본 시그니처
    if re.search(r"bip001_leg_[lr]_[bfm]\b", nl):
        return "WWMI_Leg_Aux"
    if re.search(r"^bone_pelvis_m$", nl):
        return "WWMI_Pelvis_M"

    # 코어 골반 & 척추 (Spine / Spine1 / Spine2 명시 분리)
    if re.search(r"bip001[\s_]*pelvis$", nl) or nl == "pelvis":
        return "Bip001_Pelvis"
    if re.search(r"bip001[\s_]*spine$", nl):
        return "Bip001_Spine"
    if re.search(r"bip001[\s_]*spine1$", nl):
        return "Bip001_Spine1"
    if re.search(r"bip001[\s_]*spine2$", nl):
        return "Bip001_Spine2"
    if re.search(r"bip001[\s_]*spine\d+$", nl):
        return "Bip001_Spine_Other"

    # 허벅지 트위스트 / 볼륨 / 흔들림 / 주축
    if re.search(r"thigh_?twist0?2\b", nl):
        return "Thigh_Twist02"
    if re.search(r"thigh_?twist0?1\b|thigh_?twist$", nl):
        return "Thigh_Twist01"
    if re.search(r"routui", nl):
        return "Thigh_RouTui"
    if re.search(r"thigh_shake|thigh_cj|thigh_meat", nl):
        return "Thigh_Shake"
    if re.search(r"bip001[\s_]*[lr][\s_]*thigh$", nl):
        return "Bip001_Thigh"
    if re.search(r"bip001[\s_]*[lr][\s_]*calf$|knee", nl):
        return "Bip001_Calf_Knee"

    # 치마·물리 천 (하체 바디 코어 필터에서 분리)
    if re.search(
        r"skirt|dress|coat|cape|cloth|ribbon|tassel|belt|strap|tail|wing|butterfly|furisode|piao",
        nl,
    ):
        return "Cloth_Physics"

    return "Other"


def bone_side(bone_name: str) -> str:
    """대소문자 무관(re.IGNORECASE)으로 본 이름의 좌('L') / 우('R') / 중앙('C')을 판별한다."""
    n = bone_name.strip()
    if not n:
        return "C"

    has_l = bool(
        re.search(r"(?:^|[\s_.-])l(?:[\s_.-]|$)", n, re.IGNORECASE)
        or re.search(r"(?:^|[\s_.-])l\d+$", n, re.IGNORECASE)
        or re.search(
            r"bip001[\s_]*l(?=[\s_]|thigh|calf|foot|toe|clavicle|upperarm|forearm|hand|leg)",
            n,
            re.IGNORECASE,
        )
    )
    has_r = bool(
        re.search(r"(?:^|[\s_.-])r(?:[\s_.-]|$)", n, re.IGNORECASE)
        or re.search(r"(?:^|[\s_.-])r\d+$", n, re.IGNORECASE)
        or re.search(
            r"bip001[\s_]*r(?=[\s_]|thigh|calf|foot|toe|clavicle|upperarm|forearm|hand|leg)",
            n,
            re.IGNORECASE,
        )
    )
    if has_l and not has_r:
        return "L"
    if has_r and not has_l:
        return "R"
    return "C"


def detect_rig_generation(palette: dict[int, str]) -> tuple[str, dict[str, Any]]:
    """본 이름 시그니처 기반으로 골격 유형을 판별한다.

    분류값:
      - `skn_pelvis_modern`: Skn_*_Pelvis_01~04 / FixN / Fix / RouTui / Thigh_Shake 계열
      - `legacy_pelvis_lr`: Pelvis_L/R, Pelvis_L2/R2, Thigh_fix* 계열
      - `wwmi_external`: WWMI 등 타 게임 본 시그니처
      - `mixed_unsupported`: ZZZ와 WWMI(또는 신형+구형 충돌) 시그니처 동시 감지 -> 안전 중단
      - `unknown`: 미식별
    """
    cats = {classify_lower_bone(v) for v in palette.values()}
    sig_modern = sorted(cats & SKN_PELVIS_MODERN_SIG_CATS)
    sig_legacy = sorted(cats & LEGACY_PELVIS_LR_SIG_CATS)
    sig_wwmi = sorted(cats & WWMI_EXTERNAL_SIG_CATS)
    has_bip_pelvis = "Bip001_Pelvis" in cats

    evidence = {
        "skn_pelvis_modern_signals": sig_modern,
        "legacy_pelvis_lr_signals": sig_legacy,
        "wwmi_external_signals": sig_wwmi,
        "has_bip001_pelvis": has_bip_pelvis,
    }

    has_zzz = bool(sig_modern or sig_legacy)
    if (has_zzz and sig_wwmi) or (sig_modern and sig_legacy):
        return "mixed_unsupported", evidence
    if sig_modern:
        return "skn_pelvis_modern", evidence
    if sig_legacy:
        return "legacy_pelvis_lr", evidence
    if sig_wwmi:
        return "wwmi_external", evidence
    return "unknown", evidence


# =============================================================================
# 2. 중복 본 합산(Collapse) & 정확 희소 L1 계산 (순수 NumPy, O(N) 메모리)
# =============================================================================

def collapse_duplicate_bones(I: np.ndarray, W: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """정점별로 동일 본 ID의 양수 가중치를 하나로 합산해 슬롯 내 본 ID 고유성을 100% 보장한다."""
    n, k = I.shape
    w_c = np.where(W > 0.0, W, 0.0).astype(np.float64, copy=True)
    i_c = np.where(w_c > 0.0, I, -1).astype(np.int64, copy=True)

    for a in range(k):
        ia = i_c[:, a]
        for b in range(a + 1, k):
            dup = (ia >= 0) & (ia == i_c[:, b])
            if np.any(dup):
                w_c[:, a] = np.where(dup, w_c[:, a] + w_c[:, b], w_c[:, a])
                w_c[:, b] = np.where(dup, 0.0, w_c[:, b])
                i_c[:, b] = np.where(dup, -1, i_c[:, b])
    return i_c, w_c


def compute_sparse_l1(
    I_u: np.ndarray,
    W_u: np.ndarray,
    I_v: np.ndarray,
    W_v: np.ndarray,
    *,
    already_collapsed: bool = False,
    chunk_size: int = 50000,
) -> np.ndarray:
    """정점 쌍 (u, v) 간의 정확한 희소 웨이트 L1 거리 sum_b |w_u(b) - w_v(b)| ∈ [0, 2]를 계산한다."""
    iu = np.asarray(I_u, dtype=np.int64)
    wu = np.asarray(W_u, dtype=np.float64)
    iv = np.asarray(I_v, dtype=np.int64)
    wv = np.asarray(W_v, dtype=np.float64)

    scalar_mode = (iu.ndim == 1)
    if scalar_mode:
        iu = iu[None, :]
        wu = wu[None, :]
        iv = iv[None, :]
        wv = wv[None, :]

    if not already_collapsed:
        iu, wu = collapse_duplicate_bones(iu, wu)
        iv, wv = collapse_duplicate_bones(iv, wv)

    n_pairs = len(iu)
    out = np.empty(n_pairs, dtype=np.float64)
    for start in range(0, n_pairs, chunk_size):
        end = min(start + chunk_size, n_pairs)
        i_a = iu[start:end]
        w_a = wu[start:end]
        i_b = iv[start:end]
        w_b = wv[start:end]
        match = (i_a[:, :, None] >= 0) & (i_a[:, :, None] == i_b[:, None, :])
        overlap = np.where(match, np.minimum(w_a[:, :, None], w_b[:, None, :]), 0.0).sum(axis=(1, 2))
        vals = w_a.sum(axis=1) + w_b.sum(axis=1) - 2.0 * overlap
        out[start:end] = np.maximum(0.0, vals)

    return out[0:1] if scalar_mode else out


def map_active_bones_compressed(
    I_col: np.ndarray,
    palette: dict[int, str],
) -> tuple[np.ndarray, np.ndarray]:
    """실제 등장한 고유 본 인덱스만 압축 매핑(0..K-1)해 O(N log K) 시간 · O(N+K) 메모리로 카테고리/좌우를 구한다.

    `uint32` 최댓값(4294967295)이 포함돼도 절대 `max_id` 크기의 배열을 할당하지 않는다.
    """
    active_mask = I_col >= 0
    unique_ids = np.unique(I_col[active_mask]) if np.any(active_mask) else np.zeros(0, dtype=np.int64)
    k_cnt = len(unique_ids)

    cat_lut = np.empty(k_cnt + 1, dtype=object)
    side_lut = np.empty(k_cnt + 1, dtype=object)
    for ci, orig_id in enumerate(unique_ids):
        bname = palette.get(int(orig_id))
        if bname is not None:
            cat_lut[ci] = classify_lower_bone(bname)
            side_lut[ci] = bone_side(bname)
        else:
            cat_lut[ci] = "Other"
            side_lut[ci] = "C"
    cat_lut[k_cnt] = "Empty"
    side_lut[k_cnt] = "C"

    I_comp = np.full(I_col.shape, k_cnt, dtype=np.int64)
    if k_cnt > 0:
        I_comp[active_mask] = np.searchsorted(unique_ids, I_col[active_mask])

    return cat_lut[I_comp], side_lut[I_comp]


# =============================================================================
# 3. 입력 파일 · 프로파일 · 팔레트 · IB · Tex · 원시 가중치 엄격 검증
# =============================================================================

def sha256_file(path: Path | None) -> str | None:
    if path is None or not path.is_file():
        return None
    h = hashlib.sha256()
    with path.open("rb") as f:
        while True:
            chunk = f.read(1 << 20)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def load_profile(profile_path: Path | None) -> dict[str, Any]:
    """기본 프로파일에 사용자 JSON 프로파일을 병합하고 모든 스키마·타입·범위를 엄격히 검증한다.

    로더가 사용하지 않는 메타 키(`profile_name`, `description`, `_notes` 등)는 안전하게 무시한다.
    """
    prof = json.loads(json.dumps(DEFAULT_PROFILE))
    if profile_path is not None:
        if not profile_path.is_file():
            raise FileNotFoundError(f"Specified --profile file does not exist: {profile_path}")
        try:
            user = json.loads(profile_path.read_text(encoding="utf-8-sig"))
        except Exception as exc:
            raise ValueError(f"Failed to parse profile JSON ({profile_path.name}): {exc}") from exc
        if not isinstance(user, dict):
            raise ValueError("Profile JSON root must be an object.")

        # thresholds 엄격 검증
        if "thresholds" in user:
            th_user = user["thresholds"]
            if not isinstance(th_user, dict):
                raise ValueError(f"Profile 'thresholds' must be an object, got {type(th_user).__name__}.")
            for tk, tv in th_user.items():
                if not _is_finite_number(tv) or float(tv) < 0.0:
                    raise ValueError(f"Profile thresholds['{tk}'] must be a non-negative finite number, got {tv!r}.")
                prof["thresholds"][tk] = float(tv)

        # texcoord_stride / 별칭 tex_stride 엄격 병합 및 충돌 차단
        has_tc = "texcoord_stride" in user
        has_ts = "tex_stride" in user
        tc_val = user.get("texcoord_stride") if has_tc else None
        ts_val = user.get("tex_stride") if has_ts else None

        if tc_val is not None:
            if not _is_strict_int(tc_val) or tc_val <= 0:
                raise ValueError(f"Profile 'texcoord_stride' must be a positive integer or null, got {tc_val!r}.")
        if ts_val is not None:
            if not _is_strict_int(ts_val) or ts_val <= 0:
                raise ValueError(f"Profile 'tex_stride' must be a positive integer or null, got {ts_val!r}.")
        if tc_val is not None and ts_val is not None and int(tc_val) != int(ts_val):
            raise ValueError(
                f"Conflicting profile strides: 'texcoord_stride' ({tc_val}) != 'tex_stride' ({ts_val})."
            )
        if tc_val is not None:
            prof["texcoord_stride"] = int(tc_val)
        elif ts_val is not None:
            prof["texcoord_stride"] = int(ts_val)
        elif has_tc or has_ts:
            prof["texcoord_stride"] = None

        for k, v in user.items():
            if k in ("thresholds", "tex_stride", "texcoord_stride"):
                continue
            if k in prof:
                prof[k] = v

    # 병합된 최종 프로파일 전 필드 엄격 검증
    # 1) axis_flip: 정확히 3개 원소, 각 원소가 +1 또는 -1
    af = prof.get("axis_flip")
    if not isinstance(af, (list, tuple)) or len(af) != 3:
        raise ValueError(f"Profile 'axis_flip' must be a 3-element list of +1/-1, got {af!r}.")
    af_clean: list[float] = []
    for elem in af:
        if not _is_finite_number(elem) or float(elem) not in (-1.0, 1.0):
            raise ValueError(f"Profile 'axis_flip' elements must be 1 or -1, got {af!r}.")
        af_clean.append(float(elem))
    prof["axis_flip"] = af_clean

    # 2) unit_scale: "auto" 또는 양의 유한 숫자
    us = prof.get("unit_scale")
    if us != "auto":
        if not _is_finite_number(us) or float(us) <= 0.0:
            raise ValueError(f"Profile 'unit_scale' must be 'auto' or a positive finite number, got {us!r}.")
        prof["unit_scale"] = float(us)

    # 3) stride & offset 정수/범위 검증
    for int_key in (
        "position_stride",
        "position_offset",
        "normal_offset",
        "blend_stride",
        "weights_offset",
        "indices_offset",
        "color_offset",
    ):
        val = prof.get(int_key)
        if not _is_strict_int(val):
            raise ValueError(f"Profile '{int_key}' must be an integer, got {val!r}.")

    p_stride = prof["position_stride"]
    p_off = prof["position_offset"]
    n_off = prof["normal_offset"]
    b_stride = prof["blend_stride"]
    w_off = prof["weights_offset"]
    i_off = prof["indices_offset"]
    c_off = prof["color_offset"]

    if p_stride <= 0 or p_off < 0 or n_off < 0 or p_stride < max(p_off + 12, n_off + 12):
        raise ValueError(
            f"Invalid position layout in profile: stride={p_stride}, pos_off={p_off}, nrm_off={n_off}."
        )
    if b_stride <= 0 or w_off < 0 or i_off < 0 or b_stride < max(w_off + 16, i_off + 16):
        raise ValueError(
            f"Invalid blend layout in profile: stride={b_stride}, w_off={w_off}, i_off={i_off}."
        )
    if c_off < 0:
        raise ValueError(f"Profile 'color_offset' must be >= 0, got {c_off}.")

    tc_stride = prof.get("texcoord_stride")
    if tc_stride is not None:
        if not _is_strict_int(tc_stride) or tc_stride <= 0:
            raise ValueError(f"Profile 'texcoord_stride' must be a positive integer or null, got {tc_stride!r}.")
        if c_off + 4 > tc_stride:
            raise ValueError(
                f"Profile 'color_offset' ({c_off}) + 4 exceeds 'texcoord_stride' ({tc_stride})."
            )

    # 4) max_valid_edge_m: 양의 유한 숫자
    max_edge = prof.get("max_valid_edge_m")
    if not _is_finite_number(max_edge) or float(max_edge) <= 0.0:
        raise ValueError(f"Profile 'max_valid_edge_m' must be a positive finite number, got {max_edge!r}.")
    prof["max_valid_edge_m"] = float(max_edge)

    # 5) ib_format: "auto" | "R16_UINT" | "R32_UINT" (대소문자 무관)
    ib_fmt = prof.get("ib_format")
    if not isinstance(ib_fmt, str) or ib_fmt.strip().lower() not in VALID_IB_FORMATS:
        raise ValueError(
            f"Profile 'ib_format' must be one of auto / R16_UINT / R32_UINT, got {ib_fmt!r}."
        )
    prof["ib_format"] = ib_fmt.strip().lower()

    # 6) draw_range: None 또는 허용 키만 포함하는 객체
    dr = prof.get("draw_range")
    if dr is not None:
        if not isinstance(dr, dict):
            raise ValueError(f"Profile 'draw_range' must be an object or null, got {type(dr).__name__}.")
        unknown_dr_keys = sorted(str(k) for k in dr.keys() if k not in VALID_DRAW_RANGE_KEYS)
        if unknown_dr_keys:
            raise ValueError(
                f"Unknown key(s) in profile 'draw_range': {unknown_dr_keys}. "
                f"Allowed keys: {sorted(VALID_DRAW_RANGE_KEYS)}."
            )
        if "first_index" in dr:
            if not _is_strict_int(dr["first_index"]) or dr["first_index"] < 0:
                raise ValueError(f"Profile draw_range.first_index must be a non-negative integer, got {dr['first_index']!r}.")
        if "index_count" in dr and dr["index_count"] is not None:
            if not _is_strict_int(dr["index_count"]) or dr["index_count"] <= 0:
                raise ValueError(f"Profile draw_range.index_count must be a positive integer, got {dr['index_count']!r}.")
            if dr["index_count"] % 3 != 0:
                raise ValueError(f"Profile draw_range.index_count ({dr['index_count']}) must be a multiple of 3.")
        if "base_vertex" in dr:
            if not _is_strict_int(dr["base_vertex"]):
                raise ValueError(f"Profile draw_range.base_vertex must be an integer, got {dr['base_vertex']!r}.")

    # 7) use_full_mesh_landmarks: 엄격 bool 검증 (기본 False — draw_range 밖 완전 격리)
    if not isinstance(prof.get("use_full_mesh_landmarks"), bool):
        raise ValueError(
            f"Profile 'use_full_mesh_landmarks' must be a boolean (true/false), "
            f"got {prof.get('use_full_mesh_landmarks')!r}."
        )

    # 8) thresholds 최종 재검증
    for tk, tv in prof["thresholds"].items():
        if not _is_finite_number(tv) or float(tv) < 0.0:
            raise ValueError(f"Invalid threshold '{tk}': {tv!r}.")

    return prof


def load_palette(palette_path: Path) -> tuple[dict[int, str], dict[int, str]]:
    """palette_to_bone.json을 로드하고 유효 매핑과 잘못된 엔트리(null/비문자열/빈 문자열)를 분리 반환한다."""
    if not palette_path.is_file():
        raise FileNotFoundError(f"Palette file does not exist: {palette_path}")
    try:
        raw = json.loads(palette_path.read_text(encoding="utf-8-sig"))
    except Exception as exc:
        raise ValueError(f"Failed to parse palette JSON ({palette_path.name}): {exc}") from exc

    out: dict[int, str] = {}
    invalid_entries: dict[int, str] = {}

    def _register(idx: int, val: Any) -> None:
        if isinstance(val, dict):
            if "bone" not in val:
                invalid_entries[idx] = "object entry missing 'bone' key"
                return
            bval = val["bone"]
        else:
            bval = val
        if bval is None:
            invalid_entries[idx] = "null bone name"
            return
        if not isinstance(bval, str):
            invalid_entries[idx] = f"non-string bone name ({type(bval).__name__})"
            return
        cleaned = bval.strip()
        if not cleaned:
            invalid_entries[idx] = "empty bone name"
            return
        out[idx] = cleaned

    if isinstance(raw, dict):
        if "palette_to_bone" in raw:
            if not isinstance(raw["palette_to_bone"], dict):
                raise ValueError(f"Invalid 'palette_to_bone' object in {palette_path.name}")
            raw = raw["palette_to_bone"]
        elif "palette" in raw:
            if not isinstance(raw["palette"], dict):
                raise ValueError(f"Invalid 'palette' object in {palette_path.name}")
            raw = raw["palette"]
        for k, v in raw.items():
            if str(k).isdigit():
                _register(int(k), v)
    elif isinstance(raw, list):
        for i, v in enumerate(raw):
            _register(i, v)
    else:
        raise ValueError(f"Unsupported palette JSON structure: {palette_path.name}")

    if not out:
        raise ValueError(f"Empty or invalid bone palette in {palette_path.name}")
    return out, invalid_entries


def read_pos_blend_raw(
    pos_path: Path,
    blend_path: Path,
    profile: dict[str, Any],
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Position.buf와 Blend.buf를 원시 상태(정규화·스케일·축반전 적용 전)로 읽는다.

    Note: `draw_range` 적용 시 드로우 밖 정점의 좌표·NaN이 `unit_scale` 자동 판별이나
    검증 결과에 1비트도 영향을 주지 않도록, 슬라이싱·유한성 검증·단위 판별은 모두
    호출 측(`_prepare_eval_buffers`)에서 활성 정점 집합 기준으로 수행한다.
    """
    if not pos_path.is_file():
        raise FileNotFoundError(f"Position buffer does not exist: {pos_path}")
    if not blend_path.is_file():
        raise FileNotFoundError(f"Blend buffer does not exist: {blend_path}")

    p_stride = int(profile["position_stride"])
    p_off = int(profile["position_offset"])
    n_off = int(profile["normal_offset"])
    b_stride = int(profile["blend_stride"])
    w_off = int(profile["weights_offset"])
    i_off = int(profile["indices_offset"])

    p_bytes = pos_path.read_bytes()
    b_bytes = blend_path.read_bytes()
    if len(p_bytes) == 0 or len(p_bytes) % p_stride != 0:
        raise ValueError(f"{pos_path.name}: size {len(p_bytes)} is empty or not a multiple of stride {p_stride}")
    if len(b_bytes) == 0 or len(b_bytes) % b_stride != 0:
        raise ValueError(f"{blend_path.name}: size {len(b_bytes)} is empty or not a multiple of stride {b_stride}")

    n_pos = len(p_bytes) // p_stride
    n_blend = len(b_bytes) // b_stride
    if n_pos != n_blend:
        raise ValueError(f"Vertex count mismatch: Position={n_pos} vs Blend={n_blend}")

    pb = np.frombuffer(p_bytes, dtype=np.uint8).reshape(n_pos, p_stride)
    bb = np.frombuffer(b_bytes, dtype=np.uint8).reshape(n_pos, b_stride)

    P_raw = np.ascontiguousarray(pb[:, p_off:p_off + 12]).view(np.float32).reshape(n_pos, 3).astype(np.float64)
    N_raw = np.ascontiguousarray(pb[:, n_off:n_off + 12]).view(np.float32).reshape(n_pos, 3).astype(np.float64)
    W_raw = np.ascontiguousarray(bb[:, w_off:w_off + 16]).view(np.float32).reshape(n_pos, 4).astype(np.float64)
    I_raw = np.ascontiguousarray(bb[:, i_off:i_off + 16]).view(np.uint32).reshape(n_pos, 4).astype(np.int64)
    return P_raw, N_raw, W_raw, I_raw


def validate_raw_weights(
    I_raw: np.ndarray,
    W_raw: np.ndarray,
    palette: dict[int, str],
    invalid_palette_entries: dict[int, str] | None = None,
    sum_tol: float = 0.02,
) -> dict[str, Any]:
    """정규화 전 원시 가중치 및 활성 본 인덱스(`w > 0`)를 O(N) 메모리로 전수 검증한다."""
    n = len(W_raw)
    if n == 0:
        return {
            "fatal_invalid": True,
            "fatal_reason": "0 vertices available for weight validation.",
            "nonfinite_weight_verts": 0,
            "negative_weight_verts": 0,
            "zero_sum_verts": 0,
            "sum_drift_verts": 0,
            "duplicate_bone_slot_verts": 0,
            "unmapped_bone_slot_verts": 0,
            "unmapped_bone_ids": [],
        }

    nonfinite_mask = ~np.all(np.isfinite(W_raw), axis=1)
    nonfinite_verts = int(nonfinite_mask.sum())
    if nonfinite_verts > 0:
        return {
            "fatal_invalid": True,
            "fatal_reason": f"Non-finite (NaN/Inf) blend weights on {nonfinite_verts} vertices.",
            "nonfinite_weight_verts": nonfinite_verts,
            "negative_weight_verts": 0,
            "zero_sum_verts": 0,
            "sum_drift_verts": 0,
            "duplicate_bone_slot_verts": 0,
            "unmapped_bone_slot_verts": 0,
            "unmapped_bone_ids": [],
        }

    neg_mask = np.any(W_raw < -1e-6, axis=1)
    neg_verts = int(neg_mask.sum())
    if neg_verts > 0:
        return {
            "fatal_invalid": True,
            "fatal_reason": f"Negative blend weights detected on {neg_verts} vertices.",
            "nonfinite_weight_verts": 0,
            "negative_weight_verts": neg_verts,
            "zero_sum_verts": 0,
            "sum_drift_verts": 0,
            "duplicate_bone_slot_verts": 0,
            "unmapped_bone_slot_verts": 0,
            "unmapped_bone_ids": [],
        }

    w_sum = W_raw.sum(axis=1)
    zero_sum_mask = w_sum < 1e-6
    zero_sum_verts = int(zero_sum_mask.sum())
    if zero_sum_verts == n:
        return {
            "fatal_invalid": True,
            "fatal_reason": "All evaluated vertices have zero blend weight sum.",
            "nonfinite_weight_verts": 0,
            "negative_weight_verts": 0,
            "zero_sum_verts": zero_sum_verts,
            "sum_drift_verts": 0,
            "duplicate_bone_slot_verts": 0,
            "unmapped_bone_slot_verts": 0,
            "unmapped_bone_ids": [],
        }

    # 활성 슬롯(w > 0)의 고유 인덱스만 추출 -> O(N) 메모리 (uint32 최댓값에도 안전)
    active_w = W_raw > 0.0
    used_ids = np.unique(I_raw[active_w]) if np.any(active_w) else np.zeros(0, dtype=np.int64)

    # 활성 본 인덱스가 null / 비문자열 / 빈 문자열 팔레트 엔트리를 가리키면 즉시 INVALID_INPUT
    if invalid_palette_entries:
        bad_active = [
            f"{int(bi)} ({invalid_palette_entries[int(bi)]})"
            for bi in used_ids
            if int(bi) in invalid_palette_entries
        ]
        if bad_active:
            return {
                "fatal_invalid": True,
                "fatal_reason": (
                    "Active bone index mapped to invalid palette value (null/non-string/empty): "
                    + ", ".join(bad_active[:16])
                ),
                "nonfinite_weight_verts": 0,
                "negative_weight_verts": 0,
                "zero_sum_verts": zero_sum_verts,
                "sum_drift_verts": 0,
                "duplicate_bone_slot_verts": 0,
                "unmapped_bone_slot_verts": 0,
                "unmapped_bone_ids": [],
            }

    drift_mask = (~zero_sum_mask) & (np.abs(w_sum - 1.0) > sum_tol)
    sum_drift_verts = int(drift_mask.sum())

    # 중복 본 슬롯 검사 (같은 정점 내 w > 1e-6인 서로 다른 슬롯이 같은 본 ID 참조)
    pos_w = W_raw > 1e-6
    dup_vert_mask = np.zeros(n, dtype=bool)
    for a in range(4):
        for b in range(a + 1, 4):
            dup_vert_mask |= pos_w[:, a] & pos_w[:, b] & (I_raw[:, a] == I_raw[:, b])
    dup_verts = int(dup_vert_mask.sum())

    # 팔레트 미등록 본 인덱스 검사 (w > 0 활성 슬롯 기준)
    pal_set = set(palette.keys())
    unmapped_ids = sorted(int(bi) for bi in used_ids if int(bi) not in pal_set)
    if unmapped_ids:
        unmapped_arr = np.array(unmapped_ids, dtype=np.int64)
        unmapped_slot = active_w & np.isin(I_raw, unmapped_arr)
        unmapped_verts = int(np.any(unmapped_slot, axis=1).sum())
    else:
        unmapped_verts = 0

    return {
        "fatal_invalid": False,
        "fatal_reason": None,
        "nonfinite_weight_verts": 0,
        "negative_weight_verts": 0,
        "zero_sum_verts": zero_sum_verts,
        "sum_drift_verts": sum_drift_verts,
        "duplicate_bone_slot_verts": dup_verts,
        "unmapped_bone_slot_verts": unmapped_verts,
        "unmapped_bone_ids": unmapped_ids[:32],
    }


def _slice_and_check_ib(
    ib_all: np.ndarray,
    n_verts: int,
    draw_range: dict[str, Any] | None,
) -> tuple[np.ndarray, dict[str, int] | None, str | None]:
    """IB 배열에 draw_range 슬라이스 및 base_vertex 가산을 적용하고 3배수·범위 검증을 수행한다."""
    base_v = 0
    dr_meta: dict[str, int] | None = None
    if isinstance(draw_range, dict):
        first = int(draw_range.get("first_index", 0))
        count = int(draw_range["index_count"]) if draw_range.get("index_count") is not None else (len(ib_all) - first)
        base_v = int(draw_range.get("base_vertex", 0))
        if first < 0 or count <= 0 or first + count > len(ib_all):
            return (
                np.zeros(0, dtype=np.int64),
                None,
                f"Profile draw_range [{first}:{first + count}] is empty or exceeds IB length {len(ib_all)}.",
            )
        ib_sl = ib_all[first:first + count]
        dr_meta = {"first_index": first, "index_count": count, "base_vertex": base_v}
    else:
        ib_sl = ib_all

    if len(ib_sl) == 0:
        return np.zeros(0, dtype=np.int64), dr_meta, "IB contains 0 indices."
    if len(ib_sl) % 3 != 0:
        return (
            np.zeros(0, dtype=np.int64),
            dr_meta,
            f"IB index count ({len(ib_sl)}) is not a multiple of 3.",
        )

    idx_shifted = ib_sl + base_v
    min_i = int(idx_shifted.min())
    max_i = int(idx_shifted.max())
    if min_i < 0 or max_i >= n_verts:
        return (
            np.zeros(0, dtype=np.int64),
            dr_meta,
            f"IB contains out-of-range vertex index after base_vertex ({base_v}): "
            f"min={min_i}, max={max_i}, n_verts={n_verts}.",
        )
    return idx_shifted, dr_meta, None


def load_ib_edges_checked(
    ib_path: Path,
    n_verts: int,
    profile: dict[str, Any],
) -> tuple[np.ndarray, dict[str, Any], np.ndarray]:
    """명시적으로 지정된 IB 파일을 엄격 검증 후 엣지, 메타, 고유 활성 정점 ID 집합을 반환한다.

    - 인덱스 수가 3의 배수가 아니거나 범위 초과 인덱스(<0 또는 >=n_verts)가 1개라도 있으면 ValueError.
    - `ib_format == "auto"` 판별 시 반드시 `base_vertex`를 더한 뒤 범위 검사를 수행한다.
    """
    if not ib_path.is_file():
        raise FileNotFoundError(f"Specified --ib file does not exist: {ib_path}")
    raw = ib_path.read_bytes()
    if len(raw) == 0:
        raise ValueError(f"Index buffer is empty: {ib_path.name}")

    fmt = str(profile.get("ib_format", "auto")).strip().lower()
    draw_range = profile.get("draw_range")

    used_fmt: str
    idx_shifted: np.ndarray
    dr_meta: dict[str, int] | None

    if fmt == "r16_uint":
        if len(raw) % 2 != 0:
            raise ValueError(f"IB size {len(raw)} not divisible by 2 for R16_UINT")
        ib_all = np.frombuffer(raw, dtype=np.uint16).astype(np.int64)
        idx_shifted, dr_meta, err = _slice_and_check_ib(ib_all, n_verts, draw_range)
        if err is not None:
            raise ValueError(err)
        used_fmt = "R16_UINT"
    elif fmt == "r32_uint":
        if len(raw) % 4 != 0:
            raise ValueError(f"IB size {len(raw)} not divisible by 4 for R32_UINT")
        ib_all = np.frombuffer(raw, dtype=np.uint32).astype(np.int64)
        idx_shifted, dr_meta, err = _slice_and_check_ib(ib_all, n_verts, draw_range)
        if err is not None:
            raise ValueError(err)
        used_fmt = "R32_UINT"
    elif fmt == "auto":
        err32: str | None = None
        err16: str | None = None
        cand32: tuple[np.ndarray, dict[str, int] | None] | None = None
        cand16: tuple[np.ndarray, dict[str, int] | None] | None = None
        ib32_arr: np.ndarray | None = None

        if len(raw) % 4 == 0:
            ib32_arr = np.frombuffer(raw, dtype=np.uint32).astype(np.int64)
            s32, m32, e32 = _slice_and_check_ib(ib32_arr, n_verts, draw_range)
            if e32 is None:
                cand32 = (s32, m32)
            else:
                err32 = e32
        else:
            err32 = f"IB size {len(raw)} not divisible by 4 for R32_UINT."

        if cand32 is not None:
            idx_shifted, dr_meta = cand32
            used_fmt = "R32_UINT"
        else:
            if len(raw) % 2 == 0:
                ib16 = np.frombuffer(raw, dtype=np.uint16).astype(np.int64)
                s16, m16, e16 = _slice_and_check_ib(ib16, n_verts, draw_range)
                if e16 is None:
                    # R32 범위 초과 버퍼가 우연히 R16으로 오인되는 사고 방지:
                    # 1) 비퇴화 삼각형 0개 차단
                    t16 = s16.reshape(-1, 3)
                    non_deg_16 = int(
                        np.sum((t16[:, 0] != t16[:, 1]) & (t16[:, 1] != t16[:, 2]) & (t16[:, 0] != t16[:, 2]))
                    )
                    if non_deg_16 == 0:
                        err16 = "R16_UINT fallback produced 0 non-degenerate triangles."
                    else:
                        # 2) 4바이트 정렬 버퍼에서 32-bit stride 상위 16비트 0-패딩 시그니처 차단
                        #    (예: uint32 [1, 2, 65536] -> uint16 [1, 0, 2, 0, 0, 1])
                        r32_padding_detected = False
                        r32_pad_detail = ""
                        if len(raw) % 4 == 0 and ib32_arr is not None:
                            u16_chk: np.ndarray | None = None
                            u32_chk: np.ndarray | None = None
                            base_v_chk = 0
                            if isinstance(draw_range, dict):
                                first_chk = int(draw_range.get("first_index", 0))
                                count_chk = (
                                    int(draw_range["index_count"])
                                    if draw_range.get("index_count") is not None
                                    else (len(ib16) - first_chk)
                                )
                                base_v_chk = int(draw_range.get("base_vertex", 0))
                                if first_chk >= 0 and count_chk > 0 and first_chk + count_chk <= len(ib32_arr):
                                    u32_chk = ib32_arr[first_chk:first_chk + count_chk]
                                    u16_chk = ib16[first_chk * 2:(first_chk + count_chk) * 2]
                                elif len(s16) >= 6 and len(s16) % 2 == 0:
                                    u16_chk = ib16[first_chk:first_chk + count_chk]
                                    u32_chk = u16_chk[0::2] + (u16_chk[1::2] << 16)
                            else:
                                u16_chk = ib16
                                u32_chk = ib32_arr

                            if u16_chk is not None and u32_chk is not None and len(u16_chk) >= 6 and len(u16_chk) % 2 == 0:
                                odd_u16 = u16_chk[1::2]
                                odd_zero_ratio = float(np.mean(odd_u16 == 0))
                                u32_shifted = u32_chk + base_v_chk
                                r32_has_oob = bool(np.any((u32_shifted < 0) | (u32_shifted >= n_verts)))

                                deg_tri_cnt = 0
                                tri_has_zero_ratio = 0.0
                                if len(u16_chk) % 3 == 0:
                                    t16_chk = u16_chk.reshape(-1, 3)
                                    tri_has_zero_ratio = float(np.mean(np.any(t16_chk == 0, axis=1)))
                                    deg_tri_cnt = int(
                                        np.sum(
                                            (t16_chk[:, 0] == t16_chk[:, 1])
                                            | (t16_chk[:, 1] == t16_chk[:, 2])
                                            | (t16_chk[:, 0] == t16_chk[:, 2])
                                        )
                                    )

                                sig_high_odd_zero = (odd_zero_ratio >= 0.75) and r32_has_oob
                                sig_r32_stride_padding = (
                                    (odd_zero_ratio >= 0.50)
                                    and r32_has_oob
                                    and (len(u16_chk) % 3 == 0)
                                    and (tri_has_zero_ratio > 0.50)
                                    and (deg_tri_cnt > 0)
                                )
                                if sig_high_odd_zero or sig_r32_stride_padding:
                                    r32_padding_detected = True
                                    r32_pad_detail = (
                                        f"odd_zero={odd_zero_ratio * 100.0:.1f}%, "
                                        f"tri_with_zero={tri_has_zero_ratio * 100.0:.1f}%, "
                                        f"deg_tris={deg_tri_cnt}"
                                    )

                        if r32_padding_detected:
                            raise ValueError(
                                f"손상된 R32 IB 또는 모호한 형식 — ib_format 명시 필요 "
                                f"(R32: {err32}; R16 32-bit padding signature: {r32_pad_detail})"
                            )
                        cand16 = (s16, m16)
                else:
                    err16 = e16
            else:
                err16 = f"IB size {len(raw)} not divisible by 2 for R16_UINT."

            if cand16 is not None:
                idx_shifted, dr_meta = cand16
                used_fmt = "R16_UINT"
            else:
                raise ValueError(
                    f"Failed to validate IB in 'auto' mode (R32: {err32}; R16: {err16})"
                )
    else:
        raise ValueError(f"Unsupported ib_format: {fmt!r}")

    tri_all = idx_shifted.reshape(-1, 3)
    active_vids = np.unique(tri_all)

    non_deg = (tri_all[:, 0] != tri_all[:, 1]) & (tri_all[:, 1] != tri_all[:, 2]) & (tri_all[:, 0] != tri_all[:, 2])
    tri = tri_all[non_deg]
    degenerate_tris = int(len(tri_all) - len(tri))

    if len(tri) == 0:
        edges = np.zeros((0, 2), dtype=np.int64)
    else:
        e = np.vstack([tri[:, [0, 1]], tri[:, [1, 2]], tri[:, [2, 0]]])
        e = np.sort(e, axis=1)
        edges = np.unique(e, axis=0)

    meta = {
        "ib_format": used_fmt,
        "total_triangles": int(len(tri_all)),
        "valid_triangles": int(len(tri)),
        "degenerate_triangles": degenerate_tris,
        "out_of_range_triangles": 0,
        "draw_range": dr_meta,
    }
    return edges, meta, active_vids


def load_tex_color_checked(
    tex_path: Path,
    n_verts: int,
    tex_stride_override: int | None,
    profile: dict[str, Any],
) -> tuple[np.ndarray, int]:
    """명시적으로 지정된 Texcoord.buf에서 COLOR.RGBA(uint8×4)를 로드한다."""
    if tex_stride_override is not None:
        if not _is_strict_int(tex_stride_override) or tex_stride_override <= 0:
            raise ValueError(f"--tex-stride must be a positive integer, got {tex_stride_override!r}")

    if not tex_path.is_file():
        raise FileNotFoundError(f"Specified --tex file does not exist: {tex_path}")
    raw = tex_path.read_bytes()
    if len(raw) == 0:
        raise ValueError(f"Texcoord buffer is empty: {tex_path.name}")

    stride = tex_stride_override if tex_stride_override is not None else profile.get("texcoord_stride")
    if stride is None:
        if len(raw) % n_verts != 0:
            raise ValueError(f"Cannot infer Texcoord stride from {len(raw)} bytes and {n_verts} vertices")
        stride = len(raw) // n_verts

    if not _is_strict_int(stride) or stride <= 0:
        raise ValueError(f"Invalid Texcoord stride: {stride!r}")

    c_off = int(profile["color_offset"])
    if c_off < 0 or stride < c_off + 4 or len(raw) != n_verts * stride:
        raise ValueError(
            f"{tex_path.name}: size {len(raw)} != {n_verts} * {stride} (or stride {stride} < color_offset {c_off} + 4)"
        )
    tb = np.frombuffer(raw, dtype=np.uint8).reshape(n_verts, stride)
    return tb[:, c_off:c_off + 4].copy(), int(stride)


# =============================================================================
# 4. 해부학 9구역 추정 (상체/무기 오탐 방지 + 서브 드로우 랜드마크 폴백 포함)
# =============================================================================

def estimate_lower_zones(
    P: np.ndarray,
    W_col: np.ndarray,
    I_col: np.ndarray,
    palette: dict[int, str],
    *,
    landmark_ref: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None,
) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    """Bip001 Pelvis 가중 중심 Z를 1차 앵커로 사용해 하체 9구역 마스크를 추정한다.

    `draw_range`로 소규모 서브메시(예: 1개 삼각형 패치)만 감사할 때는 `landmark_ref`
    (전체 메시의 유한/정상 정점)를 보조 참조해 해부학적 기준축이 무너지지 않게 한다.
    """
    pel_ids = [idx for idx, name in palette.items() if classify_lower_bone(name) == "Bip001_Pelvis"]

    def _compute_pelvis_weight(I_arr: np.ndarray, W_arr: np.ndarray) -> np.ndarray:
        pw = np.zeros(len(I_arr), dtype=np.float64)
        for pid in pel_ids:
            pw += np.where(I_arr == pid, W_arr, 0.0).sum(axis=1)
        return pw

    P_lm, W_lm, I_lm = P, W_col, I_col
    pel_w = _compute_pelvis_weight(I_lm, W_lm)
    used_full_ref = False

    if landmark_ref is not None and int((pel_w > 0.25).sum()) < 10 and len(landmark_ref[0]) > len(P):
        P_ref, W_ref, I_ref = landmark_ref
        pel_w_ref = _compute_pelvis_weight(I_ref, W_ref)
        z_min_r = float(np.percentile(P_ref[:, 2], 0.5))
        z_max_r = float(np.percentile(P_ref[:, 2], 99.5))
        if int((pel_w_ref > 0.25).sum()) >= 10 or (z_min_r < 0.45 and (z_max_r - z_min_r) >= 0.70) or len(P) < 10:
            P_lm, W_lm, I_lm = P_ref, W_ref, I_ref
            pel_w = pel_w_ref
            used_full_ref = True

    z_min = float(np.percentile(P_lm[:, 2], 0.5))
    z_max = float(np.percentile(P_lm[:, 2], 99.5))
    z_span = z_max - z_min

    if int((pel_w > 0.25).sum()) >= 10:
        m_p = pel_w > 0.25
        z_pelvis = float(np.average(P_lm[m_p, 2], weights=pel_w[m_p]))
        anchor_mode = "pelvis_bone_centroid"
    elif z_min < 0.45 and z_span >= 0.70:
        z_pelvis = z_min + 0.58 * z_span
        anchor_mode = "height_ratio_fallback"
    else:
        z_pelvis = 0.90
        anchor_mode = "no_lower_anchor_fixed_ref"

    if used_full_ref:
        anchor_mode = f"{anchor_mode}_full_mesh_ref"

    z_crotch = z_pelvis - 0.095
    z_butt_peak = z_crotch + 0.065

    pel_band = (P_lm[:, 2] >= z_crotch) & (P_lm[:, 2] <= z_pelvis + 0.08) & (np.abs(P_lm[:, 0]) < 0.24)
    if int(pel_band.sum()) >= 10:
        y_center = 0.5 * (
            float(np.percentile(P_lm[pel_band, 1], 5)) + float(np.percentile(P_lm[pel_band, 1], 95))
        )
        x_hip = float(np.percentile(np.abs(P_lm[pel_band, 0]), 92))
    else:
        y_center = 0.0 if anchor_mode.startswith("no_lower_anchor_fixed_ref") else float(np.median(P_lm[:, 1]))
        x_hip = 0.15
    x_hip = min(max(x_hip, 0.10), 0.23)

    ax, y, z = np.abs(P[:, 0]), P[:, 1], P[:, 2]
    in_lx = ax <= (x_hip + 0.04)
    in_ly = (y >= y_center - 0.18) & (y <= y_center + 0.22)

    zones = {
        "CROTCH_FRONT": (
            (z >= z_crotch + 0.005) & (z <= z_crotch + 0.125)
            & (ax <= 0.11) & (y < y_center - 0.015) & in_ly
        ),
        "CROTCH_BOTTOM": (
            (z >= z_crotch - 0.030) & (z <= z_crotch + 0.030)
            & (ax <= 0.065) & (y >= y_center - 0.075) & (y <= y_center + 0.060)
        ),
        "CROTCH_MIDLINE": (
            (z >= z_crotch - 0.025) & (z <= z_crotch + 0.120)
            & (ax < 0.005) & (y < y_center + 0.020) & in_ly
        ),
        "BUTT_UPPER": (
            (z >= z_butt_peak + 0.035) & (z <= z_butt_peak + 0.120)
            & (ax >= 0.015) & (ax <= x_hip * 0.92) & (y > y_center + 0.020) & in_ly
        ),
        "BUTT_MID": (
            (z >= z_crotch + 0.025) & (z <= z_butt_peak + 0.045)
            & (ax >= 0.020) & (ax <= x_hip * 0.90) & (y > y_center + 0.030) & in_ly
        ),
        "BUTT_FOLD": (
            (z >= z_crotch - 0.025) & (z <= z_crotch + 0.028)
            & (ax >= 0.020) & (ax <= x_hip * 0.85) & (y > y_center + 0.020) & in_ly
        ),
        "BUTT_CLEFT": (
            (z >= z_crotch + 0.005) & (z <= z_butt_peak + 0.075)
            & (ax < 0.020) & (y > y_center + 0.015) & in_ly
        ),
        "TROCHANTER": (
            (z >= z_crotch - 0.010) & (z <= z_butt_peak + 0.075)
            & (ax >= x_hip * 0.72) & in_lx & (y >= y_center - 0.065) & (y <= y_center + 0.065)
        ),
        "UPPER_THIGH": (
            (z >= z_crotch - 0.180) & (z <= z_crotch - 0.025)
            & in_lx & in_ly
        ),
    }
    landmarks = {
        "anchor_mode": anchor_mode,
        "z_min": round(z_min, 4),
        "z_max": round(z_max, 4),
        "z_pelvis": round(z_pelvis, 4),
        "z_crotch": round(z_crotch, 4),
        "z_butt_peak": round(z_butt_peak, 4),
        "y_center": round(y_center, 4),
        "x_hip": round(x_hip, 4),
    }
    return zones, landmarks


# =============================================================================
# 5. 메인 읽기 전용 감사 엔진
# =============================================================================

def _make_invalid_report(
    reason: str,
    input_hashes: dict[str, str | None],
    raw_hygiene: dict[str, Any] | None = None,
) -> dict[str, Any]:
    return {
        "schema_version": SCHEMA_VERSION,
        "tool_version": TOOL_VERSION,
        "overall_status": STATUS_INVALID_INPUT,
        "ok": False,
        "read_only": True,
        "input_hashes": input_hashes,
        "rig_generation": "unknown",
        "rig_evidence": {},
        "coverage": {
            "total_vertices": 0,
            "evaluated_vertex_count": 0,
            "draw_range_applied": False,
            "draw_range": None,
            "body_core_vertices": 0,
            "lower_9_union_vertices": 0,
            "evaluated_edges": 0,
            "has_ib": False,
            "has_tex": False,
            "palette_bone_count": 0,
        },
        "landmarks": None,
        "raw_weight_hygiene": raw_hygiene,
        "checks": {
            "input_validation": {
                "status": STATUS_INVALID_INPUT,
                "summary": reason,
                "metrics": {},
            }
        },
        "skipped_checks": [],
        "issues": [f"INVALID_INPUT: {reason}"],
        "warnings": [],
        "zones": {},
        "notes": [
            "입력 검증 실패로 감사를 중단했습니다. 모든 입력 파일은 읽기 전용으로 유지되었습니다."
        ],
    }


def _prepare_eval_buffers(
    pos_path: Path,
    blend_path: Path,
    profile: dict[str, Any],
    *,
    ib_path: Path | None = None,
    tex_path: Path | None = None,
    tex_stride: int | None = None,
) -> dict[str, Any]:
    """버퍼 로딩 + draw_range 일관 적용 + 유한성 검증을 공통 처리한다."""
    if tex_stride is not None:
        if not _is_strict_int(tex_stride) or tex_stride <= 0:
            raise ValueError(f"--tex-stride must be a positive integer, got {tex_stride!r}")

    draw_range = profile.get("draw_range")
    draw_range_applied = draw_range is not None
    if draw_range_applied and ib_path is None:
        raise ValueError("Profile specifies 'draw_range', which requires --ib to be provided.")

    P_raw_full, N_raw_full, W_raw_full, I_raw_full = read_pos_blend_raw(
        pos_path, blend_path, profile
    )
    n_total = len(P_raw_full)

    edges_full = np.zeros((0, 2), dtype=np.int64)
    ib_meta: dict[str, Any] | None = None
    active_vids: np.ndarray | None = None
    if ib_path is not None:
        edges_full, ib_meta, active_vids = load_ib_edges_checked(ib_path, n_total, profile)

    col_full: np.ndarray | None = None
    tex_stride_used: int | None = None
    if tex_path is not None:
        col_full, tex_stride_used = load_tex_color_checked(tex_path, n_total, tex_stride, profile)

    if draw_range_applied:
        assert active_vids is not None
        if len(active_vids) == 0:
            raise ValueError("Profile draw_range referenced 0 vertices in IB.")
        P_raw_eval = P_raw_full[active_vids]
        N_raw_eval = N_raw_full[active_vids]
        W_raw_eval = W_raw_full[active_vids]
        I_raw_eval = I_raw_full[active_vids]
        col_eval = col_full[active_vids] if col_full is not None else None
        # 엣지 인덱스를 active_vids 기준 0..M-1로 재매핑
        if len(edges_full) > 0:
            edges_eval = np.searchsorted(active_vids, edges_full)
        else:
            edges_eval = edges_full
    else:
        P_raw_eval = P_raw_full
        N_raw_eval = N_raw_full
        W_raw_eval = W_raw_full
        I_raw_eval = I_raw_full
        col_eval = col_full
        edges_eval = edges_full

    if not np.all(np.isfinite(P_raw_eval)):
        raise ValueError("Non-finite (NaN/Inf) values detected in evaluated Position buffer.")
    if not np.all(np.isfinite(N_raw_eval)):
        raise ValueError("Non-finite (NaN/Inf) values detected in evaluated Normal buffer.")

    # unit_scale 자동 판별은 반드시 draw_range 슬라이싱 후 오직 평가 대상 정점(P_raw_eval)만으로 수행
    unit_cfg = profile.get("unit_scale", "auto")
    if unit_cfg == "auto":
        unit_used = 0.01 if (np.ptp(P_raw_eval[:, 2]) > 20.0 or np.ptp(P_raw_eval[:, 1]) > 20.0) else 1.0
    else:
        unit_used = float(unit_cfg)

    flip = np.asarray(profile["axis_flip"], dtype=np.float64)
    P_eval = P_raw_eval * flip * unit_used
    N_eval = N_raw_eval * flip

    # 전체 메시 랜드마크 보조 참조는 기본 꺼 둠(draw_range 밖 완전 격리);
    # 프로파일에 use_full_mesh_landmarks=true를 명시한 경우에만 활성
    use_full_lm = bool(profile.get("use_full_mesh_landmarks", False))
    landmark_ref: tuple[np.ndarray, np.ndarray, np.ndarray] | None = None
    if draw_range_applied and use_full_lm:
        finite_p_full = np.all(np.isfinite(P_raw_full), axis=1)
        ok_w_full = np.all(np.isfinite(W_raw_full), axis=1) & np.all(W_raw_full >= -1e-6, axis=1)
        ok_ref = finite_p_full & ok_w_full
        if int(ok_ref.sum()) > len(P_eval):
            w_r = np.maximum(W_raw_full[ok_ref], 0.0)
            ws = w_r.sum(axis=1, keepdims=True)
            w_rn = np.where(ws > 1e-12, w_r / np.maximum(ws, 1e-12), 0.0)
            i_rc, w_rc = collapse_duplicate_bones(I_raw_full[ok_ref], w_rn)
            P_full_ref = P_raw_full[ok_ref] * flip * unit_used
            landmark_ref = (P_full_ref, w_rc, i_rc)

    return {
        "n_total": n_total,
        "n_eval": len(P_eval),
        "draw_range_applied": draw_range_applied,
        "draw_range_meta": ib_meta["draw_range"] if ib_meta else None,
        "P": P_eval,
        "N": N_eval,
        "W_raw": W_raw_eval,
        "I_raw": I_raw_eval,
        "col": col_eval,
        "tex_stride_used": tex_stride_used,
        "edges": edges_eval,
        "ib_meta": ib_meta,
        "unit_used": unit_used,
        "landmark_ref": landmark_ref,
    }


def audit_lower_body(
    pos_path: str | Path,
    blend_path: str | Path,
    palette_path: str | Path,
    *,
    tex_path: str | Path | None = None,
    ib_path: str | Path | None = None,
    profile_path: str | Path | None = None,
    tex_stride: int | None = None,
    strict_zero_tier1: bool = False,
) -> dict[str, Any]:
    """ZZZ 하체 버퍼 읽기 전용 전수 감사를 수행하고 표준 7-상태 JSON 딕셔너리를 반환한다."""
    p_pos = Path(pos_path)
    p_blend = Path(blend_path)
    p_pal = Path(palette_path)
    p_tex = Path(tex_path) if tex_path is not None else None
    p_ib = Path(ib_path) if ib_path is not None else None
    p_prof = Path(profile_path) if profile_path is not None else None

    input_hashes = {
        "pos_sha256": sha256_file(p_pos),
        "blend_sha256": sha256_file(p_blend),
        "palette_sha256": sha256_file(p_pal),
        "tex_sha256": sha256_file(p_tex),
        "ib_sha256": sha256_file(p_ib),
        "profile_sha256": sha256_file(p_prof),
    }

    # 1) 프로파일·팔레트·필수/지정 선택 버퍼 엄격 선검증 (실패 시 즉시 INVALID_INPUT)
    try:
        profile = load_profile(p_prof)
        palette, invalid_pal_entries = load_palette(p_pal)
        prep = _prepare_eval_buffers(
            p_pos,
            p_blend,
            profile,
            ib_path=p_ib,
            tex_path=p_tex,
            tex_stride=tex_stride,
        )
    except Exception as exc:
        return _make_invalid_report(str(exc), input_hashes)

    n_total = prep["n_total"]
    n_verts = prep["n_eval"]
    draw_range_applied = prep["draw_range_applied"]
    draw_range_meta = prep["draw_range_meta"]
    P = prep["P"]
    W_raw = prep["W_raw"]
    I_raw = prep["I_raw"]
    col_arr = prep["col"]
    tex_stride_used = prep["tex_stride_used"]
    edges = prep["edges"]
    ib_meta = prep["ib_meta"]
    unit_used = prep["unit_used"]
    landmark_ref = prep["landmark_ref"]

    th = profile["thresholds"]

    # 2) 원시 가중치 선검증 (정규화 전, draw_range 적용된 정점 집합 기준!)
    raw_hygiene = validate_raw_weights(
        I_raw,
        W_raw,
        palette,
        invalid_palette_entries=invalid_pal_entries,
        sum_tol=float(th["raw_weight_sum_tol"]),
    )
    if raw_hygiene["fatal_invalid"]:
        return _make_invalid_report(str(raw_hygiene["fatal_reason"]), input_hashes, raw_hygiene)

    # 3) 정규화 및 중복 본 합산(collapse)
    w_sum_raw = W_raw.sum(axis=1, keepdims=True)
    W_norm = np.where(w_sum_raw > 1e-12, W_raw / np.maximum(w_sum_raw, 1e-12), 0.0)
    I_col, W_col = collapse_duplicate_bones(I_raw, W_norm)

    # 4) 본 이름 기반 골격 분류
    rig_gen, rig_evidence = detect_rig_generation(palette)

    # O(N) 압축 매핑으로 카테고리/좌우 룩업 (uint32 최댓값에도 OOM 없음!)
    I_cats, I_sides = map_active_bones_compressed(I_col, palette)

    # 치마·물리 천 정점 제외 바디 코어 마스크
    cloth_w = np.where(I_cats == "Cloth_Physics", W_col, 0.0).sum(axis=1)
    body_core = cloth_w < 0.25

    # 5) 하체 9구역 추정
    zones, landmarks = estimate_lower_zones(P, W_col, I_col, palette, landmark_ref=landmark_ref)
    landmarks["unit_scale_applied"] = unit_used
    palette_cats = {classify_lower_bone(v) for v in palette.values()}

    zone_summary: dict[str, dict[str, Any]] = {}
    zone_raw_pct: dict[str, dict[str, float]] = {}
    lower_union = np.zeros(n_verts, dtype=bool)
    for zname in LOWER_9_ZONES:
        m = zones[zname] & body_core
        lower_union |= m
        cnt = int(m.sum())
        if cnt == 0:
            zone_summary[zname] = {"verts": 0, "weights_pct": {}}
            zone_raw_pct[zname] = {}
            continue
        wm = W_col[m]
        cm = I_cats[m]
        wpct_display: dict[str, float] = {}
        wpct_raw: dict[str, float] = {}
        for c in KEY_REPORT_CATS:
            val_raw = float(np.where(cm == c, wm, 0.0).sum(axis=1).mean() * 100.0)
            wpct_raw[c] = val_raw
            if val_raw >= 0.05:
                wpct_display[c] = round(val_raw, 2)
        zone_summary[zname] = {"verts": cnt, "weights_pct": wpct_display}
        zone_raw_pct[zname] = wpct_raw

    n_body_core = int(body_core.sum())
    n_lower_union = int(lower_union.sum())

    checks: dict[str, dict[str, Any]] = {}
    skipped_checks: list[dict[str, str]] = []
    issues: list[str] = []
    warnings: list[str] = []

    def record_skip(name: str, status: str, reason: str, metrics: dict[str, Any] | None = None) -> None:
        checks[name] = {
            "status": status,
            "summary": reason,
            "metrics": metrics or {},
        }
        skipped_checks.append({"check": name, "status": status, "reason": reason})

    # --- Check 0: 원시 가중치 위생 (모든 골격 공통) ---
    hyg_issues: list[str] = []
    hyg_warns: list[str] = []
    if raw_hygiene["unmapped_bone_slot_verts"] > 0:
        msg = (
            f"UNMAPPED_PALETTE_BONE_INDEX ({raw_hygiene['unmapped_bone_slot_verts']} verts; "
            f"ids={raw_hygiene['unmapped_bone_ids']})"
        )
        hyg_issues.append(msg)
        issues.append(msg)
    if raw_hygiene["zero_sum_verts"] > 0:
        msg = f"RAW_WEIGHT_ZERO_SUM ({raw_hygiene['zero_sum_verts']} verts have weight sum < 1e-6)"
        hyg_issues.append(msg)
        issues.append(msg)
    if raw_hygiene["sum_drift_verts"] > 0:
        msg = (
            f"RAW_WEIGHT_SUM_DRIFT ({raw_hygiene['sum_drift_verts']} verts have "
            f"|sum - 1.0| > {th['raw_weight_sum_tol']})"
        )
        hyg_issues.append(msg)
        issues.append(msg)
    if raw_hygiene["duplicate_bone_slot_verts"] > 0:
        msg = (
            f"DUPLICATE_BONE_SLOTS ({raw_hygiene['duplicate_bone_slot_verts']} verts share "
            f"duplicate bone IDs; collapsed automatically for exact L1/zone math)"
        )
        hyg_warns.append(msg)
        warnings.append(msg)

    hyg_status = STATUS_FAIL if hyg_issues else (STATUS_WARN if hyg_warns else STATUS_PASS)
    checks["raw_weight_hygiene"] = {
        "status": hyg_status,
        "summary": "; ".join(hyg_issues + hyg_warns) if (hyg_issues or hyg_warns) else "Raw weights clean before normalization.",
        "metrics": {k: v for k, v in raw_hygiene.items() if k not in ("fatal_invalid", "fatal_reason")},
    }

    base_coverage = {
        "total_vertices": n_total,
        "evaluated_vertex_count": n_verts,
        "draw_range_applied": draw_range_applied,
        "draw_range": draw_range_meta,
        "body_core_vertices": n_body_core,
        "lower_9_union_vertices": n_lower_union,
        "evaluated_edges": 0,
        "has_ib": p_ib is not None,
        "has_tex": p_tex is not None,
        "palette_bone_count": len(palette),
    }

    # --- 미지원/혼합 골격 안전 분기 (legacy_pelvis_lr / wwmi_external / mixed_unsupported / unknown) ---
    is_supported_rig = (rig_gen == "skn_pelvis_modern")
    if not is_supported_rig:
        if rig_gen == "legacy_pelvis_lr":
            rig_reason = (
                "Detected rig_generation='legacy_pelvis_lr' (Pelvis_L/R, Pelvis_L2/R2, Thigh_fix* 계열); "
                "skn_pelvis_modern (Skn_*_Pelvis_01~04 / FixN) 규칙은 적용 불가 "
                "(Thigh_fix*는 1.000×, Pelvis_L/R는 캐릭터별 0.73~1.00×)."
            )
        elif rig_gen == "mixed_unsupported":
            rig_reason = (
                "Detected rig_generation='mixed_unsupported'; ZZZ와 WWMI(또는 서로 다른 골격 체계) 시그니처가 "
                "동시 감지되어 skn_pelvis_modern 규칙 적용을 안전 중단합니다."
            )
        elif rig_gen == "wwmi_external":
            rig_reason = (
                "Detected rig_generation='wwmi_external'; 외부/WWMI 골격이므로 ZZZ skn_pelvis_modern 규칙은 적용 불가합니다."
            )
        else:
            rig_reason = (
                "Detected rig_generation='unknown'; ZZZ skn_pelvis_modern (Skn_*_Pelvis_01~04 / FixN / RouTui) "
                "본 시그니처를 찾을 수 없습니다."
            )

        for ck in ALL_CORE_CHECKS:
            record_skip(ck, STATUS_UNSUPPORTED_RIG, rig_reason)

        return {
            "schema_version": SCHEMA_VERSION,
            "tool_version": TOOL_VERSION,
            "overall_status": STATUS_UNSUPPORTED_RIG,
            "ok": False,
            "read_only": True,
            "input_hashes": input_hashes,
            "rig_generation": rig_gen,
            "rig_evidence": rig_evidence,
            "coverage": base_coverage,
            "landmarks": landmarks,
            "raw_weight_hygiene": checks["raw_weight_hygiene"]["metrics"],
            "checks": checks,
            "skipped_checks": skipped_checks,
            "issues": issues,
            "warnings": warnings,
            "zones": zone_summary,
            "notes": [
                rig_reason,
                "UNSUPPORTED_RIG 결과를 PASS로 간주하지 마세요. 구형·외부·혼합 골격에 skn_pelvis_modern 압축 본 규칙을 억지 적용하지 마세요.",
            ],
        }

    # --- 하체 9구역 바디 코어 정점 0개 → INCONCLUSIVE 안전 분기 ---
    if n_lower_union == 0:
        inc_reason = (
            "0 lower-body core vertices found across all 9 anatomical zones "
            "(upper-body, hair/face, cloth-only, or coordinate mismatch)."
        )
        for ck in ALL_CORE_CHECKS:
            record_skip(ck, STATUS_INCONCLUSIVE, inc_reason)

        return {
            "schema_version": SCHEMA_VERSION,
            "tool_version": TOOL_VERSION,
            "overall_status": STATUS_INCONCLUSIVE,
            "ok": False,
            "read_only": True,
            "input_hashes": input_hashes,
            "rig_generation": rig_gen,
            "rig_evidence": rig_evidence,
            "coverage": base_coverage,
            "landmarks": landmarks,
            "raw_weight_hygiene": checks["raw_weight_hygiene"]["metrics"],
            "checks": checks,
            "skipped_checks": skipped_checks,
            "issues": issues,
            "warnings": warnings,
            "zones": zone_summary,
            "notes": [
                inc_reason,
                "INCONCLUSIVE 결과를 PASS로 보고하지 마세요. 프로파일의 axis_flip / unit_scale 또는 대상 컴포넌트가 하체 메시인지 확인하세요.",
            ],
        }

    # --- Check 1a: Tier 1 Pelvis_FixN (상시 0.059x 축소 -> FAIL 전용, > 1e-6 전량 차단 기준) ---
    has_fixn_pal = "Pelvis_FixN" in palette_cats
    fixn_w = np.where(I_cats == "Pelvis_FixN", W_col, 0.0).sum(axis=1)
    fixn_verts = int(np.sum((fixn_w > 1e-6) & body_core))
    fixn_max_w = float(fixn_w[body_core].max()) if n_body_core > 0 else 0.0
    if not has_fixn_pal:
        record_skip(
            "tier1_pelvis_fixn",
            STATUS_NOT_EVALUATED,
            "Palette contains no Skn_*_Pelvis_FixN.",
        )
    elif fixn_verts > 0:
        msg = (
            f"TIER1_PELVIS_FIXN_PRESENT (Pelvis_FixN={fixn_verts} verts > 1e-6 on body_core, "
            f"max_w={fixn_max_w:.6f}; constant 0.059x 2-axis collapse, det~0.0035)"
        )
        issues.append(msg)
        checks["tier1_pelvis_fixn"] = {
            "status": STATUS_FAIL,
            "summary": msg,
            "metrics": {
                "pelvis_fixn_verts": fixn_verts,
                "pelvis_fixn_max_weight": round(fixn_max_w, 6),
            },
        }
    else:
        checks["tier1_pelvis_fixn"] = {
            "status": STATUS_PASS,
            "summary": "0 body_core vertices weighted to Skn_*_Pelvis_FixN (> 1e-6).",
            "metrics": {
                "pelvis_fixn_verts": 0,
                "pelvis_fixn_max_weight": round(fixn_max_w, 6),
            },
        }

    # --- Check 1b: Pelvis_Fix (FixN과 별도 본 -> 미검증 WARN 전용) ---
    has_fix_pal = "Pelvis_Fix" in palette_cats
    fix_w = np.where(I_cats == "Pelvis_Fix", W_col, 0.0).sum(axis=1)
    fix_verts = int(np.sum((fix_w > 1e-4) & body_core))
    if has_fix_pal and fix_verts > 0:
        msg = (
            f"PELVIS_FIX_UNVERIFIED (Pelvis_Fix={fix_verts} verts on body_core): "
            f"별도 본 Pelvis_Fix 감지 — 레미엘 전용 FixN(0.059×)과 다르므로 해당 캐릭터 SVD/인게임 확인 후 판단"
        )
        warnings.append(msg)
        checks["pelvis_fix_unverified"] = {
            "status": STATUS_WARN,
            "summary": msg,
            "metrics": {"pelvis_fix_in_palette": True, "pelvis_fix_verts": fix_verts},
        }
    else:
        checks["pelvis_fix_unverified"] = {
            "status": STATUS_PASS,
            "summary": (
                "0 body_core vertices weighted to separate Skn_*_Pelvis_Fix."
                if has_fix_pal
                else "No separate Skn_*_Pelvis_Fix bone in palette."
            ),
            "metrics": {"pelvis_fix_in_palette": has_fix_pal, "pelvis_fix_verts": 0},
        }

    # --- Check 2: Tier 1 Pelvis_01 (원시 float64 판정 + 표본 부족 NOT_EVALUATED + strict 1e-6) ---
    p01_w = np.where(I_cats == "Pelvis_01", W_col, 0.0).sum(axis=1)
    p01_verts = int(np.sum((p01_w > 1e-4) & body_core))
    p01_verts_strict = int(np.sum((p01_w > 1e-6) & body_core))
    p01_body_mean = float(p01_w[body_core].mean()) if n_body_core > 0 else 0.0
    p01_body_max = float(p01_w[body_core].max()) if n_body_core > 0 else 0.0
    p01_lower_mean = float(p01_w[lower_union].mean()) if n_lower_union > 0 else 0.0
    cf_verts = zone_summary["CROTCH_FRONT"]["verts"]
    cf_p01_pct_raw = zone_raw_pct["CROTCH_FRONT"].get("Pelvis_01", 0.0)
    p01_metrics = {
        "pelvis_01_body_verts": p01_verts,
        "pelvis_01_body_verts_gt1e6": p01_verts_strict,
        "pelvis_01_body_mean": round(p01_body_mean, 6),
        "pelvis_01_body_max": round(p01_body_max, 6),
        "crotch_front_verts": cf_verts,
        "crotch_front_pct": round(cf_p01_pct_raw, 4),
    }

    if "Pelvis_01" not in palette_cats:
        record_skip("tier1_pelvis_01", STATUS_NOT_EVALUATED, "Palette contains no Skn_*_Pelvis_01.")
    elif strict_zero_tier1 and (p01_body_mean > 1e-6 or p01_lower_mean > 1e-6 or p01_verts_strict > 0):
        strict_reasons: list[str] = []
        if p01_verts_strict > 0:
            strict_reasons.append(
                f"strict 활성 정점 {p01_verts_strict}개 감지 (max={p01_body_max:.6f}, mean={p01_body_mean:.6f})"
            )
        if p01_body_mean > 1e-6:
            strict_reasons.append(f"body_mean={p01_body_mean:.6f} > 1e-6")
        if p01_lower_mean > 1e-6:
            strict_reasons.append(f"lower_mean={p01_lower_mean:.6f} > 1e-6")
        msg = (
            f"TIER1_PELVIS_01_PRESENT_STRICT ({'; '.join(strict_reasons)}; "
            f"strict_zero_tier1 enabled)"
        )
        issues.append(msg)
        checks["tier1_pelvis_01"] = {
            "status": STATUS_FAIL,
            "summary": msg,
            "metrics": p01_metrics,
        }
    elif cf_verts < 5:
        record_skip(
            "tier1_pelvis_01",
            STATUS_NOT_EVALUATED,
            f"Insufficient CROTCH_FRONT vertices ({cf_verts} < 5) for Pelvis_01 zone evaluation.",
            p01_metrics,
        )
    elif cf_p01_pct_raw > float(th["crotch_front_pelvis01_fail_pct"]):
        msg = (
            f"TIER1_PELVIS_01_EXCESSIVE_CROTCH_FRONT ({cf_p01_pct_raw:.3f}% > "
            f"{th['crotch_front_pelvis01_fail_pct']:.1f}%; 0.0156x front crotch crease collapse)"
        )
        issues.append(msg)
        checks["tier1_pelvis_01"] = {
            "status": STATUS_FAIL,
            "summary": msg,
            "metrics": p01_metrics,
        }
    elif cf_p01_pct_raw > float(th["crotch_front_pelvis01_warn_pct"]):
        msg = (
            f"TIER1_PELVIS_01_ELEVATED_CROTCH_FRONT ({cf_p01_pct_raw:.3f}% > "
            f"{th['crotch_front_pelvis01_warn_pct']:.1f}%; observed reference mean ~13.4% — "
            f"A/B test redirecting Pelvis_01 -> Bip001_Pelvis if front indentation appears)"
        )
        warnings.append(msg)
        checks["tier1_pelvis_01"] = {
            "status": STATUS_WARN,
            "summary": msg,
            "metrics": p01_metrics,
        }
    else:
        checks["tier1_pelvis_01"] = {
            "status": STATUS_PASS,
            "summary": f"CROTCH_FRONT Pelvis_01 = {cf_p01_pct_raw:.3f}% (within safe band).",
            "metrics": p01_metrics,
        }

    # --- Check 3: Tier 2 Pelvis_04 볼륨 보존 (원시 float64 판정 + <5 NOT_EVALUATED) ---
    bm_verts = zone_summary["BUTT_MID"]["verts"]
    bm_p04_raw = zone_raw_pct["BUTT_MID"].get("Pelvis_04", 0.0)
    if "Pelvis_04" not in palette_cats or bm_verts < 5:
        reason = (
            "Palette contains no Skn_*_Pelvis_04."
            if "Pelvis_04" not in palette_cats
            else f"Insufficient BUTT_MID vertices ({bm_verts} < 5) for Pelvis_04 check."
        )
        record_skip("tier2_pelvis_04_volume", STATUS_NOT_EVALUATED, reason, {"butt_mid_verts": bm_verts})
    elif bm_p04_raw < float(th["butt_mid_pelvis04_fail_pct"]):
        msg = (
            f"MISSING_PELVIS_04_VOLUME (BUTT_MID Pelvis_04 = {bm_p04_raw:.3f}% < "
            f"{th['butt_mid_pelvis04_fail_pct']:.1f}%; 원작 15종 모두 활성 유지, 중앙 123.8%, 차단 0건, target ~20-35%)"
        )
        issues.append(msg)
        checks["tier2_pelvis_04_volume"] = {
            "status": STATUS_FAIL,
            "summary": msg,
            "metrics": {"butt_mid_verts": bm_verts, "butt_mid_pelvis04_pct": round(bm_p04_raw, 4)},
        }
    elif bm_p04_raw < float(th["butt_mid_pelvis04_warn_pct"]):
        msg = (
            f"LOW_PELVIS_04_VOLUME (BUTT_MID Pelvis_04 = {bm_p04_raw:.3f}% < "
            f"{th['butt_mid_pelvis04_warn_pct']:.1f}%; 원작 15종 모두 활성 유지, 중앙 123.8%, 차단 0건, reference band ~20-35%)"
        )
        warnings.append(msg)
        checks["tier2_pelvis_04_volume"] = {
            "status": STATUS_WARN,
            "summary": msg,
            "metrics": {"butt_mid_verts": bm_verts, "butt_mid_pelvis04_pct": round(bm_p04_raw, 4)},
        }
    else:
        checks["tier2_pelvis_04_volume"] = {
            "status": STATUS_PASS,
            "summary": f"BUTT_MID Pelvis_04 preserved at {bm_p04_raw:.3f}%.",
            "metrics": {"butt_mid_verts": bm_verts, "butt_mid_pelvis04_pct": round(bm_p04_raw, 4)},
        }

    # --- Check 4: Tier 4 RouTui / Thigh_Shake 보존 (원시 float64 판정 + <5 NOT_EVALUATED) ---
    bf_verts = zone_summary["BUTT_FOLD"]["verts"]
    has_rt_pal = bool({"Thigh_RouTui", "Thigh_Shake"} & palette_cats)
    bf_rt_raw = zone_raw_pct["BUTT_FOLD"].get("Thigh_RouTui", 0.0)
    bf_sh_raw = zone_raw_pct["BUTT_FOLD"].get("Thigh_Shake", 0.0)
    bf_comb_raw = bf_rt_raw + bf_sh_raw
    if not has_rt_pal or bf_verts < 5:
        reason = (
            "Palette contains neither Skn_*_RouTui nor Skn_*_Thigh_Shake."
            if not has_rt_pal
            else f"Insufficient BUTT_FOLD vertices ({bf_verts} < 5)."
        )
        record_skip("tier4_routui_shake_volume", STATUS_NOT_EVALUATED, reason, {"butt_fold_verts": bf_verts})
    elif bf_comb_raw < float(th["butt_fold_routui_shake_warn_pct"]):
        msg = (
            f"LOW_ROUTUI_SHAKE_VOLUME (BUTT_FOLD RouTui+Shake = {bf_comb_raw:.3f}% < "
            f"{th['butt_fold_routui_shake_warn_pct']:.1f}%; reference band ~24-35%)"
        )
        warnings.append(msg)
        checks["tier4_routui_shake_volume"] = {
            "status": STATUS_WARN,
            "summary": msg,
            "metrics": {
                "butt_fold_verts": bf_verts,
                "routui_pct": round(bf_rt_raw, 4),
                "shake_pct": round(bf_sh_raw, 4),
                "combined_pct": round(bf_comb_raw, 4),
            },
        }
    else:
        checks["tier4_routui_shake_volume"] = {
            "status": STATUS_PASS,
            "summary": f"BUTT_FOLD RouTui+Shake = {bf_comb_raw:.3f}%.",
            "metrics": {
                "butt_fold_verts": bf_verts,
                "routui_pct": round(bf_rt_raw, 4),
                "shake_pct": round(bf_sh_raw, 4),
                "combined_pct": round(bf_comb_raw, 4),
            },
        }

    # --- Check 5: Spine / Spine1 / Spine2 하체 과침투 (원시 float64 + 유효 구역 0개 시 NOT_EVALUATED) ---
    spine_target_zones = ("CROTCH_FRONT", "CROTCH_MIDLINE", "BUTT_MID", "BUTT_UPPER")
    spine_metrics: dict[str, dict[str, Any]] = {}
    spine_raw_totals: dict[str, float] = {}
    spine_valid_zones = 0
    for z_chk in spine_target_zones:
        zcnt = zone_summary[z_chk]["verts"]
        zr = zone_raw_pct[z_chk]
        s0_raw = zr.get("Bip001_Spine", 0.0)
        s1_raw = zr.get("Bip001_Spine1", 0.0)
        s2_raw = zr.get("Bip001_Spine2", 0.0)
        st_raw = s0_raw + s1_raw + s2_raw
        spine_raw_totals[z_chk] = st_raw
        if zcnt >= 5:
            spine_valid_zones += 1
        spine_metrics[z_chk] = {
            "Spine": round(s0_raw, 4),
            "Spine1": round(s1_raw, 4),
            "Spine2": round(s2_raw, 4),
            "total_pct": round(st_raw, 4),
            "verts": zcnt,
        }

    if spine_valid_zones == 0:
        record_skip(
            "spine_lower_bleed",
            STATUS_NOT_EVALUATED,
            "0 of 4 spine-checked zones (CROTCH_FRONT, CROTCH_MIDLINE, BUTT_MID, BUTT_UPPER) have >= 5 vertices.",
            spine_metrics,
        )
    else:
        spine_fails: list[str] = []
        spine_warns: list[str] = []
        if zone_summary["CROTCH_FRONT"]["verts"] >= 5:
            v = spine_raw_totals["CROTCH_FRONT"]
            if v > float(th["spine_crotch_front_fail_pct"]):
                spine_fails.append(f"CROTCH_FRONT Spine_total={v:.3f}% > {th['spine_crotch_front_fail_pct']:.1f}%")
            elif v > float(th["spine_crotch_front_warn_pct"]):
                spine_warns.append(f"CROTCH_FRONT Spine_total={v:.3f}% > {th['spine_crotch_front_warn_pct']:.1f}%")
        if zone_summary["CROTCH_MIDLINE"]["verts"] >= 5:
            v = spine_raw_totals["CROTCH_MIDLINE"]
            if v > float(th["spine_crotch_midline_fail_pct"]):
                spine_fails.append(f"CROTCH_MIDLINE Spine_total={v:.3f}% > {th['spine_crotch_midline_fail_pct']:.1f}%")
            elif v > float(th["spine_crotch_midline_warn_pct"]):
                spine_warns.append(f"CROTCH_MIDLINE Spine_total={v:.3f}% > {th['spine_crotch_midline_warn_pct']:.1f}%")
        if zone_summary["BUTT_MID"]["verts"] >= 5:
            v = spine_raw_totals["BUTT_MID"]
            if v > float(th["spine_butt_mid_fail_pct"]):
                spine_fails.append(f"BUTT_MID Spine_total={v:.3f}% > {th['spine_butt_mid_fail_pct']:.1f}%")
        if zone_summary["BUTT_UPPER"]["verts"] >= 5:
            v = spine_raw_totals["BUTT_UPPER"]
            if v > float(th["spine_butt_upper_warn_pct"]):
                spine_warns.append(f"BUTT_UPPER Spine_total={v:.3f}% > {th['spine_butt_upper_warn_pct']:.1f}%")

        if spine_fails:
            msg = "SPINE_OVERBLEED_LOWER_BODY (" + "; ".join(spine_fails) + ")"
            issues.append(msg)
            checks["spine_lower_bleed"] = {"status": STATUS_FAIL, "summary": msg, "metrics": spine_metrics}
        elif spine_warns:
            msg = "SPINE_ELEVATED_LOWER_BODY (" + "; ".join(spine_warns) + ")"
            warnings.append(msg)
            checks["spine_lower_bleed"] = {"status": STATUS_WARN, "summary": msg, "metrics": spine_metrics}
        else:
            checks["spine_lower_bleed"] = {
                "status": STATUS_PASS,
                "summary": "Spine/Spine1/Spine2 isolated cleanly from lower-body core.",
                "metrics": spine_metrics,
            }

    # --- Check 6: L↔R 교차 오염 (|X| > 8mm, 원시 float64 판정) ---
    lr_mask_L = lower_union & (P[:, 0] > 0.008)
    lr_mask_R = lower_union & (P[:, 0] < -0.008)
    bleed_L = (
        np.where(I_sides[lr_mask_L] == "R", W_col[lr_mask_L], 0.0).sum(axis=1) >= 0.01
        if np.any(lr_mask_L)
        else np.zeros(0, dtype=bool)
    )
    bleed_R = (
        np.where(I_sides[lr_mask_R] == "L", W_col[lr_mask_R], 0.0).sum(axis=1) >= 0.01
        if np.any(lr_mask_R)
        else np.zeros(0, dtype=bool)
    )
    lr_total = int(lr_mask_L.sum() + lr_mask_R.sum())
    lr_bleed_cnt = int(bleed_L.sum() + bleed_R.sum())
    if lr_total == 0:
        record_skip("lr_cross_bleed", STATUS_NOT_EVALUATED, "No lower-body vertices outside |X| <= 8mm.")
    else:
        lr_bleed_pct_raw = 100.0 * lr_bleed_cnt / lr_total
        lr_metrics = {
            "evaluated_verts": lr_total,
            "bleed_verts": lr_bleed_cnt,
            "bleed_pct": round(lr_bleed_pct_raw, 4),
        }
        if lr_bleed_pct_raw > float(th["lr_bleed_fail_pct"]):
            msg = f"LR_CROSS_BLEED_HIGH ({lr_bleed_pct_raw:.3f}% > {th['lr_bleed_fail_pct']:.1f}% on |X|>8mm)"
            issues.append(msg)
            checks["lr_cross_bleed"] = {"status": STATUS_FAIL, "summary": msg, "metrics": lr_metrics}
        elif lr_bleed_pct_raw > float(th["lr_bleed_warn_pct"]):
            msg = f"LR_CROSS_BLEED_ELEVATED ({lr_bleed_pct_raw:.3f}% > {th['lr_bleed_warn_pct']:.1f}% on |X|>8mm)"
            warnings.append(msg)
            checks["lr_cross_bleed"] = {"status": STATUS_WARN, "summary": msg, "metrics": lr_metrics}
        else:
            checks["lr_cross_bleed"] = {
                "status": STATUS_PASS,
                "summary": f"L/R cross-bleed on |X|>8mm is {lr_bleed_pct_raw:.3f}%.",
                "metrics": lr_metrics,
            }

    # --- Check 7: 4뼈 활성률 (원시 float64 판정) ---
    active_bones_lower = np.sum((I_col[lower_union] >= 0) & (W_col[lower_union] > 1e-4), axis=1)
    four_bone_ratio_raw = float(np.mean(active_bones_lower >= 4) * 100.0)
    mean_bones_raw = float(np.mean(active_bones_lower))
    bone_dist = {
        f"pct_{k}_bone": round(float(np.mean(active_bones_lower == k) * 100.0), 2) for k in range(1, 5)
    }
    fb_metrics = {
        "evaluated_verts": n_lower_union,
        "four_bone_ratio_pct": round(four_bone_ratio_raw, 2),
        "mean_bones_per_vert": round(mean_bones_raw, 3),
        **bone_dist,
    }
    if four_bone_ratio_raw < float(th["four_bone_warn_pct"]):
        msg = (
            f"LOW_FOUR_BONE_DENSITY ({four_bone_ratio_raw:.2f}% < {th['four_bone_warn_pct']:.1f}%; "
            f"vanilla mean ~56.4%, Kanou reference ~75.0%)"
        )
        warnings.append(msg)
        checks["four_bone_density"] = {"status": STATUS_WARN, "summary": msg, "metrics": fb_metrics}
    else:
        checks["four_bone_density"] = {
            "status": STATUS_PASS,
            "summary": f"4-bone active ratio = {four_bone_ratio_raw:.1f}% (mean {mean_bones_raw:.2f} bones/vert).",
            "metrics": fb_metrics,
        }

    # --- Check 8: 엣지 희소 L1 경사도 (--ib 제공 시, 원시 float64 판정) ---
    evaluated_edges = 0
    if p_ib is None:
        record_skip("edge_l1_gradient", STATUS_NOT_EVALUATED, "No --ib index buffer provided.")
    else:
        e_in = lower_union[edges[:, 0]] & lower_union[edges[:, 1]] if len(edges) > 0 else np.zeros(0, dtype=bool)
        le = edges[e_in] if len(edges) > 0 else edges
        max_e_len = float(profile["max_valid_edge_m"])
        skipped_spike_edges = 0
        if len(le) > 0:
            e_lens = np.linalg.norm(P[le[:, 0]] - P[le[:, 1]], axis=1)
            ok_len = e_lens <= max_e_len
            skipped_spike_edges = int(np.sum(~ok_len))
            le = le[ok_len]

        evaluated_edges = int(len(le))
        if evaluated_edges == 0:
            record_skip(
                "edge_l1_gradient",
                STATUS_NOT_EVALUATED,
                "IB provided but 0 valid lower-body edges found inside the 9 zones.",
                {"ib_meta": ib_meta, "skipped_spike_edges": skipped_spike_edges},
            )
        else:
            l1_vals = compute_sparse_l1(
                I_col[le[:, 0]],
                W_col[le[:, 0]],
                I_col[le[:, 1]],
                W_col[le[:, 1]],
                already_collapsed=True,
            )
            mean_l1_raw = float(l1_vals.mean())
            p95_l1_raw = float(np.percentile(l1_vals, 95))
            max_l1_raw = float(l1_vals.max())
            gt06_pct_raw = float(np.mean(l1_vals > 0.6) * 100.0)
            l1_metrics = {
                "evaluated_edges": evaluated_edges,
                "skipped_spike_edges": skipped_spike_edges,
                "mean_l1": round(mean_l1_raw, 4),
                "p95_l1": round(p95_l1_raw, 4),
                "max_l1": round(max_l1_raw, 4),
                "gt_06_pct": round(gt06_pct_raw, 4),
                "ib_meta": ib_meta,
            }
            if gt06_pct_raw > float(th["edge_l1_gt06_fail_pct"]):
                msg = (
                    f"SEVERE_EDGE_L1_DISCONTINUITY ({gt06_pct_raw:.3f}% edges > 0.6; "
                    f"mean_l1={mean_l1_raw:.4f}, max_l1={max_l1_raw:.4f})"
                )
                issues.append(msg)
                checks["edge_l1_gradient"] = {"status": STATUS_FAIL, "summary": msg, "metrics": l1_metrics}
            elif gt06_pct_raw > float(th["edge_l1_gt06_warn_pct"]) or mean_l1_raw > float(th["edge_l1_mean_warn"]):
                msg = (
                    f"ELEVATED_EDGE_L1_GRADIENT (gt_06={gt06_pct_raw:.3f}%, mean_l1={mean_l1_raw:.4f}; "
                    f"reference mean 0.08-0.13, >0.6 < 0.2%)"
                )
                warnings.append(msg)
                checks["edge_l1_gradient"] = {"status": STATUS_WARN, "summary": msg, "metrics": l1_metrics}
            else:
                checks["edge_l1_gradient"] = {
                    "status": STATUS_PASS,
                    "summary": f"Smooth weight gradient (mean_l1={mean_l1_raw:.4f}, gt_06={gt06_pct_raw:.3f}%).",
                    "metrics": l1_metrics,
                }

    # --- Check 9: 하체 버텍스 컬러 COLOR.RGBA 위생 (--tex 제공 시, 원시 float64 + B Bit 5 병기) ---
    if p_tex is None or col_arr is None:
        record_skip("vcolor_lower_hygiene", STATUS_NOT_EVALUATED, "No --tex Texcoord buffer provided.")
    else:
        c_sub = col_arr[lower_union]
        r_vals = c_sub[:, 0]
        g_vals = c_sub[:, 1]
        b_vals = c_sub[:, 2]
        a_vals = c_sub[:, 3]

        r_mean_raw = float(r_vals.mean())
        r_median_raw = float(np.median(r_vals))
        r_zero_pct_raw = float(np.mean(r_vals == 0) * 100.0)
        g_mean_raw = float(g_vals.mean())
        g_127_128_pct_raw = float(np.mean((g_vals == 127) | (g_vals == 128)) * 100.0)
        g_ge_250_pct_raw = float(np.mean(g_vals >= 250) * 100.0)
        b_gt_0_pct_raw = float(np.mean(b_vals > 0) * 100.0)
        b_bit5_pct_raw = float(np.mean((b_vals & 0x20) != 0) * 100.0)
        a_eq_0_pct_raw = float(np.mean(a_vals == 0) * 100.0)

        vc_metrics = {
            "evaluated_verts": int(len(c_sub)),
            "tex_stride": tex_stride_used,
            "R_mean": round(r_mean_raw, 2),
            "R_median": round(r_median_raw, 1),
            "R_zero_pct": round(r_zero_pct_raw, 2),
            "G_mean": round(g_mean_raw, 2),
            "G_127_128_pct": round(g_127_128_pct_raw, 2),
            "G_ge_250_pct": round(g_ge_250_pct_raw, 2),
            "B_gt_0_pct": round(b_gt_0_pct_raw, 4),
            "B_bit5_pct": round(b_bit5_pct_raw, 4),
            "A_eq_0_pct": round(a_eq_0_pct_raw, 2),
        }
        vc_fails: list[str] = []
        vc_warns: list[str] = []
        b_fail_th = float(th["color_b_gt0_fail_pct"])
        b_warn_th = float(th["color_b_gt0_warn_pct"])
        if b_gt_0_pct_raw > b_fail_th or b_bit5_pct_raw > b_fail_th:
            b_reasons: list[str] = []
            if b_gt_0_pct_raw > b_fail_th:
                b_reasons.append(f"B>0={b_gt_0_pct_raw:.3f}% > {b_fail_th:.1f}%")
            if b_bit5_pct_raw > b_fail_th:
                b_reasons.append(f"B_bit5={b_bit5_pct_raw:.3f}% > {b_fail_th:.1f}%")
            else:
                b_reasons.append(f"B_bit5={b_bit5_pct_raw:.3f}% (실측)")
            vc_fails.append(
                f"BODY_COLOR_B_NONZERO ({'; '.join(b_reasons)}; "
                f"ZZZ body/garment COLOR.B must be 0 to prevent Bit-5 shading flattening)"
            )
        elif b_gt_0_pct_raw > b_warn_th or b_bit5_pct_raw > b_warn_th:
            b_reasons = []
            if b_gt_0_pct_raw > b_warn_th:
                b_reasons.append(f"B>0={b_gt_0_pct_raw:.3f}% > {b_warn_th:.1f}%")
            if b_bit5_pct_raw > b_warn_th:
                b_reasons.append(f"B_bit5={b_bit5_pct_raw:.3f}% > {b_warn_th:.1f}%")
            else:
                b_reasons.append(f"B_bit5={b_bit5_pct_raw:.3f}% (실측)")
            vc_warns.append(f"BODY_COLOR_B_NONZERO_MINOR ({'; '.join(b_reasons)})")

        if g_ge_250_pct_raw > float(th["color_g_ge250_warn_pct"]):
            vc_warns.append(
                f"HIGH_COLOR_G_GE250 ({g_ge_250_pct_raw:.2f}% >= 250; risks backface Z-bias dark spots on dense meshes)"
            )
        if g_127_128_pct_raw < float(th["color_g_127_128_warn_pct"]):
            vc_warns.append(
                f"LOW_COLOR_G_127_128 ({g_127_128_pct_raw:.2f}% < {th['color_g_127_128_warn_pct']:.1f}%; "
                f"reference neutral Z-bias G=127-128 is ~96%)"
            )
        if a_eq_0_pct_raw < float(th["color_a_eq0_warn_pct"]):
            vc_warns.append(
                f"NONZERO_COLOR_A ({100.0 - a_eq_0_pct_raw:.2f}% != 0; ZZZ lower body expects A=0)"
            )
        if r_mean_raw > float(th["color_r_high_warn"]):
            vc_warns.append(
                f"THICK_COLOR_R_OUTLINE (R_mean={r_mean_raw:.2f} > {th['color_r_high_warn']:.1f}; "
                f"vanilla ~128, reference slim band ~75-93)"
            )

        if vc_fails:
            issues.extend(vc_fails)
            warnings.extend(vc_warns)
            checks["vcolor_lower_hygiene"] = {
                "status": STATUS_FAIL,
                "summary": "; ".join(vc_fails + vc_warns),
                "metrics": vc_metrics,
            }
        elif vc_warns:
            warnings.extend(vc_warns)
            checks["vcolor_lower_hygiene"] = {
                "status": STATUS_WARN,
                "summary": "; ".join(vc_warns),
                "metrics": vc_metrics,
            }
        else:
            checks["vcolor_lower_hygiene"] = {
                "status": STATUS_PASS,
                "summary": (
                    f"COLOR clean (R_mean={vc_metrics['R_mean']}, G_127_128={vc_metrics['G_127_128_pct']}%, "
                    f"B>0={vc_metrics['B_gt_0_pct']}%, B_bit5={vc_metrics['B_bit5_pct']}%, "
                    f"A==0={vc_metrics['A_eq_0_pct']}%)."
                ),
                "metrics": vc_metrics,
            }

    # --- 최종 상태 집계 ---
    statuses = [c["status"] for c in checks.values()]
    if STATUS_FAIL in statuses:
        overall = STATUS_FAIL
        ok = False
    elif STATUS_WARN in statuses:
        overall = STATUS_WARN
        ok = True
    else:
        overall = STATUS_PASS
        ok = True

    notes = [
        "버퍼 감사는 오프라인 정적 점검입니다. 인게임 동작(Idle/Run/Sprint/Dodge/Basic attack) 확인 전에는 완료로 선언하지 마세요.",
    ]
    if skipped_checks:
        names = ", ".join(s["check"] for s in skipped_checks)
        notes.append(f"미평가(NOT_EVALUATED) 항목이 있습니다({names}). 미평가 항목을 PASS로 간주하지 마세요.")

    base_coverage["evaluated_edges"] = evaluated_edges
    return {
        "schema_version": SCHEMA_VERSION,
        "tool_version": TOOL_VERSION,
        "overall_status": overall,
        "ok": ok,
        "read_only": True,
        "input_hashes": input_hashes,
        "rig_generation": rig_gen,
        "rig_evidence": rig_evidence,
        "coverage": base_coverage,
        "landmarks": landmarks,
        "raw_weight_hygiene": checks["raw_weight_hygiene"]["metrics"],
        "checks": checks,
        "skipped_checks": skipped_checks,
        "issues": issues,
        "warnings": warnings,
        "zones": zone_summary,
        "notes": notes,
    }


# =============================================================================
# 6. 무팔레트 정수 버텍스 그룹 ID 추정 모드 (--inspect-groups)
# =============================================================================

def inspect_vertex_groups(
    pos_path: str | Path,
    blend_path: str | Path,
    *,
    tex_path: str | Path | None = None,
    ib_path: str | Path | None = None,
    profile_path: str | Path | None = None,
    palette_path: str | Path | None = None,
    tex_stride: int | None = None,
) -> dict[str, Any]:
    """팔레트 JSON 없이도 하체 대역 정수 버텍스 그룹 ID의 3D 무게중심·대칭성·9구역 점유율·역할 후보를 추정한다."""
    p_pos = Path(pos_path)
    p_blend = Path(blend_path)
    p_tex = Path(tex_path) if tex_path is not None else None
    p_ib = Path(ib_path) if ib_path is not None else None
    p_prof = Path(profile_path) if profile_path is not None else None
    p_pal = Path(palette_path) if palette_path is not None else None

    input_hashes = {
        "pos_sha256": sha256_file(p_pos),
        "blend_sha256": sha256_file(p_blend),
        "palette_sha256": sha256_file(p_pal),
        "tex_sha256": sha256_file(p_tex),
        "ib_sha256": sha256_file(p_ib),
        "profile_sha256": sha256_file(p_prof),
    }

    try:
        profile = load_profile(p_prof)
        opt_palette: dict[int, str] = {}
        if p_pal is not None:
            opt_palette, _ = load_palette(p_pal)
        prep = _prepare_eval_buffers(
            p_pos,
            p_blend,
            profile,
            ib_path=p_ib,
            tex_path=p_tex,
            tex_stride=tex_stride,
        )
    except Exception as exc:
        return _make_invalid_report(str(exc), input_hashes)

    P = prep["P"]
    W_raw = prep["W_raw"]
    I_raw = prep["I_raw"]
    n_total = prep["n_total"]
    n_verts = prep["n_eval"]

    if not np.all(np.isfinite(W_raw)):
        return _make_invalid_report("Non-finite (NaN/Inf) blend weights detected.", input_hashes)
    if np.any(W_raw < -1e-6):
        return _make_invalid_report("Negative blend weights detected.", input_hashes)
    w_sum = W_raw.sum(axis=1, keepdims=True)
    if np.all(w_sum < 1e-6):
        return _make_invalid_report("All evaluated vertices have zero blend weight sum.", input_hashes)

    W_norm = np.where(w_sum > 1e-12, W_raw / np.maximum(w_sum, 1e-12), 0.0)
    I_col, W_col = collapse_duplicate_bones(I_raw, W_norm)

    zones, landmarks = estimate_lower_zones(
        P, W_col, I_col, opt_palette, landmark_ref=prep["landmark_ref"]
    )
    landmarks["unit_scale_applied"] = prep["unit_used"]

    lower_union = np.zeros(n_verts, dtype=bool)
    for zname in LOWER_9_ZONES:
        lower_union |= zones[zname]

    z_crotch = float(landmarks["z_crotch"])
    z_pelvis = float(landmarks["z_pelvis"])
    y_center = float(landmarks["y_center"])

    if int(lower_union.sum()) > 0:
        band_mask = lower_union
        band_source = "lower_9_zones"
    else:
        wide_band = (P[:, 2] >= z_crotch - 0.25) & (P[:, 2] <= z_pelvis + 0.15)
        if int(wide_band.sum()) > 0:
            band_mask = wide_band
            band_source = "lower_z_band_fallback"
        else:
            band_mask = np.ones(n_verts, dtype=bool)
            band_source = "all_vertices_fallback"

    P_b = P[band_mask]
    I_b = I_col[band_mask]
    W_b = W_col[band_mask]

    active_b = (I_b >= 0) & (W_b > 1e-4)
    unique_gids = np.unique(I_b[active_b]) if np.any(active_b) else np.zeros(0, dtype=np.int64)

    # 각 9구역 정점 수 사전 계산
    zone_counts = {zn: int(zones[zn].sum()) for zn in LOWER_9_ZONES}

    groups: list[dict[str, Any]] = []
    for gid_np in unique_gids:
        gid = int(gid_np)
        gw_band = np.where(I_b == gid, W_b, 0.0).sum(axis=1)
        w_total = float(gw_band.sum())
        if w_total <= 1e-6:
            continue
        vcnt = int(np.sum(gw_band > 1e-4))
        cx = float(np.dot(P_b[:, 0], gw_band) / w_total)
        cy = float(np.dot(P_b[:, 1], gw_band) / w_total)
        cz = float(np.dot(P_b[:, 2], gw_band) / w_total)
        is_sym = abs(cx) < 0.012
        est_side = "C" if is_sym else ("L" if cx > 0.0 else "R")

        # 9구역별 평균 점유율(%)
        gw_all = np.where(I_col == gid, W_col, 0.0).sum(axis=1)
        z_shares_raw: dict[str, float] = {}
        z_shares_disp: dict[str, float] = {}
        for zn in LOWER_9_ZONES:
            zc = zone_counts[zn]
            if zc == 0:
                continue
            pct = float(gw_all[zones[zn]].mean() * 100.0)
            z_shares_raw[zn] = pct
            if pct >= 0.5:
                z_shares_disp[zn] = round(pct, 2)

        sorted_zones = sorted(z_shares_raw.items(), key=lambda kv: kv[1], reverse=True)
        top_zones = [zn for zn, val in sorted_zones[:3] if val >= 1.0]

        # 휴리스틱 역할 후보 추정
        candidates: list[str] = []
        cf_pct = z_shares_raw.get("CROTCH_FRONT", 0.0)
        cm_pct = z_shares_raw.get("CROTCH_MIDLINE", 0.0)
        cb_pct = z_shares_raw.get("CROTCH_BOTTOM", 0.0)
        bm_pct = z_shares_raw.get("BUTT_MID", 0.0)
        bu_pct = z_shares_raw.get("BUTT_UPPER", 0.0)
        bf_pct = z_shares_raw.get("BUTT_FOLD", 0.0)
        bc_pct = z_shares_raw.get("BUTT_CLEFT", 0.0)
        tr_pct = z_shares_raw.get("TROCHANTER", 0.0)
        ut_pct = z_shares_raw.get("UPPER_THIGH", 0.0)

        top1 = top_zones[0] if top_zones else None
        if is_sym and (cm_pct >= 15.0 or bc_pct >= 15.0 or (z_crotch - 0.03 <= cz <= z_pelvis + 0.06 and (cf_pct + bm_pct + bu_pct) >= 15.0)):
            candidates.append("Bip001_Pelvis 후보")
        if is_sym and cz > z_pelvis + 0.02 and (bu_pct >= 8.0 or cm_pct >= 3.0) and "Bip001_Pelvis 후보" not in candidates:
            candidates.append("Bip001_Spine 후보")
        if (not is_sym) and cy < (y_center - 0.015) and (cf_pct >= 2.0 or top1 == "CROTCH_FRONT"):
            candidates.append("Pelvis_01 후보")
        if (not is_sym) and cy > (y_center + 0.030) and (bm_pct >= 4.0 or top1 == "BUTT_MID"):
            candidates.append("Pelvis_04 후보")
        if (not is_sym) and (z_crotch - 0.10 <= cz <= z_crotch + 0.06) and (bf_pct >= 4.0 or cb_pct >= 4.0 or top1 in ("BUTT_FOLD", "CROTCH_BOTTOM")):
            candidates.append("RouTui 후보")
        if (not is_sym) and (ut_pct >= 5.0 or tr_pct >= 5.0 or cz < z_crotch - 0.02):
            candidates.append("Thigh 후보")
        if not candidates:
            candidates.append("Other/보조본 후보")

        entry: dict[str, Any] = {
            "group_id": gid,
            "weight_sum": round(w_total, 4),
            "vertex_count": vcnt,
            "centroid": [round(cx, 4), round(cy, 4), round(cz, 4)],
            "is_symmetric_center": is_sym,
            "estimated_side": est_side,
            "top_zones": top_zones,
            "zone_share_pct": z_shares_disp,
            "candidate_roles": candidates,
        }
        if gid in opt_palette:
            entry["palette_bone_name"] = opt_palette[gid]
        groups.append(entry)

    groups.sort(key=lambda g: g["weight_sum"], reverse=True)

    return {
        "schema_version": SCHEMA_VERSION,
        "tool_version": TOOL_VERSION,
        "mode": "inspect_groups",
        "status": STATUS_INSPECT_ONLY_ESTIMATED,
        "overall_status": STATUS_INSPECT_ONLY_ESTIMATED,
        "ok": True,
        "read_only": True,
        "disclaimer": "추정치이므로 블렌더 Weight Paint로 직접 확인 필수 (팔레트 없는 좌표·구역 기반 휴리스틱 추정).",
        "input_hashes": input_hashes,
        "coverage": {
            "total_vertices": n_total,
            "evaluated_vertex_count": n_verts,
            "draw_range_applied": prep["draw_range_applied"],
            "draw_range": prep["draw_range_meta"],
            "lower_9_union_vertices": int(lower_union.sum()),
            "inspected_band_vertices": int(band_mask.sum()),
            "inspected_band_source": band_source,
            "unique_group_count": len(groups),
            "has_ib": p_ib is not None,
            "has_tex": p_tex is not None,
            "has_palette": p_pal is not None,
        },
        "landmarks": landmarks,
        "groups": groups,
        "notes": [
            "추정치이므로 블렌더 Weight Paint로 직접 확인 필수.",
            "정확한 규칙 감사를 수행하려면 팔레트 JSON을 확보한 뒤 --palette 모드로 실행하세요.",
        ],
    }


# =============================================================================
# 7. 출력 파일 경로·하드링크 보호 및 원자적 JSON 저장
# =============================================================================

def _check_safe_out_json(out_path: Path, input_paths: list[Path | None]) -> None:
    """--out-json이 입력 파일과 동일 경로이거나 동일 inode(하드링크/심볼릭링크)면 쓰기를 즉시 거부한다."""
    if out_path.exists() and out_path.is_dir():
        raise ValueError(f"Refusing to write --out-json to a directory: {out_path}")

    out_res = out_path.resolve()
    out_exists = out_path.exists()

    for inp in input_paths:
        if inp is None:
            continue
        if inp.resolve() == out_res:
            raise ValueError(
                f"Refusing to write --out-json over input file path: {out_path}"
            )
        if out_exists and inp.exists():
            try:
                if os.path.samefile(out_path, inp):
                    raise ValueError(
                        f"Refusing to write --out-json over hardlink/samefile of input: {out_path} == {inp}"
                    )
            except OSError:
                pass


def _write_json_atomic(out_path: Path, text: str, input_paths: list[Path | None]) -> None:
    """하드링크 타겟을 제자리 덮어쓰지 않도록 임시 파일 기록 후 os.replace()로 안전 교체한다."""
    _check_safe_out_json(out_path, input_paths)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_path: str | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=str(out_path.parent),
            prefix=f".{out_path.name}.",
            suffix=".tmp",
            delete=False,
        ) as tf:
            tmp_path = tf.name
            tf.write(text)
            tf.flush()
        # 교체 직전 한 번 더 동일 inode 방어
        _check_safe_out_json(out_path, input_paths)
        os.replace(tmp_path, out_path)
        tmp_path = None
    finally:
        if tmp_path is not None:
            try:
                os.unlink(tmp_path)
            except OSError:
                pass


# =============================================================================
# 8. CLI 진입점
# =============================================================================

def main(argv: list[str] | None = None) -> int:
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    except AttributeError:
        pass

    ap = argparse.ArgumentParser(
        description="ZZZ skn_pelvis_modern 하체(골반·고간·엉덩이·허벅지) 읽기 전용 버퍼 감사기 v1.1 (Pure NumPy)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    ap.add_argument("--pos", required=True, help="Position.buf 경로 (기본 stride 40)")
    ap.add_argument("--blend", required=True, help="Blend.buf 경로 (기본 stride 32)")
    ap.add_argument("--palette", default=None, help="palette_to_bone.json 경로 (--inspect-groups 외 필수)")
    ap.add_argument("--tex", default=None, help="Texcoord.buf 경로 (선택; 미지정 시 COLOR 검사 NOT_EVALUATED)")
    ap.add_argument("--ib", default=None, help=".ib 인덱스 버퍼 경로 (선택; 프로파일 draw_range 사용 시 필수)")
    ap.add_argument("--profile", default=None, help="레이아웃/임계값 프로파일 JSON 경로 (선택)")
    ap.add_argument("--tex-stride", type=int, default=None, help="Texcoord 스트라이드 명시 지정 (양의 정수, 선택)")
    ap.add_argument("--strict-zero-tier1", action="store_true", help="Pelvis_01 평균 > 1e-6 시 즉시 FAIL")
    ap.add_argument(
        "--inspect-groups",
        action="store_true",
        help="무팔레트 정수 버텍스 그룹 ID 추정 모드 (--palette 생략 가능, status=INSPECT_ONLY_ESTIMATED)",
    )
    ap.add_argument("--out-json", default=None, help="감사 JSON 저장 경로 (입력 파일·하드링크 덮어쓰기 거부)")
    args = ap.parse_args(argv)

    in_paths: list[Path | None] = [
        Path(args.pos),
        Path(args.blend),
        Path(args.palette) if args.palette else None,
        Path(args.tex) if args.tex else None,
        Path(args.ib) if args.ib else None,
        Path(args.profile) if args.profile else None,
    ]

    # --out-json 경로·하드링크 안전성 사전 검증
    out_path = Path(args.out_json) if args.out_json else None
    if out_path is not None:
        try:
            _check_safe_out_json(out_path, in_paths)
        except ValueError as exc:
            err_rep = _make_invalid_report(str(exc), {})
            print(json.dumps(err_rep, ensure_ascii=False, indent=2))
            return 2

    if args.tex_stride is not None and args.tex_stride <= 0:
        err_rep = _make_invalid_report(
            f"--tex-stride must be a positive integer, got {args.tex_stride}",
            {},
        )
        print(json.dumps(err_rep, ensure_ascii=False, indent=2))
        return 2

    if args.inspect_groups:
        rep = inspect_vertex_groups(
            args.pos,
            args.blend,
            tex_path=args.tex,
            ib_path=args.ib,
            profile_path=args.profile,
            palette_path=args.palette,
            tex_stride=args.tex_stride,
        )
    else:
        if not args.palette:
            err_rep = _make_invalid_report(
                "Missing required argument --palette (provide --palette or use --inspect-groups).",
                {},
            )
            print(json.dumps(err_rep, ensure_ascii=False, indent=2))
            return 2
        rep = audit_lower_body(
            args.pos,
            args.blend,
            args.palette,
            tex_path=args.tex,
            ib_path=args.ib,
            profile_path=args.profile,
            tex_stride=args.tex_stride,
            strict_zero_tier1=args.strict_zero_tier1,
        )

    txt = json.dumps(rep, ensure_ascii=False, indent=2)
    if out_path is not None:
        try:
            _write_json_atomic(out_path, txt, in_paths)
        except ValueError as exc:
            err_rep = _make_invalid_report(str(exc), {})
            print(json.dumps(err_rep, ensure_ascii=False, indent=2))
            return 2
    print(txt)

    st = rep["overall_status"]
    if st in (STATUS_PASS, STATUS_WARN, STATUS_INSPECT_ONLY_ESTIMATED):
        return 0
    if st == STATUS_FAIL:
        return 1
    if st == STATUS_INVALID_INPUT:
        return 2
    return 3  # UNSUPPORTED_RIG / INCONCLUSIVE


if __name__ == "__main__":
    raise SystemExit(main())

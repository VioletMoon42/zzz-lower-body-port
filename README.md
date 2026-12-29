# zzz-lower-body-port

**Zenless Zone Zero (ZZZ) `Skn_Pelvis` 신형 골격 하체(골반·고간·엉덩이·허벅지) 바디/의상 이식용 독립 AI 스킬 & 읽기 전용 NumPy 버퍼 감사기**

> **투명성 선고지**: 본 패키지는 비공식 팬 분석 자료이며 **Kanou Sakura(狩野樱) 및 HoYoverse와 무관하고 제휴·감수·승인을 받지 않았습니다.** 게임 원본 파일 및 모드 에셋(`.buf`, `.ib`, `.dds`, `.blend`, `.glb` 등)을 **0% 미포함**하며, 분석과 문서 정리에는 AI를 함께 활용했습니다. 원작 16종 중 8종은 공간 역매핑 추정치이며, 모든 문서는 **"원작 관찰값"**과 **"공식 순정 메시 1종 반사실 실험 기반 권장안"**을 분리해 서술합니다.

ZZZ 공식 모션 **11캐릭터 325클립(0.05초 전수 SVD)**, 공식 바닐라 **17종**, 그리고 Kanou Sakura(狩野樱) 원작 **16종(2,036,084 정점)**의 비영리 정량 분석에서 도출된 하체 리깅·버텍스 컬러·경계 마감 규칙을, **외부 의존성 최소(Python 3.10+ & NumPy 전용) · 게임/모드 에셋 0%**의 독립 공개 패키지로 구성했습니다.


## 웹 보기 & 상세 분석 노트

- **웹 요약 페이지 (GitHub Pages)**: [https://violetmoon42.github.io/zzz-lower-body-port/](https://violetmoon42.github.io/zzz-lower-body-port/)
- **전체 상세 분석 노트**: [KANOU_ZZZ_LOWER_BODY_GUIDE.md](KANOU_ZZZ_LOWER_BODY_GUIDE.md)
- **핵심 시각화 차트 4종**:
  - [차트 1 — ZZZ 11캐릭터·325클립 골반 본 SVD & 원작 16종 생존율](charts/fig_pr01_kanou_svd_and_survival.png)
  - [차트 2 — 하체 9구역 웨이트·엣지 L1·COLOR.RGBA·파츠 경계](charts/fig_pr02_kanou_weight_vcolor_clean.png)
  - [차트 3 — Kanou ZZZ 15종 vs ZZZ 바닐라 순정 13종 3D 실루엣](charts/fig_pr03_kanou_zzz_silhouette.png)
  - [차트 4 — ZZZ 하체 웨이트·버텍스 컬러·파츠 경계 4단계 요약](charts/fig_pr04_anatomy_blueprint.png)

![ZZZ 하체 웨이트·버텍스 컬러·파츠 경계 4단계 요약](charts/fig_pr04_anatomy_blueprint.png)

---

## 이 스킬이 해결하는 4대 문제

| 인게임 증상 | 관찰된 원인 (실측 정리) | 본 스킬의 해법 |
|---|---|---|
| **① 공격 시 고간 앞 눌림 · 회음부 함몰** | `Skn_Pelvis` 신형 골격의 `Skn_*_Pelvis_FixN`(**상시 `0.059×`, `det ≈ 0.0035`**) 및 `Skn_*_Pelvis_01`(**최소 `0.0156×`**) 비등방 축 압축 본 영향 *(실제 깊은 눌림은 `Basic`/`Dash attack`에서 발생; `Run`/`Sprint` 피부 눌림은 미미)* | `FixN` 및 `Pelvis_01`만 선별적으로 **`Bip001 Pelvis`에 이관**해 후보 A(원본) vs 후보 B(이관) 비교 *(Yidhari `Pelvis_Fix`는 압축 미확인 별도 본 `WARN`)* |
| **② 엉덩이 납작화 · 전투 시 높이 붕괴** | 골반 보조본 일괄 삭제(`Pelvis_04` 소실) 후 남은 슬롯 재정규화(일상 후면 돌출 손실 **1.93배 악화**) 또는 `Spine(0+1+2)` 하체 과침투 | **`Skn_*_Pelvis_04` · `Skn_*_RouTui` · `Skn_*_Thigh_Shake` 100% 보존** + `Spine(0+1+2)` 하체 격리 |
| **③ 외곽선 Z-관통 검은 얼룩 · 음영 평탄화** | 고밀도 메시의 `COLOR.G = 255` 잔존(백페이스 Z-바이어스 과팽창), 바디 `COLOR.B` Bit 5 **`(B & 0x20) != 0`**(음영 평탄화), `TEXCOORD1` 미갱신 | **`COLOR.G = 127~128`** 영점 고정 + **`B = 0, A = 0`** + 불투명 하체 **`R = 89~102`**(대표 `102`/`90`), 망사·파이핑·언더레이어만 **`R = 0`** + `TEXCOORD1` 재베이크 |
| **④ 파츠 경계 벌어짐 · 스타킹 단차 왜곡** | 경계 정점 웨이트 `L1 > 0` 미용접 또는 모든 경계 노멀을 일괄 스무딩/하드엣지 처리 | **파츠 경계 3분류** (연속 피부 / 단차 `30~56°`+`TC1` 공통 스무스 노멀 용접 / 2중 메시 `1.8~2.1mm`) |

---

## 적용 범위 (Scope)

| 구분 | 대상 |
|---|---|
| **✅ 적용 대상** | **ZZZ `Skn_Pelvis` 계열 신형 골격(`skn_pelvis_modern`)** (`Skn_*_Pelvis_01~04`, `FixN`, `RouTui`, `Thigh_Shake` 보유 — `1.5 아스트라`·`1.6 트리거`·`1.7 비비안` 포함, **출시 버전이 아니라 본 이름으로 판별**) 캐릭터의 **하체 피부 및 밀착/타이트 의상** (바디수트, 스타킹, 쇼츠, 하이레그 등) |
| **❌ 제외 대상** | • **`Pelvis_L/R` 계열 구형 골격(`legacy_pelvis_lr`)** (`Pelvis_L/R` 캐릭터별 `0.73~1.00×`, `Thigh_fix*` `1.000×` 무압축 — `Skn_Pelvis` 규칙 적용 금지)<br>• **치마·코트·망토·리본** 등 `Cloth_Physics` 물리 천 정점<br>• **얼굴(`Face`) · 헤어(`Hair`) · 무기(`Weapon`)** (`COLOR.RGBA` 의미가 바디와 완전히 다름)<br>• **타 게임(WWMI 등)** 버퍼 (ZZZ 외 타 게임은 골격·셰이더 규격이 달라 본 스킬 적용 제외) |

---

## 읽기 전 ZZZ 사전지식 (블렌더 사용자 기준)

> 블렌더 기본 기능(Weight Paint, Data Transfer, Vertex Groups, Color Attributes, 노멀, 익스포트)은 이미 알고 있다고 가정하고, ZZZ·ZZMI 고유 구조 4가지만 정리합니다.

1. **ZZMI 버텍스 그룹이 숫자(`0, 1, 2...`)로만 뜨는 이유 + 30초 식별표**:
   - ZZMI `.buf`에는 본 이름이 아니라 정수 `BLENDINDICES`만 저장되어 블렌더 버텍스 그룹이 숫자로 뜨며 캐릭터·컴포넌트(`Body`/`Legs`)마다 번호가 다릅니다. 본 패키지의 본 이름(`Bip001_Pelvis`, `Skn_L_Pelvis_01/04`, `Skn_L_RouTui`)은 Unity 원본 FBX·모션 GLB의 실제 엔진 이름입니다.
   - **이름표(`palette_to_bone.json`) 없이 Weight Paint로 30초 식별**:
     - 골반 전체 + 고간 정중앙 + 힙골을 좌우 대칭으로 크게 감싸는 번호 → **`Bip001_Pelvis`** (이관받을 코어)
     - 고간 정면~서혜부 한쪽에만 작게 칠해진 좌/우 쌍 → **`Skn_L/R_Pelvis_01`** (A/B 이관 대상)
     - 엉덩이 볼 정중앙 한쪽에 둥글게 칠해진 좌/우 쌍 → **`Skn_L/R_Pelvis_04`** (절대 삭제 금지 볼륨 본)
     - 엉밑선~허벅지 뒤쪽을 잡는 좌/우 쌍 → **`Skn_L/R_RouTui`** (보존)
     - 허벅지 전체를 길게 잡는 큰 좌/우 쌍 → **`Bip001_L/R_Thigh` / `Skn_L/R_Thigh_Twist`**
   - 이름표 없을 때 무팔레트 추정 보조 명령: `python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups`
2. **`Skn_Pelvis` 신형 vs `Pelvis_L/R` 구형 & `min_sv` 한 줄 풀이**:
   - 출시 버전이 아니라 **본 이름**으로 구분합니다(`1.5 아스트라`·`1.6 트리거`·`1.7 비비안`도 신형 `Skn_Pelvis`).
   - `min_sv`는 동작 중 그 뼈가 메시를 가장 심하게 짓누르는 방향의 최소 스케일 배율(`1.0` = 축소 없음, `0.05` = 95% 납작하게 축소; 단, 다른 축의 팽창·회전 및 정점 웨이트 배합은 별도)입니다.
3. **ZZZ 셰이더 `COLOR.RGBA` 4채널과 `TEXCOORD1` (+ Blender 감마 함정)**:
   - `R`=외곽선 두께(`0` 차단, 불투명 하체 `89~102`), `G`=외곽선 Z-바이어스(`127~128` 영점, `255` 얼룩 위험), `B`=특수 음영 비트마스크(Bit 5 `(B & 0x20) != 0` 주의, 하체 `0`), `A`=보조(`0`), `TEXCOORD1`=탄젠트 공간 외곽선 스무스 노멀(`Ns`).
   - Blender Color Attribute의 `BYTE_COLOR`/`FLOAT_COLOR` 및 `POINT`/`CORNER` 감마 변환으로 `0.5(128)`이 `188`·`54`로 틀어지는 경우가 잦으므로 익스포트 후 원시 `uint8` 바이트를 확인해야 합니다.
4. **투명성 선고지**: 비공식 팬 분석(Kanou Sakura·HoYoverse 무관/비제휴), 에셋 0%, AI 활용, 16종 중 8종 공간 역매핑, 관찰값과 공식 메시 1종 반사실 실험 권장안 분리.

---

## 도구별 1분 사용법

### ① AI 코딩 에이전트 스킬 설치 (Claude Code / Codex / Antigravity 등)
이 폴더(`zzz-lower-body-port/`) 전체를 사용 중인 에이전트의 스킬 디렉토리에 복사합니다.

```text
# 예시 (사용 환경의 스킬 경로에 맞게 배치)
<your-agent-skills-dir>/zzz-lower-body-port/
  ├── SKILL.md
  ├── references/svd-bone-map-and-recipes.md
  ├── scripts/audit_lower_body.py
  └── profiles/zzz_layout.example.json
```

설치 후 *"이 캐릭터 하체 바디 이식 웨이트와 버텍스 컬러 점검해 줘"*처럼 요청하면 에이전트가 `SKILL.md`의 7대 `DO NOT` 가드레일과 5단계 워크플로우, 읽기 전용 감사기를 자동으로 따릅니다.

### ② 일반 웹 채팅 AI 사용 (ChatGPT / 웹 Claude / 웹 Gemini)
스킬 설치 기능이 없는 웹 채팅 환경에서는 **[AI_PROMPT_GUIDE.md](AI_PROMPT_GUIDE.md)**의 복붙용 템플릿 3종을 그대로 사용하세요:
1. **프롬프트 1**: 대상 캐릭터 `palette_to_bone.json` / `.fmt` 붙여넣기 → 본 이름 기반 리그 판별(`skn_pelvis_modern` vs `legacy_pelvis_lr`) & 차단/확인/보존 본 지도 출력
2. **프롬프트 2**: Blender 파이썬(`bpy`) 하체 웨이트 이관(후보 A/B) + 4뼈 우선 보존 절삭 + 버텍스 컬러 설정 스크립트 생성
3. **프롬프트 3**: 아래 CLI 감사기 JSON 결과를 붙여넣어 `FAIL`/`WARN`/`NOT_EVALUATED` 원인과 최소 수정안 받기

### ③ CLI 읽기 전용 버퍼 감사기 1줄 실행
어떤 입력 파일도 절대 수정하지 않습니다(100% Read-Only).

- **사전 설치**: Python 3.10+ 및 NumPy (`pip install numpy`)
- **실행 기준 폴더**: 이 `README.md`가 위치한 **`zzz-lower-body-port/` 패키지 루트 폴더**
- **`.fmt` 데이터형 확인**: 기본 레이아웃은 `POSITION` = `R32G32B32_FLOAT` (`float32×3`), `BLENDWEIGHT`/`BLENDINDICES` = `R32G32B32A32_FLOAT` / `R32G32B32A32_UINT` (`float32×4 / uint32×4`), `COLOR` = `R8G8B8A8_UNORM` (`uint8×4`)입니다. 스트라이드나 포맷이 다르면 `profiles/zzz_layout.example.json`을 수정해 `--profile`로 전달합니다.
- **`palette_to_bone.json` 3줄 최소 예제**:
  ```json
  {
    "0": "Bip001 Pelvis",
    "14": "Skn_L_Pelvis_01",
    "17": "Skn_L_Pelvis_04"
  }
  ```

```bash
# 1) 이름표(palette_to_bone.json) 없을 때: 정수 버텍스 그룹 공간 위치·후보 본 요약 (PowerShell/Bash 공용 한 줄)
python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups

# 2) 기본 감사 (Position + Blend + Palette + 선택적 Texcoord + 선택적 IB)
python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --out-json lower_body_audit.json

# 3) 커스텀 스트라이드·축 방향·특정 드로우 구간 지정 시 (--profile + --ib 필수)
python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --ib BodyA.ib --profile profiles/zzz_layout.example.json
```

- 종료 코드: `0` (`PASS` / `WARN` / `INSPECT_ONLY_ESTIMATED`) · `1` (`FAIL`) · `2` (`INVALID_INPUT`) · `3` (`UNSUPPORTED_RIG` / `INCONCLUSIVE`)
- `--tex`나 `--ib`를 생략하거나 특정 하체 구역 정점 표본이 부족하면 해당 항목은 `NOT_EVALUATED`로 `skipped_checks`에 명시됩니다. 반대로 경로를 지정했는데 파일이 없으면 `INVALID_INPUT`으로 즉시 중단합니다.

---

## 빠른 자가 검증 (10초 컷)

외부 게임 파일 없이 순수 합성 버퍼로 감사기의 **18종 시나리오**(정상 `PASS`, 복합 결함 `FAIL`, 중복 본 정점 정확 L1=`1.0`, `INVALID_INPUT` 및 읽기 전용·하드링크·OOM 방어, 구형 골격 `legacy_pelvis_lr` `UNSUPPORTED_RIG`, `Pelvis_Fix` 별도 본 `WARN`, `draw_range` 스코핑·격리, 손상 R32 IB 차단, 표본 부족 `NOT_EVALUATED`, 상체 전용 `INCONCLUSIVE`, 무팔레트 `--inspect-groups` 등)를 즉시 검증합니다.

```bash
# 요구 사항: Python 3.10+ & NumPy (pip install numpy; SciPy 불필요)
python -X utf8 examples/test_synthetic_audit.py
```

예상 출력: `Summary: 18/18 tests passed.`

---

## 패키지 구성

```text
zzz-lower-body-port/
├── README.md                              # 개요 · ZZZ 사전지식 · 1분 사용법 · 자가 검증 안내
├── SKILL.md                               # Agent Skill 표준 명세 (ZZZ 사전지식 + 7대 DO NOT + 5단계 워크플로우)
├── AI_PROMPT_GUIDE.md                     # ChatGPT/Claude/Gemini 웹 복붙용 실전 프롬프트 3종
├── references/
│   └── svd-bone-map-and-recipes.md        # 11캐릭 325클립 SVD 표 · 반사실 실험 · 9구역 레시피 · 셰이더 원리
├── scripts/
│   └── audit_lower_body.py                # 순수 NumPy 읽기 전용 하체 버퍼 감사기 (무팔레트 --inspect-groups 포함)
├── profiles/
│   └── zzz_layout.example.json            # 버퍼 스트라이드 · 축 방향 · 드로우 범위 프로파일 예시
├── examples/
│   └── test_synthetic_audit.py            # 외부 에셋 0% 합성 자가 테스트 18종
├── CREDITS.md                             # 원작자·공식 저작권자 크레딧 및 비공식/라이선스 고지
└── LICENSE                                # MIT License (코드 적용)
```

> **면책 · 무에셋 · 라이선스 고지**: 본 패키지는 **Kanou Sakura(狩野樱) 및 HoYoverse와 무관한 비공식 팬 분석**이며, 게임 원본 파일이나 모드 에셋(`.buf`/`.ib`/`.dds`/`.glb`/`.fbx`/`.blend`)을 **단 1바이트도 포함하지 않습니다.** 제작 목적은 비영리 커뮤니티 공유이며, **코드(`scripts/`, `examples/`)는 MIT License**, **문서·차트는 출처 표기 시 자유 공유(유료 재판매 금지)**입니다. 상세 내용은 [CREDITS.md](CREDITS.md)를 참고하세요.

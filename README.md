# zzz-lower-body-port

**젠레스 존 제로(ZZZ) 신형 골격(`Skn_Pelvis` 계열) 캐릭터에 하체 바디·밀착 의상을 이식할 때 쓰는 AI 스킬, 읽기 전용 버퍼 감사기, 분석 노트**

공격할 때 고간이 패이거나, 골반 보조본을 지웠더니 엉덩이가 납작해지거나, 외곽선에 검은 얼룩이 생기는 문제를 다룹니다.

[웹에서 보기](https://violetmoon42.github.io/zzz-lower-body-port/) · [ZIP 받기](https://github.com/VioletMoon42/zzz-lower-body-port/archive/refs/heads/main.zip) · [전체 분석 노트](KANOU_ZZZ_LOWER_BODY_GUIDE.md) · [웹 채팅용 프롬프트](AI_PROMPT_GUIDE.md) · [English](#english)

> **먼저 읽어 주세요**
> - 비공식 팬 분석입니다. **Kanou Sakura(狩野樱, 팬스좌)·HoYoverse와 무관하며 제휴·감수·승인을 받지 않았습니다.**
> - 게임 파일과 모드 에셋(`.buf`, `.ib`, `.dds`, `.blend`, `.glb` 등)은 들어 있지 않습니다.
> - 분석과 문서 정리에 AI를 함께 썼습니다. 원작 16종 중 8종은 본 이름을 직접 대조했고, 나머지 8종은 위치로 역추적한 추정치입니다.
> - 문서에서는 **관찰**(원작·공식 파일 실측), **실험**(공식 레미엘 순정 메시 1종 비교), **권장**(이를 바탕으로 한 제안)을 구분합니다.

---

## 바로 쓰기

| 내 상황 | 할 일 |
|---|---|
| Claude Code, Codex, Antigravity, Cursor 등을 쓴다 | [A. 스킬 폴더에 넣기](#a-코딩-에이전트에-스킬로-넣기) |
| ChatGPT, Claude, Gemini 웹 채팅만 쓴다 | [B. 지시문 복사해 붙여넣기](#b-웹-채팅-ai에-붙여넣기) |
| AI 없이 버퍼만 검사하고 싶다 | [C. 감사기 실행](#c-감사기만-실행) |

### A. 코딩 에이전트에 스킬로 넣기

**방법 1: `git clone`** (PowerShell, Bash 공용)

```bash
# Claude Code
git clone https://github.com/VioletMoon42/zzz-lower-body-port.git "$HOME/.claude/skills/zzz-lower-body-port"

# Codex, Antigravity, Cursor
git clone https://github.com/VioletMoon42/zzz-lower-body-port.git "$HOME/.agents/skills/zzz-lower-body-port"
```

**방법 2: ZIP**

1. [ZIP](https://github.com/VioletMoon42/zzz-lower-body-port/archive/refs/heads/main.zip)을 받아 풉니다.
2. 폴더 이름 `zzz-lower-body-port-main`을 `zzz-lower-body-port`로 바꿉니다.
3. 아래 위치로 옮깁니다. `SKILL.md`가 `zzz-lower-body-port` 폴더 바로 안에 있어야 합니다.

| 도구 | 모든 프로젝트에서 쓰기 | 한 프로젝트에서만 쓰기 |
|---|---|---|
| [Claude Code](https://code.claude.com/docs/en/skills) | `~/.claude/skills/` | `.claude/skills/` |
| [Codex](https://learn.chatgpt.com/docs/build-skills) | `~/.agents/skills/` | `.agents/skills/` |
| [Antigravity](https://antigravity.google/docs/skills) | `~/.agents/skills/` 또는 `~/.gemini/config/skills/` | `.agents/skills/` |
| [Cursor](https://cursor.com/docs/skills) | `~/.agents/skills/` 또는 `~/.cursor/skills/` | `.agents/skills/` 또는 `.cursor/skills/` |

`~`는 사용자 폴더이고, Windows에서는 `%USERPROFILE%`입니다. 경로는 2026년 12월 각 도구 공식 문서 기준입니다. 스킬이 안 보이면 도구를 다시 시작하고 위 문서를 확인하세요. 다른 도구라면 그 도구의 스킬 폴더에 넣거나, 에이전트에게 `SKILL.md`를 읽으라고 하면 됩니다.

넣은 뒤에는 이렇게 요청합니다.

> 이 캐릭터 하체 이식 웨이트랑 버텍스 컬러 점검해 줘

업데이트는 스킬 폴더에서 `git pull`을 실행하거나 ZIP을 새로 받으면 됩니다.

### B. 웹 채팅 AI에 붙여넣기

- **한 번에 끝내기**: [웹 페이지 8번 블록](https://violetmoon42.github.io/zzz-lower-body-port/#prompt)을 통째로 복사해 붙이고, 맨 아래 빈칸을 채웁니다. PC에서는 블록을 클릭하면 전체가 선택됩니다.
- **단계별로 하기**: [AI_PROMPT_GUIDE.md](AI_PROMPT_GUIDE.md)의 프롬프트 3종을 씁니다. 코드 블록 오른쪽 위 복사 버튼을 누르면 됩니다.
  1. 본 이름표로 골격을 판별하고 본별 처리 방법 정하기
  2. Blender 웨이트·버텍스 컬러 스크립트 만들기
  3. 감사기 JSON 결과 해석하기

### C. 감사기만 실행

Python 3.10 이상과 NumPy가 필요합니다. 명령은 모두 이 폴더(`README.md`가 있는 곳)에서 실행합니다. macOS·Linux에서 `python`이 없으면 `python3`를 쓰세요.

```bash
pip install -r requirements.txt

# 내 PC에서 잘 도는지 확인 (마지막 줄: Summary: 18/18 tests passed.)
python -X utf8 examples/test_synthetic_audit.py

# 검사
python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --out-json lower_body_audit.json
```

입력 파일은 고치지 않습니다. 결과 JSON만 새로 만듭니다. `--palette`에 넣을 본 이름표가 없으면 바로 아래를 보세요.

---

## 본 이름표(`palette_to_bone.json`)가 없을 때

ZZMI 버퍼에는 본 이름이 없고 번호만 있습니다. 번호는 캐릭터와 컴포넌트(`Body`/`Legs`)마다 다릅니다. 이름표는 이 번호를 실제 본 이름에 연결하는 파일입니다.

**1. 감사기로 추정하기** (다른 도구 필요 없음)

```bash
python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups
```

그룹 번호별 중심 위치, 좌우 대칭 여부, 본 후보가 나옵니다. **추정이므로** 아래 표를 보며 Weight Paint로 확인하세요.

| Weight Paint에서 보이는 모양 | 실제 본 | 처리 |
|---|---|---|
| 골반 전체, 고간 정중앙, 힙골을 좌우 대칭으로 크게 감쌈 | `Bip001_Pelvis` | 합칠 목적지 |
| 고간 앞~서혜부 한쪽에만 작게 (좌우 한 쌍) | `Skn_L/R_Pelvis_01` | A/B 비교 대상 |
| 엉덩이 볼 한가운데 한쪽에 둥글게 (좌우 한 쌍) | `Skn_L/R_Pelvis_04` | 지우지 않기 |
| 엉밑선~허벅지 뒤쪽 (좌우 한 쌍) | `Skn_L/R_RouTui` | 남기기 |
| 허벅지 전체를 길게 (좌우 한 쌍) | `Bip001_L/R_Thigh`, `Skn_L/R_Thigh_Twist` | 허벅지 주축 |

**2. 게임 파일에서 정확한 이름표 뽑기**

같은 계정의 공개 도구 [zzz-character-fbx-extract](https://github.com/VioletMoon42/zzz-character-fbx-extract)를 씁니다. 캐릭터를 뽑은 뒤 메뉴 **4. ZZMI 덤프와 뼈 이름 대조**를 실행하면 부위마다 `<부위>_palette_to_bone.json`이 생기고, 그대로 `--palette`에 넣을 수 있습니다. 설치된 게임, Blender, 해당 캐릭터의 ZZMI 덤프가 필요합니다. 준비물은 그 저장소의 README를 보세요.

<details>
<summary>이름표 파일 형식</summary>

```json
{
  "0": "Bip001 Pelvis",
  "14": "Skn_L_Pelvis_01",
  "17": "Skn_L_Pelvis_04"
}
```

형식만 보여 주는 예시입니다. 실제로는 버퍼에서 쓰는 번호를 전부 적어야 합니다. 빠진 번호가 있으면 감사기가 미등록 본으로 잡습니다.

</details>

---

## 다루는 문제

| 인게임 증상 | 관찰·실험에서 본 원인 | 권장하는 첫 시도 |
|---|---|---|
| **공격할 때 고간 앞이 패임** | `Skn_*_Pelvis_01`(최소 `0.0156×`)과 레미엘의 `Skn_*_Pelvis_FixN`(상시 `0.059×`)이 동작 중 강하게 눌린다. 깊은 눌림은 `Basic attack`·`Dash attack`에서 나왔고 `Run`·`Sprint`는 미미했다. | 두 본만 `Bip001_Pelvis`로 **합친** 후보 B를 만들어 원본(후보 A)과 게임에서 비교 |
| **엉덩이가 납작해짐** | 보조본을 모두 지우고 Normalize하면 일상 동작의 뒤 볼륨 손실이 `1.93배` 커졌다. | `Skn_*_Pelvis_04`, `Skn_*_RouTui`, `Skn_*_Thigh_Shake`는 남기기 |
| **외곽선 검은 얼룩, 평평한 음영** | `COLOR.G = 255`, `COLOR.B`의 Bit 5(`(B & 0x20) != 0`), 갱신되지 않은 `TEXCOORD1` | 불투명 하체는 `R=102`(범위 `89~102`), `G=128`, `B=0`, `A=0`에서 시작. 망사·파이핑·겹침 안쪽만 `R=0` |
| **파츠 경계가 벌어지거나 끊김** | 경계 웨이트가 다르거나, 모든 경계 노멀을 똑같이 처리함 | 이어지는 피부, 단차, 겹친 메시 3가지로 나눠 처리 |

실험은 공식 레미엘 순정 메시 1종, 8클립(183샘플) 결과입니다. 다른 캐릭터에서는 효과가 다를 수 있습니다. 이드하리의 `Skn_*_Pelvis_Fix`는 `FixN`과 다른 본이고 눌림이 확인되지 않았으니, 이름만 보고 빼지 마세요.

### 적용 범위

| 대상 | 대상 아님 |
|---|---|
| `Skn_*_Pelvis_01~04`, `Skn_*_RouTui`, `Skn_*_Thigh_Shake`가 있는 **신형 골격** | `Pelvis_L/R`, `Pelvis_L2/R2`, `Thigh_fix*`만 있는 **구형 골격** (미야비, 네코마타 등) |
| 하체 피부와 밀착 의상 (바디수트, 스타킹, 쇼츠, 하이레그 등) | 치마·코트·망토·리본 같은 물리 천, 얼굴, 머리, 무기, 다른 게임의 모드 |

출시 버전이 아니라 **본 이름**으로 구분합니다. 1.5 아스트라, 1.6 트리거, 1.7 비비안도 신형입니다.

---

## 분석 요약

ZZZ 공식 모션 11캐릭터 325클립, 공식 순정 17종, Kanou Sakura 원작 16종(2,036,084 정점)을 쟀습니다. 측정 방법, 전체 표, 한계는 [전체 분석 노트](KANOU_ZZZ_LOWER_BODY_GUIDE.md)에 있습니다.

[![차트 4. 하체 웨이트, 버텍스 컬러, 파츠 경계 4단계 요약](charts/fig_pr04_anatomy_blueprint.png)](charts/fig_pr04_anatomy_blueprint.png)

| 차트 1. 골반 본 눌림과 원작 본 비중 | 차트 2. 9구역 웨이트·컬러·경계 | 차트 3. 하체 실루엣 비교 |
|:---:|:---:|:---:|
| [![차트 1. 공식 11캐릭터 325클립 골반 본 SVD와 원작 16종 본 비중](charts/fig_pr01_kanou_svd_and_survival.png)](charts/fig_pr01_kanou_svd_and_survival.png) | [![차트 2. 하체 9구역 웨이트, 엣지 L1, 버텍스 컬러, 파츠 경계](charts/fig_pr02_kanou_weight_vcolor_clean.png)](charts/fig_pr02_kanou_weight_vcolor_clean.png) | [![차트 3. Kanou ZZZ 15종과 공식 순정 13종 하체 실루엣](charts/fig_pr03_kanou_zzz_silhouette.png)](charts/fig_pr03_kanou_zzz_silhouette.png) |

그림을 누르면 원본 크기로 열립니다. 실루엣 수치는 맞춰야 하는 규격이 아니라 참고 범위입니다.

---

## 감사기 자세히

**기본 레이아웃**: `POSITION` `R32G32B32_FLOAT`(stride 40), `BLENDWEIGHT` `R32G32B32A32_FLOAT` + `BLENDINDICES` `R32G32B32A32_UINT`(stride 32), `COLOR` `R8G8B8A8_UNORM`. `.fmt`가 이와 다르거나 특정 드로우 구간만 볼 때는 [profiles/zzz_layout.example.json](profiles/zzz_layout.example.json)을 복사해 고친 뒤 `--profile`로 넘깁니다. `draw_range`를 지정하면 `--ib`도 필요합니다.

| 결과 | 뜻 | 종료 코드 |
|---|---|:---:|
| `PASS` | 검사한 항목에서 구조 문제를 찾지 못함 | `0` |
| `WARN` | 확인이 필요한 항목 있음 | `0` |
| `INSPECT_ONLY_ESTIMATED` | `--inspect-groups` 추정 결과. 통과 판정이 아님 | `0` |
| `FAIL` | 고쳐야 할 결함 있음 | `1` |
| `INVALID_INPUT` | 입력 파일이나 옵션 오류 | `2` |
| `UNSUPPORTED_RIG`, `INCONCLUSIVE` | 지원하지 않는 골격이거나 표본 부족. 통과가 아님 | `3` |

`--tex`나 `--ib`를 생략하거나 특정 구역의 정점이 부족하면 그 항목은 `NOT_EVALUATED`로 `skipped_checks`에 적힙니다. **`PASS`가 나와도 게임에서 직접 확인해야 끝납니다.**

자가 테스트는 게임 파일 없이 합성 버퍼로 정상·결함·구형 골격·잘못된 입력 등 18가지 상황을 확인합니다.

---

## 파일 구성

```text
zzz-lower-body-port/
├── README.md                         # 이 문서
├── SKILL.md                          # AI 에이전트용 지침 (DO NOT 7가지 + 5단계 작업 순서)
├── AI_PROMPT_GUIDE.md                # 웹 채팅 AI용 프롬프트 3종
├── KANOU_ZZZ_LOWER_BODY_GUIDE.md     # 전체 분석 노트
├── index.html                        # GitHub Pages 웹 페이지
├── references/
│   └── svd-bone-map-and-recipes.md   # SVD 표, 9구역 레시피, 셰이더 원리 (에이전트 참고용)
├── scripts/
│   └── audit_lower_body.py           # 읽기 전용 버퍼 감사기 (NumPy)
├── profiles/
│   └── zzz_layout.example.json       # 버퍼 레이아웃·임계값 프로파일 예시
├── examples/
│   └── test_synthetic_audit.py       # 합성 자가 테스트 18종
├── charts/                           # 차트 4장
├── requirements.txt
├── CREDITS.md
└── LICENSE
```

## 이용 조건과 문의

- **코드**(`scripts/`, `examples/`)는 [MIT License](LICENSE)입니다.
- **문서와 차트**는 출처를 적으면 자유롭게 공유할 수 있습니다. 유료 재판매는 금지합니다.
- 출처와 권리 표기는 [CREDITS.md](CREDITS.md)에 있습니다.
- 틀린 수치, 반례, 원작자·권리자의 수정·삭제 요청은 [Issues](https://github.com/VioletMoon42/zzz-lower-body-port/issues)로 알려 주세요.

---

## English

An AI agent skill, a read-only NumPy buffer auditor, and analysis notes for porting lower-body skin and tight garments onto Zenless Zone Zero characters that use the modern `Skn_Pelvis` rig. The documents are in Korean; bone names, commands, and audit statuses are in English.

- **Install as a skill**: clone into `~/.claude/skills/zzz-lower-body-port` (Claude Code) or `~/.agents/skills/zzz-lower-body-port` (Codex, Antigravity, Cursor).
- **Run the auditor**: Python 3.10+ and NumPy. See the commands in [section C](#c-감사기만-실행). It never modifies input files.
- **No bone-name table?** Use `--inspect-groups` for an estimate, or [zzz-character-fbx-extract](https://github.com/VioletMoon42/zzz-character-fbx-extract) to generate `palette_to_bone.json` from your own game files.
- **Unofficial fan analysis.** Not affiliated with or endorsed by Kanou Sakura or HoYoverse. No game files or mod assets are included. AI tools assisted the analysis and writing.
- **License**: code under MIT; documents and charts may be shared with attribution, no paid resale.

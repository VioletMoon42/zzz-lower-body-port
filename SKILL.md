---
name: zzz-lower-body-port
description: >-
  Audit and port lower-body (pelvis, crotch, glute, upper thigh) skin and tight-garment
  meshes for Zenless Zone Zero (ZZZ) Skn_Pelvis modern rigs (skn_pelvis_modern). Covers
  4-tier SVD pelvis auxiliary bone selection, 9-zone weight transfer guardrails, ZZZ
  COLOR.RGBA and TEXCOORD1 outline/shading rules, 3-way part-seam handling, and read-only
  NumPy buffer verification. Not for legacy Pelvis_L/R rigs (legacy_pelvis_lr),
  cloth-physics skirts, face/hair/weapons, or external games (WWMI).
  Triggers on 젠존제/ZZZ 하체 이식, 골반 웨이트, 고간 패임, 엉덩이 납작, 버텍스 컬러, 외곽선 얼룩, 스타킹 경계.
---

# ZZZ 하체(골반·고간·엉덩이) 바디·의상 이식 스킬 (`zzz-lower-body-port`)

> **투명성 고지**: 본 스킬과 참고 수치는 비공식 팬 분석 자료이며 **Kanou Sakura(狩野樱) 및 HoYoverse와 무관하고 제휴·감수·승인을 받지 않았습니다.** 게임 원본 파일이나 모드 에셋(`.buf`, `.ib`, `.dds`, `.blend`, `.glb` 등)은 포함하지 않으며, 분석·정리에 AI를 함께 활용했습니다. 원작 16종 중 8종은 공간 역매핑 추정치이며, 본 스킬은 **"원작 관찰값"**과 **"공식 순정 메시 1종 반사실 실험 기반 권장안"**을 분리해 다룹니다.

## 적용 범위 (Scope)
- **적용 대상**: **Zenless Zone Zero (ZZZ) `Skn_Pelvis` 계열 신형 골격(`skn_pelvis_modern`)**(`Skn_*_Pelvis_01~04`, `Skn_*_Pelvis_FixN`, `Skn_*_RouTui`, `Skn_*_Thigh_Shake` 보유) 캐릭터의 **하체 피부 및 타이트 의상**(바디수트, 하이레그, 스타킹, 쇼츠, 레깅스 등).
  - *주의*: 출시 버전 번호가 아니라 **본 이름**으로 판별합니다. `1.5 아스트라(Astra)` · `1.6 트리거(Trigger)` · `1.7 비비안(Vivian)`도 신형 `skn_pelvis_modern` 골격입니다.
- **제외 대상**:
  - **`Pelvis_L/R` 계열 구형 골격(`legacy_pelvis_lr`)** (`Pelvis_L/R`, `Pelvis_L2/R2`, `Thigh_fix*` 계열 — `Thigh_fix*`는 전 클립 `1.000×` 무압축, `Pelvis_L/R`는 캐릭터에 따라 `0.73~1.00×`: 네코마타 `0.731×`, 미야비 `1.000×`).
  - **치마·코트·망토·리본** 등 `Cloth_Physics` 물리 천 정점.
  - **얼굴(`Face`) · 헤어(`Hair`) · 무기(`Weapon`) · 이펙트** (`COLOR.RGBA` 셰이더 채널 용도가 하체 바디와 완전히 다름).
  - **타 게임(WWMI 등)** 모드 버퍼 (ZZZ 외 타 게임은 골격·셰이더 규격이 달라 본 스킬 적용 제외).

상세 SVD 수치표, 공식 바닐라 반사실(Counterfactual) 실험 결과, 9구역 관찰 레시피 및 ZZZ 셰이더 원리는 [references/svd-bone-map-and-recipes.md](references/svd-bone-map-and-recipes.md)를 참고하세요.

---

## ZZZ 고유 사전지식 (블렌더 사용자 기준)

> 블렌더 기본 기능(Weight Paint, Data Transfer, Vertex Groups, Color Attributes, 노멀, 익스포트)을 이미 다룰 줄 안다는 전제로, ZZZ·ZZMI 고유 구조 4가지만 요약합니다.

1. **ZZMI 임포트 시 버텍스 그룹이 숫자(`0, 1, 2...`)로만 뜨는 이유 + 30초 식별표**:
   - ZZMI `.buf`에는 본 이름이 저장되지 않고 정수 `BLENDINDICES`만 들어 있어, 블렌더에서 버텍스 그룹이 `0`, `1`, `2`, `47`, `52` 같은 숫자로 표시되며 캐릭터·컴포넌트(`Body`/`Legs`)마다 번호가 다릅니다. 본 스킬의 `Bip001_Pelvis`, `Skn_L_Pelvis_01/04`, `Skn_L_RouTui` 등은 Unity 원본 에셋에서 추출한 FBX·모션 GLB의 실제 엔진 본 이름입니다.
   - 이름표(`palette_to_bone.json`)가 없을 때 블렌더 Weight Paint로 30초 만에 식별하는 기준:
     - 골반 전체 + 고간 정중앙 + 힙골을 좌우 대칭으로 크게 감싸는 번호 → **`Bip001_Pelvis`** (이관받을 코어)
     - 고간 정면~서혜부 한쪽에만 작게 칠해진 좌/우 쌍 → **`Skn_L/R_Pelvis_01`** (A/B 이관 대상)
     - 엉덩이 볼 정중앙 한쪽에 둥글게 칠해진 좌/우 쌍 → **`Skn_L/R_Pelvis_04`** (절대 삭제 금지 볼륨 본)
     - 엉밑선~허벅지 뒤쪽을 잡는 좌/우 쌍 → **`Skn_L/R_RouTui`** (보존)
     - 허벅지 전체를 길게 잡는 큰 좌/우 쌍 → **`Bip001_L/R_Thigh` / `Skn_L/R_Thigh_Twist`**
   - 이름표 없이 정수 그룹별 위치·후보 본을 추정하는 무팔레트 보조 명령:
     `python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups`
2. **`Skn_Pelvis` 신형(`skn_pelvis_modern`) vs `Pelvis_L/R` 구형(`legacy_pelvis_lr`) & `min_sv`**:
   - 출시 버전이 아니라 **본 이름**으로 구분합니다(`1.5 아스트라`·`1.6 트리거`·`1.7 비비안`도 신형 `Skn_Pelvis` 사용).
   - `min_sv`는 동작 중 그 뼈의 `3×3` 스키닝 행렬이 메시를 가장 심하게 짓누르는 방향의 최소 스케일 배율입니다(`1.0` = 축소 없음, `0.05` = 해당 축으로 95% 납작하게 축소; 단, 다른 축의 팽창·회전 및 실제 정점 웨이트 배합은 별도).
3. **`COLOR.RGBA` 4채널과 `TEXCOORD1` (+ Blender 감마 함정)**:
   - `R`: 외곽선 두께(`0`=차단, 불투명 하체 권장 `89~102`), `G`: 외곽선 Z-바이어스(`127~128`=영점, `255` 얼룩 위험), `B`: 특수 음영 비트마스크(Bit 5 `(B & 0x20) != 0` 음영 평탄화 주의, 하체는 `0`), `A`: 보조 슬롯(`0`), `TEXCOORD1`: 탄젠트 공간 외곽선 스무스 노멀(`Ns`).
   - 블렌더 Color Attribute의 `BYTE_COLOR`/`FLOAT_COLOR` 및 `POINT`/`CORNER` 설정에 따라 sRGB↔Linear 감마 변환이 걸려 `0.5(128)`이 `.buf`에 `188` 또는 `54`로 기록되는 함정이 흔하므로 익스포트 후 원시 `uint8` 바이트를 반드시 검증합니다.
4. **투명성 원칙**: 비공식 팬 분석(무제휴), 에셋 0%, AI 활용, 16종 중 8종 공간 역매핑, 관찰값과 공식 메시 1종 반사실 실험 권장안 분리.

---

## 7대 `DO NOT` AI 가드레일 (절대 금지 수칙)

에이전트와 작업자는 어떤 경우에도 아래 7가지를 위반해서는 안 됩니다.

1. **DO NOT — `legacy_pelvis_lr` 구형 팔레트에 `skn_pelvis_modern` 압축 본 규칙 억지 적용 금지**  
   `Pelvis_L/R`, `Pelvis_L2/R2`, `Thigh_fix*`로 구성된 구형 골격은 `Thigh_fix*`가 전 클립 `1.000×` 무압축이고 `Pelvis_L/R`가 캐릭터에 따라 `0.73~1.00×`(네코마타 `0.731×`, 미야비 `1.000×`)입니다. 출시 버전 번호로 추측하지 말고 본 이름으로 판별하며, 구형 골격에 `Skn_Pelvis_01/04/FixN` 차단·이관 규칙을 억지로 적용하지 마세요.
2. **DO NOT — 하체 `COLOR.RGBA` 규칙을 얼굴·헤어·무기·WWMI 버퍼에 일괄 덮어쓰기 금지**  
   `COLOR.G = 128`, `R = 89~102`(대표값 `102` 또는 `90`; 망사·레이스·파이핑·겹침 언더레이어만 `0`), `B = 0`, `A = 0`은 **ZZZ 하체 피부·타이트 의상 전용**입니다. 헤어(`COLOR.B` 헤어 전용 음영 비트), 얼굴(얼굴 음영·SDF 연동), 무기, 타 게임(WWMI 등) 버퍼에 일괄 덮어쓰면 렌더링이 즉시 파손됩니다.
3. **DO NOT — `Cloth_Physics` 정점까지 `Bip001_Pelvis`로 합치거나 무차별 이관 금지**  
   치마·망토·리본·끈 등 `Cloth_Physics` 본 비중이 높은(`>= 25%`) 정점에는 골반 보조본 재할당이나 바디 코어 강체 이관을 적용하지 마세요. 반드시 바디/타이트 의상 버텍스 그룹(또는 선택 마스크)만 분리해 작업합니다.
4. **DO NOT — 모든 파츠 경계 노멀을 일괄 용접하거나 일괄 꺾기 금지**  
   - **연속 피부 분할선**(`<= 0.3mm`): 음영 `NORMAL` 용접(`1~3°`).
   - **스타킹·하이레그 단차 경계(`4le↔4leg` 등)**: 음영 `NORMAL`은 단차 꺾임각(`30~56°`)으로 **분리 유지**하고, 외곽선 압출 방향인 **`TEXCOORD1`만 공통 스무스 노멀 `Ns`로 재베이크**합니다.
5. **DO NOT — 관찰된 3D 실루엣 참고 밴드를 단신·장신 체형에 절대 합격 조건으로 강제 리스컬프팅 금지**  
   연구에서 관찰된 `WHR`(정점 X좌표 5~95% 폭 비율 `0.45`), 골반폭 `~20.5%H`, 엉덩이 돌출 `7.6~8.15%H`, 절대 `mm` 수치 등은 **미학적 참고 밴드**일 뿐 필수 합격 조건이 아닙니다. 캐릭터 고유 체형(단신/장신/슬림/근육형)을 임의로 뜯어고치지 마세요.
6. **DO NOT — 관찰값(원작 실측)과 실험 권장안(A/B 이관)을 혼동 금지 + `Pelvis_Fix` 무조건 차단 금지**  
   - **관찰값**: Kanou Sakura 원작 ZZZ 실측에서 `Skn_Pelvis_01`은 직접 `n=7`종 기준 바닐라 대비 중앙 `37.4%`(고간 정면 평균 `13.4%`, `Miyabi` 제외 `14.67%`)로 억제되어 있고, `Skn_Pelvis_04`는 **유효 원작 15종 모두 활성 유지(바닐라 대비 중앙 `123.8%`, 범위 `36~286%`, 완전 차단 0건)**입니다. 또한 `KS_Yidhari`의 `Skn_*_Pelvis_Fix`는 레미엘 `FixN`과 다른 압축 미확인 별도 본(`WARN`)이므로 무조건 차단하지 마세요.
   - **실험 권장안**: 공식 레미엘 순정 메시 1종 반사실 실험에서 실제 깊은 눌림은 **`Basic attack` (`73.64 → 42.92mm`)** · **`Dash attack` (`40.88 → 31.24mm`)**에서 발생했고 `Run` (`0.78 → 0.70mm`) · `Sprint` (`-0.80 → +1.31mm`)은 미미했습니다. 원작이 `Pelvis_01`을 0%로 지웠다고 단정하지 말고 **후보 A(원본·전이 직후 유지) vs 후보 B(`FixN`·`Pelvis_01` → `Bip001_Pelvis` 선택 이관)** A/B 비교로 안내하세요.
7. **DO NOT — 미평가·판정불가·미지원 결과를 `PASS`로 보고 금지 + 인게임 확인 전 완료 선언 금지**  
   감사기 출력의 `NOT_EVALUATED`, `INCONCLUSIVE`, `UNSUPPORTED_RIG`는 절대 `PASS`가 아닙니다(구역 정점 부족 시에도 `NOT_EVALUATED`가 될 수 있음). 또한 오프라인 버퍼 감사가 `PASS`라도 **실제 게임 내 6대 동작(`Idle · Walk · Run · Dodge · Basic attack · Ultimate`) 육안 확인 전에는 "완료"가 아니라 "인게임 확인 필요"**로 보고하세요.

---

## 5단계 실전 이식 워크플로우

### Step 1. 대상 캐릭터 순정 드로우·팔레트 확인 & 리그 세대 판별
이식 작업을 시작하기 전에 대상 캐릭터의 순정 버퍼 구조와 뼈대 팔레트를 먼저 확정합니다.

1. **파일 및 `.fmt` 데이터형 인벤토리 확보**:
   - `.fmt` 또는 `.ini`에서 `Position` 스트라이드(표준 `40B`, `POSITION` = `R32G32B32_FLOAT` / `float32×3`), `Blend` 스트라이드(표준 `32B`, `BLENDWEIGHT` = `R32G32B32A32_FLOAT` / `float32×4`, `BLENDINDICES` = `R32G32B32A32_UINT` / `uint32×4`), `Texcoord` 스트라이드(표준 `20B`/`24B`, `COLOR` = `R8G8B8A8_UNORM` / `uint8×4`), `IB` 포맷(`R32_UINT`/`R16_UINT`), 그리고 `drawindexed` 범위(`first_index`, `index_count`, `base_vertex`)를 확인합니다.
   - `palette_to_bone.json`(정수 `BLENDINDICES` → 게임 본 이름 매핑표)을 준비합니다(형식 예시이며, 실제로는 버퍼에서 쓰는 번호를 전부 적어야 함):
     ```json
     {
       "0": "Bip001 Pelvis",
       "14": "Skn_L_Pelvis_01",
       "17": "Skn_L_Pelvis_04"
     }
     ```
   - `palette_to_bone.json`이 아직 없다면 무팔레트 보조 명령 `python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups`와 블렌더 Weight Paint 30초 식별표로 정수 그룹 번호를 먼저 확인합니다. 정확한 이름표가 필요하면 공개 도구 [zzz-character-fbx-extract](https://github.com/VioletMoon42/zzz-character-fbx-extract)의 메뉴 4(ZZMI 덤프와 뼈 이름 대조)로 `<부위>_palette_to_bone.json`을 뽑을 수 있다고 안내합니다(게임 설치·Blender·ZZMI 덤프 필요). 컴포넌트가 2개 이상(`Body`/`Legs`)이면 각 컴포넌트 팔레트가 뒤바뀌지 않았는지 교차 확인합니다.
2. **리그 세대 판별 (본 이름 기준 — 출시 버전 추측 금지!)**:
   - 팔레트에 `Skn_*_Pelvis_01~04`, `Skn_*_Pelvis_FixN`, `Skn_*_RouTui`, `Skn_*_Thigh_Shake` 존재 → **`skn_pelvis_modern` (적용 대상)**.
   - 팔레트가 `Pelvis_L/R`, `Pelvis_L2/R2`, `Thigh_fix*`만 보유 → **`legacy_pelvis_lr` (적용 제외 — 7대 `DO NOT` #1 준수)**.
   - 비표준 레이아웃(커스텀 스트라이드, 축 반전, cm 단위, 특정 드로우 구간)이면 [profiles/zzz_layout.example.json](profiles/zzz_layout.example.json)을 복사해 프로젝트 전용 프로파일 JSON을 작성합니다.

### Step 2. 하체 웨이트 전이 · 좌우/레이어 격리 · Selective A/B 후보 생성
1. **격리된 Blender `Data Transfer` 수행**:
   - 대상 캐릭터 순정 하체 바디(치마·망토 등 `Cloth_Physics` 파츠를 **제거/숨긴 상태**)를 소스로 두고, 이식 메시(바디·타이트 의상만 분리)에 **`Data Transfer` 모디파이어 → `Vertex Groups` → `Nearest Face Interpolated`**로 웨이트를 전이합니다.
   - **좌우 교차 오염 차단**: 정중앙 대칭대(`|X| <= 5mm`)를 제외한 좌측(`+X`)·우측(`-X`) 메시는 각각 동측 소스에서만 전이하거나, 전이 후 `|X| > 8mm` 정점에서 반대측(`L↔R`) 본 가중치를 `0`으로 정리합니다(감사기 자동 `FAIL`: `|X| > 8mm`에서 반대측 `>= 1%` 정점 비율 `> 5%`).
   - **`Spine(0+1+2)` 합계 하체 침투 차단**: 상부 힙(`BUTT_UPPER`) 아래로 `Bip001_Spine + Spine1 + Spine2` 합계가 내려오지 않게 정리합니다.
     - **작업 권장 목표**: `CROTCH_FRONT <= 5%`, `CROTCH_MIDLINE <= 8%`, `BUTT_MID <= 10%`
     - **감사기 기본 임계치**: `CROTCH_FRONT > 5% WARN / > 15% FAIL`, `CROTCH_MIDLINE > 10% WARN / > 20% FAIL`, `BUTT_MID > 15% FAIL`, `BUTT_UPPER > 35% WARN`
2. **선별 이관 & A/B 후보 생성**:
   - **기본 차단 (`FAIL` 대상)**: **`Skn_*_Pelvis_FixN`** 가중치가 존재하면 전량 **`Bip001_Pelvis`**로 합산 이관합니다(상시 `0.059×` 2축 축소).
   - **압축 미확인 별도 본 (`WARN` 대상)**: **`Skn_*_Pelvis_Fix`** (`Yidhari` 등)는 무조건 차단하지 말고, 해당 캐릭터의 모션 SVD 또는 인게임 동작에서 눌림이 확인될 때만 선택적으로 이관합니다.
   - **A/B 후보 정의**:
     - **후보 A (원본 유지)**: 전이 직후 원본 웨이트 유지.
     - **후보 B (선택 이관)**: `Skn_*_Pelvis_FixN` 및 `Skn_*_Pelvis_01` 가중치를 **`Bip001_Pelvis`**로 합산 이관.
   - **절대 보존 본 확인**: **`Skn_*_Pelvis_04`**(`BUTT_MID` 목표 `20~32%`, 감사기 `< 0.5% FAIL / < 10% WARN`), **`Skn_*_RouTui`**(`BUTT_FOLD` `RouTui+Shake` 목표 `30~38%`), **`Skn_*_Thigh_Shake`**, `Skn_*_Thigh_Twist(02)`가 삭제되지 않았는지 확인합니다.
   - **금지**: `Pelvis_01~04`를 통째로 지운 뒤 남은 슬롯(`Thigh`)으로 단순 재정규화하지 마세요(일상 5클립 엉덩이 후면 돌출 손실 **1.93배 악화** + 전투 고간 눌림 악화).
3. **4뼈 Top-4 정규화 & 지오데식 스무딩**:
   - 이관 후 정점의 활성 본이 5개 이상이 되면 동일 본 중복 슬롯을 먼저 합산(collapse)하고, **보존 본(`Pelvis_04`, `RouTui`, `Thigh_Shake`, `Bip001_Pelvis`, 주력 `Thigh_Twist`)을 우선 유지한 채 비중이 가장 작은 비보존 본부터 절삭**해 4본(`Limit Total = 4`)으로 제한한 뒤 합계 `1.0`으로 정규화합니다.
   - 인접 정점 간 희소 `L1 > 0.6` 급전환 엣지 비율이 권장 기준(직접 `< 0.2%`, 감사기 자동 `FAIL > 2%`) 이내로 들어오도록 메시 표면을 따라 가볍게 스무딩합니다(하체 4뼈 활성률 참고 `~75%`, 평균 `L1 0.08~0.13`).

### Step 3. ZZZ 버텍스 컬러(`COLOR.RGBA`) 설정 & Blender 도메인/출력 바이트 검증
1. **ZZZ 하체 바디·타이트 의상 표준 채널값**:
   - **`COLOR.R` (외곽선 두께)**: 활성 외곽선(`R > 0`) 기준 공식 하체(`119.5~128.0`) 대비 슬림한 **불투명 피부·스타킹·타이트 의상 `R = 89~102` (대표값 `102` 또는 `90`)** 권장.
   - **`COLOR.R = 0` 선별 차단 구역**: **망사·레이스·파이핑·겹침 언더레이어·안감** 및 초고밀도 장식·신발·투명 레이어에만 적용(불투명 스타킹 표면에는 `89~102` 유지).
   - **`COLOR.G` (외곽선 Z-바이어스)**: **`127~128`**(`G/255 ≈ 0.50`, Z-바이어스 영점 고정 — 하체 `96%+` 유지, `G = 255` 제거로 고밀도 백페이스 검은 얼룩 차단).
   - **`COLOR.B` (헤어/특수 비트마스크)**: 하체 바디·의상은 **`0`** 유지 (Bit 5 **`(B & 0x20) != 0`** 등 비-0 비트 활성화 시 음영 평탄화 유발; 감사기 `B > 0` `> 0.5% WARN / > 5% FAIL`).
   - **`COLOR.A`**: 하체 기본 **`0`**.
2. **Blender Color Attribute 도메인 & 색공간 함정 방어**:
   - Blender의 Color Attribute는 도메인(`POINT` vs `CORNER`)과 타입(`BYTE_COLOR` vs `FLOAT_COLOR`)에 따라 익스포터가 sRGB↔Linear 감마 변환을 걸어 `0.5 (128)`을 입력했는데 실제 버퍼에 `188` 또는 `54`로 기록되는 사고가 매우 잦습니다.
   - 익스포트 직후 반드시 `scripts/audit_lower_body.py --tex ...`로 **실제 출력 `Texcoord.buf`의 원시 uint8 바이트**(`G_127_128_pct`, `B_gt_0_pct`, `B_bit5_pct`, `A_eq_0_pct`, `R_mean`)를 검증하세요.
3. **타 게임(WWMI 등) → ZZZ 이식 시 컬러 리셋**:
   - 외부 게임 모드는 `COLOR.RGBA`에 ZZZ와 완전히 다른 채널 규격을 씁니다. 외부 원본 메시를 ZZZ로 가져올 때는 **기존 `Color.buf` 값을 절대 그대로 승계하지 말고** 위 ZZZ 표준 `(R=90~102, G=128, B=0, A=0)`으로 리셋한 뒤 망사·파이핑·언더레이어만 `R = 0`으로 정리하세요.

### Step 4. 파츠 경계 3분류 처리 & `TEXCOORD1` 스무스 노멀 재베이크
하체 분할 경계와 겹침 레이어는 반드시 아래 3유형으로 분류해 다르게 처리합니다.

| 경계 유형 | 기하 조건 | 웨이트 처리 | 음영 `NORMAL` 처리 | `COLOR.R` & `TEXCOORD1` 처리 |
|---|---|---|---|---|
| **① 연속 피부 경계** (몸통↔다리 등) | `<= 0.3mm` 맞닿음 | **`L1 = 0.0000` 완전 용접** | **양측 노멀 용접** (`1~3°` 이내) | 양측 `COLOR.R` 연속(`89~102`) + `TEXCOORD1` 재베이크 |
| **② 단차 경계** (스타킹·하이레그 절개선 `4le↔4leg` 등) | `<= 0.3mm` 맞닿음 | **`L1 = 0.0000` 완전 용접** (동작 틈 `0mm`) | **단차 하드 엣지(`30~56°`) 유지** (살 눌림 음영 보존) | **양측 `COLOR.R` 연속 유지**(예: 양측 `102`, 한쪽만 `0` 금지!) + **`TEXCOORD1`만 공통 스무스 노멀 `Ns`로 재베이크** |
| **③ 2중 메시 껍질** (스타킹·팬티·가터·파이핑·안감) | **`1.8~2.1mm`** 오프셋 | 내피↔외피 웨이트 동기화 (`L1 ≈ 0.006~0.03`) | 외피 평행 / 안감 반전 유지 | 망사·레이스·파이핑·안감 **`COLOR.R = 0`** (내부 겹침 외곽선 제거) |

- **`TEXCOORD1` 재베이크 절차 (단일 파츠 & `4le↔4leg` 분할 경계 모두 대응)**:
  1. 같은 파츠 내부에서는 동일 3D 위치(소수 5자리 반올림) 정점들의 `NORMAL`을 합산·정규화해 스무스 노멀 `Ns`를 구합니다.
  2. **`4le ↔ 4leg`처럼 같은 컴포넌트 내 분할 파츠(`same_component: true`)이거나 별도 버퍼로 분할된 경계(`<= 0.3mm` 거리 매칭 정점 쌍)**에서는 **양측 경계 정점의 `NORMAL`을 함께 합산·정규화해 공통 스무스 노멀 `Ns`**를 구합니다.
  3. 양측 각각의 탄젠트 프레임(`B = cross(N, T.xyz) * T.w`, D3D UV 기준 `dot(B, dP/dv) > 0`)에 그 공통 `Ns`를 개별 투영해 `TEXCOORD1 = (dot(Ns, T.xyz), dot(Ns, B))`를 `float32×2`로 기록합니다.

### Step 5. 읽기 전용 버퍼 감사 & 인게임 최종 확인
1. **읽기 전용 감사기 실행** (사전 설치: `pip install numpy`, PowerShell/Bash 공용 한 줄). 아래 `scripts/...`는 이 `SKILL.md`가 있는 폴더 기준입니다. 작업 폴더가 다르면 스크립트를 절대 경로로 부르고, `--out-json`은 스킬 폴더가 아니라 사용자 작업 폴더로 지정합니다:
   ```bash
   python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --palette Body_palette_to_bone.json --tex BodyTexcoord.buf --ib BodyA.ib --out-json lower_body_audit.json
   ```
   *(이름표 없이 정수 버텍스 그룹을 추정할 때: `python -X utf8 scripts/audit_lower_body.py --pos BodyPosition.buf --blend BodyBlend.buf --inspect-groups`)*
2. **결과 판독 규칙 (코드 임계치 기준)**:
   - `overall_status == "INVALID_INPUT"` / `"UNSUPPORTED_RIG"` (`legacy_pelvis_lr` 등) / `"INCONCLUSIVE"`: 즉시 원인 해결(절대 `PASS` 취급 금지; 무팔레트 `--inspect-groups` 출력 상태 `INSPECT_ONLY_ESTIMATED`도 감사 `PASS`가 아님).
   - `overall_status == "FAIL"`: `issues`의 모든 구조 결함을 수정 후 재감사합니다:
     - 원시 가중치 오류(NaN/음수/합계 드리프트/미등록 인덱스)
     - `tier1_pelvis_fixn`: `Pelvis_FixN` 잔존 (`> 0` 정점)
     - `tier1_pelvis_01`: `CROTCH_FRONT Pelvis_01 > 25%` (`> 10%`는 `WARN`)
     - `tier2_pelvis_04_volume`: `BUTT_MID Pelvis_04 < 0.5%` (`< 10%`는 `WARN`)
     - `spine_lower_bleed`: `Spine(0+1+2)` 합계 과침투 (`CROTCH_FRONT > 15%`, `CROTCH_MIDLINE > 20%`, `BUTT_MID > 15%`; `CROTCH_FRONT > 5%`, `CROTCH_MIDLINE > 10%`, `BUTT_UPPER > 35%`는 `WARN`)
     - `lr_cross_bleed`: 좌우 교차 오염 (`|X| > 8mm`, 반대측 `>= 1%` 정점 비율 `> 5%`; `> 1.5%`는 `WARN`)
     - `edge_l1_gradient`: 엣지 `L1 > 0.6` 비율 `> 2%` (`> 0.5%` 또는 평균 `> 0.22`는 `WARN`)
     - `vcolor_lower_hygiene`: `COLOR.B > 0` 또는 `B_bit5_pct` `> 5%` (`> 0.5%`는 `WARN`)
   - `overall_status == "WARN"`: `pelvis_fix_unverified`(`Pelvis_Fix` 압축 미확인 별도 본), `Pelvis_01` `10~25%`, `G_127_128_pct < 80%`, `4뼈 < 45%` 등을 검토하고 필요 시 후보 A/B 비교합니다.
   - `skipped_checks`가 비어 있지 않으면(예: `--ib`/`--tex` 미지정 또는 특정 구역 정점 표본 부족으로 `NOT_EVALUATED`) 미평가 항목을 사용자에게 투명하게 고지합니다.
3. **인게임 6대 동작 최종 확인**:
   - 게임 내 6대 동작(**`Idle · Walk · Run · Dodge · Basic attack · Ultimate`**)과 깊은 눌림이 관찰된 `Dash attack`에서 ① 기본·대시 공격 시 고간 정면 함몰, ② 일상·전투 엉덩이 세로 높이·후면 볼륨 유지, ③ 스타킹/하이레그 절개선 틈새·외곽선 단차, ④ 역광·근접 시 검은 백페이스 얼룩 유무를 육안 확인한 뒤 최종 완료를 판단합니다.

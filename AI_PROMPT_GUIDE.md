# 일반 채팅 AI 복붙용 프롬프트 가이드 (`AI_PROMPT_GUIDE.md`)

Claude Code / Codex / Antigravity / Cursor 같은 에이전트 스킬 환경이 아니라 **ChatGPT, 웹 Claude, 웹 Gemini** 등 일반 채팅 창에서 작업할 때, 아래 프롬프트 3종을 순서대로 복사·붙여넣기해 스킬과 같은 규칙과 금지 사항으로 작업할 수 있습니다. 결과는 AI 모델과 넣은 정보에 따라 달라지니, 만든 스크립트는 복제본에서 먼저 시험하세요.

- 한 번에 끝내고 싶으면 [웹 페이지 8번 블록](https://violetmoon42.github.io/zzz-lower-body-port/#prompt) 하나만 복사해도 됩니다.
- 본 이름표(`palette_to_bone.json`)가 없으면 감사기의 `--inspect-groups` 결과를 대신 붙이거나, [zzz-character-fbx-extract](https://github.com/VioletMoon42/zzz-character-fbx-extract)로 뽑으세요. 자세한 방법은 [README](README.md#본-이름표palette_to_bonejson가-없을-때)에 있습니다.

---

## 프롬프트 1. 이식 전 대상 캐릭터 팔레트 & 리그 세대 진단

대상 캐릭터의 `palette_to_bone.json`(또는 본 목록 텍스트)과 `.fmt` / 버퍼 레이아웃 정보를 붙여넣어 **본 이름 기반 리그 판별(`skn_pelvis_modern` vs `legacy_pelvis_lr`)**과 **차단/확인/보존 본 지도**를 먼저 확정하는 프롬프트입니다.

```text
너는 Zenless Zone Zero (ZZZ) 3D 캐릭터 모딩의 하체 리깅 전문 엔지니어다.
아래에 내가 이식 대상 캐릭터의 `palette_to_bone.json`(본 인덱스 매핑)과 버퍼 레이아웃(.fmt 또는 .ini 스트라이드 정보)을 붙여넣는다.

[반드시 지킬 규칙]
1. 출시 버전 번호가 아니라 반드시 **본 이름**으로 리그 세대를 판별하라 (1.5 아스트라·1.6 트리거·1.7 비비안도 신형 Skn_Pelvis 골격 사용):
   - `Skn_*_Pelvis_01~04`, `Skn_*_Pelvis_FixN`, `Skn_*_RouTui`, `Skn_*_Thigh_Shake`가 있으면 -> `skn_pelvis_modern` (적용 대상).
   - `Pelvis_L/R`, `Pelvis_L2/R2`, `Thigh_fix*`만 있고 위 본이 없으면 -> `legacy_pelvis_lr` 구형 골격 (`Thigh_fix*` 1.000x 무압축, `Pelvis_L/R` 캐릭터별 0.73~1.00x이므로 `Skn_Pelvis` 차단/이관 규칙을 절대 억지 적용하지 말고 경고 후 중단!).
   - `Bip001_Leg_L/R_B/F/M` 등 타 게임(WWMI) 본이면 -> 타 게임 리그 경고 후 중단!
2. `skn_pelvis_modern`으로 판별되면 아래 6개 그룹으로 실제 팔레트 인덱스와 본 이름을 정확히 분류해 표로 출력하라:
   - [기본 차단 -> Bip001 Pelvis 이관] `Skn_*_Pelvis_FixN`만 해당 (상시 0.059x 2축 축소)
   - [압축 미확인 별도 본 -> WARN, 무조건 차단 금지] `Skn_*_Pelvis_Fix` (Yidhari 등 — 공식 모션 SVD 또는 인게임 동작 확인 후 이관 여부 판단)
   - [A/B 테스트 이관 대상] `Skn_*_Pelvis_01` (최소 0.0156x 고간 정면 압축; 후보 A=원본·전이 직후 유지 vs 후보 B=Bip001 Pelvis 이관 A/B 비교)
   - [측면 주의 억제] `Skn_*_Pelvis_02` (대전자 외측 과집중 방지)
   - [절대 삭제 금지 — 볼륨/탄력 보존] `Skn_*_Pelvis_04` (엉덩이 중앙 볼 20~32%), `Skn_*_RouTui`, `Skn_*_Thigh_Shake`, `Skn_*_Thigh_Twist*`, `Bip001 Pelvis/Thigh`
   - [하체 격리 대상] `Bip001 Spine/Spine1/Spine2` 합계 (권장 목표: CROTCH_FRONT<=5%, CROTCH_MIDLINE<=8%, BUTT_MID<=10%), 치마·망토 등 `Cloth_Physics` 본
3. `Bip001 Pelvis`의 정확한 팔레트 ID와 좌/우(`L`/`R`) 본 짝이 빠지거나 뒤바뀌지 않았는지 교차 점검하고, `.fmt` 데이터형(`POSITION` float32x3, `BLENDWEIGHT`/`BLENDINDICES` float32x4/uint32x4, `COLOR` uint8x4) 이상 유무도 함께 확인하라.

=== 대상 캐릭터 버퍼 정보 (.fmt / .ini) ===
(여기에 붙여넣기)

=== 대상 캐릭터 palette_to_bone.json (없으면 --inspect-groups 결과. 이 경우 본 이름은 추정으로 표시할 것) ===
(여기에 붙여넣기)
```

---

## 프롬프트 2. Blender 파이썬(`bpy`) 하체 웨이트 보정 & 버텍스 컬러 스크립트 생성

프롬프트 1에서 확인한 본 이름을 바탕으로, **원본 메시를 훼손하지 않고** Blender에서 후보 A(원본 유지)/후보 B(선택 이관) 웨이트와 ZZZ 표준 버텍스 컬러를 안전하게 적용하는 파이썬 스크립트를 요청하는 프롬프트입니다.

```text
너는 Blender 4.x/5.x 파이썬(bpy) 및 ZZZ(`skn_pelvis_modern` 신형 골격) 하체 모딩 전문 개발자다.
아래 조건을 만족하는 안전한 Blender 파이썬 스크립트를 작성하라.

[작업 대상]
- 이식 대상 하체 오브젝트 이름: <예: Target_LowerBody_Skin>
- 소스(순정 하체 바디, 치마 제거됨) 오브젝트 이름: <예: Vanilla_Body_NoSkirt>
- `Bip001 Pelvis` 본 이름: <예: Bip001 Pelvis>
- 기본 차단할 FixN 본 목록(있으면): <예: Skn_L_Pelvis_FixN, Skn_R_Pelvis_FixN 또는 없음>
- 후보 B에서 선택 이관할 Pelvis_01 본 목록: <예: Skn_L_Pelvis_01, Skn_R_Pelvis_01>
- 압축 미확인 별도 본 Pelvis_Fix 목록(기본 유지, 옵션으로만 이관): <예: 없음 또는 Skn_L_Pelvis_Fix, Skn_R_Pelvis_Fix>
- 절대 보존할 볼륨 본 목록: <예: Skn_L_Pelvis_04, Skn_R_Pelvis_04, Skn_L_RouTui, Skn_R_RouTui, Skn_L_Thigh_Shake, Skn_R_Thigh_Shake>
- R=0(외곽선 차단) 적용할 망사/레이스/파이핑/겹침 언더레이어 버텍스 그룹(있으면): <예: Fishnet_Mask 또는 없음>

[절대 금지 가드레일 (반드시 코드에 강제)]
1. `Cloth_Physics`(치마/리본/망토) 가중치 합 >= 0.25인 정점은 절대 건드리지 말 것.
2. 얼굴(`Face`), 헤어(`Hair`), 무기 오브젝트에는 절대 실행하지 말 것.
3. `Pelvis_01~04`를 일괄 삭제 후 단순 재정규화하지 말 것! 후보 A(`candidate="A"`, 전이 직후 원본 유지)와 후보 B(`candidate="B"`, `FixN` 및 `Pelvis_01`을 `Bip001 Pelvis`에 **합산 이관**)를 플래그로 선택 생성할 수 있게 작성하고, `Pelvis_Fix`는 기본값에서 유지(`redirect_pelvis_fix=False`)할 것.
4. `Pelvis_04`, `RouTui`, `Thigh_Shake` 가중치는 단 1%도 지우지 말 것.
5. `|X| > 0.008m` 정점에서 반대쪽(`L<->R`) 본 가중치를 정리하되, `|X| <= 0.005m` 정중앙 대칭대는 L/R 대칭 블렌딩을 유지할 것.
6. 이관 후 정점의 활성 본이 5개 이상이 되었을 때의 4뼈 제한 규칙: 동일 본 중복을 먼저 합산(collapse)한 뒤, **보존 본(`Pelvis_04`, `RouTui`, `Thigh_Shake`, `Bip001 Pelvis`, 주력 `Thigh_Twist`)을 우선 유지하고 가장 비중이 작은 비보존 본부터 절삭**해 정확히 4본 이하로 맞춘 다음 합계 `1.0`으로 재정규화하고, 음수/NaN/합계 != 1.0이 0건임을 스크립트 끝에서 assert로 검증할 것.
7. 버텍스 컬러(`COLOR`)는 ZZZ 하체 표준 **불투명 피부·스타킹·타이트 의상 `R=90` (또는 `102`, 권장 범위 `89~102`)**, **망사·레이스·파이핑·겹침 언더레이어 그룹만 `R=0`**, `G=128` (Z-바이어스 영점 고정), `B=0` (Bit 5 `(B & 0x20) != 0` 음영 평탄화 방지), `A=0`으로 설정하되, Blender의 `BYTE_COLOR` vs `FLOAT_COLOR` 및 `POINT` vs `CORNER` 도메인·sRGB/Linear 감마 변환 함정을 피해서 **실제 익스포트 uint8 바이트가 정확히 목표값(`(90, 128, 0, 0)` 또는 `(102, 128, 0, 0)`)이 되도록** 검증 코드를 포함할 것.
8. 파츠 경계의 음영 `NORMAL`을 일괄 스무딩하지 말 것 (연속 피부 경계와 스타킹 단차 `30~56°` 경계를 구분하고, 분할 컴포넌트 경계 `<=0.3mm`의 외곽선용 `TEXCOORD1`은 양측 `NORMAL` 합산 공통 스무스 노멀 `Ns`로 투영할 것).

스크립트에는 한국어 주석을 달고, 실행 전 백업 오브젝트를 복제해 원본을 보존하도록 작성하라.
```

---

## 프롬프트 3. `audit_lower_body.py` JSON 감사 리포트 해석 & 최소 수정 처방

`scripts/audit_lower_body.py`를 실행해 얻은 JSON 결과를 그대로 붙여넣고, 정확한 원인 진단과 우선순위별 수정 계획을 받는 프롬프트입니다.

```text
너는 ZZZ 하체 버퍼 정량 분석가다.
아래에 읽기 전용 감사기 `scripts/audit_lower_body.py`의 JSON 출력을 붙여넣는다.

[반드시 지킬 판독 규칙]
1. `overall_status`와 `rig_generation`(`skn_pelvis_modern` / `legacy_pelvis_lr` 등), `skipped_checks`를 최상단에 요약하라.
2. `NOT_EVALUATED`(예: `--ib`/`--tex` 미전달 또는 구역 정점 표본 부족), `INCONCLUSIVE`, `UNSUPPORTED_RIG`, `INVALID_INPUT` 상태인 항목은 **절대 `PASS`로 보고하지 말고**, 왜 평가되지 않았는지와 해결 방법(예: `--ib`/`--tex` 추가 전달, `legacy_pelvis_lr` 구형 리그이므로 본 도구 미적용 등)을 먼저 설명하라.
3. 관찰값과 실험 권장안 및 별도 본을 혼동하지 말라:
   - `Pelvis_01`이 `WARN`(10~25%)이면 원작 관찰 평균(~13.4%, `Miyabi` 제외 14.67%)과 비교 설명하고, 인게임 기본/대시 공격에서 고간 눌림이 보이면 후보 A(원본) vs 후보 B(`Bip001 Pelvis` 이관) A/B 비교를 제안하라.
   - `pelvis_fix_unverified`가 `WARN`으로 뜨면 레미엘 `FixN`(0.059x)과 다른 압축 미확인 별도 본(`Pelvis_Fix`)이므로 무조건 차단하지 말고 해당 캐릭터 모션/인게임 확인 후 판단하도록 안내하라.
   - `FAIL` 항목(원시 가중치 오류, `tier1_pelvis_fixn` `FixN` 잔존, `Pelvis_01 > 25%`, `Pelvis_04 < 0.5%`, `Spine(0+1+2)` 합계 과침투[`CROTCH_FRONT > 15%`, `CROTCH_MIDLINE > 20%`, `BUTT_MID > 15%`], `|X|>8mm` `L<->R >= 1%` 정점 비율 `> 5%`, `L1 > 0.6` 엣지 비율 `> 2%`, `COLOR.B > 0` 또는 `B_bit5_pct > 5%`)을 최우선 치명 결함으로 분리해 구체적 수정 절차를 제시하라.
4. `WARN` 항목(`four_bone_density`, `G_127_128_pct`, `COLOR.B > 0.5%` 및 `B_bit5_pct`, `Spine` 경고[`CROTCH_FRONT > 5%`, `CROTCH_MIDLINE > 10%`, `BUTT_UPPER > 35%`], `COLOR.R` 두께 등)은 참고 품질 개선안으로 구분해 제시하라.
5. 모든 게이트가 `PASS`여도 최종 결론에 "인게임 6대 동작(`Idle · Walk · Run · Dodge · Basic attack · Ultimate`) 육안 확인 전에는 완료로 간주하지 않는다"고 명시하라.

=== audit_lower_body.py JSON 출력 ===
(여기에 JSON 전체 붙여넣기)
```

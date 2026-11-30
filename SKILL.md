---
name: resigner
description: 한국어 바이브코딩 디자인 하네스. UI 디자인 작성·신규 디자인·기존 사이트/스크린샷/코드의 디자인 개선 요청 시 사용한다. 자기완결 HTML 생성 → Playwright 스크린샷·콘솔 오류 수집 → 검수 에이전트 3명 전원 합의 검수(지적 항목도 전원 동의만 인정)를 통과해야만 산출물이 확정된다. 디자인 작성, 레이아웃 개선, 스크린샷 기반 검증이 필요한 작업에서 이 절차 외의 방식으로 디자인을 넘기지 않는다.
---

# resigner 사용법

## 준비
1. `pip install playwright` — 브라우저는 chromium 우선, 없으면 설치된 msedge를 자동 사용한다.
2. `config.json`이 없으면 `config.example.json`을 복사해 `base_url`·`model`을 채운다. 값은 로컬에만 두고 저장소에 커밋하지 않는다.

## 명령
```
python harness.py design "디자인 요청" --source <사이트 URL|이미지|코드/html 파일> [--rounds N] [--agents N]
python harness.py design "디자인 요청"          # 기준 없는 신규 디자인
python harness.py "일반 요청"                    # 대화 모드 단발(입·출력 한국어 교정 포함)
python harness.py                                # 대화 모드, /exit 종료
```

## 검증 절차 (우회 금지)
1. 입력 교정 → 기준 준비(URL이면 기준 스크린샷 촬영) → 자기완결 HTML 생성.
2. Playwright로 전체 페이지 스크린샷 + 콘솔/페이지/네트워크 오류 수집.
3. 검수 에이전트 `--agents`명(기본 3) 동시 독립 판정, 전원 `PASS`만 통과.
4. FAIL이면 지적 항목 병합(동일 문제 표현 중복 제거) → 전원 투표 → 전원 동의 항목만 designer에게 되돌려 재생성. `--rounds`(기본 2)까지 반복.

## 결과 해석

- `work/<실행시각>-<pid>/vN.html` = 판본, 최종 PASS 판본이 산출물. `vN.png` = 해당 판본 스크린샷, `base.png` = 기준.
- 출력의 `검토: PASS`는 전원 합의 통과, `FAIL(합의 항목만 반영)` 아래 항목이 확정 지적이다.
- 라운드 소진 시 마지막 판본이 나오지만 미통과 상태다. PASS 문구를 확인하지 못했다면 산출물을 확정하지 않는다.

## 제약
- 개선 작업은 `--source` 기준의 구조·내용을 유지하고 디자인만 바꾼다.
- 산출물은 외부 CDN·폰트 없는 인라인 자기완결 HTML이다.
- 모든 사용자 노출 문구는 한국어로 교정된다.

# resigner

OpenAI 호환 채팅 엔드포인트에서 동작한다. 엔드포인트 주소와 모델 식별자는 저장소에 두지 않고 로컬 `config.json`에만 담는다(`config.example.json` 복사).

## 공통 동작
1. 입력 교정: 사용자 요청을 동일 모델의 교정 호출로 자연스러운 한국어로 정리 (`prompts/proofread.md`).
2. 답변 생성: 한국어 바이브코딩 시스템 프롬프트로 응답 (`prompts/system.md`).
3. 출력 검증: 답변을 다시 한국어로 교정하고 문법·오탈자·적절성·존대를 확인한 뒤 출력(`skills/output-verification`).

시스템 프롬프트 규칙: 한국어 출력, 존대(해요체) 기반 간결한 말투, 요청 범위만 수행, 의견·상황 설명 금지, 불필요한 주석 금지, 출력 전 검증.

## 디자인 모드
디자인은 작성으로 끝나지 않고 스크린샷 검토까지 진행한다.

```
harness.py design "요청" [--source 기준] [--rounds N] [--agents N] [--work 작업폴더]
```

1. 기준 준비: `--source`가 사이트 URL이면 Playwright로 기준 스크린샷을 촬영, 이미지면 그대로, 코드/html 파일이면 텍스트(와 필요 시 렌더링)를 참고로 주입. 개선 작업은 항상 이 기준을 바탕으로 수행하며 원본은 수정하지 않는다. 모든 생성·수정은 작업 폴더(`--work`, 미지정 시 하네스 `work/` 아래 자동 생성 — 로컬 원본 대상이면 진행 전 사용자 확인) 안에서만 일어난다.
2. 생성: 기준이 html 파일이면 CSS 오버레이 모드 — 디자이너(`prompts/override.md`)가 개선 스타일시트만 출력하고 하네스가 원본 `</head>` 직전에 주입하므로 원본 마크업·스크립트·동작이 보존된다. 그 외 기준과 무기준 작업은 디자이너 프롬프트(`prompts/designer.md`)로 자기완결 HTML 1개를 산출한다. 산출물은 `vN.html`로 작업 폴더에 저장.
3. 촬영: Playwright(msedge 채널)로 렌더링 스크린샷 + 콘솔/페이지/네트워크 오류 + 버튼 클릭 상호작용 기록(최대 10개, 클릭 전후 DOM 변화) 수집. 기준 페이지도 같은 클릭 기록을 남겨 비교 기준을 만든다 (`capture.py`).
4. 합의 검수: 비전 검토 프롬프트(`prompts/review.md`)를 쓰는 검수 에이전트 `review_agents`명(기본 3)이 동시에 독립 판정하고, 전원 `PASS`여야 통과. 기능 판정은 기준 상대다 — 기준에서 반응한 버튼이 결과에서만 무변화일 때만 지적한다. FAIL 시 지적 항목을 병합(`prompts/merge.md`)·투표(`prompts/vote.md`)해 전원 동의 항목만 수정 지시로 인정한다. 동의 항목이 없으면 PASS로 전환.
5. 수정: FAIL이면 스크린샷과 합의된 지적 항목을 모델에게 되돌려 HTML 재생성, 3~4를 반복(`--rounds`, 기본 2회 추가. 검수 인원은 `--agents`).

## 실행
```
python harness.py design "<디자인 요청>" --work "<작업 폴더>"
python harness.py design "<개선 요청>" --source "<기준 URL|이미지|코드 파일>" --work "<작업 폴더>"
python harness.py "요청 텍스트"   # 대화형 일반 모드 단발
python harness.py                 # 대화 모드, /exit로 종료
```

## 설정
`config.json`(저장소 미포함): `base_url`, `model`, `max_tokens`(추론 예산 소진 시 `max_tokens_hard_cap`까지 자동 상향 재시도), `timeout_sec`, 단계별 `temperature`, `viewport`, `review_agents`, `review_rounds`, `max_context_chars`. `config.example.json`을 복사해 채운다.

## 의존성
파이썬 표준 라이브러리 + `playwright`(`pip install playwright`). chromium이 없으면 설치된 msedge를 사용하므로 별도 브라우저 설치 불필요.

## 스킬로 사용
이 저장소는 에이전트 스킬 형태다. 루트 `SKILL.md`(디자인 절차), `skills/privacy-protection/SKILL.md`(개인 정보 보호), `skills/output-verification/SKILL.md`(출력 전 검증)를 제공한다.

1. 저장소를 클론한다: `git clone https://github.com/milkyway0308/resigner`
2. 에이전트의 스킬 경로(스킬 디렉터리 설정)에 클론 경로를 등록한다. 에이전트는 `SKILL.md`의 description으로 발동 시점을 판단하고 동일 절차(생성 → 촬영 → 3인 합의 검수)를 지킨다.
3. 스킬이 지정하는 실행 명령은 위 `실행` 섹션과 같다. 검수 우회·기준(`--source`) 생략은 스킬 위반으로 본다.
4. 이 저장소에 커밋하기 전에는 `skills/privacy-protection` 절차를 적용한다. 개인 신원·모델명·엔드포인트·작업 흔적이 히스토리에 남지 않는다.
5. 원본 파일 수정 금지: 하네스는 기준 파일을 읽기만 하고, 작업 폴더 밖의 어떤 파일도 생성·수정하지 않는다. 작업 폴더 미지정 시 후보를 제시해 사용자 확인을 받는다.
6. 출력 전 검증: 보고·질문은 전송 전 문법·오탈자·적절성 검증과 존대 통일을 거친다(`skills/output-verification`). 반말 보고는 불허한다.
7. 경로 보고 규칙: 사용자에게 알리는 모든 경로는 절대 경로이며, 상대 경로는 사용하지 않는다.

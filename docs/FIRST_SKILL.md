# 첫 스킬: 앱 가격 비교 XLSX 만들기 (Codex / Claude Code)

한국 1인 앱·게임 개발자의 유료화에서 가격과 전환율을 따로 바꿔
한 달 손익을 비교하는 실습입니다. **설치 전 [실제 가상 XLSX](../skills/pricing-scenario/assets/pricing-scenario.xlsx)를 바로 열어볼 수 있습니다.**
기존 Codex/Claude Code에 `pricing-scenario` 한 스킬을 복사할 수
있으며, 직접 생성은 Kit 전체 설치나 계정 연결 없이 가능합니다.
수식 포함 XLSX를 생성하는 가상 데이터 모델이며 가격 추천이나
실제 스토어 수수료·세무·매출 검증이 아닙니다.

## 1. 소스 확인 및 새 실습 프로젝트 준비

Git과 Python 3.11 이상이 필요합니다. 예시는 macOS/Linux에서
`python3`를 사용합니다. Windows PowerShell에서는 `python`이 같은
버전을 가리키면 `python`, Python Launcher를 쓰면 `py -3`로 바꾸세요.
아래 두 폴더가 아직 없는, 신뢰할 수 있는 로컬 부모 폴더에서 실행합니다.

```sh
git clone --depth 1 https://github.com/torisKR/toris-k-indie-app-kit.git
mkdir my-pricing-demo
cd my-pricing-demo
```

복사 전에 이 저장소의 [스킬 지침](../skills/pricing-scenario/SKILL.md),
[생성기](../skills/pricing-scenario/scripts/generate_workbook.py),
[MIT 라이선스](../skills/pricing-scenario/LICENSE)를 확인하세요.
현재 디렉터리는 기존 Kit가 아닌 프로젝트입니다. 실습을 마친 뒤
실제 기존 프로젝트에 적용한다면 두 경로를 직접 확인하고 바꾸세요.

## 2. 사용하는 에이전트 하나를 선택

아래 명령은 검토한 소스 폴더 전체(스크립트·예시·MIT 라이선스 포함)를
프로젝트의 지정 위치에 복사합니다. 새 디렉터리에만 쓰며, 대상 폴더가
이미 있으면 실패하므로 기존 스킬을 덮어쓰지 않습니다. 기존 스킬
업데이트는 별도로 차이를 검토하세요. 이 명령은 파일 복사일 뿐이며
네트워크, 별도 패키지 설치, 스크립트 자동 실행, 사용자 전역 설정을
변경하지 않습니다. **원본·부모·대상 경로 모두 직접 확인한 실제
로컬 디렉터리만 사용하고 심볼릭 링크나 다른 프로젝트를 가리키는
경로를 사용하지 마세요.**

### Codex

공식 프로젝트 스킬 경로는 `.agents/skills/<name>/SKILL.md`입니다.

<!-- test: codex-copy -->
```sh
python3 -B -c "import shutil,sys; shutil.copytree(sys.argv[1],sys.argv[2])" "../toris-k-indie-app-kit/skills/pricing-scenario" ".agents/skills/pricing-scenario"
```

같은 프로젝트에서 Codex를 새로 열어 `/skills`에서
`pricing-scenario`를 확인하고 다음처럼 명시적으로 선택해 보세요.

```text
$pricing-scenario 합성 예시 JSON만 사용해서 이 프로젝트에 pricing-demo.xlsx를 새로 만들어 줘. 기준 시나리오와 가격 인하 시나리오의 손익·손익분기 건수를 한국어로 비교해 줘. 실제 수수료·매출로 주장하거나 기존 파일을 수정하지 마.
```

### Claude Code

공식 프로젝트 스킬 경로는 `.claude/skills/<name>/SKILL.md`입니다.

<!-- test: claude-copy -->
```sh
python3 -B -c "import shutil,sys; shutil.copytree(sys.argv[1],sys.argv[2])" "../toris-k-indie-app-kit/skills/pricing-scenario" ".claude/skills/pricing-scenario"
```

같은 프로젝트에서 Claude Code를 새로 열고 다음처럼 호출합니다.

```text
/pricing-scenario 합성 예시 JSON만 사용해서 이 프로젝트에 pricing-demo.xlsx를 새로 만들어 줘. 기준 시나리오와 가격 인하 시나리오의 손익·손익분기 건수를 한국어로 비교해 줘. 실제 수수료·매출로 주장하거나 기존 파일을 수정하지 마.
```

스킬이 표시되지 않으면 프로젝트 위치와 복사한 스킬 경로를 재확인하고
세션을 재시작하세요. 파일 배치 및 아래 로컬 생성의 재현은 모델의
실제 선택이나 응답 품질을 검증한 결과와 다릅니다.

## 3. 에이전트 없이도 동일한 XLSX를 직접 만들기

에이전트가 없다면 위에서 복사한 스킬의 생성기를 직접 실행할 수
있습니다. 다음 명령은 사용하는 쪽 하나만 실행합니다. 에이전트가
이미 `pricing-demo.xlsx`를 만들었다면 다시 실행할 필요가 없습니다.

Codex 위치:

<!-- test: codex-generate -->
```sh
python3 -B .agents/skills/pricing-scenario/scripts/generate_workbook.py --input .agents/skills/pricing-scenario/assets/scenario-input.json --output pricing-demo.xlsx
```

Claude Code 위치:

<!-- test: claude-generate -->
```sh
python3 -B .claude/skills/pricing-scenario/scripts/generate_workbook.py --input .claude/skills/pricing-scenario/assets/scenario-input.json --output pricing-demo.xlsx
```

종료 코드 0과 프로젝트 루트의 새 `pricing-demo.xlsx`를 확인하세요.
같은 출력 파일이 있으면 종료 코드 2를 반환하고 원본을 유지합니다.
별도 계정, API 키, 추가 Python 패키지가 필요하지 않습니다.

XLSX의 `Inputs`에는 입력 가정, `Results`에는 실제 수식 결과가
있습니다. 포함된 가상 시나리오 중 두 행은 다음과 같습니다.

| 시나리오 | 가격 | 전환율 | 손익 | 손익분기 유료 건수 |
| --- | ---: | ---: | ---: | ---: |
| Base scenario | 4,900원 | 1.5% | 440,100원 | 174건 |
| Lower price only | 3,500원 | 1.5% | 91,500원 | 261건 |

가격만 조정한 두 가정의 기간은 같고, 방문자 20,000명 및 고정비
600,000원을 가정했습니다. 현재 입력의 계산 캐시와 수식을 대조하는
실습이며 스프레드시트 프로그램에서 편집 후 재계산하는 검수는 별개입니다.

실제 앱에 적용할 때는 스킬의 JSON 예시를 프로젝트의 **새 입력 파일에
복사**하여 사용자가 확인한 방문자·전환율·가격·건당 비용·수수료·고정비
가정을 바꿉니다. 예를 들어 가상 전환율 1.5%는 `conversion_bp: 150`,
가상 수수료율 17%는 `fee_bp: 1700`입니다(100 bp = 1%). 실제 계정의
수수료나 세율을 의미하지 않습니다. `price_krw`(세금 제외 가격),
`variable_cost_krw`(건당 비용), `fixed_cost_krw`(기간 고정비)는 모두
정수 원화입니다. 입력 규격은 [모델·검수 기준](../skills/pricing-scenario/references/model-and-acceptance.md)에서
확인하고 새 XLSX 경로에 생성하세요. 다른 스킬은 전체 Kit나 추가
도구가 필요한 경우도 있으므로 각각 필요한 입력과 실행 범위를 확인합니다.

공식 로컬 경로·호출 참고(2026-12-30 확인):
[Codex 스킬](https://learn.chatgpt.com/docs/build-skills) ·
[Claude Code 스킬](https://code.claude.com/docs/en/skills) ·
[Agent Skills 사양](https://agentskills.io/specification).

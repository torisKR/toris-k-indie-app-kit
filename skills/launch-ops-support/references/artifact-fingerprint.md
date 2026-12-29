# 한 출시 후보 산출물의 바이트 기록 초안

빌드 후 사람이 테스트한 파일과 이후 다시 선택한 파일의 바이트가
바뀌었는지 확인하려면, 기존 [출시 운영 체크리스트](../../../docs/LAUNCH_CHECKLIST.md)의
파일 존재 확인과 별도로 정확한 파일 크기와 SHA-256을 기록할 수 있습니다.
이 독립 실행기는 **직접 지정한 한 로컬 파일만** 읽어서 바이트 기록 초안을
stdout으로 제공합니다. 운영 체크리스트에 필드를 추가하거나 심사, 게시,
앱 이전 상태를 바꾸지 않습니다.

## 가상 예시 실행

Python 3.11+ 표준 라이브러리만 필요합니다. 저장소 루트에서 실행합니다.
[합성 텍스트 파일](../assets/artifact-synthetic.txt)은 실제 앱·게임 빌드가
아니며 APK/AAB/IPA, 서명된 패키지, 실행 파일로 사용할 수 없습니다.
줄바꿈 없는 109바이트 ASCII 텍스트로 OS별 Git 줄바꿈에도 해시가 같습니다.
버전·빌드 ID·커밋·기록 시각은 모두 가상 선언입니다.

```sh
python -B skills/launch-ops-support/scripts/fingerprint_artifact.py --artifact skills/launch-ops-support/assets/artifact-synthetic.txt --app orbit-garden --target ios --version 0.1.0 --build-id 12.1 --source-commit 0123456789abcdef0123456789abcdef01234567 --recorded-at 2027-01-04T00:30:00Z --output json
```

실제 출력의 바이트 측정 부분은 다음과 같습니다.

```json
{
  "bytes": 109,
  "sha256": "513472840d1385d16b424c1ea11dd1058a721e1aedfc2b217199722008f0cec3"
}
```

기준값을 명시하지 않았으므로 `status: fingerprinted`이고
두 비교 상태는 `not_requested`입니다. 이미 검토한 별도 신뢰 기록이
있다면 명시 기준값과 비교하세요. 아래 명령은 같은 가상 파일과 위
가상 값의 재비교 실습일 뿐 실제 검토를 증명하지 않습니다.

```sh
python -B skills/launch-ops-support/scripts/fingerprint_artifact.py --artifact skills/launch-ops-support/assets/artifact-synthetic.txt --app orbit-garden --target ios --version 0.1.0 --build-id 12.1 --source-commit 0123456789abcdef0123456789abcdef01234567 --recorded-at 2027-01-04T00:30:00Z --expect-bytes 109 --expect-sha256 513472840d1385d16b424c1ea11dd1058a721e1aedfc2b217199722008f0cec3
```

두 기준이 일치하여 종료 0입니다. 같은 명령에서 `--expect-bytes 108`로
바꾸면 크기 비교만 불일치가 되어 종료 1이며, 실제 SHA-256 및 바이트
보고서는 그대로 제공됩니다. 해시 일치는 읽은 파일 바이트와 제공한
기준 다이제스트의 일치뿐입니다. 크기만 일치할 때 같은 바이트라는
결론을 내리지 마세요. 방금 같은 파일에서 계산한 값을 다시 기준으로
제공해도 독립 검토가 되지 않습니다.

## 입력 계약

모든 옵션은 생략형·반복을 허용하지 않습니다. 정확히 한 파일과 아래
메타데이터를 명시합니다. 이 메타데이터는 사용자가 정한 식별용 선언이며
도구가 저장소, 빌드 파일, 패키지, 스토어와 비교하거나 유효성을 확인한
결과가 아닙니다.

| 옵션 | 규칙 |
| --- | --- |
| `--artifact` (필수) | 명시 로컬 정규 파일 한 개의 경로. 링크/reparse leaf, 디렉터리, 특수 파일, 빈 파일 거부 |
| `--app` (필수) | 1~63자의 lowercase ASCII slug, 문자로 시작하고 영문·숫자·단일 하이픈 |
| `--target` (필수) | `android` 또는 `ios` |
| `--version` (필수) | `X.Y.Z`, 각 구성 요소는 선행 0 없는 숫자 1~9자리(0 허용) |
| `--build-id` (필수) | 점으로 구분한 숫자 구성 요소 1~3개, 각각 위와 동일. Android/iOS 빌드 ID의 실제 스토어 유효성을 검증하지 않음 |
| `--source-commit` (필수) | 40자리 소문자 16진 Git SHA-1 형태, 기존 Git 조회나 실제 빌드의 출처 검증 없음 |
| `--recorded-at` (필수) | 유효한 UTC 날짜·시각 `YYYY-MM-DDTHH:MM:SSZ` (1900~9999년, 소수 초·오프셋·윤초 없음), 사용자 선언이고 현재 시각을 자동 기록하지 않음 |
| `--expect-sha256` (선택) | 별도 신뢰 기록의 64자리 소문자 16진 SHA-256 |
| `--expect-bytes` (선택) | 별도 신뢰 기록의 바이트 수, ASCII 정수 1~2,147,483,648 |
| `--max-bytes` (선택) | 허용 파일 크기/읽기 범위, ASCII 정수 1~2,147,483,648, 기본 536,870,912 (512 MiB); 최대 2 GiB |
| `--output` (선택) | `text` (기본 한국어 텍스트), `json` |

정수 옵션은 부호, 선행 0, 소수, 지수, 공백 및 비 ASCII 숫자를
허용하지 않습니다. `--expect-bytes`는 실제 파일 크기 cap과 별도의
기준값이므로 cap보다 크더라도 유효한 범위 안이면 비교합니다.
원하는 파일이 기본 cap을 초과하면 도구가 읽기를 시작하기 전에
거부합니다. 필요한 경우 확인하고 더 큰 cap을 명시하되 2 GiB를
초과하는 파일은 이 도구의 범위 밖입니다.

## 출력 및 판정

JSON에서 `scope`는 `local_explicit_artifact_byte_fingerprint_draft`,
`schema_version`은 1입니다.

- `declared`: 앱 slug, target, version, build_id, source_commit,
  recorded_at. 사용자 선언 그대로이며 검증되지 않은 메타데이터입니다.
- `observed`: 읽은 바이트 수와 SHA-256. 파일 경로, 이름, 본문, 기타
  로컬 경로 목록은 출력하지 않습니다. `max_bytes`는 적용한 읽기 cap입니다.
- `comparison.sha256`, `comparison.bytes`: 각 `expected`(미지정 시
  null)와 `status`(`not_requested`, `match`, `mismatch`)입니다.
- `release_approved`, `declared_metadata_verified`,
  `artifact_format_or_signing_verified`, `external_actions_performed`는
  모두 항상 false입니다.
- 같은 선언·기준값·파일 바이트 입력이면 두 출력 형식 각각에 같은
  결과가 나옵니다. 선언 시각은 실제 시간으로 바뀌지 않습니다.

| 종료 코드 | 의미 |
| --- | --- |
| 0 | 지문만 생성(`fingerprinted`) 또는 명시 기준이 모두 일치(`expected_values_match`). 출시/심사 승인 아님 |
| 1 | 한 개 이상의 명시 기준 불일치(`expected_values_mismatch`). 관측 지문은 제공하지만 변경 이유와 해당 빌드의 테스트 상태를 사람이 다시 확인 |
| 2 | 잘못된 인수·경로·파일 유형·크기·읽기/메타데이터 변화/출력 오류. 입력/읽기 오류는 stderr 진단만, stdout 보고서 없음 |

UTF-8·LF stdout만 제공하며 도구가 출력 파일을 작성하거나 기존
운영 체크리스트 상태를 수정하지 않습니다. 기록 저장이 필요하면 사람이
보고서를 검토해 별도 새로운 기록 경로를 선택합니다. 실제 커밋 ID,
빌드 ID, 버전, 해시와 크기는 결과에 포함되므로 공개 전에 검토하세요.
OS의 파이프/리디렉션 출력 오류 시 일부 출력 전송이 발생할 수 있으니
종료 코드를 확인하세요.

## 읽기 범위와 한계

명시 파일 leaf의 존재, 정규 파일 타입, 링크/reparse 여부와 크기를
먼저 확인합니다. 읽기 전후 파일 및 경로의 메타데이터
(장치·inode·크기·수정 시각·ctime)와 실제 읽은 바이트 수가 일치하지
않으면 보고서 없이 거부합니다. Windows의 CPython 3.12에서는
경로의 ctime과 열린 파일의 ctime이 서로 다른 종류의 시각일 수 있으므로
경로↔열린 파일 간에는 공통 장치·inode·크기·수정 시각과 birthtime(생성 시각,
제공되는 경우)을 대조합니다. 같은 종류의 관측(읽기 전후 경로끼리,
열린 파일끼리)은 ctime과 제공된 birthtime도 각각 비교합니다. Windows
Python 3.11처럼 birthtime이 없으면 양쪽의 기존 ctime 비교를 유지하며,
한쪽만 birthtime이 제공되면 거부합니다. POSIX의 기존 ctime 비교는
동일하게 유지합니다.
[Python 3.12 Windows stat 설명](https://docs.python.org/3.12/library/os.html#os.stat_result)과
[CPython 3.12.10의 경로 stat 구현](https://github.com/python/cpython/blob/v3.12.10/Modules/posixmodule.c#L2139-L2164)을
참고하세요. 파일을 실행·압축 해제·파싱하지 않고,
최대 1 MiB씩 streaming SHA-256을 적용합니다. EOF 확인 시 cap을
초과한 입력은 첫 초과 바이트에서 중단하므로 최대 cap+1바이트를 읽습니다.
상위 경로와 실행 중 파일을 신뢰할 수 있고 변경되지 않는다는 전제입니다.
파일시스템별 메타데이터 차이, 경쟁 조건, 동시 변경에 대한 완전한
보안 샌드박스/락/무결성 증명이나 서명 검증이 아닙니다. 상위 경로의 링크·별칭이나 하드링크 여부를 별도로 판별하지 않으며
파일 목록·원본 저장소를 탐색하지 않습니다.

해시는 사용자가 선택해 읽은 **로컬 바이트**만 식별합니다.
실제 패키지 종류, 아키텍처·서명, 소스 커밋과 빌드 번호, 서명자 신원,
권리/개인정보, 테스트 품질, 실제 스토어에 제출된 버전·심사·배포
상태와 동일한지는 별도 확인이 필요합니다. 해시나 크기가 같다는 이유로
검토가 완료되었다고 표시하지 마세요. 게시·제출·이전·배포·복구 등
외부 변경은 해당 버전과 타깃에 대한 별도 승인 및 최신 공식 조건을
확인한 뒤에만 수행합니다. 이 실행기는 네트워크, 외부 도구 호출,
빌드, 파일 쓰기, 실행, 업로드를 하지 않습니다.

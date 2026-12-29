# 기여 안내 / Contributing

사용자에게 실제로 도움이 되는 작은 개선을 우선합니다. 신규 스킬은
목적·입력·단계·출력·승인/실행 경계·검수 기준을 적고, 기존 스킬과 역할을
중복하지 않도록 검토하세요. 재현은 가상 자료만 사용합니다.

1. 재현 가능한 최소 예시, 예상 결과, 실제 입력/종료 상태를 작성합니다.
   계정·개인정보·비공개 고객 자료, 서명 키 및 개발자 Console 캡처를
   넣지 마세요.
2. 현재 API/보고서/종료 상태를 유지하거나 변경 이유와 검증을 명시합니다.
   파일 경로나 사용자 콘텐츠는 데이터로 취급하며 임의 평가/실행을 하지
   않습니다.
3. 실제 CLI 또는 생성물에 대한 테스트를 추가합니다. 실패하는 테스트나
   수동 승인 단계를 결과를 좋게 보이도록 약화하지 마세요.
4. 한국 행정/세무/스토어 정책을 다룰 때는 공식 원문과 확인일을 갱신하고,
   개별 판단을 확정하지 않으며 계정·테스트·정산 우회 지침을 추가하지
   않습니다.
5. 저장소 루트에서 실행합니다.

   ```sh
   python -B -m unittest discover -s tests -p "test_*.py" -v
   python -B tests/smoke_pipeline.py
   ```

독립 리뷰 후 실제 Ubuntu/Windows/macOS CI 결과를 확인하여 병합합니다.
로컬 검사나 합성 데이터는 외부 승인·실제 이용자 수·시장 성과를 의미하지
않습니다. 리뷰·병합과 실제 앱 출시/공개·제출은 별개입니다.

English summary: submit focused PRs with synthetic, reproducible examples;
keep the release/transfer and rights gates explicitly manual; verify the real
entrypoint and native CI on all three supported operating systems.

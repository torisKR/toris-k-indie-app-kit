"""Check the public synthetic worksheet arithmetic; not an Earnings CSV parser."""

import csv
from collections import Counter
from decimal import Decimal
from pathlib import Path
import re
import unittest


ROOT = Path(__file__).resolve().parents[1]
SKILL = ROOT / "skills" / "business-model"
DEMO = SKILL / "assets" / "play-earnings-projection-demo.csv"
GUIDE = SKILL / "references" / "play-earnings-projection.md"
HEADERS = ["Transaction Type", "Merchant Currency", "Amount (Merchant Currency)"]
KNOWN = frozenset({
    "Charge", "Google fee", "Tax", "Charge refund", "Google fee refund",
    "Charge rebill", "Tax rebill", "Google fee rebill", "Adjustment",
})
EXPECTED = [
    ("KRW", "Charge", 2, "20000.00"),
    ("KRW", "Charge refund", 2, "-2500.00"),
    ("KRW", "Google fee", 2, "-3000.00"),
    ("KRW", "Google fee refund", 1, "300.00"),
    ("KRW", "Tax", 1, "-100.00"),
    ("KRW", "Charge rebill", 1, "2000.00"),
    ("KRW", "Tax rebill", 1, "0.00"),
    ("KRW", "Adjustment", 2, "10.00"),
    ("KRW", "UNKNOWN_REVIEW", 1, "-25.50"),
    ("USD", "Charge", 2, "18.00"),
    ("USD", "Charge refund", 1, "-2.34"),
]


class PlayEarningsProjectionReference(unittest.TestCase):
    def test_checked_in_synthetic_rows_match_independent_filtered_amounts(self):
        # This test opens only the checked-in synthetic teaching fixture,
        # not an arbitrary report. The literal expected table is independent
        # of the fixture; each group gets a separate test-side filter.
        with DEMO.open(encoding="utf-8", newline="") as stream:
            header, *rows = list(csv.reader(stream))
        self.assertEqual(header, HEADERS)
        self.assertEqual(len(rows), 16)
        self.assertTrue(all(len(row) == 3 for row in rows))
        self.assertEqual(Counter(row[1] for row in rows), {"KRW": 13, "USD": 3})
        self.assertEqual(Counter(tuple(row) for row in rows)[("Charge", "KRW", "10000.00")], 2)
        self.assertEqual(Counter(tuple(row) for row in rows)[("Google fee", "KRW", "-1500.00")], 2)
        self.assertEqual({r[0] for r in rows if r[0] not in KNOWN}, {"Unknown synthetic type"})

        document = GUIDE.read_text(encoding="utf-8")
        doc_lines = set(document.splitlines())
        seen = []
        for currency, kind, count, expected in EXPECTED:
            with self.subTest(currency=currency, type=kind):
                selected = [
                    i for i, row in enumerate(rows)
                    if row[1] == currency and
                    (row[0] == kind if kind != "UNKNOWN_REVIEW" else row[0] not in KNOWN)
                ]
                self.assertEqual(len(selected), count)
                supplied_amounts = [Decimal(rows[i][2]) for i in selected]
                total = sum(supplied_amounts, Decimal("0.00"))
                self.assertEqual(total, Decimal(expected))
                self.assertEqual(str(total), expected)
                self.assertIn(f"| {currency} | {kind} | {count} | {expected} |", doc_lines)
                seen.extend(selected)
        self.assertEqual(sorted(seen), list(range(len(rows))))
        self.assertEqual(len(EXPECTED), 11)
        self.assertEqual(sum(count for _, _, count, _ in EXPECTED), 16)
        # Actual supplied zero is not the same thing as an omitted category.
        self.assertIn(("KRW", "Tax rebill", 1, "0.00"), EXPECTED)
        self.assertFalse(any(r[0] == "Google fee rebill" for r in rows))
        self.assertNotIn("| KRW | Google fee rebill |", document)
        self.assertNotIn("| KRW | Unknown synthetic type |", document)

    def test_teaching_boundaries_and_source_links_not_a_parser(self):
        with DEMO.open(encoding="utf-8", newline="") as f:
            header, *rows = list(csv.reader(f))
        # Canonical decimal text in this fixture, not a contract for
        # every vendor file or locale.
        for row in rows:
            self.assertRegex(row[2], r"^-?[0-9]+\.[0-9]{2}$")
        self.assertIn(["Adjustment", "KRW", "20.50"], rows)
        self.assertIn(["Adjustment", "KRW", "-10.50"], rows)
        self.assertIn(["Tax rebill", "KRW", "0.00"], rows)
        document = GUIDE.read_text(encoding="utf-8")
        for bad in ("1,000", "20,50", "1e3", "NaN"):
            with self.subTest(value=bad):
                self.assertIn(f"`{bad}`", document)
                self.assertIsNone(re.fullmatch(r"-?[0-9]+(?:\.[0-9]+)?", bad))
        self.assertIn("`Description`", document)
        self.assertNotIn("Description", header)
        self.assertEqual(len(set(header)), len(header))
        self.assertNotEqual([*header, "Description"], HEADERS)
        self.assertNotEqual([header[0], header[0], header[-1]], HEADERS)
        self.assertNotEqual([header[0], header[-1]], HEADERS)
        self.assertIn("중복/누락", document)
        self.assertIn("미확인", document)
        self.assertIn("2026-12-30", document)
        self.assertIn("유효숫자 15자리", document)
        self.assertIn("'표시된 정밀도' 옵션은 저장 값을 영구적으로 바꾸므로 사용하지 않습니다", document)
        self.assertIn("원래 금액을 텍스트로 보존", document)
        self.assertIn("https://support.microsoft.com/en-us/excel/change-formula-recalculation-iteration-or-precision-in-excel", document)
        self.assertIn("세금·Google 수수료를 차감하기 전 구매자 통화 금액", document)
        self.assertIn("지급 통화로 변환되지 않은 분석 자료", document)
        self.assertIn("https://support.google.com/googleplay/android-developer/answer/6135870?hl=en", document)
        self.assertIn("https://support.google.com/googleplay/android-developer/answer/2482017?hl=ko", document)
        self.assertIn("`expected_net_krw`를 자동 생성하지 않습니다", document)

        # No documented runtime or new import command: the fixture can
        # be opened manually; only the payout tool has an existing CLI.
        self.assertNotIn("```sh", document)
        self.assertIn("새 자동 수집·CSV 처리 프로그램이나 계정 연결은 제공하지 않습니다", document)
        self.assertIn("한 번만 확인한다면 피벗 테이블이 가장 간단합니다", document)


if __name__ == "__main__":
    unittest.main()

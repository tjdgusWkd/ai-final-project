import unittest
import contextlib
import csv
import io
import tempfile
from pathlib import Path
from unittest.mock import patch

import config
import main


class 정제경계값테스트(unittest.TestCase):
    def test_운동시간_최댓값경계(self):
        설정 = config.설정()
        self.assertEqual(설정["최댓값"], 300)

        행들 = [
            {"날짜": "2026-01-01", "종목": "걷기", "시간": "299"},
            {"날짜": "2026-01-02", "종목": "달리기", "시간": "300"},
            {"날짜": "2026-01-03", "종목": "자전거", "시간": "301"},
        ]

        남김, 버림 = main.정제(행들, 설정)

        self.assertEqual(
            남김,
            [
                ("2026-01-01", "걷기", 299),
                ("2026-01-02", "달리기", 300),
            ],
        )
        self.assertEqual(
            버림,
            {"수치가 비어 있음": 0, "숫자가 아님": 0, "범위 밖": 1},
        )

class ReadCsvTests(unittest.TestCase):
    def test_reads_csv_rows(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text(
                "날짜,종목,시간\n2026-01-01,걷기,30\n",
                encoding="utf-8",
            )

            self.assertEqual(
                main.읽기(path),
                [{"날짜": "2026-01-01", "종목": "걷기", "시간": "30"}],
            )

    def test_returns_empty_list_for_missing_file(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "missing.csv"
            with contextlib.redirect_stdout(io.StringIO()):
                rows = main.읽기(path)

            self.assertEqual(rows, [])

    def test_returns_empty_list_for_invalid_utf8(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "invalid.csv"
            path.write_bytes(b"\xff")

            with contextlib.redirect_stdout(io.StringIO()):
                rows = main.읽기(path)

            self.assertEqual(rows, [])

    def test_returns_empty_list_for_csv_error(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "records.csv"
            path.write_text("날짜,종목,시간\n", encoding="utf-8")

            with patch("main.csv.DictReader", side_effect=csv.Error("invalid CSV")):
                with contextlib.redirect_stdout(io.StringIO()):
                    rows = main.읽기(path)

            self.assertEqual(rows, [])

class WorkoutTimeNormalizationTests(unittest.TestCase):
    def setUp(self):
        self.settings = {
            "날짜열": "날짜",
            "분류열": "종목",
            "수치열": "시간",
            "최댓값": 300,
        }

    def test_converts_minutes_hours_and_numeric_values(self):
        values = ["55분", "1.7시간", "1.25시간", "0.6시간", "1.025시간", "300", "42", "300분"]
        rows = [
            {"날짜": "2026-01-01", "종목": "운동", "시간": value}
            for value in values
        ]

        kept, discarded = main.정제(rows, self.settings)

        self.assertEqual(
            kept,
            [
                ("2026-01-01", "운동", 55),
                ("2026-01-01", "운동", 102),
                ("2026-01-01", "운동", 75),
                ("2026-01-01", "운동", 36),
                ("2026-01-01", "운동", 62),
                ("2026-01-01", "운동", 300),
                ("2026-01-01", "운동", 42),
                ("2026-01-01", "운동", 300),
            ],
        )
        self.assertEqual(
            discarded,
            {"수치가 비어 있음": 0, "숫자가 아님": 0, "범위 밖": 0},
        )

    def test_applies_existing_range_after_conversion(self):
        rows = [
            {"날짜": "2026-01-01", "종목": "운동", "시간": "301분"},
        ]

        kept, discarded = main.정제(rows, self.settings)

        self.assertEqual(kept, [])
        self.assertEqual(
            discarded,
            {"수치가 비어 있음": 0, "숫자가 아님": 0, "범위 밖": 1},
        )

    def test_discards_invalid_and_empty_values(self):
        rows = [
            {"날짜": "2026-01-01", "종목": "운동", "시간": "잘못된 값"},
            {"날짜": "2026-01-02", "종목": "운동", "시간": ""},
        ]

        kept, discarded = main.정제(rows, self.settings)

        self.assertEqual(kept, [])
        self.assertEqual(
            discarded,
            {"수치가 비어 있음": 1, "숫자가 아님": 1, "범위 밖": 0},
        )

    def test_discards_non_finite_values(self):
        rows = [
            {"날짜": "2026-01-03", "종목": "운동", "시간": "NaN"},
            {"날짜": "2026-01-04", "종목": "운동", "시간": "Infinity"},
        ]

        kept, discarded = main.정제(rows, self.settings)

        self.assertEqual(kept, [])
        self.assertEqual(
            discarded,
            {
                "수치가 비어 있음": 0,
                "숫자가 아님": 2,
                "범위 밖": 0,
            },
        )

class SearchTests(unittest.TestCase):
    def setUp(self):
        self.settings = {"단위": "분"}
        self.records = [
            ("2026-01-01", "걷기", 30),
            ("2026-01-02", "걷기", 45),
            ("2026-01-03", "걷기_실내", 200),
            ("2026-01-04", "달리기", 100),
        ]

    def search(self, query):
        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            main.찾기하고_출력하기(self.records, self.settings, query)
        return output.getvalue()

    def test_search_displays_sum_count_and_maximum(self):
        output = self.search("걷기")

        self.assertIn("합계: 75 분", output)
        self.assertIn("건수: 2 건", output)
        self.assertIn("최댓값: 45 분", output)

    def test_search_displays_message_when_no_results(self):
        self.assertEqual(self.search("수영"), "검색 결과가 없습니다\n")

    def test_search_does_not_match_partial_names(self):
        self.assertEqual(self.search("걷"), "검색 결과가 없습니다\n")

    def test_search_strips_leading_and_trailing_whitespace(self):
        output = self.search("  걷기  ")

        self.assertIn("종목: 걷기", output)
        self.assertIn("합계: 75 분", output)
        self.assertIn("건수: 2 건", output)
        self.assertIn("최댓값: 45 분", output)

class TestCsvExport(unittest.TestCase):
    def setUp(self):
        self.settings = {"이름": "운동기록", "분류열": "종목", "단위": "분"}
        self.records = [
            ("2026-01-01", "걷기", 30),
            ("2026-01-02", "걷기", 45),
            ("2026-01-03", "걷기_실내", 200),
            ("2026-01-04", "달리기", 100),
        ]

    def test_saves_aggregate_results_as_utf8_csv(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "분석결과.csv"
            main.분류별_CSV_저장(self.records, self.settings, path)

            with path.open(encoding="utf-8", newline="") as 파일:
                reader = csv.DictReader(파일)
                self.assertEqual(
                    reader.fieldnames, ["종목", "합계", "건수", "최댓값"]
                )
                self.assertEqual(
                    list(reader),
                    [
                        {
                            "종목": "걷기_실내",
                            "합계": "200",
                            "건수": "1",
                            "최댓값": "200",
                        },
                        {
                            "종목": "달리기",
                            "합계": "100",
                            "건수": "1",
                            "최댓값": "100",
                        },
                        {
                            "종목": "걷기",
                            "합계": "75",
                            "건수": "2",
                            "최댓값": "45",
                        },
                    ],
                )

    def test_uses_domain_name_for_default_path(self):
        settings = {"이름": "수면기록", "분류열": "구분"}
        with patch("builtins.open") as mocked_open:
            main.분류별_CSV_저장([], settings)

        self.assertEqual(
            mocked_open.call_args[0][0], "수면기록_분석결과.csv"
        )

    def test_reports_save_failure_and_uses_default_path(self):
        output = io.StringIO()
        with patch(
            "builtins.open", side_effect=OSError("저장할 수 없음")
        ) as mocked_open:
            with contextlib.redirect_stdout(output):
                main.분류별_CSV_저장(self.records, self.settings)

        self.assertEqual(
            mocked_open.call_args[0][0], "운동기록_분석결과.csv"
        )
        self.assertIn("CSV 파일을 저장할 수 없습니다", output.getvalue())
        self.assertIn("운동기록_분석결과.csv", output.getvalue())

if __name__ == "__main__":
    unittest.main()
"""請求日の計算のテスト。"""
from datetime import date

import pytest

from app.billing import is_billed_in_month, next_billing_date


@pytest.mark.parametrize(
    "anchor, cycle, today, expected",
    [
        # 過ぎた日付は次の月に進む（年またぎも）
        (date(2026, 11, 28), "monthly", date(2026, 12, 16), date(2026, 12, 28)),
        (date(2026, 11, 5), "monthly", date(2026, 12, 16), date(2027, 1, 5)),
        # 当日はまだ「次の請求日」
        (date(2026, 11, 16), "monthly", date(2026, 12, 16), date(2026, 12, 16)),
        # まだ来ていない日付はそのまま
        (date(2027, 3, 1), "yearly", date(2026, 12, 16), date(2027, 3, 1)),
        # 月末契約は短い月だけ月末に寄せ、翌月は31日に戻る
        (date(2026, 1, 31), "monthly", date(2026, 2, 10), date(2026, 2, 28)),
        (date(2026, 1, 31), "monthly", date(2026, 3, 1), date(2026, 3, 31)),
        # 何年も開かなくても正しい
        (date(2020, 5, 10), "yearly", date(2026, 5, 11), date(2027, 5, 10)),
        (date(2020, 5, 10), "yearly", date(2026, 5, 10), date(2026, 5, 10)),
        # うるう日
        (date(2024, 2, 29), "yearly", date(2026, 1, 1), date(2026, 2, 28)),
        (date(2024, 2, 29), "yearly", date(2028, 1, 1), date(2028, 2, 29)),
        (None, "monthly", date(2026, 12, 16), None),
    ],
)
def test_next_billing_date(anchor, cycle, today, expected):
    assert next_billing_date(anchor, cycle, today) == expected


def test_is_billed_in_month():
    assert is_billed_in_month(date(2026, 1, 5), "monthly", 2026, 12)
    assert is_billed_in_month(date(2025, 12, 5), "yearly", 2026, 12)
    assert not is_billed_in_month(date(2026, 3, 1), "yearly", 2026, 12)
    assert not is_billed_in_month(None, "yearly", 2026, 12)

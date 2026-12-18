"""請求日と金額の計算。DB や Flask に依存しない純粋な関数だけを置く。

登録された日付は「基準日」として書き換えず、次の請求日は毎回ここで計算する。
"""
import calendar
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal

JST = timezone(timedelta(hours=9))


def today_jst():
    """日本時間の今日。コンテナの時計は UTC なので、そのままだと朝9時まで前日になる。"""
    return datetime.now(JST).date()


def _add_months(anchor, months):
    """基準日の months か月後。その月にない日（31日など）は月末に寄せる。"""
    index = anchor.year * 12 + (anchor.month - 1) + months
    year, month = divmod(index, 12)
    month += 1
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(anchor.day, last_day))


def next_billing_date(anchor, cycle, today):
    """今日以降でいちばん近い請求日。基準日が未登録なら None。"""
    if anchor is None:
        return None
    if anchor >= today:
        return anchor
    step = 12 if cycle == "yearly" else 1
    elapsed = (today.year - anchor.year) * 12 + (today.month - anchor.month)
    months = elapsed // step * step
    candidate = _add_months(anchor, months)
    if candidate < today:
        candidate = _add_months(anchor, months + step)
    return candidate


def is_billed_in_month(anchor, cycle, year, month):
    """その月に請求があるか。

    月額は毎月請求される。年額は基準日と同じ月だけで、基準日が未登録なら分からないので数えない。
    """
    if cycle == "monthly":
        return True
    return anchor is not None and anchor.month == month


def monthly_price(price, cycle):
    """月あたりの金額（丸めない）。"""
    return price / Decimal(12) if cycle == "yearly" else price


def yearly_price(price, cycle):
    """1年あたりの金額。"""
    return price if cycle == "yearly" else price * 12

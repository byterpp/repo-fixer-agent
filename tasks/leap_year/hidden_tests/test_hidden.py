from calendar_utils import days_in_month, is_leap

def test_leap_rules():
    assert is_leap(2024) and is_leap(2000)
    assert not is_leap(2100) and not is_leap(1900) and not is_leap(2023)

def test_february():
    assert days_in_month(2100, 2) == 28
    assert days_in_month(2000, 2) == 29
    assert days_in_month(2026, 4) == 30

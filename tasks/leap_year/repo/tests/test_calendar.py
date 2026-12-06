from calendar_utils import days_in_month

def test_regular():
    assert days_in_month(2025, 1) == 31
    assert days_in_month(2024, 2) == 29

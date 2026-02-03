"""Tests for switchedon.switchedon.doctype.connectteam_timesheet_log"""

from switchedon.switchedon.doctype.connectteam_timesheet_log.connectteam_timesheet_log import (
    ConnectTeamTimesheetLog,
)


def _make_log(**kwargs):
    log = ConnectTeamTimesheetLog.__new__(ConnectTeamTimesheetLog)
    log.name = kwargs.get("name", "CT-LOG-00001")
    log.doctype = "ConnectTeam Timesheet Log"
    log.docstatus = 0
    log.total_hours = kwargs.get("total_hours", 0)
    log.break_duration_minutes = kwargs.get("break_duration_minutes", 0)
    log.net_hours = kwargs.get("net_hours", 0)
    return log


class TestCalculateNetHours:
    def test_normal_deduction(self):
        log = _make_log(total_hours=8, break_duration_minutes=30)
        log.calculate_net_hours()
        assert log.net_hours == 7.5

    def test_no_break(self):
        log = _make_log(total_hours=8, break_duration_minutes=0)
        log.calculate_net_hours()
        assert log.net_hours == 8

    def test_break_exceeds_total_clamps_to_zero(self):
        log = _make_log(total_hours=1, break_duration_minutes=120)
        log.calculate_net_hours()
        assert log.net_hours == 0

    def test_none_total_hours_no_change(self):
        log = _make_log(total_hours=None, break_duration_minutes=30)
        original = log.net_hours
        log.calculate_net_hours()
        # total_hours is falsy so the method skips
        assert log.net_hours == original


class TestValidate:
    def test_calls_calculate_net_hours(self):
        log = _make_log(total_hours=8, break_duration_minutes=60)
        log.validate()
        assert log.net_hours == 7.0

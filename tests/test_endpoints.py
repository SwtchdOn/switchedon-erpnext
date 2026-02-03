"""Tests for switchedon.switchedon.api.endpoints"""

from switchedon.switchedon.api.endpoints import (
    JOBS,
    TIME_CLOCK_ACTIVITIES,
    USERS,
)


class TestEndpointConstants:
    def test_constants_are_nonempty_strings(self):
        for const in (TIME_CLOCK_ACTIVITIES, JOBS, USERS):
            assert isinstance(const, str)
            assert len(const) > 0

    def test_time_clock_activities_has_placeholder(self):
        assert "{time_clock_id}" in TIME_CLOCK_ACTIVITIES

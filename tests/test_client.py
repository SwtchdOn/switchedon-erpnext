"""Tests for switchedon.switchedon.api.client"""

from unittest.mock import MagicMock, patch, PropertyMock

import frappe
import pytest
import requests

from tests.conftest import FakeDocument


# We need to patch settings before importing ConnectTeamClient
# because __init__ reads from frappe.get_single.


def _make_client(api_key="test-key", base_url="https://api.connecteam.com", time_clock_id="tc-1"):
    """Helper to construct a ConnectTeamClient with mocked settings."""
    settings = FakeDocument()
    settings.api_key = api_key
    settings._api_key = api_key
    settings.api_base_url = base_url
    settings.time_clock_id = time_clock_id
    frappe.get_single.return_value = settings

    from switchedon.switchedon.api.client import ConnectTeamClient
    return ConnectTeamClient()


class TestConnectTeamClientInit:
    def test_reads_settings(self):
        client = _make_client(api_key="my-key", base_url="https://custom.api.com", time_clock_id="tc-99")
        assert client.api_key == "my-key"
        assert client.base_url == "https://custom.api.com"
        assert client.time_clock_id == "tc-99"

    def test_throws_on_missing_api_key(self):
        settings = FakeDocument()
        settings.api_key = None
        settings._api_key = None
        settings.api_base_url = "https://api.connecteam.com"
        settings.time_clock_id = "tc-1"
        frappe.get_single.return_value = settings

        from switchedon.switchedon.api.client import ConnectTeamClient
        with pytest.raises(Exception, match="API key"):
            ConnectTeamClient()


class TestHeaders:
    def test_x_api_key_present(self):
        client = _make_client(api_key="secret-123")
        headers = client._headers()
        assert headers["X-API-KEY"] == "secret-123"
        assert "Content-Type" in headers


class TestRequest:
    @patch("switchedon.switchedon.api.client.requests.request")
    def test_200_success(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [1, 2, 3]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client._request("GET", "/test")
        assert result == {"data": [1, 2, 3]}

    @patch("switchedon.switchedon.api.client.time.sleep")
    @patch("switchedon.switchedon.api.client.requests.request")
    def test_429_retry_with_backoff(self, mock_req, mock_sleep):
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.headers = {}

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = {"ok": True}
        resp_200.raise_for_status = MagicMock()

        mock_req.side_effect = [resp_429, resp_200]

        client = _make_client()
        result = client._request("GET", "/test")
        assert result == {"ok": True}
        mock_sleep.assert_called_once()

    @patch("switchedon.switchedon.api.client.time.sleep")
    @patch("switchedon.switchedon.api.client.requests.request")
    def test_429_respects_retry_after_header(self, mock_req, mock_sleep):
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.headers = {"Retry-After": "10"}

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = {"ok": True}
        resp_200.raise_for_status = MagicMock()

        mock_req.side_effect = [resp_429, resp_200]

        client = _make_client()
        client._request("GET", "/test")
        # Should use max(backoff, retry_after) = max(2, 10) = 10
        mock_sleep.assert_called_once_with(10)

    @patch("switchedon.switchedon.api.client.time.sleep")
    @patch("switchedon.switchedon.api.client.requests.request")
    def test_500_retries(self, mock_req, mock_sleep):
        resp_500 = MagicMock()
        resp_500.status_code = 500
        resp_500.text = "Internal Server Error"
        resp_500.raise_for_status.side_effect = requests.exceptions.HTTPError(response=resp_500)

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = {"ok": True}
        resp_200.raise_for_status = MagicMock()

        mock_req.side_effect = [resp_500, resp_200]

        client = _make_client()
        result = client._request("GET", "/test")
        assert result == {"ok": True}

    @patch("switchedon.switchedon.api.client.requests.request")
    def test_4xx_no_retry(self, mock_req):
        resp_400 = MagicMock()
        resp_400.status_code = 400
        resp_400.text = "Bad Request"
        resp_400.raise_for_status.side_effect = requests.exceptions.HTTPError(response=resp_400)

        mock_req.return_value = resp_400

        client = _make_client()
        with pytest.raises(requests.exceptions.HTTPError):
            client._request("GET", "/test")
        # Should only call once (no retry for 4xx)
        assert mock_req.call_count == 1

    @patch("switchedon.switchedon.api.client.time.sleep")
    @patch("switchedon.switchedon.api.client.requests.request")
    def test_max_retries_exceeded_on_429(self, mock_req, mock_sleep):
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.headers = {}

        mock_req.return_value = resp_429

        client = _make_client()
        with pytest.raises(Exception, match="rate limit"):
            client._request("GET", "/test")

    @patch("switchedon.switchedon.api.client.time.sleep")
    @patch("switchedon.switchedon.api.client.requests.request")
    def test_connection_error_retries(self, mock_req, mock_sleep):
        mock_req.side_effect = [
            requests.exceptions.ConnectionError("Connection refused"),
            MagicMock(status_code=200, json=MagicMock(return_value={"ok": True}), raise_for_status=MagicMock()),
        ]

        client = _make_client()
        result = client._request("GET", "/test")
        assert result == {"ok": True}


class TestPaginate:
    @patch("switchedon.switchedon.api.client.requests.request")
    def test_single_page(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [1, 2, 3]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client._paginate("GET", "/test")
        assert result == [1, 2, 3]

    @patch("switchedon.switchedon.api.client.requests.request")
    def test_multi_page(self, mock_req):
        page1 = MagicMock()
        page1.status_code = 200
        page1.json.return_value = {"data": list(range(100))}
        page1.raise_for_status = MagicMock()

        page2 = MagicMock()
        page2.status_code = 200
        page2.json.return_value = {"data": [100, 101]}
        page2.raise_for_status = MagicMock()

        mock_req.side_effect = [page1, page2]

        client = _make_client()
        result = client._paginate("GET", "/test")
        assert len(result) == 102

    @patch("switchedon.switchedon.api.client.requests.request")
    def test_empty_response(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": []}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client._paginate("GET", "/test")
        assert result == []

    @patch("switchedon.switchedon.api.client.requests.request")
    def test_nested_data_key(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"items": [{"id": 1}]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client._paginate("GET", "/test", data_key="items")
        assert result == [{"id": 1}]


class TestApiMethods:
    @patch("switchedon.switchedon.api.client.requests.request")
    def test_test_connection(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [{"id": "u1"}]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client.test_connection()
        assert result is not None

    @patch("switchedon.switchedon.api.client.requests.request")
    def test_get_time_activities_with_dates(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [{"id": "a1"}]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client(time_clock_id="tc-42")
        result = client.get_time_activities(from_date="2024-01-01", to_date="2024-01-31")
        assert result == [{"id": "a1"}]
        # Verify path includes time_clock_id in the URL
        assert "tc-42" in str(mock_req.call_args)

    def test_get_time_activities_without_time_clock_id(self):
        client = _make_client(time_clock_id="")
        # Should call frappe.throw because time_clock_id is empty
        # But our client already constructed, we need to clear it
        client.time_clock_id = ""
        with pytest.raises(Exception, match="Time Clock ID"):
            client.get_time_activities()

    @patch("switchedon.switchedon.api.client.requests.request")
    def test_get_jobs(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [{"id": "j1", "name": "Dev"}]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client.get_jobs()
        assert len(result) == 1

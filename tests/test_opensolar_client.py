"""Tests for switchedon.switchedon.opensolar.api.client"""

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import frappe
import pytest
import requests

from tests.conftest import FakeDocument


def _make_settings(**overrides):
    """Build a FakeDocument mimicking OpenSolar Settings."""
    settings = FakeDocument()
    settings.api_base_url = overrides.get("api_base_url", "https://api.opensolar.com")
    settings.username = overrides.get("username", "testuser")
    settings.password = overrides.get("password", "testpass")
    settings._password = overrides.get("password", "testpass")
    settings.two_fa_token = overrides.get("two_fa_token", "")
    settings._two_fa_token = overrides.get("two_fa_token", "")
    settings.org_id = overrides.get("org_id", "org-1")
    settings.cached_bearer_token = overrides.get("cached_bearer_token", "")
    settings._cached_bearer_token = overrides.get("cached_bearer_token", "")
    settings.token_expires_at = overrides.get("token_expires_at", None)
    settings.connection_status = "Not Connected"
    return settings


def _make_client(**overrides):
    """Construct an OpenSolarClient with mocked settings and a pre-set token."""
    settings = _make_settings(**overrides)
    # Pre-load a valid cached token to avoid auth calls in most tests
    if not overrides.get("cached_bearer_token"):
        settings.cached_bearer_token = "cached-token-123"
        settings._cached_bearer_token = "cached-token-123"
        settings.token_expires_at = datetime.now() + timedelta(days=6)
    frappe.get_single.return_value = settings

    from switchedon.switchedon.opensolar.api.client import OpenSolarClient
    return OpenSolarClient()


class TestOpenSolarClientInit:
    def test_reads_settings(self):
        client = _make_client(username="myuser", org_id="org-99")
        assert client.username == "myuser"
        assert client.org_id == "org-99"
        assert client.base_url == "https://api.opensolar.com"

    def test_throws_on_missing_username(self):
        settings = _make_settings(username="", password="pass")
        settings._password = "pass"
        frappe.get_single.return_value = settings

        from switchedon.switchedon.opensolar.api.client import OpenSolarClient
        with pytest.raises(Exception, match="credentials"):
            OpenSolarClient()

    def test_throws_on_missing_password(self):
        settings = _make_settings(username="user", password="")
        settings._password = ""
        frappe.get_single.return_value = settings

        from switchedon.switchedon.opensolar.api.client import OpenSolarClient
        with pytest.raises(Exception, match="credentials"):
            OpenSolarClient()

    def test_throws_on_missing_org_id(self):
        settings = _make_settings(org_id="")
        frappe.get_single.return_value = settings

        from switchedon.switchedon.opensolar.api.client import OpenSolarClient
        with pytest.raises(Exception, match="Organization ID"):
            OpenSolarClient()


class TestAuthentication:
    @patch("switchedon.switchedon.opensolar.api.client.requests.post")
    def test_authenticate_stores_token(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"token": "new-bearer-token"}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        client = _make_client(cached_bearer_token="")
        client._token = None
        client._token_expires_at = None
        client._authenticate()

        assert client._token == "new-bearer-token"
        assert client._token_expires_at is not None

    @patch("switchedon.switchedon.opensolar.api.client.requests.post")
    def test_authenticate_sends_2fa_when_present(self, mock_post):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"token": "2fa-token"}
        mock_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_resp

        client = _make_client(two_fa_token="123456")
        client._token = None
        client._token_expires_at = None
        client._authenticate()

        call_kwargs = mock_post.call_args
        assert "token" in call_kwargs.kwargs.get("json", call_kwargs[1].get("json", {}))

    def test_ensure_token_skips_when_valid(self):
        client = _make_client()
        # Token is already set with future expiry
        with patch.object(client, "_authenticate") as mock_auth:
            client._ensure_token()
            mock_auth.assert_not_called()

    def test_ensure_token_refreshes_when_expired(self):
        client = _make_client()
        client._token_expires_at = datetime.now() - timedelta(hours=1)
        with patch.object(client, "_authenticate") as mock_auth:
            client._ensure_token()
            mock_auth.assert_called_once()


class TestHeaders:
    def test_bearer_token_present(self):
        client = _make_client()
        headers = client._headers()
        assert headers["Authorization"] == "Bearer cached-token-123"
        assert "Content-Type" in headers


class TestRequest:
    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_200_success(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"data": [1, 2, 3]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client._request("GET", "/test")
        assert result == {"data": [1, 2, 3]}

    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_401_triggers_reauth(self, mock_req):
        resp_401 = MagicMock()
        resp_401.status_code = 401
        resp_401.raise_for_status.side_effect = requests.exceptions.HTTPError(response=resp_401)

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = {"ok": True}
        resp_200.raise_for_status = MagicMock()

        mock_req.side_effect = [resp_401, resp_200]

        client = _make_client()
        with patch.object(client, "_authenticate"):
            result = client._request("GET", "/test")
        assert result == {"ok": True}

    @patch("switchedon.switchedon.opensolar.api.client.time.sleep")
    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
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

    @patch("switchedon.switchedon.opensolar.api.client.time.sleep")
    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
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

    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_4xx_no_retry(self, mock_req):
        resp_400 = MagicMock()
        resp_400.status_code = 400
        resp_400.text = "Bad Request"
        resp_400.raise_for_status.side_effect = requests.exceptions.HTTPError(response=resp_400)

        mock_req.return_value = resp_400

        client = _make_client()
        with pytest.raises(requests.exceptions.HTTPError):
            client._request("GET", "/test")
        assert mock_req.call_count == 1

    @patch("switchedon.switchedon.opensolar.api.client.time.sleep")
    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_max_retries_exceeded_on_429(self, mock_req, mock_sleep):
        resp_429 = MagicMock()
        resp_429.status_code = 429
        resp_429.headers = {}

        mock_req.return_value = resp_429

        client = _make_client()
        with pytest.raises(Exception, match="rate limit"):
            client._request("GET", "/test")

    @patch("switchedon.switchedon.opensolar.api.client.time.sleep")
    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_connection_error_retries(self, mock_req, mock_sleep):
        mock_req.side_effect = [
            requests.exceptions.ConnectionError("Connection refused"),
            MagicMock(status_code=200, json=MagicMock(return_value={"ok": True}), raise_for_status=MagicMock()),
        ]

        client = _make_client()
        result = client._request("GET", "/test")
        assert result == {"ok": True}


class TestPaginate:
    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_single_page(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"results": [1, 2, 3]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client._paginate("GET", "/test")
        assert result == [1, 2, 3]

    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_multi_page(self, mock_req):
        page1 = MagicMock()
        page1.status_code = 200
        page1.json.return_value = {"results": list(range(100))}
        page1.raise_for_status = MagicMock()

        page2 = MagicMock()
        page2.status_code = 200
        page2.json.return_value = {"results": [100, 101]}
        page2.raise_for_status = MagicMock()

        mock_req.side_effect = [page1, page2]

        client = _make_client()
        result = client._paginate("GET", "/test")
        assert len(result) == 102

    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_empty_response(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"results": []}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client._paginate("GET", "/test")
        assert result == []


class TestApiMethods:
    @patch("switchedon.switchedon.opensolar.api.client.requests.post")
    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_test_connection(self, mock_req, mock_post):
        # Auth response
        mock_auth_resp = MagicMock()
        mock_auth_resp.status_code = 200
        mock_auth_resp.json.return_value = {"token": "new-token"}
        mock_auth_resp.raise_for_status = MagicMock()
        mock_post.return_value = mock_auth_resp

        # API response
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"results": [{"id": 1}]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client.test_connection()
        assert result is not None

    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_get_projects(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"results": [{"id": 1, "title": "Test"}]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client(org_id="org-42")
        result = client.get_projects()
        assert len(result) == 1
        assert "org-42" in str(mock_req.call_args)

    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_get_contacts(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"results": [{"id": 1, "first_name": "Jane"}]}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client(org_id="org-42")
        result = client.get_contacts()
        assert len(result) == 1

    @patch("switchedon.switchedon.opensolar.api.client.requests.request")
    def test_get_project_detail(self, mock_req):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"id": 5, "title": "Big Project"}
        mock_resp.raise_for_status = MagicMock()
        mock_req.return_value = mock_resp

        client = _make_client()
        result = client.get_project("5")
        assert result["title"] == "Big Project"

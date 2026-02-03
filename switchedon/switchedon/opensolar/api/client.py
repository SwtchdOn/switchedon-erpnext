import time
from datetime import datetime, timedelta

import frappe
import requests
from frappe import _

from switchedon.switchedon.opensolar.api import endpoints


class OpenSolarClient:
    """REST API wrapper for the OpenSolar API."""

    MAX_PAGE_SIZE = 100
    MAX_RETRIES = 3
    BACKOFF_BASE = 2  # seconds

    def __init__(self):
        settings = frappe.get_single("OpenSolar Settings")
        self.base_url = (settings.api_base_url or "https://api.opensolar.com").rstrip("/")
        self.org_id = settings.org_id
        self.username = settings.username
        self.password = settings.get_password("password")
        self.two_fa_token = settings.get_password("two_fa_token") if settings.two_fa_token else None

        if not self.username or not self.password:
            frappe.throw(_("OpenSolar credentials are not configured."))
        if not self.org_id:
            frappe.throw(_("OpenSolar Organization ID is not configured."))

        # Load cached token
        self._token = settings.get_password("cached_bearer_token") if settings.cached_bearer_token else None
        self._token_expires_at = settings.token_expires_at

    def _ensure_token(self):
        """Ensure we have a valid bearer token, refreshing if needed."""
        if self._token and self._token_expires_at:
            try:
                expires = frappe.utils.get_datetime(self._token_expires_at)
                if expires > frappe.utils.now_datetime():
                    return
            except Exception:
                pass
        self._authenticate()

    def _authenticate(self):
        """Authenticate with the OpenSolar API and cache the token."""
        url = f"{self.base_url}{endpoints.AUTH_TOKEN}"
        payload = {
            "username": self.username,
            "password": self.password,
        }
        if self.two_fa_token:
            payload["token"] = self.two_fa_token

        response = requests.post(url, json=payload, timeout=30)
        response.raise_for_status()
        data = response.json()

        self._token = data.get("token")
        if not self._token:
            frappe.throw(_("OpenSolar authentication failed: no token returned."))

        # Token valid for 7 days
        expires_at = frappe.utils.now_datetime() + timedelta(days=7)
        self._token_expires_at = expires_at

        # Cache on settings doc
        settings = frappe.get_single("OpenSolar Settings")
        settings.cached_bearer_token = self._token
        settings.token_expires_at = expires_at
        settings.connection_status = "Connected"
        settings.save(ignore_permissions=True)
        frappe.db.commit()

    def _headers(self):
        self._ensure_token()
        return {
            "Authorization": f"Bearer {self._token}",
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _request(self, method, path, params=None, json_data=None):
        """Make an HTTP request with retry, backoff on 429/5xx, and auto re-auth on 401."""
        url = f"{self.base_url}{path}"

        for attempt in range(self.MAX_RETRIES):
            try:
                response = requests.request(
                    method,
                    url,
                    headers=self._headers(),
                    params=params,
                    json=json_data,
                    timeout=30,
                )

                if response.status_code == 401 and attempt == 0:
                    self._authenticate()
                    continue

                if response.status_code == 429:
                    wait_time = self.BACKOFF_BASE ** (attempt + 1)
                    retry_after = response.headers.get("Retry-After")
                    if retry_after:
                        wait_time = max(wait_time, int(retry_after))
                    time.sleep(wait_time)
                    continue

                response.raise_for_status()
                return response.json()

            except requests.exceptions.HTTPError as e:
                if attempt == self.MAX_RETRIES - 1:
                    frappe.log_error(
                        title="OpenSolar API Error",
                        message=f"URL: {url}\nStatus: {response.status_code}\nResponse: {response.text}",
                    )
                    raise
                if response.status_code >= 500:
                    time.sleep(self.BACKOFF_BASE ** (attempt + 1))
                    continue
                raise
            except requests.exceptions.RequestException:
                if attempt == self.MAX_RETRIES - 1:
                    raise
                time.sleep(self.BACKOFF_BASE ** (attempt + 1))

        frappe.throw(_("OpenSolar API rate limit exceeded after {0} retries.").format(self.MAX_RETRIES))

    def _paginate(self, method, path, params=None):
        """Auto-paginate through results using page-based pagination."""
        params = params or {}
        params["limit"] = self.MAX_PAGE_SIZE
        page = 1
        all_results = []

        while True:
            params["page"] = page
            response = self._request(method, path, params=params)

            data = response
            if isinstance(response, dict):
                data = response.get("results", response.get("data", []))

            if not data:
                break

            if isinstance(data, list):
                all_results.extend(data)
                if len(data) < self.MAX_PAGE_SIZE:
                    break
            else:
                all_results.append(data)
                break

            page += 1

        return all_results

    def test_connection(self):
        """Test the API connection by authenticating and fetching one project."""
        self._authenticate()
        path = endpoints.PROJECTS.format(org_id=self.org_id)
        result = self._request("GET", path, params={"limit": 1})
        return result

    def get_projects(self):
        """Fetch all projects from OpenSolar."""
        path = endpoints.PROJECTS.format(org_id=self.org_id)
        return self._paginate("GET", path)

    def get_project(self, project_id):
        """Fetch a single project by ID."""
        path = endpoints.PROJECT_DETAIL.format(org_id=self.org_id, project_id=project_id)
        return self._request("GET", path)

    def get_contacts(self):
        """Fetch all contacts from OpenSolar."""
        path = endpoints.CONTACTS.format(org_id=self.org_id)
        return self._paginate("GET", path)

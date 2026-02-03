import time

import frappe
import requests
from frappe import _

from switchedon.switchedon.api import endpoints


class ConnectTeamClient:
    """REST API wrapper for the ConnectTeam API."""

    MAX_PAGE_SIZE = 100
    MAX_RETRIES = 3
    BACKOFF_BASE = 2  # seconds

    def __init__(self):
        settings = frappe.get_single("ConnectTeam Settings")
        self.api_key = settings.get_password("api_key")
        self.base_url = (settings.api_base_url or "https://api.connecteam.com").rstrip("/")
        self.time_clock_id = settings.time_clock_id

        if not self.api_key:
            frappe.throw(_("ConnectTeam API key is not configured."))

    def _headers(self):
        return {
            "X-API-KEY": self.api_key,
            "Content-Type": "application/json",
            "Accept": "application/json",
        }

    def _request(self, method, path, params=None, json_data=None):
        """Make an HTTP request with retry and backoff on 429."""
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
                        title="ConnectTeam API Error",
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

        frappe.throw(_("ConnectTeam API rate limit exceeded after {0} retries.").format(self.MAX_RETRIES))

    def _paginate(self, method, path, params=None, data_key="data"):
        """Auto-paginate through results using limit/offset."""
        params = params or {}
        params["limit"] = self.MAX_PAGE_SIZE
        params["offset"] = 0
        all_results = []

        while True:
            response = self._request(method, path, params=params)

            data = response
            if isinstance(response, dict):
                data = response.get(data_key, response.get("results", []))

            if not data:
                break

            if isinstance(data, list):
                all_results.extend(data)
                if len(data) < self.MAX_PAGE_SIZE:
                    break
            else:
                all_results.append(data)
                break

            params["offset"] += self.MAX_PAGE_SIZE

        return all_results

    def test_connection(self):
        """Test the API connection by fetching users."""
        result = self._request("GET", endpoints.USERS, params={"limit": 1})
        return result

    def get_time_activities(self, from_date=None, to_date=None):
        """Fetch time clock activities with optional date filtering.

        Args:
            from_date: Start date (YYYY-MM-DD string or date object)
            to_date: End date (YYYY-MM-DD string or date object)

        Returns:
            List of activity dicts from the CT API
        """
        if not self.time_clock_id:
            frappe.throw(_("Time Clock ID is not configured in ConnectTeam Settings."))

        path = endpoints.TIME_CLOCK_ACTIVITIES.format(time_clock_id=self.time_clock_id)
        params = {}

        if from_date:
            params["from"] = str(from_date)
        if to_date:
            params["to"] = str(to_date)

        return self._paginate("GET", path, params=params)

    def get_jobs(self):
        """Fetch all jobs from ConnectTeam."""
        return self._paginate("GET", endpoints.JOBS)

    def get_users(self):
        """Fetch all users from ConnectTeam."""
        return self._paginate("GET", endpoints.USERS)

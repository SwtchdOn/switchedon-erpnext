# ConnectTeam ERP

ConnectTeam timesheet sync and client invoicing for ERPNext.

A [Frappe](https://frappeframework.com)/[ERPNext](https://erpnext.com) custom app that integrates [ConnectTeam](https://connectteam.com) (a mobile workforce management platform) with ERPNext. It automates the pipeline of pulling time-tracking data from ConnectTeam, staging it into intermediate logs, mapping users/jobs to ERPNext entities, generating Timesheets, and creating draft Sales Invoices.

## Features

- **API sync** -- Pull time clock activities from the ConnectTeam REST API with automatic pagination, rate-limit handling, and exponential backoff
- **CSV/Excel import** -- Upload ConnectTeam CSV or XLSX exports with auto-detected column headers
- **Deduplication** -- Activity IDs prevent duplicate records across repeated syncs and imports
- **User-to-Employee mapping** -- ConnectTeam User IDs map to ERPNext Employees via a custom field
- **Job-to-Project mapping** -- ConnectTeam Jobs map to ERPNext Projects/Tasks/Customers via a configurable mapping table
- **Timesheet generation** -- Groups logs by employee per day, resolves billing rates (per-employee with date-effective ranges), and creates ERPNext Timesheets with optional auto-submit
- **Invoice creation** -- Creates draft Sales Invoices from unbilled submitted Timesheets, grouped by customer
- **Scheduled auto-sync** -- Hourly, every 6 hours, or daily via Frappe scheduler
- **Sync logging** -- Every sync run is tracked with status, statistics (fetched/created/duplicates/errors), and error details

## Prerequisites

- ERPNext (v14 or v15)
- Python >= 3.10
- A ConnectTeam account with API access

## Installation

```bash
# Get the app
bench get-app https://github.com/switched-on/connectteam-erp.git

# Install on your site
bench --site your-site.local install-app connectteam_erp

# Run migrations
bench --site your-site.local migrate
```

Installation automatically creates the required custom fields on Employee and Project doctypes. Uninstalling the app removes them.

## Configuration

After installation, go to **ConnectTeam Settings** (single DocType, accessible to System Manager and HR Manager roles).

### API Configuration

| Field | Description |
|-------|-------------|
| **API Key** | Your ConnectTeam API key (stored encrypted as a Password field) |
| **API Base URL** | Defaults to `https://api.connecteam.com` |
| **Time Clock ID** | The ConnectTeam Time Clock instance ID to pull activities from |

Use the "Test Connection" button to verify your API key and Time Clock ID.

### Sync Configuration

| Field | Description |
|-------|-------------|
| **Enable Auto Sync** | Toggle scheduled syncs on/off |
| **Sync Frequency** | `Hourly`, `Every 6 Hours`, or `Daily` |
| **Sync Start Date** | Only fetch records from this date onwards (defaults to 30 days ago) |
| **Default Activity Type** | ERPNext Activity Type applied to Timesheet time logs |
| **Auto Submit Timesheets** | Automatically submit Timesheets after creation |

### Default Mappings

| Field | Description |
|-------|-------------|
| **Default Company** | Company applied to Timesheets and Invoices (required) |
| **Default Customer** | Fallback customer when no project or job mapping specifies one |
| **Default Currency** | Currency for billing rates and invoices |
| **Default Service Item** | Item used as the line item on generated Sales Invoices |

### Employee Billing Rates

A child table for centralized billing rate management. Each row specifies:

- **Employee** -- Link to ERPNext Employee
- **Billing Rate** -- Per-hour rate
- **Currency** -- Rate currency
- **Effective From / To** -- Date range the rate applies to

Billing rate resolution order:
1. `Employee.connectteam_billing_rate` custom field (per-employee override)
2. Employee Billing Rate table in ConnectTeam Settings (date-range aware)
3. Falls back to 0.00

### Job Mappings

A child table that maps ConnectTeam Jobs to ERPNext entities:

| Column | Description |
|--------|-------------|
| **ConnectTeam Job ID** | The job ID from ConnectTeam |
| **ConnectTeam Job Name** | Descriptive name |
| **Project** | ERPNext Project |
| **Task** | ERPNext Task (optional) |
| **Customer** | ERPNext Customer for invoicing |
| **Is Billable** | Whether time on this job is billable |

### CSV Import

Upload a ConnectTeam CSV or XLSX export directly from Settings. Select a date format if your export uses a non-standard format. The parser auto-detects common ConnectTeam column header variations (e.g., "Clock In", "Start Time", "Shift Start").

### Employee Setup

On each **Employee** record, a "ConnectTeam" section is added with:

- **ConnectTeam User ID** -- Links this employee to a ConnectTeam user (must be unique)
- **ConnectTeam Billing Rate** -- Per-hour override rate
- **Billing Currency** -- Currency for the override rate

## Usage

### Workflow Overview

```
ConnectTeam (API/CSV)
        |
        v
  Sync Engine (fetch + dedup)
        |
        v
  ConnectTeam Timesheet Logs (staging)
        |
        v
  Timesheet Mapper (group by employee+date)
        |
        v
  ERPNext Timesheets (draft or submitted)
        |
        v
  Invoice Helper (group by customer)
        |
        v
  Sales Invoices (draft)
```

### 1. Sync Data

**Automatic:** Enable auto-sync in ConnectTeam Settings and select a frequency. The scheduler handles the rest.

**Manual API sync:** Trigger from ConnectTeam Settings or via API:

```python
from connectteam_erp.connectteam_erp.sync.engine import SyncEngine
SyncEngine.sync_from_api(from_date="2025-01-01", to_date="2025-01-31")
```

**CSV/Excel import:** Upload a file in ConnectTeam Settings and trigger import, or via API:

```python
SyncEngine.sync_from_csv("/private/files/connectteam_export.csv")
```

### 2. Review Staging Logs

Open **ConnectTeam Timesheet Log** list to review synced records. Each log shows:

- ConnectTeam activity details (user, times, hours, job)
- Auto-mapped Employee and Project (if mappings exist)
- Sync status: `Pending`, `Mapped`, `Error`, or `Skipped`

Fix any unmapped employees by setting the `ConnectTeam User ID` on the Employee record, then re-sync or manually set the Employee on the log.

### 3. Generate Timesheets

Map pending logs into ERPNext Timesheets:

```python
from connectteam_erp.connectteam_erp.mapper.timesheet_mapper import TimesheetMapper
TimesheetMapper.map_pending_logs()
```

This groups all pending logs (that have an employee mapped) by employee and date, creating one Timesheet per group with each shift as a time log row.

### 4. Create Sales Invoices

Generate draft Sales Invoices from submitted, unbilled Timesheets:

```python
from connectteam_erp.connectteam_erp.mapper.invoice_helper import create_invoices_from_timesheets
create_invoices_from_timesheets(customer="Customer Name")
```

Invoices are grouped by customer. Each invoice references the source Timesheets and uses the Default Service Item from settings.

### Sync Log

Every sync operation creates a **ConnectTeam Sync Log** record tracking:

- Sync type (API / CSV / Manual)
- Status (Running / Success / Partial / Failed)
- Statistics: total fetched, created, duplicates, errors
- Date range and error details

## Scheduled Tasks

| Schedule | Task | Description |
|----------|------|-------------|
| Hourly | `sync_hourly` | Runs API sync if frequency is set to "Hourly" |
| Every 6 hours | `sync_six_hourly` | Runs API sync if frequency is set to "Every 6 Hours" |
| Daily | `sync_daily` | Runs API sync if frequency is set to "Daily" |

All scheduled tasks check that auto-sync is enabled and an API key is configured before running.

## Custom DocTypes

| DocType | Type | Description |
|---------|------|-------------|
| ConnectTeam Settings | Single | Central configuration for API, sync, mappings, and defaults |
| ConnectTeam Timesheet Log | Document | Staging table for synced time clock activities |
| ConnectTeam Sync Log | Document | Audit log for each sync operation |
| ConnectTeam Job Mapping | Child Table | Maps ConnectTeam jobs to Projects/Tasks/Customers |
| Employee Billing Rate | Child Table | Date-effective billing rates per employee |

## Custom Fields on ERPNext DocTypes

**Employee:**
- `connectteam_user_id` (Data, unique) -- ConnectTeam User ID
- `connectteam_billing_rate` (Currency) -- Per-hour billing rate
- `connectteam_billing_currency` (Link to Currency) -- Billing currency

**Project:**
- `connectteam_job_id` (Data) -- ConnectTeam Job ID

## Dependencies

- `requests` -- HTTP client for the ConnectTeam API
- `openpyxl` -- Excel file parsing for XLSX imports

Both are declared in `pyproject.toml` and installed automatically.

## License

MIT

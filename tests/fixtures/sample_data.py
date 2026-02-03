"""Reusable test data constants."""

# API-format activity (camelCase keys as returned by ConnectTeam API)
SAMPLE_API_ACTIVITY = {
    "id": "act-api-001",
    "userId": "user-100",
    "userName": "John Smith",
    "clockIn": "2024-06-15 08:00:00",
    "clockOut": "2024-06-15 16:30:00",
    "totalHours": 8.5,
    "breakDuration": 30,
    "jobId": "job-200",
    "jobName": "Website Redesign",
    "notes": "Worked on homepage",
}

# CSV-format activity (snake_case keys as produced by csv_parser)
SAMPLE_CSV_ACTIVITY = {
    "id": "csv-abc123def456",
    "user_id": "user-100",
    "employee_name": "John Smith",
    "clock_in": "2024-06-15 08:00:00",
    "clock_out": "2024-06-15 16:30:00",
    "total_hours": 8.5,
    "break_duration_minutes": 30,
    "job_id": "job-200",
    "job_name": "Website Redesign",
    "notes": "Worked on homepage",
}

# Standard CSV column headers as exported by ConnectTeam
SAMPLE_CSV_HEADERS_STANDARD = [
    "Employee Name",
    "User ID",
    "Clock In",
    "Clock Out",
    "Total Hours",
    "Break",
    "Job",
    "Job ID",
    "Notes",
]

# Alternate column headers seen in some exports
SAMPLE_CSV_HEADERS_ALTERNATE = [
    "Full Name",
    "Employee ID",
    "Start Time",
    "End Time",
    "Duration",
    "Break Duration",
    "Project",
    "Notes",
]

# Job mapping row as it appears in settings.job_mappings
SAMPLE_JOB_MAPPING_ROW = {
    "connectteam_job_id": "job-200",
    "connectteam_job_name": "Website Redesign",
    "project": "PROJ-001",
    "task": "TASK-001",
    "customer": "Acme Corp",
    "is_billable": 1,
}

# OpenSolar project as returned by the API
SAMPLE_OPENSOLAR_PROJECT = {
    "id": "proj-001",
    "title": "Solar Install - 123 Main St",
    "address": "123 Main St, Sydney NSW 2000",
    "lat": -33.8688,
    "lon": 151.2093,
    "stage": "proposal",
    "contacts": [1, 2],
    "systems": [],
}

# OpenSolar contact as returned by the API
SAMPLE_OPENSOLAR_CONTACT = {
    "id": "contact-001",
    "first_name": "Jane",
    "family_name": "Smith",
    "email": "jane@example.com",
    "phone": "+61400000000",
}

# Vendor Sync Delay Report

Python script that connects to MongoDB, audits API vendor sync logs, flags problematic vendors, and exports a CSV report.

## Flags

| Flag | Description |
|------|-------------|
| **Started but no success** | Vendor has sync logs with status `started` but none with `success` |
| **No sync within expected interval** | Latest successful sync exceeds the vendor's cron schedule interval |
| **Has failed logs** | Vendor has any sync log with status `fail` |

## Setup

1. Clone the repo
2. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```
3. Create a `.env` file with your MongoDB connection string:
   ```
   mongo_conn_string=mongodb+srv://...
   ```

## Usage

```bash
python vendor_sync_report.py
```

Generates `vendor_sync_report.csv` with columns:
`vendor_id`, `vendorName`, `vendorStatus`, `shoppingCategory`, `integration`, `syncInterval`, `last_sync_status`, `last_sync_startTime`, `last_sync_endTime`, `last_sync_duration`, `flag_reason`, `flagged`

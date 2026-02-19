import os
from datetime import datetime, timezone

import pandas as pd
from croniter import croniter
from dotenv import load_dotenv
from pymongo import MongoClient

load_dotenv()

MONGO_URI = os.getenv("mongo_conn_string")
DB_NAME = "botitprod"


def get_expected_interval_seconds(cron_expr):
    """Calculate the interval between two consecutive cron runs in seconds."""
    try:
        base = datetime(2026, 1, 1, tzinfo=timezone.utc)
        cron = croniter(cron_expr, base)
        first = cron.get_next(datetime)
        second = cron.get_next(datetime)
        return (second - first).total_seconds()
    except Exception:
        return None


def main():
    client = MongoClient(MONGO_URI)
    db = client[DB_NAME]

    # 1. Get API vendors
    api_vendors = list(
        db["Vendors"].find({"integration.system": "api"})
    )
    print(f"Found {len(api_vendors)} API vendors")

    # 2. Build syncInterval lookup from ApiVendors (keyed by info.vendorId)
    api_vendor_docs = list(db["ApiVendors"].find({}, {"info.vendorId": 1, "syncInterval": 1}))
    sync_interval_map = {}
    for doc in api_vendor_docs:
        vid = doc.get("info", {}).get("vendorId")
        if vid:
            sync_interval_map[vid] = doc.get("syncInterval")

    # 3. Process each vendor
    rows = []
    now = datetime.now(timezone.utc)

    for vendor in api_vendors:
        vendor_id = vendor["_id"]
        vendor_name = vendor.get("name", {}).get("en", "")
        vendor_status = vendor.get("status", "")
        shopping_category = vendor.get("shoppingCategory", "")
        integration = vendor.get("integration", {})
        sync_interval_cron = sync_interval_map.get(vendor_id)

        # Get sync logs sorted by startTime descending
        logs = list(
            db["VendorsSyncLogs"]
            .find({"vendorId": vendor_id})
            .sort("startTime", -1)
        )

        # Determine last sync info
        last_log = logs[0] if logs else None
        last_sync_status = last_log.get("status", "") if last_log else ""
        last_sync_start = last_log.get("startTime") if last_log else None

        # For endTime and duration, use the last completed sync (success/fail)
        last_completed = next((l for l in logs if l.get("status") in ("success", "fail")), None)
        last_sync_end = last_completed.get("endTime") if last_completed else None
        completed_start = last_completed.get("startTime") if last_completed else None

        # Calculate duration from last completed sync
        last_sync_duration = None
        if completed_start and last_sync_end:
            last_sync_duration = str(last_sync_end - completed_start)

        # --- Flagging logic ---
        flags = []
        statuses = {log.get("status") for log in logs}

        # Flag: started but no success
        if "started" in statuses and "success" not in statuses:
            flags.append("Started but no success")

        # Flag: no sync within expected interval
        if sync_interval_cron:
            interval_sec = get_expected_interval_seconds(sync_interval_cron)
            if interval_sec:
                threshold_sec = interval_sec
                success_logs = [l for l in logs if l.get("status") == "success"]
                if success_logs:
                    latest_success_time = success_logs[0].get("startTime")
                    if latest_success_time:
                        if latest_success_time.tzinfo is None:
                            latest_success_time = latest_success_time.replace(tzinfo=timezone.utc)
                        elapsed = (now - latest_success_time).total_seconds()
                        if elapsed > threshold_sec:
                            flags.append("No sync within expected interval")
                else:
                    flags.append("No sync within expected interval")

        # Flag: has failed logs
        if "fail" in statuses:
            flags.append("Has failed logs")

        rows.append({
            "vendor_id": str(vendor_id),
            "vendorName": vendor_name,
            "vendorStatus": vendor_status,
            "shoppingCategory": shopping_category,
            "integration": integration.get("system", ""),
            "syncInterval": sync_interval_cron or "",
            "last_sync_status": last_sync_status,
            "last_sync_startTime": last_sync_start,
            "last_sync_endTime": last_sync_end,
            "last_sync_duration": last_sync_duration,
            "flag_reason": ", ".join(flags),
            "flagged": bool(flags),
        })

    client.close()

    # 4. Export to CSV
    df = pd.DataFrame(rows)
    output_file = "vendor_sync_report.csv"
    df.to_csv(output_file, index=False)
    print(f"Exported {len(df)} vendors to {output_file}")
    if len(df) > 0:
        flagged_count = df["flagged"].sum()
        print(f"Flagged: {flagged_count} / {len(df)}")


if __name__ == "__main__":
    main()

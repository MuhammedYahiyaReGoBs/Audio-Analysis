import clickhouse_connect
import os
import json
from uuid import UUID

PROCESSED_FILE = "processed_calls.json"

def get_client():
    """Return a ClickHouse client with error handling"""
    try:
        return clickhouse_connect.get_client(
            host="clickhouse-public.prod.czmx.in",
            port=443,
            username="default",
            password="clicked-pest-rainbow-purse",
            secure=True,
            database="quasar_metrics"
        )
    except Exception as e:
        print(f"❌ Error connecting to ClickHouse: {e}")
        return None

def fetch_random_calls(start_date: str, end_date: str, n: int = 50):
    """
    Fetch random completed calls from ClickHouse within a date range.
    Returns: list of rows or [] if query fails
    """
    client = get_client()
    if client is None:
        return []
    
    query = f"""
    SELECT 
        c.call_status,
        c.id as call_id,
        c.tenant_id,
        any(m.worker_version) as worker_version,
        toString(toYYYYMMDD(max(m.timestamp))) AS call_date
    FROM postgres.calls c
    LEFT JOIN (
        SELECT DISTINCT call_id, worker_version, timestamp
        FROM quasar_metrics.metrics
    ) m ON toString(c.id) = m.call_id
    WHERE c.created_at >= toDateTime('{start_date} 00:00:00', 'UTC')
      AND c.created_at < toDateTime('{end_date} 00:00:00', 'UTC')
      AND c.call_status = 'COMPLETED'
    GROUP BY c.call_status, c.id, c.tenant_id
    ORDER BY rand()
    LIMIT {n}
    """
    
    try:
        result = client.query(query)
        return result.result_rows
    except Exception as e:
        print(f"❌ Query execution failed: {e}")
        return []

def load_processed_calls():
    """Load processed call IDs from JSON file safely"""
    if not os.path.exists(PROCESSED_FILE):
        return set()
    
    try:
        with open(PROCESSED_FILE, "r") as f:
            # Convert loaded strings back to set of strings (not UUIDs)
            return set(json.load(f))
    except Exception as e:
        print(f"⚠️ Failed to load {PROCESSED_FILE}: {e}")
        return set()

def save_processed_calls(processed_calls):
    """Save processed call IDs to JSON file safely"""
    try:
        # Convert all items to strings before saving
        serializable_calls = [str(call_id) for call_id in processed_calls]
        with open(PROCESSED_FILE, "w") as f:
            json.dump(serializable_calls, f, indent=2)
    except Exception as e:
        print(f"⚠️ Failed to save {PROCESSED_FILE}: {e}")
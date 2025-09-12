import os
import boto3
from datetime import datetime
from clickhouse_utils import fetch_random_calls, load_processed_calls, save_processed_calls

OUTPUT_DIR = "output"
SUMMARY_FILE = "download_summary.txt"

# Initialize S3 client
s3 = boto3.client("s3")

def build_s3_path(worker_version, tenant_id, call_id, call_date):
    try:
        if worker_version is None or worker_version.strip() == "":
            # Worker_version missing in metrics table
            return None, None, "missing_worker_version"
        
        if worker_version.lower() == "v1":
            bucket = "zywadev"
            key = f"recordings/{tenant_id}/{call_id}.ogg"
        elif worker_version.lower() == "v2":
            bucket = "cozmox-calls"
            key = f"recordings/{tenant_id}/{call_date}/{call_id}/{call_id}.log"
        else:
            return None, None, "unknown_worker_version"
        
        return bucket, key, "ok"
    except Exception as e:
        print(f"❌ Error building S3 path: {e}")
        return None, None, "error"

def download_from_s3(bucket, key, download_path):
    try:
        os.makedirs(os.path.dirname(download_path), exist_ok=True)
        s3.download_file(bucket, key, download_path)
        print(f"✅ Downloaded {key} to {download_path}")
        return True
    except Exception as e:
        print(f"❌ Failed to download {key} from {bucket}: {e}")
        return False

def main():
    try:
        start_date = "2025-09-11"
        end_date = "2025-09-12"
        n = 50

        os.makedirs(OUTPUT_DIR, exist_ok=True)
        processed_calls = load_processed_calls()
        summary = {
            "total_checked": 0,
            "missing_worker_version": 0,
            "unknown_worker_version": 0,
            "failed_downloads": 0
        }
        download_summary = []

        calls = fetch_random_calls(start_date, end_date, n)
        if not calls:
            print("⚠️ No calls fetched")
            return

        for row in calls:
            try:
                call_status, call_id, tenant_id, worker_version, call_date = row
                call_id_str = str(call_id)

                if call_id_str in processed_calls:
                    print(f"⏩ Skipping {call_id_str} (already processed)")
                    continue

                bucket, key, status = build_s3_path(worker_version, tenant_id, call_id_str, call_date)
                if status != "ok":
                    # Log skipped call reason
                    reason = "not in quasar_metrics.metrics table" if status == "missing_worker_version" else "unknown worker_version"
                    log_entry = f"{call_id_str} | worker_version: {worker_version} | status: skipped | reason: {reason}\n"
                    download_summary.append(log_entry)

                    processed_calls.add(call_id_str)
                    save_processed_calls(processed_calls)
                    print(f"⚠️ Skipping call {call_id_str}: {reason}")

                    summary[status] = summary.get(status, 0) + 1
                    continue

                # Only downloaded calls get a folder
                call_dir = os.path.join(OUTPUT_DIR, call_id_str)
                os.makedirs(call_dir, exist_ok=True)
                audio_file_path = os.path.join(call_dir, os.path.basename(key))

                if not download_from_s3(bucket, key, audio_file_path):
                    log_entry = f"{call_id_str} | worker_version: {worker_version} | status: failed_download\n"
                    download_summary.append(log_entry)

                    processed_calls.add(call_id_str)
                    save_processed_calls(processed_calls)
                    summary["failed_downloads"] += 1
                    continue

                processed_calls.add(call_id_str)
                save_processed_calls(processed_calls)
                summary["total_checked"] += 1

            except Exception as e:
                print(f"❌ Error processing call {row}: {e}")
                continue

        # Save summary report
        summary_file_path = os.path.join(OUTPUT_DIR, SUMMARY_FILE)
        with open(summary_file_path, "w") as f:
            for line in download_summary:
                f.write(line)
            f.write("\n")
            f.write(f"Total calls checked: {summary['total_checked']}\n")
            f.write(f"Skipped (missing worker_version): {summary.get('missing_worker_version',0)}\n")
            f.write(f"Skipped (unknown worker_version): {summary.get('unknown_worker_version',0)}\n")
            f.write(f"Failed downloads: {summary['failed_downloads']}\n")

        print(f"✅ All calls processed. Summary saved to {summary_file_path}")

    except Exception as e:
        print(f"❌ Critical error in main: {e}")

if __name__ == "__main__":
    main()

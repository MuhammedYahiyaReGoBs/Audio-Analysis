import os
from clickhouse_utils import fetch_random_calls, load_processed_calls, save_processed_calls

OUTPUT_DIR = "output"

def main():
    try:
        # Example config
        start_date = "2025-09-11"
        end_date = "2025-09-12"
        n = 50
        
        # Ensure output dir exists
        os.makedirs(OUTPUT_DIR, exist_ok=True)
        
        # Load processed calls
        processed_calls = load_processed_calls()
        print(f"✅ Loaded {len(processed_calls)} already processed calls")
        
        # Fetch random calls
        calls = fetch_random_calls(start_date, end_date, n)
        if not calls:
            print("⚠️ No calls fetched from ClickHouse")
            return
        
        print(f"📥 Retrieved {len(calls)} random calls from ClickHouse")
        
        for row in calls:
            try:
                call_status, call_id, tenant_id, worker_version, call_date = row
                
                # Convert call_id to string for comparison and storage
                call_id_str = str(call_id)
                
                if call_id_str in processed_calls:
                    print(f"⏩ Skipping {call_id_str} (already processed)")
                    continue
                
                # Step 2: just create the folder for now
                call_dir = os.path.join(OUTPUT_DIR, call_id_str)
                os.makedirs(call_dir, exist_ok=True)
                print(f"📂 Prepared folder for call {call_id_str} "
                      f"(tenant {tenant_id}, version {worker_version}, date {call_date})")
                
                # Mark as processed (add string version)
                processed_calls.add(call_id_str)
                save_processed_calls(processed_calls)
                
            except Exception as e:
                print(f"❌ Error handling call {row}: {e}")
                continue
        
        print(f"✅ Finished preparing {len(calls)} calls")
        
    except Exception as e:
        print(f"🚨 Fatal error in analyzer: {e}")

if __name__ == "__main__":
    main()
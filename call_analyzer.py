import os
import boto3
from datetime import datetime
from clickhouse_utils import fetch_random_calls, load_processed_calls, save_processed_calls
from transcript_analyzer import VoiceBasedSpeakerAnalyzer
from gap_calculator import calculate_agent_response_delays

OUTPUT_DIR = "output"
SUMMARY_FILE = "download_summary.txt"
s3 = boto3.client("s3")


def build_s3_path(worker_version, tenant_id, call_id, call_date):
    if not worker_version:
        return None, None, "missing_worker_version"
    if worker_version.lower() == "v1":
        return "zywadev", f"recordings/{tenant_id}/{call_id}.ogg", "ok"
    elif worker_version.lower() == "v2":
        return "cozmox-calls", f"recordings/{tenant_id}/{call_date}/{call_id}/{call_id}.log", "ok"
    return None, None, "unknown_worker_version"


def download_from_s3(bucket, key, download_path):
    try:
        os.makedirs(os.path.dirname(download_path), exist_ok=True)
        s3.download_file(bucket, key, download_path)
        print(f"✅ Downloaded {key} to {download_path}")
        return True
    except Exception as e:
        print(f"❌ Failed to download {key} from {bucket}: {e}")
        return False


def process_call_transcript(audio_file_path, tenant_id, call_id):
    """
    Run voice analysis and calculate agent response delays.
    Returns:
        success (bool), high_delays_count (int)
    """
    try:
        analyzer = VoiceBasedSpeakerAnalyzer(audio_file_path)
        speaker_turns = analyzer.run_voice_analysis(model_size="base", n_speakers=2)

        if not speaker_turns:
            return False, 0

        # Transcript file
        base_filename = os.path.splitext(os.path.basename(audio_file_path))[0]
        transcript_file = os.path.join(
            os.path.dirname(audio_file_path),
            f"{base_filename}_voice_based_transcript.txt"
        )

        # Generate agent delay report (returns path)
        agent_report_file = calculate_agent_response_delays(transcript_file)

        # Count high delays directly from report entries
        high_delays = 0
        if agent_report_file and os.path.exists(agent_report_file):
            with open(agent_report_file, "r", encoding="utf-8") as f:
                for line in f:
                    if "- 🚨 HIGH" in line:
                        high_delays += 1

        return True, high_delays

    except Exception as e:
        print(f"❌ Error processing transcript for {audio_file_path}: {e}")
        return False, 0


def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    processed_calls = load_processed_calls()
    summary = {
        "total_checked": 0,
        "missing_worker_version": 0,
        "unknown_worker_version": 0,
        "failed_downloads": 0,
        "transcript_failures": 0,
        "slow_calls": 0,
        "perfect_calls": 0
    }
    download_summary = []

    calls = fetch_random_calls("2025-09-11", "2025-09-12", 9)
    for row in calls:
        call_status, call_id, tenant_id, worker_version, call_date = row
        call_id_str = str(call_id)
        if call_id_str in processed_calls:
            continue

        bucket, key, status = build_s3_path(worker_version, tenant_id, call_id_str, call_date)
        if status != "ok":
            # For logging, show more descriptive message
            reason_msg = (
                "missing_worker_version and not inside the quasar_metrics.metrics table"
                if status == "missing_worker_version" else "unknown_worker_version"
            )
            reason_key = "missing_worker_version" if status == "missing_worker_version" else "unknown_worker_version"

            download_summary.append(f"{call_id_str} | {worker_version} | skipped | {reason_msg}\n")
            processed_calls.add(call_id_str)
            save_processed_calls(processed_calls)
            summary[reason_key] += 1
            continue

        # Folder structure: tenant_id/call_id
        call_dir = os.path.join(OUTPUT_DIR, tenant_id, call_id_str)
        os.makedirs(call_dir, exist_ok=True)
        audio_file_path = os.path.join(call_dir, os.path.basename(key))

        if not download_from_s3(bucket, key, audio_file_path):
            download_summary.append(f"{call_id_str} | {worker_version} | failed_download\n")
            processed_calls.add(call_id_str)
            save_processed_calls(processed_calls)
            summary["failed_downloads"] += 1
            continue

        # ✅ Process transcript and get high delays from agent report
        success, high_delays = process_call_transcript(audio_file_path, tenant_id, call_id_str)
        if not success:
            summary["transcript_failures"] += 1

        # Update slow/perfect based on high delays
        if high_delays > 0:
            summary["slow_calls"] += 1
        else:
            summary["perfect_calls"] += 1

        processed_calls.add(call_id_str)
        save_processed_calls(processed_calls)
        summary["total_checked"] += 1

    # Save summary
    summary_file_path = os.path.join(OUTPUT_DIR, SUMMARY_FILE)
    with open(summary_file_path, "w", encoding="utf-8") as f:
        for line in download_summary:
            f.write(line)
        f.write("\n")
        f.write(f"Total calls checked: {summary['total_checked']}\n")
        f.write(f"Skipped (missing worker_version): {summary['missing_worker_version']}\n")
        f.write(f"Skipped (unknown worker_version): {summary['unknown_worker_version']}\n")
        f.write(f"Failed downloads: {summary['failed_downloads']}\n")
        f.write(f"Transcript failures: {summary['transcript_failures']}\n")
        f.write(f"Slow calls (High Delays >1200ms): {summary['slow_calls']}\n")
        f.write(f"Perfect calls (No High Delays): {summary['perfect_calls']}\n")

    print(f"✅ All calls processed. Summary saved to {summary_file_path}")


if __name__ == "__main__":
    main()

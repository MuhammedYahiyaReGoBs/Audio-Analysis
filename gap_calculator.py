#!/usr/bin/env python3
"""
Agent Response Delay Calculator
Analyzes voice-based transcripts to calculate agent response delays
Focuses on Customer -> Agent transitions to measure response times
"""

import re
import sys
import os
from datetime import timedelta

def parse_timestamp(timestamp_str):
    """Convert timestamp string to seconds (0:00:04.660000 -> 4.66)"""
    parts = timestamp_str.split(':')
    hours = int(parts[0])
    minutes = int(parts[1])
    seconds = float(parts[2])
    return hours * 3600 + minutes * 60 + seconds

def format_timestamp(seconds):
    """Convert seconds back to timestamp string"""
    return str(timedelta(seconds=seconds))

def parse_voice_based_transcript(content):
    """Parse the voice-based transcript format from audio analysis"""
    segments = []
    lines = content.split('\n')
    
    current_segment = None
    
    for line in lines:
        line = line.strip()
        
        # Look for segment headers: [1] 0:00:06.320000 - 0:00:10.280000 | Speaker_Type
        pattern = r'\[(\d+)\]\s+(\d+:\d+:\d+\.\d+)\s+-\s+(\d+:\d+:\d+\.\d+)\s+\|\s+(.+)'
        match = re.match(pattern, line)
        
        if match:
            segment_id = int(match.group(1))
            start_time = parse_timestamp(match.group(2))
            end_time = parse_timestamp(match.group(3))
            speaker = match.group(4).strip()
            
            current_segment = {
                'id': segment_id,
                'start_time': start_time,
                'end_time': end_time,
                'speaker': speaker,
                'speaker_type': speaker,  # Agent or Customer
                'start_formatted': format_timestamp(start_time),
                'end_formatted': format_timestamp(end_time),
                'text': '',
                'duration': end_time - start_time
            }
        
        # Look for text lines that start with "Text:"
        elif line.startswith('Text:') and current_segment:
            text = line[5:].strip()  # Remove "Text:" prefix
            current_segment['text'] = text
            segments.append(current_segment)
            current_segment = None
    
    return segments

def calculate_agent_response_delays(transcript_file):
    """Calculate agent response delays and save report, even if no transitions found."""
    if not os.path.exists(transcript_file):
        print(f"❌ Error: File '{transcript_file}' not found!")
        return None

    try:
        with open(transcript_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        segments = parse_voice_based_transcript(content)
        report_file = transcript_file.replace(".txt", "_agent_delay_report.txt")
        
        if not segments:
            with open(report_file, "w", encoding="utf-8") as f:
                f.write("⚠️ No segments found in transcript.\n")
            print(f"💾 Empty agent delay report saved to: {report_file}")
            return report_file

        agent_delays = []
        for i in range(1, len(segments)):
            prev_segment = segments[i-1]
            curr_segment = segments[i]
            if prev_segment['speaker'].lower() == 'customer' and curr_segment['speaker'].lower() == 'agent':
                gap_ms = (curr_segment['start_time'] - prev_segment['end_time']) * 1000
                agent_delays.append({
                    'gap_number': i,
                    'gap_seconds': curr_segment['start_time'] - prev_segment['end_time'],
                    'gap_milliseconds': gap_ms,
                    'prev_text': prev_segment['text'],
                    'curr_text': curr_segment['text']
                })

        # Save the report
        with open(report_file, "w", encoding="utf-8") as f:
            if not agent_delays:
                f.write("⚠️ No Customer → Agent transitions found.\n")
            else:
                f.write("🚨 Agent Response Delay Report\n")
                f.write("="*60 + "\n")
                for i, delay in enumerate(agent_delays, 1):
                    status = "✅ Normal" if delay['gap_milliseconds'] <= 1200 else "🚨 HIGH"
                    f.write(f"{i}. {delay['gap_seconds']:.3f}s ({delay['gap_milliseconds']:.0f}ms) - {status}\n")
                    f.write(f"   Customer: \"{delay['prev_text']}\"\n")
                    f.write(f"   Agent:    \"{delay['curr_text']}\"\n\n")
        
        print(f"💾 Agent delay report saved to: {report_file}")
        return report_file

    except Exception as e:
        print(f"❌ Error analyzing transcript: {e}")
        return None



def save_agent_delay_report(agent_delays, high_delays, max_delay_info, original_file):
    """Save agent delay analysis report"""
    base_name = os.path.splitext(original_file)[0]
    report_file = f"{base_name}_agent_delay_report.txt"
    
    try:
        with open(report_file, 'w', encoding='utf-8') as f:
            f.write("AGENT RESPONSE DELAY ANALYSIS REPORT\n")
            f.write("="*60 + "\n\n")
            
            f.write("🎯 EXECUTIVE SUMMARY:\n")
            f.write("-"*30 + "\n")
            f.write(f"Total Agent Responses Analyzed: {len(agent_delays)}\n")
            f.write(f"High Delays (>1200ms): {len(high_delays)}\n")
            f.write(f"Maximum Response Delay: {max_delay_info['gap_seconds']:.3f}s ({max_delay_info['gap_milliseconds']:.0f}ms)\n\n")
            
            if agent_delays:
                delay_durations = [d['gap_seconds'] for d in agent_delays]
                delay_ms_values = [d['gap_milliseconds'] for d in agent_delays]
                
                f.write("📊 DETAILED STATISTICS:\n")
                f.write("-"*25 + "\n")
                f.write(f"Average Response Time: {sum(delay_durations)/len(delay_durations):.3f}s ({sum(delay_ms_values)/len(delay_ms_values):.0f}ms)\n")
                f.write(f"Fastest Response: {min(delay_durations):.3f}s ({min(delay_ms_values):.0f}ms)\n")
                f.write(f"Slowest Response: {max(delay_durations):.3f}s ({max(delay_ms_values):.0f}ms)\n")
                f.write(f"High Delay Rate: {len(high_delays)/len(agent_delays)*100:.1f}%\n\n")
            
            f.write("🔄 ALL AGENT RESPONSE DELAYS:\n")
            f.write("-"*35 + "\n")
            
            for i, delay in enumerate(agent_delays, 1):
                status = "🚨 HIGH" if delay['gap_milliseconds'] > 1200 else "✅ Normal"
                f.write(f"{i}. Response Time: {delay['gap_seconds']:.3f}s ({delay['gap_milliseconds']:.0f}ms) - {status}\n")
                f.write(f"   Customer: \"{delay['prev_text']}\"\n")
                f.write(f"   Agent:    \"{delay['curr_text']}\"\n")
                f.write(f"   Segments: [{delay['prev_segment_id']}] → [{delay['curr_segment_id']}]\n\n")
            
            if high_delays:
                f.write("🚨 HIGH DELAYS SUMMARY (>1200ms):\n")
                f.write("-"*40 + "\n")
                for i, delay in enumerate(high_delays, 1):
                    f.write(f"{i}. {delay['gap_seconds']:.3f}s ({delay['gap_milliseconds']:.0f}ms)\n")
                    f.write(f"   After: \"{delay['prev_text'][:100]}{'...' if len(delay['prev_text']) > 100 else ''}\"\n\n")
        
        print(f"💾 Detailed report saved to: {report_file}")
        
    except Exception as e:
        print(f"❌ Error saving report: {e}")




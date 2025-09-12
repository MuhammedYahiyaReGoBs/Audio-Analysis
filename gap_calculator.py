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
    """Calculate agent response delays from customer interactions"""
    
    if not os.path.exists(transcript_file):
        print(f"❌ Error: File '{transcript_file}' not found!")
        return None
    
    try:
        with open(transcript_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        print(f"📄 Reading transcript from: {transcript_file}")
        print("="*80)
        
        # Parse voice-based transcript
        segments = parse_voice_based_transcript(content)
        
        if not segments:
            print("❌ No segments found in the file")
            return None
        
        print(f"✅ Successfully parsed {len(segments)} segments")
        
        # Find Customer -> Agent transitions (agent response delays)
        agent_delays = []
        all_transitions = []
        
        print("\n" + "="*80)
        print("🎯 AGENT RESPONSE DELAY ANALYSIS")
        print("="*80)
        
        for i in range(1, len(segments)):
            prev_segment = segments[i-1]
            curr_segment = segments[i]
            
            gap_duration = curr_segment['start_time'] - prev_segment['end_time']
            gap_ms = gap_duration * 1000
            
            transition_info = {
                'gap_number': i,
                'prev_segment_id': prev_segment['id'],
                'curr_segment_id': curr_segment['id'],
                'prev_speaker': prev_segment['speaker'],
                'curr_speaker': curr_segment['speaker'],
                'gap_seconds': gap_duration,
                'gap_milliseconds': gap_ms,
                'prev_text': prev_segment['text'],
                'curr_text': curr_segment['text'],
                'transition_type': f"{prev_segment['speaker']} → {curr_segment['speaker']}"
            }
            
            all_transitions.append(transition_info)
            
            # Focus on Customer -> Agent transitions (agent response delays)
            if (prev_segment['speaker'].lower() == 'customer' and 
                curr_segment['speaker'].lower() == 'agent'):
                
                agent_delays.append(transition_info)
                
                print(f"🔄 Agent Response Delay #{len(agent_delays)}:")
                print(f"   Customer: [{prev_segment['id']}] \"{prev_segment['text'][:60]}{'...' if len(prev_segment['text']) > 60 else ''}\"")
                print(f"   Agent:    [{curr_segment['id']}] \"{curr_segment['text'][:60]}{'...' if len(curr_segment['text']) > 60 else ''}\"")
                print(f"   ⏱️  Response Time: {gap_duration:.3f} seconds ({gap_ms:.0f} ms)")
                
                # Highlight delays over 1200ms
                if gap_ms > 1200:
                    print(f"   🚨 HIGH DELAY - Above 1200ms threshold!")
                
                print()
        
        if not agent_delays:
            print("⚠️  No Customer -> Agent transitions found!")
            return None
        
        # Calculate agent response statistics
        delay_durations = [delay['gap_seconds'] for delay in agent_delays]
        delay_ms_values = [delay['gap_milliseconds'] for delay in agent_delays]
        
        # Find delays above 1200ms
        high_delays = [delay for delay in agent_delays if delay['gap_milliseconds'] > 1200]
        high_delay_count = len(high_delays)
        
        # Find maximum delay
        max_delay_info = max(agent_delays, key=lambda x: x['gap_seconds'])
        
        print("="*80)
        print("📊 AGENT RESPONSE DELAY STATISTICS")
        print("="*80)
        print(f"Total Customer → Agent transitions: {len(agent_delays)}")
        print(f"Average agent response time: {sum(delay_durations)/len(delay_durations):.3f} seconds ({sum(delay_ms_values)/len(delay_ms_values):.0f} ms)")
        print(f"Fastest agent response: {min(delay_durations):.3f} seconds ({min(delay_ms_values):.0f} ms)")
        print(f"Slowest agent response: {max(delay_durations):.3f} seconds ({max(delay_ms_values):.0f} ms)")
        print()
        
        print("🎯 KEY METRICS:")
        print(f"📈 Maximum Response Delay: {max_delay_info['gap_seconds']:.3f} seconds ({max_delay_info['gap_milliseconds']:.0f} ms)")
        print(f"   └─ After Customer: \"{max_delay_info['prev_text'][:80]}{'...' if len(max_delay_info['prev_text']) > 80 else ''}\"")
        print(f"   └─ Agent Response: \"{max_delay_info['curr_text'][:80]}{'...' if len(max_delay_info['curr_text']) > 80 else ''}\"")
        print()
        
        print(f"🚨 High Delays (>1200ms): {high_delay_count} out of {len(agent_delays)} responses ({(high_delay_count/len(agent_delays)*100):.1f}%)")
        
        if high_delays:
            print("\n📋 Detailed High Delay List:")
            for i, delay in enumerate(high_delays, 1):
                print(f"   {i}. Response #{delay['gap_number']}: {delay['gap_seconds']:.3f}s ({delay['gap_milliseconds']:.0f}ms)")
                print(f"      Customer: \"{delay['prev_text'][:50]}{'...' if len(delay['prev_text']) > 50 else ''}\"")
                print()
        
        # Save detailed report
        save_agent_delay_report(agent_delays, high_delays, max_delay_info, transcript_file)
        
        return {
            'agent_delays': agent_delays,
            'high_delays': high_delays,
            'max_delay': max_delay_info,
            'all_transitions': all_transitions,
            'statistics': {
                'total_agent_responses': len(agent_delays),
                'average_delay_seconds': sum(delay_durations)/len(delay_durations),
                'average_delay_ms': sum(delay_ms_values)/len(delay_ms_values),
                'max_delay_seconds': max(delay_durations),
                'max_delay_ms': max(delay_ms_values),
                'min_delay_seconds': min(delay_durations),
                'min_delay_ms': min(delay_ms_values),
                'high_delay_count': high_delay_count,
                'high_delay_percentage': (high_delay_count/len(agent_delays)*100)
            }
        }
        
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

def main():
    """Main function"""
    if len(sys.argv) != 2:
        print("Usage: python agent_delay_calculator.py <voice_based_transcript.txt>")
        print("Example: python agent_delay_calculator.py audio_voice_based_transcript.txt")
        sys.exit(1)
    
    transcript_file = sys.argv[1]
    
    print("🎯 Agent Response Delay Calculator")
    print("="*50)
    print("Analyzing Customer → Agent transition delays...")
    print()
    
    # Calculate agent response delays
    result = calculate_agent_response_delays(transcript_file)
    
    if result:
        stats = result['statistics']
        print(f"\n✅ Analysis Complete!")
        print(f"📊 Found {stats['total_agent_responses']} agent responses")
        print(f"🚨 {stats['high_delay_count']} delays above 1200ms ({stats['high_delay_percentage']:.1f}%)")
        print(f"📈 Maximum delay: {stats['max_delay_seconds']:.3f}s ({stats['max_delay_ms']:.0f}ms)")
    else:
        print("❌ Failed to analyze transcript file.")

if __name__ == "__main__":
    main()
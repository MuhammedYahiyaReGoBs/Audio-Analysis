#!/usr/bin/env python3
"""
Gap Calculator
Reads transcript file and calculates speech delays between segments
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

def calculate_gaps_from_file(transcript_file):
    """Read transcript file and calculate gaps between segments"""
    
    if not os.path.exists(transcript_file):
        print(f"Error: File '{transcript_file}' not found!")
        return None
    
    segments = []
    gaps = []
    
    try:
        with open(transcript_file, 'r', encoding='utf-8') as f:
            content = f.read()
        
        print(f"Reading transcript from: {transcript_file}")
        print("="*60)
        
        # Check if it's the new voice-based format or old format
        if "Voice-Based Speaker Analysis Transcript:" in content or "Speaker-Aligned Transcript:" in content:
            segments = parse_voice_based_format(content)
        else:
            segments = parse_original_format(content)
        
        if not segments:
            print("No segments found in the file")
            return None
        
        print(f"Successfully parsed {len(segments)} segments")
        
        # Calculate gaps between segments
        print("\n" + "="*60)
        print("GAP ANALYSIS")
        print("="*60)
        
        for i in range(1, len(segments)):
            prev_segment = segments[i-1]
            curr_segment = segments[i]
            
            gap_duration = curr_segment['start_time'] - prev_segment['end_time']
            gap_ms = gap_duration * 1000  # Convert to milliseconds
            
            gap_info = {
                'gap_number': i,
                'prev_segment_id': prev_segment['id'],
                'curr_segment_id': curr_segment['id'],
                'gap_seconds': gap_duration,
                'gap_milliseconds': gap_ms,
                'prev_text': prev_segment['text'],
                'curr_text': curr_segment['text'],
                'prev_speaker': prev_segment.get('speaker', 'Unknown'),
                'curr_speaker': curr_segment.get('speaker', 'Unknown')
            }
            gaps.append(gap_info)
            
            # Print gap information
            speaker_info = ""
            if 'speaker' in prev_segment and 'speaker' in curr_segment:
                speaker_change = " [SPEAKER CHANGE]" if prev_segment['speaker'] != curr_segment['speaker'] else " [SAME SPEAKER]"
                speaker_info = f" ({prev_segment['speaker']} -> {curr_segment['speaker']}){speaker_change}"
            
            print(f"Gap {i}:{speaker_info}")
            print(f"  Between: [{prev_segment['id']}] \"{prev_segment['text'][:60]}...\"")
            print(f"  And:     [{curr_segment['id']}] \"{curr_segment['text'][:60]}...\"")
            print(f"  Delay:   {gap_duration:.3f} seconds ({gap_ms:.0f} ms)")
            print()
        
        # Calculate statistics
        if gaps:
            gap_durations = [gap['gap_seconds'] for gap in gaps]
            gap_ms_values = [gap['gap_milliseconds'] for gap in gaps]
            
            # Separate speaker change gaps vs same speaker gaps
            speaker_change_gaps = [gap['gap_seconds'] for gap in gaps 
                                 if gap.get('prev_speaker') != gap.get('curr_speaker')]
            same_speaker_gaps = [gap['gap_seconds'] for gap in gaps 
                               if gap.get('prev_speaker') == gap.get('curr_speaker')]
            
            print("="*60)
            print("DELAY STATISTICS")
            print("="*60)
            print(f"Total gaps: {len(gaps)}")
            print(f"Average delay: {sum(gap_durations)/len(gap_durations):.3f} seconds ({sum(gap_ms_values)/len(gap_ms_values):.0f} ms)")
            print(f"Shortest delay: {min(gap_durations):.3f} seconds ({min(gap_ms_values):.0f} ms)")
            print(f"Longest delay: {max(gap_durations):.3f} seconds ({max(gap_ms_values):.0f} ms)")
            
            if speaker_change_gaps:
                print(f"\nSpeaker Change Gaps: {len(speaker_change_gaps)}")
                print(f"  Average: {sum(speaker_change_gaps)/len(speaker_change_gaps):.3f} seconds")
                print(f"  Min: {min(speaker_change_gaps):.3f} seconds")
                print(f"  Max: {max(speaker_change_gaps):.3f} seconds")
            
            if same_speaker_gaps:
                print(f"\nSame Speaker Gaps: {len(same_speaker_gaps)}")
                print(f"  Average: {sum(same_speaker_gaps)/len(same_speaker_gaps):.3f} seconds")
        
        # Save results to file
        save_gaps_to_file(segments, gaps, transcript_file)
        
        return segments, gaps
        
    except Exception as e:
        print(f"Error reading transcript file: {e}")
        return None

def parse_voice_based_format(content):
    """Parse the new voice-based transcript format"""
    segments = []
    lines = content.split('\n')
    
    current_segment = None
    
    for line in lines:
        line = line.strip()
        
        # Look for segment headers like: [1] 0:00:06.320000 - 0:00:10.280000 | Speaker_A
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
                'start_formatted': format_timestamp(start_time),
                'end_formatted': format_timestamp(end_time),
                'text': ''
            }
        
        # Look for text lines that start with "Text:"
        elif line.startswith('Text:') and current_segment:
            text = line[5:].strip()  # Remove "Text:" prefix
            current_segment['text'] = text
            segments.append(current_segment)
            current_segment = None
    
    return segments

def parse_original_format(content):
    """Parse the original transcript format"""
    segments = []
    lines = content.split('\n')
    
    for line in lines:
        line = line.strip()
        if not line or line.startswith("Segments with timestamps"):
            continue
        
        # Parse format: [1] 0:00:04.660000 - 0:00:05.100000:  Hello.
        pattern = r'\[(\d+)\]\s+(\d+:\d+:\d+\.\d+)\s+-\s+(\d+:\d+:\d+\.\d+):\s+(.+)'
        match = re.match(pattern, line)
        
        if match:
            segment_id = int(match.group(1))
            start_time = parse_timestamp(match.group(2))
            end_time = parse_timestamp(match.group(3))
            text = match.group(4).strip()
            
            segment = {
                'id': segment_id,
                'start_time': start_time,
                'end_time': end_time,
                'text': text,
                'start_formatted': format_timestamp(start_time),
                'end_formatted': format_timestamp(end_time)
            }
            segments.append(segment)
    
    return segments

def save_gaps_to_file(segments, gaps, original_file):
    """Save gap analysis to a text file"""
    base_name = os.path.splitext(original_file)[0]
    gaps_file = f"{base_name}_gaps.txt"
    
    try:
        with open(gaps_file, 'w', encoding='utf-8') as f:
            f.write("SPEECH GAP ANALYSIS REPORT\n")
            f.write("="*50 + "\n\n")
            
            f.write("DETAILED GAP INFORMATION:\n")
            f.write("-"*30 + "\n")
            
            for gap in gaps:
                f.write(f"Gap {gap['gap_number']}:\n")
                f.write(f"  Previous: [{gap['prev_segment_id']}] \"{gap['prev_text']}\"\n")
                f.write(f"  Next:     [{gap['curr_segment_id']}] \"{gap['curr_text']}\"\n")
                f.write(f"  Delay:    {gap['gap_seconds']:.3f} seconds ({gap['gap_milliseconds']:.0f} ms)\n")
                f.write("\n")
            
            if gaps:
                gap_durations = [gap['gap_seconds'] for gap in gaps]
                gap_ms_values = [gap['gap_milliseconds'] for gap in gaps]
                
                f.write("SUMMARY STATISTICS:\n")
                f.write("-"*20 + "\n")
                f.write(f"Total gaps: {len(gaps)}\n")
                f.write(f"Average delay: {sum(gap_durations)/len(gap_durations):.3f} seconds ({sum(gap_ms_values)/len(gap_ms_values):.0f} ms)\n")
                f.write(f"Shortest delay: {min(gap_durations):.3f} seconds ({min(gap_ms_values):.0f} ms)\n")
                f.write(f"Longest delay: {max(gap_durations):.3f} seconds ({max(gap_ms_values):.0f} ms)\n")
        
        print(f"Gap analysis saved to: {gaps_file}")
        
    except Exception as e:
        print(f"Error saving gaps file: {e}")

def main():
    """Main function"""
    if len(sys.argv) != 2:
        print("Usage: python gap_calculator.py <transcript_file.txt>")
        print("Example: python gap_calculator.py audio_transcript.txt")
        sys.exit(1)
    
    transcript_file = sys.argv[1]
    
    # Calculate gaps
    result = calculate_gaps_from_file(transcript_file)
    
    if result:
        segments, gaps = result
        print(f"\nAnalysis complete! Found {len(gaps)} gaps between {len(segments)} segments.")
    else:
        print("Failed to analyze transcript file.")

if __name__ == "__main__":
    main()
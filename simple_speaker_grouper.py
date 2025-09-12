#!/usr/bin/env python3
"""
Voice-Based Speaker Analysis
Uses audio features and clustering to identify different speakers
"""

import os
import sys
import numpy as np
import librosa
from datetime import timedelta
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
import whisper

class VoiceBasedSpeakerAnalyzer:
    def __init__(self, audio_file_path):
        self.audio_file_path = audio_file_path
        self.audio_data = None
        self.sample_rate = None
        self.transcript_segments = None
        
    def load_audio(self):
        """Load audio file"""
        try:
            self.audio_data, self.sample_rate = librosa.load(
                self.audio_file_path, 
                sr=16000,  # Standard rate for voice analysis
                mono=True
            )
            print(f"Audio loaded: {len(self.audio_data)/self.sample_rate:.1f} seconds")
            return True
        except Exception as e:
            print(f"Error loading audio: {e}")
            return False
    
    def transcribe_with_whisper(self, model_size="base"):
        """Get transcript with precise timestamps"""
        try:
            print("Transcribing with Whisper...")
            model = whisper.load_model(model_size)
            result = model.transcribe(
                self.audio_file_path,
                word_timestamps=True,
                language="en"
            )
            self.transcript_segments = result['segments']
            print(f"Found {len(self.transcript_segments)} transcript segments")
            return result['segments']
        except Exception as e:
            print(f"Transcription error: {e}")
            return None
    
    def extract_voice_features_for_segment(self, start_time, end_time):
        """Extract voice features from audio segment"""
        try:
            # Convert time to sample indices
            start_sample = int(start_time * self.sample_rate)
            end_sample = int(end_time * self.sample_rate)
            
            # Extract audio segment
            audio_segment = self.audio_data[start_sample:end_sample]
            
            if len(audio_segment) < 1000:  # Too short
                return None
            
            # Extract features
            features = []
            
            # 1. Fundamental frequency (pitch)
            f0 = librosa.yin(audio_segment, fmin=50, fmax=400, sr=self.sample_rate)
            f0_clean = f0[f0 > 0]  # Remove unvoiced frames
            if len(f0_clean) > 0:
                features.extend([
                    np.mean(f0_clean),      # Average pitch
                    np.std(f0_clean),       # Pitch variation
                    np.median(f0_clean)     # Median pitch
                ])
            else:
                features.extend([0, 0, 0])
            
            # 2. Spectral features
            spectral_centroids = librosa.feature.spectral_centroid(y=audio_segment, sr=self.sample_rate)[0]
            spectral_rolloff = librosa.feature.spectral_rolloff(y=audio_segment, sr=self.sample_rate)[0]
            mfccs = librosa.feature.mfcc(y=audio_segment, sr=self.sample_rate, n_mfcc=13)
            
            features.extend([
                np.mean(spectral_centroids),    # Brightness
                np.mean(spectral_rolloff),      # Spectral rolloff
                np.mean(mfccs[0]),              # First MFCC (timbre)
                np.mean(mfccs[1]),              # Second MFCC
                np.mean(mfccs[2])               # Third MFCC
            ])
            
            # 3. Energy features
            rms_energy = librosa.feature.rms(y=audio_segment)[0]
            features.append(np.mean(rms_energy))  # Average energy
            
            return np.array(features)
            
        except Exception as e:
            print(f"Feature extraction error for segment {start_time}-{end_time}: {e}")
            return None
    
    def analyze_speakers_by_voice(self, n_speakers=2):
        """Analyze speakers using voice characteristics"""
        if not self.transcript_segments:
            print("No transcript segments available")
            return None
        
        print("Extracting voice features from each segment...")
        
        # Extract features for each transcript segment
        features_list = []
        valid_segments = []
        
        for i, segment in enumerate(self.transcript_segments):
            start_time = segment['start']
            end_time = segment['end']
            
            # Only analyze segments longer than 0.5 seconds
            if end_time - start_time >= 0.5:
                features = self.extract_voice_features_for_segment(start_time, end_time)
                if features is not None and not np.any(np.isnan(features)):
                    features_list.append(features)
                    valid_segments.append(segment)
                    print(f"  Segment {i+1}: {start_time:.1f}-{end_time:.1f}s - Features extracted")
                else:
                    print(f"  Segment {i+1}: {start_time:.1f}-{end_time:.1f}s - Skipped (invalid features)")
            else:
                print(f"  Segment {i+1}: {start_time:.1f}-{end_time:.1f}s - Skipped (too short)")
        
        if len(features_list) < 2:
            print("Not enough valid segments for speaker analysis")
            return None
        
        # Normalize features
        features_array = np.array(features_list)
        scaler = StandardScaler()
        normalized_features = scaler.fit_transform(features_array)
        
        # Cluster into speakers
        print(f"Clustering {len(features_list)} segments into {n_speakers} speakers...")
        kmeans = KMeans(n_clusters=n_speakers, random_state=42, n_init=10)
        speaker_labels = kmeans.fit_predict(normalized_features)
        
        # Assign speaker labels to segments
        speaker_segments = []
        for i, (segment, speaker_id) in enumerate(zip(valid_segments, speaker_labels)):
            speaker_name = f"Speaker_{chr(65+speaker_id)}"  # A, B, C...
            
            segment_info = {
                'segment_id': segment.get('id', i),
                'speaker': speaker_name,
                'start_time': segment['start'],
                'end_time': segment['end'],
                'duration': segment['end'] - segment['start'],
                'text': segment['text'].strip(),
                'start_formatted': str(timedelta(seconds=segment['start'])),
                'end_formatted': str(timedelta(seconds=segment['end']))
            }
            speaker_segments.append(segment_info)
        
        return speaker_segments
    
    def group_consecutive_speaker_segments(self, speaker_segments):
        """Group consecutive segments from the same speaker"""
        if not speaker_segments:
            return []
        
        grouped_turns = []
        current_turn = {
            'speaker': speaker_segments[0]['speaker'],
            'start_time': speaker_segments[0]['start_time'],
            'end_time': speaker_segments[0]['end_time'],
            'text_parts': [speaker_segments[0]['text']],
            'segment_count': 1
        }
        
        for i in range(1, len(speaker_segments)):
            current_seg = speaker_segments[i]
            
            # If same speaker and segments are close together (< 1 second gap)
            gap = current_seg['start_time'] - current_turn['end_time']
            if (current_seg['speaker'] == current_turn['speaker'] and gap < 1.0):
                # Continue current turn
                current_turn['text_parts'].append(current_seg['text'])
                current_turn['end_time'] = current_seg['end_time']
                current_turn['segment_count'] += 1
            else:
                # Finish current turn and start new one
                current_turn['text'] = ' '.join(current_turn['text_parts']).strip()
                current_turn['duration'] = current_turn['end_time'] - current_turn['start_time']
                grouped_turns.append(current_turn)
                
                # Start new turn
                current_turn = {
                    'speaker': current_seg['speaker'],
                    'start_time': current_seg['start_time'],
                    'end_time': current_seg['end_time'],
                    'text_parts': [current_seg['text']],
                    'segment_count': 1
                }
        
        # Add the last turn
        current_turn['text'] = ' '.join(current_turn['text_parts']).strip()
        current_turn['duration'] = current_turn['end_time'] - current_turn['start_time']
        grouped_turns.append(current_turn)
        
        return grouped_turns
    
    def identify_agent_vs_customer(self, speaker_turns):
        """Identify which speaker is the agent based on content patterns"""
        import re
        
        # Common agent introduction patterns
        agent_patterns = [
            r"hi,?\s*this\s+is\s+\w+\s+from",  # "Hi, this is [name] from"
            r"hello,?\s*this\s+is\s+\w+\s+from",  # "Hello, this is [name] from"
            r"good\s+(morning|afternoon|evening),?\s*this\s+is\s+\w+",  # "Good morning, this is [name]"
            r"my\s+name\s+is\s+\w+.*from",  # "My name is [name] from"
            r"calling\s+from",  # "calling from"
            r"representing",  # "representing"
            r"insurancemarket",  # specific company name
            r"insurance\s+(company|group|agency)",
            r"thank\s+you\s+for\s+calling",
            r"how\s+can\s+I\s+(help|assist)\s+you",
            r"customer\s+(service|support|happiness)",
            r"comprehensive\s+plans?",
            r"quotes?\s+(for\s+)?you",
            r"motor\s+insurance\s+quotes",
            r"let\s+me\s+(walk|guide)\s+you\s+through",
            r"would\s+you\s+like\s+me\s+to",
            r"I\s+recommend",
            r"dirums",  # currency mentioned by agent
            r"coverage",
            r"policy|policies",
            r"I'm\s+calling\s+about",
            r"alfred",  # customer service reference
            r"800\s+alfred"
        ]
        
        # Score each speaker based on agent-like language
        speaker_scores = {}
        
        for turn in speaker_turns:
            speaker = turn['speaker']
            text = turn['text'].lower()
            
            if speaker not in speaker_scores:
                speaker_scores[speaker] = 0
            
            # Check for agent patterns
            for pattern in agent_patterns:
                if re.search(pattern, text):
                    speaker_scores[speaker] += 1
            
            # Additional scoring based on text length (agents typically talk more)
            word_count = len(text.split())
            if word_count > 50:  # Long explanations are typically from agents
                speaker_scores[speaker] += 0.5
            
            # Check for typical agent responses
            if any(phrase in text for phrase in ['certainly', 'absolutely', 'of course', 'let me check']):
                speaker_scores[speaker] += 0.3
        
        # Determine who is the agent
        if not speaker_scores:
            # Fallback: assume first speaker is agent
            agent_speaker = speaker_turns[0]['speaker'] if speaker_turns else None
        else:
            agent_speaker = max(speaker_scores, key=speaker_scores.get)
        
        print(f"\nSpeaker identification scores: {speaker_scores}")
        print(f"Identified agent: {agent_speaker}")
        
        # Relabel speakers
        relabeled_turns = []
        for turn in speaker_turns:
            new_turn = turn.copy()
            if turn['speaker'] == agent_speaker:
                new_turn['speaker'] = 'Agent'
                new_turn['speaker_type'] = 'Agent'
            else:
                new_turn['speaker'] = 'Customer'  
                new_turn['speaker_type'] = 'Customer'
            relabeled_turns.append(new_turn)
        
        return relabeled_turns
    
    def calculate_speaker_turn_gaps(self, speaker_turns):
        """Calculate gaps between speaker turns"""
        gaps = []
        
        print("\n" + "="*60)
        print("VOICE-BASED SPEAKER TURN ANALYSIS")
        print("="*60)
        
        for i, turn in enumerate(speaker_turns):
            print(f"\nTurn {i+1} - {turn['speaker']}:")
            print(f"  Time: {timedelta(seconds=turn['start_time'])} - {timedelta(seconds=turn['end_time'])}")
            print(f"  Duration: {turn['duration']:.2f}s ({turn['segment_count']} segments)")
            print(f"  Text: \"{turn['text'][:80]}{'...' if len(turn['text']) > 80 else ''}\"")
        
        print("\n" + "="*60)
        print("GAPS BETWEEN SPEAKER TURNS")
        print("="*60)
        
        for i in range(1, len(speaker_turns)):
            prev_turn = speaker_turns[i-1]
            curr_turn = speaker_turns[i]
            
            gap_duration = curr_turn['start_time'] - prev_turn['end_time']
            gap_ms = gap_duration * 1000
            
            gap_info = {
                'gap_number': i,
                'prev_speaker': prev_turn['speaker'],
                'curr_speaker': curr_turn['speaker'],
                'gap_seconds': gap_duration,
                'gap_milliseconds': gap_ms,
                'prev_text': prev_turn['text'],
                'curr_text': curr_turn['text']
            }
            gaps.append(gap_info)
            
            print(f"Gap {i}: {gap_duration:.3f} seconds ({gap_ms:.0f} ms)")
            print(f"  From {prev_turn['speaker']}: \"{prev_turn['text'][:50]}...\"")
            print(f"  To   {curr_turn['speaker']}: \"{curr_turn['text'][:50]}...\"")
            print()
        
        return gaps
    
    def save_voice_based_transcript(self, speaker_turns):
        """Save voice-based transcript to file"""
        base_filename = os.path.splitext(os.path.basename(self.audio_file_path))[0]
        transcript_file = f"{base_filename}_voice_based_transcript.txt"
        
        with open(transcript_file, 'w', encoding='utf-8') as f:
            f.write("Voice-Based Speaker Analysis Transcript:\n")
            f.write("="*50 + "\n\n")
            
            for i, turn in enumerate(speaker_turns):
                start_formatted = str(timedelta(seconds=turn['start_time']))
                end_formatted = str(timedelta(seconds=turn['end_time']))
                
                f.write(f"[{i+1}] {start_formatted} - {end_formatted} | {turn['speaker']}\n")
                f.write(f"Duration: {turn['duration']:.2f} seconds ({turn['segment_count']} segments)\n")
                f.write(f"Text: {turn['text']}\n")
                f.write("-" * 50 + "\n\n")
        
        print(f"📄 Voice-based transcript saved to: {transcript_file}")
        return transcript_file
    
    def run_voice_analysis(self, model_size="base", n_speakers=2):
        """Run complete voice-based analysis"""
        print("Starting voice-based speaker analysis...")
        print("="*60)
        
        # Load audio
        if not self.load_audio():
            return None
        
        # Transcribe
        if not self.transcribe_with_whisper(model_size):
            return None
        
        # Analyze speakers by voice
        speaker_segments = self.analyze_speakers_by_voice(n_speakers)
        if not speaker_segments:
            return None
        
        # Group consecutive segments from same speaker
        speaker_turns = self.group_consecutive_speaker_segments(speaker_segments)
        
        # Identify agent vs customer based on content patterns
        speaker_turns = self.identify_agent_vs_customer(speaker_turns)
        
        # Calculate gaps
        gaps = self.calculate_speaker_turn_gaps(speaker_turns)
        
        # Save transcript
        self.save_voice_based_transcript(speaker_turns)
        
        print("\n" + "="*60)
        print("VOICE-BASED ANALYSIS COMPLETE!")
        print(f"Identified {len(speaker_turns)} speaker turns with {len(gaps)} gaps")
        print("="*60)
        
        return speaker_turns, gaps


def main():
    if len(sys.argv) < 3:
        print("Usage: python voice_analyzer.py --audio-path <file> [--speakers 2] [--model base]")
        sys.exit(1)
    
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--audio-path', required=True)
    parser.add_argument('--speakers', type=int, default=2, help='Number of speakers (default: 2)')
    parser.add_argument('--model', default='base')
    
    args = parser.parse_args()
    
    if not os.path.exists(args.audio_path):
        print(f"Error: File not found: {args.audio_path}")
        sys.exit(1)
    
    analyzer = VoiceBasedSpeakerAnalyzer(args.audio_path)
    analyzer.run_voice_analysis(args.model, args.speakers)


if __name__ == "__main__":
    main()
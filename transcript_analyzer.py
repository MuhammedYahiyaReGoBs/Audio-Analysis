#!/usr/bin/env python3
"""
Voice-Based Speaker Analysis
Uses audio features and clustering to identify different speakers
"""

import os
import numpy as np
import librosa
from datetime import timedelta
from sklearn.cluster import KMeans
from sklearn.preprocessing import StandardScaler
import whisper

class VoiceBasedSpeakerAnalyzer:
    def __init__(self, audio_file_path, tenant_id=None, call_id=None):
        self.audio_file_path = audio_file_path
        self.tenant_id = tenant_id
        self.call_id = call_id
        self.audio_data = None
        self.sample_rate = None
        self.transcript_segments = None
        
        # Update base output folder
        base_output_dir = "output"
        if self.tenant_id and self.call_id:
            self.output_dir = os.path.join(base_output_dir, self.tenant_id, self.call_id)
        else:
            self.output_dir = os.path.join(base_output_dir, os.path.splitext(os.path.basename(audio_file_path))[0])
        os.makedirs(self.output_dir, exist_ok=True)
        
    def load_audio(self):
        """Load audio file"""
        try:
            self.audio_data, self.sample_rate = librosa.load(
                self.audio_file_path, 
                sr=16000,
                mono=True
            )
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
            return result['segments']
        except Exception as e:
            print(f"Transcription error: {e}")
            return None
    
    def extract_voice_features_for_segment(self, start_time, end_time):
        """Extract voice features from audio segment"""
        try:
            start_sample = int(start_time * self.sample_rate)
            end_sample = int(end_time * self.sample_rate)
            audio_segment = self.audio_data[start_sample:end_sample]
            if len(audio_segment) < 1000:
                return None
            
            features = []
            
            # Fundamental frequency
            f0 = librosa.yin(audio_segment, fmin=50, fmax=400, sr=self.sample_rate)
            f0_clean = f0[f0 > 0]
            if len(f0_clean) > 0:
                features.extend([np.mean(f0_clean), np.std(f0_clean), np.median(f0_clean)])
            else:
                features.extend([0, 0, 0])
            
            # Spectral features
            spectral_centroids = librosa.feature.spectral_centroid(y=audio_segment, sr=self.sample_rate)[0]
            spectral_rolloff = librosa.feature.spectral_rolloff(y=audio_segment, sr=self.sample_rate)[0]
            mfccs = librosa.feature.mfcc(y=audio_segment, sr=self.sample_rate, n_mfcc=13)
            features.extend([
                np.mean(spectral_centroids),
                np.mean(spectral_rolloff),
                np.mean(mfccs[0]),
                np.mean(mfccs[1]),
                np.mean(mfccs[2])
            ])
            
            # Energy
            rms_energy = librosa.feature.rms(y=audio_segment)[0]
            features.append(np.mean(rms_energy))
            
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
        features_list = []
        valid_segments = []
        
        for i, segment in enumerate(self.transcript_segments):
            start_time, end_time = segment['start'], segment['end']
            if end_time - start_time >= 0.5:
                features = self.extract_voice_features_for_segment(start_time, end_time)
                if features is not None and not np.any(np.isnan(features)):
                    features_list.append(features)
                    valid_segments.append(segment)
        
        # Normalize and cluster
        features_array = np.array(features_list)
        normalized_features = StandardScaler().fit_transform(features_array)
        print(f"Clustering {len(features_list)} segments into {n_speakers} speakers...")
        kmeans = KMeans(n_clusters=n_speakers, random_state=42, n_init=10)
        speaker_labels = kmeans.fit_predict(normalized_features)
        
        speaker_segments = []
        for i, (segment, speaker_id) in enumerate(zip(valid_segments, speaker_labels)):
            speaker_name = f"Speaker_{chr(65+speaker_id)}"
            speaker_segments.append({
                'segment_id': segment.get('id', i),
                'speaker': speaker_name,
                'start_time': segment['start'],
                'end_time': segment['end'],
                'duration': segment['end'] - segment['start'],
                'text': segment['text'].strip(),
                'start_formatted': str(timedelta(seconds=segment['start'])),
                'end_formatted': str(timedelta(seconds=segment['end']))
            })
        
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
            gap = current_seg['start_time'] - current_turn['end_time']
            if current_seg['speaker'] == current_turn['speaker'] and gap < 1.0:
                current_turn['text_parts'].append(current_seg['text'])
                current_turn['end_time'] = current_seg['end_time']
                current_turn['segment_count'] += 1
            else:
                current_turn['text'] = ' '.join(current_turn['text_parts']).strip()
                current_turn['duration'] = current_turn['end_time'] - current_turn['start_time']
                grouped_turns.append(current_turn)
                current_turn = {
                    'speaker': current_seg['speaker'],
                    'start_time': current_seg['start_time'],
                    'end_time': current_seg['end_time'],
                    'text_parts': [current_seg['text']],
                    'segment_count': 1
                }
        current_turn['text'] = ' '.join(current_turn['text_parts']).strip()
        current_turn['duration'] = current_turn['end_time'] - current_turn['start_time']
        grouped_turns.append(current_turn)
        return grouped_turns
    
    def identify_agent_vs_customer(self, speaker_turns):
        """Identify agent based on patterns"""
        import re
        agent_patterns = [
            r"hi,?\s*this\s+is\s+\w+\s+from",
            r"hello,?\s*this\s+is\s+\w+\s+from",
            r"good\s+(morning|afternoon|evening),?\s*this\s+is\s+\w+",
            r"my\s+name\s+is\s+\w+.*from",
            r"calling\s+from",
            r"representing",
            r"insurancemarket",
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
            r"dirums",
            r"coverage",
            r"policy|policies",
            r"I'm\s+calling\s+about",
            r"alfred",
            r"800\s+alfred"
        ]
        speaker_scores = {}
        for turn in speaker_turns:
            speaker, text = turn['speaker'], turn['text'].lower()
            if speaker not in speaker_scores:
                speaker_scores[speaker] = 0
            for pattern in agent_patterns:
                if re.search(pattern, text):
                    speaker_scores[speaker] += 1
            if len(text.split()) > 50:
                speaker_scores[speaker] += 0.5
            if any(phrase in text for phrase in ['certainly','absolutely','of course','let me check']):
                speaker_scores[speaker] += 0.3
        agent_speaker = max(speaker_scores, key=speaker_scores.get) if speaker_scores else (speaker_turns[0]['speaker'] if speaker_turns else None)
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
    
    def save_voice_based_transcript(self, speaker_turns):
        """Save transcript in same folder as audio"""
        base_filename = os.path.splitext(os.path.basename(self.audio_file_path))[0]
        folder = os.path.dirname(self.audio_file_path)
        transcript_file = os.path.join(folder, f"{base_filename}_voice_based_transcript.txt")
        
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
        """Run complete voice analysis"""
        if not self.load_audio(): return None
        if not self.transcribe_with_whisper(model_size): return None
        speaker_segments = self.analyze_speakers_by_voice(n_speakers)
        if not speaker_segments: return None
        speaker_turns = self.group_consecutive_speaker_segments(speaker_segments)
        speaker_turns = self.identify_agent_vs_customer(speaker_turns)
        self.save_voice_based_transcript(speaker_turns)
        return speaker_turns

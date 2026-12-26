import { CloseOutlined, StopFilled } from '@ant-design/icons';
import { Button, Spin } from 'antd';
import { useEffect, useRef } from 'react';
import type { useVoiceRecorder } from '../../../hooks/useVoiceRecorder';

const BAR_COUNT = 72;

function Waveform({ stream }: { stream: MediaStream | null }) {
	const bars = useRef<(HTMLSpanElement | null)[]>([]);

	useEffect(() => {
		if (!stream || typeof AudioContext === 'undefined') return;
		let context: AudioContext;
		try {
			context = new AudioContext();
		} catch {
			return;
		}
		const analyser = context.createAnalyser();
		analyser.fftSize = 256;
		const source = context.createMediaStreamSource(stream);
		source.connect(analyser);
		void context.resume().catch(() => {});

		const samples = new Float32Array(analyser.fftSize);
		const levels = Array<number>(BAR_COUNT).fill(0);
		let frame = 0;
		let lastSample = 0;

		function draw(now: number) {
			if (now - lastSample >= 45) {
				lastSample = now;
				analyser.getFloatTimeDomainData(samples);
				let sumOfSquares = 0;
				for (const sample of samples) sumOfSquares += sample * sample;
				const rms = Math.sqrt(sumOfSquares / samples.length);
				levels.shift();
				levels.push(Math.min(1, Math.max(0, (rms - 0.008) * 8)));
				bars.current.forEach((bar, index) => {
					if (bar) bar.style.height = `${3 + levels[index] * 35}px`;
				});
			}
			frame = requestAnimationFrame(draw);
		}

		frame = requestAnimationFrame(draw);
		return () => {
			cancelAnimationFrame(frame);
			source.disconnect();
			void context.close();
		};
	}, [stream]);

	return (
		<div className="voice-waveform" aria-hidden="true">
			{Array.from({ length: BAR_COUNT }, (_, index) => (
				<span key={index} ref={(element) => { bars.current[index] = element; }} />
			))}
		</div>
	);
}

export default function VoiceRecordingBar({ voice }: { voice: ReturnType<typeof useVoiceRecorder> }) {
	const isRecording = voice.status === 'recording';

	return (
		<div className="voice-recording-bar" role="group" aria-label="Voice recording controls">
			<Button shape="circle" className="voice-round-button" aria-label="Cancel recording"
				title="Cancel recording" icon={<CloseOutlined />} onClick={voice.cancel} />
			{isRecording ? <Waveform stream={voice.mediaStream} /> : (
				<div className="voice-recording-progress" aria-hidden="true"><Spin size="small" /></div>
			)}
			{isRecording && (
				<Button autoFocus type="primary" shape="circle" className="voice-round-button"
					aria-label="Stop recording and review transcript" title="Stop recording and review transcript"
					icon={<StopFilled />} onClick={voice.stop} />
			)}
		</div>
	);
}

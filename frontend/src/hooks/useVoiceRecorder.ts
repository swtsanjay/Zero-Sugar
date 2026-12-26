import { isAxiosError } from 'axios';
import { useEffect, useRef, useState } from 'react';
import { apiClient } from '../api/client';

type RecordingStatus = 'idle' | 'requesting' | 'recording' | 'transcribing';
export type VoiceLanguage = 'auto' | 'en' | 'hi';
type Recording = {
	controller: AbortController
	recorder?: MediaRecorder
	stream?: MediaStream
	timer?: ReturnType<typeof setTimeout>
};

const audioTypes = ['audio/webm;codecs=opus', 'audio/ogg;codecs=opus', 'audio/mp4'];

function releaseRecording(recording: Recording | null) {
	recording?.controller.abort();
	clearTimeout(recording?.timer);
	if (recording?.recorder?.state === 'recording') recording.recorder.stop();
	recording?.stream?.getTracks().forEach((track) => track.stop());
}

export function useVoiceRecorder(scope: string | null, onTranscript: (text: string) => void) {
	const active = useRef<Recording | null>(null);
	const [status, setStatus] = useState<RecordingStatus>('idle');
	const [language, setLanguage] = useState<VoiceLanguage>('auto');
	const [error, setError] = useState<string | null>(null);
	const [mediaStream, setMediaStream] = useState<MediaStream | null>(null);

	useEffect(() => {
		setStatus('idle');
		setError(null);
		setMediaStream(null);
		return () => {
			const recording = active.current;
			active.current = null;
			releaseRecording(recording);
		};
	}, [scope]);

	async function start() {
		if (active.current) return;
		setError(null);
		if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
			setError('Microphone recording requires a supported browser on HTTPS or localhost.');
			return;
		}

		const recording: Recording = { controller: new AbortController() };
		active.current = recording;
		setStatus('requesting');
		try {
			const stream = await navigator.mediaDevices.getUserMedia({
				audio: { echoCancellation: true, noiseSuppression: true, autoGainControl: true },
			});
			if (active.current !== recording) {
				stream.getTracks().forEach((track) => track.stop());
				return;
			}
			recording.stream = stream;
			const mimeType = audioTypes.find((type) => MediaRecorder.isTypeSupported(type));
			const recorder = new MediaRecorder(stream, { mimeType, audioBitsPerSecond: 96_000 });
			recording.recorder = recorder;
			const chunks: Blob[] = [];
			recorder.ondataavailable = ({ data }) => {
				if (data.size) chunks.push(data);
			};
			recorder.onerror = () => {
				if (active.current !== recording) return;
				active.current = null;
				clearTimeout(recording.timer);
				stream.getTracks().forEach((track) => track.stop());
				setMediaStream(null);
				setStatus('idle');
				setError('The microphone stopped recording. Try again.');
			};
			recorder.onstop = async () => {
				clearTimeout(recording.timer);
				stream.getTracks().forEach((track) => track.stop());
				if (active.current !== recording) return;
				setMediaStream(null);
				setStatus('transcribing');
				try {
					const type = recorder.mimeType || chunks[0]?.type;
					const blob = new Blob(chunks, { type });
					if (!blob.size) throw new Error('No audio was recorded.');
					const response = await apiClient.post<{ text: string }>('/voice/transcribe', blob, {
						params: { language },
						headers: { 'Content-Type': blob.type },
						signal: recording.controller.signal,
						timeout: 85_000,
					});
					if (active.current !== recording) return;
					const text = response.data.text.trim();
					if (!text) throw new Error('No speech was detected. Try recording again.');
					onTranscript(text);
				} catch (problem) {
					if (active.current === recording) {
						const message = isAxiosError(problem)
							? problem.response?.data?.message ?? 'Could not transcribe the recording.'
							: problem instanceof Error ? problem.message : 'Could not transcribe the recording.';
						setError(message);
					}
				} finally {
					if (active.current === recording) {
						active.current = null;
						setStatus('idle');
					}
				}
			};
			recorder.start();
			recording.timer = setTimeout(() => {
				if (recorder.state === 'recording') recorder.stop();
			}, 30_000);
			setMediaStream(stream);
			setStatus('recording');
		} catch {
			if (active.current === recording) {
				active.current = null;
				recording.stream?.getTracks().forEach((track) => track.stop());
				setStatus('idle');
				setError('Could not access the microphone. Check your browser permissions.');
			}
		}
	}

	function stop() {
		const recorder = active.current?.recorder;
		if (recorder?.state === 'recording') recorder.stop();
	}

	function cancel() {
		const recording = active.current;
		active.current = null;
		releaseRecording(recording);
		setMediaStream(null);
		setStatus('idle');
		setError(null);
	}

	return { status, error, language, setLanguage, mediaStream, start, stop, cancel, dismissError: () => setError(null) };
}

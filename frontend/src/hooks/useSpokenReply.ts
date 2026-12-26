import { useCallback, useEffect, useRef, useState } from 'react';
import type { ChatMessage } from '../types/message';

export function useSpokenReply(scope: string | null) {
	const playback = useRef<SpeechSynthesisUtterance | null>(null);
	const playbackScope = useRef<string | null>(null);
	const [speakingMessageId, setSpeakingMessageId] = useState<string | null>(null);
	const [error, setError] = useState<string | null>(null);

	const stop = useCallback(() => {
		if (playback.current) {
			playback.current = null;
			window.speechSynthesis.cancel();
		}
		setSpeakingMessageId(null);
	}, []);

	useEffect(() => {
		if (playbackScope.current === scope) return;
		setError(null);
		stop();
	}, [scope, stop]);
	useEffect(() => stop, [stop]);

	function speak({ id, content, conversation_id }: Pick<ChatMessage, 'id' | 'content' | 'conversation_id'>) {
		const text = content.replace(/```[\s\S]*?```/g, ' Code block available in chat. ')
			.replace(/\[([^\]]+)\]\([^)]+\)/g, '$1').replace(/[*#`]/g, '').trim();
		if (!text) return;
		playbackScope.current = conversation_id;
		setError(null);
		stop();
		const synthesis = window.speechSynthesis;
		const voices = synthesis?.getVoices().filter((voice) => voice.localService) ?? [];
		const isHindi = /[\u0900-\u097f]/u.test(text);
		const localVoice = isHindi
			? voices.find((voice) => /^hi(?:[-_]|$)/i.test(voice.lang))
			: voices.find((voice) => voice.lang === navigator.language)
				?? voices.find((voice) => voice.lang.split('-')[0] === navigator.language.split('-')[0])
				?? voices.find((voice) => voice.default)
				?? voices[0];
		if (!localVoice) {
			setError(isHindi
				? 'No local Hindi voice is available in this browser. Install a Hindi system voice, then try the speaker icon again.'
				: 'No local speech voice is available in this browser.');
			return;
		}
		const voice = localVoice;

		// Short utterances keep playback responsive and avoid long-utterance limits.
		const chunks = text.match(/\S.{0,199}(?:\s|$)|\S{1,200}/gs) ?? [];
		function playNext() {
			const chunk = chunks.shift();
			if (!chunk) {
				playback.current = null;
				setSpeakingMessageId(null);
				return;
			}
			const utterance = new SpeechSynthesisUtterance(chunk);
			utterance.voice = voice;
			utterance.lang = voice.lang;
			utterance.onend = () => {
				if (playback.current === utterance) playNext();
			};
			utterance.onerror = () => {
				if (playback.current !== utterance) return;
				playback.current = null;
				setSpeakingMessageId(null);
				setError('Could not read the reply aloud. Use the speaker icon to retry.');
			};
			playback.current = utterance;
			synthesis.speak(utterance);
		}
		setSpeakingMessageId(id);
		playNext();
	}

	return { speakingMessageId, error, speak, stop, dismissError: () => setError(null) };
}

import { ArrowUpOutlined, AudioOutlined, RobotOutlined, SendOutlined, StopOutlined } from '@ant-design/icons';
import { Alert, Button, Input, Select, Space, Switch, Typography } from 'antd';
import type { InputRef } from 'antd';
import { useEffect, useRef } from 'react';
import type { useVoiceRecorder, VoiceLanguage } from '../../../hooks/useVoiceRecorder';
import type { useSpokenReply } from '../../../hooks/useSpokenReply';
import VoiceRecordingBar from './VoiceRecordingBar';

const { Text } = Typography;

export type VoiceComposerProps = {
	voice: ReturnType<typeof useVoiceRecorder>
	voiceDraft: boolean
	spokenReply: ReturnType<typeof useSpokenReply>
}

type MessageComposerProps = VoiceComposerProps & {
	value: string
	isSending: boolean
	error: string | null
	model: string
	think: boolean | null
	isThinkLoading: boolean
	onThinkChange: (value: boolean) => void
	models: string[]
	isModelsLoading: boolean
	hasModelsError: boolean
	onChange: (value: string) => void
	onModelChange: (value: string) => void
	onSend: () => void
	onStop: () => void
	onDismissError: () => void
}

export default function MessageComposer({ value, isSending, error, model, think, isThinkLoading, onThinkChange, models, isModelsLoading, hasModelsError, onChange, onModelChange, onSend, onStop, onDismissError, voice, voiceDraft, spokenReply }: MessageComposerProps) {
	const isVoiceBusy = voice.status !== 'idle';
	const inputRef = useRef<InputRef>(null);
	const voiceError = voice.error || spokenReply.error;
	const hint = {
		requesting: 'Waiting for microphone access…',
		recording: 'Recording · Stop to review your transcript',
		transcribing: 'Transcribing locally…',
		idle: voiceDraft ? 'Review and edit your transcript before sending.' : 'Press Enter to send',
	}[voice.status];

	useEffect(() => {
		if (voiceDraft && !isVoiceBusy && !isSending) inputRef.current?.focus({ cursor: 'end' });
	}, [voiceDraft, isVoiceBusy, isSending]);

	return (
		<footer className="message-composer z-10 mx-auto w-full max-w-3xl shrink-0 p-4 sm:p-6">
			{error ? <Alert className="mb-3" type="error" showIcon message={error} closable onClose={onDismissError} /> : null}
			{voiceError && <Alert className="mb-3" type="warning" showIcon message={voiceError} closable onClose={() => {
				voice.dismissError();
				spokenReply.dismissError();
			}} />}
			{!isVoiceBusy && <div className="mb-2 flex flex-wrap items-center gap-2">
				<RobotOutlined className="text-slate-400" />
				<Select
					value={model || undefined}
					loading={isModelsLoading}
					disabled={isSending || isModelsLoading || hasModelsError}
					placeholder={hasModelsError ? 'Models unavailable' : 'Select a model'}
					options={models.map((availableModel) => ({ label: availableModel, value: availableModel }))}
					onChange={onModelChange}
					className="min-w-44"
					aria-label="AI model"
				/>
				<div className="ml-2 flex items-center gap-2">
					<Text>Think{think === null && !isThinkLoading ? ' (model default)' : ''}</Text>
					<Switch
						aria-label="Think"
						checked={think ?? true}
						loading={isThinkLoading}
						disabled={isSending || isThinkLoading}
						onChange={onThinkChange}
					/>
				</div>
				<Select<VoiceLanguage>
					aria-label="Voice input language"
					value={voice.language}
					disabled={isSending}
					onChange={voice.setLanguage}
					options={[
						{ value: 'auto', label: 'Voice: Auto' },
						{ value: 'en', label: 'Voice: English' },
						{ value: 'hi', label: 'Voice: हिंदी' },
					]}
				/>
			</div>}
			{isVoiceBusy ? <VoiceRecordingBar voice={voice} /> : <Input
				ref={inputRef}
				value={value}
				onChange={(event) => onChange(event.target.value)}
				onPressEnter={onSend}
				disabled={isSending || !model}
				size="large"
				placeholder="Message Zero Sugar"
				suffix={isSending ? (
					<Button danger type="primary" shape="circle" aria-label="Stop generating" onClick={onStop} icon={<StopOutlined />} />
				) : (
					<Space size={4}>
						<Button
							type="text" shape="circle"
							aria-label="Start voice recording"
							title="Start voice recording"
							icon={<AudioOutlined />}
							onClick={() => {
								spokenReply.stop();
								void voice.start();
							}}
						/>
						<Button type="primary" shape="circle" aria-label="Send message" disabled={!value.trim() || !model} onClick={onSend} icon={voiceDraft ? <ArrowUpOutlined /> : <SendOutlined />} />
					</Space>
				)}
				className={`!py-3${voiceDraft ? ' !rounded-full !px-4' : ''}`}
			/>}
			<Text role="status" type="secondary" className="mt-2 block text-center text-xs">
				{isSending ? 'Click stop to end generation' : hint}
			</Text>
		</footer>
	);
}

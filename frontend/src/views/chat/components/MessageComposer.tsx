import { ArrowUpOutlined, AudioOutlined, CloseOutlined, FilePdfOutlined, PaperClipOutlined, PictureOutlined, RobotOutlined, SendOutlined, StopOutlined } from '@ant-design/icons';
import { Alert, Button, Progress, Select, Space, Spin, Switch, Tooltip, Typography } from 'antd';
import { useRef } from 'react';
import type { useConversationPdf } from '../../../hooks/api/useConversationPdf';
import type { useVoiceRecorder, VoiceLanguage } from '../../../hooks/useVoiceRecorder';
import type { useSpokenReply } from '../../../hooks/useSpokenReply';
import { IMAGE_ACCEPT, IMAGE_CHAT_MODEL } from '../../../api/image.api';
import type { useImageDraft } from '../../../hooks/useImageDraft';
import MarkdownComposer from './MarkdownComposer';
import VoiceRecordingBar from './VoiceRecordingBar';

const { Text } = Typography;

export type VoiceComposerProps = {
	voice: ReturnType<typeof useVoiceRecorder>
	voiceDraft: boolean
	spokenReply: ReturnType<typeof useSpokenReply>
}

export type ImageComposerProps = {
	image: ReturnType<typeof useImageDraft>
}

type MessageComposerProps = VoiceComposerProps & ImageComposerProps & {
	conversationId: string | null
	pdf: ReturnType<typeof useConversationPdf>
	onOpenPdf: () => void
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

export default function MessageComposer({ conversationId, pdf, image, onOpenPdf, value, isSending, error, model, think, isThinkLoading, onThinkChange, models, isModelsLoading, hasModelsError, onChange, onModelChange, onSend, onStop, onDismissError, voice, voiceDraft, spokenReply }: MessageComposerProps) {
	const isVoiceBusy = voice.status !== 'idle';
	const imageInput = useRef<HTMLInputElement>(null);
	const draft = image.draft;
	const needsVisionModel = Boolean(draft) && model !== IMAGE_CHAT_MODEL;
	const imageBlocksSend = Boolean(draft && (!draft.id || needsVisionModel));
	const pdfInput = useRef<HTMLInputElement>(null);
	const attachment = pdf.attachment.data;
	const attachHint = !conversationId ? 'Send a message to start a conversation before attaching a PDF'
		: attachment ? 'This conversation already has a PDF'
		: 'Attach a PDF';
	const voiceError = voice.error || spokenReply.error;
	const hint = {
		requesting: 'Waiting for microphone access…',
		recording: 'Recording · Stop to review your transcript',
		transcribing: 'Transcribing locally…',
		idle: voiceDraft ? 'Review and edit your transcript before sending.' : 'Enter to send · Shift+Enter for a new line',
	}[voice.status];

	return (
		<footer className="message-composer z-10 mx-auto w-full max-w-3xl shrink-0 p-4 sm:p-6">
			{error ? <Alert className="mb-3" type="error" showIcon message={error} closable onClose={onDismissError} /> : null}
			{voiceError && <Alert className="mb-3" type="warning" showIcon message={voiceError} closable onClose={() => {
				voice.dismissError();
				spokenReply.dismissError();
			}} />}
			{pdf.error && <Alert className="mb-3" type="error" showIcon message={pdf.error} closable onClose={pdf.dismissError} />}
			{conversationId && pdf.attachment.isError && !attachment && (
				<Alert className="mb-3" type="warning" showIcon message="Could not check the PDF attachment"
					action={<Button size="small" onClick={() => { void pdf.attachment.refetch(); }}>Retry</Button>} />
			)}
			{attachment && (
				<div className="mb-2 flex w-fit max-w-full items-center gap-2 rounded-lg border border-current/15 px-3 py-2">
					<FilePdfOutlined aria-hidden="true" />
					<Button type="link" size="small" className="!min-w-0 !px-0" onClick={onOpenPdf}
						aria-label={`Open PDF ${attachment.filename}`}>
						<span className="block truncate" title={attachment.filename}>{attachment.filename}</span>
					</Button>
					<Text type="secondary" className="shrink-0 text-xs">
						{attachment.page_count} {attachment.page_count === 1 ? 'page' : 'pages'}
					</Text>
				</div>
			)}
			{pdf.uploading && (
				<div className="mb-2 max-w-md rounded-lg border border-current/15 px-3 py-2">
					<Text role="status" className="block truncate">
						{pdf.uploading.percent === 100 ? 'Extracting text and running OCR as needed' : 'Uploading PDF'}
						{' · '}{pdf.uploading.filename}
					</Text>
					{pdf.uploading.percent !== null && pdf.uploading.percent < 100 ? (
						<Progress percent={pdf.uploading.percent} size="small" />
					) : <Spin size="small" className="mt-2" />}
				</div>
			)}
			{image.error && <Alert className="mb-3" type="error" showIcon message={image.error} closable onClose={image.dismissError} />}
			{draft && (
				<div className="mb-2 flex max-w-md items-center gap-3 rounded-lg border border-current/15 p-2">
					<img src={draft.preview} alt="Image preview" className="h-14 w-14 shrink-0 rounded-md object-cover" />
					<div className="min-w-0 flex-1">
						<Text className="block truncate" title={draft.filename}>{draft.filename}</Text>
						{!draft.id && (
							<div role="status">
								<Text type="secondary">{draft.percent === 100 ? 'Preparing image…' : 'Uploading image…'}</Text>
								{draft.percent !== null && draft.percent < 100 && <Progress percent={draft.percent} size="small" />}
							</div>
						)}
						{needsVisionModel && (
							models.includes(IMAGE_CHAT_MODEL)
								? <Button type="link" size="small" className="!px-0" disabled={isSending}
									onClick={() => onModelChange(IMAGE_CHAT_MODEL)}>Switch to {IMAGE_CHAT_MODEL}</Button>
								: <Text type="secondary">Images require {IMAGE_CHAT_MODEL}.</Text>
						)}
					</div>
					<Button type="text" aria-label="Remove image" title="Remove image" icon={<CloseOutlined />}
						disabled={isSending} onClick={image.remove} />
				</div>
			)}
			<input ref={imageInput} type="file" accept={IMAGE_ACCEPT} hidden
				onChange={(event) => {
					const file = event.currentTarget.files?.[0];
					event.currentTarget.value = '';
					if (file) void image.selectFile(file);
				}} />
			<input ref={pdfInput} type="file" accept=".pdf,application/pdf" hidden
				onChange={(event) => {
					const file = event.currentTarget.files?.[0];
					event.currentTarget.value = '';
					if (file) pdf.selectFile(file);
				}} />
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
			{isVoiceBusy ? <VoiceRecordingBar voice={voice} /> : (
				<MarkdownComposer value={value} disabled={isSending || !model} focusDraft={voiceDraft}
					onChange={onChange} onSend={onSend} onImageFile={image.selectFile}>
					{isSending ? (
							<Button danger type="primary" shape="circle" aria-label="Stop generating" onClick={onStop} icon={<StopOutlined />} />
						) : (
							<Space size={4}>
								<Tooltip title="Attach an image">
									<span>
										<Button type="text" shape="circle" aria-label="Attach an image" icon={<PictureOutlined />}
											disabled={Boolean(draft)} onClick={() => imageInput.current?.click()} />
									</span>
								</Tooltip>
								<Tooltip title={attachHint}>
									<span>
										<Button type="text" shape="circle" aria-label="Attach a PDF" icon={<PaperClipOutlined />}
											disabled={!conversationId || pdf.attachment.isLoading || Boolean(attachment) || pdf.busy}
											onClick={() => pdfInput.current?.click()} />
									</span>
								</Tooltip>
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
								<Button type="primary" shape="circle" aria-label="Send message" disabled={!value.trim() || !model || imageBlocksSend} onClick={onSend} icon={voiceDraft ? <ArrowUpOutlined /> : <SendOutlined />} />
							</Space>
						)}
				</MarkdownComposer>
			)}
			<Text role="status" type="secondary" className="mt-2 block text-center text-xs">
				{isSending ? 'Click stop to end generation' : hint}
			</Text>
		</footer>
	);
}

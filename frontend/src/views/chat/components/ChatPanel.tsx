import { MessageOutlined } from '@ant-design/icons';
import { Alert, Button, Layout, Spin, Typography } from 'antd';
import { useEffect, useLayoutEffect, useRef, useState } from 'react';
import { useConversationPdf } from '../../../hooks/api/useConversationPdf';
import type { CommandProposal, ChatMessage, StreamToolActivity } from '../../../types/message';
import ChatExport from './ChatExport';
import GmailConnection from './GmailConnection';
import CommandApproval from './CommandApproval';
import AssistantMessageBubble from './AssistantMessageBubble';
import MessageComposer, { type ImageComposerProps, type VoiceComposerProps } from './MessageComposer';
import PdfViewer from './PdfViewer';
import UserMessageBubble from './UserMessageBubble';

const { Content } = Layout;
const { Title, Text } = Typography;

type ChatPanelProps = VoiceComposerProps & ImageComposerProps & {
	sentImages: Record<string, string>
	conversationId: string | null
	messages: ChatMessage[]
	proposals: CommandProposal[]
	toolActivity: Record<string, StreamToolActivity[]>
	content: string
	model: string
	think: boolean | null
	isThinkLoading: boolean
	onThinkChange: (value: boolean) => void
	models: string[]
	isModelsLoading: boolean
	hasModelsError: boolean
	isSending: boolean
	regeneratingMessageId: string | null
	isHistoryLoading: boolean
	isLoadingOlder: boolean
	hasOlderMessages: boolean
	hasHistoryError: boolean
	sendError: string | null
	onContentChange: (value: string) => void
	onModelChange: (value: string) => void
	onSend: () => void
	onStop: () => void
	onRegenerate: (messageId: string) => void
	onRetryHistory: () => void
	onLoadOlder: () => void
	onDismissSendError: () => void
}

export default function ChatPanel(props: ChatPanelProps) {
	const { conversationId, messages } = props;
	const pdf = useConversationPdf(conversationId);
	const attachment = pdf.attachment.data;
	const [pdfPreview, setPdfPreview] = useState<{ conversationId: string; page: number } | null>(null);

	useEffect(() => {
		setPdfPreview(null);
	}, [conversationId]);

	function openPdf(page = 1) {
		if (attachment && page >= 1 && page <= attachment.page_count) {
			setPdfPreview({ conversationId: attachment.conversation_id, page });
		}
	}
	const centerVoice = !messages.length && !props.isHistoryLoading && !props.hasHistoryError
		&& (props.voice.status !== 'idle' || props.voiceDraft);
	const scrollContainerRef = useRef<HTMLElement>(null);
	const previousLastMessageIdRef = useRef<string | null>(null);
	const previousLastContentLengthRef = useRef(0);
	const previousLastToolCountRef = useRef(0);
	const previousScrollHeightRef = useRef<number | null>(null);
	const wasLoadingOlderRef = useRef(false);
	const shouldFollowStreamRef = useRef(true);

	useLayoutEffect(() => {
		const container = scrollContainerRef.current;
		if (!container) return;

		if (wasLoadingOlderRef.current && !props.isLoadingOlder && previousScrollHeightRef.current !== null) {
			container.scrollTop += container.scrollHeight - previousScrollHeightRef.current;
			previousScrollHeightRef.current = null;
		}

		const lastMessageId = messages[messages.length - 1]?.id ?? null;
		const lastMessageContentLength = messages[messages.length - 1]?.content.length ?? 0;
		const lastToolCount = lastMessageId ? props.toolActivity[lastMessageId]?.length ?? 0 : 0;
		if (lastMessageId && lastMessageId !== previousLastMessageIdRef.current && shouldFollowStreamRef.current) {
			container.scrollTo({ top: container.scrollHeight, behavior: previousLastMessageIdRef.current ? 'smooth' : 'auto' });
		} else if (
			lastMessageId
			&& (lastMessageContentLength > previousLastContentLengthRef.current
				|| lastToolCount > previousLastToolCountRef.current)
			&& shouldFollowStreamRef.current
		) {
			container.scrollTop = container.scrollHeight;
		}

		previousLastMessageIdRef.current = lastMessageId;
		previousLastContentLengthRef.current = lastMessageContentLength;
		previousLastToolCountRef.current = lastToolCount;
		wasLoadingOlderRef.current = props.isLoadingOlder;
	}, [messages, props.isLoadingOlder, props.toolActivity]);

	const handleScroll = () => {
		const container = scrollContainerRef.current;
		if (!container) return;

		const distanceFromBottom = container.scrollHeight - container.scrollTop - container.clientHeight;
		shouldFollowStreamRef.current = distanceFromBottom < 24;

		if (container.scrollTop > 80 || !props.hasOlderMessages || props.isLoadingOlder) return;

		previousScrollHeightRef.current = container.scrollHeight;
		wasLoadingOlderRef.current = true;
		props.onLoadOlder();
	};

	return (
		<Content className={`chat-content flex h-full min-h-0 flex-col ${centerVoice ? 'justify-center overflow-y-auto' : 'overflow-hidden'}`}>
			<div className="mx-auto flex w-full max-w-3xl shrink-0 items-start justify-end gap-2 px-4 pt-3 sm:px-6">
				<GmailConnection />
				{conversationId && (
					<ChatExport key={conversationId} conversationId={conversationId}
						disabled={props.isSending || props.isHistoryLoading || !messages.length} />
				)}
			</div>
			<main ref={scrollContainerRef} onScroll={handleScroll} className={`flex min-h-0 flex-col px-4 sm:px-6 ${centerVoice ? 'shrink-0 items-center pt-5 text-center' : 'flex-1 overflow-y-auto py-8'} ${messages.length ? '' : 'items-center justify-center text-center'}`}>
				{props.isHistoryLoading && conversationId && messages.length === 0 ? (
					<div className="grid flex-1 place-items-center"><Spin /></div>
				) : props.hasHistoryError && conversationId ? (
					<Alert type="error" showIcon message="Couldn't load this conversation" action={<Button size="small" onClick={props.onRetryHistory}>Retry</Button>} />
				) : messages.length === 0 ? (
					<>
						{!centerVoice && <div className="mb-5 rounded-2xl bg-emerald-500/10 p-4 text-3xl text-emerald-400"><MessageOutlined /></div>}
						<Title level={2}>How can I help you today?</Title>
						{!centerVoice && <Text type="secondary" className="max-w-lg">Send your first message to begin a conversation.</Text>}
					</>
				) : (
					<div className="mx-auto flex w-full max-w-3xl flex-col gap-4" data-conversation-id={conversationId ?? undefined}>
						{props.isLoadingOlder ? <div className="flex justify-center py-2"><Spin size="small" /></div> : null}
						{messages.map((message) => message.role === 'user' ? (
							<UserMessageBubble key={message.id} message={message}
								imageId={message.image_id ?? props.sentImages[message.id]} />
						) : (
							<AssistantMessageBubble
								key={message.id}
								message={message}
								onOpenPdfPage={attachment ? openPdf : undefined}
								pdfPageCount={attachment?.page_count}
								toolActivity={props.toolActivity[message.id]}
								isSpeaking={props.spokenReply.speakingMessageId === message.id}
								disableRead={props.voice.status !== 'idle'}
								onRead={() => {
									if (props.spokenReply.speakingMessageId === message.id) props.spokenReply.stop();
									else props.spokenReply.speak(message);
								}}
								isRegenerating={props.regeneratingMessageId === message.id}
								disableRegenerate={props.regeneratingMessageId !== null || props.isSending}
								isOptimistic={message.id.startsWith('optimistic-assistant-') || (message.status === 'streaming' && !message.content)}
								onRegenerate={props.onRegenerate}
							/>
						))}
					</div>
				)}
				{props.proposals.map((proposal) => <CommandApproval key={proposal.proposal_id} proposal={proposal} />)}
			</main>

			<MessageComposer
				conversationId={conversationId}
				pdf={pdf}
				image={props.image}
				onOpenPdf={() => openPdf()}
				voice={props.voice}
				voiceDraft={props.voiceDraft}
				spokenReply={props.spokenReply}
				think={props.think}
				isThinkLoading={props.isThinkLoading}
				onThinkChange={props.onThinkChange}
				value={props.content}
				model={props.model}
				models={props.models}
				isModelsLoading={props.isModelsLoading}
				hasModelsError={props.hasModelsError}
				isSending={props.isSending}
				error={props.sendError}
				onChange={props.onContentChange}
				onModelChange={props.onModelChange}
				onSend={props.onSend}
				onStop={props.onStop}
				onDismissError={props.onDismissSendError}
			/>
			{attachment && pdfPreview?.conversationId === conversationId && (
				<PdfViewer key={attachment.conversation_id} attachment={attachment}
					page={pdfPreview.page} onClose={() => setPdfPreview(null)} />
			)}
		</Content>
	);
}

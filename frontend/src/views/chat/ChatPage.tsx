import { Layout } from 'antd';
import { useEffect, useRef, useState } from 'react';
import { useNavigate, useParams } from 'react-router-dom';
import { useMessageListData, useStreamMessage, useStreamRegenerateMessage } from '../../hooks/api/useMessage';
import { useAvailableModels, useChatSettings } from '../../hooks/api/usePublic';
import { useSpokenReply } from '../../hooks/useSpokenReply';
import { useVoiceRecorder } from '../../hooks/useVoiceRecorder';
import type { CommandProposal, ChatMessage, StreamToolActivity } from '../../types/message';
import ChatPanel from './components/ChatPanel';
import ConversationSidebar from './components/ConversationSidebar';

import { IMAGE_CHAT_MODEL } from '../../api/image.api';
import { useImageDraft } from '../../hooks/useImageDraft';

export default function ChatPage() {
	const navigate = useNavigate();
	const { conversationId: routeConversationId } = useParams<{ conversationId: string }>();
	const conversationId = routeConversationId ?? null;
	const image = useImageDraft(conversationId);
	const [sentImages, setSentImages] = useState<Record<string, string>>({});
	const messageHistory = useMessageListData(conversationId);
	const availableModels = useAvailableModels();
	const chatSettings = useChatSettings();
	const [thinkOverride, setThinkOverride] = useState<boolean>();
	const [content, setContent] = useState('');
	const [selectedModel, setSelectedModel] = useState('');
	const [messages, setMessages] = useState<ChatMessage[]>([]);
	const [proposals, setProposals] = useState<CommandProposal[]>([]);
	const [toolActivity, setToolActivity] = useState<Record<string, StreamToolActivity[]>>({});
	const [sendError, setSendError] = useState<string | null>(null);
	const [regeneratingMessageId, setRegeneratingMessageId] = useState<string | null>(null);
	const optimisticMessageIds = useRef<{ userId: string; assistantId: string } | null>(null);
	const pendingStreamRef = useRef<{ content: string; started: boolean; readReply: boolean; imageId?: string } | null>(null);
	const [voiceDraft, setVoiceDraft] = useState(false);
	const spokenReply = useSpokenReply(conversationId);
	const voice = useVoiceRecorder(conversationId, (text) => {
		setContent((draft) => [draft.trim(), text].filter(Boolean).join(' '));
		setVoiceDraft(true);
	});

	useEffect(() => {
		setVoiceDraft(false);
	}, [conversationId]);

	useEffect(() => {
		const models = availableModels.data ?? [];
		setSelectedModel((current) => current || models[0] || '');
	}, [availableModels.data]);

	useEffect(() => {
		const latestMessage = messageHistory.messages[messageHistory.messages.length - 1];
		if (latestMessage?.model && availableModels.data?.includes(latestMessage.model)) {
			setSelectedModel(latestMessage.model);
		}
	}, [conversationId, messageHistory.dataUpdatedAt, availableModels.data]);

	function addCommandProposal(proposal: CommandProposal) {
		setProposals((current) => current.some(({ proposal_id }) => proposal_id === proposal.proposal_id)
			? current : [...current, proposal]);
	}

	function updateToolActivity(activity: StreamToolActivity) {
		setToolActivity((current) => {
			const entries = current[activity.message_id] ?? [];
			const updated = entries.some((entry) => entry.id === activity.id)
				? entries.map((entry) => entry.id === activity.id ? activity : entry)
				: [...entries, activity];
			return { ...current, [activity.message_id]: updated };
		});
	}

	const streamedMessage = useStreamMessage({
		onToolActivity: updateToolActivity,
		onCommandProposal: addCommandProposal,
		onStart: (response) => {
			const optimisticIds = optimisticMessageIds.current;
			const pending = pendingStreamRef.current;
			if (pending) pending.started = true;
			const imageId = pending?.imageId;
			if (imageId) {
				setSentImages((current) => ({ ...current, [response.user_message.id]: imageId }));
				if (image.draft?.id === imageId) image.remove();
			}

			setMessages((current) => [
				...current.filter((message) => (
					message.id !== optimisticIds?.userId && message.id !== optimisticIds?.assistantId
				)),
				response.user_message,
				response.assistant_message,
			]);
			if (response.conversation) {
				navigate(`/chat/${response.conversation.id}`, { replace: true });
			}
		},
		onContent: ({ message_id, content: chunk }) => {
			setMessages((current) => current.map((message) => (
				message.id === message_id
					? { ...message, content: message.content + chunk, status: 'streaming' }
					: message
			)));
		},
		onSuccess: (response) => {
			if (pendingStreamRef.current?.readReply &&
				(conversationId === response.assistant_message.conversation_id ||
					(!conversationId && response.conversation))) {
				spokenReply.speak(response.assistant_message);
			}
			setMessages((current) => current.map((message) => {
				if (message.id === response.user_message.id) return response.user_message;
				if (message.id === response.assistant_message.id) return response.assistant_message;
				return message;
			}));
			optimisticMessageIds.current = null;
			pendingStreamRef.current = null;
			setSendError(null);
		},
		onCancelled: () => {
			const pendingStream = pendingStreamRef.current;
			const optimisticIds = optimisticMessageIds.current;

			if (!pendingStream?.started) {
				setMessages((current) => current.filter((message) => (
					message.id !== optimisticIds?.userId && message.id !== optimisticIds?.assistantId
				)));
				if (pendingStream) {
					setContent(pendingStream.content);
					setVoiceDraft(pendingStream.readReply);
				}
			} else {
				setMessages((current) => current.map((message) => (
					message.role === 'assistant' && message.status === 'streaming'
						? { ...message, status: 'cancelled' }
						: message
				)));
			}

			optimisticMessageIds.current = null;
			pendingStreamRef.current = null;
			setSendError(null);
		},
		onError: (error) => {
			const pendingStream = pendingStreamRef.current;
			const optimisticIds = optimisticMessageIds.current;

			if (!pendingStream?.started) {
				setMessages((current) => current.filter((message) => (
					message.id !== optimisticIds?.userId && message.id !== optimisticIds?.assistantId
				)));
				if (pendingStream) {
					setContent(pendingStream.content);
					setVoiceDraft(pendingStream.readReply);
				}
			} else {
				setMessages((current) => current.map((message) => (
					message.role === 'assistant' && message.status === 'streaming'
						? { ...message, status: 'failed' }
						: message
				)));
			}

			optimisticMessageIds.current = null;
			pendingStreamRef.current = null;
			setSendError(error.message);
		},
	});

	const streamedRegeneration = useStreamRegenerateMessage({
		onToolActivity: updateToolActivity,
		onCommandProposal: addCommandProposal,
		onStart: ({ assistant_message }) => {
			setToolActivity((current) => ({ ...current, [assistant_message.id]: [] }));
			setMessages((current) => current.map((message) => (
				message.id === assistant_message.id ? assistant_message : message
			)));
		},
		onContent: ({ message_id, content: chunk }) => {
			setMessages((current) => current.map((message) => (
				message.id === message_id
					? { ...message, content: message.content + chunk, status: 'streaming' }
					: message
			)));
		},
		onSuccess: ({ assistant_message }) => {
			setMessages((current) => current.map((message) => (
				message.id === assistant_message.id ? assistant_message : message
			)));
			setRegeneratingMessageId(null);
			setSendError(null);
		},
		onCancelled: () => {
			setMessages((current) => current.map((message) => (
				message.id === regeneratingMessageId ? { ...message, status: 'cancelled' } : message
			)));
			setRegeneratingMessageId(null);
			setSendError(null);
		},
		onError: (error) => {
			setMessages((current) => current.map((message) => (
				message.id === regeneratingMessageId ? { ...message, status: 'failed' } : message
			)));
			setRegeneratingMessageId(null);
			setSendError(error.message);
		},
	});

	useEffect(() => {
		if (!conversationId) {
			if (!optimisticMessageIds.current) setMessages([]);
			return;
		}

		if (messageHistory.isSuccess && !streamedMessage.isStreaming && !streamedRegeneration.isStreaming) {
			setMessages(messageHistory.messages);
		}
	}, [conversationId, messageHistory.dataUpdatedAt, streamedMessage.isStreaming, streamedRegeneration.isStreaming]);

	const submitMessage = () => {
		const trimmedContent = content.trim();
		const imageId = image.draft?.id;
		if (image.draft && (!imageId || selectedModel !== IMAGE_CHAT_MODEL)) return;

		if (!trimmedContent || !selectedModel || voice.status !== 'idle'
			|| streamedMessage.isStreaming || streamedRegeneration.isStreaming) return;

		spokenReply.stop();

		const now = new Date().toISOString();
		const optimisticUserId = `optimistic-user-${crypto.randomUUID()}`;
		const optimisticAssistantId = `optimistic-assistant-${crypto.randomUUID()}`;
		const nextSequenceNumber = (messages[messages.length - 1]?.sequence_number ?? 0) + 1;
		optimisticMessageIds.current = {
			userId: optimisticUserId,
			assistantId: optimisticAssistantId,
		};

		setMessages((current) => [
			...current,
			{
				id: optimisticUserId,
				conversation_id: conversationId ?? '',
				role: 'user',
				image_id: imageId,
				content: trimmedContent,
				sequence_number: nextSequenceNumber,
				execution_time: 0,
				status: 'pending',
				model: selectedModel,
				tokens: null,
				created_at: now,
				updated_at: now,
			},
			{
				id: optimisticAssistantId,
				conversation_id: conversationId ?? '',
				role: 'assistant',
				content: '',
				sequence_number: nextSequenceNumber + 1,
				execution_time: 0,
				status: 'pending',
				model: selectedModel,
				tokens: null,
				created_at: now,
				updated_at: now,
			},
		]);
		setContent('');
		setSendError(null);

		pendingStreamRef.current = { content: trimmedContent, started: false, readReply: voiceDraft, imageId };
		setVoiceDraft(false);
		void streamedMessage.start({
			conversationId,
			content: trimmedContent,
			imageId,
			model: selectedModel,
			think: thinkOverride,
		});
	};

	const regenerateAssistantMessage = (messageId: string) => {
		if (!conversationId || !selectedModel || streamedRegeneration.isStreaming || streamedMessage.isStreaming) return;

		setSendError(null);
		setRegeneratingMessageId(messageId);
		void streamedRegeneration.start({ messageId, conversationId, model: selectedModel, think: thinkOverride });
	};

	const stopGeneration = () => {
		if (streamedMessage.isStreaming) streamedMessage.stop();
		if (streamedRegeneration.isStreaming) streamedRegeneration.stop();
	};

	const startNewChat = () => {
		image.remove();
		setMessages([]);
		setContent('');
		setVoiceDraft(false);
		setSendError(null);
		navigate('/chat');
	};

	return (
		<Layout className="chat-layout h-[calc(100dvh-4rem)] min-h-0 overflow-hidden">
			<ConversationSidebar
				activeConversationId={conversationId}
				onNewChat={startNewChat}
				onSelectConversation={(id) => navigate(`/chat/${id}`)}
			/>
			<ChatPanel
				conversationId={conversationId}
				messages={messages}
				image={image}
				sentImages={sentImages}
				toolActivity={toolActivity}
				proposals={proposals.filter((proposal) => proposal.conversation_id === conversationId)}
				content={content}
				voice={voice}
				voiceDraft={voiceDraft}
				spokenReply={spokenReply}
				model={selectedModel}
				think={thinkOverride ?? chatSettings.data?.think ?? null}
				isThinkLoading={chatSettings.isPending}
				onThinkChange={setThinkOverride}
				models={availableModels.data ?? []}
				isModelsLoading={availableModels.isLoading}
				hasModelsError={availableModels.isError}
				isSending={streamedMessage.isStreaming || streamedRegeneration.isStreaming}
				regeneratingMessageId={regeneratingMessageId}
				isHistoryLoading={messageHistory.isLoading}
				isLoadingOlder={messageHistory.isFetchingNextPage}
				hasOlderMessages={Boolean(messageHistory.hasNextPage)}
				hasHistoryError={messageHistory.isError}
				sendError={sendError}
				onContentChange={(value) => {
					setContent(value);
					if (!value.trim()) setVoiceDraft(false);
				}}
				onModelChange={setSelectedModel}
				onSend={submitMessage}
				onStop={stopGeneration}
				onRegenerate={regenerateAssistantMessage}
				onRetryHistory={() => messageHistory.refetch()}
				onLoadOlder={() => { void messageHistory.fetchNextPage(); }}
				onDismissSendError={() => setSendError(null)}
			/>
		</Layout>
	);
}

import { ClockCircleOutlined, NumberOutlined, ReloadOutlined, SoundOutlined, StopOutlined } from '@ant-design/icons';
import { Button, Spin, Tooltip, Typography } from 'antd';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { ChatMessage, StreamToolActivity } from '../../../types/message';

const { Text } = Typography;

const toolLabels = new Map([
	['get_current_time', 'Get current time'],
	['calculate', 'Calculate'],
	['search_conversations', 'Search conversations'],
	['get_conversation_messages', 'Read conversation messages'],
	['search_web', 'Search the web'],
]);

type AssistantMessageBubbleProps = {
	message: ChatMessage
	toolActivity?: StreamToolActivity[]
	isRegenerating: boolean
	disableRegenerate: boolean
	isSpeaking: boolean
	disableRead: boolean
	onRead: () => void
	isOptimistic?: boolean
	onRegenerate: (messageId: string) => void
}

export default function AssistantMessageBubble({ message, toolActivity = [], isRegenerating, disableRegenerate, isSpeaking, disableRead, onRead, isOptimistic = false, onRegenerate }: AssistantMessageBubbleProps) {
	const executionTime = Number(message.execution_time);
	const formattedExecutionTime = Number.isFinite(executionTime)
		? `${executionTime.toFixed(2)} s`
		: '—';
	const tokens = Number(message.tokens ?? 0);
	const hasRunningTool = toolActivity.some(({ status }) => status === 'running');

	return (
		<div className="mr-auto max-w-[90%]">
			<div className="assistant-message rounded-2xl rounded-bl-md bg-slate-800 px-5 py-4 text-left text-slate-100 shadow-sm">
				{toolActivity.length > 0 && (
					<ul aria-label="Tool activity" aria-live="polite" className="m-0 list-none space-y-1 p-0 text-sm">
						{toolActivity.map(({ id, name, status }) => {
							const running = status === 'running' && message.status === 'streaming';
							const label = { running: running ? 'Running…' : 'Interrupted', succeeded: 'Succeeded', failed: 'Failed' }[status];
							return (
								<li key={id} className="flex items-center gap-2">
									{running && <Spin size="small" />}
									<span>{toolLabels.get(name) ?? 'Tool'}</span>
									<span className="assistant-status">{label}</span>
								</li>
							);
						})}
					</ul>
				)}
				{isOptimistic && !hasRunningTool && (
					<div role="status" className={`assistant-status flex items-center gap-3 text-sm${toolActivity.length ? ' mt-3' : ''}`}>
						<Spin size="small" />
						<span>{toolActivity.length ? 'Preparing reply…' : 'Thinking…'}</span>
					</div>
				)}
				{!isOptimistic && (
					<div className={`assistant-markdown break-words${toolActivity.length ? ' mt-3' : ''}`}>
						<ReactMarkdown remarkPlugins={[remarkGfm]}>{message.content}</ReactMarkdown>
					</div>
				)}
			</div>

			{!isOptimistic ? <div className="mt-2 flex items-center gap-2 px-1">
				<Text type="secondary" className="text-xs">
					<ClockCircleOutlined className="mr-1" />
					{formattedExecutionTime}
				</Text>
				<Text type="secondary" className="text-xs">
					<NumberOutlined className="mr-1" />
					{tokens} tokens
				</Text>
				{message.content.trim() && (
					<Tooltip title={isSpeaking ? 'Stop reading' : 'Read aloud'}>
						<Button
							type="text"
							size="small"
							disabled={!isSpeaking && (disableRead || message.status === 'streaming')}
							onClick={onRead}
							aria-label={isSpeaking ? 'Stop reading' : 'Read aloud'}
							icon={isSpeaking ? <StopOutlined /> : <SoundOutlined />}
						/>
					</Tooltip>
				)}
				<Tooltip title="Regenerate response">
					<Button
						type="text"
						size="small"
						disabled={disableRegenerate}
						loading={isRegenerating}
						onClick={() => onRegenerate(message.id)}
						aria-label="Regenerate response"
						icon={<ReloadOutlined />}
					/>
				</Tooltip>
			</div> : null}
		</div>
	);
}

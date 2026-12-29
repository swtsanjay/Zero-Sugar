import { ClockCircleOutlined, NumberOutlined, ReloadOutlined, SoundOutlined, StopOutlined } from '@ant-design/icons';
import { Button, Spin, Tooltip, Typography } from 'antd';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { ChatMessage, StreamToolActivity } from '../../../types/message';
import { pdfCitationPage, remarkPdfCitations } from '../../../utils/pdf-citations';

const { Text } = Typography;

const toolLabels = new Map([
	['get_current_time', 'Get current time'],
	['calculate', 'Calculate'],
	['search_conversations', 'Search conversations'],
	['get_conversation_messages', 'Read conversation messages'],
	['read_file', 'Read file'],
	['list_files', 'List files'],
	['run_command', 'Prepare command'],
	['search_emails', 'Search Gmail'],
	['read_email_thread', 'Read Gmail thread'],
	['search_web', 'Search the web'],
	['search_pdf', 'Search attached PDF'],
]);

type AssistantMessageBubbleProps = {
	message: ChatMessage
	toolActivity?: StreamToolActivity[]
	isRegenerating: boolean
	disableRegenerate: boolean
	isSpeaking: boolean
	disableRead: boolean
	onRead: () => void
	onOpenPdfPage?: (page: number) => void
	pdfPageCount?: number
	isOptimistic?: boolean
	onRegenerate: (messageId: string) => void
}

export default function AssistantMessageBubble({ message, toolActivity = [], isRegenerating, disableRegenerate, isSpeaking, disableRead, onRead, onOpenPdfPage, pdfPageCount, isOptimistic = false, onRegenerate }: AssistantMessageBubbleProps) {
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
						<ReactMarkdown
							remarkPlugins={onOpenPdfPage ? [remarkGfm, remarkPdfCitations] : [remarkGfm]}
							components={{
								a: ({ node: _node, href, children, ...props }) => {
									const page = pdfCitationPage(href);
									if (page === null) return <a href={href} {...props}>{children}</a>;
									if (!onOpenPdfPage || !pdfPageCount || page > pdfPageCount) return <span>{children}</span>;
									return (
										<button type="button" onClick={() => onOpenPdfPage(page)}
											title={`Open PDF at page ${page}`}
											className="rounded bg-emerald-500/15 px-1.5 text-sm font-medium text-emerald-600 underline underline-offset-2">
											{children}
										</button>
									);
								},
							}}
						>{message.content}</ReactMarkdown>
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

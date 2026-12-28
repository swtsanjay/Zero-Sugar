import { NumberOutlined } from '@ant-design/icons';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import type { ChatMessage } from '../../../types/message';

import MessageImage from './MessageImage';

export default function UserMessageBubble({ message, imageId }: { message: ChatMessage; imageId?: string }) {
	const isOptimistic = message.id.startsWith('optimistic-user-');
	const tokens = Number(message.tokens ?? 0);

	return (
		<div className="ml-auto max-w-[85%]">
			<div className="rounded-2xl rounded-br-md bg-emerald-500 px-4 py-3 text-left text-slate-950 shadow-sm">
				{imageId && <MessageImage imageId={imageId} />}
				<div className="assistant-markdown user-message-markdown break-words">
					<ReactMarkdown remarkPlugins={[remarkGfm]} components={{ img: ({ alt }) => <span>{alt}</span> }}>
						{message.content}
					</ReactMarkdown>
				</div>
			</div>
			<div className="mt-2 flex justify-end px-1 text-xs text-slate-500">
				<NumberOutlined className="mr-1" />
				{isOptimistic ? 'Calculating tokens…' : `${tokens} tokens`}
			</div>
		</div>
	);
}

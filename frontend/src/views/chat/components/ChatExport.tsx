import { DownloadOutlined } from '@ant-design/icons';
import { Alert, Button, Dropdown } from 'antd';
import { useState } from 'react';
import { flushSync } from 'react-dom';
import { createRoot } from 'react-dom/client';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import { getMessages } from '../../../api/message.api';
import type { ChatMessage } from '../../../types/message';

async function loadTranscript(conversationId: string) {
	const messages = new Map<string, ChatMessage>();
	let page = 1;
	while (true) {
		const { data } = await getMessages(conversationId, { page, limit: 100 });
		if (!data) throw new Error('The conversation history is unavailable.');
		for (const message of data.items) messages.set(message.id, message);
		if (!data.pagination.has_next) break;
		page += 1;
	}
	return [...messages.values()].sort((a, b) => a.sequence_number - b.sequence_number);
}

function printTranscript(preview: Window, title: string, messages: ChatMessage[]) {
	const doc = preview.document;
	doc.title = title;
	const style = doc.createElement('style');
	style.textContent = `
		@page { margin: 18mm; }
		body { max-width: 48rem; margin: 2rem auto; padding: 0 1rem; font: 11pt/1.55 system-ui, sans-serif; color: #182232; }
		h1, h2, h3, h4 { break-after: avoid; }
		article { border-top: 1px solid #ddd; margin-top: 1rem; overflow-wrap: anywhere; }
		article > header { font-weight: bold; margin-top: .75rem; break-after: avoid; }
		pre { white-space: pre-wrap; background: #f1f5f9; padding: .75rem; }
		td, th { border: 1px solid #ddd; padding: .25rem .5rem; }
		table { border-collapse: collapse; }
		@media print { body { margin: 0; padding: 0; } button { display: none; } }
	`;
	doc.head.append(style);
	const mount = doc.createElement('main');
	doc.body.replaceChildren(mount);
	const root = createRoot(mount);
	preview.addEventListener('pagehide', () => root.unmount(), { once: true });
	flushSync(() => root.render(
		<>
			<button onClick={() => preview.print()}>Print or save as PDF</button>
			<h1>{title}</h1>
			{messages.map((message) => (
				<article key={message.id}>
					<header>{message.role === 'user' ? 'You' : message.role === 'assistant' ? 'Zero Sugar' : 'System'}</header>
					<ReactMarkdown remarkPlugins={[remarkGfm]} components={{
						img: ({ alt }) => <span>{alt}</span>,
					}}>{message.content}</ReactMarkdown>
					{message.image_id && <p>Image attachment</p>}
				</article>
			))}
		</>,
	));
	preview.focus();
	preview.print();
}

export default function ChatExport({ conversationId, disabled }: { conversationId: string; disabled: boolean }) {
	const [busy, setBusy] = useState(false);
	const [error, setError] = useState<string | null>(null);

	async function exportChat(format: string) {
		setError(null);
		const preview = format === 'pdf' ? window.open('', '_blank') : null;
		if (format === 'pdf' && !preview) {
			setError('Allow pop-ups to open the PDF preview.');
			return;
		}
		if (preview) {
			preview.opener = null;
			preview.document.body.textContent = 'Loading conversation…';
		}
		setBusy(true);
		try {
			const messages = await loadTranscript(conversationId);
			const title = messages.find((message) => message.role === 'user')?.content.trim().slice(0, 80) || 'Zero Sugar conversation';
			if (preview) {
				if (!preview.closed) printTranscript(preview, title, messages);
				return;
			}
			const json = JSON.stringify({ conversation_id: conversationId, title, messages }, null, 2);
			const url = URL.createObjectURL(new Blob([json], { type: 'application/json' }));
			const link = document.createElement('a');
			link.href = url;
			link.download = `zero-sugar-${conversationId}.json`;
			link.click();
			window.setTimeout(() => URL.revokeObjectURL(url), 1000);
		} catch {
			preview?.close();
			setError('Could not export this conversation. Try again.');
		} finally {
			setBusy(false);
		}
	}

	return (
		<div className="mx-auto flex w-full max-w-3xl shrink-0 flex-col items-end gap-2 px-4 pt-3 sm:px-6">
			<Dropdown trigger={['click']} menu={{
				items: [{ key: 'pdf', label: 'Export as PDF' }, { key: 'json', label: 'Download JSON' }],
				onClick: ({ key }) => { void exportChat(key); },
			}}>
				<Button icon={<DownloadOutlined />} loading={busy} disabled={disabled}>Export chat</Button>
			</Dropdown>
			{error && <Alert showIcon type="error" message={error} />}
		</div>
	);
}

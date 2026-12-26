import { Alert, Button, Modal, Spin } from 'antd';
import { useEffect, useState } from 'react';
import { getConversationPdfContent, type PdfAttachment } from '../../../api/conversation.api';

export default function PdfViewer({ attachment, page, onClose }: {
	attachment: PdfAttachment
	page: number
	onClose: () => void
}) {
	const [url, setUrl] = useState<string | null>(null);
	const [error, setError] = useState(false);
	const [attempt, setAttempt] = useState(0);

	useEffect(() => {
		const controller = new AbortController();
		let objectUrl: string | undefined;
		setError(false);
		setUrl(null);

		getConversationPdfContent(attachment.conversation_id, controller.signal)
			.then((blob) => {
				if (controller.signal.aborted) return;
				objectUrl = URL.createObjectURL(blob);
				setUrl(objectUrl);
			})
			.catch(() => {
				if (!controller.signal.aborted) setError(true);
			});

		return () => {
			controller.abort();
			if (objectUrl) URL.revokeObjectURL(objectUrl);
		};
	}, [attachment.conversation_id, attempt]);

	const pageUrl = url ? `${url}#page=${page}` : null;

	return (
		<Modal open title={`${attachment.filename} · Page ${page}`} width={1000}
			onCancel={onClose}
			footer={pageUrl && <Button href={pageUrl} target="_blank" rel="noopener noreferrer">Open in new tab</Button>}>
			{error ? (
				<Alert type="error" showIcon message="Could not open this PDF"
					action={<Button size="small" onClick={() => setAttempt((current) => current + 1)}>Retry</Button>} />
			) : pageUrl ? (
				<iframe key={page} title={`PDF preview of ${attachment.filename}, page ${page}`}
					src={pageUrl} className="h-[72dvh] w-full rounded-md border-0" />
			) : (
				<div role="status" className="grid h-48 place-items-center"><Spin tip="Loading PDF…" /></div>
			)}
		</Modal>
	);
}

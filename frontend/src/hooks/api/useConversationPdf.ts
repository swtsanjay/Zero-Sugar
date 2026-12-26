import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { isAxiosError } from 'axios';
import { useState } from 'react';
import { getConversationPdf, uploadConversationPdf } from '../../api/conversation.api';
import API_ENDPOINTS from '../../constants/api-endpoints';
import type { ApiResponse } from '../../types/api';

const maxPdfBytes = 10 * 1024 * 1024;
const pdfKey = (id: string | null) => [API_ENDPOINTS.CONVERSATION, 'pdf', id] as const;

export function useConversationPdf(conversationId: string | null) {
	const client = useQueryClient();
	const [percent, setPercent] = useState<number | null>(null);
	const [validation, setValidation] = useState<{ id: string; message: string } | null>(null);
	const attachment = useQuery({
		queryKey: pdfKey(conversationId),
		queryFn: ({ signal }) => getConversationPdf(conversationId!, signal),
		enabled: Boolean(conversationId),
	});

	const upload = useMutation({
		mutationFn: ({ id, file }: { id: string; file: File }) => uploadConversationPdf(id, file, setPercent),
		onSuccess: async (pdf, { id }) => {
			await client.cancelQueries({ queryKey: pdfKey(id), exact: true });
			client.setQueryData(pdfKey(id), pdf);
		},
		onError: (error, { id }) => {
			if (isAxiosError(error) && error.response?.status === 409) {
				void client.invalidateQueries({ queryKey: pdfKey(id), exact: true });
			}
		},
	});

	function selectFile(file: File) {
		if (!conversationId || upload.isPending || attachment.data) return;
		setValidation(null);
		upload.reset();
		let message = '';
		if (!file.size) message = 'The selected file is empty.';
		else if (file.size > maxPdfBytes) message = 'PDF must be 10 MB or smaller.';
		else if (file.type !== 'application/pdf' && !/\.pdf$/i.test(file.name)) message = 'Choose a PDF file.';
		if (message) {
			setValidation({ id: conversationId, message });
			return;
		}
		setPercent(null);
		upload.mutate({ id: conversationId, file });
	}

	const currentUpload = upload.variables?.id === conversationId;
	const error = currentUpload ? upload.error : null;
	const serverMessage = isAxiosError<ApiResponse<never>>(error) ? error.response?.data?.message : undefined;
	return {
		attachment,
		selectFile,
		busy: upload.isPending,
		uploading: currentUpload && upload.isPending ? { filename: upload.variables?.file.name, percent } : null,
		error: (validation?.id === conversationId ? validation.message : null)
			?? (error ? serverMessage || 'Could not upload the PDF.' : null),
		dismissError: () => {
			setValidation(null);
			if (currentUpload) upload.reset();
		},
	};
}

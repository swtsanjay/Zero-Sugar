import API_ENDPOINTS from '../constants/api-endpoints';
import type { ApiResponse } from '../types/api';
import type { ConversationList } from '../types/conversation';
import { apiClient } from './client';

export type PdfAttachment = {
	conversation_id: string
	filename: string
	page_count: number
}

const pdfEndpoint = (conversationId: string) => `${API_ENDPOINTS.CONVERSATION}/${conversationId}/pdf`;

export async function getConversationPdf(conversationId: string, signal?: AbortSignal) {
	const response = await apiClient.get<ApiResponse<PdfAttachment>>(pdfEndpoint(conversationId), { signal });
	return response.data.data;
}

export async function getConversationPdfContent(conversationId: string, signal?: AbortSignal) {
	const response = await apiClient.get<Blob>(`${pdfEndpoint(conversationId)}/content`, {
		responseType: 'blob',
		signal,
	});
	if (response.data.type.split(';', 1)[0] !== 'application/pdf') {
		throw new Error('The server did not return a PDF.');
	}
	return response.data;
}

export async function uploadConversationPdf(conversationId: string, file: File, onProgress: (percent: number | null) => void) {
	const form = new FormData();
	form.append('file', file);
	const response = await apiClient.post<ApiResponse<PdfAttachment>>(pdfEndpoint(conversationId), form, {
		headers: { 'Content-Type': undefined },
		onUploadProgress: ({ loaded, total, progress }) => {
			const fraction = progress ?? (total ? loaded / total : null);
			onProgress(fraction === null ? null : Math.min(100, Math.floor(fraction * 100)));
		},
	});
	if (!response.data.data) throw new Error('The upload response did not include the attachment.');
	return response.data.data;
}

export async function getConversations(
	params: { page: number; limit: number },
): Promise<ApiResponse<ConversationList>> {
	const response = await apiClient.get<ApiResponse<ConversationList>>(
		API_ENDPOINTS.CONVERSATION,
		{ params },
	);

	return response.data;
}

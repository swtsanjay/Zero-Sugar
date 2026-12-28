import type { ApiResponse } from '../types/api';
import { apiClient } from './client';

export const IMAGE_CHAT_MODEL = 'qwen3.6:27b-coding';
export const IMAGE_ACCEPT = 'image/jpeg,image/png,image/webp,.jpg,.jpeg,.png,.webp';
export const MAX_IMAGE_BYTES = 10 * 1024 * 1024;

type UploadedImage = { id: string; filename: string; width: number; height: number };

export async function uploadChatImage(
	file: File, signal: AbortSignal, onProgress: (percent: number | null) => void,
) {
	const form = new FormData();
	form.append('file', file);
	const response = await apiClient.post<ApiResponse<UploadedImage>>('/image', form, {
		headers: { 'Content-Type': undefined },
		signal,
		onUploadProgress: ({ loaded, total }) => onProgress(total ? Math.min(100, Math.floor(loaded * 100 / total)) : null),
	});
	if (!response.data.data) throw new Error('The upload did not return an image ID.');
	return response.data.data;
}

export async function getChatImage(id: string, signal: AbortSignal) {
	const response = await apiClient.get<Blob>(`/image/${encodeURIComponent(id)}`, { responseType: 'blob', signal });
	if (!/^image\/(jpeg|png|webp)$/i.test(response.data.type)) throw new Error('The server did not return an image.');
	return response.data;
}

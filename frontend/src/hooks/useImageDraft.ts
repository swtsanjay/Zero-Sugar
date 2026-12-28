import { isAxiosError } from 'axios';
import { useCallback, useEffect, useRef, useState } from 'react';
import { MAX_IMAGE_BYTES, uploadChatImage } from '../api/image.api';
import type { ApiResponse } from '../types/api';

type Draft = {
	id?: string
	filename: string
	preview: string
	percent: number | null
};

export function useImageDraft(scope: string | null) {
	const current = useRef<{ controller: AbortController; url: string } | null>(null);
	const [draft, setDraft] = useState<Draft | null>(null);
	const [error, setError] = useState<string | null>(null);

	const release = useCallback(() => {
		if (!current.current) return;
		current.current.controller.abort();
		URL.revokeObjectURL(current.current.url);
		current.current = null;
	}, []);

	useEffect(() => {
		setDraft(null);
		setError(null);
		return release;
	}, [scope, release]);

	function remove() {
		release();
		setDraft(null);
		setError(null);
	}

	async function selectFile(file: File) {
		if (current.current) {
			setError('Remove the current image before attaching another.');
			return;
		}
		setError(null);
		if (!file.size) return setError('The selected image is empty.');
		if (file.size > MAX_IMAGE_BYTES) return setError('Image must be 10 MB or smaller.');
		if (!/^image\/(jpeg|png|webp)$/i.test(file.type) && (file.type || !/\.(jpe?g|png|webp)$/i.test(file.name))) {
			return setError('Choose a JPEG, PNG, or WebP image.');
		}

		const request = { controller: new AbortController(), url: URL.createObjectURL(file) };
		current.current = request;
		setDraft({ filename: file.name, preview: request.url, percent: null });
		try {
			const image = await uploadChatImage(file, request.controller.signal, (percent) => {
				if (current.current !== request) return;
				setDraft((previous) => previous ? { ...previous, percent } : previous);
			});
			if (current.current === request) {
				setDraft({ id: image.id, filename: image.filename, preview: request.url, percent: 100 });
			}
		} catch (problem) {
			if (current.current !== request) return;
			remove();
			const message = isAxiosError<ApiResponse<never>>(problem) ? problem.response?.data?.message : undefined;
			setError(message || 'Could not upload the image.');
		}
	}

	return { draft, error, selectFile, remove, dismissError: () => setError(null) };
}

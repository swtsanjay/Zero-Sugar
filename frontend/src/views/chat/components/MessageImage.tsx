import { useEffect, useState } from 'react';
import { getChatImage } from '../../../api/image.api';

export default function MessageImage({ imageId }: { imageId: string }) {
	const [src, setSrc] = useState<string | null>(null);
	const [failed, setFailed] = useState(false);

	useEffect(() => {
		const controller = new AbortController();
		let url: string | undefined;
		setSrc(null);
		setFailed(false);
		getChatImage(imageId, controller.signal)
			.then((blob) => {
				if (!controller.signal.aborted) {
					url = URL.createObjectURL(blob);
					setSrc(url);
				}
			})
			.catch(() => { if (!controller.signal.aborted) setFailed(true); });
		return () => {
			controller.abort();
			if (url) URL.revokeObjectURL(url);
		};
	}, [imageId]);

	return src
		? <img src={src} alt="Attached image" className="mb-2 max-h-64 max-w-full rounded-lg object-contain" />
		: <p role="status" className="mb-2 text-sm">{failed ? 'Image unavailable' : 'Loading image…'}</p>;
}

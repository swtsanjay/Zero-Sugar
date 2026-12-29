import { MailOutlined } from '@ant-design/icons';
import { useQuery } from '@tanstack/react-query';
import { Button, Popover } from 'antd';
import { isAxiosError } from 'axios';
import { useState } from 'react';
import { apiClient } from '../../../api/client';
import type { ApiResponse } from '../../../types/api';

type GmailStatus = { connected: boolean; email: string | null };

export default function GmailConnection() {
	const [open, setOpen] = useState(false);
	const [connecting, setConnecting] = useState(false);
	const [error, setError] = useState('');
	const status = useQuery({
		queryKey: ['gmail', 'status'],
		enabled: open,
		retry: false,
		refetchInterval: open ? 2500 : false,
		queryFn: async ({ signal }) => {
			const { data } = await apiClient.get<ApiResponse<GmailStatus>>('/gmail/status', { signal });
			if (!data.data) throw new Error('Gmail status is unavailable.');
			return data.data;
		},
	});

	async function connect() {
		setError('');
		const popup = window.open('', '_blank', 'popup,width=560,height=720');
		if (!popup) {
			setError('Allow pop-ups to open Google consent.');
			return;
		}
		popup.opener = null;
		popup.document.body.textContent = 'Opening Google consent…';
		setConnecting(true);
		try {
			const { data } = await apiClient.post<ApiResponse<{ authorization_url: string }>>('/gmail/connect');
			const url = new URL(data.data?.authorization_url ?? '');
			if (url.origin !== 'https://accounts.google.com' || url.pathname !== '/o/oauth2/v2/auth') {
				throw new Error('The backend did not return a Google consent URL.');
			}
			const callback = new URL(url.searchParams.get('redirect_uri') ?? '');
			const apiOrigin = new URL(apiClient.defaults.baseURL ?? '', window.location.origin).origin;
			if (callback.origin !== apiOrigin) {
				throw new Error('The Gmail OAuth callback and frontend API URL must use the same backend origin.');
			}
			popup.location.replace(url.href);
		} catch (problem) {
			popup.close();
			const message = isAxiosError(problem) ? problem.response?.data?.message : undefined;
			setError(typeof message === 'string' ? message
				: problem instanceof Error ? problem.message : 'Could not start Gmail authorization.');
		} finally {
			setConnecting(false);
		}
	}

	return (
		<Popover trigger="click" open={open} onOpenChange={setOpen} title="Gmail" content={(
			<div className="flex max-w-xs flex-col items-start gap-2">
				{status.isPending ? <span role="status">Checking connection…</span>
					: status.isError ? <span role="alert">Could not check Gmail status.</span>
					: status.data?.connected ? <span>Connected as {status.data.email}</span>
					: <span>Connect your account to search and summarize emails in chat.</span>}
				<Button onClick={() => void connect()} loading={connecting}>
					{status.data?.connected ? 'Reconnect Gmail' : 'Connect Gmail'}
				</Button>
				{error && <span role="alert">{error}</span>}
			</div>
		)}>
			<Button icon={<MailOutlined />}>Gmail</Button>
		</Popover>
	);
}

import { useState } from 'react';
import { Button } from 'antd';
import { isAxiosError } from 'axios';
import { decideCommand } from '../../../api/message.api';
import type { CommandProposal, CommandResult } from '../../../types/message';

export default function CommandApproval({ proposal }: { proposal: CommandProposal }) {
	const [busy, setBusy] = useState(false);
	const [result, setResult] = useState<CommandResult>();
	const [error, setError] = useState('');
	const succeeded = result?.status === 'completed' && result.exit_code === 0 && !result.timed_out;
	const adminerPort = succeeded
		? /^docker run --name adminer -d -p 127\.0\.0\.1:(\d+):8080 docker\.io\/library\/adminer$/.exec(proposal.command)?.[1]
		: undefined;

	async function decide(approved: boolean) {
		setBusy(true);
		setError('');
		try {
			setResult(await decideCommand(proposal, approved));
		} catch (problem) {
			setError(isAxiosError(problem) && typeof problem.response?.data?.message === 'string'
				? problem.response.data.message : 'Could not process the command proposal.');
		} finally {
			setBusy(false);
		}
	}

	return (
		<section className="my-3 w-full max-w-3xl self-center rounded-lg border border-current/15 p-3 text-left">
			<p className="font-medium">{result?.status === "completed" ? "Command result" : "Review command"}</p>
			<pre className="my-2 whitespace-pre-wrap break-all rounded bg-slate-100 p-2 text-slate-900">{proposal.command}</pre>
			<p className="mb-2 break-all text-sm">{proposal.directory}</p>
			{!result && (
				<div className="flex gap-2">
					<Button type="primary" disabled={busy} onClick={() => void decide(true)}>Approve and run</Button>
					<Button disabled={busy} onClick={() => void decide(false)}>Cancel</Button>
				</div>
			)}
			{busy && <p role="status">Processing command…</p>}
			{error && <p role="alert">{error}</p>}
			{result?.status === 'cancelled' && <p role="status">Command cancelled.</p>}
			{result?.status === 'completed' && (
				<div className="mt-2">
					<p role="status">{result.timed_out ? 'Command timed out' : succeeded ? 'Command succeeded (exit code 0)' : `Command failed (exit code ${result.exit_code})`}
						{result.truncated && ' · Output truncated'}</p>
					{result.recovery && <p className="mt-2 text-sm">{result.recovery}</p>}
					{adminerPort && (
						<a className="mt-2 inline-block underline" href={`http://127.0.0.1:${adminerPort}/`}
							target="_blank" rel="noreferrer">Open Adminer on port {adminerPort}</a>
					)}
					{result.stdout && <pre aria-label="Standard output" className="mt-2 max-h-64 overflow-auto whitespace-pre-wrap">{result.stdout}</pre>}
					{result.stderr && (
						<details className="mt-2" open={!succeeded}>
							<summary className="cursor-pointer">{succeeded ? 'Command logs' : 'Error details'}</summary>
							<pre aria-label="Standard error"
								className={`mt-2 max-h-64 overflow-auto whitespace-pre-wrap ${succeeded ? '' : 'text-red-700'}`}>
								{result.stderr}
							</pre>
						</details>
					)}
				</div>
			)}
		</section>
	);
}

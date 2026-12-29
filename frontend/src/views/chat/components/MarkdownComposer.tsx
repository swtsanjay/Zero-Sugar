import {
	BoldOutlined, CompressOutlined, ExpandOutlined, ItalicOutlined, UnorderedListOutlined,
} from '@ant-design/icons';
import { EditorContent, useEditor, useEditorState } from '@tiptap/react';
import { Markdown } from '@tiptap/markdown';
import StarterKit from '@tiptap/starter-kit';
import { Button, Tooltip } from 'antd';
import { useEffect, useRef, useState, type ReactNode } from 'react';

export default function MarkdownComposer({ value, disabled, focusDraft, onChange, onSend, onImageFile, children }: {
	value: string
	disabled: boolean
	focusDraft: boolean
	onChange: (value: string) => void
	onSend: () => void
	onImageFile?: (file: File) => void
	children: ReactNode
}) {
	const callbacks = useRef({ onChange, onSend, onImageFile, disabled });
	callbacks.current = { onChange, onSend, onImageFile, disabled };
	const [expanded, setExpanded] = useState(false);
	const editor = useEditor({
		extensions: [
			StarterKit.configure({ link: { openOnClick: false } }),
			Markdown,
		],
		content: value,
		contentType: 'markdown',
		editable: !disabled,
		editorProps: {
			attributes: { 'aria-label': 'Message', 'aria-multiline': 'true', role: 'textbox' },
			handlePaste(_view, event) {
				const { onImageFile, disabled } = callbacks.current;
				if (!onImageFile || disabled || !event.clipboardData) return false;
				const image = Array.from(event.clipboardData.files).find((file) => file.type.startsWith('image/'));
				if (!image) return false;
				event.preventDefault();
				onImageFile(image);
				return true;
			},
			handleKeyDown(view, event) {
				if (event.key !== 'Enter' || event.shiftKey || event.isComposing || event.keyCode === 229
					|| callbacks.current.disabled) return false;

				const { $from } = view.state.selection;
				for (let depth = $from.depth; depth > 0; depth -= 1) {
					const { name } = $from.node(depth).type;
					if ((name === 'listItem' || name === 'codeBlock') && !event.metaKey && !event.ctrlKey) return false;
				}

				event.preventDefault();
				if (!event.repeat) callbacks.current.onSend();
				return true;
			},
		},
		onUpdate: ({ editor: current }) => {
			callbacks.current.onChange(current.isEmpty ? '' : current.getMarkdown());
		},
	});

	const active = useEditorState({
		editor,
		selector: ({ editor: current }) => ({
			bold: current?.isActive('bold') ?? false,
			italic: current?.isActive('italic') ?? false,
			heading: current?.isActive('heading', { level: 2 }) ?? false,
			list: current?.isActive('bulletList') ?? false,
		}),
	});

	useEffect(() => {
		if (!editor || (editor.isEmpty ? '' : editor.getMarkdown()) === value) return;
		editor.commands.setContent(value, { contentType: 'markdown', emitUpdate: false });
	}, [editor, value]);

	useEffect(() => {
		editor?.setEditable(!disabled, false);
		if (!disabled && focusDraft) editor?.commands.focus('end');
	}, [editor, disabled, focusDraft]);

	useEffect(() => {
		if (!editor || disabled) return;

		function focusOnTyping(event: KeyboardEvent) {
			if (!editor || event.defaultPrevented || event.isComposing || event.keyCode === 229
				|| event.ctrlKey || event.metaKey || event.altKey || Array.from(event.key).length !== 1) return;

			const target = event.target;
			if (!(target instanceof Element) || target.closest(
				'input, textarea, select, [contenteditable], [role="textbox"], [role="combobox"], '
				+ '[role="listbox"], [role="menu"], [role="dialog"], [role="alertdialog"], dialog',
			)) return;
			if (event.key === ' ' && target.closest('button, a[href], [role="button"], [role="switch"]')) return;
			if (document.querySelector('[aria-modal="true"]') || editor.isFocused || !editor.isEditable) return;

			event.preventDefault();
			editor.chain().focus('end').insertContent({ type: 'text', text: event.key }).run();
		}

		window.addEventListener('keydown', focusOnTyping);
		return () => window.removeEventListener('keydown', focusOnTyping);
	}, [editor, disabled]);

	const controls = [
		{ label: 'Bold', icon: <BoldOutlined />, active: active?.bold, toggle: () => editor?.chain().focus().toggleBold().run() },
		{ label: 'Italic', icon: <ItalicOutlined />, active: active?.italic, toggle: () => editor?.chain().focus().toggleItalic().run() },
		{ label: 'Heading', icon: <span className="font-semibold">H</span>, active: active?.heading, toggle: () => editor?.chain().focus().toggleHeading({ level: 2 }).run() },
		{ label: 'Bulleted list', icon: <UnorderedListOutlined />, active: active?.list, toggle: () => editor?.chain().focus().toggleBulletList().run() },
	];

	return (
		<div className="draft-editor relative">
			<div className="absolute right-2 top-2 z-10">
				<Tooltip title={expanded ? 'Collapse editor' : 'Expand editor'}>
					<Button type="text" size="small" aria-label={expanded ? 'Collapse editor' : 'Expand editor'}
						aria-expanded={expanded} icon={expanded ? <CompressOutlined /> : <ExpandOutlined />}
						onClick={() => setExpanded((current) => !current)} />
				</Tooltip>
			</div>
			<div className={`draft-writing-area relative overflow-y-auto ${expanded ? 'max-h-[50dvh] min-h-[18dvh]' : 'max-h-[24dvh]'}`}>
				{!value && <span aria-hidden="true" className="draft-placeholder">Message Zero Sugar</span>}
				<EditorContent editor={editor} className="assistant-markdown draft-rich-text break-words" />
			</div>
			<div className="draft-toolbar flex min-h-10 flex-wrap items-center justify-between gap-x-2 px-2 py-1">
				<div className="flex items-center gap-1" role="group" aria-label="Text formatting">
					{controls.map(({ label, icon, active: selected, toggle }) => (
						<Tooltip key={label} title={label}>
							<Button type={selected ? 'primary' : 'text'} size="small" aria-label={label}
								aria-pressed={Boolean(selected)} disabled={disabled || !editor} icon={icon}
								onMouseDown={(event) => event.preventDefault()} onClick={toggle} />
						</Tooltip>
					))}
				</div>
				{children}
			</div>
		</div>
	);
}

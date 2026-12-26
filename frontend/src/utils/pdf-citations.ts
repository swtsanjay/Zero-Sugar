import type { Root } from 'mdast';

type MarkdownNode = {
	type: string
	value?: string
	url?: string
	children?: MarkdownNode[]
};

const PAGE_LINK_PREFIX = '#pdf-page-';

export function pdfCitationPage(href?: string) {
	const match = /^#pdf-page-([1-9]\d*)$/.exec(href ?? '');
	const page = match ? Number(match[1]) : NaN;
	return Number.isSafeInteger(page) ? page : null;
}

export function remarkPdfCitations() {
	return (tree: Root) => {
		function visit(parent: MarkdownNode) {
			if (!parent.children) return;
			parent.children = parent.children.flatMap((node) => {
				if (node.type === 'text' && typeof node.value === 'string') {
					const text = node.value;
					const pieces: MarkdownNode[] = [];
					let cursor = 0;
					for (const match of text.matchAll(/\[p\.\s*([1-9]\d*)\]/gi)) {
						const index = match.index ?? 0;
						if (index > cursor) pieces.push({ type: 'text', value: text.slice(cursor, index) });
						pieces.push({
							type: 'link',
							url: `${PAGE_LINK_PREFIX}${match[1]}`,
							children: [{ type: 'text', value: match[0] }],
						});
						cursor = index + match[0].length;
					}
					if (!pieces.length) return [node];
					if (cursor < text.length) pieces.push({ type: 'text', value: text.slice(cursor) });
					return pieces;
				}
				if (node.type !== 'link' && node.type !== 'linkReference') {
					visit(node);
				}
				return [node];
			});
		}
		visit(tree);
	};
}

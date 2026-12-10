import { memo } from 'react';
import ReactMarkdown from 'react-markdown';
import remarkGfm from 'remark-gfm';
import CodeBlock from './CodeBlock';

function hastText(node) {
  if (node.type === 'text') return node.value;
  return (node.children ?? []).map(hastText).join('');
}

function Pre({ node }) {
  const codeNode = node.children.find((child) => child.tagName === 'code') ?? node;
  const className = [codeNode.properties?.className ?? []].flat().find((c) => String(c).startsWith('language-'));
  const language = className ? String(className).replace('language-', '') : '';
  return <CodeBlock language={language} code={hastText(codeNode).replace(/\n$/, '')} />;
}

function Anchor({ node, ...props }) {
  return <a {...props} target="_blank" rel="noreferrer noopener" />;
}

function Table({ node, ...props }) {
  return (
    <div className="markdown__table">
      <table {...props} />
    </div>
  );
}

const COMPONENTS = { pre: Pre, a: Anchor, table: Table };
const REMARK_PLUGINS = [remarkGfm];

function MarkdownRenderer({ content, streaming = false }) {
  return (
    <div className={`markdown ${streaming ? 'markdown--streaming' : ''}`}>
      <ReactMarkdown remarkPlugins={REMARK_PLUGINS} components={COMPONENTS}>
        {content}
      </ReactMarkdown>
    </div>
  );
}

export default memo(MarkdownRenderer);

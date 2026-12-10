import { memo } from 'react';
import { Check, Copy } from 'lucide-react';
import { SyntaxHighlighter, resolveLanguage } from '../../services/syntaxLanguages';
import { useCopy } from '../../hooks/useCopy';

function CodeBlock({ language, code }) {
  const { copied, copy } = useCopy();
  const prismLanguage = resolveLanguage(language);

  return (
    <div className="code-block">
      <div className="code-block__header">
        <span className="code-block__lang">{language || 'text'}</span>
        <button type="button" className="code-block__copy" onClick={() => copy(code)} aria-live="polite">
          {copied ? <Check size={14} /> : <Copy size={14} />}
          {copied ? 'Copied' : 'Copy code'}
        </button>
      </div>
      {prismLanguage ? (
        <SyntaxHighlighter language={prismLanguage} useInlineStyles={false} PreTag="pre" className="code-block__pre">
          {code}
        </SyntaxHighlighter>
      ) : (
        <pre className="code-block__pre">
          <code>{code}</code>
        </pre>
      )}
    </div>
  );
}

export default memo(CodeBlock);

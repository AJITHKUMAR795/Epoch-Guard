import type { ReactNode } from 'react';

interface JsonSyntaxBlockProps {
  data: unknown;
  maxHeightClass?: string;
}

function renderJsonValue(value: unknown, indent: number): ReactNode {
  const pad = '  '.repeat(indent);
  const nextPad = '  '.repeat(indent + 1);

  if (value === null) {
    return <span className="text-slate-400">null</span>;
  }
  if (typeof value === 'boolean') {
    return <span className={value ? 'text-amber-300' : 'text-emerald-300'}>{String(value)}</span>;
  }
  if (typeof value === 'number') {
    return <span className="text-purple-300">{value}</span>;
  }
  if (typeof value === 'string') {
    return <span className="text-emerald-300">&quot;{value}&quot;</span>;
  }
  if (Array.isArray(value)) {
    if (value.length === 0) {
      return <span className="text-slate-400">[]</span>;
    }
    return (
      <>
        <span className="text-slate-400">[</span>
        {'\n'}
        {value.map((item, idx) => (
          <span key={idx}>
            {nextPad}
            {renderJsonValue(item, indent + 1)}
            {idx < value.length - 1 ? <span className="text-slate-500">,</span> : null}
            {'\n'}
          </span>
        ))}
        {pad}
        <span className="text-slate-400">]</span>
      </>
    );
  }
  if (typeof value === 'object') {
    const entries = Object.entries(value as Record<string, unknown>);
    if (entries.length === 0) {
      return <span className="text-slate-400">{'{}'}</span>;
    }
    return (
      <>
        <span className="text-slate-400">{'{'}</span>
        {'\n'}
        {entries.map(([key, val], idx) => (
          <span key={key}>
            {nextPad}
            <span className="text-cyan-300">&quot;{key}&quot;</span>
            <span className="text-slate-500">: </span>
            {renderJsonValue(val, indent + 1)}
            {idx < entries.length - 1 ? <span className="text-slate-500">,</span> : null}
            {'\n'}
          </span>
        ))}
        {pad}
        <span className="text-slate-400">{'}'}</span>
      </>
    );
  }
  return <span className="text-slate-200">{String(value)}</span>;
}

export function JsonSyntaxBlock({ data, maxHeightClass = 'max-h-72' }: JsonSyntaxBlockProps) {
  return (
    <pre
      className={`${maxHeightClass} overflow-auto rounded-xl border border-slate-800 bg-slate-950 p-3 font-mono text-[11px] leading-relaxed`}
    >
      <code>{renderJsonValue(data, 0)}</code>
    </pre>
  );
}

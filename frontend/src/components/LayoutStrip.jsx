import React, { useState } from 'react';

const COLORS = ['bg-sky-500/70', 'bg-violet-500/70', 'bg-teal-500/70', 'bg-fuchsia-500/70', 'bg-indigo-500/70', 'bg-cyan-500/70'];

function TreeNode({ node, depth = 0 }) {
  return (
    <li>
      <div className="font-mono text-xs text-zinc-300" style={{ paddingLeft: depth * 14 }}>
        <span className="text-zinc-600">{String(node.level).padStart(2, '0')}</span> {node.name}
      </div>
      {node.children?.length > 0 && <ul>{node.children.map((c, i) => <TreeNode key={i} node={c} depth={depth + 1} />)}</ul>}
    </li>
  );
}

export default function LayoutStrip({ layout, activeField }) {
  const [open, setOpen] = useState(false);
  if (!layout) return null;
  const w = layout.record_width;
  const leaves = layout.fields.filter((f) => !f.is_group);
  return (
    <section className="rounded-lg border border-zinc-800 bg-zinc-900/60 p-4" aria-label="Record layout">
      <div className="flex flex-wrap items-center gap-3">
        <h2 className="font-mono text-sm font-medium text-zinc-100">{layout.record_name}</h2>
        <span className="font-mono text-xs text-zinc-400">{w} bytes</span>
        <span className="font-mono text-xs text-zinc-600">{layout.source_file}</span>
        <button onClick={() => setOpen((o) => !o)} aria-expanded={open}
          className="ml-auto rounded border border-zinc-700 px-2.5 py-1 text-xs text-zinc-300 hover:border-zinc-500">
          {open ? 'Hide' : 'Show'} field & tree inspector
        </button>
      </div>
      {layout.warnings?.length > 0 && (
        <ul className="mt-2 space-y-1">
          {layout.warnings.map((m, i) => <li key={i} className="text-xs text-amber-300">Warning: {m}</li>)}
        </ul>
      )}
      <div className="mt-3">
        <div className="flex h-7 w-full overflow-hidden rounded border border-zinc-800 bg-zinc-950" role="img" aria-label={`Record ruler, ${w} bytes`}>
          {leaves.map((f, i) => (
            <div key={f.path} title={`${f.name}  bytes ${f.start_byte}–${f.end_byte}  ${f.pic || ''} ${f.usage || ''}`}
              style={{ width: `${(f.byte_length / w) * 100}%`, minWidth: 3 }}
              className={`${f.name === 'FILLER' ? 'bg-zinc-800' : COLORS[i % COLORS.length]} ${activeField === f.name ? 'outline outline-2 -outline-offset-2 outline-rose-400' : ''} border-r border-zinc-950 last:border-r-0`} />
          ))}
        </div>
        <div className="mt-1 flex justify-between font-mono text-[10px] text-zinc-600"><span>1</span><span>{Math.round(w / 2)}</span><span>{w}</span></div>
      </div>
      {open && (
        <div className="mt-3 grid gap-4 lg:grid-cols-[2fr_1fr]">
          <div className="overflow-x-auto">
            <table className="w-full text-left font-mono text-xs">
              <thead className="text-zinc-500"><tr>{['Lvl', 'Field', 'PIC', 'Usage', 'Bytes', 'Len', 'Dec', 'Flags'].map((h) => <th key={h} className="px-2 py-1 font-normal">{h}</th>)}</tr></thead>
              <tbody>
                {layout.fields.map((f) => (
                  <tr key={f.path} className={`border-t border-zinc-800 ${activeField === f.name ? 'bg-rose-500/10' : ''}`}>
                    <td className="px-2 py-1 text-zinc-500">{f.level}</td>
                    <td className="px-2 py-1 text-zinc-200" title={f.path}>{f.name}</td>
                    <td className="px-2 py-1 text-zinc-400">{f.pic || '—'}</td>
                    <td className={`px-2 py-1 ${f.usage === 'COMP-3' ? 'text-amber-300' : 'text-zinc-400'}`}>{f.usage || '—'}</td>
                    <td className="px-2 py-1 text-emerald-300">{f.start_byte}–{f.end_byte}</td>
                    <td className="px-2 py-1 text-zinc-400">{f.byte_length}</td>
                    <td className="px-2 py-1 text-zinc-400">{f.decimal_places}</td>
                    <td className="px-2 py-1 text-amber-300">{f.flags?.join(', ')}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <ul className="rounded border border-zinc-800 bg-zinc-950 p-3"><TreeNode node={layout.tree} /></ul>
        </div>
      )}
    </section>
  );
}

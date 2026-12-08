import React from 'react';

function TreeNode({ node, depth = 0 }) {
  return (
    <li>
      <div className="py-0.5 font-mono text-[12px] text-wellT1" style={{ paddingLeft: depth * 16 }}>
        <span className="text-wellT2">{String(node.level).padStart(2, '0')}</span>{' '}
        <span className={node.is_group ? 'font-semibold text-teal' : 'text-wellT1'}>{node.name}</span>
        {node.pic && <span className="ml-2 text-[10px] text-wellT2">{node.pic}</span>}
        {node.start_byte != null && (
          <span className="tnum ml-2 text-[10px] text-signal">
            [{node.start_byte}–{node.end_byte}]
          </span>
        )}
      </div>
      {node.children?.length > 0 && (
        <ul>
          {node.children.map((c, i) => (
            <TreeNode key={c.path || i} node={c} depth={depth + 1} />
          ))}
        </ul>
      )}
    </li>
  );
}

export function FieldTable({ layout, activeField }) {
  const fields = layout?.fields || [];
  return (
    <table className="w-full text-left font-mono text-[11px]">
      <thead className="sticky top-0 z-10 border-b border-wellEdge bg-wellHead text-wellT2">
        <tr>
          {['Field', 'PIC', 'Usage', 'Bytes'].map((h) => (
            <th key={h} className="px-3 py-1.5 text-[10px] font-semibold uppercase tracking-[0.06em]">
              {h}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {fields.map((f) => (
          <tr
            key={f.path}
            className={`tx border-t border-wellEdge/80 hover:bg-wellElev/60 ${
              activeField === f.name ? 'bg-err/15 shadow-[inset_2px_0_0_#D65B61]' : ''
            }`}
            title={f.path}
          >
            <td className="px-3 py-2 align-top">
              <div>
                <span className="text-wellT2">{String(f.level).padStart(2, '0')}</span>{' '}
                <span className="font-medium text-wellT1">{f.name}</span>
              </div>
              <div className="tnum mt-0.5 text-[10px] text-wellT2">
                len {f.byte_length} · dec {f.decimal_places ?? 0}
                {f.sign ? ' · signed' : ''}
                {f.flags?.length ? ` · ${f.flags.join(', ')}` : ''}
              </div>
              <div className="truncate text-[10px] text-wellT2/65">{f.path}</div>
            </td>
            <td className="px-3 py-2 align-top text-wellT2">{f.pic || '—'}</td>
            <td className={`px-3 py-2 align-top ${f.usage === 'COMP-3' ? 'font-semibold text-teal' : 'text-wellT2'}`}>
              {f.usage || '—'}
            </td>
            <td className="tnum px-3 py-2 align-top font-medium text-signal">
              {f.start_byte}–{f.end_byte}
            </td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export const TreeView = ({ tree }) =>
  tree ? (
    <ul className="p-3">
      <TreeNode node={tree} />
    </ul>
  ) : (
    <p className="p-3 text-[12px] text-wellT2">No record tree available.</p>
  );

import React from 'react';

// Segmented bar from layout.record_width + layout.fields[] (1-based inclusive). `bytes` = [start, end] of a selected mismatch.
export default function ByteRuler({ layout, activeField, bytes }) {
  const w = layout?.record_width || 1;
  const leaves = (layout?.fields || []).filter((f) => !f.is_group);
  const pos = (b) => `${((b - 1) / w) * 100}%`;
  const ticks = [1, Math.round(w / 4), Math.round(w / 2), Math.round((3 * w) / 4), w];

  return (
    <div>
      <div className="relative h-8 overflow-hidden rounded border border-wellEdge bg-well" role="img" aria-label={`Record ruler, ${w} bytes`}>
        <div className="flex h-full">
          {leaves.map((f) => {
            const pct = (f.byte_length / w) * 100;
            const filler = /FILLER/.test(f.name);
            const c3 = f.usage === 'COMP-3';
            const cls = filler
              ? 'hatch bg-well'
              : c3
                ? 'bg-teal/30'
                : f.sign
                  ? 'bg-signal/25'
                  : 'bg-wellElev';
            const textCls = c3 ? 'text-teal' : f.sign ? 'text-signal' : 'text-wellT2';

            return (
              <div
                key={f.path}
                title={`${f.name}\nbytes ${f.start_byte}–${f.end_byte} (${f.byte_length}B)\n${f.pic || ''} ${f.usage || ''}`}
                style={{ width: `${pct}%`, minWidth: 2 }}
                className={`tx relative overflow-hidden border-r border-well last:border-r-0 ${cls} ${
                  activeField === f.name ? 'ring-1 ring-inset ring-wellT1' : ''
                }`}
              >
                {pct > 8 && (
                  <span className={`absolute inset-x-1 top-1/2 -translate-y-1/2 truncate font-mono text-[9px] font-medium ${textCls}`}>
                    {f.name}
                  </span>
                )}
              </div>
            );
          })}
        </div>
        {bytes && (
          <div
            className="pointer-events-none absolute inset-y-0 animate-pulse border-2 border-err bg-err/30"
            style={{ left: pos(bytes[0]), width: `${((bytes[1] - bytes[0] + 1) / w) * 100}%`, minWidth: 4 }}
            aria-label={`Mismatch bytes ${bytes[0]}–${bytes[1]}`}
          />
        )}
      </div>

      <div className="relative mt-1 h-3.5 font-mono text-[9px] text-wellT2">
        {ticks.map((t, i) => (
          <span
            key={i}
            className="tnum absolute"
            style={{
              left: pos(t),
              transform: i === 4 ? 'translateX(-100%)' : i ? 'translateX(-50%)' : 'none',
            }}
          >
            {t}
          </span>
        ))}
      </div>

      <div className="mt-1.5 flex flex-wrap items-center gap-3 text-[10px] text-wellT2">
        <span className="inline-flex items-center gap-1.5">
          <i className="inline-block h-2 w-2 rounded-sm bg-teal/40 ring-1 ring-teal/50" />
          COMP-3
        </span>
        <span className="inline-flex items-center gap-1.5">
          <i className="inline-block h-2 w-2 rounded-sm bg-signal/35 ring-1 ring-signal/50" />
          Signed
        </span>
        <span className="inline-flex items-center gap-1.5">
          <i className="inline-block h-2 w-2 rounded-sm bg-wellElev ring-1 ring-wellEdge" />
          Standard
        </span>
        <span className="inline-flex items-center gap-1.5">
          <i className="hatch inline-block h-2 w-2 rounded-sm ring-1 ring-wellEdge" />
          FILLER
        </span>
        {bytes && (
          <span className="ml-auto font-mono text-[10px] text-err">
            Divergence: B{bytes[0]}–{bytes[1]}
          </span>
        )}
      </div>
    </div>
  );
}

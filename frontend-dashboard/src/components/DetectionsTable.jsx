import React, { useMemo, useState } from 'react';
import { Eye, Search } from 'lucide-react';

export default function DetectionsTable({ survey, onJumpToFrame, onPreviewFrame }) {
  const [filter, setFilter] = useState('all');
  const [query, setQuery] = useState('');
  const [sortBy, setSortBy] = useState('distance');
  if (!survey) return null;

  const allItems = useMemo(() => {
    const defects = (survey.defects || []).map((d) => ({ ...d, category: 'defect' }));
    const assets = (survey.assets || []).map((a) => ({ ...a, category: 'asset' }));
    return [...defects, ...assets].sort(
      (a, b) => Number(a.distanceM ?? a.distance_m ?? 0) - Number(b.distanceM ?? b.distance_m ?? 0)
    );
  }, [survey]);

  const labels = useMemo(() => {
    const set = new Set(allItems.map((i) => i.label));
    return ['all', ...Array.from(set)];
  }, [allItems]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    const filtered = allItems.filter((i) => {
      if (filter !== 'all' && i.label !== filter) return false;
      if (!q) return true;
      return (
        String(i.label || '').toLowerCase().replace('_', ' ').includes(q) ||
        String(i.category || '').toLowerCase().includes(q)
      );
    });
    if (sortBy === 'confidence') {
      return [...filtered].sort((a, b) => Number(b.confidence || 0) - Number(a.confidence || 0));
    }
    return [...filtered].sort(
      (a, b) => Number(a.distanceM ?? a.distance_m ?? 0) - Number(b.distanceM ?? b.distance_m ?? 0)
    );
  }, [allItems, filter, query, sortBy]);

  const handleInspect = (item) => {
    if (onJumpToFrame && item.frameUrl) {
      const idx = (survey.widthProfile || []).findIndex(
        (wp) => (wp.frame_url ?? wp.frameUrl) === item.frameUrl
      );
      if (idx >= 0) {
        onJumpToFrame(idx);
        return;
      }
    }
    if (onPreviewFrame && item.frameUrl) {
      onPreviewFrame({
        title: `${item.label.replace('_', ' ').toUpperCase()} (${(item.confidence * 100).toFixed(0)}%)`,
        subtitle: `Distance ${Number(item.distanceM ?? item.distance_m ?? 0).toFixed(1)} m`,
        url: item.frameUrl,
      });
    }
  };

  return (
    <div className="surface-card overflow-hidden">
      <div
        className="px-4 py-3 border-b flex items-center justify-between gap-2 flex-wrap"
        style={{ borderColor: 'var(--border-color)', background: 'var(--bg-subtle)' }}
      >
        <div className="flex items-center gap-1.5 flex-wrap">
          {labels.map((lbl) => {
            const active = filter === lbl;
            const count = lbl === 'all' ? allItems.length : allItems.filter((i) => i.label === lbl).length;
            return (
              <button
                key={lbl}
                type="button"
                onClick={() => setFilter(lbl)}
                className="px-2.5 py-1 rounded-full text-[11px] font-semibold capitalize transition border"
                style={
                  active
                    ? { background: 'var(--accent)', color: 'var(--accent-fg)', borderColor: 'var(--accent)' }
                    : { background: 'var(--bg-surface)', color: 'var(--text-secondary)', borderColor: 'var(--border-color)' }
                }
              >
                {lbl === 'all' ? 'All' : lbl.replace('_', ' ')} ({count})
              </button>
            );
          })}
        </div>

        <div className="flex items-center gap-2 shrink-0">
          <div
            className="flex items-center gap-1.5 px-2.5 py-1 rounded-lg border"
            style={{ background: 'var(--bg-surface)', borderColor: 'var(--border-color)' }}
          >
            <Search className="w-3.5 h-3.5" style={{ color: 'var(--text-muted)' }} />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search detections..."
              aria-label="Search detections"
              className="text-xs bg-transparent outline-none w-32 sm:w-40"
              style={{ color: 'var(--text-primary)' }}
            />
          </div>
          <select
            aria-label="Sort detections"
            value={sortBy}
            onChange={(e) => setSortBy(e.target.value)}
            className="text-xs font-semibold rounded-lg px-2.5 py-1 border outline-none"
            style={{
              background: 'var(--bg-surface)',
              borderColor: 'var(--border-color)',
              color: 'var(--text-primary)',
            }}
          >
            <option value="distance">Sort: Distance</option>
            <option value="confidence">Sort: Confidence</option>
          </select>
        </div>
      </div>

      <div className="overflow-x-auto max-h-[280px] overflow-y-auto">
        <table className="w-full text-xs text-left">
          <thead
            className="uppercase text-[10px] sticky top-0 border-b"
            style={{
              background: 'var(--bg-subtle)',
              color: 'var(--text-muted)',
              borderColor: 'var(--border-color)',
            }}
          >
            <tr>
              <th className="px-4 py-2">Type</th>
              <th className="px-3 py-2">Category</th>
              <th className="px-3 py-2">Confidence</th>
              <th className="px-3 py-2">Distance</th>
              <th className="px-3 py-2">Coordinates</th>
              <th className="px-3 py-2 text-right">Frame</th>
            </tr>
          </thead>
          <tbody className="divide-y" style={{ borderColor: 'var(--border-color)' }}>
            {visible.length === 0 ? (
              <tr>
                <td colSpan={6} className="px-4 py-6 text-center" style={{ color: 'var(--text-muted)' }}>
                  No detections match this filter.
                </td>
              </tr>
            ) : (
              visible.map((item) => {
                const isDefect = item.category === 'defect';
                return (
                  <tr key={item.id} className="transition hover:bg-[#f3ece0]/70">
                    <td className="px-4 py-2 font-semibold capitalize" style={{ color: 'var(--text-primary)' }}>
                      {item.label.replace('_', ' ')}
                    </td>
                    <td className="px-3 py-2">
                      <span
                        className="px-2 py-0.5 rounded-full text-[10px] font-semibold capitalize"
                        style={
                          isDefect
                            ? { background: 'var(--status-poor-soft)', color: 'var(--status-poor)' }
                            : { background: 'var(--accent-soft)', color: 'var(--text-secondary)' }
                        }
                      >
                        {item.category}
                      </span>
                    </td>
                    <td className="px-3 py-2 tabular-nums">{(item.confidence * 100).toFixed(0)}%</td>
                    <td className="px-3 py-2 tabular-nums">
                      {Number(item.distanceM ?? item.distance_m ?? 0).toFixed(1)} m
                    </td>
                    <td className="px-3 py-2 font-mono text-[11px]" style={{ color: 'var(--text-secondary)' }}>
                      {item.lat || item.lon ? (
                        `${Number(item.lat).toFixed(5)}, ${Number(item.lon).toFixed(5)}`
                      ) : (
                        <span className="font-sans italic" style={{ color: 'var(--text-muted)' }}>No GPS</span>
                      )}
                    </td>
                    <td className="px-3 py-2 text-right">
                      {item.frameUrl ? (
                        <button
                          type="button"
                          onClick={() => handleInspect(item)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md border text-[11px] font-medium transition"
                          style={{
                            borderColor: 'var(--border-color)',
                            background: 'var(--bg-surface)',
                            color: 'var(--text-primary)',
                          }}
                        >
                          <Eye className="w-3 h-3" />
                          Inspect
                        </button>
                      ) : (
                        <span style={{ color: 'var(--text-muted)' }}>—</span>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}

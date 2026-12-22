import React from 'react';
import { History, Route } from 'lucide-react';

const badgeColors = {
  Good: 'bg-emerald-100 text-emerald-800 border-emerald-200',
  Fair: 'bg-amber-100 text-amber-800 border-amber-200',
  Poor: 'bg-red-100 text-red-800 border-red-200',
};

export default function SurveyList({ surveys, selectedId, onSelect }) {
  return (
    <aside className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center gap-2">
        <History className="w-4 h-4 text-drda-blue" />
        <h2 className="text-sm font-semibold text-slate-800">Survey Registry</h2>
      </div>
      <div className="divide-y divide-slate-100 max-h-[280px] overflow-y-auto">
        {surveys.length === 0 ? (
          <div className="p-4 text-xs text-slate-500 text-center">
            No processed surveys yet. Upload a road survey video above to begin.
          </div>
        ) : (
          surveys.map((s) => {
            const active = s.id === selectedId;
            return (
              <button
                key={s.id}
                type="button"
                onClick={() => onSelect(s.id)}
                className={`w-full text-left px-4 py-2.5 transition hover:bg-slate-50 ${
                  active ? 'bg-blue-50/70 border-l-4 border-drda-blue' : ''
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="text-xs font-semibold text-slate-800 truncate flex items-center gap-1.5">
                      <Route className="w-3.5 h-3.5 text-drda-blue shrink-0" />
                      {s.roadName || 'Road Survey'}
                    </div>
                    <div className="text-[11px] text-slate-500 truncate">
                      {s.panchayat && s.panchayat !== 'Video Estimate' && s.panchayat !== 'Video Estimate (No GPS)'
                        ? `${s.panchayat} · `
                        : ''}
                      {s.totalLengthM?.toFixed(0)} m
                    </div>
                  </div>
                  <span
                    className={`shrink-0 text-[10px] font-semibold px-2 py-0.5 rounded-full border ${
                      badgeColors[s.roadCondition] || badgeColors.Fair
                    }`}
                  >
                    {s.roadCondition || 'Fair'}
                  </span>
                </div>
                <div className="mt-1 flex items-center gap-3 text-[11px] text-slate-500">
                  <span>Avg {s.avgWidthM?.toFixed(2)} m</span>
                  <span className="text-red-600">{s.defectCount ?? 0} defects</span>
                  <span className="text-blue-600">{s.assetCount ?? 0} assets</span>
                </div>
              </button>
            );
          })
        )}
      </div>
    </aside>
  );
}

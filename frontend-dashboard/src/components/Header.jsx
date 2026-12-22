import React from 'react';
import { Plus } from 'lucide-react';

export default function Header({ surveys = [], selectedId, onSelectSurvey, onNewSurvey }) {
  return (
    <header
      className="sticky top-0 z-30 border-b backdrop-blur-md"
      style={{
        background: 'color-mix(in srgb, var(--bg-surface) 94%, transparent)',
        borderColor: 'var(--border-color)',
      }}
    >
      <div className="max-w-[1440px] mx-auto px-5 sm:px-8 h-18 py-2.5 flex items-center justify-between gap-4">
        <div className="flex items-center gap-3.5 min-w-0">
          <div
            className="w-12 h-11 rounded-xl flex items-center justify-center shrink-0 overflow-hidden border p-1"
            style={{
              background: 'var(--ivory)',
              borderColor: 'var(--border-color)',
            }}
          >
            <img
              src="/salai-vision-logo.png"
              alt="Salai Vision சாலை விஷன் Logo"
              className="w-full h-full object-contain"
            />
          </div>
          <div className="min-w-0 leading-tight">
            <h1
              className="font-display text-lg sm:text-xl font-extrabold tracking-tight truncate flex items-baseline gap-2.5"
              style={{ color: 'var(--charcoal)' }}
            >
              <span>Salai Vision</span>
              <span
                className="text-sm sm:text-base font-bold tracking-normal"
                style={{ color: 'var(--accent)' }}
              >
                சாலை விஷன்
              </span>
            </h1>
          </div>
        </div>

        <div className="flex items-center gap-3 shrink-0">
          {surveys.length > 0 && (
            <select
              aria-label="Select survey"
              value={selectedId || ''}
              onChange={(e) => onSelectSurvey(e.target.value)}
              className="hidden sm:block text-xs font-semibold rounded-xl px-3.5 py-2 max-w-[260px] truncate outline-none border"
              style={{
                background: 'var(--bg-subtle)',
                borderColor: 'var(--border-color)',
                color: 'var(--text-primary)',
              }}
            >
              {surveys.map((s) => (
                <option key={s.id} value={s.id}>
                  {(s.roadName || 'Road Survey')} · {Number(s.totalLengthM || 0).toFixed(0)} m
                </option>
              ))}
            </select>
          )}
          <button
            type="button"
            onClick={onNewSurvey}
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl text-xs sm:text-sm font-bold tracking-tight transition hover:opacity-95 shadow-sm"
            style={{ background: 'var(--accent)', color: 'var(--accent-fg)' }}
          >
            <Plus className="w-4 h-4 stroke-[2.5]" />
            New Survey
          </button>
        </div>
      </div>
      <div
        className="h-[3px] w-full"
        style={{
          background: 'linear-gradient(90deg, var(--accent) 0%, var(--gold) 55%, var(--charcoal) 100%)',
        }}
      />
    </header>
  );
}

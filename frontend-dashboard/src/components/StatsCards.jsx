import React from 'react';
import { Route, MoveHorizontal, AlertTriangle, Landmark, ShieldCheck } from 'lucide-react';

export default function StatsCards({ survey }) {
  if (!survey) return null;

  const lengthM = Number(survey.totalLengthM || 0);
  const lengthUnc = survey.lengthUncertaintyM != null ? Number(survey.lengthUncertaintyM) : null;
  const trackConf = survey.trackingConfidencePct != null ? Number(survey.trackingConfidencePct) : null;

  const avgW = Number(survey.avgWidthM || 0);
  const minW = Number(survey.minWidthM || 0);
  const maxW = Number(survey.maxWidthM || 0);
  const widthUnc = survey.widthUncertaintyM != null ? Number(survey.widthUncertaintyM) : null;
  const pitchDeg = survey.estimatedPitchDeg != null ? Number(survey.estimatedPitchDeg) : null;

  const defectCount = survey.defects?.length ?? 0;
  const assetCount = survey.assets?.length ?? 0;
  const narrowingCount = survey.narrowingAlertsCount ?? 0;

  const condition = survey.roadCondition || 'Fair';
  const condStyle =
    condition === 'Good'
      ? { color: 'var(--status-good)', bg: 'var(--status-good-soft)' }
      : condition === 'Fair'
      ? { color: 'var(--status-warn)', bg: 'var(--status-warn-soft)' }
      : { color: 'var(--status-poor)', bg: 'var(--status-poor-soft)' };

  const span = Math.max(0.5, maxW - minW);
  const avgPct = Math.max(8, Math.min(92, ((avgW - minW) / span) * 100));

  return (
    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-12 gap-5">
      {/* Hero Card: Road Length */}
      <div
        className="surface-card p-6 lg:col-span-4 flex flex-col justify-between"
        style={{ borderTop: '4px solid var(--accent)' }}
      >
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-bold uppercase tracking-widest" style={{ color: 'var(--text-secondary)' }}>
            Road Length
          </span>
          <Route className="w-4 h-4" style={{ color: 'var(--accent)' }} />
        </div>
        <div className="mt-3 flex items-baseline gap-2 tabular-nums">
          <span className="font-display text-4xl font-extrabold tracking-tight" style={{ color: 'var(--charcoal)' }}>
            {lengthM.toFixed(1)}
          </span>
          <span className="text-base font-bold" style={{ color: 'var(--accent)' }}>m</span>
          {lengthUnc !== null && (
            <span className="text-xs font-semibold" style={{ color: 'var(--text-muted)' }}>
              ±{lengthUnc.toFixed(1)}m
            </span>
          )}
        </div>
        {trackConf !== null && (
          <div className="mt-4">
            <div className="flex items-center justify-between text-[11px] font-medium mb-1.5" style={{ color: 'var(--text-secondary)' }}>
              <span>Tracking confidence</span>
              <span className="font-bold tabular-nums">{trackConf.toFixed(0)}%</span>
            </div>
            <div className="w-full h-2 rounded-full overflow-hidden" style={{ background: 'var(--bg-subtle)' }}>
              <div
                className="h-full rounded-full transition-all"
                style={{ width: `${Math.max(5, Math.min(100, trackConf))}%`, background: 'var(--gold)' }}
              />
            </div>
          </div>
        )}
      </div>

      {/* Carriageway Width */}
      <div className="surface-card p-6 lg:col-span-3 flex flex-col justify-between">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-bold uppercase tracking-widest" style={{ color: 'var(--text-secondary)' }}>
            Avg Width
          </span>
          <MoveHorizontal className="w-4 h-4" style={{ color: 'var(--text-secondary)' }} />
        </div>
        <div className="mt-3 flex items-baseline gap-1.5 tabular-nums">
          <span className="font-display text-3xl font-extrabold tracking-tight" style={{ color: 'var(--charcoal)' }}>
            {avgW.toFixed(2)} m
          </span>
          {widthUnc !== null && (
            <span className="text-xs font-semibold" style={{ color: 'var(--text-muted)' }}>±{widthUnc.toFixed(2)}</span>
          )}
        </div>
        <div className="mt-4">
          <div className="relative w-full h-2 rounded-full" style={{ background: 'var(--bg-subtle)' }}>
            <div
              className="absolute top-1/2 -translate-y-1/2 w-3.5 h-3.5 rounded-full border-2"
              style={{
                left: `calc(${avgPct}% - 7px)`,
                background: 'var(--accent)',
                borderColor: 'var(--bg-surface)',
              }}
            />
          </div>
          <div className="flex items-center justify-between text-[11px] font-medium mt-1.5 tabular-nums" style={{ color: 'var(--text-muted)' }}>
            <span>Min {minW.toFixed(2)}m</span>
            {pitchDeg !== null && <span>{pitchDeg.toFixed(1)}°</span>}
            <span>Max {maxW.toFixed(2)}m</span>
          </div>
        </div>
      </div>

      {/* Condition */}
      <div className="surface-card p-6 lg:col-span-2 flex flex-col justify-between">
        <div className="flex items-center justify-between">
          <span className="text-[11px] font-bold uppercase tracking-widest" style={{ color: 'var(--text-secondary)' }}>
            Condition
          </span>
          <ShieldCheck className="w-4 h-4" style={{ color: condStyle.color }} />
        </div>
        <div className="mt-3">
          <span
            className="inline-flex items-center px-3.5 py-1.5 rounded-full text-sm font-extrabold"
            style={{ background: condStyle.bg, color: condStyle.color }}
          >
            {condition}
          </span>
        </div>
        <div className="text-xs font-medium mt-3 tabular-nums" style={{ color: 'var(--text-secondary)' }}>
          {narrowingCount} narrowing alert{narrowingCount === 1 ? '' : 's'}
        </div>
      </div>

      {/* Defects & Assets Split */}
      <div className="surface-card p-6 lg:col-span-3 flex flex-col justify-between">
        <span className="text-[11px] font-bold uppercase tracking-widest" style={{ color: 'var(--text-secondary)' }}>
          Detections
        </span>
        <div className="mt-3 grid grid-cols-2 gap-3">
          <div className="rounded-2xl p-3" style={{ background: 'var(--bg-subtle)' }}>
            <div className="flex items-center gap-1 text-[11px] font-semibold" style={{ color: 'var(--text-secondary)' }}>
              <AlertTriangle className="w-3.5 h-3.5" style={{ color: 'var(--status-poor)' }} />
              Defects
            </div>
            <div className="font-display text-2xl font-extrabold mt-1 tabular-nums" style={{ color: 'var(--charcoal)' }}>
              {defectCount}
            </div>
          </div>
          <div className="rounded-2xl p-3" style={{ background: 'var(--bg-subtle)' }}>
            <div className="flex items-center gap-1 text-[11px] font-semibold" style={{ color: 'var(--text-secondary)' }}>
              <Landmark className="w-3.5 h-3.5" style={{ color: 'var(--accent)' }} />
              Assets
            </div>
            <div className="font-display text-2xl font-extrabold mt-1 tabular-nums" style={{ color: 'var(--charcoal)' }}>
              {assetCount}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

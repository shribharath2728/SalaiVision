import React, { useEffect } from 'react';
import {
  ResponsiveContainer,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
} from 'recharts';
import { Activity, ChevronLeft, ChevronRight, Camera } from 'lucide-react';

export default function InspectionStudio({
  widthProfile = [],
  avgWidthM = 0,
  activeIndex = 0,
  onSelectIndex,
}) {
  const safeIndex = widthProfile.length
    ? Math.max(0, Math.min(widthProfile.length - 1, activeIndex))
    : 0;
  const activePoint = widthProfile[safeIndex] || null;

  useEffect(() => {
    const onKeyDown = (e) => {
      if (!widthProfile.length) return;
      const tag = e.target?.tagName;
      if (tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA') return;
      if (e.key === 'ArrowLeft') {
        onSelectIndex((prev) => Math.max(0, prev - 1));
      } else if (e.key === 'ArrowRight') {
        onSelectIndex((prev) => Math.min(widthProfile.length - 1, prev + 1));
      }
    };
    window.addEventListener('keydown', onKeyDown);
    return () => window.removeEventListener('keydown', onKeyDown);
  }, [widthProfile.length, onSelectIndex]);

  const data = widthProfile.map((p, idx) => ({
    idx,
    distance: Number((p.distance_m ?? p.distanceM ?? 0).toFixed(1)),
    width: Number((p.width_m ?? p.widthM ?? 0).toFixed(2)),
    alert: Boolean(p.narrowing_alert ?? p.narrowingAlert),
    dropPct: Number((p.drop_pct ?? p.dropPct ?? 0).toFixed(1)),
  }));

  const frameUrl = activePoint?.frame_url ?? activePoint?.frameUrl ?? '';
  const activeDist = Number(activePoint?.distance_m ?? activePoint?.distanceM ?? 0).toFixed(1);
  const activeWidth = Number(activePoint?.width_m ?? activePoint?.widthM ?? 0).toFixed(2);
  const activeAlert = Boolean(activePoint?.narrowing_alert ?? activePoint?.narrowingAlert);

  return (
    <div className="grid grid-cols-1 lg:grid-cols-12 gap-3.5">
      {/* Synchronized Width Profile Chart */}
      <div className="surface-card lg:col-span-7 overflow-hidden flex flex-col">
        <div
          className="px-4 py-3 border-b flex items-center justify-between gap-2"
          style={{ borderColor: 'var(--border-color)', background: 'var(--bg-subtle)' }}
        >
          <div className="flex items-center gap-2">
            <Activity className="w-4 h-4" style={{ color: 'var(--text-secondary)' }} />
            <h3 className="text-xs font-semibold uppercase tracking-wider" style={{ color: 'var(--text-primary)' }}>
              Width Profile
            </h3>
          </div>
          <span className="text-[11px] tabular-nums" style={{ color: 'var(--text-muted)' }}>
            Click a point or use ← / → keys
          </span>
        </div>

        <div className="p-4 h-[290px]">
          {data.length === 0 ? (
            <div className="h-full flex items-center justify-center text-xs" style={{ color: 'var(--text-muted)' }}>
              No profile data available.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart
                data={data}
                margin={{ top: 10, right: 16, left: 0, bottom: 5 }}
                onClick={(state) => {
                  if (state && typeof state.activeTooltipIndex === 'number') {
                    onSelectIndex(state.activeTooltipIndex);
                  }
                }}
              >
                <defs>
                  <linearGradient id="widthGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#c4552d" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#c4552d" stopOpacity={0.02} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="#e4d9c8" />
                <XAxis dataKey="distance" tick={{ fontSize: 11, fill: '#59534b' }} unit="m" />
                <YAxis domain={['auto', 'auto']} tick={{ fontSize: 11, fill: '#59534b' }} unit="m" />
                <Tooltip
                  contentStyle={{
                    fontSize: '12px',
                    borderRadius: '10px',
                    border: '1px solid var(--border-color)',
                  }}
                  formatter={(value, _name, item) => [
                    `${value} m${item.payload.alert ? ` (-${item.payload.dropPct}%)` : ''}`,
                    'Width',
                  ]}
                  labelFormatter={(label) => `Distance: ${label} m`}
                />
                {avgWidthM > 0 && (
                  <ReferenceLine
                    y={avgWidthM}
                    stroke="#e5b22a"
                    strokeWidth={1.8}
                    strokeDasharray="4 4"
                    label={{ value: `Avg ${avgWidthM.toFixed(2)}m`, position: 'right', fill: '#b7791f', fontSize: 10 }}
                  />
                )}
                {activePoint && (
                  <ReferenceLine
                    x={data[safeIndex]?.distance}
                    stroke="#262421"
                    strokeWidth={1.5}
                    strokeOpacity={0.35}
                  />
                )}
                <Area
                  type="monotone"
                  dataKey="width"
                  stroke="#c4552d"
                  strokeWidth={2.5}
                  fillOpacity={1}
                  fill="url(#widthGrad)"
                  dot={(props) => {
                    const { cx, cy, payload, index } = props;
                    const isSelected = index === safeIndex;
                    if (isSelected) {
                      return (
                        <circle
                          key={`dot-${index}`}
                          cx={cx}
                          cy={cy}
                          r={6}
                          fill={payload?.alert ? '#b83a24' : '#c4552d'}
                          stroke="#fffdf9"
                          strokeWidth={2}
                        />
                      );
                    }
                    if (payload?.alert) {
                      return (
                        <circle
                          key={`dot-${index}`}
                          cx={cx}
                          cy={cy}
                          r={4}
                          fill="#b83a24"
                          stroke="#fffdf9"
                          strokeWidth={1.5}
                        />
                      );
                    }
                    return <circle key={`dot-${index}`} cx={cx} cy={cy} r={2} fill="#0f172a" opacity={0.65} />;
                  }}
                />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </div>
      </div>

      {/* Live Annotated Frame Inspector */}
      <div className="surface-card lg:col-span-5 overflow-hidden flex flex-col">
        <div
          className="px-4 py-3 border-b flex items-center justify-between gap-2"
          style={{ borderColor: 'var(--border-color)', background: 'var(--bg-subtle)' }}
        >
          <div className="flex items-center gap-2">
            <Camera className="w-4 h-4" style={{ color: 'var(--text-secondary)' }} />
            <h3 className="text-xs font-semibold uppercase tracking-wider" style={{ color: 'var(--text-primary)' }}>
              Frame Inspector
            </h3>
          </div>
          {widthProfile.length > 0 && (
            <div className="flex items-center gap-1 tabular-nums text-[11px]" style={{ color: 'var(--text-secondary)' }}>
              <button
                type="button"
                aria-label="Previous frame"
                onClick={() => onSelectIndex(Math.max(0, safeIndex - 1))}
                disabled={safeIndex === 0}
                className="p-1 rounded-md border disabled:opacity-35 transition"
                style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)' }}
              >
                <ChevronLeft className="w-3.5 h-3.5" />
              </button>
              <span className="px-1.5 font-medium">
                {safeIndex + 1}/{widthProfile.length}
              </span>
              <button
                type="button"
                aria-label="Next frame"
                onClick={() => onSelectIndex(Math.min(widthProfile.length - 1, safeIndex + 1))}
                disabled={safeIndex >= widthProfile.length - 1}
                className="p-1 rounded-md border disabled:opacity-35 transition"
                style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)' }}
              >
                <ChevronRight className="w-3.5 h-3.5" />
              </button>
            </div>
          )}
        </div>

        <div className="p-3 flex-1 flex flex-col justify-between gap-2.5">
          <div className="relative rounded-xl overflow-hidden h-[228px] flex items-center justify-center" style={{ background: '#1a1816' }}>
            {frameUrl ? (
              <img
                src={frameUrl}
                alt={`Frame ${safeIndex + 1}`}
                className="w-full h-full object-contain"
              />
            ) : (
              <span className="text-xs" style={{ color: 'var(--text-muted)' }}>No annotated frame</span>
            )}
          </div>
          {activePoint && (
            <div className="flex items-center justify-between text-xs px-1 tabular-nums" style={{ color: 'var(--text-secondary)' }}>
              <span>
                <strong style={{ color: 'var(--text-primary)' }}>{activeDist} m</strong> from start
              </span>
              <span className="flex items-center gap-2">
                <span>
                  Width: <strong style={{ color: 'var(--text-primary)' }}>{activeWidth} m</strong>
                </span>
                {activeAlert && (
                  <span
                    className="px-2 py-0.5 rounded-full text-[10px] font-semibold"
                    style={{ background: 'var(--status-poor-soft)', color: 'var(--status-poor)' }}
                  >
                    Narrowing
                  </span>
                )}
              </span>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}

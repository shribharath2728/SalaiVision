import React from 'react';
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
import { Activity } from 'lucide-react';

export default function WidthProfileChart({ widthProfile = [], avgWidthM = 0 }) {
  const data = widthProfile.map((p) => ({
    distance: Number((p.distance_m ?? p.distanceM ?? 0).toFixed(1)),
    width: Number((p.width_m ?? p.widthM ?? 0).toFixed(2)),
    alert: Boolean(p.narrowing_alert ?? p.narrowingAlert),
    dropPct: Number((p.drop_pct ?? p.dropPct ?? 0).toFixed(1)),
  }));

  return (
    <div className="bg-white rounded-xl border border-slate-200 shadow-sm overflow-hidden">
      <div className="px-4 py-3 bg-slate-50 border-b border-slate-200 flex items-center justify-between">
        <div className="flex items-center gap-2">
          <Activity className="w-4 h-4 text-drda-blue" />
          <h3 className="text-sm font-semibold text-slate-800">
            Carriageway Width Profile (Distance vs. Width)
          </h3>
        </div>
        <span className="text-[11px] text-slate-500">
          Avg: <strong className="text-slate-800">{Number(avgWidthM).toFixed(2)} m</strong>
        </span>
      </div>
      <div className="p-4 h-[260px]">
        {data.length === 0 ? (
          <div className="h-full flex items-center justify-center text-xs text-slate-400">
            No width profile data available.
          </div>
        ) : (
          <ResponsiveContainer width="100%" height="100%">
            <AreaChart data={data} margin={{ top: 10, right: 16, left: 0, bottom: 5 }}>
              <defs>
                <linearGradient id="widthGrad" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#1a4971" stopOpacity={0.35} />
                  <stop offset="95%" stopColor="#1a4971" stopOpacity={0.03} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
              <XAxis
                dataKey="distance"
                tick={{ fontSize: 11, fill: '#475569' }}
                unit="m"
              />
              <YAxis
                domain={['auto', 'auto']}
                tick={{ fontSize: 11, fill: '#475569' }}
                unit="m"
              />
              <Tooltip
                contentStyle={{
                  fontSize: '12px',
                  borderRadius: '8px',
                  border: '1px solid #cbd5e1',
                }}
                formatter={(value, _name, item) => [
                  `${value} m${item.payload.alert ? ` (Narrowing -${item.payload.dropPct}%)` : ''}`,
                  'Width',
                ]}
                labelFormatter={(label) => `Distance: ${label} m`}
              />
              {avgWidthM > 0 && (
                <ReferenceLine
                  y={avgWidthM}
                  stroke="#059669"
                  strokeDasharray="4 4"
                  label={{
                    value: `Avg ${avgWidthM.toFixed(2)}m`,
                    position: 'right',
                    fill: '#059669',
                    fontSize: 10,
                  }}
                />
              )}
              <Area
                type="monotone"
                dataKey="width"
                stroke="#1a4971"
                strokeWidth={2.5}
                fillOpacity={1}
                fill="url(#widthGrad)"
                dot={(props) => {
                  const { cx, cy, payload } = props;
                  if (!payload?.alert) {
                    return <circle key={props.key} cx={cx} cy={cy} r={2.5} fill="#1a4971" />;
                  }
                  return (
                    <circle
                      key={props.key}
                      cx={cx}
                      cy={cy}
                      r={5.5}
                      fill="#ef4444"
                      stroke="#fff"
                      strokeWidth={1.5}
                    />
                  );
                }}
              />
            </AreaChart>
          </ResponsiveContainer>
        )}
      </div>
    </div>
  );
}

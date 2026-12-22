import React from 'react';
import { Download, Globe, Map, Trash2, FileSpreadsheet } from 'lucide-react';
import { getExportUrl } from '../api';

function escapeCsvCell(value) {
  const str = String(value ?? '');
  return /[",\n]/.test(str) ? `"${str.replace(/"/g, '""')}"` : str;
}

function downloadSurveyCsv(survey) {
  const rows = [
    ['RecordType', 'Label', 'Category', 'Confidence', 'Distance_m', 'Width_m', 'Lat', 'Lon', 'Severity'],
  ];

  (survey.defects || []).forEach((d) => {
    rows.push([
      'detection',
      d.label || '',
      'defect',
      d.confidence != null ? (d.confidence * 100).toFixed(1) + '%' : '',
      Number(d.distanceM ?? d.distance_m ?? 0).toFixed(2),
      '',
      d.lat ?? '',
      d.lon ?? '',
      d.severity || '',
    ]);
  });

  (survey.assets || []).forEach((a) => {
    rows.push([
      'detection',
      a.label || '',
      'asset',
      a.confidence != null ? (a.confidence * 100).toFixed(1) + '%' : '',
      Number(a.distanceM ?? a.distance_m ?? 0).toFixed(2),
      '',
      a.lat ?? '',
      a.lon ?? '',
      '',
    ]);
  });

  (survey.widthProfile || []).forEach((wp) => {
    rows.push([
      'width_profile',
      wp.narrowing_alert || wp.narrowingAlert ? 'narrowing_alert' : 'normal',
      'profile',
      '',
      Number(wp.distance_m ?? wp.distanceM ?? 0).toFixed(2),
      Number(wp.width_m ?? wp.widthM ?? 0).toFixed(2),
      wp.lat ?? '',
      wp.lon ?? '',
      '',
    ]);
  });

  const csv = rows.map((r) => r.map(escapeCsvCell).join(',')).join('\n');
  const blob = new Blob([csv], { type: 'text/csv;charset=utf-8;' });
  const url = URL.createObjectURL(blob);
  const a = document.createElement('a');
  a.href = url;
  a.download = `salai-vision-${survey.id || 'survey'}.csv`;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

export default function ExportBar({ survey, onDelete }) {
  if (!survey) return null;

  return (
    <div className="surface-card px-6 py-4 flex flex-wrap items-center justify-between gap-4">
      <div className="flex items-center gap-3 flex-wrap min-w-0">
        <h2 className="font-display text-base font-extrabold tracking-tight truncate" style={{ color: 'var(--charcoal)' }}>
          {survey.roadName || 'Road Survey'}
        </h2>
        <span className="text-xs font-semibold tabular-nums" style={{ color: 'var(--text-muted)' }}>
          {survey.framesProcessed ? `${survey.framesProcessed} frames` : ''}
        </span>
      </div>

      <div className="flex items-center gap-2 flex-wrap">
        <button
          type="button"
          onClick={() => downloadSurveyCsv(survey)}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold border transition hover:bg-[#f9eae3]"
          style={{
            borderColor: 'var(--border-color)',
            background: 'var(--bg-subtle)',
            color: 'var(--accent)',
          }}
        >
          <FileSpreadsheet className="w-3.5 h-3.5" />
          CSV
        </button>
        <a
          href={getExportUrl(survey.id, 'geojson')}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition"
          style={{
            borderColor: 'var(--border-color)',
            background: 'var(--bg-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          <Download className="w-3.5 h-3.5" />
          GeoJSON
        </a>
        <a
          href={getExportUrl(survey.id, 'kml')}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition"
          style={{
            borderColor: 'var(--border-color)',
            background: 'var(--bg-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          <Map className="w-3.5 h-3.5" />
          KML
        </a>
        <a
          href={getExportUrl(survey.id, 'kmz')}
          className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium border transition"
          style={{
            borderColor: 'var(--border-color)',
            background: 'var(--bg-subtle)',
            color: 'var(--text-primary)',
          }}
        >
          <Globe className="w-3.5 h-3.5" />
          KMZ
        </a>
        {onDelete && (
          <button
            type="button"
            onClick={() => onDelete(survey.id)}
            className="inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-lg text-xs font-medium border transition"
            style={{
              borderColor: 'var(--border-color)',
              color: 'var(--status-poor)',
              background: 'var(--status-poor-soft)',
            }}
            title="Delete survey"
          >
            <Trash2 className="w-3.5 h-3.5" />
            Delete
          </button>
        )}
      </div>
    </div>
  );
}

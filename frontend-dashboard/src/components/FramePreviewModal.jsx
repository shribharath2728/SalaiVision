import React from 'react';
import { X, Camera } from 'lucide-react';

export default function FramePreviewModal({ frame, onClose }) {
  if (!frame) return null;

  return (
    <div
      className="fixed inset-0 z-50 backdrop-blur-sm flex items-center justify-center p-4"
      style={{ background: 'rgba(38, 36, 33, 0.78)' }}
      onClick={onClose}
    >
      <div
        className="rounded-2xl max-w-3xl w-full overflow-hidden shadow-2xl border"
        style={{ background: 'var(--bg-surface)', borderColor: 'var(--border-color)' }}
        onClick={(e) => e.stopPropagation()}
      >
        <div className="px-5 py-3.5 text-white flex items-center justify-between" style={{ background: 'var(--charcoal)' }}>
          <div className="flex items-center gap-2">
            <Camera className="w-4 h-4 text-amber-400" />
            <div>
              <h4 className="text-sm font-semibold">{frame.title}</h4>
              {frame.subtitle && (
                <p className="text-[11px]" style={{ color: 'var(--gold-soft)' }}>{frame.subtitle}</p>
              )}
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1 rounded-md hover:bg-white/15 transition"
          >
            <X className="w-5 h-5" />
          </button>
        </div>
        <div className="p-4 flex items-center justify-center" style={{ background: '#1a1816' }}>
          <img
            src={frame.url}
            alt={frame.title}
            className="max-h-[70vh] w-auto rounded-md object-contain"
          />
        </div>
      </div>
    </div>
  );
}

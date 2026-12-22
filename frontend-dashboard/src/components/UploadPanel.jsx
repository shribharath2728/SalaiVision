import React, { useState } from 'react';
import { UploadCloud, Loader2, Film, FileJson, Smartphone, ChevronDown, ChevronUp, X, Ruler } from 'lucide-react';
import {
  PHONE_CAMERA_PRESETS,
  MOUNT_POSITION_PRESETS,
  estimateFocalPxFor720p,
} from '../data/cameraPresets';

export default function UploadPanel({ onSubmit, onClose, isUploading, error }) {
  const [videoFile, setVideoFile] = useState(null);
  const [isDragging, setIsDragging] = useState(false);
  const [telemetryFile, setTelemetryFile] = useState(null);
  const [surveyorName, setSurveyorName] = useState('');
  const [phoneModel, setPhoneModel] = useState('generic_smartphone');
  const [mountPosition, setMountPosition] = useState('two_wheeler_handlebar');
  const [referenceLengthM, setReferenceLengthM] = useState('');
  const [referenceWidthM, setReferenceWidthM] = useState('');
  const [showAdvanced, setShowAdvanced] = useState(false);
  const [focalCustomized, setFocalCustomized] = useState(false);

  const defaultMount = MOUNT_POSITION_PRESETS[0];
  const defaultPhone = PHONE_CAMERA_PRESETS[0];
  const [mountHeightM, setMountHeightM] = useState(String(defaultMount.mountHeightM));
  const [pitchDeg, setPitchDeg] = useState(String(defaultMount.pitchDeg));
  const [focalLengthPx, setFocalLengthPx] = useState(String(estimateFocalPxFor720p(defaultPhone.hfovDeg)));

  const handlePhoneChange = (id) => {
    setPhoneModel(id);
    setFocalCustomized(false);
    const preset = PHONE_CAMERA_PRESETS.find((p) => p.id === id);
    if (preset) {
      setFocalLengthPx(String(estimateFocalPxFor720p(preset.hfovDeg)));
    }
  };

  const handleMountChange = (id) => {
    setMountPosition(id);
    const preset = MOUNT_POSITION_PRESETS.find((m) => m.id === id);
    if (preset) {
      setMountHeightM(String(preset.mountHeightM));
      setPitchDeg(String(preset.pitchDeg));
    }
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setIsDragging(false);
    const file = e.dataTransfer?.files?.[0];
    if (file) setVideoFile(file);
  };

  const selectedPhone = PHONE_CAMERA_PRESETS.find((p) => p.id === phoneModel) || defaultPhone;
  const selectedMount = MOUNT_POSITION_PRESETS.find((m) => m.id === mountPosition) || defaultMount;

  const handleSubmit = (e) => {
    e.preventDefault();
    if (!videoFile) return;
    onSubmit({
      videoFile,
      telemetryFile: telemetryFile || null,
      surveyorName: surveyorName.trim(),
      phoneModel: focalCustomized ? 'custom' : phoneModel,
      mountPosition,
      mountHeightM: parseFloat(mountHeightM) || selectedMount.mountHeightM,
      pitchDeg: parseFloat(pitchDeg) || selectedMount.pitchDeg,
      focalLengthPx: parseFloat(focalLengthPx) || estimateFocalPxFor720p(selectedPhone.hfovDeg),
      referenceLengthM: referenceLengthM ? parseFloat(referenceLengthM) : null,
      referenceWidthM: referenceWidthM ? parseFloat(referenceWidthM) : null,
    });
  };

  return (
    <section className="surface-card overflow-hidden shadow-lg">
      <div
        className="px-5 py-3.5 border-b flex items-center justify-between gap-2"
        style={{ borderColor: 'var(--border-color)', background: 'var(--bg-subtle)' }}
      >
        <div className="flex items-center gap-2">
          <UploadCloud className="w-4 h-4" style={{ color: 'var(--text-primary)' }} />
          <h2 className="text-sm font-semibold" style={{ color: 'var(--text-primary)' }}>
            New Road Survey
          </h2>
        </div>
        {onClose && (
          <button
            type="button"
            onClick={onClose}
            aria-label="Close upload dialog"
            className="p-1.5 rounded-lg transition hover:bg-[#f3ece0]"
            style={{ color: 'var(--text-secondary)' }}
          >
            <X className="w-4 h-4" />
          </button>
        )}
      </div>

      <form onSubmit={handleSubmit} className="p-5 space-y-4">
        {/* Drag-and-drop video zone */}
        <label
          onDragOver={(e) => {
            e.preventDefault();
            setIsDragging(true);
          }}
          onDragLeave={() => setIsDragging(false)}
          onDrop={handleDrop}
          className="block rounded-xl border-2 border-dashed p-5 text-center cursor-pointer transition"
          style={{
            borderColor: isDragging || videoFile ? 'var(--accent)' : 'var(--border-color)',
            background: isDragging ? 'var(--accent-soft)' : 'var(--bg-subtle)',
          }}
        >
          <input
            type="file"
            accept="video/mp4,video/*"
            onChange={(e) => setVideoFile(e.target.files?.[0] || null)}
            className="hidden"
          />
          <Film className="w-7 h-7 mx-auto mb-1.5" style={{ color: videoFile ? 'var(--status-good)' : 'var(--text-muted)' }} />
          {videoFile ? (
            <>
              <div className="text-xs font-semibold" style={{ color: 'var(--text-primary)' }}>
                {videoFile.name}
              </div>
              <div className="text-[11px] mt-0.5 tabular-nums" style={{ color: 'var(--text-muted)' }}>
                {(videoFile.size / (1024 * 1024)).toFixed(1)} MB · Click or drop to replace
              </div>
            </>
          ) : (
            <>
              <div className="text-xs font-semibold" style={{ color: 'var(--text-primary)' }}>
                Drop survey MP4 video here or click to browse
              </div>
              <div className="text-[11px] mt-0.5" style={{ color: 'var(--text-muted)' }}>
                MP4, MOV, AVI, MKV, or WebM
              </div>
            </>
          )}
        </label>

        {/* Core fields */}
        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
          <label>
            <span className="text-[11px] font-medium flex items-center gap-1" style={{ color: 'var(--text-secondary)' }}>
              <Smartphone className="w-3 h-3" />
              Phone Model
            </span>
            <select
              value={phoneModel}
              onChange={(e) => handlePhoneChange(e.target.value)}
              className="mt-1 w-full rounded-lg border px-2.5 py-2 text-xs outline-none"
              style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)', color: 'var(--text-primary)' }}
            >
              {PHONE_CAMERA_PRESETS.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="text-[11px] font-medium" style={{ color: 'var(--text-secondary)' }}>
              Mount Position
            </span>
            <select
              value={mountPosition}
              onChange={(e) => handleMountChange(e.target.value)}
              className="mt-1 w-full rounded-lg border px-2.5 py-2 text-xs outline-none"
              style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)', color: 'var(--text-primary)' }}
            >
              {MOUNT_POSITION_PRESETS.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.label}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="text-[11px] font-medium" style={{ color: 'var(--text-secondary)' }}>
              Surveyor (Optional)
            </span>
            <input
              type="text"
              value={surveyorName}
              placeholder="Enter surveyor name"
              onChange={(e) => setSurveyorName(e.target.value)}
              className="mt-1 w-full rounded-lg border px-2.5 py-2 text-xs outline-none"
              style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)', color: 'var(--text-primary)' }}
            />
          </label>
        </div>

        {/* Known-Scale Reference Calibration */}
        <div
          className="rounded-xl border p-3.5 space-y-2.5"
          style={{ borderColor: 'var(--border-color)', background: 'var(--bg-subtle)' }}
        >
          <div className="flex items-center gap-1.5 text-[11px] font-semibold" style={{ color: 'var(--text-primary)' }}>
            <Ruler className="w-3.5 h-3.5" style={{ color: 'var(--text-secondary)' }} />
            Known-Scale Reference <span className="font-normal" style={{ color: 'var(--text-muted)' }}>(Optional — improves length &amp; width accuracy)</span>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
            <label>
              <span className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>Known Length (m)</span>
              <input
                type="number"
                step="0.5"
                min="1"
                placeholder="e.g. 100"
                value={referenceLengthM}
                onChange={(e) => setReferenceLengthM(e.target.value)}
                className="mt-0.5 w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none tabular-nums"
                style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)', color: 'var(--text-primary)' }}
              />
            </label>
            <label>
              <span className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>Known Width (m)</span>
              <input
                type="number"
                step="0.1"
                min="1"
                max="20"
                placeholder="e.g. 3.5"
                value={referenceWidthM}
                onChange={(e) => setReferenceWidthM(e.target.value)}
                className="mt-0.5 w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none tabular-nums"
                style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)', color: 'var(--text-primary)' }}
              />
            </label>
            <label>
              <span className="text-[11px] flex items-center gap-1" style={{ color: 'var(--text-secondary)' }}>
                <FileJson className="w-3 h-3" /> GPS JSON (Optional)
              </span>
              <input
                type="file"
                accept="application/json,.json"
                onChange={(e) => setTelemetryFile(e.target.files?.[0] || null)}
                className="mt-0.5 block w-full text-[11px] rounded-lg border p-1 cursor-pointer"
                style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)', color: 'var(--text-secondary)' }}
              />
            </label>
          </div>
        </div>

        {/* Advanced Camera Fine-Tune */}
        <div className="flex items-center justify-between text-[11px]" style={{ color: 'var(--text-muted)' }}>
          <span>
            {focalCustomized
              ? `Custom focal: ${focalLengthPx}px · ${mountHeightM}m · ${pitchDeg}°`
              : `${selectedPhone.eqFocalMm}mm eq. (${selectedPhone.hfovDeg}° FOV) · ${mountHeightM}m · ${pitchDeg}°`}
          </span>
          <button
            type="button"
            onClick={() => setShowAdvanced((v) => !v)}
            className="inline-flex items-center gap-1 font-medium hover:underline"
            style={{ color: 'var(--text-primary)' }}
          >
            {showAdvanced ? 'Hide fine-tune' : 'Fine-tune'}
            {showAdvanced ? <ChevronUp className="w-3 h-3" /> : <ChevronDown className="w-3 h-3" />}
          </button>
        </div>

        {showAdvanced && (
          <div className="grid grid-cols-3 gap-2.5">
            <label>
              <span className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>Mount Height (m)</span>
              <input
                type="number"
                step="0.05"
                min="0.4"
                max="3.0"
                value={mountHeightM}
                onChange={(e) => setMountHeightM(e.target.value)}
                className="mt-0.5 w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none tabular-nums"
                style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)' }}
              />
            </label>
            <label>
              <span className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>Pitch (deg)</span>
              <input
                type="number"
                step="0.5"
                min="2"
                max="30"
                value={pitchDeg}
                onChange={(e) => setPitchDeg(e.target.value)}
                className="mt-0.5 w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none tabular-nums"
                style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)' }}
              />
            </label>
            <label>
              <span className="text-[11px]" style={{ color: 'var(--text-secondary)' }}>Focal Length (px)</span>
              <input
                type="number"
                step="10"
                min="200"
                max="2500"
                value={focalLengthPx}
                onChange={(e) => {
                  setFocalLengthPx(e.target.value);
                  setFocalCustomized(true);
                }}
                className="mt-0.5 w-full rounded-lg border px-2.5 py-1.5 text-xs outline-none tabular-nums"
                style={{ borderColor: 'var(--border-color)', background: 'var(--bg-surface)' }}
              />
            </label>
          </div>
        )}

        {error && (
          <div
            className="text-xs rounded-lg px-3 py-2 border"
            style={{ background: 'var(--status-poor-soft)', color: 'var(--status-poor)', borderColor: 'var(--border-color)' }}
          >
            {error}
          </div>
        )}

        <div className="flex items-center justify-end gap-2 pt-1">
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              className="px-4 py-2 rounded-lg text-xs font-medium border transition"
              style={{ borderColor: 'var(--border-color)', color: 'var(--text-secondary)' }}
            >
              Cancel
            </button>
          )}
          <button
            type="submit"
            disabled={!videoFile || isUploading}
            className="inline-flex items-center gap-2 px-5 py-2 rounded-lg text-xs font-semibold disabled:opacity-50 disabled:cursor-not-allowed transition"
            style={{ background: 'var(--accent)', color: 'var(--accent-fg)' }}
          >
            {isUploading ? (
              <>
                <Loader2 className="w-4 h-4 animate-spin" />
                Processing Video...
              </>
            ) : (
              <>
                <UploadCloud className="w-4 h-4" />
                Run Survey
              </>
            )}
          </button>
        </div>
      </form>
    </section>
  );
}

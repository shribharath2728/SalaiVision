const API_BASE = import.meta.env.VITE_API_BASE || 'http://localhost:8080';

export async function fetchSurveys() {
  const res = await fetch(`${API_BASE}/api/surveys`);
  if (!res.ok) {
    throw new Error(`Failed to fetch surveys (${res.status})`);
  }
  return res.json();
}

export async function fetchSurveyDetail(id) {
  const res = await fetch(`${API_BASE}/api/surveys/${encodeURIComponent(id)}`);
  if (!res.ok) {
    throw new Error(`Failed to fetch survey ${id} (${res.status})`);
  }
  return res.json();
}

export async function deleteSurvey(id) {
  const res = await fetch(`${API_BASE}/api/surveys/${encodeURIComponent(id)}`, {
    method: 'DELETE',
  });
  if (!res.ok) {
    throw new Error(`Failed to delete survey (${res.status})`);
  }
  return res.json();
}

export async function uploadSurvey({
  videoFile,
  telemetryFile,
  surveyorName,
  mountHeightM,
  pitchDeg,
  focalLengthPx,
  phoneModel,
  mountPosition,
  referenceLengthM,
  referenceWidthM,
}) {
  const form = new FormData();
  form.append('video', videoFile);
  if (telemetryFile) {
    form.append('telemetry', telemetryFile);
  }
  form.append('surveyorName', surveyorName);
  form.append('mountHeightM', String(mountHeightM));
  form.append('pitchDeg', String(pitchDeg));
  form.append('focalLengthPx', String(focalLengthPx));
  if (phoneModel) {
    form.append('phoneModel', phoneModel);
  }
  if (mountPosition) {
    form.append('mountPosition', mountPosition);
  }
  if (referenceLengthM !== null && referenceLengthM !== undefined && referenceLengthM !== '') {
    form.append('referenceLengthM', String(referenceLengthM));
  }
  if (referenceWidthM !== null && referenceWidthM !== undefined && referenceWidthM !== '') {
    form.append('referenceWidthM', String(referenceWidthM));
  }

  const res = await fetch(`${API_BASE}/api/surveys/upload`, {
    method: 'POST',
    body: form,
  });

  if (!res.ok) {
    const text = await res.text();
    let msg = `Upload failed (${res.status})`;
    try {
      const parsed = JSON.parse(text);
      msg = parsed.message || parsed.detail || msg;
    } catch {
      if (text) msg = text;
    }
    throw new Error(msg);
  }
  return res.json();
}

export function getExportUrl(surveyId, format) {
  return `${API_BASE}/api/surveys/${encodeURIComponent(surveyId)}/export/${format}`;
}

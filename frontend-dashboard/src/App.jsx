import React, { useCallback, useEffect, useState } from 'react';
import Header from './components/Header';
import UploadPanel from './components/UploadPanel';
import StatsCards from './components/StatsCards';
import ExportBar from './components/ExportBar';
import InspectionStudio from './components/InspectionStudio';
import DetectionsTable from './components/DetectionsTable';
import FramePreviewModal from './components/FramePreviewModal';
import { deleteSurvey, fetchSurveys, fetchSurveyDetail, uploadSurvey } from './api';

export default function App() {
  const [surveys, setSurveys] = useState([]);
  const [activeSurvey, setActiveSurvey] = useState(null);
  const [activeFrameIdx, setActiveFrameIdx] = useState(0);
  const [showUpload, setShowUpload] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [uploadError, setUploadError] = useState('');
  const [previewFrame, setPreviewFrame] = useState(null);

  const loadSurveys = useCallback(async () => {
    try {
      const list = await fetchSurveys();
      setSurveys(list);
      if (list.length > 0 && !activeSurvey) {
        const detail = await fetchSurveyDetail(list[0].id);
        setActiveSurvey(detail);
        setActiveFrameIdx(0);
      }
    } catch {
      // Backend may not be started yet
    }
  }, [activeSurvey]);

  useEffect(() => {
    loadSurveys();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleSelectSurvey = async (id) => {
    try {
      const detail = await fetchSurveyDetail(id);
      setActiveSurvey(detail);
      setActiveFrameIdx(0);
      setUploadError('');
    } catch (err) {
      setUploadError(err.message);
    }
  };

  const handleUpload = async (payload) => {
    setIsUploading(true);
    setUploadError('');
    try {
      const saved = await uploadSurvey(payload);
      setActiveSurvey(saved);
      setActiveFrameIdx(0);
      setShowUpload(false);
      const list = await fetchSurveys();
      setSurveys(list);
    } catch (err) {
      setUploadError(err.message || 'Survey processing failed.');
    } finally {
      setIsUploading(false);
    }
  };

  const handleDelete = async (id) => {
    if (!window.confirm('Delete this survey and its stored files?')) return;
    try {
      await deleteSurvey(id);
      const list = await fetchSurveys();
      setSurveys(list);
      if (activeSurvey?.id === id) {
        if (list.length > 0) {
          const detail = await fetchSurveyDetail(list[0].id);
          setActiveSurvey(detail);
          setActiveFrameIdx(0);
        } else {
          setActiveSurvey(null);
        }
      }
    } catch (err) {
      setUploadError(err.message || 'Failed to delete survey.');
    }
  };

  return (
    <div className="min-h-screen flex flex-col" style={{ background: 'var(--bg-canvas)' }}>
      <Header
        surveys={surveys}
        selectedId={activeSurvey?.id}
        onSelectSurvey={handleSelectSurvey}
        onNewSurvey={() => {
          setUploadError('');
          setShowUpload(true);
        }}
      />

      <main className="max-w-[1440px] w-full mx-auto px-5 sm:px-8 py-8 space-y-6 flex-1">
        {activeSurvey ? (
          <>
            <ExportBar survey={activeSurvey} onDelete={handleDelete} />
            <StatsCards survey={activeSurvey} />
            <InspectionStudio
              widthProfile={activeSurvey.widthProfile || []}
              avgWidthM={activeSurvey.avgWidthM || 0}
              activeIndex={activeFrameIdx}
              onSelectIndex={setActiveFrameIdx}
            />
            <DetectionsTable
              survey={activeSurvey}
              onJumpToFrame={(idx) => {
                setActiveFrameIdx(idx);
                window.scrollTo({ top: 180, behavior: 'smooth' });
              }}
              onPreviewFrame={setPreviewFrame}
            />
          </>
        ) : (
          <div className="max-w-2xl mx-auto py-8">
            <UploadPanel
              onSubmit={handleUpload}
              isUploading={isUploading}
              error={uploadError}
            />
          </div>
        )}
      </main>

      {showUpload && (
        <div
          className="fixed inset-0 z-50 backdrop-blur-sm flex items-center justify-center p-5"
          style={{ background: 'rgba(38, 36, 33, 0.58)' }}
          onClick={() => !isUploading && setShowUpload(false)}
        >
          <div className="w-full max-w-2xl" onClick={(e) => e.stopPropagation()}>
            <UploadPanel
              onSubmit={handleUpload}
              onClose={() => !isUploading && setShowUpload(false)}
              isUploading={isUploading}
              error={uploadError}
            />
          </div>
        </div>
      )}

      <FramePreviewModal frame={previewFrame} onClose={() => setPreviewFrame(null)} />

      <footer
        className="border-t mt-8"
        style={{ background: 'var(--bg-surface)', borderColor: 'var(--border-color)' }}
      >
        <div className="max-w-[1440px] mx-auto px-5 sm:px-8 py-5 flex flex-wrap items-center justify-center gap-2.5">
          <img
            src="/salai-vision-logo.png"
            alt="Salai Vision Logo"
            className="w-7 h-6 object-contain"
          />
          <span className="font-display text-sm font-extrabold" style={{ color: 'var(--charcoal)' }}>
            Salai Vision
          </span>
          <span className="text-xs font-bold" style={{ color: 'var(--accent)' }}>
            சாலை விஷன்
          </span>
        </div>
      </footer>
    </div>
  );
}

package in.gov.drda.kkh18.service;

import com.fasterxml.jackson.core.type.TypeReference;
import com.fasterxml.jackson.databind.ObjectMapper;
import in.gov.drda.kkh18.dto.*;
import in.gov.drda.kkh18.entity.RoadAsset;
import in.gov.drda.kkh18.entity.RoadDefect;
import in.gov.drda.kkh18.entity.RoadSurvey;
import in.gov.drda.kkh18.repository.RoadAssetRepository;
import in.gov.drda.kkh18.repository.RoadDefectRepository;
import in.gov.drda.kkh18.repository.RoadSurveyRepository;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.util.*;
import java.util.regex.Pattern;

@Slf4j
@Service
@RequiredArgsConstructor
public class SurveyService {

    private static final Pattern SAFE_ID_PATTERN = Pattern.compile("^[a-zA-Z0-9_-]{1,64}$");
    private static final Set<String> ALLOWED_VIDEO_EXTENSIONS = Set.of(".mp4", ".mov", ".avi", ".mkv", ".webm");

    private final RoadSurveyRepository surveyRepository;
    private final RoadDefectRepository defectRepository;
    private final RoadAssetRepository assetRepository;
    private final AiClientService aiClientService;
    private final ObjectMapper objectMapper;

    @Value("${app.storage.uploads-dir:./uploads}")
    private String uploadsDir;

    @Value("${app.storage.ai-outputs-dir:../ai-service-python/outputs}")
    private String aiOutputsDir;

    @Value("${app.ai-service.base-url:http://localhost:8000}")
    private String aiBaseUrl;

    @Transactional
    public SurveyDetailDto uploadAndProcess(
            MultipartFile video,
            MultipartFile telemetry,
            String surveyorName,
            double mountHeightM,
            double pitchDeg,
            double focalLengthPx,
            String phoneModel,
            String mountPosition,
            Double referenceLengthM,
            Double referenceWidthM
    ) throws IOException {
        if (video == null || video.isEmpty()) {
            throw new IllegalArgumentException("Survey video file is required.");
        }
        String sanitizedVideoOrig = sanitizeFilename(video.getOriginalFilename(), "survey.mp4");
        String lowerName = sanitizedVideoOrig.toLowerCase(Locale.ROOT);
        boolean validExt = ALLOWED_VIDEO_EXTENSIONS.stream().anyMatch(lowerName::endsWith);
        if (!validExt) {
            throw new IllegalArgumentException(
                    "Unsupported video format. Allowed extensions: " + String.join(", ", ALLOWED_VIDEO_EXTENSIONS)
            );
        }

        Path uploadRoot = Paths.get(uploadsDir).toAbsolutePath().normalize();
        Files.createDirectories(uploadRoot);

        String prefix = UUID.randomUUID().toString().substring(0, 8);
        String videoName = prefix + "_" + sanitizedVideoOrig;
        Path videoPath = uploadRoot.resolve(videoName);
        video.transferTo(videoPath.toFile());

        String telemetryName = "video-only";
        Path telemetryPath = null;
        if (telemetry != null && !telemetry.isEmpty()) {
            telemetryName = prefix + "_" + sanitizeFilename(telemetry.getOriginalFilename(), "telemetry.json");
            telemetryPath = uploadRoot.resolve(telemetryName);
            telemetry.transferTo(telemetryPath.toFile());
        }

        AiProcessResponse aiResp;
        try {
            aiResp = aiClientService.processSurvey(
                    videoPath, telemetryPath, mountHeightM, pitchDeg, focalLengthPx,
                    phoneModel, mountPosition, referenceLengthM, referenceWidthM
            );
        } catch (RuntimeException ex) {
            safeDeleteFile(videoPath);
            if (telemetryPath != null) {
                safeDeleteFile(telemetryPath);
            }
            throw ex;
        }

        String geojsonStr = objectMapper.writeValueAsString(
                aiResp.getGeojson() != null ? aiResp.getGeojson() : Map.of()
        );
        String widthProfileStr = objectMapper.writeValueAsString(
                aiResp.getWidthProfile() != null ? aiResp.getWidthProfile() : List.of()
        );

        RoadSurvey survey = RoadSurvey.builder()
                .id(aiResp.getSurveyId())
                .surveyorName(surveyorName == null || surveyorName.isBlank() ? "DRDA Field Engineer" : surveyorName.trim())
                .roadName(aiResp.getRoadName())
                .village(aiResp.getVillage())
                .panchayat(aiResp.getPanchayat())
                .district(aiResp.getDistrict() != null ? aiResp.getDistrict() : "Kanniyakumari")
                .startAddress(aiResp.getStartAddress())
                .endAddress(aiResp.getEndAddress())
                .mountHeightM(mountHeightM)
                .pitchDeg(pitchDeg)
                .focalLengthPx(focalLengthPx)
                .totalLengthM(aiResp.getTotalLengthM())
                .totalLengthKm(aiResp.getTotalLengthKm())
                .avgWidthM(aiResp.getAvgWidthM())
                .minWidthM(aiResp.getMinWidthM())
                .maxWidthM(aiResp.getMaxWidthM())
                .narrowingAlertsCount(aiResp.getNarrowingAlertsCount())
                .framesProcessed(aiResp.getFramesProcessed())
                .roadCondition(aiResp.getRoadCondition())
                .modelUsed(aiResp.getModelUsed())
                .lengthUncertaintyM(aiResp.getLengthUncertaintyM())
                .widthUncertaintyM(aiResp.getWidthUncertaintyM())
                .estimatedPitchDeg(aiResp.getEstimatedPitchDeg())
                .pitchSource(aiResp.getPitchSource())
                .trackingConfidencePct(aiResp.getTrackingConfidencePct())
                .videoFilename(videoName)
                .telemetryFilename(telemetryName)
                .geojsonContent(geojsonStr)
                .widthProfileJson(widthProfileStr)
                .build();

        if (aiResp.getDetectedDefects() != null) {
            for (AiProcessResponse.AiFeatureDto d : aiResp.getDetectedDefects()) {
                survey.getDefects().add(RoadDefect.builder()
                        .id(d.getId())
                        .survey(survey)
                        .label(d.getLabel())
                        .confidence(d.getConfidence())
                        .lat(d.getLat())
                        .lon(d.getLon())
                        .distanceM(d.getDistanceM())
                        .timestampMs(d.getTimestampMs())
                        .accelZ(d.getAccelZ())
                        .imuVerified(d.isImuVerified())
                        .severity(d.getSeverity())
                        .frameUrl(resolveFrameUrl(d.getFrameUrl()))
                        .build());
            }
        }

        if (aiResp.getDetectedAssets() != null) {
            for (AiProcessResponse.AiFeatureDto a : aiResp.getDetectedAssets()) {
                survey.getAssets().add(RoadAsset.builder()
                        .id(a.getId())
                        .survey(survey)
                        .label(a.getLabel())
                        .confidence(a.getConfidence())
                        .lat(a.getLat())
                        .lon(a.getLon())
                        .distanceM(a.getDistanceM())
                        .timestampMs(a.getTimestampMs())
                        .frameUrl(resolveFrameUrl(a.getFrameUrl()))
                        .build());
            }
        }

        RoadSurvey saved = surveyRepository.save(survey);
        log.info("Saved KKH-18 survey {} ({} defects, {} assets)",
                saved.getId(), saved.getDefects().size(), saved.getAssets().size());
        return toDetailDto(saved);
    }

    @Transactional(readOnly = true)
    public List<SurveySummaryDto> listSurveys() {
        return surveyRepository.findAllByOrderByCreatedAtDesc().stream()
                .map(s -> SurveySummaryDto.builder()
                        .id(s.getId())
                        .surveyorName(s.getSurveyorName())
                        .roadName(s.getRoadName())
                        .village(s.getVillage())
                        .panchayat(s.getPanchayat())
                        .district(s.getDistrict())
                        .totalLengthM(s.getTotalLengthM())
                        .totalLengthKm(s.getTotalLengthKm())
                        .avgWidthM(s.getAvgWidthM())
                        .minWidthM(s.getMinWidthM())
                        .maxWidthM(s.getMaxWidthM())
                        .narrowingAlertsCount(s.getNarrowingAlertsCount())
                        .defectCount((int) defectRepository.countBySurveyId(s.getId()))
                        .assetCount((int) assetRepository.countBySurveyId(s.getId()))
                        .roadCondition(s.getRoadCondition())
                        .createdAt(s.getCreatedAt())
                        .build())
                .toList();
    }

    @Transactional(readOnly = true)
    public SurveyDetailDto getSurveyById(String id) {
        String safeId = validateSurveyId(id);
        RoadSurvey survey = surveyRepository.findById(safeId)
                .orElseThrow(() -> new NoSuchElementException("Survey not found: " + safeId));
        return toDetailDto(survey);
    }

    @Transactional
    public void deleteSurvey(String id) {
        String safeId = validateSurveyId(id);
        RoadSurvey survey = surveyRepository.findById(safeId)
                .orElseThrow(() -> new NoSuchElementException("Survey not found: " + safeId));

        Path uploadRoot = Paths.get(uploadsDir).toAbsolutePath().normalize();
        if (survey.getVideoFilename() != null && !survey.getVideoFilename().isBlank()) {
            safeDeleteFile(uploadRoot.resolve(survey.getVideoFilename()).normalize());
        }
        if (survey.getTelemetryFilename() != null
                && !survey.getTelemetryFilename().isBlank()
                && !"video-only".equals(survey.getTelemetryFilename())) {
            safeDeleteFile(uploadRoot.resolve(survey.getTelemetryFilename()).normalize());
        }

        surveyRepository.delete(survey);
        aiClientService.deleteSurveyOutputs(safeId);
        log.info("Deleted survey {} and cleaned up associated files", safeId);
    }

    public Map<String, Object> getHealthStatus() {
        Map<String, Object> status = new LinkedHashMap<>();
        status.put("backend", "ok");
        try {
            status.put("aiService", aiClientService.fetchHealth());
        } catch (Exception ex) {
            status.put("aiService", Map.of("status", "unavailable", "error", ex.getMessage() != null ? ex.getMessage() : "unreachable"));
        }
        return status;
    }

    public byte[] getExportFile(String id, String format) throws IOException {
        String safeId = validateSurveyId(id);
        String normalized = format.toLowerCase(Locale.ROOT).trim();
        if (!Set.of("geojson", "kml", "kmz").contains(normalized)) {
            throw new IllegalArgumentException("Invalid export format. Expected geojson, kml, or kmz.");
        }

        Path outputsRoot = Paths.get(aiOutputsDir).toAbsolutePath().normalize();
        Path localPath = outputsRoot
                .resolve(safeId)
                .resolve("survey_" + safeId + "." + normalized)
                .normalize();
        if (!localPath.startsWith(outputsRoot)) {
            throw new IllegalArgumentException("Invalid export path.");
        }
        if (Files.exists(localPath)) {
            return Files.readAllBytes(localPath);
        }

        return aiClientService.fetchExportBytes(safeId, normalized);
    }

    private SurveyDetailDto toDetailDto(RoadSurvey s) {
        List<WidthProfilePointDto> widthProfile = List.of();
        Map<String, Object> geojson = Map.of();

        try {
            if (s.getWidthProfileJson() != null && !s.getWidthProfileJson().isBlank()) {
                widthProfile = objectMapper.readValue(
                        s.getWidthProfileJson(),
                        new TypeReference<List<WidthProfilePointDto>>() {}
                );
                widthProfile.forEach(wp -> wp.setFrameUrl(resolveFrameUrl(wp.getFrameUrl())));
            }
            if (s.getGeojsonContent() != null && !s.getGeojsonContent().isBlank()) {
                geojson = objectMapper.readValue(
                        s.getGeojsonContent(),
                        new TypeReference<Map<String, Object>>() {}
                );
            }
        } catch (Exception ex) {
            log.warn("Failed to deserialize JSON blobs for survey {}: {}", s.getId(), ex.getMessage());
        }

        List<DefectDto> defects = defectRepository.findBySurveyId(s.getId()).stream()
                .map(d -> DefectDto.builder()
                        .id(d.getId())
                        .label(d.getLabel())
                        .confidence(d.getConfidence())
                        .lat(d.getLat())
                        .lon(d.getLon())
                        .distanceM(d.getDistanceM())
                        .timestampMs(d.getTimestampMs())
                        .accelZ(d.getAccelZ())
                        .imuVerified(d.isImuVerified())
                        .severity(d.getSeverity())
                        .frameUrl(resolveFrameUrl(d.getFrameUrl()))
                        .build())
                .toList();

        List<AssetDto> assets = assetRepository.findBySurveyId(s.getId()).stream()
                .map(a -> AssetDto.builder()
                        .id(a.getId())
                        .label(a.getLabel())
                        .confidence(a.getConfidence())
                        .lat(a.getLat())
                        .lon(a.getLon())
                        .distanceM(a.getDistanceM())
                        .timestampMs(a.getTimestampMs())
                        .frameUrl(resolveFrameUrl(a.getFrameUrl()))
                        .build())
                .toList();

        Map<String, String> exportUrls = Map.of(
                "geojson", "/api/surveys/" + s.getId() + "/export/geojson",
                "kml", "/api/surveys/" + s.getId() + "/export/kml",
                "kmz", "/api/surveys/" + s.getId() + "/export/kmz"
        );

        return SurveyDetailDto.builder()
                .id(s.getId())
                .surveyorName(s.getSurveyorName())
                .roadName(s.getRoadName())
                .village(s.getVillage())
                .panchayat(s.getPanchayat())
                .district(s.getDistrict())
                .startAddress(s.getStartAddress())
                .endAddress(s.getEndAddress())
                .mountHeightM(s.getMountHeightM())
                .pitchDeg(s.getPitchDeg())
                .focalLengthPx(s.getFocalLengthPx())
                .totalLengthM(s.getTotalLengthM())
                .totalLengthKm(s.getTotalLengthKm())
                .avgWidthM(s.getAvgWidthM())
                .minWidthM(s.getMinWidthM())
                .maxWidthM(s.getMaxWidthM())
                .narrowingAlertsCount(s.getNarrowingAlertsCount())
                .framesProcessed(s.getFramesProcessed())
                .roadCondition(s.getRoadCondition())
                .modelUsed(s.getModelUsed())
                .lengthUncertaintyM(s.getLengthUncertaintyM())
                .widthUncertaintyM(s.getWidthUncertaintyM())
                .estimatedPitchDeg(s.getEstimatedPitchDeg())
                .pitchSource(s.getPitchSource())
                .trackingConfidencePct(s.getTrackingConfidencePct())
                .createdAt(s.getCreatedAt())
                .widthProfile(widthProfile)
                .defects(defects)
                .assets(assets)
                .geojson(geojson)
                .exportUrls(exportUrls)
                .build();
    }

    private String resolveFrameUrl(String raw) {
        if (raw == null || raw.isBlank()) {
            return "";
        }
        if (raw.startsWith("http://") || raw.startsWith("https://")) {
            return raw;
        }
        return aiBaseUrl.replaceAll("/+$", "") + (raw.startsWith("/") ? raw : "/" + raw);
    }

    private String sanitizeFilename(String name, String fallback) {
        if (name == null || name.isBlank()) {
            return fallback;
        }
        return name.replaceAll("[^a-zA-Z0-9._-]", "_");
    }

    private String validateSurveyId(String id) {
        String trimmed = id == null ? "" : id.trim();
        if (!SAFE_ID_PATTERN.matcher(trimmed).matches()) {
            throw new IllegalArgumentException("Invalid survey ID format.");
        }
        return trimmed;
    }

    private void safeDeleteFile(Path path) {
        try {
            Path uploadRoot = Paths.get(uploadsDir).toAbsolutePath().normalize();
            if (path.startsWith(uploadRoot)) {
                Files.deleteIfExists(path);
            }
        } catch (IOException ex) {
            log.warn("Failed to remove file {}: {}", path, ex.getMessage());
        }
    }
}

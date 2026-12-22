package in.gov.drda.kkh18.controller;

import in.gov.drda.kkh18.dto.SurveyDetailDto;
import in.gov.drda.kkh18.dto.SurveySummaryDto;
import in.gov.drda.kkh18.service.SurveyService;
import lombok.RequiredArgsConstructor;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.util.List;
import java.util.Locale;
import java.util.Map;

@RestController
@RequestMapping("/api/surveys")
@RequiredArgsConstructor
public class SurveyController {

    private final SurveyService surveyService;

    @PostMapping(value = "/upload", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<SurveyDetailDto> uploadSurvey(
            @RequestPart("video") MultipartFile video,
            @RequestPart(value = "telemetry", required = false) MultipartFile telemetry,
            @RequestParam(value = "surveyorName", defaultValue = "DRDA Field Engineer") String surveyorName,
            @RequestParam(value = "mountHeightM", defaultValue = "1.15") double mountHeightM,
            @RequestParam(value = "pitchDeg", defaultValue = "6.5") double pitchDeg,
            @RequestParam(value = "focalLengthPx", defaultValue = "920.0") double focalLengthPx,
            @RequestParam(value = "phoneModel", defaultValue = "generic_smartphone") String phoneModel,
            @RequestParam(value = "mountPosition", defaultValue = "two_wheeler_handlebar") String mountPosition,
            @RequestParam(value = "referenceLengthM", required = false) Double referenceLengthM,
            @RequestParam(value = "referenceWidthM", required = false) Double referenceWidthM
    ) throws IOException {
        SurveyDetailDto result = surveyService.uploadAndProcess(
                video, telemetry, surveyorName, mountHeightM, pitchDeg, focalLengthPx,
                phoneModel, mountPosition, referenceLengthM, referenceWidthM
        );
        return ResponseEntity.ok(result);
    }

    @GetMapping
    public ResponseEntity<List<SurveySummaryDto>> listSurveys() {
        return ResponseEntity.ok(surveyService.listSurveys());
    }

    @GetMapping("/{id}")
    public ResponseEntity<SurveyDetailDto> getSurvey(@PathVariable String id) {
        return ResponseEntity.ok(surveyService.getSurveyById(id));
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Map<String, Object>> deleteSurvey(@PathVariable String id) {
        surveyService.deleteSurvey(id);
        return ResponseEntity.ok(Map.of("deleted", true, "id", id));
    }

    @GetMapping("/health")
    public ResponseEntity<Map<String, Object>> health() {
        return ResponseEntity.ok(surveyService.getHealthStatus());
    }

    @GetMapping("/{id}/export/{format}")
    public ResponseEntity<byte[]> exportSurvey(
            @PathVariable String id,
            @PathVariable String format
    ) throws IOException {
        String normalized = format.toLowerCase(Locale.ROOT).trim();
        byte[] content = surveyService.getExportFile(id, normalized);

        String contentType = switch (normalized) {
            case "geojson" -> "application/geo+json";
            case "kml" -> "application/vnd.google-earth.kml+xml";
            case "kmz" -> "application/vnd.google-earth.kmz";
            default -> MediaType.APPLICATION_OCTET_STREAM_VALUE;
        };

        return ResponseEntity.ok()
                .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=\"survey_" + id + "." + normalized + "\"")
                .contentType(MediaType.parseMediaType(contentType))
                .body(content);
    }
}

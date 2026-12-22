package in.gov.drda.kkh18.service;

import in.gov.drda.kkh18.dto.AiProcessResponse;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.core.io.FileSystemResource;
import org.springframework.http.MediaType;
import org.springframework.stereotype.Service;
import org.springframework.util.LinkedMultiValueMap;
import org.springframework.util.MultiValueMap;
import org.springframework.web.client.RestClient;

import java.nio.file.Path;
import java.util.Map;

@Slf4j
@Service
@RequiredArgsConstructor
public class AiClientService {

    private final RestClient aiServiceRestClient;

    public AiProcessResponse processSurvey(
            Path videoPath,
            Path telemetryPath,
            double mountHeightM,
            double pitchDeg,
            double focalLengthPx,
            String phoneModel,
            String mountPosition,
            Double referenceLengthM,
            Double referenceWidthM
    ) {
        MultiValueMap<String, Object> body = new LinkedMultiValueMap<>();
        body.add("video_file", new FileSystemResource(videoPath));
        if (telemetryPath != null) {
            body.add("telemetry_json", new FileSystemResource(telemetryPath));
        }
        body.add("mount_height_m", String.valueOf(mountHeightM));
        body.add("pitch_deg", String.valueOf(pitchDeg));
        body.add("focal_length_px", String.valueOf(focalLengthPx));
        if (phoneModel != null && !phoneModel.isBlank()) {
            body.add("phone_model", phoneModel.trim());
        }
        if (mountPosition != null && !mountPosition.isBlank()) {
            body.add("mount_position", mountPosition.trim());
        }
        if (referenceLengthM != null && referenceLengthM > 0) {
            body.add("reference_length_m", String.valueOf(referenceLengthM));
        }
        if (referenceWidthM != null && referenceWidthM > 0) {
            body.add("reference_width_m", String.valueOf(referenceWidthM));
        }

        log.info("Forwarding survey media to Python AI service: video={}, telemetry={}, phone={}, mount={}",
                videoPath.getFileName(),
                telemetryPath != null ? telemetryPath.getFileName() : "none (video-only)",
                phoneModel,
                mountPosition);

        AiProcessResponse response = aiServiceRestClient.post()
                .uri("/api/v1/process-survey")
                .contentType(MediaType.MULTIPART_FORM_DATA)
                .body(body)
                .retrieve()
                .body(AiProcessResponse.class);

        if (response == null || response.getSurveyId() == null) {
            throw new IllegalStateException("Python AI service returned an empty response.");
        }
        return response;
    }

    public byte[] fetchExportBytes(String surveyId, String format) {
        return aiServiceRestClient.get()
                .uri("/api/v1/surveys/{surveyId}/export/{format}", surveyId, format)
                .retrieve()
                .body(byte[].class);
    }

    public byte[] fetchFrameBytes(String framePath) {
        return aiServiceRestClient.get()
                .uri(framePath)
                .retrieve()
                .body(byte[].class);
    }

    public void deleteSurveyOutputs(String surveyId) {
        try {
            aiServiceRestClient.delete()
                    .uri("/api/v1/surveys/{surveyId}", surveyId)
                    .retrieve()
                    .toBodilessEntity();
        } catch (Exception ex) {
            log.warn("Could not delete AI outputs for survey {}: {}", surveyId, ex.getMessage());
        }
    }

    @SuppressWarnings("unchecked")
    public Map<String, Object> fetchHealth() {
        return aiServiceRestClient.get()
                .uri("/health")
                .retrieve()
                .body(Map.class);
    }
}

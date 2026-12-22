package in.gov.drda.kkh18.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.Data;

import java.util.List;
import java.util.Map;

@Data
@JsonIgnoreProperties(ignoreUnknown = true)
public class AiProcessResponse {
    @JsonProperty("survey_id")
    private String surveyId;

    @JsonProperty("road_name")
    private String roadName;

    private String village;
    private String panchayat;
    private String district;

    @JsonProperty("start_address")
    private String startAddress;

    @JsonProperty("end_address")
    private String endAddress;

    @JsonProperty("total_length_m")
    private double totalLengthM;

    @JsonProperty("total_length_km")
    private double totalLengthKm;

    @JsonProperty("avg_width_m")
    private double avgWidthM;

    @JsonProperty("min_width_m")
    private double minWidthM;

    @JsonProperty("max_width_m")
    private double maxWidthM;

    @JsonProperty("narrowing_alerts_count")
    private int narrowingAlertsCount;

    @JsonProperty("frames_processed")
    private int framesProcessed;

    @JsonProperty("road_condition")
    private String roadCondition;

    @JsonProperty("model_used")
    private String modelUsed;

    @JsonProperty("length_uncertainty_m")
    private Double lengthUncertaintyM;

    @JsonProperty("width_uncertainty_m")
    private Double widthUncertaintyM;

    @JsonProperty("estimated_pitch_deg")
    private Double estimatedPitchDeg;

    @JsonProperty("pitch_source")
    private String pitchSource;

    @JsonProperty("tracking_confidence_pct")
    private Double trackingConfidencePct;

    @JsonProperty("width_profile")
    private List<WidthProfilePointDto> widthProfile;

    @JsonProperty("detected_defects")
    private List<AiFeatureDto> detectedDefects;

    @JsonProperty("detected_assets")
    private List<AiFeatureDto> detectedAssets;

    private Map<String, Object> geojson;

    @Data
    @JsonIgnoreProperties(ignoreUnknown = true)
    public static class AiFeatureDto {
        private String id;
        private String category;
        private String label;
        private double confidence;
        private double lat;
        private double lon;

        @JsonProperty("distance_m")
        private double distanceM;

        @JsonProperty("timestamp_ms")
        private double timestampMs;

        @JsonProperty("accel_z")
        private double accelZ;

        @JsonProperty("imu_verified")
        private boolean imuVerified;

        private String severity;

        @JsonProperty("frame_url")
        private String frameUrl;
    }
}

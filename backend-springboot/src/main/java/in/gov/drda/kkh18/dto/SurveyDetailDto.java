package in.gov.drda.kkh18.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.Instant;
import java.util.List;
import java.util.Map;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class SurveyDetailDto {
    private String id;
    private String surveyorName;
    private String roadName;
    private String village;
    private String panchayat;
    private String district;
    private String startAddress;
    private String endAddress;
    private double mountHeightM;
    private double pitchDeg;
    private double focalLengthPx;
    private double totalLengthM;
    private double totalLengthKm;
    private double avgWidthM;
    private double minWidthM;
    private double maxWidthM;
    private int narrowingAlertsCount;
    private int framesProcessed;
    private String roadCondition;
    private String modelUsed;
    private Double lengthUncertaintyM;
    private Double widthUncertaintyM;
    private Double estimatedPitchDeg;
    private String pitchSource;
    private Double trackingConfidencePct;
    private Instant createdAt;
    private List<WidthProfilePointDto> widthProfile;
    private List<DefectDto> defects;
    private List<AssetDto> assets;
    private Map<String, Object> geojson;
    private Map<String, String> exportUrls;
}

package in.gov.drda.kkh18.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

import java.time.Instant;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class SurveySummaryDto {
    private String id;
    private String surveyorName;
    private String roadName;
    private String village;
    private String panchayat;
    private String district;
    private double totalLengthM;
    private double totalLengthKm;
    private double avgWidthM;
    private double minWidthM;
    private double maxWidthM;
    private int narrowingAlertsCount;
    private int defectCount;
    private int assetCount;
    private String roadCondition;
    private Instant createdAt;
}

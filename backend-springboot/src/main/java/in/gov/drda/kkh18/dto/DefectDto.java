package in.gov.drda.kkh18.dto;

import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
public class DefectDto {
    private String id;
    private String label;
    private double confidence;
    private double lat;
    private double lon;
    private double distanceM;
    private double timestampMs;
    private double accelZ;
    private boolean imuVerified;
    private String severity;
    private String frameUrl;
}

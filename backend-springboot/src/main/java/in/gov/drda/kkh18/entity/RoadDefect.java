package in.gov.drda.kkh18.entity;

import jakarta.persistence.*;
import lombok.*;

@Entity
@Table(name = "road_defects")
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class RoadDefect {

    @Id
    @Column(length = 80)
    private String id;

    @ManyToOne(fetch = FetchType.LAZY)
    @JoinColumn(name = "survey_id", nullable = false)
    private RoadSurvey survey;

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

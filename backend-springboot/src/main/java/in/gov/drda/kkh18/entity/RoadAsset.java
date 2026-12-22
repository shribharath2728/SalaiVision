package in.gov.drda.kkh18.entity;

import jakarta.persistence.*;
import lombok.*;

@Entity
@Table(name = "road_assets")
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class RoadAsset {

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
    private String frameUrl;
}

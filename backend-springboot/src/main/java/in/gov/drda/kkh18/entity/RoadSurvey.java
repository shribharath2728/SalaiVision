package in.gov.drda.kkh18.entity;

import jakarta.persistence.*;
import lombok.*;

import java.time.Instant;
import java.util.ArrayList;
import java.util.List;

@Entity
@Table(name = "road_surveys")
@Getter
@Setter
@NoArgsConstructor
@AllArgsConstructor
@Builder
public class RoadSurvey {

    @Id
    @Column(length = 64)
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

    private String videoFilename;
    private String telemetryFilename;

    @Lob
    @Column(columnDefinition = "CLOB")
    private String geojsonContent;

    @Lob
    @Column(columnDefinition = "CLOB")
    private String widthProfileJson;

    private Instant createdAt;

    @Builder.Default
    @OneToMany(mappedBy = "survey", cascade = CascadeType.ALL, orphanRemoval = true, fetch = FetchType.LAZY)
    private List<RoadDefect> defects = new ArrayList<>();

    @Builder.Default
    @OneToMany(mappedBy = "survey", cascade = CascadeType.ALL, orphanRemoval = true, fetch = FetchType.LAZY)
    private List<RoadAsset> assets = new ArrayList<>();

    @PrePersist
    public void onCreate() {
        if (this.createdAt == null) {
            this.createdAt = Instant.now();
        }
    }
}

package in.gov.drda.kkh18.dto;

import com.fasterxml.jackson.annotation.JsonIgnoreProperties;
import com.fasterxml.jackson.annotation.JsonProperty;
import lombok.AllArgsConstructor;
import lombok.Builder;
import lombok.Data;
import lombok.NoArgsConstructor;

@Data
@Builder
@NoArgsConstructor
@AllArgsConstructor
@JsonIgnoreProperties(ignoreUnknown = true)
public class WidthProfilePointDto {
    @JsonProperty("frame_index")
    private int frameIndex;

    @JsonProperty("timestamp_ms")
    private double timestampMs;

    @JsonProperty("distance_m")
    private double distanceM;

    private double lat;
    private double lon;

    @JsonProperty("width_m")
    private double widthM;

    @JsonProperty("narrowing_alert")
    private boolean narrowingAlert;

    @JsonProperty("drop_pct")
    private double dropPct;

    @JsonProperty("frame_url")
    private String frameUrl;
}

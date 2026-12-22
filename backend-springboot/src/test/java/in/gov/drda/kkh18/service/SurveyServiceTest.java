package in.gov.drda.kkh18.service;

import com.fasterxml.jackson.databind.ObjectMapper;
import in.gov.drda.kkh18.entity.RoadSurvey;
import in.gov.drda.kkh18.repository.RoadAssetRepository;
import in.gov.drda.kkh18.repository.RoadDefectRepository;
import in.gov.drda.kkh18.repository.RoadSurveyRepository;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.api.io.TempDir;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.util.ReflectionTestUtils;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Optional;

import static org.junit.jupiter.api.Assertions.*;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class SurveyServiceTest {

    @Mock private RoadSurveyRepository surveyRepository;
    @Mock private RoadDefectRepository defectRepository;
    @Mock private RoadAssetRepository assetRepository;
    @Mock private AiClientService aiClientService;

    @TempDir Path tempDir;

    private SurveyService surveyService;

    @BeforeEach
    void setUp() {
        surveyService = new SurveyService(
                surveyRepository, defectRepository, assetRepository, aiClientService, new ObjectMapper()
        );
        ReflectionTestUtils.setField(surveyService, "uploadsDir", tempDir.resolve("uploads").toString());
        ReflectionTestUtils.setField(surveyService, "aiOutputsDir", tempDir.resolve("outputs").toString());
        ReflectionTestUtils.setField(surveyService, "aiBaseUrl", "http://localhost:8000");
    }

    @Test
    void rejectsPathTraversalSurveyId() {
        assertThrows(IllegalArgumentException.class, () -> surveyService.getSurveyById("../etc/passwd"));
        assertThrows(IllegalArgumentException.class, () -> surveyService.getExportFile("..\\secret", "geojson"));
        assertThrows(IllegalArgumentException.class, () -> surveyService.deleteSurvey("bad/id"));
    }

    @Test
    void rejectsUnsupportedVideoExtension() {
        MockMultipartFile file = new MockMultipartFile(
                "video", "malware.exe", "application/octet-stream", "fake".getBytes()
        );
        assertThrows(IllegalArgumentException.class, () ->
                surveyService.uploadAndProcess(file, null, "Tester", 1.15, 6.5, 920.0, "generic_smartphone", "two_wheeler_handlebar", null, null)
        );
        verifyNoInteractions(aiClientService);
    }

    @Test
    void cleansUpUploadWhenAiServiceFails() throws Exception {
        MockMultipartFile video = new MockMultipartFile(
                "video", "test_road.mp4", "video/mp4", new byte[]{1, 2, 3, 4}
        );
        when(aiClientService.processSurvey(any(), any(), anyDouble(), anyDouble(), anyDouble(), any(), any(), any(), any()))
                .thenThrow(new RuntimeException("AI failure"));

        assertThrows(RuntimeException.class, () ->
                surveyService.uploadAndProcess(video, null, "Tester", 1.15, 6.5, 920.0, "generic_smartphone", "two_wheeler_handlebar", null, null)
        );

        Path uploads = tempDir.resolve("uploads");
        try (var stream = Files.list(uploads)) {
            assertEquals(0, stream.count(), "Uploaded video should be deleted when AI processing fails");
        }
    }

    @Test
    void listSurveysUsesCountQueriesInsteadOfFindAll() {
        RoadSurvey s = RoadSurvey.builder().id("abc1234567").roadName("Test Road").build();
        when(surveyRepository.findAllByOrderByCreatedAtDesc()).thenReturn(List.of(s));
        when(defectRepository.countBySurveyId("abc1234567")).thenReturn(5L);
        when(assetRepository.countBySurveyId("abc1234567")).thenReturn(3L);

        var result = surveyService.listSurveys();
        assertEquals(1, result.size());
        assertEquals(5, result.get(0).getDefectCount());
        assertEquals(3, result.get(0).getAssetCount());
        verify(defectRepository, never()).findBySurveyId(any());
        verify(assetRepository, never()).findBySurveyId(any());
    }

    @Test
    void deleteSurveyRemovesDbRecordAndFiles() throws Exception {
        Path uploads = tempDir.resolve("uploads");
        Files.createDirectories(uploads);
        Path vid = uploads.resolve("abc12345_road.mp4");
        Files.writeString(vid, "video");

        RoadSurvey s = RoadSurvey.builder()
                .id("abc1234567")
                .videoFilename("abc12345_road.mp4")
                .telemetryFilename("video-only")
                .build();
        when(surveyRepository.findById("abc1234567")).thenReturn(Optional.of(s));

        surveyService.deleteSurvey("abc1234567");

        assertFalse(Files.exists(vid));
        verify(surveyRepository).delete(s);
        verify(aiClientService).deleteSurveyOutputs("abc1234567");
    }
}

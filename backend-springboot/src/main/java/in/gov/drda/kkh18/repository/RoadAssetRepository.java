package in.gov.drda.kkh18.repository;

import in.gov.drda.kkh18.entity.RoadAsset;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface RoadAssetRepository extends JpaRepository<RoadAsset, String> {
    List<RoadAsset> findBySurveyId(String surveyId);
    long countBySurveyId(String surveyId);
}

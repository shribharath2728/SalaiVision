package in.gov.drda.kkh18.repository;

import in.gov.drda.kkh18.entity.RoadDefect;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface RoadDefectRepository extends JpaRepository<RoadDefect, String> {
    List<RoadDefect> findBySurveyId(String surveyId);
    long countBySurveyId(String surveyId);
}

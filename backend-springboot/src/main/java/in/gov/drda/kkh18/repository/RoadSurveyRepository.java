package in.gov.drda.kkh18.repository;

import in.gov.drda.kkh18.entity.RoadSurvey;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;

public interface RoadSurveyRepository extends JpaRepository<RoadSurvey, String> {
    List<RoadSurvey> findAllByOrderByCreatedAtDesc();
}

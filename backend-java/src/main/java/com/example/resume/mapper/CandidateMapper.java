package com.example.resume.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.example.resume.entity.Candidate;
import java.time.LocalDateTime;
import java.util.List;
import java.util.Map;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

public interface CandidateMapper extends BaseMapper<Candidate> {
    @Select("SELECT job_title_snapshot AS label, COUNT(*) AS total FROM candidates "
            + "WHERE archived = 0 AND job_title_snapshot IS NOT NULL GROUP BY job_title_snapshot ORDER BY total DESC")
    List<Map<String, Object>> countByJob();

    @Select("SELECT COUNT(*) FROM candidates WHERE archived = 0")
    long countActive();

    @Select("SELECT COALESCE(AVG(match_score), 0) FROM candidates WHERE archived = 0")
    double averageScore();

    @Select("SELECT * FROM candidates WHERE archived = 0 AND name = #{name} AND resume_hash = #{resumeHash} "
            + "AND job_id = #{jobId} AND jd_hash = #{jdHash} AND create_time >= #{since} "
            + "AND match_score > #{score} ORDER BY create_time DESC, id DESC LIMIT 1")
    Candidate findRecentDuplicate(@Param("name") String name, @Param("resumeHash") String resumeHash,
                                  @Param("jobId") Long jobId, @Param("jdHash") String jdHash,
                                  @Param("since") LocalDateTime since, @Param("score") int score);
}

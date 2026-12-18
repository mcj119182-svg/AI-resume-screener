package com.example.resume.mapper;

import com.baomidou.mybatisplus.core.mapper.BaseMapper;
import com.example.resume.entity.AnalysisTask;
import java.time.LocalDateTime;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;

public interface AnalysisTaskMapper extends BaseMapper<AnalysisTask> {
    @Select("SELECT COUNT(*) FROM analysis_tasks WHERE candidate_name = #{name} AND job_id = #{jobId} "
            + "AND created_at >= #{since}")
    long countRecent(@Param("name") String name, @Param("jobId") Long jobId,
                     @Param("since") LocalDateTime since);

    @Select("SELECT COUNT(*) FROM analysis_tasks")
    long countAll();

    @Select("SELECT COUNT(*) FROM analysis_tasks WHERE status = 'SUCCESS'")
    long countSuccess();

    @Select("SELECT COUNT(*) FROM analysis_tasks WHERE status = 'FAILED'")
    long countFailed();
}

-- Widen only the two scoring review constraints; leave all raw result tables unchanged.
DECLARE @constraints NVARCHAR(MAX) = N'';
SELECT @constraints = @constraints + N'ALTER TABLE dbo.championship_score_reviews DROP CONSTRAINT '
    + QUOTENAME(name) + N';'
FROM sys.check_constraints
WHERE parent_object_id = OBJECT_ID(N'dbo.championship_score_reviews')
  AND (definition LIKE N'%review_kind%' OR definition LIKE N'%points%');
EXEC sp_executesql @constraints;

ALTER TABLE dbo.championship_score_reviews ADD CONSTRAINT CK_championship_review_kind
    CHECK (review_kind IN ('non-scoring-part', 'confirmed-non-start', 'corrected-score'));
ALTER TABLE dbo.championship_score_reviews ADD CONSTRAINT CK_championship_review_points
    CHECK (points >= 0 AND (review_kind = 'corrected-score' OR points = 0));

EXEC(N'CREATE OR ALTER VIEW dbo.vw_championship_classifications AS
WITH effective AS (
    SELECT c.*, candidate.evidence_url AS source_url
    FROM dbo.vw_effective_classifications c
    LEFT JOIN dbo.external_classifications x
        ON x.session_id=c.session_id AND x.rider_id=c.rider_id
    LEFT JOIN dbo.external_candidates candidate
        ON candidate.candidate_id=x.candidate_id
        AND c.source_kind IN (''external'', ''official-api+external'')
)
SELECT c.session_id,c.rider_id,c.position,c.team_id,c.total_laps,c.time_ms,c.time_text,
       c.gap_first,c.gap_prev,c.best_lap_number,c.best_lap_time,c.top_speed,
       CASE WHEN review.session_id IS NOT NULL THEN review.points ELSE c.points END AS points,
       c.status,c.constructor_id,c.constructor_name,c.rider_number,
       CASE WHEN review.session_id IS NOT NULL THEN ''official-reviewed'' ELSE c.source_kind END AS source_kind,
       COALESCE(review.evidence_url,c.source_url) AS source_url,
       c.points AS raw_points,review.review_kind
FROM effective c
LEFT JOIN dbo.championship_score_reviews review
    ON review.session_id=c.session_id AND review.rider_id=c.rider_id
    AND review.review_kind IN (''non-scoring-part'', ''corrected-score'')
UNION ALL
SELECT review.session_id,review.rider_id,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,NULL,
       review.points,''DNS'',NULL,NULL,NULL,''official-reviewed'',review.evidence_url,NULL,review.review_kind
FROM dbo.championship_score_reviews review
WHERE review.review_kind=''confirmed-non-start''
    AND NOT EXISTS (SELECT 1 FROM effective c
                    WHERE c.session_id=review.session_id AND c.rider_id=review.rider_id);');

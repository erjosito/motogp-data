IF OBJECT_ID('dbo.championship_score_reviews', 'U') IS NULL
CREATE TABLE dbo.championship_score_reviews (
    session_id NVARCHAR(50) NOT NULL REFERENCES sessions(session_id),
    rider_id NVARCHAR(50) NOT NULL REFERENCES riders(rider_id),
    review_kind NVARCHAR(30) NOT NULL
        CHECK (review_kind IN ('non-scoring-part', 'confirmed-non-start', 'corrected-score')),
    points FLOAT NOT NULL CHECK (points >= 0 AND (review_kind = 'corrected-score' OR points = 0)),
    evidence_url NVARCHAR(1024) NOT NULL,
    evidence_hash CHAR(64) NOT NULL,
    review_note NVARCHAR(2000) NOT NULL,
    source_payload NVARCHAR(MAX) NOT NULL CHECK (ISJSON(source_payload) = 1),
    reviewed_at DATETIME2 NOT NULL DEFAULT SYSUTCDATETIME(),
    PRIMARY KEY (session_id, rider_id)
);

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

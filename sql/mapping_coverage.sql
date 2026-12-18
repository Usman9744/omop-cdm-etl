-- How many source rows were mapped to a standard concept, per OMOP table.
SELECT 'condition_occurrence' AS omop_table, COUNT(*) AS rows_total,
       SUM(condition_concept_id <> 0) AS rows_mapped,
       ROUND(100.0 * SUM(condition_concept_id <> 0) / COUNT(*), 1) AS pct_mapped
FROM condition_occurrence
UNION ALL
SELECT 'measurement', COUNT(*), SUM(measurement_concept_id <> 0),
       ROUND(100.0 * SUM(measurement_concept_id <> 0) / COUNT(*), 1)
FROM measurement
UNION ALL
SELECT 'visit_occurrence', COUNT(*), SUM(visit_concept_id <> 0),
       ROUND(100.0 * SUM(visit_concept_id <> 0) / COUNT(*), 1)
FROM visit_occurrence
UNION ALL
SELECT 'person (gender)', COUNT(*), SUM(gender_concept_id <> 0),
       ROUND(100.0 * SUM(gender_concept_id <> 0) / COUNT(*), 1)
FROM person;

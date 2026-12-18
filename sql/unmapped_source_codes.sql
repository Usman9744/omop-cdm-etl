-- Source codes that still need a mapping, most frequent first: the work list for the vocabulary team.
SELECT condition_source_value AS source_code, COUNT(*) AS rows_affected
FROM condition_occurrence
WHERE condition_concept_id = 0
GROUP BY condition_source_value
ORDER BY rows_affected DESC;

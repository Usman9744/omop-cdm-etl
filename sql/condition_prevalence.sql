-- Number of persons per standard condition concept, with the share of all persons.
SELECT c.condition_concept_id,
       COALESCE(m.target_concept_name, 'No matching concept (unmapped)') AS concept_name,
       COUNT(DISTINCT c.person_id) AS persons,
       ROUND(100.0 * COUNT(DISTINCT c.person_id) / (SELECT COUNT(*) FROM person), 1) AS pct_of_persons
FROM condition_occurrence c
LEFT JOIN (SELECT DISTINCT target_concept_id, target_concept_name FROM source_to_concept_map) m
       ON m.target_concept_id = c.condition_concept_id
GROUP BY c.condition_concept_id, concept_name
ORDER BY persons DESC;

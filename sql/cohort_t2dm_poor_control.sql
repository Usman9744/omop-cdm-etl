-- Cohort: adults with type 2 diabetes (SNOMED 201826) whose most recent plausible HbA1c
-- (LOINC 3004410, 3-20 %) is above 9 %, i.e. poorly controlled.
WITH t2dm AS (
    SELECT person_id, MIN(condition_start_date) AS first_diagnosis
    FROM condition_occurrence
    WHERE condition_concept_id = 201826
    GROUP BY person_id
),
latest_hba1c AS (
    SELECT person_id, value_as_number, measurement_date,
           ROW_NUMBER() OVER (PARTITION BY person_id ORDER BY measurement_datetime DESC, measurement_id DESC) AS rn
    FROM measurement
    WHERE measurement_concept_id = 3004410
      AND value_as_number BETWEEN 3 AND 20
)
SELECT CASE WHEN h.value_as_number IS NULL THEN 'No HbA1c on record'
            WHEN h.value_as_number > 9 THEN 'Poorly controlled (> 9 %)'
            WHEN h.value_as_number > 7 THEN 'Above target (7-9 %)'
            ELSE 'At target (<= 7 %)'
       END AS control_group,
       COUNT(*) AS persons,
       ROUND(AVG(h.value_as_number), 2) AS avg_latest_hba1c
FROM t2dm d
LEFT JOIN latest_hba1c h ON h.person_id = d.person_id AND h.rn = 1
GROUP BY control_group
ORDER BY control_group;

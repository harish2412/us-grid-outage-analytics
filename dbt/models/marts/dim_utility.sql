WITH utility_rows AS (
    SELECT year, utility_number, utility_name, ownership, state_abbr
    FROM {{ source('outages', 'gold_utility_reliability') }}
),

-- Some utilities changed their name between years. The latest name wins (D-114).
latest AS (
    SELECT
        utility_number,
        utility_name,
        ownership,
        ROW_NUMBER() OVER (PARTITION BY utility_number ORDER BY year DESC, state_abbr ASC) AS position
    FROM utility_rows
),

years AS (
    SELECT
        utility_number,
        COUNT(DISTINCT state_abbr) AS states_reported,
        MIN(year) AS first_year,
        MAX(year) AS last_year
    FROM utility_rows
    GROUP BY utility_number
)

SELECT
    l.utility_number,
    l.utility_name,
    l.ownership,
    CAST(y.states_reported AS INT) AS states_reported,
    y.first_year,
    y.last_year
FROM latest AS l
INNER JOIN years AS y
    ON l.utility_number = y.utility_number
WHERE l.position = 1

-- =============================================================================
-- SludgeAI dbt - Staging: Sensor Readings
-- Cleans and standardizes raw sensor data
-- =============================================================================

{{
    config(
        materialized='incremental',
        unique_key='reading_id',
        incremental_strategy='merge',
        cluster_by=['device_id', 'reading_date'],
        tags=['staging', 'sensors']
    )
}}

WITH source AS (
    SELECT *
    FROM {{ source('raw', 'sensor_readings') }}
    {% if is_incremental() %}
    WHERE timestamp >= (SELECT MAX(timestamp) FROM {{ this }}) - INTERVAL '1 hour'
    {% endif %}
),

cleaned AS (
    SELECT
        -- Primary Key
        {{ dbt_utils.generate_surrogate_key(['device_id', 'timestamp']) }} AS reading_id,

        -- Dimensions
        device_id,
        timestamp,
        DATE(timestamp) AS reading_date,
        EXTRACT(HOUR FROM timestamp) AS reading_hour,
        EXTRACT(DOW FROM timestamp) AS day_of_week,

        -- Measures (with validation)
        CASE
            WHEN temperature BETWEEN 0 AND 500 THEN temperature
            ELSE NULL
        END AS temperature_celsius,

        CASE
            WHEN moisture BETWEEN 0 AND 100 THEN moisture
            ELSE NULL
        END AS moisture_percent,

        CASE
            WHEN pressure BETWEEN 0 AND 200 THEN pressure
            ELSE NULL
        END AS pressure_kpa,

        CASE
            WHEN humidity BETWEEN 0 AND 100 THEN humidity
            ELSE NULL
        END AS humidity_percent,

        CASE
            WHEN energy_consumption >= 0 THEN energy_consumption
            ELSE NULL
        END AS energy_kwh,

        -- Data Quality Flags
        CASE
            WHEN temperature NOT BETWEEN 0 AND 500 THEN TRUE
            ELSE FALSE
        END AS is_temp_invalid,

        CASE
            WHEN moisture NOT BETWEEN 0 AND 100 THEN TRUE
            ELSE FALSE
        END AS is_moisture_invalid,

        -- Metadata
        CURRENT_TIMESTAMP AS _loaded_at

    FROM source
    WHERE device_id IS NOT NULL
      AND timestamp IS NOT NULL
),

deduplicated AS (
    SELECT *,
        ROW_NUMBER() OVER (
            PARTITION BY device_id, timestamp
            ORDER BY _loaded_at DESC
        ) AS row_num
    FROM cleaned
)

SELECT
    reading_id,
    device_id,
    timestamp,
    reading_date,
    reading_hour,
    day_of_week,
    temperature_celsius,
    moisture_percent,
    pressure_kpa,
    humidity_percent,
    energy_kwh,
    is_temp_invalid,
    is_moisture_invalid,
    _loaded_at
FROM deduplicated
WHERE row_num = 1

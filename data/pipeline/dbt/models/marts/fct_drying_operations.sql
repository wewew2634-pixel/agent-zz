-- =============================================================================
-- SludgeAI dbt - Mart: Fact Drying Operations
-- Core fact table for drying process analytics
-- =============================================================================

{{
    config(
        materialized='incremental',
        unique_key='operation_id',
        incremental_strategy='merge',
        partition_by={
            "field": "operation_date",
            "data_type": "date",
            "granularity": "day"
        },
        cluster_by=['device_id', 'batch_id'],
        tags=['marts', 'facts', 'operations']
    )
}}

WITH sensor_data AS (
    SELECT *
    FROM {{ ref('int_sensor_aggregated') }}
    {% if is_incremental() %}
    WHERE reading_date >= (SELECT MAX(operation_date) FROM {{ this }}) - INTERVAL '1 day'
    {% endif %}
),

predictions AS (
    SELECT *
    FROM {{ ref('stg_predictions') }}
    {% if is_incremental() %}
    WHERE prediction_date >= (SELECT MAX(operation_date) FROM {{ this }}) - INTERVAL '1 day'
    {% endif %}
),

batch_info AS (
    SELECT *
    FROM {{ ref('dim_batches') }}
),

control_actions AS (
    SELECT *
    FROM {{ ref('stg_control_actions') }}
),

operations AS (
    SELECT
        -- Keys
        {{ dbt_utils.generate_surrogate_key([
            'sensor_data.device_id',
            'sensor_data.reading_date',
            'sensor_data.reading_hour'
        ]) }} AS operation_id,

        sensor_data.device_id,
        batch_info.batch_id,
        sensor_data.reading_date AS operation_date,
        sensor_data.reading_hour AS operation_hour,

        -- Sensor Metrics (hourly aggregates)
        sensor_data.avg_temperature,
        sensor_data.max_temperature,
        sensor_data.min_temperature,
        sensor_data.std_temperature,

        sensor_data.avg_moisture,
        sensor_data.start_moisture,
        sensor_data.end_moisture,
        sensor_data.moisture_reduction,
        sensor_data.drying_rate,

        sensor_data.avg_pressure,
        sensor_data.avg_humidity,

        -- Energy Metrics
        sensor_data.total_energy_kwh,
        sensor_data.energy_per_moisture_point,

        -- Prediction Metrics
        predictions.predicted_moisture,
        predictions.prediction_confidence,
        predictions.prediction_error,

        -- Control Actions
        control_actions.control_action_count,
        control_actions.avg_temperature_setpoint,
        control_actions.avg_airflow_setpoint,

        -- Efficiency Metrics
        CASE
            WHEN sensor_data.moisture_reduction > 0
            THEN sensor_data.total_energy_kwh / sensor_data.moisture_reduction
            ELSE NULL
        END AS energy_efficiency,

        CASE
            WHEN sensor_data.drying_rate > 0 THEN 'active_drying'
            WHEN sensor_data.drying_rate = 0 THEN 'stable'
            ELSE 'moisture_increase'
        END AS drying_status,

        -- Quality Indicators
        sensor_data.reading_count,
        sensor_data.valid_reading_count,
        sensor_data.data_quality_score,

        -- Anomaly Flags
        CASE
            WHEN sensor_data.avg_temperature > 400 THEN TRUE
            WHEN sensor_data.std_temperature > 50 THEN TRUE
            ELSE FALSE
        END AS is_temperature_anomaly,

        CASE
            WHEN sensor_data.moisture_reduction < -5 THEN TRUE
            ELSE FALSE
        END AS is_moisture_anomaly,

        -- Metadata
        CURRENT_TIMESTAMP AS _loaded_at

    FROM sensor_data
    LEFT JOIN predictions
        ON sensor_data.device_id = predictions.device_id
        AND sensor_data.reading_date = predictions.prediction_date
        AND sensor_data.reading_hour = predictions.prediction_hour
    LEFT JOIN batch_info
        ON sensor_data.device_id = batch_info.device_id
        AND sensor_data.reading_date BETWEEN batch_info.batch_start_date AND batch_info.batch_end_date
    LEFT JOIN control_actions
        ON sensor_data.device_id = control_actions.device_id
        AND sensor_data.reading_date = control_actions.action_date
        AND sensor_data.reading_hour = control_actions.action_hour
)

SELECT *
FROM operations


-- =============================================================================
-- dbt Tests
-- =============================================================================
-- tests:
--   - unique:
--       column_name: operation_id
--   - not_null:
--       column_name: device_id
--   - accepted_values:
--       column_name: drying_status
--       values: ['active_drying', 'stable', 'moisture_increase']

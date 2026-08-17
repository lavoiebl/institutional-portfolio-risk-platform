-- Governed reporting views and executable data-quality controls.
-- Percentages and returns are decimal fractions. Timestamps are UTC.

CREATE OR REPLACE VIEW vw_portfolio_weights AS
SELECT
    pw.portfolio_id,
    p.portfolio_name,
    p.version AS portfolio_version,
    pw.effective_date,
    pw.asset_id,
    a.ticker,
    a.asset_name,
    a.asset_class_id,
    ac.name AS asset_class_name,
    pw.weight,
    pw.weight_type,
    p.base_currency,
    pw.methodology_version
FROM portfolio_weights AS pw
JOIN portfolios AS p ON p.portfolio_id = pw.portfolio_id
JOIN assets AS a ON a.asset_id = pw.asset_id
JOIN asset_classes AS ac ON ac.asset_class_id = a.asset_class_id;

CREATE OR REPLACE VIEW vw_asset_class_exposures AS
SELECT
    pw.portfolio_id,
    p.portfolio_name,
    pw.effective_date,
    a.asset_class_id,
    ac.name AS asset_class_name,
    pw.weight_type,
    SUM(pw.weight) AS asset_class_weight,
    p.base_currency,
    pw.methodology_version
FROM portfolio_weights AS pw
JOIN portfolios AS p ON p.portfolio_id = pw.portfolio_id
JOIN assets AS a ON a.asset_id = pw.asset_id
JOIN asset_classes AS ac ON ac.asset_class_id = a.asset_class_id
GROUP BY
    pw.portfolio_id, p.portfolio_name, pw.effective_date, a.asset_class_id,
    ac.name, pw.weight_type, p.base_currency, pw.methodology_version;

CREATE OR REPLACE VIEW vw_monthly_returns AS
SELECT
    pr.portfolio_id,
    p.portfolio_name,
    CAST(date_trunc('month', pr.return_date) AS DATE) AS month_start,
    CAST((PRODUCT(1 + pr.portfolio_return) - 1) AS DECIMAL(18, 10)) AS portfolio_return,
    CAST(
        CASE WHEN COUNT(pr.benchmark_return) = COUNT(*)
            THEN PRODUCT(1 + pr.benchmark_return) - 1 END
        AS DECIMAL(18, 10)
    ) AS benchmark_return,
    pr.reporting_currency,
    pr.result_type,
    pr.weight_as_of_date,
    pr.rebalancing_assumption,
    pr.sample_mode,
    pr.methodology_version
FROM portfolio_returns AS pr
JOIN portfolios AS p ON p.portfolio_id = pr.portfolio_id
GROUP BY
    pr.portfolio_id, p.portfolio_name, date_trunc('month', pr.return_date),
    pr.reporting_currency, pr.result_type, pr.weight_as_of_date,
    pr.rebalancing_assumption, pr.sample_mode, pr.methodology_version;

CREATE OR REPLACE VIEW vw_portfolio_vs_benchmark AS
SELECT
    pr.portfolio_id,
    p.portfolio_name,
    p.benchmark_portfolio_id,
    bp.portfolio_name AS benchmark_name,
    pr.return_date,
    pr.portfolio_return,
    pr.benchmark_return,
    pr.active_return,
    pr.reporting_currency,
    pr.result_type,
    pr.weight_as_of_date,
    pr.rebalancing_assumption,
    pr.sample_mode,
    pr.methodology_version
FROM portfolio_returns AS pr
JOIN portfolios AS p ON p.portfolio_id = pr.portfolio_id
LEFT JOIN portfolios AS bp ON bp.portfolio_id = p.benchmark_portfolio_id;

CREATE OR REPLACE VIEW vw_risk_metrics AS
SELECT
    rm.portfolio_id,
    p.portfolio_name,
    rm.as_of_date,
    rm.window_days,
    rm.metric_name,
    rm.metric_value,
    rm.metric_unit,
    p.base_currency,
    rm.methodology_version
FROM risk_metrics AS rm
JOIN portfolios AS p ON p.portfolio_id = rm.portfolio_id;

CREATE OR REPLACE VIEW vw_drawdowns AS
SELECT
    d.portfolio_id,
    p.portfolio_name,
    d.drawdown_date,
    d.wealth_index,
    d.running_peak,
    d.drawdown,
    d.peak_date,
    d.recovery_date,
    d.reporting_currency,
    d.result_type,
    d.weight_as_of_date,
    d.rebalancing_assumption,
    d.sample_mode,
    d.source_methodology_version,
    d.methodology_version
FROM drawdowns AS d
JOIN portfolios AS p ON p.portfolio_id = d.portfolio_id;

CREATE OR REPLACE VIEW vw_rolling_risk AS
SELECT
    rm.portfolio_id,
    p.portfolio_name,
    rm.metric_date,
    rm.window_days,
    rm.metric_name,
    rm.metric_value,
    rm.metric_unit,
    rm.annualization_factor,
    rm.reporting_currency,
    rm.result_type,
    rm.weight_as_of_date,
    rm.rebalancing_assumption,
    rm.sample_mode,
    rm.source_methodology_version,
    rm.methodology_version
FROM rolling_metrics AS rm
JOIN portfolios AS p ON p.portfolio_id = rm.portfolio_id;

CREATE OR REPLACE VIEW vw_var_estimates AS
SELECT
    vr.portfolio_id,
    p.portfolio_name,
    vr.forecast_date,
    vr.model_name,
    vr.confidence_level,
    vr.horizon_days,
    vr.lookback_days,
    vr.var_loss,
    vr.expected_shortfall_loss,
    vr.reporting_currency,
    vr.result_type,
    vr.weight_as_of_date,
    vr.rebalancing_assumption,
    vr.sample_mode,
    vr.source_methodology_version,
    vr.methodology_version
FROM var_results AS vr
JOIN portfolios AS p ON p.portfolio_id = vr.portfolio_id;

CREATE OR REPLACE VIEW vw_var_breaches AS
SELECT
    vb.portfolio_id,
    p.portfolio_name,
    vb.forecast_date,
    vb.model_name,
    vb.confidence_level,
    vb.horizon_days,
    vb.realized_return,
    vb.realized_loss,
    vb.var_loss,
    vb.expected_shortfall_loss,
    vb.breach_flag,
    vb.reporting_currency,
    vb.result_type,
    vb.weight_as_of_date,
    vb.rebalancing_assumption,
    vb.sample_mode,
    vb.source_var_methodology,
    vb.source_performance_methodology,
    vb.methodology_version
FROM var_backtests AS vb
JOIN portfolios AS p ON p.portfolio_id = vb.portfolio_id;

CREATE OR REPLACE VIEW vw_var_backtest_summary AS
SELECT
    vbs.portfolio_id,
    p.portfolio_name,
    vbs.first_forecast_date,
    vbs.last_forecast_date,
    vbs.model_name,
    vbs.confidence_level,
    vbs.horizon_days,
    vbs.observations,
    vbs.expected_breaches,
    vbs.observed_breaches,
    vbs.expected_breach_rate,
    vbs.observed_breach_rate,
    vbs.kupiec_lr_statistic,
    vbs.kupiec_p_value,
    vbs.coverage_status,
    vbs.average_var_loss,
    vbs.average_expected_shortfall_loss,
    vbs.average_breach_loss,
    vbs.maximum_realized_loss,
    vbs.reporting_currency,
    vbs.result_type,
    vbs.weight_as_of_date,
    vbs.rebalancing_assumption,
    vbs.sample_mode,
    vbs.source_var_methodology,
    vbs.source_performance_methodology,
    vbs.methodology_version
FROM var_backtest_summaries AS vbs
JOIN portfolios AS p ON p.portfolio_id = vbs.portfolio_id;

CREATE OR REPLACE VIEW vw_risk_contributions AS
SELECT
    rc.portfolio_id,
    p.portfolio_name,
    rc.as_of_date,
    rc.asset_id,
    a.ticker,
    a.asset_name,
    a.asset_class_id,
    ac.name AS asset_class_name,
    rc.weight,
    rc.marginal_contribution,
    rc.component_contribution,
    rc.pct_contribution,
    rc.portfolio_volatility,
    rc.observation_count,
    rc.sample_start_date,
    rc.lookback_observations,
    rc.diagonal_shrinkage,
    rc.annualization_factor,
    rc.reporting_currency,
    rc.result_type,
    rc.weight_as_of_date,
    rc.sample_mode,
    rc.source_methodology_version,
    rc.methodology_version
FROM risk_contributions AS rc
JOIN portfolios AS p ON p.portfolio_id = rc.portfolio_id
JOIN assets AS a ON a.asset_id = rc.asset_id
JOIN asset_classes AS ac ON ac.asset_class_id = a.asset_class_id;

CREATE OR REPLACE VIEW vw_risk_contribution_by_asset_class AS
SELECT
    rc.portfolio_id,
    p.portfolio_name,
    rc.as_of_date,
    a.asset_class_id,
    ac.name AS asset_class_name,
    SUM(rc.weight) AS weight,
    SUM(rc.component_contribution) AS component_contribution,
    SUM(rc.pct_contribution) AS pct_contribution,
    MAX(rc.portfolio_volatility) AS portfolio_volatility,
    rc.reporting_currency,
    rc.result_type,
    rc.sample_mode,
    rc.methodology_version
FROM risk_contributions AS rc
JOIN portfolios AS p ON p.portfolio_id = rc.portfolio_id
JOIN assets AS a ON a.asset_id = rc.asset_id
JOIN asset_classes AS ac ON ac.asset_class_id = a.asset_class_id
GROUP BY
    rc.portfolio_id, p.portfolio_name, rc.as_of_date, a.asset_class_id,
    ac.name, rc.reporting_currency, rc.result_type, rc.sample_mode, rc.methodology_version;

CREATE OR REPLACE VIEW vw_stress_test_results AS
SELECT
    sr.scenario_id,
    ss.scenario_name,
    ss.scenario_type,
    ss.version AS scenario_version,
    ss.description,
    ss.historical_start_date,
    ss.historical_end_date,
    sr.portfolio_id,
    p.portfolio_name,
    sr.asset_id,
    a.ticker,
    a.asset_class_id,
    ac.name AS asset_class_name,
    sr.weight,
    sr.asset_impact,
    sr.contribution,
    sr.portfolio_impact,
    sr.impact_type,
    sr.reporting_currency,
    sr.result_type,
    sr.weight_as_of_date,
    sr.sample_mode,
    sr.source_methodology_version,
    sr.calculation_method,
    sr.methodology_version
FROM stress_results AS sr
JOIN stress_scenarios AS ss ON ss.scenario_id = sr.scenario_id
JOIN portfolios AS p ON p.portfolio_id = sr.portfolio_id
JOIN assets AS a ON a.asset_id = sr.asset_id
JOIN asset_classes AS ac ON ac.asset_class_id = a.asset_class_id;

CREATE OR REPLACE VIEW vw_rebalance_trades AS
SELECT
    rr.rebalance_run_id,
    rr.as_of_date,
    rr.status,
    rr.recommendation,
    rr.rule_version,
    rr.drift_return_start_date,
    rr.drift_observation_count,
    rr.snapshot_type,
    rr.sample_mode,
    rr.result_type,
    rr.weight_as_of_date,
    rr.breach_count,
    rr.turnover,
    rr.estimated_cost AS portfolio_estimated_cost,
    rr.pre_trade_volatility,
    rr.post_trade_volatility,
    rr.covariance_lookback,
    rr.covariance_shrinkage,
    rr.annualization_factor,
    rt.portfolio_id,
    p.portfolio_name,
    rt.asset_id,
    a.ticker,
    rt.current_weight,
    rt.target_weight,
    rt.lower_band,
    rt.upper_band,
    rt.breach_flag,
    rt.trade_weight,
    rt.current_weight + rt.trade_weight AS post_trade_weight,
    rt.action,
    rt.estimated_cost,
    rt.cost_bps,
    rt.reporting_currency,
    rt.methodology_version
FROM rebalance_trades AS rt
JOIN rebalance_runs AS rr ON rr.rebalance_run_id = rt.rebalance_run_id
JOIN portfolios AS p ON p.portfolio_id = rt.portfolio_id
JOIN assets AS a ON a.asset_id = rt.asset_id;

CREATE OR REPLACE VIEW vw_rebalance_runs AS
SELECT
    rr.rebalance_run_id,
    rr.portfolio_id,
    p.portfolio_name,
    rr.as_of_date,
    rr.status,
    rr.recommendation,
    rr.rule_version,
    rr.drift_return_start_date,
    rr.drift_observation_count,
    rr.snapshot_type,
    rr.sample_mode,
    rr.result_type,
    rr.weight_as_of_date,
    rr.source_methodology_version,
    rr.drift_method,
    rr.breach_count,
    rr.turnover,
    rr.estimated_cost,
    rr.pre_trade_volatility,
    rr.post_trade_volatility,
    rr.covariance_lookback,
    rr.covariance_shrinkage,
    rr.annualization_factor,
    rr.reporting_currency,
    rr.methodology_version
FROM rebalance_runs AS rr
JOIN portfolios AS p ON p.portfolio_id = rr.portfolio_id;

CREATE OR REPLACE VIEW vw_performance_metrics AS
SELECT
    pm.portfolio_id,
    p.portfolio_name,
    p.benchmark_portfolio_id,
    pm.as_of_date,
    pm.sample_start_date,
    pm.observation_count,
    pm.sample_mode,
    pm.result_type,
    pm.weight_as_of_date,
    pm.rebalancing_assumption,
    pm.metric_name,
    pm.metric_value,
    pm.metric_unit,
    pm.reporting_currency,
    pm.annualization_factor,
    pm.risk_free_series_id,
    pm.methodology_version
FROM performance_metrics AS pm
JOIN portfolios AS p ON p.portfolio_id = pm.portfolio_id;

CREATE OR REPLACE VIEW vw_data_quality_checks AS
WITH latest_price_date AS (
    SELECT MAX(price_date) AS max_price_date FROM prices
), governed_benchmark_targets AS (
    SELECT
        pw.portfolio_id,
        pw.effective_date,
        pw.asset_id,
        pw.weight,
        pw.methodology_version
    FROM portfolio_weights AS pw
    WHERE pw.weight_type = 'TARGET'
      AND EXISTS (
          SELECT 1
          FROM portfolios AS p
          WHERE p.benchmark_portfolio_id = pw.portfolio_id
      )
), quality_results AS (
    SELECT
        'DUPLICATE_PRICE' AS check_name,
        'ERROR' AS severity,
        'prices' AS entity_name,
        asset_id || '|' || CAST(price_date AS VARCHAR) AS record_key,
        CAST(COUNT(*) AS VARCHAR) AS observed_value,
        'At most one price per asset and date' AS expected_rule,
        CURRENT_TIMESTAMP AS detected_at,
        MIN(source_run_id) AS pipeline_run_id
    FROM prices
    GROUP BY asset_id, price_date
    HAVING COUNT(*) > 1

    UNION ALL
    SELECT
        'INVALID_PRICE', 'ERROR', 'prices',
        asset_id || '|' || CAST(price_date AS VARCHAR),
        CAST(adjusted_close AS VARCHAR), 'Adjusted close must be greater than zero',
        CURRENT_TIMESTAMP, source_run_id
    FROM prices
    WHERE adjusted_close IS NULL OR adjusted_close <= 0

    UNION ALL
    SELECT
        'MISSING_ASSET_CLASS_MAPPING', 'ERROR', 'assets', a.asset_id,
        COALESCE(a.asset_class_id, 'NULL'), 'Every asset must map to a valid asset class',
        CURRENT_TIMESTAMP, NULL
    FROM assets AS a
    LEFT JOIN asset_classes AS ac ON ac.asset_class_id = a.asset_class_id
    WHERE ac.asset_class_id IS NULL

    UNION ALL
    SELECT
        'PORTFOLIO_WEIGHT_TOTAL', 'ERROR', 'portfolio_weights',
        portfolio_id || '|' || CAST(effective_date AS VARCHAR) || '|' || weight_type
            || '|' || methodology_version,
        CAST(SUM(weight) AS VARCHAR), 'Weights must sum to 1 within tolerance 0.000001',
        CURRENT_TIMESTAMP, NULL
    FROM portfolio_weights
    GROUP BY portfolio_id, effective_date, weight_type, methodology_version
    HAVING ABS(SUM(weight) - 1.0) > 0.000001

    UNION ALL
    SELECT
        'BENCHMARK_WEIGHT_TOTAL', 'ERROR', 'benchmark_weights',
        benchmark_id || '|' || CAST(effective_date AS VARCHAR) || '|'
            || methodology_version,
        CAST(SUM(weight) AS VARCHAR), 'Weights must sum to 1 within tolerance 0.000001',
        CURRENT_TIMESTAMP, NULL
    FROM benchmark_weights
    GROUP BY benchmark_id, effective_date, methodology_version
    HAVING ABS(SUM(weight) - 1.0) > 0.000001

    UNION ALL
    SELECT
        'BENCHMARK_PORTFOLIO_MISMATCH', 'ERROR', 'benchmark_weights',
        COALESCE(bw.benchmark_id, bt.portfolio_id) || '|'
            || CAST(COALESCE(bw.effective_date, bt.effective_date) AS VARCHAR) || '|'
            || COALESCE(bw.asset_id, bt.asset_id) || '|'
            || COALESCE(bw.methodology_version, bt.methodology_version),
        CASE
            WHEN bw.benchmark_id IS NULL THEN 'Missing benchmark_weights row'
            WHEN bt.portfolio_id IS NULL THEN 'Missing benchmark TARGET row'
            ELSE CAST(bw.weight AS VARCHAR) || ' vs ' || CAST(bt.weight AS VARCHAR)
        END,
        'Benchmark weights must exactly match canonical benchmark TARGET rows',
        CURRENT_TIMESTAMP, NULL
    FROM benchmark_weights AS bw
    FULL OUTER JOIN governed_benchmark_targets AS bt
        ON bt.portfolio_id = bw.benchmark_id
        AND bt.effective_date = bw.effective_date
        AND bt.asset_id = bw.asset_id
        AND bt.methodology_version = bw.methodology_version
    WHERE bw.benchmark_id IS NULL
       OR bt.portfolio_id IS NULL
       OR ABS(bw.weight - bt.weight) > 0.000001

    UNION ALL
    SELECT
        'RETURN_PRICE_DATE_ALIGNMENT', 'ERROR', 'daily_returns',
        dr.asset_id || '|' || CAST(dr.return_date AS VARCHAR),
        'Missing same-date price', 'Every daily return date must have a corresponding price',
        CURRENT_TIMESTAMP, dr.source_run_id
    FROM daily_returns AS dr
    LEFT JOIN prices AS px
        ON px.asset_id = dr.asset_id AND px.price_date = dr.return_date
    WHERE px.asset_id IS NULL AND NOT dr.is_model_estimate

    UNION ALL
    SELECT
        'STALE_PRICE_OBSERVATION', 'WARNING', 'prices', a.asset_id,
        COALESCE(CAST(MAX(px.price_date) AS VARCHAR), 'NO_PRICE'),
        'Active assets must be within 5 calendar days of the latest price date',
        CURRENT_TIMESTAMP, NULL
    FROM assets AS a
    LEFT JOIN prices AS px ON px.asset_id = a.asset_id
    CROSS JOIN latest_price_date AS latest
    WHERE a.is_active AND latest.max_price_date IS NOT NULL
    GROUP BY a.asset_id, latest.max_price_date
    HAVING MAX(px.price_date) IS NULL
        OR MAX(px.price_date) < latest.max_price_date - INTERVAL 5 DAY

    UNION ALL
    SELECT
        'EXTREME_DAILY_RETURN', 'WARNING', 'daily_returns',
        asset_id || '|' || CAST(return_date AS VARCHAR), CAST(daily_return AS VARCHAR),
        'Absolute daily return should not exceed 0.25 without review',
        CURRENT_TIMESTAMP, source_run_id
    FROM daily_returns
    WHERE ABS(daily_return) > 0.25

    UNION ALL
    SELECT
        'MISSING_BENCHMARK_REPORTING', 'ERROR', 'portfolio_returns',
        pr.portfolio_id || '|' || CAST(pr.return_date AS VARCHAR),
        CASE
            WHEN pr.benchmark_return IS NULL AND pr.active_return IS NULL THEN 'benchmark_return,active_return'
            WHEN pr.benchmark_return IS NULL THEN 'benchmark_return'
            ELSE 'active_return'
        END,
        'Benchmark-linked portfolios require benchmark and active returns',
        CURRENT_TIMESTAMP, NULL
    FROM portfolio_returns AS pr
    JOIN portfolios AS p ON p.portfolio_id = pr.portfolio_id
    WHERE p.benchmark_portfolio_id IS NOT NULL
      AND (pr.benchmark_return IS NULL OR pr.active_return IS NULL)

    UNION ALL
    SELECT
        'ACTIVE_RETURN_RECONCILIATION', 'ERROR', 'portfolio_returns',
        pr.portfolio_id || '|' || CAST(pr.return_date AS VARCHAR) || '|'
            || pr.methodology_version,
        CAST(pr.active_return AS VARCHAR),
        'Active return must equal portfolio return minus benchmark return within 0.0000000001',
        CURRENT_TIMESTAMP, NULL
    FROM portfolio_returns AS pr
    WHERE pr.benchmark_return IS NOT NULL
      AND pr.active_return IS NOT NULL
      AND ABS(pr.active_return - (pr.portfolio_return - pr.benchmark_return)) > 0.0000000001

    UNION ALL
    SELECT
        'UNCLASSIFIED_PERFORMANCE_LINEAGE', 'ERROR', 'portfolio_returns',
        pr.portfolio_id || '|' || CAST(pr.return_date AS VARCHAR) || '|'
            || pr.methodology_version,
        pr.result_type || '|' || pr.rebalancing_assumption || '|'
            || COALESCE(CAST(pr.weight_as_of_date AS VARCHAR), 'NULL'),
        'Stored portfolio returns require classified result, weight date, and rebalancing rule',
        CURRENT_TIMESTAMP, NULL
    FROM portfolio_returns AS pr
    WHERE pr.result_type = 'UNCLASSIFIED'
       OR pr.rebalancing_assumption = 'UNCLASSIFIED'
       OR pr.weight_as_of_date IS NULL

    UNION ALL
    SELECT
        'UNCLASSIFIED_RISK_LINEAGE', 'ERROR', 'risk_results',
        portfolio_id || '|' || CAST(result_date AS VARCHAR) || '|' || methodology_version,
        result_type || '|' || rebalancing_assumption || '|'
            || COALESCE(CAST(weight_as_of_date AS VARCHAR), 'NULL') || '|'
            || source_methodology_version,
        'Risk results require classified source-performance lineage',
        CURRENT_TIMESTAMP, NULL
    FROM (
        SELECT portfolio_id, drawdown_date AS result_date, result_type, weight_as_of_date,
            rebalancing_assumption, source_methodology_version, methodology_version
        FROM drawdowns
        UNION ALL
        SELECT portfolio_id, metric_date, result_type, weight_as_of_date,
            rebalancing_assumption, source_methodology_version, methodology_version
        FROM rolling_metrics
        UNION ALL
        SELECT portfolio_id, forecast_date, result_type, weight_as_of_date,
            rebalancing_assumption, source_methodology_version, methodology_version
        FROM var_results
    ) AS risk_lineage
    WHERE result_type = 'UNCLASSIFIED'
       OR rebalancing_assumption = 'UNCLASSIFIED'
       OR source_methodology_version = 'UNCLASSIFIED'
       OR weight_as_of_date IS NULL

    UNION ALL
    SELECT
        'RISK_CONTRIBUTION_RECONCILIATION', 'ERROR', 'risk_contributions',
        portfolio_id || '|' || CAST(as_of_date AS VARCHAR) || '|' || methodology_version,
        'weight=' || CAST(SUM(weight) AS VARCHAR)
            || '|component=' || CAST(SUM(component_contribution) AS VARCHAR)
            || '|pct=' || CAST(SUM(pct_contribution) AS VARCHAR),
        'Weights and percentage risk must sum to 1 and components to portfolio volatility',
        CURRENT_TIMESTAMP, NULL
    FROM risk_contributions
    GROUP BY portfolio_id, as_of_date, methodology_version
    HAVING ABS(SUM(weight) - 1.0) > 0.000001
        OR ABS(SUM(component_contribution) - MAX(portfolio_volatility)) > 0.00000001
        OR ABS(SUM(pct_contribution) - 1.0) > 0.00000001

    UNION ALL
    SELECT
        'UNCLASSIFIED_CONTRIBUTION_LINEAGE', 'ERROR', 'risk_contributions',
        portfolio_id || '|' || CAST(as_of_date AS VARCHAR) || '|' || asset_id
            || '|' || methodology_version,
        result_type || '|' || COALESCE(CAST(weight_as_of_date AS VARCHAR), 'NULL')
            || '|' || source_methodology_version,
        'Risk contributions require classified portfolio, weight, and return lineage',
        CURRENT_TIMESTAMP, NULL
    FROM risk_contributions
    WHERE result_type = 'UNCLASSIFIED'
       OR weight_as_of_date IS NULL
       OR source_methodology_version = 'UNCLASSIFIED'

    UNION ALL
    SELECT
        'VAR_BREACH_RECONCILIATION', 'ERROR', 'var_backtests',
        portfolio_id || '|' || CAST(forecast_date AS VARCHAR) || '|' || methodology_version,
        CAST(breach_flag AS VARCHAR) || '|loss=' || CAST(realized_loss AS VARCHAR),
        'Breach must equal realized return below negative VaR and loss must equal max(0,-return)',
        CURRENT_TIMESTAMP, NULL
    FROM var_backtests
    WHERE breach_flag IS DISTINCT FROM (realized_return < -var_loss)
       OR ABS(realized_loss - GREATEST(0, -realized_return)) > 0.0000000001

    UNION ALL
    SELECT
        'UNCLASSIFIED_BACKTEST_LINEAGE', 'ERROR', 'var_backtests',
        portfolio_id || '|' || CAST(forecast_date AS VARCHAR) || '|' || methodology_version,
        result_type || '|' || rebalancing_assumption || '|' || source_var_methodology
            || '|' || source_performance_methodology,
        'VaR backtests require classified portfolio, forecast, and performance lineage',
        CURRENT_TIMESTAMP, NULL
    FROM var_backtests
    WHERE result_type = 'UNCLASSIFIED'
       OR rebalancing_assumption = 'UNCLASSIFIED'
       OR source_var_methodology = 'UNCLASSIFIED'
       OR source_performance_methodology = 'UNCLASSIFIED'
       OR weight_as_of_date IS NULL

    UNION ALL
    SELECT
        'VAR_BACKTEST_SUMMARY_RECONCILIATION', 'ERROR', 'var_backtest_summaries',
        COALESCE(a.portfolio_id, s.portfolio_id) || '|'
            || COALESCE(CAST(a.last_forecast_date AS VARCHAR), CAST(s.last_forecast_date AS VARCHAR))
            || '|' || COALESCE(a.methodology_version, s.methodology_version),
        CASE
            WHEN a.portfolio_id IS NULL THEN 'Missing row-level backtests'
            WHEN s.portfolio_id IS NULL THEN 'Missing backtest summary'
            ELSE 'Summary does not reconcile to row-level backtests'
        END,
        'Summary dates, observations, breaches, rates, and loss averages must reconcile',
        CURRENT_TIMESTAMP, NULL
    FROM (
        SELECT portfolio_id, MIN(forecast_date) AS first_forecast_date,
            MAX(forecast_date) AS last_forecast_date, model_name, confidence_level, horizon_days,
            sample_mode, methodology_version, COUNT(*) AS observations,
            SUM(CASE WHEN breach_flag THEN 1 ELSE 0 END) AS observed_breaches,
            AVG(CASE WHEN breach_flag THEN realized_loss END) AS average_breach_loss,
            MAX(realized_loss) AS maximum_realized_loss
        FROM var_backtests
        GROUP BY portfolio_id, model_name, confidence_level, horizon_days,
            sample_mode, methodology_version
    ) AS a
    FULL OUTER JOIN var_backtest_summaries AS s
        ON s.portfolio_id = a.portfolio_id
        AND s.last_forecast_date = a.last_forecast_date
        AND s.model_name = a.model_name
        AND s.confidence_level = a.confidence_level
        AND s.horizon_days = a.horizon_days
        AND s.sample_mode = a.sample_mode
        AND s.methodology_version = a.methodology_version
    WHERE a.portfolio_id IS NULL OR s.portfolio_id IS NULL
       OR a.first_forecast_date IS DISTINCT FROM s.first_forecast_date
       OR a.observations != s.observations
       OR a.observed_breaches != s.observed_breaches
       OR ABS(CAST(a.observed_breaches AS DOUBLE) / a.observations
            - s.observed_breach_rate) > 0.0000000001
       OR (a.average_breach_loss IS NULL AND s.average_breach_loss IS NOT NULL)
       OR (a.average_breach_loss IS NOT NULL AND s.average_breach_loss IS NULL)
       OR ABS(a.average_breach_loss - s.average_breach_loss) > 0.0000000001
       OR ABS(a.maximum_realized_loss - s.maximum_realized_loss) > 0.0000000001

    UNION ALL
    SELECT
        'STRESS_RESULT_RECONCILIATION', 'ERROR', 'stress_results',
        scenario_id || '|' || portfolio_id || '|' || methodology_version,
        'rows=' || CAST(COUNT(*) AS VARCHAR) || '|weight=' || CAST(SUM(weight) AS VARCHAR)
            || '|contribution=' || CAST(SUM(contribution) AS VARCHAR),
        'Every stress result requires all active assets, weights of 1, and contributions to total',
        CURRENT_TIMESTAMP, NULL
    FROM stress_results
    GROUP BY scenario_id, portfolio_id, methodology_version
    HAVING COUNT(DISTINCT asset_id) != (SELECT COUNT(*) FROM assets WHERE is_active)
        OR ABS(SUM(weight) - 1.0) > 0.000001
        OR ABS(SUM(contribution) - MAX(portfolio_impact)) > 0.00000001

    UNION ALL
    SELECT
        'INVALID_STRESS_IMPACT_LINEAGE', 'ERROR', 'stress_results',
        sr.scenario_id || '|' || sr.portfolio_id || '|' || sr.asset_id,
        sr.impact_type || '|' || sr.result_type || '|' || sr.source_methodology_version,
        'Historical/hypothetical impact types and result lineage must be classified consistently',
        CURRENT_TIMESTAMP, NULL
    FROM stress_results AS sr
    JOIN stress_scenarios AS ss ON ss.scenario_id = sr.scenario_id
    WHERE sr.result_type = 'UNCLASSIFIED'
       OR sr.source_methodology_version = 'UNCLASSIFIED'
       OR sr.calculation_method = 'UNCLASSIFIED'
       OR sr.weight_as_of_date IS NULL
       OR (ss.scenario_type = 'HYPOTHETICAL'
           AND sr.impact_type != 'HYPOTHETICAL_ASSUMPTION')
       OR (ss.scenario_type = 'HISTORICAL'
           AND sr.impact_type NOT IN ('OBSERVED_HISTORICAL', 'MODELED_HISTORICAL_COMPONENT'))

    UNION ALL
    SELECT
        'REBALANCE_RUN_RECONCILIATION', 'ERROR', 'rebalance_runs',
        rr.rebalance_run_id,
        'rows=' || CAST(COUNT(rt.asset_id) AS VARCHAR)
            || '|current=' || CAST(SUM(rt.current_weight) AS VARCHAR)
            || '|target=' || CAST(SUM(rt.target_weight) AS VARCHAR)
            || '|trade=' || CAST(SUM(rt.trade_weight) AS VARCHAR),
        'All active assets required; current/target sum to 1; trades self-finance; totals reconcile',
        CURRENT_TIMESTAMP, NULL
    FROM rebalance_runs AS rr
    LEFT JOIN rebalance_trades AS rt ON rt.rebalance_run_id = rr.rebalance_run_id
    GROUP BY rr.rebalance_run_id, rr.turnover, rr.estimated_cost, rr.breach_count
    HAVING COUNT(rt.asset_id) != (SELECT COUNT(*) FROM assets WHERE is_active)
        OR ABS(SUM(rt.current_weight) - 1.0) > 0.000001
        OR ABS(SUM(rt.target_weight) - 1.0) > 0.000001
        OR ABS(SUM(rt.trade_weight)) > 0.00000001
        OR ABS(0.5 * SUM(ABS(rt.trade_weight)) - rr.turnover) > 0.00000001
        OR ABS(SUM(rt.estimated_cost) - rr.estimated_cost) > 0.00000001
        OR SUM(CASE WHEN rt.breach_flag THEN 1 ELSE 0 END) != rr.breach_count

    UNION ALL
    SELECT
        'INVALID_REBALANCE_TRADE', 'ERROR', 'rebalance_trades',
        rt.rebalance_run_id || '|' || rt.asset_id,
        rt.action || '|trade=' || CAST(rt.trade_weight AS VARCHAR)
            || '|cost=' || CAST(rt.estimated_cost AS VARCHAR),
        'Breach, action, full-reset/no-action trade, and cost arithmetic must reconcile',
        CURRENT_TIMESTAMP, NULL
    FROM rebalance_trades AS rt
    JOIN rebalance_runs AS rr ON rr.rebalance_run_id = rt.rebalance_run_id
    WHERE rt.breach_flag IS DISTINCT FROM
            (rt.current_weight < rt.lower_band OR rt.current_weight > rt.upper_band)
       OR rt.action != CASE
            WHEN rt.trade_weight > 0.0000000001 THEN 'BUY'
            WHEN rt.trade_weight < -0.0000000001 THEN 'SELL'
            ELSE 'HOLD'
          END
       OR ABS(rt.estimated_cost - ABS(rt.trade_weight) * rt.cost_bps / 10000.0)
            > 0.00000001
       OR (rr.recommendation = 'REBALANCE_TO_TARGET'
           AND ABS(rt.trade_weight - (rt.target_weight - rt.current_weight)) > 0.00000001)
       OR (rr.recommendation = 'NO_ACTION' AND ABS(rt.trade_weight) > 0.00000001)

    UNION ALL
    SELECT
        'UNCLASSIFIED_REBALANCE_LINEAGE', 'ERROR', 'rebalance_runs',
        rebalance_run_id,
        snapshot_type || '|' || result_type || '|' || source_methodology_version,
        'Rebalancing requires classified hypothetical snapshot and source lineage',
        CURRENT_TIMESTAMP, NULL
    FROM rebalance_runs
    WHERE snapshot_type = 'UNCLASSIFIED'
       OR result_type = 'UNCLASSIFIED'
       OR source_methodology_version = 'UNCLASSIFIED'
       OR drift_method = 'UNCLASSIFIED'
       OR drift_return_start_date IS NULL
       OR weight_as_of_date IS NULL

    UNION ALL
    SELECT
        'INVALID_POWERBI_EXPORT_LINEAGE', 'ERROR', 'powerbi_export_log',
        export_run_id || '|' || export_name,
        source_relation || '|columns=' || CAST(column_count AS VARCHAR)
            || '|hash=' || content_sha256,
        'Export logs require classified source, positive columns, SHA-256, as-of date, and method',
        CURRENT_TIMESTAMP, export_run_id
    FROM powerbi_export_log
    WHERE source_relation = 'UNCLASSIFIED'
       OR column_count <= 0
       OR LENGTH(content_sha256) != 64
       OR as_of_date IS NULL
       OR methodology_version = 'UNCLASSIFIED'
)
SELECT
    check_name,
    severity,
    entity_name,
    record_key,
    observed_value,
    expected_rule,
    detected_at,
    pipeline_run_id
FROM quality_results;

-- Institutional Multi-Asset Portfolio Construction and Risk Platform
-- Initial governed DuckDB schema. Dates are calendar dates, timestamps are UTC,
-- and weights, returns, rates, shocks, and contributions are decimal fractions.

CREATE TABLE asset_classes (
    asset_class_id VARCHAR PRIMARY KEY,
    name VARCHAR NOT NULL UNIQUE,
    description VARCHAR,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP
);

CREATE TABLE assets (
    asset_id VARCHAR PRIMARY KEY,
    ticker VARCHAR NOT NULL,
    asset_name VARCHAR NOT NULL,
    asset_class_id VARCHAR NOT NULL REFERENCES asset_classes(asset_class_id),
    trading_currency VARCHAR NOT NULL CHECK (length(trading_currency) = 3),
    provider VARCHAR NOT NULL,
    provider_symbol VARCHAR NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (provider, provider_symbol)
);

CREATE TABLE prices (
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    price_date DATE NOT NULL,
    raw_close DECIMAL(24, 8),
    adjusted_close DECIMAL(24, 8) NOT NULL CHECK (adjusted_close > 0),
    currency VARCHAR NOT NULL CHECK (length(currency) = 3),
    source_run_id VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (asset_id, price_date)
);

CREATE TABLE asset_valuations (
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    valuation_date DATE NOT NULL,
    source_price_date DATE NOT NULL,
    local_adjusted_close DECIMAL(24, 8) NOT NULL CHECK (local_adjusted_close > 0),
    trading_currency VARCHAR NOT NULL CHECK (trading_currency IN ('CAD', 'USD')),
    price_age_days INTEGER NOT NULL CHECK (price_age_days >= 0 AND price_age_days <= 7),
    fx_source_date DATE,
    usd_cad DECIMAL(18, 10),
    fx_age_days INTEGER,
    cad_adjusted_value DECIMAL(28, 10) NOT NULL CHECK (cad_adjusted_value > 0),
    valuation_calendar VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    source_run_id VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (asset_id, valuation_date, methodology_version),
    CHECK (source_price_date <= valuation_date),
    CHECK (price_age_days = DATE_DIFF('day', source_price_date, valuation_date)),
    CHECK (
        (trading_currency = 'CAD'
            AND source_price_date = valuation_date
            AND fx_source_date IS NULL
            AND usd_cad IS NULL
            AND fx_age_days IS NULL)
        OR
        (trading_currency = 'USD'
            AND fx_source_date IS NOT NULL
            AND fx_source_date <= valuation_date
            AND usd_cad > 0
            AND fx_age_days IS NOT NULL
            AND fx_age_days >= 0
            AND fx_age_days <= 7
            AND fx_age_days = DATE_DIFF('day', fx_source_date, valuation_date))
    )
);

CREATE TABLE daily_returns (
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    return_date DATE NOT NULL,
    daily_return DECIMAL(18, 10) NOT NULL,
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    return_source VARCHAR NOT NULL DEFAULT 'YAHOO_ADJUSTED',
    is_model_estimate BOOLEAN NOT NULL DEFAULT FALSE,
    methodology_version VARCHAR NOT NULL,
    source_run_id VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (asset_id, return_date, methodology_version)
);

CREATE TABLE reference_rates (
    series_id VARCHAR NOT NULL,
    rate_date DATE NOT NULL,
    annualized_rate DECIMAL(18, 10) NOT NULL CHECK (annualized_rate > -1),
    rate_unit VARCHAR NOT NULL CHECK (rate_unit = 'DECIMAL'),
    provider VARCHAR NOT NULL,
    source_run_id VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (series_id, rate_date)
);

CREATE TABLE portfolios (
    portfolio_id VARCHAR PRIMARY KEY,
    portfolio_name VARCHAR NOT NULL,
    version VARCHAR NOT NULL,
    construction_method VARCHAR NOT NULL,
    benchmark_portfolio_id VARCHAR REFERENCES portfolios(portfolio_id),
    base_currency VARCHAR NOT NULL CHECK (length(base_currency) = 3),
    methodology_version VARCHAR NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (portfolio_name, version)
);

CREATE TABLE portfolio_weights (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    effective_date DATE NOT NULL,
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    weight DECIMAL(18, 10) NOT NULL CHECK (weight >= 0 AND weight <= 1),
    weight_type VARCHAR NOT NULL CHECK (weight_type IN ('TARGET', 'OBSERVED')),
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (portfolio_id, effective_date, asset_id, weight_type, methodology_version)
);

CREATE TABLE benchmark_weights (
    benchmark_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    effective_date DATE NOT NULL,
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    weight DECIMAL(18, 10) NOT NULL CHECK (weight >= 0 AND weight <= 1),
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (benchmark_id, effective_date, asset_id, methodology_version)
);

CREATE TABLE portfolio_returns (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    return_date DATE NOT NULL,
    portfolio_return DECIMAL(18, 10) NOT NULL,
    benchmark_return DECIMAL(18, 10),
    active_return DECIMAL(18, 10),
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    result_type VARCHAR NOT NULL DEFAULT 'UNCLASSIFIED' CHECK (
        result_type IN (
            'UNCLASSIFIED', 'HYPOTHETICAL_STATIC_BACKCAST',
            'IN_SAMPLE_OPTIMIZED_BACKCAST', 'HYPOTHETICAL_RULE_BACKCAST', 'OBSERVED'
        )
    ),
    weight_as_of_date DATE,
    rebalancing_assumption VARCHAR NOT NULL DEFAULT 'UNCLASSIFIED' CHECK (
        rebalancing_assumption IN ('UNCLASSIFIED', 'DAILY_CONSTANT_WEIGHT')
    ),
    sample_mode VARCHAR NOT NULL DEFAULT 'CORE' CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    source_return_methodology_version VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (portfolio_id, return_date, methodology_version)
);

CREATE TABLE performance_metrics (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    as_of_date DATE NOT NULL,
    sample_start_date DATE NOT NULL,
    observation_count INTEGER NOT NULL CHECK (observation_count > 1),
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    result_type VARCHAR NOT NULL CHECK (
        result_type IN (
            'HYPOTHETICAL_STATIC_BACKCAST', 'IN_SAMPLE_OPTIMIZED_BACKCAST',
            'HYPOTHETICAL_RULE_BACKCAST', 'OBSERVED'
        )
    ),
    weight_as_of_date DATE NOT NULL,
    rebalancing_assumption VARCHAR NOT NULL CHECK (
        rebalancing_assumption = 'DAILY_CONSTANT_WEIGHT'
    ),
    metric_name VARCHAR NOT NULL,
    metric_value DECIMAL(24, 10) NOT NULL,
    metric_unit VARCHAR NOT NULL,
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    annualization_factor INTEGER NOT NULL CHECK (annualization_factor > 0),
    risk_free_series_id VARCHAR NOT NULL,
    source_return_methodology_version VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (portfolio_id, as_of_date, sample_mode, metric_name, methodology_version),
    CHECK (sample_start_date <= as_of_date)
);

CREATE TABLE risk_metrics (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    as_of_date DATE NOT NULL,
    window_days INTEGER NOT NULL CHECK (window_days > 0),
    metric_name VARCHAR NOT NULL,
    metric_value DECIMAL(24, 10) NOT NULL,
    metric_unit VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (portfolio_id, as_of_date, window_days, metric_name, methodology_version)
);

CREATE TABLE rolling_metrics (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    metric_date DATE NOT NULL,
    window_days INTEGER NOT NULL CHECK (window_days > 0),
    metric_name VARCHAR NOT NULL,
    metric_value DECIMAL(24, 10) NOT NULL,
    metric_unit VARCHAR NOT NULL,
    annualization_factor INTEGER NOT NULL CHECK (annualization_factor > 0),
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    result_type VARCHAR NOT NULL,
    weight_as_of_date DATE NOT NULL,
    rebalancing_assumption VARCHAR NOT NULL,
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    source_methodology_version VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (portfolio_id, metric_date, window_days, metric_name, methodology_version)
);

CREATE TABLE drawdowns (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    drawdown_date DATE NOT NULL,
    wealth_index DECIMAL(24, 10) NOT NULL CHECK (wealth_index > 0),
    running_peak DECIMAL(24, 10) NOT NULL CHECK (running_peak > 0),
    drawdown DECIMAL(18, 10) NOT NULL CHECK (drawdown <= 0),
    peak_date DATE NOT NULL,
    recovery_date DATE,
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    result_type VARCHAR NOT NULL,
    weight_as_of_date DATE NOT NULL,
    rebalancing_assumption VARCHAR NOT NULL,
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    source_methodology_version VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (portfolio_id, drawdown_date, methodology_version),
    CHECK (peak_date <= drawdown_date),
    CHECK (recovery_date IS NULL OR recovery_date >= drawdown_date)
);

CREATE TABLE var_results (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    forecast_date DATE NOT NULL,
    model_name VARCHAR NOT NULL,
    confidence_level DECIMAL(8, 6) NOT NULL CHECK (confidence_level > 0 AND confidence_level < 1),
    horizon_days INTEGER NOT NULL CHECK (horizon_days > 0),
    lookback_days INTEGER NOT NULL CHECK (lookback_days > 0),
    var_loss DECIMAL(18, 10) NOT NULL CHECK (var_loss >= 0),
    expected_shortfall_loss DECIMAL(18, 10) CHECK (expected_shortfall_loss >= var_loss),
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    result_type VARCHAR NOT NULL,
    weight_as_of_date DATE NOT NULL,
    rebalancing_assumption VARCHAR NOT NULL,
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    source_methodology_version VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (
        portfolio_id, forecast_date, model_name, confidence_level,
        horizon_days, methodology_version
    )
);

CREATE TABLE var_backtests (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    forecast_date DATE NOT NULL,
    model_name VARCHAR NOT NULL,
    confidence_level DECIMAL(8, 6) NOT NULL CHECK (confidence_level > 0 AND confidence_level < 1),
    horizon_days INTEGER NOT NULL CHECK (horizon_days > 0),
    realized_return DECIMAL(18, 10) NOT NULL,
    realized_loss DECIMAL(18, 10) NOT NULL CHECK (realized_loss >= 0),
    var_loss DECIMAL(18, 10) NOT NULL CHECK (var_loss >= 0),
    expected_shortfall_loss DECIMAL(18, 10) NOT NULL CHECK (
        expected_shortfall_loss >= var_loss
    ),
    breach_flag BOOLEAN NOT NULL,
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    result_type VARCHAR NOT NULL,
    weight_as_of_date DATE NOT NULL,
    rebalancing_assumption VARCHAR NOT NULL,
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    source_var_methodology VARCHAR NOT NULL,
    source_performance_methodology VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (
        portfolio_id, forecast_date, model_name, confidence_level,
        horizon_days, methodology_version
    )
);

CREATE TABLE var_backtest_summaries (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    first_forecast_date DATE NOT NULL,
    last_forecast_date DATE NOT NULL,
    model_name VARCHAR NOT NULL,
    confidence_level DECIMAL(8, 6) NOT NULL CHECK (confidence_level > 0 AND confidence_level < 1),
    horizon_days INTEGER NOT NULL CHECK (horizon_days > 0),
    observations INTEGER NOT NULL CHECK (observations > 0),
    expected_breaches DECIMAL(18, 10) NOT NULL CHECK (expected_breaches >= 0),
    observed_breaches INTEGER NOT NULL CHECK (observed_breaches >= 0),
    expected_breach_rate DECIMAL(18, 10) NOT NULL CHECK (
        expected_breach_rate >= 0 AND expected_breach_rate <= 1
    ),
    observed_breach_rate DECIMAL(18, 10) NOT NULL CHECK (
        observed_breach_rate >= 0 AND observed_breach_rate <= 1
    ),
    kupiec_lr_statistic DECIMAL(24, 10) NOT NULL CHECK (kupiec_lr_statistic >= 0),
    kupiec_p_value DECIMAL(18, 10) NOT NULL CHECK (kupiec_p_value >= 0 AND kupiec_p_value <= 1),
    coverage_status VARCHAR NOT NULL CHECK (
        coverage_status IN ('NOT_REJECTED_5_PERCENT', 'REJECTED_5_PERCENT')
    ),
    average_var_loss DECIMAL(18, 10) NOT NULL CHECK (average_var_loss >= 0),
    average_expected_shortfall_loss DECIMAL(18, 10) NOT NULL CHECK (
        average_expected_shortfall_loss >= average_var_loss
    ),
    average_breach_loss DECIMAL(18, 10) CHECK (average_breach_loss >= 0),
    maximum_realized_loss DECIMAL(18, 10) NOT NULL CHECK (maximum_realized_loss >= 0),
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    result_type VARCHAR NOT NULL,
    weight_as_of_date DATE NOT NULL,
    rebalancing_assumption VARCHAR NOT NULL,
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    source_var_methodology VARCHAR NOT NULL,
    source_performance_methodology VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (
        portfolio_id, last_forecast_date, model_name, confidence_level,
        horizon_days, sample_mode, methodology_version
    ),
    CHECK (first_forecast_date <= last_forecast_date),
    CHECK (observed_breaches <= observations)
);

CREATE TABLE risk_contributions (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    as_of_date DATE NOT NULL,
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    weight DECIMAL(18, 10) NOT NULL CHECK (weight >= 0 AND weight <= 1),
    marginal_contribution DECIMAL(24, 10) NOT NULL,
    component_contribution DECIMAL(24, 10) NOT NULL,
    pct_contribution DECIMAL(18, 10) NOT NULL,
    portfolio_volatility DECIMAL(24, 10) NOT NULL CHECK (portfolio_volatility > 0),
    observation_count INTEGER NOT NULL CHECK (observation_count > 1),
    sample_start_date DATE NOT NULL,
    lookback_observations INTEGER NOT NULL CHECK (lookback_observations > 1),
    diagonal_shrinkage DECIMAL(8, 6) NOT NULL CHECK (
        diagonal_shrinkage >= 0 AND diagonal_shrinkage <= 1
    ),
    annualization_factor INTEGER NOT NULL CHECK (annualization_factor > 0),
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    result_type VARCHAR NOT NULL,
    weight_as_of_date DATE NOT NULL,
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    source_methodology_version VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (portfolio_id, as_of_date, asset_id, methodology_version),
    CHECK (sample_start_date <= as_of_date)
);

CREATE TABLE stress_scenarios (
    scenario_id VARCHAR PRIMARY KEY,
    scenario_name VARCHAR NOT NULL,
    scenario_type VARCHAR NOT NULL CHECK (scenario_type IN ('HISTORICAL', 'HYPOTHETICAL')),
    version VARCHAR NOT NULL,
    description VARCHAR NOT NULL,
    historical_start_date DATE,
    historical_end_date DATE,
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    calculation_method VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (scenario_name, version),
    CHECK (
        (scenario_type = 'HISTORICAL' AND historical_start_date IS NOT NULL
            AND historical_end_date IS NOT NULL
            AND historical_start_date <= historical_end_date)
        OR
        (scenario_type = 'HYPOTHETICAL' AND historical_start_date IS NULL
            AND historical_end_date IS NULL)
    )
);

CREATE TABLE stress_assumptions (
    scenario_id VARCHAR NOT NULL REFERENCES stress_scenarios(scenario_id),
    asset_class_id VARCHAR NOT NULL REFERENCES asset_classes(asset_class_id),
    shock_return DECIMAL(18, 10) NOT NULL,
    assumption_source VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (scenario_id, asset_class_id, methodology_version)
);

CREATE TABLE stress_results (
    scenario_id VARCHAR NOT NULL REFERENCES stress_scenarios(scenario_id),
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    weight DECIMAL(18, 10) NOT NULL CHECK (weight >= 0 AND weight <= 1),
    asset_impact DECIMAL(18, 10) NOT NULL,
    contribution DECIMAL(18, 10) NOT NULL,
    portfolio_impact DECIMAL(18, 10) NOT NULL,
    impact_type VARCHAR NOT NULL CHECK (
        impact_type IN (
            'OBSERVED_HISTORICAL', 'MODELED_HISTORICAL_COMPONENT',
            'HYPOTHETICAL_ASSUMPTION'
        )
    ),
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    result_type VARCHAR NOT NULL,
    weight_as_of_date DATE NOT NULL,
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    source_methodology_version VARCHAR NOT NULL,
    calculation_method VARCHAR NOT NULL,
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (scenario_id, portfolio_id, asset_id, methodology_version)
);

CREATE TABLE rebalance_rules (
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    rule_version VARCHAR NOT NULL,
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    target_weight DECIMAL(18, 10) NOT NULL CHECK (target_weight >= 0 AND target_weight <= 1),
    lower_band DECIMAL(18, 10) NOT NULL CHECK (lower_band >= 0 AND lower_band <= 1),
    upper_band DECIMAL(18, 10) NOT NULL CHECK (upper_band >= 0 AND upper_band <= 1),
    cost_bps DECIMAL(12, 4) NOT NULL CHECK (cost_bps >= 0),
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (portfolio_id, rule_version, asset_id),
    CHECK (lower_band <= target_weight AND target_weight <= upper_band)
);

CREATE TABLE rebalance_runs (
    rebalance_run_id VARCHAR PRIMARY KEY,
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    as_of_date DATE NOT NULL,
    rule_version VARCHAR NOT NULL,
    status VARCHAR NOT NULL CHECK (status IN ('PROPOSED', 'APPROVED', 'REJECTED', 'EXECUTED')),
    recommendation VARCHAR NOT NULL CHECK (recommendation IN ('REBALANCE_TO_TARGET', 'NO_ACTION')),
    assumed_reset_date DATE NOT NULL,
    drift_return_start_date DATE NOT NULL,
    drift_observation_count BIGINT NOT NULL CHECK (drift_observation_count > 0),
    snapshot_type VARCHAR NOT NULL,
    sample_mode VARCHAR NOT NULL CHECK (sample_mode IN ('CORE', 'ALL_OBSERVED')),
    result_type VARCHAR NOT NULL,
    weight_as_of_date DATE NOT NULL,
    source_methodology_version VARCHAR NOT NULL,
    drift_method VARCHAR NOT NULL,
    breach_count BIGINT NOT NULL CHECK (breach_count >= 0),
    turnover DECIMAL(18, 10) NOT NULL CHECK (turnover >= 0),
    estimated_cost DECIMAL(18, 10) NOT NULL CHECK (estimated_cost >= 0),
    pre_trade_volatility DECIMAL(18, 10) NOT NULL CHECK (pre_trade_volatility >= 0),
    post_trade_volatility DECIMAL(18, 10) NOT NULL CHECK (post_trade_volatility >= 0),
    covariance_lookback BIGINT NOT NULL CHECK (covariance_lookback > 1),
    covariance_shrinkage DECIMAL(8, 6) NOT NULL CHECK (covariance_shrinkage >= 0 AND covariance_shrinkage <= 1),
    annualization_factor INTEGER NOT NULL CHECK (annualization_factor > 0),
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    UNIQUE (portfolio_id, as_of_date, rule_version),
    CHECK (weight_as_of_date <= assumed_reset_date),
    CHECK (assumed_reset_date < drift_return_start_date)
);

CREATE TABLE rebalance_trades (
    rebalance_run_id VARCHAR NOT NULL REFERENCES rebalance_runs(rebalance_run_id),
    portfolio_id VARCHAR NOT NULL REFERENCES portfolios(portfolio_id),
    asset_id VARCHAR NOT NULL REFERENCES assets(asset_id),
    current_weight DECIMAL(18, 10) NOT NULL CHECK (current_weight >= 0 AND current_weight <= 1),
    target_weight DECIMAL(18, 10) NOT NULL CHECK (target_weight >= 0 AND target_weight <= 1),
    lower_band DECIMAL(18, 10) NOT NULL CHECK (lower_band >= 0 AND lower_band <= 1),
    upper_band DECIMAL(18, 10) NOT NULL CHECK (upper_band >= 0 AND upper_band <= 1),
    breach_flag BOOLEAN NOT NULL,
    trade_weight DECIMAL(18, 10) NOT NULL,
    action VARCHAR NOT NULL CHECK (action IN ('BUY', 'SELL', 'HOLD')),
    estimated_cost DECIMAL(24, 8) NOT NULL CHECK (estimated_cost >= 0),
    cost_bps DECIMAL(12, 4) NOT NULL CHECK (cost_bps >= 0),
    reporting_currency VARCHAR NOT NULL CHECK (length(reporting_currency) = 3),
    methodology_version VARCHAR NOT NULL,
    created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY (rebalance_run_id, asset_id),
    CHECK (lower_band <= target_weight AND target_weight <= upper_band)
);

CREATE TABLE powerbi_export_log (
    export_run_id VARCHAR NOT NULL,
    export_name VARCHAR NOT NULL,
    exported_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
    row_count BIGINT NOT NULL CHECK (row_count >= 0),
    quality_status VARCHAR NOT NULL CHECK (quality_status IN ('PASS', 'WARNING', 'FAIL')),
    output_path VARCHAR NOT NULL,
    source_relation VARCHAR NOT NULL,
    column_count INTEGER NOT NULL CHECK (column_count > 0),
    content_sha256 VARCHAR NOT NULL CHECK (length(content_sha256) = 64),
    as_of_date DATE NOT NULL,
    methodology_version VARCHAR NOT NULL,
    PRIMARY KEY (export_run_id, export_name)
);

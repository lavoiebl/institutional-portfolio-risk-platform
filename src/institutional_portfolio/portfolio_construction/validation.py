"""Validation for versioned strategic portfolio definitions."""

from collections.abc import Collection, Sequence
from decimal import Decimal

from institutional_portfolio.portfolio_construction.models import PortfolioSpec

WEIGHT_TOLERANCE = Decimal("0.000001")


def validate_portfolio_spec(
    spec: PortfolioSpec,
    known_asset_ids: Collection[str],
    tolerance: Decimal = WEIGHT_TOLERANCE,
) -> None:
    """Reject invalid definitions without modifying or normalizing supplied weights."""
    if not all(
        (
            spec.portfolio_id,
            spec.portfolio_name,
            spec.version,
            spec.construction_method,
            spec.methodology_version,
            spec.constraint_version,
        )
    ):
        raise ValueError("Portfolio identity and version fields must be non-empty")
    if spec.base_currency != "CAD":
        raise ValueError(f"{spec.portfolio_id} must use CAD as its base currency")
    if tolerance < 0:
        raise ValueError("Weight tolerance must be non-negative")
    if not spec.allocations:
        raise ValueError(f"{spec.portfolio_id} must contain allocations")

    asset_ids = [allocation.asset_id for allocation in spec.allocations]
    duplicate_ids = sorted({asset_id for asset_id in asset_ids if asset_ids.count(asset_id) > 1})
    if duplicate_ids:
        raise ValueError(f"Duplicate allocations: {duplicate_ids}")
    unknown_ids = sorted(set(asset_ids) - set(known_asset_ids))
    if unknown_ids:
        raise ValueError(f"Unknown assets: {unknown_ids}")
    ineligible_ids = sorted(set(asset_ids) - set(spec.eligible_asset_ids))
    if ineligible_ids:
        raise ValueError(f"Ineligible assets for {spec.portfolio_id}: {ineligible_ids}")
    missing_required = sorted(set(spec.required_asset_ids) - set(asset_ids))
    if missing_required:
        raise ValueError(f"Missing required assets for {spec.portfolio_id}: {missing_required}")
    unknown_eligibility = sorted(set(spec.eligible_asset_ids) - set(known_asset_ids))
    if unknown_eligibility:
        raise ValueError(f"Unknown eligible assets: {unknown_eligibility}")

    weights = {allocation.asset_id: allocation.weight for allocation in spec.allocations}
    for asset_id, weight in weights.items():
        if not weight.is_finite() or weight <= 0 or weight > 1:
            raise ValueError(f"Invalid stored weight for {asset_id}: {weight}")
    observed_total = sum(weights.values(), start=Decimal("0"))
    if abs(observed_total - Decimal("1")) > tolerance:
        raise ValueError(
            f"{spec.portfolio_id} weights total {observed_total}; required 1 within {tolerance}"
        )

    bound_ids = [asset_bound.asset_id for asset_bound in spec.asset_bounds]
    if len(bound_ids) != len(set(bound_ids)):
        raise ValueError(f"{spec.portfolio_id} contains duplicate asset bounds")
    if set(bound_ids) != set(spec.eligible_asset_ids):
        raise ValueError(f"{spec.portfolio_id} asset bounds must cover every eligible asset")
    for asset_bound in spec.asset_bounds:
        if (
            asset_bound.minimum < 0
            or asset_bound.maximum > 1
            or asset_bound.minimum > asset_bound.maximum
        ):
            raise ValueError(f"Invalid bounds for {asset_bound.asset_id}")
        weight = weights.get(asset_bound.asset_id, Decimal("0"))
        if weight < asset_bound.minimum or weight > asset_bound.maximum:
            raise ValueError(
                f"{asset_bound.asset_id} weight {weight} violates bounds "
                f"[{asset_bound.minimum}, {asset_bound.maximum}]"
            )

    group_names = [group_bound.name for group_bound in spec.group_bounds]
    if len(group_names) != len(set(group_names)):
        raise ValueError(f"{spec.portfolio_id} contains duplicate group bounds")
    for group_bound in spec.group_bounds:
        if (
            not group_bound.name
            or not group_bound.asset_ids
            or len(group_bound.asset_ids) != len(set(group_bound.asset_ids))
        ):
            raise ValueError("Group bounds require a name and unique member assets")
        unknown_members = sorted(set(group_bound.asset_ids) - set(spec.eligible_asset_ids))
        if unknown_members:
            raise ValueError(f"Unknown members in group {group_bound.name}: {unknown_members}")
        if (
            group_bound.minimum < 0
            or group_bound.maximum > 1
            or group_bound.minimum > group_bound.maximum
        ):
            raise ValueError(f"Invalid bounds for group {group_bound.name}")
        group_weight = sum(
            (weights.get(asset_id, Decimal("0")) for asset_id in group_bound.asset_ids),
            Decimal("0"),
        )
        if group_weight < group_bound.minimum or group_weight > group_bound.maximum:
            raise ValueError(
                f"Group {group_bound.name} weight {group_weight} violates bounds "
                f"[{group_bound.minimum}, {group_bound.maximum}]"
            )


def validate_portfolio_set(
    specs: Sequence[PortfolioSpec],
    known_asset_ids: Collection[str],
) -> None:
    """Validate individual definitions and all benchmark relationships."""
    if not specs:
        raise ValueError("At least one portfolio specification is required")
    portfolio_ids = [spec.portfolio_id for spec in specs]
    if len(portfolio_ids) != len(set(portfolio_ids)):
        raise ValueError("Portfolio IDs must be unique")
    natural_keys = [(spec.portfolio_name, spec.version) for spec in specs]
    if len(natural_keys) != len(set(natural_keys)):
        raise ValueError("Portfolio name/version pairs must be unique")
    for spec in specs:
        validate_portfolio_spec(spec, known_asset_ids)

    by_id = {spec.portfolio_id: spec for spec in specs}
    for spec in specs:
        benchmark_id = spec.benchmark_portfolio_id
        if benchmark_id is None:
            continue
        if benchmark_id == spec.portfolio_id:
            raise ValueError(f"{spec.portfolio_id} cannot benchmark itself")
        if benchmark_id not in by_id:
            raise ValueError(f"Missing benchmark portfolio: {benchmark_id}")

    for starting_id in portfolio_ids:
        visited: set[str] = set()
        current_id: str | None = starting_id
        while current_id is not None:
            if current_id in visited:
                raise ValueError(f"Cyclic benchmark relationship involving {current_id}")
            visited.add(current_id)
            current_id = by_id[current_id].benchmark_portfolio_id

"""Dynamic Runway Configuration Manager.

Implements wind-triggered and time-based runway configuration changes
per FAA 7110.65 3-5-1 (Runway Selection).

Key regulatory requirements:
- FAA 7110.65 3-5-1: Runway Selection - Controllers must specify active runway
- FAA 7110.65 3-9-6: Wind Information - Issue wind info with runway assignment
- AIM 4-3-3: Traffic Patterns - Standard left-hand patterns unless specified
- AC 150/5060-5: Airport Capacity and Delay - Runway configuration impact

Runway configuration changes are typically triggered by:
- Wind shifts requiring tailwind/crosswind limit compliance
- Time-based curfews and noise abatement procedures
- Weather conditions (visibility, ceiling, precipitation)
- Traffic demand and runway capacity optimization
"""

from dataclasses import dataclass, field
from datetime import datetime, time
from enum import Enum, auto
from typing import Optional


class ConfigChangeReason(Enum):
    """Reason for runway configuration change."""

    WIND_SHIFT = auto()  # Wind exceeds tailwind/crosswind limits
    NOISE_CURFEW = auto()  # Time-based noise abatement
    WEATHER = auto()  # Low visibility, ceiling, or precipitation
    TRAFFIC_DEMAND = auto()  # Optimize for current traffic flow
    MAINTENANCE = auto()  # Runway closure or maintenance
    MANUAL = auto()  # Manual controller override


@dataclass
class WindThreshold:
    """Wind limits for runway operations per FAA AC 150/5060-5.

    Standard limits:
    - Tailwind: 10 knots maximum (5 knots for some aircraft)
    - Crosswind: 15 knots typical (varies by aircraft category)

    Attributes:
        max_tailwind_kt: Maximum tailwind component (knots)
        max_crosswind_kt: Maximum crosswind component (knots)
    """

    max_tailwind_kt: float = 10.0
    max_crosswind_kt: float = 15.0


@dataclass
class NoiseCurfew:
    """Noise abatement curfew configuration.

    Many airports implement curfews per 14 CFR Part 161 (Airport Noise
    and Access Restrictions). Common restrictions include:
    - Runway use restrictions during overnight hours
    - Preferential runway assignments
    - Required departure procedures

    Attributes:
        curfew_id: Unique identifier for this curfew
        start_time: Curfew start time (local time)
        end_time: Curfew end time (local time)
        prohibited_runways: Runways that cannot be used during curfew
        preferred_runways: Preferred runways during curfew (if any)
    """

    curfew_id: str
    start_time: time
    end_time: time
    prohibited_runways: list[str] = field(default_factory=list)
    preferred_runways: list[str] = field(default_factory=list)

    def is_active(self, current_time: time) -> bool:
        """Check if curfew is currently active.

        Handles curfews that cross midnight.

        Args:
            current_time: Current local time

        Returns:
            True if curfew is active
        """
        if self.start_time <= self.end_time:
            # Same day curfew (e.g., 2300-0600)
            return self.start_time <= current_time <= self.end_time
        else:
            # Crosses midnight (e.g., 2300-0600)
            return current_time >= self.start_time or current_time <= self.end_time


@dataclass
class RunwayConfiguration:
    """Runway configuration definition.

    A runway configuration specifies which runways are used for arrivals
    and departures. Configurations are typically named (e.g., "West Plan",
    "East Plan") and selected based on wind, time, and traffic.

    Per FAA 7110.65 3-5-1, controllers must consider:
    - Wind direction and velocity
    - Available runway length
    - Traffic conditions
    - Noise abatement procedures
    - Airport configuration

    Attributes:
        config_id: Unique configuration identifier
        name: Configuration name (e.g., "West Plan", "27 Arrivals")
        arrival_runways: List of runway identifiers for arrivals
        departure_runways: List of runway identifiers for departures
        effective_time: When this configuration became active
        reason: Reason for configuration change
        wind_direction_range: Optimal wind direction range (degrees, optional)
        notes: Additional notes or restrictions
    """

    config_id: str
    name: str
    arrival_runways: list[str]
    departure_runways: list[str]
    effective_time: datetime
    reason: ConfigChangeReason
    wind_direction_range: Optional[tuple[int, int]] = None
    notes: str = ""


class RunwayConfigurationManager:
    """Manages dynamic runway configuration changes.

    Implements FAA 7110.65 3-5-1 runway selection procedures with
    automatic configuration changes based on:
    - Wind conditions (tailwind/crosswind limits)
    - Time-based curfews and noise abatement
    - Manual controller intervention

    The manager maintains a history of configuration changes and
    enforces wind limits and curfew restrictions.
    """

    def __init__(
        self,
        airport_id: str,
        wind_thresholds: Optional[WindThreshold] = None
    ) -> None:
        """Initialize runway configuration manager.

        Args:
            airport_id: ICAO airport identifier
            wind_thresholds: Wind limits for runway operations
        """
        self.airport_id = airport_id
        self.wind_thresholds = wind_thresholds or WindThreshold()

        # Available runway configurations
        self.configurations: dict[str, RunwayConfiguration] = {}

        # Current active configuration
        self.active_config: Optional[RunwayConfiguration] = None

        # Configuration change history
        self.config_history: list[RunwayConfiguration] = []

        # Active curfews
        self.curfews: list[NoiseCurfew] = []

    def add_configuration(
        self,
        config_id: str,
        name: str,
        arrival_runways: list[str],
        departure_runways: list[str],
        wind_direction_range: Optional[tuple[int, int]] = None,
        notes: str = ""
    ) -> None:
        """Add a runway configuration.

        Args:
            config_id: Unique configuration identifier
            name: Configuration name
            arrival_runways: Runways for arrivals (e.g., ["27L", "27R"])
            departure_runways: Runways for departures
            wind_direction_range: Optimal wind direction range (min, max degrees)
            notes: Additional notes
        """
        config = RunwayConfiguration(
            config_id=config_id,
            name=name,
            arrival_runways=arrival_runways,
            departure_runways=departure_runways,
            effective_time=datetime.now(),
            reason=ConfigChangeReason.MANUAL,
            wind_direction_range=wind_direction_range,
            notes=notes
        )
        self.configurations[config_id] = config

    def add_curfew(
        self,
        curfew_id: str,
        start_time: time,
        end_time: time,
        prohibited_runways: Optional[list[str]] = None,
        preferred_runways: Optional[list[str]] = None
    ) -> None:
        """Add a noise curfew restriction.

        Args:
            curfew_id: Unique curfew identifier
            start_time: Curfew start time
            end_time: Curfew end time
            prohibited_runways: Runways prohibited during curfew
            preferred_runways: Preferred runways during curfew
        """
        curfew = NoiseCurfew(
            curfew_id=curfew_id,
            start_time=start_time,
            end_time=end_time,
            prohibited_runways=prohibited_runways or [],
            preferred_runways=preferred_runways or []
        )
        self.curfews.append(curfew)

    def set_configuration(
        self,
        config_id: str,
        reason: ConfigChangeReason,
        current_time: Optional[datetime] = None
    ) -> bool:
        """Set active runway configuration.

        Per FAA 7110.65 3-5-1, configuration changes must be coordinated
        and communicated to all affected positions.

        Args:
            config_id: Configuration to activate
            reason: Reason for change
            current_time: Time of change (default: now)

        Returns:
            True if configuration was changed successfully
        """
        if config_id not in self.configurations:
            return False

        config = self.configurations[config_id]
        config.effective_time = current_time or datetime.now()
        config.reason = reason

        # Save previous config to history
        if self.active_config:
            self.config_history.append(self.active_config)

        self.active_config = config
        return True

    def check_wind_compliance(
        self,
        runway_heading: int,
        wind_direction: int,
        wind_speed_kt: float
    ) -> tuple[bool, float, float]:
        """Check if wind conditions comply with runway limits.

        Calculates headwind/tailwind and crosswind components and
        checks against configured thresholds.

        Args:
            runway_heading: Runway magnetic heading (0-360 degrees)
            wind_direction: Wind direction (degrees, where wind is FROM)
            wind_speed_kt: Wind speed in knots

        Returns:
            Tuple of (is_compliant, headwind_component, crosswind_component)
            Positive headwind = headwind, negative = tailwind
        """
        # Calculate relative wind angle
        # Wind direction is where wind is FROM
        relative_angle = (wind_direction - runway_heading) % 360

        # Convert to radians
        import math
        angle_rad = math.radians(relative_angle)

        # Calculate components
        # Headwind component: positive = headwind, negative = tailwind
        headwind_component = wind_speed_kt * math.cos(angle_rad)

        # Crosswind component: absolute value
        crosswind_component = abs(wind_speed_kt * math.sin(angle_rad))

        # Check compliance
        tailwind_ok = headwind_component >= -self.wind_thresholds.max_tailwind_kt
        crosswind_ok = crosswind_component <= self.wind_thresholds.max_crosswind_kt

        is_compliant = tailwind_ok and crosswind_ok

        return is_compliant, headwind_component, crosswind_component

    def get_optimal_configuration(
        self,
        wind_direction: int,
        wind_speed_kt: float,
        current_time: Optional[datetime] = None
    ) -> Optional[str]:
        """Determine optimal runway configuration for conditions.

        Considers wind direction, speed, and active curfews to
        recommend the best configuration.

        Args:
            wind_direction: Wind direction (degrees)
            wind_speed_kt: Wind speed (knots)
            current_time: Current time (default: now)

        Returns:
            Configuration ID of optimal configuration, or None
        """
        current_time = current_time or datetime.now()
        current_local_time = current_time.time()

        # Get active curfews
        active_curfews = [c for c in self.curfews if c.is_active(current_local_time)]

        # Get prohibited runways from curfews
        prohibited_runways = set()
        for curfew in active_curfews:
            prohibited_runways.update(curfew.prohibited_runways)

        # Score each configuration
        best_config_id = None
        best_score = -1

        for config_id, config in self.configurations.items():
            # Check if any runways are prohibited
            all_runways = set(config.arrival_runways + config.departure_runways)
            if all_runways & prohibited_runways:
                continue  # Skip configs with prohibited runways

            # Check if configuration has wind direction range
            score = 0
            if config.wind_direction_range:
                min_dir, max_dir = config.wind_direction_range
                if min_dir <= wind_direction <= max_dir:
                    score += 100  # Bonus for being in optimal range

            # Calculate average wind compliance for config runways
            # (simplified - assumes runway heading from identifier)
            compliance_count = 0
            for runway in all_runways:
                # Extract heading from runway ID (e.g., "27L" -> 270)
                try:
                    runway_num = int(''.join(filter(str.isdigit, runway)))
                    runway_heading = runway_num * 10

                    is_compliant, _, _ = self.check_wind_compliance(
                        runway_heading, wind_direction, wind_speed_kt
                    )
                    if is_compliant:
                        compliance_count += 1
                except ValueError:
                    pass  # Skip runways with non-standard identifiers

            # Score based on compliance
            if len(all_runways) > 0:
                score += (compliance_count / len(all_runways)) * 50

            # Prefer configurations with runways in curfew preferred list
            for curfew in active_curfews:
                if curfew.preferred_runways:
                    preferred_in_config = all_runways & set(curfew.preferred_runways)
                    score += len(preferred_in_config) * 10

            if score > best_score:
                best_score = score
                best_config_id = config_id

        return best_config_id

    def get_active_configuration(self) -> Optional[RunwayConfiguration]:
        """Get currently active runway configuration.

        Returns:
            Active configuration or None
        """
        return self.active_config

    def get_configuration_history(self, limit: int = 10) -> list[RunwayConfiguration]:
        """Get recent configuration changes.

        Args:
            limit: Maximum number of historical configs to return

        Returns:
            List of recent configurations (most recent first)
        """
        return list(reversed(self.config_history[-limit:]))

    def get_active_curfews(self, current_time: Optional[datetime] = None) -> list[NoiseCurfew]:
        """Get currently active noise curfews.

        Args:
            current_time: Time to check (default: now)

        Returns:
            List of active curfews
        """
        current_time = current_time or datetime.now()
        current_local_time = current_time.time()
        return [c for c in self.curfews if c.is_active(current_local_time)]

    def close_runway(self, runway_id: str, reason: str = "MAINTENANCE") -> bool:
        """Close a runway, removing it from the active configuration.

        Args:
            runway_id: Runway identifier (e.g., "4L", "13R")
            reason: Reason for closure

        Returns:
            True if runway was closed (removed from active config)
        """
        if not self.active_config:
            return False

        # Track closed runways
        if not hasattr(self, '_closed_runways'):
            self._closed_runways: dict[str, str] = {}

        if runway_id in self._closed_runways:
            return False  # Already closed

        self._closed_runways[runway_id] = reason

        # Remove from active configuration
        if runway_id in self.active_config.arrival_runways:
            self.active_config.arrival_runways.remove(runway_id)
        if runway_id in self.active_config.departure_runways:
            self.active_config.departure_runways.remove(runway_id)

        return True

    def reopen_runway(self, runway_id: str) -> bool:
        """Reopen a previously closed runway.

        Args:
            runway_id: Runway identifier

        Returns:
            True if runway was reopened
        """
        if not hasattr(self, '_closed_runways'):
            return False

        if runway_id not in self._closed_runways:
            return False  # Not closed

        del self._closed_runways[runway_id]

        # Note: We don't automatically add it back to the active config
        # as the controller should manually reassign it
        return True

    def get_closed_runways(self) -> dict[str, str]:
        """Get dictionary of closed runways and their reasons.

        Returns:
            Dictionary mapping runway_id to closure reason
        """
        if not hasattr(self, '_closed_runways'):
            self._closed_runways: dict[str, str] = {}
        return self._closed_runways.copy()


def create_runway_config_manager(
    airport_id: str,
    max_tailwind_kt: float = 10.0,
    max_crosswind_kt: float = 15.0
) -> RunwayConfigurationManager:
    """Factory function to create runway configuration manager.

    Args:
        airport_id: ICAO airport identifier
        max_tailwind_kt: Maximum tailwind component (knots)
        max_crosswind_kt: Maximum crosswind component (knots)

    Returns:
        Configured RunwayConfigurationManager instance

    Example:
        >>> manager = create_runway_config_manager("KJFK")
        >>> manager.add_configuration(
        ...     "west_plan",
        ...     "West Plan",
        ...     arrival_runways=["22L", "22R"],
        ...     departure_runways=["22L", "22R"],
        ...     wind_direction_range=(180, 270)
        ... )
        >>> manager.set_configuration("west_plan", ConfigChangeReason.WIND_SHIFT)
    """
    thresholds = WindThreshold(
        max_tailwind_kt=max_tailwind_kt,
        max_crosswind_kt=max_crosswind_kt
    )

    return RunwayConfigurationManager(
        airport_id=airport_id,
        wind_thresholds=thresholds
    )

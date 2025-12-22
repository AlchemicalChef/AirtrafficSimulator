"""
Maintenance Program Management.

Tracks approved maintenance programs per 14 CFR 121.409.

References:
- 14 CFR 121.409: Continuous airworthiness maintenance program
- 14 CFR 121.367: Maintenance, preventive maintenance, and alteration programs
- OpSpecs D-085: Continuous Airworthiness Maintenance Program
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional, List


@dataclass
class MaintenanceProgram:
    """
    An approved maintenance program per 14 CFR 121.409.

    Part 121 carriers must have an FAA-approved continuous
    airworthiness maintenance program (CAMP).

    Attributes:
        operator: Operator/carrier name
        approved: Whether the program is FAA-approved
        ops_specs_paragraph: OpSpecs paragraph reference (e.g., D-085)
        approval_date: Date of FAA approval
        revision: Current revision number
    """

    operator: str
    approved: bool = False
    ops_specs_paragraph: str = ""
    approval_date: Optional[datetime] = None
    revision: str = "1.0"

    # Program components
    intervals: dict[str, dict] = field(default_factory=dict)
    required_inspections: List[str] = field(default_factory=list)

    def is_approved(self) -> bool:
        """
        Check if maintenance program is FAA-approved.

        Returns:
            True if the program has FAA approval
        """
        return self.approved

    def get_ops_specs_reference(self) -> str:
        """Get the OpSpecs paragraph reference."""
        return self.ops_specs_paragraph

    def set_check_interval(
        self,
        check_type: str,
        flight_hours: Optional[int] = None,
        calendar_days: Optional[int] = None,
        cycles: Optional[int] = None,
    ) -> None:
        """
        Set maintenance check interval.

        Args:
            check_type: Check type (A, B, C, D)
            flight_hours: Interval in flight hours
            calendar_days: Interval in calendar days
            cycles: Interval in flight cycles
        """
        self.intervals[check_type] = {
            "flight_hours": flight_hours,
            "calendar_days": calendar_days,
            "cycles": cycles,
        }

    def get_check_interval(self, check_type: str) -> Optional[dict]:
        """
        Get maintenance check interval.

        Args:
            check_type: Check type (A, B, C, D)

        Returns:
            Interval configuration or None
        """
        return self.intervals.get(check_type)

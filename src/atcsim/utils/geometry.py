"""
Geometric utility functions for ATC calculations.

Provides common geometric transformations and calculations used
across the simulator, particularly for conflict detection and
trajectory prediction.
"""

import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Velocity3D


@dataclass
class CartesianVelocity:
    """Velocity in Cartesian coordinates (nm/sec)."""

    vx: float  # East component (nm/sec)
    vy: float  # North component (nm/sec)
    vz: float  # Vertical component (ft/sec)


def velocity_to_cartesian(velocity: "Velocity3D") -> CartesianVelocity:
    """
    Convert polar velocity (ground_speed, track) to Cartesian (vx, vy, vz).

    Args:
        velocity: Velocity3D with ground_speed (kts), track (degrees), vertical_speed (fpm)

    Returns:
        CartesianVelocity with components in nm/sec and ft/sec

    Note:
        - Track is measured clockwise from true north (0=N, 90=E, 180=S, 270=W)
        - vx is the east component (sin of track)
        - vy is the north component (cos of track)
        - Conversion: knots to nm/sec = divide by 3600
        - Conversion: fpm to ft/sec = divide by 60
    """
    track_rad = math.radians(velocity.track)

    # Ground velocity components (knots -> nm/sec)
    vx_kts = velocity.ground_speed * math.sin(track_rad)  # East
    vy_kts = velocity.ground_speed * math.cos(track_rad)  # North

    return CartesianVelocity(
        vx=vx_kts / 3600,  # nm/sec
        vy=vy_kts / 3600,  # nm/sec
        vz=velocity.vertical_speed / 60,  # ft/sec
    )


def velocity_to_cartesian_kts(velocity: "Velocity3D") -> tuple[float, float, float]:
    """
    Convert polar velocity to Cartesian components in knots/fpm.

    Args:
        velocity: Velocity3D with ground_speed (kts), track (degrees), vertical_speed (fpm)

    Returns:
        Tuple of (vx_kts, vy_kts, vz_fpm) - east/north in knots, vertical in fpm
    """
    track_rad = math.radians(velocity.track)

    vx = velocity.ground_speed * math.sin(track_rad)  # East (kts)
    vy = velocity.ground_speed * math.cos(track_rad)  # North (kts)
    vz = velocity.vertical_speed  # fpm

    return vx, vy, vz

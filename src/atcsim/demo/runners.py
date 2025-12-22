"""
Demo runner helper functions.

Contains helper functions for creating demo aircraft and support utilities.
The main run_* functions remain in main.py due to their complex dependencies.
"""

from __future__ import annotations

from atcsim.entities.aircraft import (
    Aircraft,
    AircraftState,
    AircraftCategory,
    FlightPhase,
    Position3D,
    Velocity3D,
)


def create_demo_aircraft() -> list[Aircraft]:
    """Create demo aircraft for the simulation.

    NOTE: Demo aircraft generation is disabled.
    Use real flight data from OpenSky Network instead:

        from atcsim.data.pipelines import fetch_lga_flights, OpenSkyClient

        # Get live traffic
        client = OpenSkyClient()
        states = client.get_current_state_vectors(bounds=(40.4, 41.2, -74.5, -73.3))

    Returns:
        Empty list (demo flights disabled)
    """
    # Demo flights disabled - use real data instead
    return []

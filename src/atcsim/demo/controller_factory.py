"""
Controller factory functions for demo scenarios.

Creates controller agents for various facilities.
"""

from __future__ import annotations

from atcsim.agents.controller.core import ControllerAgent
from atcsim.agents.human_factors import ExperienceLevel, FatigueLevel


def create_controllers(area: str = "N90") -> list[ControllerAgent]:
    """
    Create controller agents for the simulation.

    Args:
        area: Area to create controllers for. Options:
            - "N90": NY TRACON (JFK/LGA/EWR/TEB/HPN/FRG/CDW)
            - "PHL": Philadelphia TRACON (PHL/PNE/TTN/ILG)
            - "MIDWEST": Great Lakes region (DTW/CLE/PIT/IND/CMH/BUF)
            - "NORTHEAST": Combined N90 + PHL
            - "ALL": All areas

    Returns:
        List of controller agents for the specified area
    """
    controllers = []

    # =========================================================================
    # N90 TRACON CONTROLLERS (NY Metro)
    # =========================================================================
    if area in ("N90", "NORTHEAST", "ALL"):
        # JFK Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="JFK_LC",
            facility="JFK",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # JFK Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="JFK_GC",
            facility="JFK",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=20,
        ))

        # EWR Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="EWR_LC",
            facility="EWR",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # EWR Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="EWR_GC",
            facility="EWR",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # LGA Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="LGA_LC",
            facility="LGA",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # LGA Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="LGA_GC",
            facility="LGA",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # TEB Tower (Combined LC/GC for smaller airport)
        controllers.append(ControllerAgent(
            position_id="TEB_TWR",
            facility="TEB",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=10,
        ))

        # N90 TRACON - Approach (multiple sectors)
        controllers.append(ControllerAgent(
            position_id="N90_APP_E",
            facility="N90",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        controllers.append(ControllerAgent(
            position_id="N90_APP_W",
            facility="N90",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # N90 TRACON - Departure
        controllers.append(ControllerAgent(
            position_id="N90_DEP",
            facility="N90",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.RESTED,
            max_aircraft=20,
        ))

    # =========================================================================
    # PHL TRACON CONTROLLERS
    # =========================================================================
    if area in ("PHL", "NORTHEAST", "ALL"):
        # PHL Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="PHL_LC",
            facility="PHL",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # PHL Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="PHL_GC",
            facility="PHL",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # TTN Tower (Trenton-Mercer)
        controllers.append(ControllerAgent(
            position_id="TTN_TWR",
            facility="TTN",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=8,
        ))

        # PHL TRACON - Approach
        controllers.append(ControllerAgent(
            position_id="PHL_APP",
            facility="PHL_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=16,
        ))

        # PHL TRACON - Departure
        controllers.append(ControllerAgent(
            position_id="PHL_DEP",
            facility="PHL_TRACON",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.RESTED,
            max_aircraft=16,
        ))

    # =========================================================================
    # MIDWEST CONTROLLERS (Great Lakes)
    # =========================================================================
    if area in ("MIDWEST", "ALL"):
        # DTW Tower - Local Control (Delta hub)
        controllers.append(ControllerAgent(
            position_id="DTW_LC",
            facility="DTW",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # DTW Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="DTW_GC",
            facility="DTW",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=20,
        ))

        # D21 TRACON (Detroit) - Approach
        controllers.append(ControllerAgent(
            position_id="D21_APP",
            facility="D21",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=18,
        ))

        # D21 TRACON - Departure
        controllers.append(ControllerAgent(
            position_id="D21_DEP",
            facility="D21",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.RESTED,
            max_aircraft=16,
        ))

        # CLE Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="CLE_LC",
            facility="CLE",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # CLE Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="CLE_GC",
            facility="CLE",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # CLE TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="CLE_APP",
            facility="CLE_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # PIT Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="PIT_LC",
            facility="PIT",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # PIT Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="PIT_GC",
            facility="PIT",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=15,
        ))

        # PIT TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="PIT_APP",
            facility="PIT_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # IND Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="IND_LC",
            facility="IND",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # IND Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="IND_GC",
            facility="IND",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # IND TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="IND_APP",
            facility="IND_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # CMH Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="CMH_LC",
            facility="CMH",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=10,
        ))

        # CMH Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="CMH_GC",
            facility="CMH",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # CMH TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="CMH_APP",
            facility="CMH_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # BUF Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="BUF_LC",
            facility="BUF",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=10,
        ))

        # BUF Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="BUF_GC",
            facility="BUF",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # BUF TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="BUF_APP",
            facility="BUF_TRACON",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=10,
        ))

        # CVG Tower - Local Control
        controllers.append(ControllerAgent(
            position_id="CVG_LC",
            facility="CVG",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=12,
        ))

        # CVG Tower - Ground Control
        controllers.append(ControllerAgent(
            position_id="CVG_GC",
            facility="CVG",
            experience=ExperienceLevel.STANDARD,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

        # CVG TRACON - Combined Approach/Departure
        controllers.append(ControllerAgent(
            position_id="CVG_APP",
            facility="CVG_TRACON",
            experience=ExperienceLevel.SENIOR,
            fatigue=FatigueLevel.NORMAL,
            max_aircraft=14,
        ))

    return controllers

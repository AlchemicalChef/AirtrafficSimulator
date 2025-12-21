"""
TUI (Text User Interface) package for ATC Simulator.

Provides a terminal-based radar scope display with:
- ASCII radar scope showing aircraft positions and tracks
- Real-time event log
- Controller, crew, and ground operations panels
- Status bar and metrics

Supported areas:
- N90: NY TRACON (JFK/LGA/EWR/TEB/HPN/FRG/CDW)
- PHL: Philadelphia TRACON (PHL/PNE/TTN/ILG)
- MIDWEST: Great Lakes (DTW/CLE/PIT/IND/CMH/BUF/DAY/CVG)
- NORTHEAST: Combined N90 + PHL corridor

Usage:
    from atcsim.tui import ATCSimTUI, RadarScope, AreaPreset, RadarScopeConfig

    # Default (N90)
    tui = ATCSimTUI(engine, controllers)
    await tui.run(duration_seconds=14400.0)

    # Specific area
    config = RadarScopeConfig.for_area(AreaPreset.MIDWEST)
    tui = ATCSimTUI(engine, controllers, radar_config=config)
    await tui.run()
"""

from atcsim.tui.config import (
    RadarScopeConfig,
    TUIConfig,
    DEFAULT_RADAR_CONFIG,
    DEFAULT_TUI_CONFIG,
    # Area presets
    AreaPreset,
    AreaBounds,
    AREA_BOUNDS,
    AIRPORTS_BY_AREA,
    # Area-specific configs
    RADAR_CONFIG_N90,
    RADAR_CONFIG_PHL,
    RADAR_CONFIG_MIDWEST,
    RADAR_CONFIG_NORTHEAST,
    # Utilities
    heading_to_arrow,
    altitude_to_display,
    vertical_speed_trend,
    make_progress_bar,
    make_sparkline,
    workload_to_color,
)

from atcsim.tui.radar_scope import (
    RadarScope,
    RadarTarget,
)

from atcsim.tui.event_log import (
    EventLog,
    EventLogEntry,
    SimulationEventAdapter,
)

from atcsim.tui.panels import (
    create_status_bar,
    create_controller_panel,
    create_controller_table,
    create_crew_panel,
    create_ground_ops_panel,
    create_metrics_bar,
    create_metrics_panel,
    create_validation_panel,
    create_side_panels,
    create_tab_bar,
    MetricsSnapshot,
    PAGE_NAMES,
)

from atcsim.tui.app import (
    ATCSimTUI,
    create_tui,
)


__all__ = [
    # Main application
    "ATCSimTUI",
    "create_tui",
    # Configuration
    "RadarScopeConfig",
    "TUIConfig",
    "DEFAULT_RADAR_CONFIG",
    "DEFAULT_TUI_CONFIG",
    # Area presets
    "AreaPreset",
    "AreaBounds",
    "AREA_BOUNDS",
    "AIRPORTS_BY_AREA",
    # Area-specific configs
    "RADAR_CONFIG_N90",
    "RADAR_CONFIG_PHL",
    "RADAR_CONFIG_MIDWEST",
    "RADAR_CONFIG_NORTHEAST",
    # Radar scope
    "RadarScope",
    "RadarTarget",
    # Event log
    "EventLog",
    "EventLogEntry",
    "SimulationEventAdapter",
    # Panels
    "create_status_bar",
    "create_controller_panel",
    "create_controller_table",
    "create_crew_panel",
    "create_ground_ops_panel",
    "create_metrics_bar",
    "create_metrics_panel",
    "create_validation_panel",
    "create_side_panels",
    "create_tab_bar",
    "MetricsSnapshot",
    "PAGE_NAMES",
    # Utilities
    "heading_to_arrow",
    "altitude_to_display",
    "vertical_speed_trend",
    "make_progress_bar",
    "make_sparkline",
    "workload_to_color",
]

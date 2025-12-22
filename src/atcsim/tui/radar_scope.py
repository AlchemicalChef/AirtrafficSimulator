"""
Radar scope renderer for TUI display.

Renders an ASCII radar display showing aircraft positions, headings,
altitudes, and conflict warnings.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Optional

from rich.text import Text
from rich.panel import Panel
from rich.console import Console

from atcsim.tui.config import (
    RadarScopeConfig,
    DEFAULT_RADAR_CONFIG,
    heading_to_arrow,
    altitude_to_display,
    vertical_speed_trend,
    SYMBOL_DEPARTURE_GROUND,
    SYMBOL_DEPARTURE_AIRBORNE,
    SYMBOL_ARRIVAL,
    SYMBOL_FINAL_APPROACH,
    SYMBOL_HOLDING,
    SYMBOL_EMERGENCY,
    SYMBOL_OVERFLIGHT,
    SYMBOL_CRUISE,
    COLOR_DEPARTURE_GROUND,
    COLOR_DEPARTURE_AIRBORNE,
    COLOR_ARRIVAL,
    COLOR_FINAL_APPROACH,
    COLOR_HOLDING,
    COLOR_EMERGENCY,
    COLOR_EMERGENCY_FLASH,
    COLOR_EMERGENCY_DIM,
    COLOR_OVERFLIGHT,
    COLOR_CRUISE,
    COLOR_CONFLICT,
    COLOR_AIRPORT,
)

if TYPE_CHECKING:
    from atcsim.entities.aircraft import Aircraft, FlightPhase


@dataclass
class RadarTarget:
    """A single radar target (aircraft) for rendering."""

    callsign: str
    x: int  # Screen X coordinate
    y: int  # Screen Y coordinate
    symbol: str
    color: str
    heading: float
    altitude: float
    vertical_speed: float
    is_emergency: bool = False
    is_conflict: bool = False
    show_data_block: bool = True


class RadarScope:
    """
    ASCII radar scope renderer.

    Renders aircraft positions on a 2D grid with symbols, data blocks,
    and conflict warnings.
    """

    def __init__(self, config: Optional[RadarScopeConfig] = None, console: Optional[Console] = None):
        """
        Initialize the radar scope.

        Args:
            config: Radar scope configuration (uses defaults if not provided)
            console: Rich console for dynamic sizing (optional)
        """
        self.config = config or DEFAULT_RADAR_CONFIG
        self.console = console
        self._canvas: list[list[str]] = []
        self._colors: list[list[str]] = []
        self._width: int = self.config.width
        self._height: int = self.config.height
        self._clear_canvas()

        # Flash state for emergency aircraft (toggles each render)
        self._flash_state: bool = True
        self._render_count: int = 0

    def _update_dimensions(self) -> None:
        """Update dimensions based on console size if available."""
        if self.console:
            # Get console size
            console_width, console_height = self.console.size

            # Calculate radar area: leave space for side panels (35 chars + border)
            # and panel borders (2 chars each side)
            side_panel_width = 40  # Side panels take about 40 chars
            radar_width = console_width - side_panel_width - 4  # 4 for borders

            # Height: main area is console height minus status (3), events (8), metrics (3)
            # minus panel borders (2)
            radar_height = console_height - 3 - 8 - 3 - 2

            # Apply reasonable limits
            self._width = max(60, min(200, radar_width))
            self._height = max(20, min(50, radar_height))
        else:
            self._width = self.config.width
            self._height = self.config.height

    def _clear_canvas(self) -> None:
        """Clear the canvas to background characters."""
        self._canvas = [
            [self.config.background_char] * self._width
            for _ in range(self._height)
        ]
        self._colors = [
            [''] * self._width
            for _ in range(self._height)
        ]

    def _lat_lon_to_screen(self, lat: float, lon: float) -> tuple[int, int]:
        """
        Convert lat/lon coordinates to screen coordinates.

        Args:
            lat: Latitude in degrees
            lon: Longitude in degrees

        Returns:
            (x, y) screen coordinates
        """
        # Normalize to 0-1 range
        norm_lat = (lat - self.config.lat_min) / (self.config.lat_max - self.config.lat_min)
        norm_lon = (lon - self.config.lon_min) / (self.config.lon_max - self.config.lon_min)

        # Clamp to bounds
        norm_lat = max(0.0, min(1.0, norm_lat))
        norm_lon = max(0.0, min(1.0, norm_lon))

        # Map to screen (invert Y because terminal Y grows downward)
        x = int(norm_lon * (self._width - 1))
        y = int((1.0 - norm_lat) * (self._height - 1))

        return (x, y)

    def _in_bounds(self, x: int, y: int) -> bool:
        """Check if coordinates are within canvas bounds."""
        return 0 <= x < self._width and 0 <= y < self._height

    def _plot(self, x: int, y: int, char: str, color: str = '') -> None:
        """Plot a character at the given position."""
        if self._in_bounds(x, y):
            self._canvas[y][x] = char
            self._colors[y][x] = color

    def _plot_string(self, x: int, y: int, text: str, color: str = '') -> None:
        """Plot a string starting at the given position."""
        for i, char in enumerate(text):
            if self._in_bounds(x + i, y):
                self._canvas[y][x + i] = char
                self._colors[y][x + i] = color

    def _get_aircraft_symbol(self, aircraft: "Aircraft") -> tuple[str, str]:
        """
        Get the symbol and color for an aircraft based on its state.

        Args:
            aircraft: The aircraft entity

        Returns:
            (symbol, color) tuple
        """
        from atcsim.entities.aircraft import FlightPhase

        phase = aircraft.phase
        squawk = aircraft.squawk_code

        # Emergency always takes priority
        if squawk == "7700":
            return (SYMBOL_EMERGENCY, COLOR_EMERGENCY)

        # Map flight phase to symbol and color
        if phase in (FlightPhase.PREFLIGHT, FlightPhase.PUSHBACK, FlightPhase.TAXI_OUT,
                     FlightPhase.HOLDING_SHORT):
            return (SYMBOL_DEPARTURE_GROUND, COLOR_DEPARTURE_GROUND)

        elif phase in (FlightPhase.TAKEOFF_ROLL, FlightPhase.INITIAL_CLIMB, FlightPhase.CLIMB):
            return (SYMBOL_DEPARTURE_AIRBORNE, COLOR_DEPARTURE_AIRBORNE)

        elif phase == FlightPhase.CRUISE:
            return (SYMBOL_CRUISE, COLOR_CRUISE)

        elif phase in (FlightPhase.DESCENT, FlightPhase.APPROACH):
            return (SYMBOL_ARRIVAL, COLOR_ARRIVAL)

        elif phase == FlightPhase.FINAL_APPROACH:
            return (SYMBOL_FINAL_APPROACH, COLOR_FINAL_APPROACH)

        elif phase in (FlightPhase.LANDING_ROLL, FlightPhase.TAXI_IN, FlightPhase.PARKED):
            return (SYMBOL_DEPARTURE_GROUND, COLOR_DEPARTURE_GROUND)

        elif phase == FlightPhase.HOLDING:
            return (SYMBOL_HOLDING, COLOR_HOLDING)

        else:
            return (SYMBOL_OVERFLIGHT, COLOR_OVERFLIGHT)

    def _draw_airport_markers(self) -> None:
        """Draw airport reference markers for the current area."""
        if not self.config.show_airport_marker:
            return

        # Get airports for the current area from config
        airports = self.config.get_airports()

        # Collect all markers with their positions first to detect collisions
        markers_to_draw: list[tuple[int, int, int, int, str, str]] = []  # (x, y, start_x, end_x, marker, code)

        for airport_code, (lat, lon, marker) in airports.items():
            x, y = self._lat_lon_to_screen(lat, lon)

            # Only draw if within current viewport
            if not self._in_bounds(x, y):
                continue

            # Calculate marker bounds (centered on position)
            marker_start = x - len(marker) // 2
            marker_end = marker_start + len(marker)
            markers_to_draw.append((x, y, marker_start, marker_end, marker, airport_code))

        # Sort by x position so western airports are drawn first
        markers_to_draw.sort(key=lambda m: m[0])

        # Track occupied regions: dict of y -> list of (start_x, end_x)
        occupied: dict[int, list[tuple[int, int]]] = {}

        for x, orig_y, start_x, end_x, marker, code in markers_to_draw:
            y = orig_y

            # Check if this marker overlaps with any existing marker on the same row
            # Try up to 3 rows (original, above, below) to find a clear spot
            for y_offset in [0, -1, 1, -2, 2]:
                test_y = orig_y + y_offset
                if not self._in_bounds(x, test_y):
                    continue

                # Check for collision at this y
                has_collision = False
                if test_y in occupied:
                    for occ_start, occ_end in occupied[test_y]:
                        # Check if ranges overlap (with 1 char padding)
                        if not (end_x + 1 < occ_start or start_x - 1 > occ_end):
                            has_collision = True
                            break

                if not has_collision:
                    y = test_y
                    break

            # Record this marker's occupied region
            if y not in occupied:
                occupied[y] = []
            occupied[y].append((start_x, end_x))

            # Draw the marker
            self._plot_string(start_x, y, marker, COLOR_AIRPORT)

    def _draw_data_block(
        self,
        target: RadarTarget,
        offset_x: int = 1,
        offset_y: int = 0,
    ) -> None:
        """
        Draw the data block for an aircraft.

        Data block format:
            AAL123↗     (callsign + direction)
            350↑        (altitude + trend)
        """
        if not target.show_data_block:
            return

        # Line 1: Callsign + direction arrow
        arrow = heading_to_arrow(target.heading)
        line1 = f"{target.callsign}{arrow}"

        # Line 2: Altitude + trend
        alt_str = altitude_to_display(target.altitude)
        trend = vertical_speed_trend(target.vertical_speed)
        line2 = f"{alt_str}{trend}"

        # Determine position (to the right of symbol by default)
        block_x = target.x + offset_x
        block_y = target.y + offset_y

        # Adjust if too close to right edge
        if block_x + len(line1) >= self._width:
            block_x = target.x - len(line1) - 1

        # Draw lines
        color = COLOR_CONFLICT if target.is_conflict else target.color
        if target.is_emergency:
            color = COLOR_EMERGENCY

        self._plot_string(block_x, block_y, line1, color)
        if self._in_bounds(block_x, block_y + 1):
            self._plot_string(block_x, block_y + 1, line2, color)

    def _get_emergency_color(self) -> str:
        """Get the current color for emergency aircraft based on flash state."""
        if self._flash_state:
            return COLOR_EMERGENCY_FLASH
        else:
            return COLOR_EMERGENCY_DIM

    def render(
        self,
        aircraft_list: list["Aircraft"],
        conflict_callsigns: Optional[set[str]] = None,
    ) -> Panel:
        """
        Render the radar scope with all aircraft.

        Args:
            aircraft_list: List of aircraft to display
            conflict_callsigns: Set of callsigns currently in conflict

        Returns:
            Rich Panel containing the rendered scope
        """
        conflict_callsigns = conflict_callsigns or set()

        # Toggle flash state for emergency aircraft animation
        self._render_count += 1
        if self._render_count % 2 == 0:  # Toggle every other render
            self._flash_state = not self._flash_state

        # Update dimensions based on console size
        self._update_dimensions()

        # Clear canvas
        self._clear_canvas()

        # Draw airport markers
        self._draw_airport_markers()

        # Sort aircraft by altitude (draw low first, high on top)
        sorted_aircraft = sorted(
            aircraft_list,
            key=lambda a: a.state.position.altitude_msl
        )

        # Build radar targets
        targets: list[RadarTarget] = []

        for ac in sorted_aircraft:
            x, y = self._lat_lon_to_screen(
                ac.state.position.latitude,
                ac.state.position.longitude,
            )

            # Skip if outside viewport (with some margin)
            if not self._in_bounds(x, y):
                continue

            symbol, color = self._get_aircraft_symbol(ac)
            is_conflict = ac.callsign in conflict_callsigns
            is_emergency = ac.squawk_code == "7700"

            target = RadarTarget(
                callsign=ac.callsign,
                x=x,
                y=y,
                symbol=symbol,
                color=color,
                heading=ac.state.heading,
                altitude=ac.state.position.altitude_msl,
                vertical_speed=ac.state.velocity.vertical_speed,
                is_emergency=is_emergency,
                is_conflict=is_conflict,
                show_data_block=self.config.show_data_blocks,
            )
            targets.append(target)

        # Draw data blocks first, then symbols on top so aircraft are always visible
        for target in targets:
            # Use flashing color for emergency aircraft data blocks
            if target.is_emergency:
                target.color = self._get_emergency_color()
            self._draw_data_block(target)

        # Draw symbols last so they appear on top of any overlapping data blocks
        for target in targets:
            # Use conflict color if in conflict
            color = COLOR_CONFLICT if target.is_conflict else target.color
            if target.is_emergency:
                color = self._get_emergency_color()

            self._plot(target.x, target.y, target.symbol, color)

        # Convert canvas to Rich Text
        return self._canvas_to_panel()

    def _canvas_to_panel(self) -> Panel:
        """Convert the canvas to a Rich Panel with Text."""
        text = Text()

        for y, row in enumerate(self._canvas):
            for x, char in enumerate(row):
                color = self._colors[y][x]
                if color:
                    text.append(char, style=color)
                else:
                    text.append(char)

            # Add newline except for last row
            if y < len(self._canvas) - 1:
                text.append('\n')

        return Panel(
            text,
            title=self.config.title,
            border_style="green",
            padding=(0, 0),
            expand=True,
        )

    def render_simple(
        self,
        aircraft_list: list["Aircraft"],
        conflict_callsigns: Optional[set[str]] = None,
    ) -> Text:
        """
        Render just the Text content without Panel wrapper.

        Useful for embedding in other layouts.
        """
        conflict_callsigns = conflict_callsigns or set()

        # Update dimensions and clear
        self._update_dimensions()
        self._clear_canvas()
        self._draw_airport_markers()

        sorted_aircraft = sorted(
            aircraft_list,
            key=lambda a: a.state.position.altitude_msl
        )

        for ac in sorted_aircraft:
            x, y = self._lat_lon_to_screen(
                ac.state.position.latitude,
                ac.state.position.longitude,
            )

            if not self._in_bounds(x, y):
                continue

            symbol, color = self._get_aircraft_symbol(ac)
            is_conflict = ac.callsign in conflict_callsigns
            is_emergency = ac.squawk_code == "7700"

            # Plot with appropriate color
            plot_color = color
            if is_conflict:
                plot_color = COLOR_CONFLICT
            if is_emergency:
                plot_color = COLOR_EMERGENCY

            self._plot(x, y, symbol, plot_color)

            # Simplified data block (just callsign)
            if self.config.show_data_blocks:
                arrow = heading_to_arrow(ac.state.heading)
                label = f"{ac.callsign[:6]}{arrow}"
                self._plot_string(x + 1, y, label, plot_color)

        # Convert to Text
        text = Text()
        for y, row in enumerate(self._canvas):
            for x, char in enumerate(row):
                color = self._colors[y][x]
                if color:
                    text.append(char, style=color)
                else:
                    text.append(char)
            if y < len(self._canvas) - 1:
                text.append('\n')

        return text

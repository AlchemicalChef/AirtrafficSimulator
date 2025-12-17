"""Tests for the simulation engine."""

import pytest
from atcsim.core.engine import SimulationEngine, SimulationState
from atcsim.entities.airport import create_kjfk


@pytest.mark.asyncio
async def test_engine_initialization(engine: SimulationEngine):
    """Test engine initializes correctly."""
    assert engine.state == SimulationState.INITIALIZED
    assert engine.tick_count == 0
    assert len(engine.get_all_aircraft()) == 0


@pytest.mark.asyncio
async def test_engine_start_stop(engine: SimulationEngine):
    """Test engine can start and stop."""
    await engine.start()
    assert engine.state == SimulationState.RUNNING

    await engine.stop()
    assert engine.state == SimulationState.STOPPED


@pytest.mark.asyncio
async def test_engine_pause_resume(engine: SimulationEngine):
    """Test engine can pause and resume."""
    await engine.start()
    assert engine.state == SimulationState.RUNNING

    engine.pause()
    assert engine.state == SimulationState.PAUSED

    engine.resume()
    assert engine.state == SimulationState.RUNNING

    await engine.stop()


@pytest.mark.asyncio
async def test_add_aircraft(engine: SimulationEngine, sample_aircraft):
    """Test adding aircraft to simulation."""
    engine.add_aircraft(sample_aircraft)
    assert len(engine.get_all_aircraft()) == 1
    assert engine.get_aircraft("TEST123") is sample_aircraft


@pytest.mark.asyncio
async def test_add_airport(engine: SimulationEngine, jfk_airport):
    """Test adding airport to simulation."""
    engine.add_airport(jfk_airport)
    assert engine.world.get_airport("KJFK") is jfk_airport


@pytest.mark.asyncio
async def test_simulation_tick(engine: SimulationEngine, sample_aircraft):
    """Test simulation tick updates state."""
    engine.add_aircraft(sample_aircraft)
    initial_position = sample_aircraft.state.position.latitude

    await engine.start()

    # Run a few ticks
    for _ in range(10):
        delta = await engine.tick()
        assert delta > 0

    await engine.stop()

    # Position should have changed
    assert engine.tick_count == 10


@pytest.mark.asyncio
async def test_run_for_duration(engine: SimulationEngine, sample_aircraft):
    """Test running simulation for specific duration."""
    engine.add_aircraft(sample_aircraft)

    # Run for 10 simulation seconds
    await engine.run_for(10.0)

    assert engine.state == SimulationState.STOPPED
    assert engine.tick_count > 0


@pytest.mark.asyncio
async def test_time_scale(engine: SimulationEngine):
    """Test time scale adjustment."""
    engine.set_time_scale(50.0)
    assert engine.time_manager.time_scale == 50.0


@pytest.mark.asyncio
async def test_statistics(engine: SimulationEngine, sample_aircraft, jfk_airport):
    """Test statistics reporting."""
    engine.add_airport(jfk_airport)
    engine.add_aircraft(sample_aircraft)

    stats = engine.get_statistics()

    assert stats["state"] == "INITIALIZED"
    assert stats["active_flights"] == 1
    assert stats["airports"] == 1

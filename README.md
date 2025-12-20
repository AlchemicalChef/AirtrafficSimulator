# ATC Simulator

A high-fidelity air traffic simulation platform for the United States, featuring AI-driven pilots and controllers powered by Claude or some other local model for the individual actor. 
This is based off of the NASA/FAA FACET Program from the 90s. The development of that program was constrained by the technology of the time, this is me trying to see if it's possible to implement the original ideas with modern infrastructure. 

## Features

### Core Simulation
- **AI-Driven Actors**: Agents autonomously act as pilots, air traffic controllers, and operations staff
- **Real FAA Data**: Airports, procedures, weather, and NOTAMs from official sources (NASR, CIFP)
- **High-Fidelity Physics**: Realistic atmospheric modeling and aircraft performance via OpenAP
- **Configurable Time Scale**: Run real-time or accelerated (up to 100x)

### Air Traffic Control
- **Separation Management**: FAA 7110.65 compliant radar and wake turbulence separation
- **Sequencing & Flow Control**: Arrival/departure sequencing with traffic flow management
- **TCAS Modeling**: Collision avoidance system simulation
- **Safety Alerts**: MSAW, conflict detection, and equipment reliability modeling
- **ATIS Generation**: Automatic terminal information service

### Ground Operations
- **Turnaround Management**: Activity-based scheduling with dependencies
- **Passenger Scaling**: Boarding/deplaning times scaled by aircraft type and load
- **Service Coordination**: Fueling, catering, baggage handling coordinators
- **Gate Management**: Automated gate assignment and conflict resolution

### Maintenance & Compliance
- **Maintenance Scheduling**: A, B, C, D check planning and tracking
- **MEL Compliance**: Minimum Equipment List tracking and dispatch decisions
- **Airworthiness Directives**: AD compliance monitoring
- **Aircraft-Specific Models**: Boeing and Airbus system simulations

### Network Dynamics
- **Delay Propagation**: Cascade effects and network-wide impact modeling
- **Connection Management**: Minimum connection time (MCT) enforcement
- **Passenger Rebooking**: Automated misconnect handling

### Communications
- **Radio Simulation**: Multi-frequency with priority queuing
- **Heterodyne Detection**: Realistic simultaneous transmission interference
- **Standard Phraseology**: FAA-compliant communication formatting

## Quick Start

### Prerequisites

- Python 3.11 or higher
- [uv](https://github.com/astral-sh/uv) (recommended) or pip

### Installation

```bash
# Clone the repository
git clone https://github.com/night/AirtrafficSimulator.git
cd AirtrafficSimulator

# Install with uv (recommended)
uv sync

# Or install with pip
pip install -e .
```

### Running the Demo

```bash
# Using uv
uv run atcsim

# Or using Python directly
python -m atcsim.main
```

This runs a demo simulation with:
- JFK Airport fully modeled
- 3 demo aircraft (departing, arriving, and in cruise)
- Live display of aircraft positions and status
- 20x time acceleration

## Project Structure

```
src/atcsim/
├── core/           # Simulation engine, time management, event bus
├── entities/       # Aircraft, airports, flight plans, clearances
├── physics/        # Atmospheric model, aircraft performance (OpenAP)
├── atc/            # Separation, sequencing, flow control, TCAS, safety alerts
├── navigation/     # Navigation database, waypoints, procedures, FMS
├── agents/         # BDI agents, crew scheduling, aircraft scheduling
├── comms/          # Radio communications, heterodyne detection
├── data/           # NASR/CIFP parsers, weather pipelines, NOTAMs
├── scenario/       # Scenario loading, execution, replay, statistics
├── ground/         # Turnaround, passenger scaling, ground services
├── network/        # Delay propagation, connection management
├── maintenance/    # Aircraft maintenance, MEL, AD compliance
├── llm/            # Claude integration, local LLM support (Ollama)
├── metrics/        # Emergence metrics, network analytics
└── api/            # FastAPI server, WebSocket

data/
├── airports/       # Airport configurations
├── airspace/       # Sector boundaries
├── navigation/     # Fixes, navaids, airways, SIDs/STARs
└── scenarios/      # Scenario definitions
```

## MVP Scope

The initial MVP focuses on the NYC metro corridor:

| Airport | ICAO | Description |
|---------|------|-------------|
| John F. Kennedy International | KJFK | Major international hub |
| LaGuardia | KLGA | Domestic hub |
| Newark Liberty International | KEWR | Major international hub |
| Teterboro | KTEB | GA/Business aviation |

## Technology Stack

- **Simulation Core**: Python 3.11+ with SimPy
- **Aircraft Performance**: OpenAP
- **API Layer**: FastAPI
- **AI Agents**: Claude (Anthropic API) + Ollama (local LLM)
- **Database**: PostgreSQL + PostGIS + TimescaleDB
- **Formal Methods**: TLA+ specifications for safety properties

## Development

### Running Tests

```bash
# Run all tests
uv run pytest

# Run with coverage
uv run pytest --cov=src/atcsim

# Run specific test file
uv run pytest tests/unit/test_engine.py
```

**Test Coverage:** 2,129 tests | 56% code coverage

### Code Quality

```bash
# Format code
uv run black src tests

# Lint code
uv run ruff check src tests

# Type checking
uv run mypy src
```

## Agent Architecture

The simulation uses a BDI (Beliefs-Desires-Intentions) multi-agent architecture with specialized personas:

### ATC Agents
- **Tower Controller** - Runway and ground operations
- **TRACON Controller** - Terminal area sequencing
- **Center Controller** - Enroute traffic management

### Airline Operations
- **Airline Captain** - Flight deck decision making
- **Airline Ops Specialist** - Dispatch, IROPS handling
- **Crew Scheduler** - Part 117 compliance, crew legality
- **Aircraft Scheduler** - Fleet assignment, tail swaps

### Support Roles
- **Aviation Weather Planner** - Briefings, route optimization
- **Flight Attendant** - Cabin operations
- **Ground Operations** - Turnaround coordination
- **Baggage Handler** - Ramp operations

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

Contributions are welcome! Please read the implementation plans in `.claude/plans/` for the current development roadmap.

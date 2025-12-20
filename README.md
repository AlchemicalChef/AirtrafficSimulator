# ATC Simulator

A high-fidelity air traffic simulation platform for the United States, featuring AI-driven pilots and controllers powered by Claude or other LLMs for individual actors.

Based on the NASA/FAA FACET Program from the 90s. The development of that program was constrained by the technology of the time—this is an attempt to implement the original ideas with modern infrastructure.

## Features

### Core Simulation
- **AI-Driven Actors**: Agents autonomously act as pilots, air traffic controllers, and operations staff
- **Real FAA Data**: Airports, procedures, weather, and NOTAMs from official sources (NASR, CIFP)
- **High-Fidelity Physics**: Realistic atmospheric modeling and aircraft performance via OpenAP
- **Configurable Time Scale**: Run real-time or accelerated (up to 100x)
- **237 Aircraft Fleet**: Diverse fleet across 7 NY Metro airports with 30 aircraft types

### Air Traffic Control
- **Separation Management**: FAA 7110.65 compliant radar and wake turbulence separation
- **Sequencing & Flow Control**: Arrival/departure sequencing with traffic flow management
- **Workload-Based Flow Management**: Per FAA 7210.3, controller workload triggers MIT restrictions, AAR reduction, and holding—not go-arounds
- **Go-Around Management**: Safety-based missed approaches only (unstable approach, runway incursion, wind shear, visibility)
- **TCAS Modeling**: Collision avoidance system simulation with RA/TA advisories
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
- All 7 NY Metro airports fully modeled (KJFK, KEWR, KLGA, KTEB, KHPN, KFRG, KCDW)
- 237 aircraft across all flight phases
- Live display of aircraft positions and controller workload
- 20x time acceleration

## Project Structure

```
src/atcsim/
├── core/           # Simulation engine, time management, event bus
├── entities/       # Aircraft, airports, flight plans, clearances
├── physics/        # Atmospheric model, aircraft performance (OpenAP)
├── atc/            # Separation, sequencing, flow control, TCAS, go-around, workload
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

The initial MVP covers the complete NY Metro corridor (N90 TRACON):

| Airport | ICAO | Aircraft | Description |
|---------|------|----------|-------------|
| John F. Kennedy International | KJFK | 50 | Major international hub - widebodies + domestic |
| Newark Liberty International | KEWR | 45 | United hub - international + domestic |
| LaGuardia | KLGA | 35 | Delta hub - domestic narrowbodies (perimeter rule) |
| Teterboro | KTEB | 25 | Busiest GA airport - corporate jets |
| Westchester County | KHPN | 20 | Corporate + regional commercial |
| Republic (Farmingdale) | KFRG | 15 | GA + flight training |
| Essex County (Caldwell) | KCDW | 10 | Small GA |

### Fleet Composition

**30 Aircraft Types** across 5 categories:
- **Domestic**: B738, A320, B739, A321, E175, CRJ9, E190
- **International**: B77W, A359, B789, B788, B744, A388, B763
- **Cargo**: B77L, MD11, B763
- **Corporate**: GLF5, GLF6, GLF7, C750, CL35, CL30, E55P, E545, C56X, PC12
- **GA**: C172, C182, BE36, PA28, PA34, SR22

**26 Airlines**: AAL, UAL, DAL, SWA, JBU, ASA, NKS, FFT, BAW, DLH, AFR, KLM, UAE, SIA, CPA, ANA, JAL, QFA, VIR, IBE, SKW, RPA, ENY, PDT, AWI, FDX, UPS, EJA, LXJ

## FAA Regulatory Compliance

The simulation implements key FAA regulations:

| Regulation | Implementation |
|------------|----------------|
| **FAA 7110.65** | Separation standards, phraseology, missed approach procedures |
| **FAA 7210.3** | Facility operations, TMU workload management, AAR/GDP |
| **AC 120-71A** | Stabilized approach criteria for go-around assessment |
| **Part 117** | Flight/duty time limitations for crew scheduling |

**Key Design Decision**: Go-arounds are triggered ONLY by safety conditions (unstable approach, runway incursion, wind shear, visibility). Controller workload is managed through proactive flow control (MIT, holding, AAR reduction, GDP)—never by forcing aircraft to go around.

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

**Test Coverage:** 2,216 tests | 50% code coverage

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

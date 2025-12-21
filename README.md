# ATC Simulator

A high-fidelity air traffic control simulation platform implementing FAA regulations, realistic physics, and comprehensive ATC procedures for the US National Airspace System.

## Features

### Air Traffic Control (FAA 7110.65 Compliant)

- **Separation Management**: Radar separation (3nm terminal, 5nm enroute), wake turbulence matrices (Super/Heavy/Large/Small), RVSM (FL290-FL410)
- **Sequencing**: Arrival/departure sequencing with TBFM, LUAW tracking with 90-second limit enforcement
- **Traffic Flow Management**: EDCT slots, MIT restrictions, ground stops, AAR/ADR management
- **Emergency Handling**: 7700/7600/7500 squawk processing, fuel emergencies, ARFF coordination
- **Safety Systems**: TCAS modeling, conflict detection, MSAW alerts, runway incursion monitoring (RIMCAS)
- **CRAFT Clearances**: Full IFR clearance validation (Clearance-Route-Altitude-Frequency-Transponder)
- **Runway Crossing**: Explicit crossing clearances per 7110.65 3-7-2, hold short enforcement
- **Pilot Readback**: Critical element validation per AIM 4-4-7

### Ground Operations (AC 120-60B, IATA AHM)

- **Deicing**: Type I-IV fluids, holdover time tables, temperature-based expiration
- **Pushback**: Tug allocation, powerback capability, gate coordination
- **Taxiway Network**: A* pathfinding, hotspot management, congestion avoidance
- **Turnaround**: Activity-based scheduling with dependencies
- **Gate Management**: Automated assignment and conflict resolution

### Surveillance Systems

- **Primary Radar**: Range/azimuth modeling with atmospheric effects
- **Secondary Radar (Mode S)**: Transponder interrogation, altitude reporting
- **ADS-B**: 1090ES and UAT position reports
- **MLAT**: Multilateration from TOA measurements
- **Sensor Fusion**: Multi-sensor track correlation and filtering
- **ASDE-X**: Surface movement radar and RIMCAS

### Voice Communications

- **Frequency Management**: VHF/UHF with sector-based assignments
- **Radio Propagation**: Line-of-sight, atmospheric attenuation
- **Standard Phraseology**: FAA-compliant formatting
- **Readback Validation**: Critical element verification
- **Communication Failures**: Stuck mic, NORDO handling

### Physics & Performance

- **Atmospheric Model**: ISA with temperature/pressure deviations
- **Aircraft Performance**: OpenAP-based climb/descent profiles
- **Weight & Balance**: Fuel burn, payload effects, CG calculations
- **Fuel Management**: Multi-tank systems, tactical monitoring (Bingo/Joker)

### Maintenance (14 CFR Part 121)

- **MEL Tracking**: Category A-D deferrals with repair intervals
- **Scheduled Checks**: A/B/C/D check planning
- **Airworthiness Directives**: AD compliance monitoring
- **Life-Limited Parts**: Cycle/hour tracking

### Compliance Testing

Built-in regulatory compliance test suite validating:
- FAA 7110.65 (ATC Procedures)
- 14 CFR Part 91/121 (Operating Rules)
- AC 120-60B (Ground Deicing)
- AIM (Aeronautical Information Manual)

## Installation

### Prerequisites

- Python 3.11+
- Virtual environment (recommended)

### Setup

```bash
# Clone the repository
git clone https://github.com/yourusername/AirtrafficSimulator.git
cd AirtrafficSimulator

# Create virtual environment
python3 -m venv venv
source venv/bin/activate  # On Windows: venv\Scripts\activate

# Install dependencies
pip install -e .
```

### Running the TUI

```bash
PYTHONPATH=src ./venv/bin/python3 -m atcsim
```

### Running the Violation Demo

```bash
PYTHONPATH=src ./venv/bin/python3 scripts/demo_violations.py
```

This demonstrates rule violation detection for:
- Separation violations (7110.65 5-5-4)
- Wake turbulence violations (7110.65 7-4-4)
- LUAW timeout (7110.65 3-9-4)
- Fuel emergencies (14 CFR 91.167)
- Holdover expiration (AC 120-60B)
- RVSM violations (7110.65 5-5-4c)

## Project Structure

```
src/atcsim/
├── atc/              # ATC systems (34 modules)
│   ├── separation.py       # Radar/wake separation
│   ├── sequencing.py       # Arrival/departure sequencing
│   ├── emergency.py        # Emergency handling
│   ├── craft_clearance.py  # CRAFT format validation
│   ├── runway_crossing.py  # Runway crossing procedures
│   ├── pilot_readback.py   # Readback validation
│   ├── fuel_emergency.py   # Fuel emergency handling
│   └── ...
├── ground/           # Ground operations (16 modules)
│   ├── deicing.py          # Deicing operations
│   ├── pushback.py         # Pushback management
│   ├── taxiway_network.py  # Taxi routing
│   └── ...
├── surveillance/     # Surveillance systems (6 modules)
│   ├── radar.py            # Primary/secondary radar
│   ├── ads_b.py            # ADS-B processing
│   ├── mlat.py             # Multilateration
│   └── fusion.py           # Sensor fusion
├── voice/            # Voice communications (8 modules)
│   ├── frequency.py        # Frequency management
│   ├── phraseology.py      # Standard phraseology
│   └── readback.py         # Readback processing
├── entities/         # Core entities
│   ├── aircraft.py         # Aircraft state
│   ├── clearance.py        # Clearance types
│   └── emergency.py        # Emergency states
├── physics/          # Physics engine
│   ├── atmosphere.py       # Atmospheric model
│   ├── performance.py      # Aircraft performance
│   └── weight_balance.py   # W&B calculations
├── core/             # Simulation core
│   ├── simulation_manager.py
│   ├── fuel.py
│   └── fuel_thresholds.py
├── maintenance/      # Maintenance systems
│   ├── mel.py              # MEL tracking
│   ├── scheduler.py        # Check scheduling
│   └── airworthiness.py    # AD compliance
├── navigation/       # Navigation data
├── agents/           # AI agents
├── tui/              # Terminal UI
└── scenario/         # Scenario management

tests/
├── compliance/       # FAA regulatory compliance tests
│   ├── test_7110_65_separation.py
│   ├── test_7110_65_clearances.py
│   ├── test_7110_65_runway_ops.py
│   ├── test_14cfr_fuel.py
│   ├── test_14cfr_maintenance.py
│   └── test_emergency_procedures.py
├── unit/             # Unit tests
└── integration/      # Integration tests
```

## Key Regulations Implemented

| Reference | Description | Status |
|-----------|-------------|--------|
| **7110.65 5-5-4** | Radar separation standards | Implemented |
| **7110.65 7-4-4** | Wake turbulence separation | Implemented |
| **7110.65 3-9-4** | LUAW 90-second limit | Implemented |
| **7110.65 3-7-2** | Runway crossing clearances | Implemented |
| **7110.65 10-1-1** | Emergency priority handling | Implemented |
| **14 CFR 91.167** | IFR fuel requirements (45 min) | Implemented |
| **14 CFR 91.151** | VFR fuel requirements | Implemented |
| **14 CFR 121.628** | MEL requirements | Implemented |
| **AC 120-60B** | Ground deicing holdover times | Implemented |
| **AIM 4-4-7** | Pilot readback requirements | Implemented |
| **AIM 5-1-9** | CRAFT clearance format | Implemented |

## Testing

```bash
# Run all tests
PYTHONPATH=src ./venv/bin/pytest tests/ -v

# Run compliance tests only
PYTHONPATH=src ./venv/bin/pytest tests/compliance/ -v

# Run with coverage
PYTHONPATH=src ./venv/bin/pytest tests/ --cov=src/atcsim
```

**Test Statistics:**
- 2,563 tests
- 212 source modules
- 74 test files
- FAA compliance test suite with regulatory citations

## TUI Interface

The terminal UI provides real-time monitoring:

- **Traffic Panel**: Aircraft positions, phases, altitudes
- **Separation Panel**: Active conflicts, wake turbulence warnings
- **Sequencing Panel**: Arrival/departure sequences, LUAW status
- **Weather Panel**: METAR, winds, visibility
- **ATIS Panel**: Current information, runway configuration
- **Deicing Panel**: Active operations, holdover status
- **Pushback Panel**: Tug allocation, queue status
- **Compliance Panel**: Regulation adherence status

## Architecture Highlights

### Separation Manager
```python
from atcsim.atc import SeparationManager, AircraftCategory

manager = SeparationManager(is_terminal=True)  # 3nm standard
state = manager.check_separation(aircraft1, aircraft2)
# Returns: lateral_nm, vertical_ft, is_separated, severity
```

### CRAFT Clearance Validation
```python
from atcsim.atc import create_craft_validator

validator = create_craft_validator()
clearance = validator.create_clearance(
    destination="KLAX",
    departure_procedure="RNAV6",
    route="as filed",
    initial_altitude=5000,
    expect_altitude=35000,
    departure_freq=124.3,
    squawk="4521"
)
is_valid, errors = clearance.validate()
```

### Runway Crossing
```python
from atcsim.atc import create_runway_crossing_manager

manager = create_runway_crossing_manager("KJFK")
clearance = manager.issue_crossing_clearance("AAL123", "13L")
# Phraseology: "AAL123, CROSS RUNWAY 13L"
```

### Pilot Readback
```python
from atcsim.atc import create_readback_validator

validator = create_readback_validator()
validator.register_instruction("UAL456", "climb and maintain flight level 350")
result = validator.validate_readback("UAL456", "climbing to flight level 350")
```

## License

MIT License - see [LICENSE](LICENSE) for details.

## Contributing

Contributions welcome. Please open an issue or pull request.

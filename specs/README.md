# Formal Specifications

This directory contains formal specifications for the Air Traffic Control Simulator using TLA+, Alloy, and PRISM.

## Overview

| Language | Purpose | Tool |
|----------|---------|------|
| **TLA+** | Behavioral modeling, temporal properties | TLC Model Checker |
| **Alloy** | Structural constraints, bounded verification | Alloy Analyzer |
| **PRISM** | Probabilistic analysis, quantitative properties | PRISM Model Checker |

## Directory Structure

```
specs/
├── tla/
│   ├── AircraftStateMachine.tla   # Flight phase transitions
│   ├── AirportOperations.tla      # Capacity and runway management
│   ├── CrewScheduling.tla         # Part 117 crew fatigue rules
│   ├── FuelAndAlternates.tla      # Fuel state and diversion logic
│   ├── HandoffProtocol.tla        # Controller handoff protocol
│   ├── HoldingPatterns.tla        # Holding stack and EFC management
│   ├── IcingAndTurbulence.tla     # Weather hazard modeling
│   ├── NOTAMSystem.tla            # NOTAM lifecycle and impacts
│   ├── RadioProtocol.tla          # Radio communication discipline
│   ├── RunwaySafety.tla           # Runway incursion prevention
│   ├── SeparationRules.tla        # FAA 7110.65 separation
│   ├── SequencingAndSpacing.tla   # MIT, speed control, arrival sequencing
│   ├── StabilizedApproach.tla     # Stabilized approach and go-arounds
│   ├── VisualSeparation.tla       # Visual approach procedures
│   └── WeatherImpact.tla          # Weather effects on operations
├── alloy/
│   ├── Airspace.als               # Airspace structure constraints
│   ├── ApproachProcedures.als     # Approach minimums, capabilities, wind limits
│   ├── Clearances.als             # Clearance validity
│   ├── GateManagement.als         # Gate assignment and ground operations
│   ├── WakeTurbulence.als         # Wake turbulence separation
│   ├── FlightPlanStructure.als    # Flight plan structure constraints
│   └── Navigation.als             # Navigation infrastructure constraints
└── prism/
    ├── dtmc/                      # Discrete-Time Markov Chains
    │   └── tcas_performance.pm    # TCAS detection and compliance rates
    ├── ctmc/                      # Continuous-Time Markov Chains
    │   ├── weather_transitions.pm # Weather state evolution
    │   └── equipment_failure.pm   # System failure rates
    ├── mdp/                       # Markov Decision Processes
    ├── properties/                # PCTL/CSL property files
    │   ├── safety.pctl            # Safety properties
    │   └── weather.csl            # Weather-related CSL properties
    ├── constants/                 # Shared probability constants
    └── results/                   # Model checking output
```

## TLA+ Specifications

### AircraftStateMachine.tla

Models aircraft flight phase transitions and clearance dependencies.

**Key Properties:**
- `NoUnauthorizedTakeoff`: Cannot take off without takeoff clearance
- `NoUnauthorizedLanding`: Cannot land without landing clearance
- `IFRClearanceRequired`: IFR clearance required before pushback
- `FlightEventuallyCompletes`: Every flight eventually reaches PARKED (liveness)

**Correspondence:** `src/atcsim/entities/aircraft.py`

### HandoffProtocol.tla

Models controller transfer of responsibility between positions.

**Key Properties:**
- `UniqueOwnership`: Every aircraft has exactly one controller
- `NoOrphanAircraft`: No aircraft without a controller
- `ResponsibilityDuringHandoff`: Original controller retains control until completion
- `HandoffEventuallyCompletes`: All handoffs eventually complete or are rejected

**Correspondence:** `src/atcsim/atc/controller.py`

### RadioProtocol.tla

Models aviation radio communication discipline.

**Key Properties:**
- `SingleSpeaker`: At most one transmitter per frequency
- `NoCollision`: No simultaneous transmissions on same frequency
- `EmergencyPriority`: Emergency messages get priority
- `ReadbackTracking`: Clearances requiring readback are tracked

**Correspondence:** `src/atcsim/comms/radio.py`

### SeparationRules.tla

Models FAA 7110.65 separation standards.

**Key Properties:**
- `SafeSeparation`: No two aircraft violate separation minimums
- `WakeTurbulenceSafe`: Wake turbulence intervals maintained
- `NoViolations`: No separation violations occur
- `ConflictEventuallyResolved`: Detected conflicts eventually resolved

**Correspondence:** `src/atcsim/atc/separation.py`

### WeatherImpact.tla

Models how weather conditions affect airport operations.

**Key Properties:**
- `AircraftOnlyFlyAvailableApproaches`: Aircraft only fly approaches available in current weather
- `CategoryMatchesWeather`: Flight category accurately reflects ceiling/visibility
- `CapacityReducedDuringSevereWeather`: Capacity is reduced during severe weather
- `ThunderstormEventuallyClears`: Weather hazards eventually clear (liveness)

**Correspondence:** `src/atcsim/data/schemas/weather_impact.py`

### NOTAMSystem.tla

Models NOTAM lifecycle and operational impacts.

**Key Properties:**
- `NoAircraftOnClosedRunway`: Aircraft cannot use closed runways
- `RunwayClosureConsistency`: Closed runways have active closure NOTAMs
- `TFRConsistency`: Active TFRs have corresponding NOTAMs
- `NOTAMsEventuallyExpire`: Non-permanent NOTAMs eventually expire (liveness)

**Correspondence:** `src/atcsim/data/pipelines/notams.py`

### AirportOperations.tla

Models airport capacity and runway management.

**Key Properties:**
- `ArrivalsWithinCapacity`: Arrivals don't exceed current capacity
- `DeparturesWithinCapacity`: Departures don't exceed current capacity
- `NoOpsOnUnsafeRunways`: No operations on runways with unsafe conditions
- `NoDepsDuringGroundStop`: No departures during active ground stop
- `NoRunwayConflict`: No two aircraft on same runway simultaneously
- `GroundStopEventuallyLifts`: Ground stops eventually end (liveness)

**Correspondence:** `src/atcsim/data/schemas/weather_impact.py` (AirportCapacity)

### FuelAndAlternates.tla

Models fuel state tracking and alternate airport requirements.

**Key Properties:**
- `NeverRunOutOfFuel`: Aircraft never reach zero fuel in flight
- `MinFuelBeforeEmergency`: Minimum fuel declared before emergency
- `DivertBeforeBingo`: Diversion initiated before bingo fuel
- `AircraftEventuallyLands`: All aircraft eventually land safely (liveness)

**Correspondence:** `src/atcsim/entities/aircraft.py` (fuel state)

### HoldingPatterns.tla

Models holding stack management and EFC (Expect Further Clearance) times.

**Key Properties:**
- `VerticalSeparationInHold`: 1000 ft separation between aircraft in stack
- `EFCProvided`: All holding aircraft have EFC times
- `MinFuelPrioritized`: Low fuel aircraft prioritized for release
- `HoldEventuallyEnds`: Aircraft eventually released from hold (liveness)

**Correspondence:** `src/atcsim/atc/sequencing.py` (arrival sequencing)

### RunwaySafety.tla

Models runway incursion prevention and runway operations safety.

**Key Properties:**
- `NoRunwayIncursion`: No unauthorized runway entry
- `SingleOccupancy`: At most one aircraft on runway at a time
- `LandingRunwayClear`: Runway clear for landing aircraft
- `CrossingAuthorized`: All runway crossings have clearance
- `ClearanceEventuallyIssued`: Aircraft eventually receive clearance (liveness)

**Correspondence:** `src/atcsim/atc/controller.py` (runway clearances)

### StabilizedApproach.tla

Models stabilized approach criteria and go-around triggers.

**Key Properties:**
- `GoAroundWhenUnstable`: Aircraft go around if not stabilized at gate
- `CrosswindLimitsRespected`: No landing beyond crosswind limits
- `RunwayRequiredAtDA`: Visual contact required at decision altitude (IMC)
- `ProperlyConfiguredForLanding`: Gear/flaps set for all landings
- `ApproachEventuallyResolves`: Every approach ends in landing or go-around (liveness)

**Correspondence:** `src/atcsim/agents/pilot.py` (approach decisions)

### SequencingAndSpacing.tla

Models arrival/departure sequencing and spacing control.

**Key Properties:**
- `MITMaintained`: Miles-in-trail restrictions respected
- `SpeedWithinLimits`: Speed assignments within aircraft limits
- `EDCTRespected`: Departures not released before EDCT
- `UniqueSequenceNumbers`: No duplicate sequence numbers per airport
- `AircraftEventuallySequenced`: All arrivals get sequence numbers (liveness)

**Features:**
- Miles-In-Trail (MIT) and Minutes-In-Trail (MINIT) restrictions
- Speed control for spacing
- Metering and flow control
- EDCT (Expected Departure Clearance Time) management

**Correspondence:** `src/atcsim/atc/sequencing.py` (arrival sequencing)

### CrewScheduling.tla

Models FAR Part 117 crew fatigue and duty time requirements.

**Key Properties:**
- `FDPNotExceeded`: Flight duty period within limits
- `FlightTimeNotExceeded`: Cumulative flight time within limits (7/28/365 day)
- `RestRequirementsMet`: Required rest periods observed
- `FatigueCallRespected`: Fatigue declarations honored
- `CrewEventuallyRests`: All crew eventually get required rest (liveness)

**Features:**
- FDP limits based on start time and segments (Table B)
- Augmented crew operations (Class 1/2/3 rest facilities)
- Cumulative flight time tracking (70hr/7day, 200hr/28day, 1200hr/365day)
- Fatigue Risk Management System support

**Correspondence:** `src/atcsim/agents/crew_scheduling.py` (if implemented)

### IcingAndTurbulence.tla

Models aviation weather hazards and aircraft response.

**Key Properties:**
- `NoSevereIcingWithoutProtection`: Aircraft avoid severe icing if unequipped
- `IceAccumulationSafe`: Ice accumulation within safe limits
- `SIGMETForSevereConditions`: SIGMETs issued for severe weather
- `HazardsEventuallyClear`: Weather hazards eventually dissipate (liveness)

**Features:**
- Icing intensities (trace, light, moderate, severe)
- Turbulence types (CAT, mountain wave, convective, LLWS)
- Freezing level tracking
- Anti-ice/deice system modeling
- PIREP submission
- AIRMET/SIGMET issuance

**Correspondence:** `src/atcsim/data/schemas/weather.py` (PIREPs, AIRMETs)

### VisualSeparation.tla

Models visual approach and visual separation procedures per FAA JO 7110.65.

**Key Properties:**
- `TrafficInSightRequired`: Visual separation requires traffic in sight
- `VisualApproachRequiresVMC`: Visual approach only in VMC
- `FollowingRequiresInsight`: Following clearance requires traffic in sight
- `WakeTurbulenceConsideredVisual`: Wake turbulence applies even for visual
- `VisualApproachEventuallyCleared`: Eligible aircraft get clearance (liveness)

**Features:**
- Traffic callouts and pilot reports
- Visual separation establishment
- Visual approach following traffic
- Responsibility transfer to pilot
- Wake turbulence considerations

**Correspondence:** `src/atcsim/atc/separation.py` (visual separation)

### FlightPlanConstraints.tla

Models flight plan route structure and constraint validation.

**Key Properties:**
- `IFRClearanceRequired`: IFR flights have clearance before departure
- `ValidLegSequence`: Route legs are monotonically increasing
- `ApproachRequiredForArrival`: Approach clearance required before landing
- `ConstraintsSatisfied`: Aircraft meets altitude/speed constraints at waypoints
- `RouteEventuallyCompletes`: Aircraft eventually reaches destination (liveness)

**Features:**
- Altitude constraint types (AT, AT_OR_ABOVE, AT_OR_BELOW, BETWEEN)
- Speed constraint validation
- Procedure dependencies (SID -> enroute -> STAR -> approach)
- Constraint compatibility checking

**Correspondence:** `src/atcsim/entities/flight_plan.py`

### EventBusProtocol.tla

Models event bus priority queue semantics and delivery guarantees.

**Key Properties:**
- `EventsOrderedCorrectly`: Events processed in time/priority/sequence order
- `NoMissedDelivery`: Events delivered to all matching subscribers
- `NoDuplicateProcessing`: Each event processed exactly once
- `UniqueSequenceNumbers`: Sequence numbers are unique for determinism
- `EventsEventuallyProcessed`: All scheduled events eventually processed (liveness)

**Features:**
- Priority queue ordering (time, priority, sequence)
- Publish-subscribe subscription matching
- Event scheduling (immediate and delayed)
- Event cancellation
- Subscriber notification tracking

**Correspondence:** `src/atcsim/core/event_bus.py`

### FMSNavigation.tla

Models Flight Management System state machine.

**Key Properties:**
- `ValidLNAVMode`: LNAV mode is always valid (HEADING, TRACK, NAV, APPROACH, HOLD)
- `ValidVNAVMode`: VNAV mode is always valid (ALT_HOLD, VS, VNAV_PATH, VNAV_SPD, GS)
- `NAVRequiresRoute`: Cannot be in NAV mode without loaded route
- `GSRequiresLOC`: Glideslope capture requires localizer capture
- `WaypointSequenceMonotonic`: Waypoint index never decreases
- `RouteEventuallyCompletes`: Route eventually completed (liveness)

**Features:**
- LNAV modes (HEADING, TRACK, NAV, APPROACH, HOLD)
- VNAV modes (ALT_HOLD, VS, VNAV_PATH, VNAV_SPD, GS)
- Speed modes (MANUAL, SPEED, ECON, VNAV_SPD)
- Waypoint sequencing and route following
- Approach arming and capture logic
- Glideslope arming and capture

**Correspondence:** `src/atcsim/navigation/fms.py`

## Alloy Specifications

### Airspace.als

Models structural constraints for airspace configuration.

**Key Assertions:**
- `NoOrphanAircraft`: Every aircraft has a controller
- `ControllerSectorConsistency`: Aircraft in controller's sector
- `ClearanceAuthorityValid`: Clearances from controlling position
- `AltitudeWithinBounds`: Aircraft altitude within sector bounds

**Correspondence:** `src/atcsim/entities/airspace.py`

### WakeTurbulence.als

Models FAA RECAT wake turbulence categories and separation requirements.

**Key Assertions:**
- `WakeTransitive`: Wake category ordering is transitive
- `WakeAntiSymmetric`: No mutual wake effects
- `SeparationComplete`: All category pairs have defined separation
- `HeavierRequiresSeparation`: Heavier-to-lighter requires separation

**Correspondence:** `src/atcsim/atc/separation.py`

### Clearances.als

Models clearance validity and dependency constraints.

**Key Assertions:**
- `ClearanceAuthority`: Only controller can issue clearances
- `TakeoffImpliesIFR`: Takeoff requires IFR clearance
- `NoRunwayConflict`: No conflicting runway clearances
- `UniqueAltitude`: At most one altitude clearance at a time

**Correspondence:** `src/atcsim/entities/clearance.py`

### ApproachProcedures.als

Models approach procedures, minimums, pilot/aircraft capabilities, and wind limits.

**Key Assertions:**
- `AircraftCapabilityRespected`: Aircraft only fly approaches they are equipped for
- `PilotAuthorizationValid`: Pilots have required certifications (CAT II/III)
- `WeatherMeetsApproachMinimums`: Weather meets minimums for approach being flown
- `NoThunderstormOperations`: No approaches during active thunderstorms
- `CatIIIIIEquipmentValid`: CAT II/III approaches only at properly equipped runways
- `WindLimitsValid`: Crosswind and tailwind limits respected for all approaches

**Features:**
- CAT III subcategories (IIIA, IIIB, IIIC) per ICAO standards
- Crosswind limits by approach type (15 kt for CAT III, 20-25 kt for others)
- Tailwind limits (10-15 kt maximum)
- Gust factor constraints for precision approaches

**Correspondence:** `src/atcsim/data/schemas/weather_impact.py` (ApproachMinimums)

### GateManagement.als

Models gate assignment and ground operations constraints.

**Key Assertions:**
- `NoGateConflicts`: No double-booking of gates
- `SizeCompatibilityValid`: Aircraft fit at assigned gates
- `InternationalFacilitiesValid`: International flights have required facilities
- `EquipmentAvailability`: Essential ground equipment available

**Features:**
- Aircraft size categories (Small, Medium, Large, Heavy, Super)
- Gate compatibility constraints
- International/CBP requirements
- Ground support equipment modeling
- Turnaround time requirements
- Remote stand operations

**Correspondence:** `src/atcsim/entities/airport.py` (Gate, Terminal)

### FlightPlanStructure.als

Models flight plan structural constraints and route validity.

**Key Assertions:**
- `RouteSequenceContiguous`: Route legs have contiguous sequence numbers
- `SIDPrecedesSTAR`: SID legs come before STAR legs
- `FAFFollowsIAF`: Final Approach Fix follows Initial Approach Fix
- `AdjacentAltitudesCompatible`: Adjacent altitude constraints are satisfiable
- `DifferentEndpoints`: Departure and destination are different

**Features:**
- ARINC 424 leg types (IF, TF, CF, DF, etc.)
- Altitude constraint compatibility checking
- Procedure ordering (SID -> enroute -> STAR -> approach)
- Approach fix sequence (IAF -> FAF -> MAP)
- Flight rules (IFR, VFR, SVFR)

**Correspondence:** `src/atcsim/entities/flight_plan.py`

### Navigation.als

Models navigation infrastructure and airway connectivity.

**Key Assertions:**
- `SegmentsHaveDifferentEndpoints`: Airway segments connect different fixes
- `FixesAreConnected`: Airway fixes are referenced in segments
- `SIDsConnectToAirways`: SID departure ends connect to airway system
- `STAREntryPointsAccessible`: STAR entry points are on airways
- `ValidNavaidFrequencies`: Navaids have valid frequencies for their type

**Features:**
- Airway types (Jet, Victor, Q-routes, T-routes)
- Navaid types (VOR, NDB, DME, TACAN, VORDME, VORTAC)
- Navaid frequency ranges (VHF for VOR, LF/MF for NDB)
- Minimum enroute altitude constraints
- Fix-airway relationships
- Procedure connectivity to airways

**Correspondence:** `src/atcsim/navigation/database.py`, `src/atcsim/navigation/waypoint.py`

## PRISM Specifications (Probabilistic)

PRISM adds **quantitative probabilistic analysis** to complement TLA+ (behavioral) and Alloy (structural) specifications.

### Why PRISM?

| Tool | Question Answered |
|------|-------------------|
| TLA+ | "Does handoff always complete?" (yes/no) |
| Alloy | "Is the structure valid?" (yes/no) |
| **PRISM** | "What is P(collision)?" (0.00000001) |

PRISM enables:
- Failure probability quantification
- Expected delay/fuel/workload calculations
- Weather transition modeling (Markov chains)
- Risk analysis with industry-standard metrics (e.g., FAA 10^-9 safety target)

### Model Types

| Type | Logic | Use Case |
|------|-------|----------|
| DTMC | PCTL | Discrete probabilistic transitions (TCAS, pilot response) |
| CTMC | CSL | Time-dependent rates (weather, equipment failures) |
| MDP | PCTL | Non-determinism + probability (decision making) |

### tcas_performance.pm (DTMC)

Models TCAS detection rates, false alarms, and pilot compliance.

**Key Properties:**
- `P<=1e-9 [ F "nmac" ]`: FAA safety target (near mid-air collision < 10^-9)
- `P>=0.95 [ F "resolved" ]`: High resolution success rate
- `R{"response_time"}=? [ F "terminal" ]`: Expected pilot response time

**Key Probabilities (from FAA/Eurocontrol data):**
- Detection probability: 0.97
- RA compliance rate: 0.95
- Resolution success given compliance: 0.999

**Correspondence:** `specs/tla/SafetyAlerts.tla`, `src/atcsim/atc/safety_alerts.py`

### weather_transitions.pm (CTMC)

Models weather state evolution with realistic transition rates.

**Key Properties:**
- `S=? ["lifr"]`: Steady-state LIFR probability
- `P=? [ F<=2 "vfr" ]`: Probability of VFR within 2 hours
- `R{"duration"}=? [ F "vfr" ]`: Expected time to VFR conditions
- `R{"ops_impact"}=? [ C<=8 ]`: Operational impact over 8-hour shift

**States:** VFR, MVFR, IFR, LIFR, plus thunderstorm/fog/icing/precipitation flags

**Transition Rates (per hour):**
- VFR → MVFR: 0.10
- Thunderstorm onset: 0.05
- Thunderstorm clearing: 0.30

**Correspondence:** `specs/tla/WeatherImpact.tla`, `src/atcsim/data/schemas/weather_impact.py`

### equipment_failure.pm (CTMC)

Models ATC and aircraft system reliability and failure cascades.

**Key Properties:**
- `P<=0.001 [ F<=8 "comm_loss" ]`: Communication reliability requirement
- `S=? ["all_operational"]`: Steady-state system availability
- `R{"availability"}=? [ C<=24 ]`: 24-hour availability metric

**Systems Modeled:**
- Primary/Secondary Surveillance Radar (PSR/SSR)
- VHF Communications (redundant)
- VOR/ILS Navigation Aids
- Flight Data Processing (FDP/RDP)
- Aircraft transponder, VHF, FMS

**Failure Rates (from FAA TSO requirements):**
- Primary radar: 10^-5 per hour
- ILS: 5×10^-7 per hour (very high reliability)
- VHF comm: 10^-5 per hour (with redundancy)

**Correspondence:** `specs/tla/RadioProtocol.tla`, `src/atcsim/comms/manager.py`

### Property Files

**safety.pctl** - PCTL properties for DTMCs/MDPs:
```
P<=1e-9 [ F "nmac" ]              // FAA safety target
P>=0.99 [ F "resolved" ]          // Resolution rate
R{"delay"}=? [ F "arrived" ]      // Expected delay
```

**weather.csl** - CSL properties for CTMCs:
```
S=? [ "lifr" ]                    // Steady-state probability
P=? [ F<=1 "vfr" ]                // Time-bounded reachability
R{"degraded_time"}=? [ C<=8 ]     // Cumulative reward
```

### Data Sources

Probability values are derived from authoritative sources:
- **TCAS**: FAA AC 20-131A, Eurocontrol ACAS Performance Reports
- **Weather**: FAA Aviation Weather Services (AC 00-45H)
- **Equipment**: FAA TSO reliability requirements, Order 6000.15
- **Human Factors**: NASA ASRS data, FAA Human Factors studies

## Running the Specifications

### Quick Start (Command Line)

Pre-configured `.cfg` files are provided for all TLA+ specifications. Use the run scripts:

```bash
# Download TLA+ tools (one-time setup)
curl -L -o specs/tla2tools.jar https://github.com/tlaplus/tlaplus/releases/latest/download/tla2tools.jar

# Run all TLA+ specifications
./specs/run_tlc.sh

# Run a specific specification
./specs/run_tlc.sh HandoffProtocol

# Run with more workers and higher state limit
./specs/run_tlc.sh -w 8 -s 5000000 SeparationRules
```

For Alloy specifications:

```bash
# Download Alloy (one-time setup)
curl -L -o specs/alloy.jar https://github.com/AlloyTools/org.alloytools.alloy/releases/download/v6.1.0/org.alloytools.alloy.dist.jar

# Run all Alloy specifications
./specs/run_alloy.sh

# Open Alloy GUI with a specific file
./specs/run_alloy.sh -g WakeTurbulence
```

For PRISM probabilistic models:

```bash
# Install PRISM (one-time setup) - see https://www.prismmodelchecker.org/
# Or use Homebrew on macOS: brew install prism

# Run all PRISM models
./specs/run_prism.sh

# Run a specific model
./specs/run_prism.sh tcas_performance

# Run with custom property file
./specs/run_prism.sh weather_transitions -p prism/properties/weather.csl

# List available models
./specs/run_prism.sh -l
```

### TLA+ (TLC Model Checker)

**Option 1: Using the run script (Recommended)**

```bash
./specs/run_tlc.sh HandoffProtocol
```

**Option 2: Using TLA+ Toolbox GUI**

1. Install TLA+ Toolbox from https://lamport.azurewebsites.net/tla/toolbox.html
2. Open the `.tla` file in TLA+ Toolbox
3. Create a new model (File > Open Model > Add Model)
4. Import the `.cfg` file or configure manually

**Option 3: Command line with java**

```bash
java -jar tla2tools.jar -config tla/HandoffProtocol.cfg tla/HandoffProtocol.tla
```

### Configuration Files

Each TLA+ specification has a corresponding `.cfg` file with constants and properties:

| Specification | Config File | Key Checks |
|---------------|-------------|------------|
| HandoffProtocol | HandoffProtocol.cfg | Safety, HandoffEventuallyCompletes |
| SeparationRules | SeparationRules.cfg | NoSeparationViolation, ConflictEventuallyResolved |
| AircraftStateMachine | AircraftStateMachine.cfg | NoUnauthorizedTakeoff, FlightEventuallyCompletes |
| RadioProtocol | RadioProtocol.cfg | SingleSpeaker, NoCollision |
| WeatherImpact | WeatherImpact.cfg | CategoryMatchesWeather, ThunderstormEventuallyClears |
| NOTAMSystem | NOTAMSystem.cfg | NoAircraftOnClosedRunway, TFRConsistency |
| AirportOperations | AirportOperations.cfg | NoRunwayConflict, GroundStopEventuallyLifts |
| RunwaySafety | RunwaySafety.cfg | NoRunwayIncursion, SingleOccupancy |
| FuelAndAlternates | FuelAndAlternates.cfg | NeverRunOutOfFuel, DivertBeforeBingo |
| HoldingPatterns | HoldingPatterns.cfg | VerticalSeparationInHold, EFCProvided |
| StabilizedApproach | StabilizedApproach.cfg | GoAroundWhenUnstable, CrosswindLimitsRespected |
| SequencingAndSpacing | SequencingAndSpacing.cfg | MITMaintained, EDCTRespected |
| CrewScheduling | CrewScheduling.cfg | FDPNotExceeded, RestRequirementsMet |
| IcingAndTurbulence | IcingAndTurbulence.cfg | NoSevereIcingWithoutProtection, SIGMETForSevereConditions |
| VisualSeparation | VisualSeparation.cfg | TrafficInSightRequired, WakeTurbulenceConsideredVisual |

### Alloy (Alloy Analyzer)

**Option 1: Using the run script**

```bash
./specs/run_alloy.sh WakeTurbulence
```

**Option 2: Using Alloy Analyzer GUI**

1. Download Alloy Analyzer from https://alloytools.org/
2. Open the `.als` file
3. Execute `check` commands to verify assertions
4. Execute `run` commands to generate example instances

### PRISM (Probabilistic Model Checker)

**Option 1: Using the run script (Recommended)**

```bash
# Run all models with their default properties
./specs/run_prism.sh

# Run a specific model
./specs/run_prism.sh tcas_performance

# Run with custom property file
./specs/run_prism.sh equipment_failure -p prism/properties/weather.csl

# Run with parameter sweep
./specs/run_prism.sh weather_transitions -const T=0:0.5:8

# List available models
./specs/run_prism.sh -l
```

**Option 2: Using PRISM GUI**

1. Download PRISM from https://www.prismmodelchecker.org/
2. Open the `.pm` model file
3. Load properties from `.pctl` or `.csl` file
4. Run model checking or simulation

**Option 3: Command line with PRISM directly**

```bash
# Basic model checking
prism specs/prism/dtmc/tcas_performance.pm specs/prism/properties/safety.pctl

# With parameter experiments
prism specs/prism/ctmc/weather_transitions.pm -const T=0:0.5:12

# Export steady-state distribution
prism specs/prism/ctmc/equipment_failure.pm -steadystate
```

**Property File Types:**
- `.pctl` - PCTL properties for DTMC/MDP models
- `.csl` - CSL properties for CTMC models (includes steady-state)

## Python ↔ Specification Correspondence

Each specification includes comments mapping to Python implementation:

```python
class Handoff:
    """
    TLA+ Correspondence: specs/tla/HandoffProtocol.tla

    States map to:
    - INITIATED: handoffs[a].state = "INITIATED"
    - ACCEPTED: handoffs[a].state = "ACCEPTED"
    - COMPLETE: ownership transferred

    Invariant: UniqueOwnership
    """
```

## Property Categories

### Safety Properties (Invariants)
Must always be true. Violations indicate bugs.
- Separation minimums never violated
- Single speaker per frequency
- Unique aircraft ownership

### Liveness Properties
Must eventually become true. Verified with fairness assumptions.
- Flights eventually complete
- Handoffs eventually resolve
- Messages eventually delivered

### Deadlock Freedom
System can always make progress.
- Handoff protocol never stuck
- Radio protocol never blocked forever

## Test Generation

Counterexamples from TLC can be used to generate test cases:

1. Run TLC with a deliberately weak invariant
2. Extract counterexample trace
3. Convert to Python test case

Example workflow:
```bash
# Run TLC and capture counterexample
tlc HandoffProtocol.tla -config HandoffProtocol.cfg > trace.txt

# Parse trace and generate test
python scripts/generate_test_from_trace.py trace.txt
```

## References

- [FAA Order JO 7110.65](https://www.faa.gov/air_traffic/publications/atpubs/atc_html/) - Air Traffic Control
- [TLA+ Documentation](https://lamport.azurewebsites.net/tla/tla.html)
- [Alloy Documentation](https://alloytools.org/documentation.html)
- [PRISM Model Checker](https://www.prismmodelchecker.org/) - Probabilistic Model Checking
- [FAA Wake Turbulence RECAT](https://www.faa.gov/air_traffic/separation_standards/wake_turbulence/)
- [FAA AC 20-131A](https://www.faa.gov/regulations_policies/advisory_circulars/) - TCAS Requirements
- [FAA AC 00-45H](https://www.faa.gov/regulations_policies/advisory_circulars/) - Aviation Weather Services

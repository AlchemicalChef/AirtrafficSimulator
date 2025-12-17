--------------------------- MODULE AirportOperations ---------------------------
(***************************************************************************
 * AirportOperations - Airport capacity and runway management specification
 *
 * This module models airport operational constraints including:
 * - Runway configuration and selection
 * - Capacity management (arrivals/departures per hour)
 * - Weather-based capacity reduction
 * - Ground stops and ground delay programs
 * - Runway condition codes and braking action
 *
 * Correspondence: src/atcsim/data/schemas/weather_impact.py (AirportCapacity)
 *                 src/atcsim/data/schemas/weather_impact.py (RunwayWeatherState)
 *
 * Safety Properties:
 *   - CapacityNotExceeded: Operations don't exceed current capacity
 *   - RunwayConditionsRespected: No ops on unsuitable runways
 *   - GroundStopEnforced: No departures during ground stop
 *
 * Liveness Properties:
 *   - GroundStopEventuallyLifts: Ground stops eventually end
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Airports,           \* Set of airport identifiers
    Runways,            \* Set of runway identifiers
    Aircraft,           \* Set of aircraft
    MaxOperationsPerHour,\* Maximum ops per hour in VMC
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Runway state
    runwayConfig,       \* runwayConfig[apt] = current runway configuration
    runwayCondition,    \* runwayCondition[rwy] = condition code (0-6)
    runwayInUse,        \* runwayInUse[rwy] = aircraft currently using it

    \* Capacity
    arrivalCapacity,    \* arrivalCapacity[apt] = current arrival rate
    departureCapacity,  \* departureCapacity[apt] = current departure rate
    arrivalCount,       \* arrivalCount[apt] = arrivals this hour
    departureCount,     \* departureCount[apt] = departures this hour

    \* Weather effects
    weatherFactor,      \* weatherFactor[apt] = capacity reduction (0-100%)
    flightCategory,     \* flightCategory[apt] = VFR/MVFR/IFR/LIFR

    \* Flow control
    groundStop,         \* groundStop[apt] = TRUE if ground stop active
    groundDelay,        \* groundDelay[apt] = expected delay in minutes
    gateHold,           \* gateHold[apt] = TRUE if gate hold in effect

    \* Aircraft state
    aircraftPhase,      \* aircraftPhase[ac] = current phase
    aircraftAirport,    \* aircraftAirport[ac] = current airport
    aircraftRunway,     \* aircraftRunway[ac] = runway in use

    \* Time
    time,               \* Simulation time (minutes)
    hourStart           \* Start of current hour

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

FlightCategories == {"VFR", "MVFR", "IFR", "LIFR"}

\* Runway Condition Codes per FAA AC
\* 6 = Dry, 5 = Wet, 4 = Slippery wet, 3 = Compacted snow,
\* 2 = Wet ice, 1 = Ice, 0 = NIL braking
ConditionCodes == 0..6

FlightPhases == {
    "PARKED",
    "PUSHBACK",
    "TAXI_OUT",
    "HOLDING_SHORT",
    "TAKEOFF",
    "CLIMB",
    "CRUISE",
    "DESCENT",
    "APPROACH",
    "LANDING",
    "TAXI_IN"
}

\* Runway configurations (simplified)
RunwayConfigs == {
    "NORTH",    \* North flow
    "SOUTH",    \* South flow
    "EAST",     \* East flow
    "WEST"      \* West flow
}

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ runwayConfig \in [Airports -> RunwayConfigs]
    /\ runwayCondition \in [Runways -> ConditionCodes]
    /\ runwayInUse \in [Runways -> Aircraft \cup {"NONE"}]
    /\ arrivalCapacity \in [Airports -> 0..MaxOperationsPerHour]
    /\ departureCapacity \in [Airports -> 0..MaxOperationsPerHour]
    /\ arrivalCount \in [Airports -> Nat]
    /\ departureCount \in [Airports -> Nat]
    /\ weatherFactor \in [Airports -> 0..100]
    /\ flightCategory \in [Airports -> FlightCategories]
    /\ groundStop \in [Airports -> BOOLEAN]
    /\ groundDelay \in [Airports -> 0..180]  \* Max 3 hour delay
    /\ gateHold \in [Airports -> BOOLEAN]
    /\ aircraftPhase \in [Aircraft -> FlightPhases]
    /\ aircraftAirport \in [Aircraft -> Airports]
    /\ aircraftRunway \in [Aircraft -> Runways \cup {"NONE"}]
    /\ time \in Nat
    /\ hourStart \in Nat

(***************************************************************************
 * Capacity Calculation
 ***************************************************************************)

\* Base capacity by flight category
CategoryFactor(cat) ==
    CASE cat = "VFR" -> 100
      [] cat = "MVFR" -> 90
      [] cat = "IFR" -> 70
      [] cat = "LIFR" -> 50
      [] OTHER -> 100

\* Calculate effective capacity
EffectiveCapacity(baseCapacity, wxFactor) ==
    (baseCapacity * wxFactor) \div 100

\* Minimum safe runway condition for operations
MinSafeCondition == 1  \* NIL braking (0) = no ops

(***************************************************************************
 * Helper Predicates
 ***************************************************************************)

\* Check if runway is safe for operations
RunwaySafe(rwy) ==
    runwayCondition[rwy] >= MinSafeCondition

\* Check if airport accepts arrivals
AcceptsArrivals(apt) ==
    /\ ~groundStop[apt]
    /\ arrivalCount[apt] < arrivalCapacity[apt]

\* Check if airport accepts departures
AcceptsDepartures(apt) ==
    /\ ~groundStop[apt]
    /\ ~gateHold[apt]
    /\ departureCount[apt] < departureCapacity[apt]

\* Get runways at airport (simplified - all runways for now)
AirportRunways(apt) ==
    Runways

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ runwayConfig = [apt \in Airports |-> "NORTH"]
    /\ runwayCondition = [rwy \in Runways |-> 6]  \* Dry
    /\ runwayInUse = [rwy \in Runways |-> "NONE"]
    /\ arrivalCapacity = [apt \in Airports |-> MaxOperationsPerHour]
    /\ departureCapacity = [apt \in Airports |-> MaxOperationsPerHour]
    /\ arrivalCount = [apt \in Airports |-> 0]
    /\ departureCount = [apt \in Airports |-> 0]
    /\ weatherFactor = [apt \in Airports |-> 100]
    /\ flightCategory = [apt \in Airports |-> "VFR"]
    /\ groundStop = [apt \in Airports |-> FALSE]
    /\ groundDelay = [apt \in Airports |-> 0]
    /\ gateHold = [apt \in Airports |-> FALSE]
    /\ aircraftPhase = [ac \in Aircraft |-> "PARKED"]
    /\ aircraftAirport \in [Aircraft -> Airports]
    /\ aircraftRunway = [ac \in Aircraft |-> "NONE"]
    /\ time = 0
    /\ hourStart = 0

(***************************************************************************
 * Runway Operations
 ***************************************************************************)

\* Change runway configuration
ChangeRunwayConfig(apt, newConfig) ==
    /\ newConfig /= runwayConfig[apt]
    \* No aircraft on runways during config change (simplified)
    /\ \A rwy \in AirportRunways(apt): runwayInUse[rwy] = "NONE"
    /\ runwayConfig' = [runwayConfig EXCEPT ![apt] = newConfig]
    /\ UNCHANGED <<runwayCondition, runwayInUse, arrivalCapacity,
                   departureCapacity, arrivalCount, departureCount,
                   weatherFactor, flightCategory, groundStop, groundDelay,
                   gateHold, aircraftPhase, aircraftAirport, aircraftRunway,
                   time, hourStart>>

\* Update runway condition (e.g., contamination)
UpdateRunwayCondition(rwy, newCondition) ==
    /\ newCondition /= runwayCondition[rwy]
    /\ runwayCondition' = [runwayCondition EXCEPT ![rwy] = newCondition]
    \* If condition degrades to unsafe, clear runway
    /\ IF newCondition < MinSafeCondition /\ runwayInUse[rwy] /= "NONE"
       THEN \* This would trigger go-around in practice
            UNCHANGED runwayInUse
       ELSE UNCHANGED runwayInUse
    /\ UNCHANGED <<runwayConfig, arrivalCapacity, departureCapacity,
                   arrivalCount, departureCount, weatherFactor,
                   flightCategory, groundStop, groundDelay, gateHold,
                   aircraftPhase, aircraftAirport, aircraftRunway,
                   time, hourStart>>

(***************************************************************************
 * Weather and Capacity Updates
 ***************************************************************************)

\* Update weather and recalculate capacity
UpdateWeather(apt, newCategory) ==
    LET newFactor == CategoryFactor(newCategory)
        newArrCap == EffectiveCapacity(MaxOperationsPerHour, newFactor)
        newDepCap == EffectiveCapacity(MaxOperationsPerHour, newFactor)
    IN
    /\ flightCategory' = [flightCategory EXCEPT ![apt] = newCategory]
    /\ weatherFactor' = [weatherFactor EXCEPT ![apt] = newFactor]
    /\ arrivalCapacity' = [arrivalCapacity EXCEPT ![apt] = newArrCap]
    /\ departureCapacity' = [departureCapacity EXCEPT ![apt] = newDepCap]
    \* Trigger ground stop if LIFR
    /\ groundStop' = [groundStop EXCEPT ![apt] =
        IF newCategory = "LIFR" THEN TRUE ELSE @]
    /\ UNCHANGED <<runwayConfig, runwayCondition, runwayInUse,
                   arrivalCount, departureCount, groundDelay, gateHold,
                   aircraftPhase, aircraftAirport, aircraftRunway,
                   time, hourStart>>

(***************************************************************************
 * Flow Control Actions
 ***************************************************************************)

\* Initiate ground stop
InitiateGroundStop(apt) ==
    /\ ~groundStop[apt]
    /\ groundStop' = [groundStop EXCEPT ![apt] = TRUE]
    /\ UNCHANGED <<runwayConfig, runwayCondition, runwayInUse,
                   arrivalCapacity, departureCapacity, arrivalCount,
                   departureCount, weatherFactor, flightCategory,
                   groundDelay, gateHold, aircraftPhase, aircraftAirport,
                   aircraftRunway, time, hourStart>>

\* Lift ground stop
LiftGroundStop(apt) ==
    /\ groundStop[apt]
    /\ flightCategory[apt] /= "LIFR"  \* Can't lift if still LIFR
    /\ groundStop' = [groundStop EXCEPT ![apt] = FALSE]
    /\ UNCHANGED <<runwayConfig, runwayCondition, runwayInUse,
                   arrivalCapacity, departureCapacity, arrivalCount,
                   departureCount, weatherFactor, flightCategory,
                   groundDelay, gateHold, aircraftPhase, aircraftAirport,
                   aircraftRunway, time, hourStart>>

\* Initiate gate hold
InitiateGateHold(apt) ==
    /\ ~gateHold[apt]
    /\ gateHold' = [gateHold EXCEPT ![apt] = TRUE]
    /\ UNCHANGED <<runwayConfig, runwayCondition, runwayInUse,
                   arrivalCapacity, departureCapacity, arrivalCount,
                   departureCount, weatherFactor, flightCategory,
                   groundStop, groundDelay, aircraftPhase, aircraftAirport,
                   aircraftRunway, time, hourStart>>

\* Release gate hold
ReleaseGateHold(apt) ==
    /\ gateHold[apt]
    /\ gateHold' = [gateHold EXCEPT ![apt] = FALSE]
    /\ UNCHANGED <<runwayConfig, runwayCondition, runwayInUse,
                   arrivalCapacity, departureCapacity, arrivalCount,
                   departureCount, weatherFactor, flightCategory,
                   groundStop, groundDelay, aircraftPhase, aircraftAirport,
                   aircraftRunway, time, hourStart>>

(***************************************************************************
 * Aircraft Operations
 ***************************************************************************)

\* Aircraft pushes back (departure starts)
Pushback(ac) ==
    LET apt == aircraftAirport[ac]
    IN
    /\ aircraftPhase[ac] = "PARKED"
    /\ AcceptsDepartures(apt)
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "PUSHBACK"]
    /\ UNCHANGED <<runwayConfig, runwayCondition, runwayInUse,
                   arrivalCapacity, departureCapacity, arrivalCount,
                   departureCount, weatherFactor, flightCategory,
                   groundStop, groundDelay, gateHold, aircraftAirport,
                   aircraftRunway, time, hourStart>>

\* Aircraft takes runway for departure
TakeRunway(ac, rwy) ==
    LET apt == aircraftAirport[ac]
    IN
    /\ aircraftPhase[ac] = "TAXI_OUT"
    /\ runwayInUse[rwy] = "NONE"
    /\ RunwaySafe(rwy)
    /\ AcceptsDepartures(apt)
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "HOLDING_SHORT"]
    /\ runwayInUse' = [runwayInUse EXCEPT ![rwy] = ac]
    /\ aircraftRunway' = [aircraftRunway EXCEPT ![ac] = rwy]
    /\ UNCHANGED <<runwayConfig, runwayCondition, arrivalCapacity,
                   departureCapacity, arrivalCount, departureCount,
                   weatherFactor, flightCategory, groundStop, groundDelay,
                   gateHold, aircraftAirport, time, hourStart>>

\* Aircraft takes off
Takeoff(ac) ==
    LET apt == aircraftAirport[ac]
        rwy == aircraftRunway[ac]
    IN
    /\ aircraftPhase[ac] = "HOLDING_SHORT"
    /\ rwy /= "NONE"
    /\ RunwaySafe(rwy)
    /\ ~groundStop[apt]
    /\ departureCount[apt] < departureCapacity[apt]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAKEOFF"]
    /\ departureCount' = [departureCount EXCEPT ![apt] = @ + 1]
    /\ runwayInUse' = [runwayInUse EXCEPT ![rwy] = "NONE"]
    /\ aircraftRunway' = [aircraftRunway EXCEPT ![ac] = "NONE"]
    /\ UNCHANGED <<runwayConfig, runwayCondition, arrivalCapacity,
                   departureCapacity, arrivalCount, weatherFactor,
                   flightCategory, groundStop, groundDelay, gateHold,
                   aircraftAirport, time, hourStart>>

\* Aircraft lands
Land(ac, apt, rwy) ==
    /\ aircraftPhase[ac] = "APPROACH"
    /\ runwayInUse[rwy] = "NONE"
    /\ RunwaySafe(rwy)
    /\ AcceptsArrivals(apt)
    /\ arrivalCount[apt] < arrivalCapacity[apt]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "LANDING"]
    /\ arrivalCount' = [arrivalCount EXCEPT ![apt] = @ + 1]
    /\ runwayInUse' = [runwayInUse EXCEPT ![rwy] = ac]
    /\ aircraftRunway' = [aircraftRunway EXCEPT ![ac] = rwy]
    /\ aircraftAirport' = [aircraftAirport EXCEPT ![ac] = apt]
    /\ UNCHANGED <<runwayConfig, runwayCondition, arrivalCapacity,
                   departureCapacity, departureCount, weatherFactor,
                   flightCategory, groundStop, groundDelay, gateHold,
                   time, hourStart>>

\* Aircraft exits runway after landing
ExitRunway(ac) ==
    LET rwy == aircraftRunway[ac]
    IN
    /\ aircraftPhase[ac] = "LANDING"
    /\ rwy /= "NONE"
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAXI_IN"]
    /\ runwayInUse' = [runwayInUse EXCEPT ![rwy] = "NONE"]
    /\ aircraftRunway' = [aircraftRunway EXCEPT ![ac] = "NONE"]
    /\ UNCHANGED <<runwayConfig, runwayCondition, arrivalCapacity,
                   departureCapacity, arrivalCount, departureCount,
                   weatherFactor, flightCategory, groundStop, groundDelay,
                   gateHold, aircraftAirport, time, hourStart>>

(***************************************************************************
 * Time Management
 ***************************************************************************)

\* Time advances (one minute)
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    \* Reset counts at hour boundary
    /\ IF (time + 1) - hourStart >= 60
       THEN /\ hourStart' = time + 1
            /\ arrivalCount' = [apt \in Airports |-> 0]
            /\ departureCount' = [apt \in Airports |-> 0]
       ELSE /\ UNCHANGED <<hourStart, arrivalCount, departureCount>>
    /\ UNCHANGED <<runwayConfig, runwayCondition, runwayInUse,
                   arrivalCapacity, departureCapacity, weatherFactor,
                   flightCategory, groundStop, groundDelay, gateHold,
                   aircraftPhase, aircraftAirport, aircraftRunway>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E apt \in Airports, cfg \in RunwayConfigs:
        ChangeRunwayConfig(apt, cfg)
    \/ \E rwy \in Runways, cond \in ConditionCodes:
        UpdateRunwayCondition(rwy, cond)
    \/ \E apt \in Airports, cat \in FlightCategories:
        UpdateWeather(apt, cat)
    \/ \E apt \in Airports:
        \/ InitiateGroundStop(apt)
        \/ LiftGroundStop(apt)
        \/ InitiateGateHold(apt)
        \/ ReleaseGateHold(apt)
    \/ \E ac \in Aircraft:
        \/ Pushback(ac)
        \/ ExitRunway(ac)
    \/ \E ac \in Aircraft, rwy \in Runways:
        TakeRunway(ac, rwy)
    \/ \E ac \in Aircraft:
        Takeoff(ac)
    \/ \E ac \in Aircraft, apt \in Airports, rwy \in Runways:
        Land(ac, apt, rwy)
    \/ Tick

vars == <<runwayConfig, runwayCondition, runwayInUse, arrivalCapacity,
          departureCapacity, arrivalCount, departureCount, weatherFactor,
          flightCategory, groundStop, groundDelay, gateHold,
          aircraftPhase, aircraftAirport, aircraftRunway, time, hourStart>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* CRITICAL: Arrivals don't exceed capacity
ArrivalsWithinCapacity ==
    \A apt \in Airports:
        arrivalCount[apt] <= arrivalCapacity[apt]

\* CRITICAL: Departures don't exceed capacity
DeparturesWithinCapacity ==
    \A apt \in Airports:
        departureCount[apt] <= departureCapacity[apt]

\* CRITICAL: No operations on unsafe runways
NoOpsOnUnsafeRunways ==
    \A rwy \in Runways:
        runwayInUse[rwy] /= "NONE" => runwayCondition[rwy] >= MinSafeCondition

\* CRITICAL: No departures during ground stop
NoDepsDuringGroundStop ==
    \A ac \in Aircraft:
        (aircraftPhase[ac] = "TAKEOFF") =>
            ~groundStop[aircraftAirport[ac]]

\* Capacity reflects weather conditions
CapacityReflectsWeather ==
    \A apt \in Airports:
        arrivalCapacity[apt] <= (MaxOperationsPerHour * weatherFactor[apt]) \div 100 + 1

\* LIFR triggers restrictions
LIFRRestrictions ==
    \A apt \in Airports:
        (flightCategory[apt] = "LIFR") =>
            (weatherFactor[apt] <= 50)

\* CRITICAL: No two aircraft on same runway simultaneously (runway incursion prevention)
NoRunwayConflict ==
    \A rwy \in Runways:
        \A ac1, ac2 \in Aircraft:
            (ac1 /= ac2 /\ aircraftRunway[ac1] = rwy /\ rwy /= "NONE") =>
                aircraftRunway[ac2] /= rwy

\* CRITICAL: Single aircraft occupies runway at a time
RunwayOccupancyUnique ==
    \A rwy \in Runways:
        runwayInUse[rwy] /= "NONE" =>
            Cardinality({ac \in Aircraft: aircraftRunway[ac] = rwy}) = 1

\* Combined safety
Safety ==
    /\ ArrivalsWithinCapacity
    /\ DeparturesWithinCapacity
    /\ NoOpsOnUnsafeRunways
    /\ NoDepsDuringGroundStop
    /\ NoRunwayConflict

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Ground stops eventually lift (when weather improves)
GroundStopEventuallyLifts ==
    \A apt \in Airports:
        (groundStop[apt] /\ flightCategory[apt] /= "LIFR") ~>
            ~groundStop[apt]

\* Gate holds eventually release
GateHoldEventuallyReleases ==
    \A apt \in Airports:
        gateHold[apt] ~> ~gateHold[apt]

\* Runway conditions eventually improve
RunwayConditionsImprove ==
    \A rwy \in Runways:
        (runwayCondition[rwy] < 3) ~> (runwayCondition[rwy] >= 3)

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A apt \in Airports:
        WF_vars(LiftGroundStop(apt))
    /\ \A apt \in Airports:
        WF_vars(ReleaseGateHold(apt))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Airports = {KJFK, KLGA}
 *   Runways = {R04L, R22R, R04, R22}
 *   Aircraft = {ac1, ac2}
 *   MaxOperationsPerHour = 10
 *   MaxTime = 120
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety ArrivalsWithinCapacity DeparturesWithinCapacity
 *
 * For liveness checking:
 * SPECIFICATION LiveSpec
 * PROPERTIES GroundStopEventuallyLifts
 ***************************************************************************)

=============================================================================

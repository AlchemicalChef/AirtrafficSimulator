---------------------------- MODULE FuelAndAlternates ----------------------------
(***************************************************************************
 * FuelAndAlternates - Fuel state and alternate airport specification
 *
 * This module models fuel management and diversion decisions including:
 * - Fuel state tracking (remaining, burn rate)
 * - Fuel emergency declarations (MINIMUM FUEL, EMERGENCY FUEL)
 * - Alternate airport requirements (FAR 91.169, 121.619)
 * - Diversion decision-making
 * - Bingo fuel calculations
 *
 * Correspondence: src/atcsim/entities/aircraft.py (fuel state)
 *                 src/atcsim/agents/pilot.py (fuel decisions)
 *
 * Safety Properties:
 *   - NeverRunOutOfFuel: Aircraft never reach zero fuel in flight
 *   - MinimumFuelDeclared: Declaration made before emergency
 *   - DivertBeforeBingo: Diversion initiated before bingo fuel
 *
 * Liveness Properties:
 *   - AircraftEventuallyLands: All aircraft eventually land safely
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    Airports,           \* Set of airports
    MaxFuel,            \* Maximum fuel capacity (abstract units)
    ReserveFuel,        \* Required reserve fuel (45 min for 91, 30/45 for 121)
    BurnRatePerTick,    \* Fuel burn per time tick
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Fuel state
    fuelRemaining,      \* fuelRemaining[ac] = current fuel (abstract units)
    fuelBurnRate,       \* fuelBurnRate[ac] = current burn rate
    fuelToDestination,  \* fuelToDestination[ac] = estimated fuel to destination
    fuelToAlternate,    \* fuelToAlternate[ac] = estimated fuel to alternate

    \* Flight plan
    destination,        \* destination[ac] = planned destination airport
    alternate,          \* alternate[ac] = alternate airport (or NONE)
    currentPosition,    \* currentPosition[ac] = current location

    \* Fuel status declarations
    fuelStatus,         \* fuelStatus[ac] = NORMAL/MINIMUM_FUEL/EMERGENCY
    hasDeclaredMinFuel, \* hasDeclaredMinFuel[ac] = TRUE if declared
    hasDeclaredEmergency,\* hasDeclaredEmergency[ac] = TRUE if declared

    \* Flight state
    flightPhase,        \* flightPhase[ac] = phase of flight
    isDiverting,        \* isDiverting[ac] = TRUE if diverting
    hasLanded,          \* hasLanded[ac] = TRUE if landed safely

    \* Airport state
    airportWeather,     \* airportWeather[apt] = weather category
    airportOpen,        \* airportOpen[apt] = TRUE if accepting traffic

    \* Time
    time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Fuel status levels
FuelStatuses == {"NORMAL", "MINIMUM_FUEL", "EMERGENCY"}

\* Weather categories
WeatherCategories == {"VFR", "MVFR", "IFR", "LIFR"}

\* Flight phases
FlightPhases == {
    "PREFLIGHT", "TAXI", "TAKEOFF", "CLIMB",
    "CRUISE", "DESCENT", "APPROACH", "LANDING", "PARKED"
}

\* Positions (abstracted)
Positions == {"ORIGIN", "ENROUTE_NEAR", "ENROUTE_FAR", "DESTINATION_AREA", "ALTERNATE_AREA", "ON_GROUND"}

(***************************************************************************
 * Fuel Threshold Constants
 ***************************************************************************)

\* Bingo fuel: minimum to reach alternate + reserve
BingoFuel(ac) ==
    fuelToAlternate[ac] + ReserveFuel

\* Minimum fuel declaration threshold
MinFuelThreshold(ac) ==
    fuelToDestination[ac] + (ReserveFuel \div 2)  \* Less than normal reserve

\* Emergency fuel threshold
EmergencyThreshold(ac) ==
    fuelToDestination[ac]  \* Only enough to make destination, no reserve

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ fuelRemaining \in [Aircraft -> 0..MaxFuel]
    /\ fuelBurnRate \in [Aircraft -> 0..10]
    /\ fuelToDestination \in [Aircraft -> 0..MaxFuel]
    /\ fuelToAlternate \in [Aircraft -> 0..MaxFuel]
    /\ destination \in [Aircraft -> Airports]
    /\ alternate \in [Aircraft -> Airports \cup {"NONE"}]
    /\ currentPosition \in [Aircraft -> Positions]
    /\ fuelStatus \in [Aircraft -> FuelStatuses]
    /\ hasDeclaredMinFuel \in [Aircraft -> BOOLEAN]
    /\ hasDeclaredEmergency \in [Aircraft -> BOOLEAN]
    /\ flightPhase \in [Aircraft -> FlightPhases]
    /\ isDiverting \in [Aircraft -> BOOLEAN]
    /\ hasLanded \in [Aircraft -> BOOLEAN]
    /\ airportWeather \in [Airports -> WeatherCategories]
    /\ airportOpen \in [Airports -> BOOLEAN]
    /\ time \in Nat

(***************************************************************************
 * Helper Predicates
 ***************************************************************************)

\* Check if aircraft is in flight
InFlight(ac) ==
    flightPhase[ac] \in {"CLIMB", "CRUISE", "DESCENT", "APPROACH"}

\* Check if destination is available
DestinationAvailable(ac) ==
    /\ airportOpen[destination[ac]]
    /\ airportWeather[destination[ac]] /= "LIFR"

\* Check if alternate is available
AlternateAvailable(ac) ==
    /\ alternate[ac] /= "NONE"
    /\ airportOpen[alternate[ac]]
    /\ airportWeather[alternate[ac]] /= "LIFR"

\* Check if can reach destination with reserve
CanReachDestination(ac) ==
    fuelRemaining[ac] >= fuelToDestination[ac] + ReserveFuel

\* Check if can reach alternate with reserve
CanReachAlternate(ac) ==
    fuelRemaining[ac] >= fuelToAlternate[ac] + ReserveFuel

\* Determine current fuel status
ComputeFuelStatus(ac) ==
    IF fuelRemaining[ac] <= EmergencyThreshold(ac)
    THEN "EMERGENCY"
    ELSE IF fuelRemaining[ac] <= MinFuelThreshold(ac)
    THEN "MINIMUM_FUEL"
    ELSE "NORMAL"

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ fuelRemaining = [ac \in Aircraft |-> MaxFuel]
    /\ fuelBurnRate = [ac \in Aircraft |-> BurnRatePerTick]
    /\ fuelToDestination = [ac \in Aircraft |-> MaxFuel \div 3]  \* Arbitrary initial
    /\ fuelToAlternate = [ac \in Aircraft |-> MaxFuel \div 4]
    /\ destination \in [Aircraft -> Airports]
    /\ alternate \in [Aircraft -> Airports \cup {"NONE"}]
    /\ currentPosition = [ac \in Aircraft |-> "ORIGIN"]
    /\ fuelStatus = [ac \in Aircraft |-> "NORMAL"]
    /\ hasDeclaredMinFuel = [ac \in Aircraft |-> FALSE]
    /\ hasDeclaredEmergency = [ac \in Aircraft |-> FALSE]
    /\ flightPhase = [ac \in Aircraft |-> "PREFLIGHT"]
    /\ isDiverting = [ac \in Aircraft |-> FALSE]
    /\ hasLanded = [ac \in Aircraft |-> FALSE]
    /\ airportWeather = [apt \in Airports |-> "VFR"]
    /\ airportOpen = [apt \in Airports |-> TRUE]
    /\ time = 0

(***************************************************************************
 * Fuel Consumption Actions
 ***************************************************************************)

\* Time passes, fuel burns (for aircraft in flight)
BurnFuel(ac) ==
    /\ InFlight(ac)
    /\ ~hasLanded[ac]
    /\ fuelRemaining[ac] > 0
    /\ LET newFuel == IF fuelRemaining[ac] > fuelBurnRate[ac]
                      THEN fuelRemaining[ac] - fuelBurnRate[ac]
                      ELSE 0
           newStatus == ComputeFuelStatus(ac)
       IN
       /\ fuelRemaining' = [fuelRemaining EXCEPT ![ac] = newFuel]
       /\ fuelStatus' = [fuelStatus EXCEPT ![ac] = newStatus]
       /\ UNCHANGED <<fuelBurnRate, fuelToDestination, fuelToAlternate,
                      destination, alternate, currentPosition,
                      hasDeclaredMinFuel, hasDeclaredEmergency,
                      flightPhase, isDiverting, hasLanded,
                      airportWeather, airportOpen, time>>

\* Update fuel estimates based on position
UpdateFuelEstimates(ac) ==
    /\ InFlight(ac)
    /\ \E newFuelToDest \in 0..MaxFuel, newFuelToAlt \in 0..MaxFuel:
        /\ fuelToDestination' = [fuelToDestination EXCEPT ![ac] = newFuelToDest]
        /\ fuelToAlternate' = [fuelToAlternate EXCEPT ![ac] = newFuelToAlt]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, destination, alternate,
                   currentPosition, fuelStatus, hasDeclaredMinFuel,
                   hasDeclaredEmergency, flightPhase, isDiverting,
                   hasLanded, airportWeather, airportOpen, time>>

(***************************************************************************
 * Fuel Declaration Actions
 ***************************************************************************)

\* Pilot declares minimum fuel
DeclareMinimumFuel(ac) ==
    /\ InFlight(ac)
    /\ fuelStatus[ac] = "MINIMUM_FUEL"
    /\ ~hasDeclaredMinFuel[ac]
    /\ hasDeclaredMinFuel' = [hasDeclaredMinFuel EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, currentPosition,
                   fuelStatus, hasDeclaredEmergency, flightPhase, isDiverting,
                   hasLanded, airportWeather, airportOpen, time>>

\* Pilot declares fuel emergency
DeclareFuelEmergency(ac) ==
    /\ InFlight(ac)
    /\ fuelStatus[ac] = "EMERGENCY"
    /\ ~hasDeclaredEmergency[ac]
    /\ hasDeclaredEmergency' = [hasDeclaredEmergency EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, currentPosition,
                   fuelStatus, hasDeclaredMinFuel, flightPhase, isDiverting,
                   hasLanded, airportWeather, airportOpen, time>>

(***************************************************************************
 * Diversion Actions
 ***************************************************************************)

\* Pilot decides to divert
InitiateDiversion(ac) ==
    /\ InFlight(ac)
    /\ ~isDiverting[ac]
    /\ AlternateAvailable(ac)
    /\ \/ ~DestinationAvailable(ac)  \* Destination went bad
       \/ fuelRemaining[ac] <= BingoFuel(ac)  \* At or below bingo
       \/ fuelStatus[ac] /= "NORMAL"  \* Fuel issues
    /\ isDiverting' = [isDiverting EXCEPT ![ac] = TRUE]
    /\ destination' = [destination EXCEPT ![ac] = alternate[ac]]
    /\ fuelToDestination' = [fuelToDestination EXCEPT ![ac] = fuelToAlternate[ac]]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToAlternate,
                   alternate, currentPosition, fuelStatus, hasDeclaredMinFuel,
                   hasDeclaredEmergency, flightPhase, hasLanded,
                   airportWeather, airportOpen, time>>

(***************************************************************************
 * Flight Progress Actions
 ***************************************************************************)

\* Aircraft takes off
Takeoff(ac) ==
    /\ flightPhase[ac] = "TAXI"
    /\ fuelRemaining[ac] >= fuelToDestination[ac] + ReserveFuel
    /\ flightPhase' = [flightPhase EXCEPT ![ac] = "CLIMB"]
    /\ currentPosition' = [currentPosition EXCEPT ![ac] = "ENROUTE_NEAR"]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, fuelStatus,
                   hasDeclaredMinFuel, hasDeclaredEmergency, isDiverting,
                   hasLanded, airportWeather, airportOpen, time>>

\* Aircraft progresses en route
ProgressEnroute(ac) ==
    /\ flightPhase[ac] \in {"CLIMB", "CRUISE"}
    /\ currentPosition[ac] = "ENROUTE_NEAR"
    /\ currentPosition' = [currentPosition EXCEPT ![ac] = "ENROUTE_FAR"]
    /\ flightPhase' = [flightPhase EXCEPT ![ac] = "CRUISE"]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, fuelStatus,
                   hasDeclaredMinFuel, hasDeclaredEmergency, isDiverting,
                   hasLanded, airportWeather, airportOpen, time>>

\* Aircraft begins approach
BeginApproach(ac) ==
    /\ flightPhase[ac] \in {"CRUISE", "DESCENT"}
    /\ currentPosition[ac] = "ENROUTE_FAR"
    /\ currentPosition' = [currentPosition EXCEPT ![ac] = "DESTINATION_AREA"]
    /\ flightPhase' = [flightPhase EXCEPT ![ac] = "APPROACH"]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, fuelStatus,
                   hasDeclaredMinFuel, hasDeclaredEmergency, isDiverting,
                   hasLanded, airportWeather, airportOpen, time>>

\* Aircraft lands
Land(ac) ==
    /\ flightPhase[ac] = "APPROACH"
    /\ currentPosition[ac] = "DESTINATION_AREA"
    /\ fuelRemaining[ac] > 0  \* Must have some fuel to land safely
    /\ flightPhase' = [flightPhase EXCEPT ![ac] = "PARKED"]
    /\ currentPosition' = [currentPosition EXCEPT ![ac] = "ON_GROUND"]
    /\ hasLanded' = [hasLanded EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, fuelStatus,
                   hasDeclaredMinFuel, hasDeclaredEmergency, isDiverting,
                   airportWeather, airportOpen, time>>

(***************************************************************************
 * Weather and Airport Actions
 ***************************************************************************)

\* Weather changes at airport
WeatherChange(apt, newWeather) ==
    /\ newWeather /= airportWeather[apt]
    /\ airportWeather' = [airportWeather EXCEPT ![apt] = newWeather]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, currentPosition,
                   fuelStatus, hasDeclaredMinFuel, hasDeclaredEmergency,
                   flightPhase, isDiverting, hasLanded, airportOpen, time>>

\* Airport closes/opens
ToggleAirportStatus(apt) ==
    /\ airportOpen' = [airportOpen EXCEPT ![apt] = ~@]
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, currentPosition,
                   fuelStatus, hasDeclaredMinFuel, hasDeclaredEmergency,
                   flightPhase, isDiverting, hasLanded, airportWeather, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<fuelRemaining, fuelBurnRate, fuelToDestination,
                   fuelToAlternate, destination, alternate, currentPosition,
                   fuelStatus, hasDeclaredMinFuel, hasDeclaredEmergency,
                   flightPhase, isDiverting, hasLanded, airportWeather, airportOpen>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E ac \in Aircraft: BurnFuel(ac)
    \/ \E ac \in Aircraft: UpdateFuelEstimates(ac)
    \/ \E ac \in Aircraft: DeclareMinimumFuel(ac)
    \/ \E ac \in Aircraft: DeclareFuelEmergency(ac)
    \/ \E ac \in Aircraft: InitiateDiversion(ac)
    \/ \E ac \in Aircraft: Takeoff(ac)
    \/ \E ac \in Aircraft: ProgressEnroute(ac)
    \/ \E ac \in Aircraft: BeginApproach(ac)
    \/ \E ac \in Aircraft: Land(ac)
    \/ \E apt \in Airports, wx \in WeatherCategories: WeatherChange(apt, wx)
    \/ \E apt \in Airports: ToggleAirportStatus(apt)
    \/ Tick

vars == <<fuelRemaining, fuelBurnRate, fuelToDestination, fuelToAlternate,
          destination, alternate, currentPosition, fuelStatus,
          hasDeclaredMinFuel, hasDeclaredEmergency, flightPhase, isDiverting,
          hasLanded, airportWeather, airportOpen, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* CRITICAL: Aircraft never run out of fuel in flight
NeverRunOutOfFuel ==
    \A ac \in Aircraft:
        InFlight(ac) => fuelRemaining[ac] > 0

\* Minimum fuel declared before emergency
MinFuelBeforeEmergency ==
    \A ac \in Aircraft:
        hasDeclaredEmergency[ac] => hasDeclaredMinFuel[ac]

\* Emergency declared when fuel critical
EmergencyDeclaredWhenCritical ==
    \A ac \in Aircraft:
        (fuelStatus[ac] = "EMERGENCY" /\ InFlight(ac)) =>
            hasDeclaredEmergency[ac]

\* Diversion initiated before bingo
DivertBeforeBingo ==
    \A ac \in Aircraft:
        (InFlight(ac) /\ fuelRemaining[ac] <= BingoFuel(ac) /\ AlternateAvailable(ac)) =>
            isDiverting[ac]

\* Aircraft only takes off with adequate fuel
AdequateFuelForTakeoff ==
    \A ac \in Aircraft:
        flightPhase[ac] = "CLIMB" =>
            fuelRemaining[ac] >= fuelToDestination[ac]

\* Combined safety
Safety ==
    /\ NeverRunOutOfFuel
    /\ AdequateFuelForTakeoff

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Aircraft eventually land safely
AircraftEventuallyLands ==
    \A ac \in Aircraft:
        InFlight(ac) ~> hasLanded[ac]

\* Fuel emergency triggers priority handling
EmergencyGetsPriority ==
    \A ac \in Aircraft:
        hasDeclaredEmergency[ac] ~> hasLanded[ac]

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A ac \in Aircraft:
        /\ WF_vars(Land(ac))
        /\ WF_vars(DeclareMinimumFuel(ac))
        /\ WF_vars(DeclareFuelEmergency(ac))
        /\ WF_vars(InitiateDiversion(ac))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2}
 *   Airports = {KJFK, KLGA, KEWR}
 *   MaxFuel = 100
 *   ReserveFuel = 20
 *   BurnRatePerTick = 2
 *   MaxTime = 50
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety NeverRunOutOfFuel
 *
 * For liveness:
 * SPECIFICATION LiveSpec
 * PROPERTIES AircraftEventuallyLands EmergencyGetsPriority
 ***************************************************************************)

=============================================================================

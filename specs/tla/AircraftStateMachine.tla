-------------------------- MODULE AircraftStateMachine --------------------------
(***************************************************************************
 * AircraftStateMachine - Formal specification of aircraft flight phases
 *
 * This module models aircraft state transitions through flight phases,
 * clearance dependencies, and emergency handling.
 *
 * Correspondence: src/atcsim/entities/aircraft.py (Aircraft, FlightPhase)
 *                 src/atcsim/entities/clearance.py (Clearance, ClearanceType)
 *
 * Safety Properties:
 *   - ClearanceRequired: No phase transition without appropriate clearance
 *   - ValidTransitions: Only valid phase transitions occur
 *   - EmergencyPriority: Emergency state takes precedence
 *
 * Liveness Properties:
 *   - FlightCompletion: Every flight eventually reaches destination
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft callsigns
    Airports,           \* Set of airport identifiers
    MaxTime             \* Maximum simulation time

VARIABLES
    phase,              \* phase[a] = current flight phase
    clearances,         \* clearances[a] = set of active clearances
    position,           \* position[a] = current position category
    origin,             \* origin[a] = departure airport
    destination,        \* destination[a] = arrival airport
    isEmergency,        \* isEmergency[a] = TRUE if emergency declared
    emergencyType,      \* emergencyType[a] = type of emergency (or NONE)
    time                \* Simulation time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* FlightPhases matches FlightPhase enum in src/atcsim/entities/aircraft.py
FlightPhases == {
    \* Ground operations
    "PREFLIGHT",        \* At gate, preparing for flight
    "PUSHBACK",         \* Pushing back from gate
    "TAXI_OUT",         \* Taxiing to runway
    "HOLDING_SHORT",    \* Holding short of runway

    \* Takeoff and climb
    "TAKEOFF_ROLL",     \* On runway, accelerating
    "ROTATION",         \* Rotating for liftoff
    "INITIAL_CLIMB",    \* Below transition altitude
    "CLIMB",            \* Climbing to cruise altitude

    \* Cruise
    "CRUISE",           \* Level flight at cruise altitude

    \* Descent and approach
    "DESCENT",          \* Descending from cruise
    "APPROACH",         \* On arrival procedure
    "FINAL_APPROACH",   \* On final approach course

    \* Landing and arrival
    "LANDING_ROLL",     \* On runway, decelerating
    "TAXI_IN",          \* Taxiing to gate
    "PARKED",           \* At gate, engines off

    \* Special states
    "HOLDING",          \* In holding pattern
    "GO_AROUND",        \* Executing go-around
    "DIVERTING"         \* Diverting to alternate
}

ClearanceTypes == {
    "IFR_CLEARANCE",    \* Full IFR clearance (route, altitude, squawk)
    "PUSHBACK",         \* Permission to push back
    "TAXI",             \* Taxi clearance with route
    "LINE_UP",          \* Line up and wait (position on runway)
    "TAKEOFF",          \* Takeoff clearance
    "LANDING",          \* Landing clearance
    "APPROACH",         \* Approach clearance
    "ALTITUDE",         \* Altitude assignment
    "HEADING",          \* Heading assignment
    "SPEED",            \* Speed assignment
    "HOLD"              \* Hold instruction (airborne holding pattern)
}

EmergencyTypes == {
    "NONE",
    "MAYDAY",           \* Life-threatening emergency
    "PAN_PAN",          \* Urgent situation
    "FUEL_EMERGENCY",   \* Minimum fuel
    "MEDICAL",          \* Medical emergency
    "MECHANICAL",       \* Mechanical issue
    "SECURITY"          \* Security threat (hijack, unruly passenger, bomb threat)
}

PositionCategories == {
    "GATE",
    "RAMP",
    "TAXIWAY",
    "RUNWAY",
    "AIRBORNE_LOW",     \* Below 10,000 ft
    "AIRBORNE_HIGH"     \* Above 10,000 ft
}

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ phase \in [Aircraft -> FlightPhases]
    /\ clearances \in [Aircraft -> SUBSET ClearanceTypes]
    /\ position \in [Aircraft -> PositionCategories]
    /\ origin \in [Aircraft -> Airports]
    /\ destination \in [Aircraft -> Airports]
    /\ isEmergency \in [Aircraft -> BOOLEAN]
    /\ emergencyType \in [Aircraft -> EmergencyTypes]
    /\ time \in Nat

(***************************************************************************
 * Valid Phase Transitions
 ***************************************************************************)

\* Define valid next phases from each phase
\* Matches FlightPhase transitions in src/atcsim/entities/aircraft.py
ValidNextPhase(currentPhase) ==
    CASE currentPhase = "PREFLIGHT" -> {"PUSHBACK"}
      [] currentPhase = "PUSHBACK" -> {"TAXI_OUT"}
      [] currentPhase = "TAXI_OUT" -> {"HOLDING_SHORT"}
      [] currentPhase = "HOLDING_SHORT" -> {"TAKEOFF_ROLL", "TAXI_OUT"}  \* Line up and wait is implicit
      [] currentPhase = "TAKEOFF_ROLL" -> {"ROTATION"}
      [] currentPhase = "ROTATION" -> {"INITIAL_CLIMB"}
      [] currentPhase = "INITIAL_CLIMB" -> {"CLIMB", "GO_AROUND"}  \* Can go around early
      [] currentPhase = "CLIMB" -> {"CRUISE", "DESCENT", "HOLDING", "DIVERTING"}  \* Can hold or divert
      [] currentPhase = "CRUISE" -> {"DESCENT", "HOLDING", "DIVERTING"}  \* Can hold or divert
      [] currentPhase = "DESCENT" -> {"APPROACH", "HOLDING", "DIVERTING"}  \* Can hold or divert
      [] currentPhase = "HOLDING" -> {"APPROACH", "DESCENT", "CLIMB", "DIVERTING"}  \* Exit holding
      [] currentPhase = "APPROACH" -> {"FINAL_APPROACH", "HOLDING", "GO_AROUND"}  \* Can hold or go around
      [] currentPhase = "FINAL_APPROACH" -> {"LANDING_ROLL", "GO_AROUND"}  \* Land or go around
      [] currentPhase = "LANDING_ROLL" -> {"TAXI_IN"}
      [] currentPhase = "TAXI_IN" -> {"PARKED"}
      [] currentPhase = "PARKED" -> {"PREFLIGHT"}  \* New flight
      [] currentPhase = "GO_AROUND" -> {"INITIAL_CLIMB", "CLIMB"}  \* Resume climb after go-around
      [] currentPhase = "DIVERTING" -> {"DESCENT", "APPROACH"}  \* Continue to alternate
      [] OTHER -> {}

\* Clearance requirements for phase transitions
RequiredClearance(fromPhase, toPhase) ==
    CASE fromPhase = "PREFLIGHT" /\ toPhase = "PUSHBACK" -> {"IFR_CLEARANCE", "PUSHBACK"}
      [] fromPhase = "PUSHBACK" /\ toPhase = "TAXI_OUT" -> {"TAXI"}
      [] fromPhase = "HOLDING_SHORT" /\ toPhase = "TAKEOFF_ROLL" -> {"TAKEOFF"}
      [] fromPhase = "APPROACH" /\ toPhase = "FINAL_APPROACH" -> {"APPROACH"}
      [] fromPhase = "APPROACH" /\ toPhase = "HOLDING" -> {"HOLD"}
      [] fromPhase = "DESCENT" /\ toPhase = "HOLDING" -> {"HOLD"}
      [] fromPhase = "FINAL_APPROACH" /\ toPhase = "LANDING_ROLL" -> {"LANDING"}
      [] OTHER -> {}  \* No specific clearance required

\* Check if aircraft has all required clearances
HasRequiredClearances(a, fromPhase, toPhase) ==
    RequiredClearance(fromPhase, toPhase) \subseteq clearances[a]

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ phase = [a \in Aircraft |-> "PREFLIGHT"]
    /\ clearances = [a \in Aircraft |-> {}]
    /\ position = [a \in Aircraft |-> "GATE"]
    /\ origin \in [Aircraft -> Airports]
    /\ destination \in [Aircraft -> Airports]
    /\ isEmergency = [a \in Aircraft |-> FALSE]
    /\ emergencyType = [a \in Aircraft |-> "NONE"]
    /\ time = 0

(***************************************************************************
 * Actions
 ***************************************************************************)

\* Issue a clearance to an aircraft
IssueClearance(a, clearanceType) ==
    /\ clearanceType \in ClearanceTypes
    /\ clearances' = [clearances EXCEPT ![a] = @ \cup {clearanceType}]
    /\ UNCHANGED <<phase, position, origin, destination, isEmergency, emergencyType, time>>

\* Revoke a clearance
\* GUARD: Cannot revoke IFR_CLEARANCE while airborne (safety critical)
RevokeClearance(a, clearanceType) ==
    /\ clearanceType \in clearances[a]
    \* Prevent IFR clearance revocation while in flight phases that require it
    /\ ~(clearanceType = "IFR_CLEARANCE" /\
         phase[a] \in {"PUSHBACK", "TAXI_OUT", "HOLDING_SHORT", "TAKEOFF_ROLL",
                       "ROTATION", "INITIAL_CLIMB", "CLIMB", "CRUISE", "DESCENT",
                       "APPROACH", "FINAL_APPROACH", "LANDING_ROLL", "TAXI_IN",
                       "HOLDING", "GO_AROUND", "DIVERTING"})
    /\ clearances' = [clearances EXCEPT ![a] = @ \ {clearanceType}]
    /\ UNCHANGED <<phase, position, origin, destination, isEmergency, emergencyType, time>>

\* Normal phase transition (requires clearances)
TransitionPhase(a, newPhase) ==
    /\ ~isEmergency[a]                                    \* Not in emergency
    /\ newPhase \in ValidNextPhase(phase[a])             \* Valid transition
    /\ HasRequiredClearances(a, phase[a], newPhase)      \* Has clearances
    /\ phase' = [phase EXCEPT ![a] = newPhase]
    \* Update position based on new phase
    /\ position' = [position EXCEPT ![a] =
        CASE newPhase \in {"PREFLIGHT", "PARKED"} -> "GATE"
          [] newPhase = "PUSHBACK" -> "RAMP"
          [] newPhase \in {"TAXI_OUT", "TAXI_IN"} -> "TAXIWAY"
          [] newPhase \in {"HOLDING_SHORT", "TAKEOFF_ROLL", "ROTATION", "LANDING_ROLL"} -> "RUNWAY"
          [] newPhase \in {"INITIAL_CLIMB", "APPROACH", "FINAL_APPROACH", "GO_AROUND"} -> "AIRBORNE_LOW"
          [] newPhase \in {"CLIMB", "CRUISE", "DESCENT", "HOLDING", "DIVERTING"} -> "AIRBORNE_HIGH"
          [] OTHER -> position[a]]
    \* Clear clearances after they are used
    /\ clearances' = [clearances EXCEPT ![a] =
        IF newPhase = "INITIAL_CLIMB" THEN @ \ {"TAKEOFF"}
        ELSE IF newPhase = "TAXI_IN" THEN @ \ {"LANDING"}
        ELSE IF newPhase = "APPROACH" THEN @ \ {"HOLD"}  \* Clear hold when leaving pattern
        ELSE @]
    /\ UNCHANGED <<origin, destination, isEmergency, emergencyType, time>>

\* Declare emergency
DeclareEmergency(a, etype) ==
    /\ ~isEmergency[a]
    /\ etype \in EmergencyTypes \ {"NONE"}
    /\ isEmergency' = [isEmergency EXCEPT ![a] = TRUE]
    /\ emergencyType' = [emergencyType EXCEPT ![a] = etype]
    /\ UNCHANGED <<phase, clearances, position, origin, destination, time>>

\* Cancel emergency
CancelEmergency(a) ==
    /\ isEmergency[a]
    /\ isEmergency' = [isEmergency EXCEPT ![a] = FALSE]
    /\ emergencyType' = [emergencyType EXCEPT ![a] = "NONE"]
    /\ UNCHANGED <<phase, clearances, position, origin, destination, time>>

\* Emergency phase transition (bypasses normal clearance requirements)
EmergencyTransition(a, newPhase) ==
    /\ isEmergency[a]
    /\ newPhase \in ValidNextPhase(phase[a])
    /\ phase' = [phase EXCEPT ![a] = newPhase]
    /\ position' = [position EXCEPT ![a] =
        CASE newPhase \in {"PREFLIGHT", "PARKED"} -> "GATE"
          [] newPhase = "PUSHBACK" -> "RAMP"
          [] newPhase \in {"TAXI_OUT", "TAXI_IN"} -> "TAXIWAY"
          [] newPhase \in {"HOLDING_SHORT", "TAKEOFF_ROLL", "ROTATION", "LANDING_ROLL"} -> "RUNWAY"
          [] newPhase \in {"INITIAL_CLIMB", "APPROACH", "FINAL_APPROACH", "GO_AROUND"} -> "AIRBORNE_LOW"
          [] newPhase \in {"CLIMB", "CRUISE", "DESCENT", "HOLDING", "DIVERTING"} -> "AIRBORNE_HIGH"
          [] OTHER -> position[a]]
    /\ UNCHANGED <<clearances, origin, destination, isEmergency, emergencyType, time>>

\* Go around / missed approach
\* NOTE: Transitions to GO_AROUND phase which then proceeds to INITIAL_CLIMB
GoAround(a) ==
    /\ phase[a] \in {"APPROACH", "FINAL_APPROACH"}
    /\ phase' = [phase EXCEPT ![a] = "GO_AROUND"]
    /\ position' = [position EXCEPT ![a] = "AIRBORNE_LOW"]
    /\ clearances' = [clearances EXCEPT ![a] = @ \ {"APPROACH", "LANDING"}]
    /\ UNCHANGED <<origin, destination, isEmergency, emergencyType, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<phase, clearances, position, origin, destination, isEmergency, emergencyType>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E a \in Aircraft, ct \in ClearanceTypes:
        IssueClearance(a, ct)
    \/ \E a \in Aircraft, ct \in ClearanceTypes:
        RevokeClearance(a, ct)
    \/ \E a \in Aircraft, np \in FlightPhases:
        TransitionPhase(a, np)
    \/ \E a \in Aircraft, et \in EmergencyTypes:
        DeclareEmergency(a, et)
    \/ \E a \in Aircraft:
        CancelEmergency(a)
    \/ \E a \in Aircraft, np \in FlightPhases:
        EmergencyTransition(a, np)
    \/ \E a \in Aircraft:
        GoAround(a)
    \/ Tick

vars == <<phase, clearances, position, origin, destination, isEmergency, emergencyType, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* Only valid phase transitions occur
\* NOTE: This is an ACTION property (references phase')
\* Check with: [][ValidTransitionsOnly]_vars, NOT as an INVARIANT
ValidTransitionsOnly ==
    \A a \in Aircraft:
        phase'[a] /= phase[a] =>
            phase'[a] \in ValidNextPhase(phase[a])

\* No takeoff without takeoff clearance (non-emergency)
NoUnauthorizedTakeoff ==
    \A a \in Aircraft:
        (phase[a] = "TAKEOFF_ROLL" /\ ~isEmergency[a]) =>
            "TAKEOFF" \in clearances[a]

\* No landing without landing clearance (non-emergency)
NoUnauthorizedLanding ==
    \A a \in Aircraft:
        (phase[a] = "LANDING_ROLL" /\ ~isEmergency[a]) =>
            "LANDING" \in clearances[a]

\* Must have IFR clearance before pushback
IFRClearanceRequired ==
    \A a \in Aircraft:
        phase[a] \in {"PUSHBACK", "TAXI_OUT", "HOLDING_SHORT",
                      "TAKEOFF_ROLL", "ROTATION", "INITIAL_CLIMB", "CLIMB", "CRUISE",
                      "DESCENT", "HOLDING", "APPROACH", "FINAL_APPROACH", "LANDING_ROLL",
                      "TAXI_IN", "GO_AROUND", "DIVERTING"} =>
            ("IFR_CLEARANCE" \in clearances[a] \/ isEmergency[a])

\* Position matches phase
PositionConsistent ==
    \A a \in Aircraft:
        /\ (phase[a] \in {"PREFLIGHT", "PARKED"} => position[a] = "GATE")
        /\ (phase[a] = "PUSHBACK" => position[a] = "RAMP")
        /\ (phase[a] \in {"TAXI_OUT", "TAXI_IN"} => position[a] = "TAXIWAY")
        /\ (phase[a] \in {"HOLDING_SHORT", "TAKEOFF_ROLL", "ROTATION", "LANDING_ROLL"} => position[a] = "RUNWAY")
        /\ (phase[a] \in {"HOLDING", "DIVERTING"} => position[a] = "AIRBORNE_HIGH")

\* Combined safety invariant
Safety ==
    /\ NoUnauthorizedTakeoff
    /\ NoUnauthorizedLanding
    /\ IFRClearanceRequired

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Every flight eventually reaches PARKED
FlightEventuallyCompletes ==
    \A a \in Aircraft:
        phase[a] = "PREFLIGHT" ~> phase[a] = "PARKED"

\* Emergency aircraft get priority handling (eventually land)
EmergencyEventuallyLands ==
    \A a \in Aircraft:
        (isEmergency[a] /\ phase[a] \in {"CRUISE", "DESCENT", "APPROACH", "FINAL_APPROACH", "DIVERTING"})
            ~> phase[a] = "PARKED"

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ \A a \in Aircraft:
        WF_vars(\E np \in FlightPhases: TransitionPhase(a, np))
    /\ \A a \in Aircraft:
        WF_vars(\E np \in FlightPhases: EmergencyTransition(a, np))
    /\ \A a \in Aircraft:
        WF_vars(GoAround(a))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2}
 *   Airports = {KJFK, KLGA}
 *   MaxTime = 20
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety PositionConsistent
 ***************************************************************************)

=============================================================================

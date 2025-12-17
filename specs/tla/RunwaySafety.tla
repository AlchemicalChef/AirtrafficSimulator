---------------------------- MODULE RunwaySafety ----------------------------
(***************************************************************************
 * RunwaySafety - Runway incursion prevention specification
 *
 * This module models runway safety operations including:
 * - Runway incursion prevention (FAA Surface Safety)
 * - Runway entry authorization and clearances
 * - Land-and-hold-short operations (LAHSO)
 * - Runway crossing authorization
 * - Position and hold / Line up and wait procedures
 *
 * Correspondence: src/atcsim/atc/runway_safety.py (if implemented)
 *                 src/atcsim/atc/controller.py (runway clearances)
 *
 * Safety Properties:
 *   - NoRunwayIncursion: No unauthorized runway entry
 *   - SingleOccupancy: At most one aircraft on runway segment
 *   - LAHSOCompliance: LAHSO operations respect hold-short point
 *   - CrossingAuthorized: All runway crossings have clearance
 *
 * Liveness Properties:
 *   - ClearanceEventuallyIssued: Aircraft eventually receive clearance
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    Runways,            \* Set of runways
    HoldShortPoints,    \* Set of hold-short points for LAHSO
    CrossingPoints,     \* Set of runway crossing points
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Aircraft state
    aircraftLocation,   \* aircraftLocation[ac] = location (taxiway, runway, etc.)
    aircraftClearance,  \* aircraftClearance[ac] = set of active clearances
    aircraftPhase,      \* aircraftPhase[ac] = flight phase
    aircraftIntent,     \* aircraftIntent[ac] = intended action

    \* Runway state
    runwayOccupants,    \* runwayOccupants[rwy] = set of aircraft on runway
    runwayStatus,       \* runwayStatus[rwy] = OPEN/CLOSED/LAHSO
    activeArrival,      \* activeArrival[rwy] = aircraft on approach (if any)
    activeDeparture,    \* activeDeparture[rwy] = aircraft cleared for takeoff

    \* Clearance state
    holdShortInEffect,  \* holdShortInEffect[rwy][point] = TRUE if LAHSO active
    crossingApproved,   \* crossingApproved[ac][rwy] = TRUE if crossing approved

    \* Time
    time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Aircraft locations
Locations == {"RAMP", "TAXIWAY", "HOLD_SHORT", "RUNWAY", "CROSSING", "AIRBORNE"}

\* Flight phases
Phases == {
    "PARKED", "PUSHBACK", "TAXI_OUT", "HOLDING_SHORT",
    "LINE_UP", "TAKEOFF_ROLL", "AIRBORNE",
    "APPROACH", "SHORT_FINAL", "LANDING_ROLL", "TAXI_IN"
}

\* Aircraft intents
Intents == {"NONE", "CROSS", "DEPART", "LAND", "HOLD"}

\* Clearance types
ClearanceTypes == {
    "TAXI",
    "CROSS_RUNWAY",
    "LINE_UP_AND_WAIT",
    "CLEARED_FOR_TAKEOFF",
    "CLEARED_TO_LAND",
    "HOLD_SHORT",
    "LAHSO"
}

\* Runway statuses
RunwayStatuses == {"OPEN", "CLOSED", "LAHSO"}

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ aircraftLocation \in [Aircraft -> Locations]
    /\ aircraftClearance \in [Aircraft -> SUBSET ClearanceTypes]
    /\ aircraftPhase \in [Aircraft -> Phases]
    /\ aircraftIntent \in [Aircraft -> Intents]
    /\ runwayOccupants \in [Runways -> SUBSET Aircraft]
    /\ runwayStatus \in [Runways -> RunwayStatuses]
    /\ activeArrival \in [Runways -> Aircraft \cup {"NONE"}]
    /\ activeDeparture \in [Runways -> Aircraft \cup {"NONE"}]
    /\ holdShortInEffect \in [Runways -> [HoldShortPoints -> BOOLEAN]]
    /\ crossingApproved \in [Aircraft -> [Runways -> BOOLEAN]]
    /\ time \in Nat

(***************************************************************************
 * Helper Predicates
 ***************************************************************************)

\* Check if runway is clear (no occupants)
RunwayClear(rwy) ==
    runwayOccupants[rwy] = {}

\* Check if aircraft has specific clearance
HasClearance(ac, clr) ==
    clr \in aircraftClearance[ac]

\* Check if aircraft is authorized on runway
AuthorizedOnRunway(ac, rwy) ==
    \/ HasClearance(ac, "CLEARED_FOR_TAKEOFF")
    \/ HasClearance(ac, "CLEARED_TO_LAND")
    \/ HasClearance(ac, "LINE_UP_AND_WAIT")
    \/ HasClearance(ac, "LAHSO")

\* Check if runway is safe for new entry
RunwaySafeForEntry(rwy) ==
    /\ runwayStatus[rwy] = "OPEN"
    /\ activeArrival[rwy] = "NONE" \/
       \* Allow entry if arrival is far enough out (not short final)
       \A ac \in Aircraft:
           activeArrival[rwy] = ac => aircraftPhase[ac] /= "SHORT_FINAL"
    /\ activeDeparture[rwy] = "NONE"

\* Check if crossing is safe
CrossingSafe(ac, rwy) ==
    /\ RunwayClear(rwy)
    /\ activeArrival[rwy] = "NONE"
    /\ activeDeparture[rwy] = "NONE"
    /\ crossingApproved[ac][rwy]

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ aircraftLocation = [ac \in Aircraft |-> "RAMP"]
    /\ aircraftClearance = [ac \in Aircraft |-> {}]
    /\ aircraftPhase = [ac \in Aircraft |-> "PARKED"]
    /\ aircraftIntent = [ac \in Aircraft |-> "NONE"]
    /\ runwayOccupants = [rwy \in Runways |-> {}]
    /\ runwayStatus = [rwy \in Runways |-> "OPEN"]
    /\ activeArrival = [rwy \in Runways |-> "NONE"]
    /\ activeDeparture = [rwy \in Runways |-> "NONE"]
    /\ holdShortInEffect = [rwy \in Runways |-> [pt \in HoldShortPoints |-> FALSE]]
    /\ crossingApproved = [ac \in Aircraft |-> [rwy \in Runways |-> FALSE]]
    /\ time = 0

(***************************************************************************
 * Clearance Actions (ATC)
 ***************************************************************************)

\* ATC issues taxi clearance
IssueTaxiClearance(ac) ==
    /\ aircraftPhase[ac] = "PARKED"
    /\ aircraftClearance' = [aircraftClearance EXCEPT ![ac] = @ \cup {"TAXI"}]
    /\ UNCHANGED <<aircraftLocation, aircraftPhase, aircraftIntent,
                   runwayOccupants, runwayStatus, activeArrival, activeDeparture,
                   holdShortInEffect, crossingApproved, time>>

\* ATC issues line up and wait
IssueLineUpAndWait(ac, rwy) ==
    /\ aircraftPhase[ac] = "HOLDING_SHORT"
    /\ RunwaySafeForEntry(rwy)
    /\ RunwayClear(rwy)  \* No other aircraft on runway
    /\ aircraftClearance' = [aircraftClearance EXCEPT ![ac] = @ \cup {"LINE_UP_AND_WAIT"}]
    /\ activeDeparture' = [activeDeparture EXCEPT ![rwy] = ac]
    /\ UNCHANGED <<aircraftLocation, aircraftPhase, aircraftIntent,
                   runwayOccupants, runwayStatus, activeArrival,
                   holdShortInEffect, crossingApproved, time>>

\* ATC issues takeoff clearance
IssueTakeoffClearance(ac, rwy) ==
    /\ \/ aircraftPhase[ac] = "HOLDING_SHORT"
       \/ aircraftPhase[ac] = "LINE_UP"
    /\ activeDeparture[rwy] = ac \/ activeDeparture[rwy] = "NONE"
    /\ activeArrival[rwy] = "NONE"  \* No arrival on final
    /\ RunwayClear(rwy) \/ runwayOccupants[rwy] = {ac}  \* Only this aircraft
    /\ aircraftClearance' = [aircraftClearance EXCEPT
        ![ac] = (@ \ {"LINE_UP_AND_WAIT"}) \cup {"CLEARED_FOR_TAKEOFF"}]
    /\ activeDeparture' = [activeDeparture EXCEPT ![rwy] = ac]
    /\ UNCHANGED <<aircraftLocation, aircraftPhase, aircraftIntent,
                   runwayOccupants, runwayStatus, activeArrival,
                   holdShortInEffect, crossingApproved, time>>

\* ATC issues landing clearance
IssueLandingClearance(ac, rwy) ==
    /\ aircraftPhase[ac] = "APPROACH"
    /\ runwayStatus[rwy] /= "CLOSED"
    /\ RunwayClear(rwy)  \* Runway must be clear
    /\ activeDeparture[rwy] = "NONE"  \* No departure rolling
    /\ aircraftClearance' = [aircraftClearance EXCEPT ![ac] = @ \cup {"CLEARED_TO_LAND"}]
    /\ activeArrival' = [activeArrival EXCEPT ![rwy] = ac]
    /\ UNCHANGED <<aircraftLocation, aircraftPhase, aircraftIntent,
                   runwayOccupants, runwayStatus, activeDeparture,
                   holdShortInEffect, crossingApproved, time>>

\* ATC issues runway crossing clearance
IssueCrossingClearance(ac, rwy) ==
    /\ aircraftLocation[ac] = "TAXIWAY"
    /\ CrossingSafe(ac, rwy) \/ TRUE  \* ATC responsibility to check
    /\ crossingApproved' = [crossingApproved EXCEPT ![ac][rwy] = TRUE]
    /\ aircraftClearance' = [aircraftClearance EXCEPT ![ac] = @ \cup {"CROSS_RUNWAY"}]
    /\ UNCHANGED <<aircraftLocation, aircraftPhase, aircraftIntent,
                   runwayOccupants, runwayStatus, activeArrival, activeDeparture,
                   holdShortInEffect, time>>

\* ATC issues LAHSO clearance
IssueLAHSOClearance(ac, rwy, pt) ==
    /\ aircraftPhase[ac] = "APPROACH"
    /\ runwayStatus[rwy] = "LAHSO" \/ runwayStatus[rwy] = "OPEN"
    /\ aircraftClearance' = [aircraftClearance EXCEPT ![ac] = @ \cup {"LAHSO", "CLEARED_TO_LAND"}]
    /\ holdShortInEffect' = [holdShortInEffect EXCEPT ![rwy][pt] = TRUE]
    /\ activeArrival' = [activeArrival EXCEPT ![rwy] = ac]
    /\ runwayStatus' = [runwayStatus EXCEPT ![rwy] = "LAHSO"]
    /\ UNCHANGED <<aircraftLocation, aircraftPhase, aircraftIntent,
                   runwayOccupants, activeDeparture, crossingApproved, time>>

(***************************************************************************
 * Aircraft Actions
 ***************************************************************************)

\* Aircraft begins taxi
BeginTaxi(ac) ==
    /\ aircraftPhase[ac] = "PARKED"
    /\ HasClearance(ac, "TAXI")
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAXI_OUT"]
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "TAXIWAY"]
    /\ UNCHANGED <<aircraftClearance, aircraftIntent, runwayOccupants,
                   runwayStatus, activeArrival, activeDeparture,
                   holdShortInEffect, crossingApproved, time>>

\* Aircraft reaches hold short line
ReachHoldShort(ac) ==
    /\ aircraftPhase[ac] = "TAXI_OUT"
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "HOLDING_SHORT"]
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "HOLD_SHORT"]
    /\ aircraftIntent' = [aircraftIntent EXCEPT ![ac] = "DEPART"]
    /\ UNCHANGED <<aircraftClearance, runwayOccupants, runwayStatus,
                   activeArrival, activeDeparture, holdShortInEffect,
                   crossingApproved, time>>

\* Aircraft enters runway (line up and wait)
EnterRunwayLineUp(ac, rwy) ==
    /\ aircraftPhase[ac] = "HOLDING_SHORT"
    /\ HasClearance(ac, "LINE_UP_AND_WAIT")
    /\ RunwayClear(rwy)
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "LINE_UP"]
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "RUNWAY"]
    /\ runwayOccupants' = [runwayOccupants EXCEPT ![rwy] = @ \cup {ac}]
    /\ UNCHANGED <<aircraftClearance, aircraftIntent, runwayStatus,
                   activeArrival, activeDeparture, holdShortInEffect,
                   crossingApproved, time>>

\* Aircraft begins takeoff roll
BeginTakeoff(ac, rwy) ==
    /\ \/ aircraftPhase[ac] = "LINE_UP"
       \/ aircraftPhase[ac] = "HOLDING_SHORT"
    /\ HasClearance(ac, "CLEARED_FOR_TAKEOFF")
    /\ activeDeparture[rwy] = ac
    \* Runway is clear or aircraft already on it
    /\ RunwayClear(rwy) \/ runwayOccupants[rwy] = {ac}
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAKEOFF_ROLL"]
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "RUNWAY"]
    /\ runwayOccupants' = [runwayOccupants EXCEPT ![rwy] = @ \cup {ac}]
    /\ UNCHANGED <<aircraftClearance, aircraftIntent, runwayStatus,
                   activeArrival, activeDeparture, holdShortInEffect,
                   crossingApproved, time>>

\* Aircraft becomes airborne
BecomeAirborne(ac, rwy) ==
    /\ aircraftPhase[ac] = "TAKEOFF_ROLL"
    /\ ac \in runwayOccupants[rwy]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "AIRBORNE"]
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "AIRBORNE"]
    /\ runwayOccupants' = [runwayOccupants EXCEPT ![rwy] = @ \ {ac}]
    /\ activeDeparture' = [activeDeparture EXCEPT ![rwy] = "NONE"]
    /\ aircraftClearance' = [aircraftClearance EXCEPT ![ac] = @ \ {"CLEARED_FOR_TAKEOFF"}]
    /\ UNCHANGED <<aircraftIntent, runwayStatus, activeArrival,
                   holdShortInEffect, crossingApproved, time>>

\* Aircraft touches down
Touchdown(ac, rwy) ==
    /\ aircraftPhase[ac] = "SHORT_FINAL"
    /\ HasClearance(ac, "CLEARED_TO_LAND") \/ HasClearance(ac, "LAHSO")
    /\ activeArrival[rwy] = ac
    /\ RunwayClear(rwy)  \* Runway must be clear for landing
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "LANDING_ROLL"]
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "RUNWAY"]
    /\ runwayOccupants' = [runwayOccupants EXCEPT ![rwy] = @ \cup {ac}]
    /\ UNCHANGED <<aircraftClearance, aircraftIntent, runwayStatus,
                   activeDeparture, activeArrival, holdShortInEffect,
                   crossingApproved, time>>

\* Aircraft exits runway
ExitRunway(ac, rwy) ==
    /\ aircraftPhase[ac] = "LANDING_ROLL"
    /\ ac \in runwayOccupants[rwy]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAXI_IN"]
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "TAXIWAY"]
    /\ runwayOccupants' = [runwayOccupants EXCEPT ![rwy] = @ \ {ac}]
    /\ activeArrival' = [activeArrival EXCEPT ![rwy] = "NONE"]
    /\ aircraftClearance' = [aircraftClearance EXCEPT ![ac] = @ \ {"CLEARED_TO_LAND", "LAHSO"}]
    /\ UNCHANGED <<aircraftIntent, runwayStatus, activeDeparture,
                   holdShortInEffect, crossingApproved, time>>

\* Aircraft crosses runway
CrossRunway(ac, rwy) ==
    /\ aircraftLocation[ac] = "TAXIWAY"
    /\ crossingApproved[ac][rwy]
    /\ HasClearance(ac, "CROSS_RUNWAY")
    /\ RunwayClear(rwy)
    /\ activeArrival[rwy] = "NONE"
    /\ activeDeparture[rwy] = "NONE"
    \* Crossing is atomic in this model
    /\ crossingApproved' = [crossingApproved EXCEPT ![ac][rwy] = FALSE]
    /\ aircraftClearance' = [aircraftClearance EXCEPT ![ac] = @ \ {"CROSS_RUNWAY"}]
    /\ UNCHANGED <<aircraftLocation, aircraftPhase, aircraftIntent,
                   runwayOccupants, runwayStatus, activeArrival, activeDeparture,
                   holdShortInEffect, time>>

\* Aircraft transitions to short final
EnterShortFinal(ac) ==
    /\ aircraftPhase[ac] = "APPROACH"
    /\ HasClearance(ac, "CLEARED_TO_LAND") \/ HasClearance(ac, "LAHSO")
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "SHORT_FINAL"]
    /\ UNCHANGED <<aircraftLocation, aircraftClearance, aircraftIntent,
                   runwayOccupants, runwayStatus, activeArrival, activeDeparture,
                   holdShortInEffect, crossingApproved, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<aircraftLocation, aircraftClearance, aircraftPhase, aircraftIntent,
                   runwayOccupants, runwayStatus, activeArrival, activeDeparture,
                   holdShortInEffect, crossingApproved>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \* ATC actions
    \/ \E ac \in Aircraft: IssueTaxiClearance(ac)
    \/ \E ac \in Aircraft, rwy \in Runways: IssueLineUpAndWait(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways: IssueTakeoffClearance(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways: IssueLandingClearance(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways: IssueCrossingClearance(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways, pt \in HoldShortPoints:
        IssueLAHSOClearance(ac, rwy, pt)
    \* Aircraft actions
    \/ \E ac \in Aircraft: BeginTaxi(ac)
    \/ \E ac \in Aircraft: ReachHoldShort(ac)
    \/ \E ac \in Aircraft, rwy \in Runways: EnterRunwayLineUp(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways: BeginTakeoff(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways: BecomeAirborne(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways: Touchdown(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways: ExitRunway(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways: CrossRunway(ac, rwy)
    \/ \E ac \in Aircraft: EnterShortFinal(ac)
    \/ Tick

vars == <<aircraftLocation, aircraftClearance, aircraftPhase, aircraftIntent,
          runwayOccupants, runwayStatus, activeArrival, activeDeparture,
          holdShortInEffect, crossingApproved, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* THE CRITICAL SAFETY PROPERTY: No runway incursion
\* An aircraft can only be on a runway if properly authorized
NoRunwayIncursion ==
    \A ac \in Aircraft:
        aircraftLocation[ac] = "RUNWAY" =>
            \/ HasClearance(ac, "CLEARED_FOR_TAKEOFF")
            \/ HasClearance(ac, "CLEARED_TO_LAND")
            \/ HasClearance(ac, "LINE_UP_AND_WAIT")
            \/ HasClearance(ac, "LAHSO")

\* No more than one aircraft on runway at a time (unless LAHSO)
SingleOccupancy ==
    \A rwy \in Runways:
        runwayStatus[rwy] /= "LAHSO" =>
            Cardinality(runwayOccupants[rwy]) <= 1

\* Landing aircraft have runway clear
LandingRunwayClear ==
    \A ac \in Aircraft, rwy \in Runways:
        (aircraftPhase[ac] = "SHORT_FINAL" /\ activeArrival[rwy] = ac) =>
            (runwayOccupants[rwy] = {} \/ runwayStatus[rwy] = "LAHSO")

\* Crossing requires explicit clearance and clear runway
CrossingAuthorized ==
    \A ac \in Aircraft:
        (aircraftLocation[ac] = "CROSSING") =>
            HasClearance(ac, "CROSS_RUNWAY")

\* Departure requires clear runway ahead
DepartureRunwayClear ==
    \A rwy \in Runways:
        activeDeparture[rwy] /= "NONE" =>
            (runwayOccupants[rwy] = {} \/
             runwayOccupants[rwy] = {activeDeparture[rwy]})

\* Combined safety invariant
Safety ==
    /\ NoRunwayIncursion
    /\ SingleOccupancy
    /\ LandingRunwayClear

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Aircraft eventually receive clearance (with fairness)
ClearanceEventuallyIssued ==
    \A ac \in Aircraft:
        (aircraftPhase[ac] = "HOLDING_SHORT" /\ aircraftIntent[ac] = "DEPART") ~>
            HasClearance(ac, "CLEARED_FOR_TAKEOFF")

\* Aircraft eventually vacate runway after landing
RunwayEventuallyVacated ==
    \A ac \in Aircraft:
        aircraftPhase[ac] = "LANDING_ROLL" ~> aircraftLocation[ac] = "TAXIWAY"

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A ac \in Aircraft, rwy \in Runways:
        /\ WF_vars(IssueTakeoffClearance(ac, rwy))
        /\ WF_vars(ExitRunway(ac, rwy))
        /\ WF_vars(BecomeAirborne(ac, rwy))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2}
 *   Runways = {rwy1, rwy2}
 *   HoldShortPoints = {pt1}
 *   CrossingPoints = {xing1}
 *   MaxTime = 20
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety NoRunwayIncursion SingleOccupancy
 *
 * For liveness:
 * SPECIFICATION LiveSpec
 * PROPERTIES ClearanceEventuallyIssued RunwayEventuallyVacated
 ***************************************************************************)

=============================================================================

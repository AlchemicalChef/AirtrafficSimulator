------------------------- MODULE FlightPlanConstraints -------------------------
(***************************************************************************
 * FlightPlanConstraints - Formal specification of flight plan validation
 *
 * This module models flight plan structure and constraint verification:
 * - Route leg sequencing and connectivity
 * - Altitude constraints (AT, AT_OR_ABOVE, AT_OR_BELOW, BETWEEN)
 * - Speed constraints
 * - Flight rules requirements (IFR clearance)
 * - Procedure dependencies (SID -> enroute -> STAR -> approach)
 *
 * Correspondence: src/atcsim/entities/flight_plan.py
 *
 * Safety Properties:
 *   - ConstraintsSatisfied: Aircraft meets all constraints at waypoints
 *   - ValidRouteStructure: Route is continuous and well-formed
 *   - IFRClearanceRequired: IFR flights have clearance before departure
 *   - NoConflictingConstraints: Altitude constraints don't conflict
 *
 * Liveness Properties:
 *   - RouteEventuallyCompletes: Aircraft reaches destination
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Waypoints,          \* Set of waypoint identifiers
    Legs,               \* Set of leg numbers (1..N)
    FlightRules,        \* {IFR, VFR}
    ConstraintTypes,    \* {AT, AT_OR_ABOVE, AT_OR_BELOW, BETWEEN, NONE}
    MaxAltitude,        \* Maximum altitude (feet / 100)
    MaxSpeed,           \* Maximum speed (knots / 10)
    AltitudeTolerance,  \* Tolerance for constraint satisfaction (feet / 100)
    SpeedTolerance      \* Tolerance for speed constraints (knots / 10)

VARIABLES
    route,              \* route[leg] = waypoint for that leg
    altConstraints,     \* altConstraints[leg] = [type, alt1, alt2]
    speedConstraints,   \* speedConstraints[leg] = [type, speed]
    currentLeg,         \* Current leg index
    aircraftAltitude,   \* Current aircraft altitude
    aircraftSpeed,      \* Current aircraft speed
    flightRule,         \* Flight rules (IFR or VFR)
    hasIFRClearance,    \* Has IFR clearance been obtained
    hasSID,             \* SID assigned
    hasSTAR,            \* STAR assigned
    hasApproach,        \* Approach assigned
    status              \* Flight status: PREFLIGHT, ENROUTE, ARRIVED

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

AltConstraint == [type: ConstraintTypes, alt1: 0..MaxAltitude, alt2: 0..MaxAltitude]
SpdConstraint == [type: ConstraintTypes, speed: 0..MaxSpeed]
RouteType == [Legs -> Waypoints]
StatusType == {"PREFLIGHT", "DEPARTING", "ENROUTE", "ARRIVING", "ARRIVED"}

TypeOK ==
    /\ route \in [Legs -> Waypoints]
    /\ altConstraints \in [Legs -> AltConstraint]
    /\ speedConstraints \in [Legs -> SpdConstraint]
    /\ currentLeg \in Legs \cup {0}
    /\ aircraftAltitude \in 0..MaxAltitude
    /\ aircraftSpeed \in 0..MaxSpeed
    /\ flightRule \in FlightRules
    /\ hasIFRClearance \in BOOLEAN
    /\ hasSID \in BOOLEAN
    /\ hasSTAR \in BOOLEAN
    /\ hasApproach \in BOOLEAN
    /\ status \in StatusType

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Check if altitude satisfies a constraint
AltitudeSatisfies(alt, constraint) ==
    CASE constraint.type = "AT" ->
            /\ alt >= constraint.alt1 - AltitudeTolerance
            /\ alt <= constraint.alt1 + AltitudeTolerance
      [] constraint.type = "AT_OR_ABOVE" ->
            alt >= constraint.alt1 - AltitudeTolerance
      [] constraint.type = "AT_OR_BELOW" ->
            alt <= constraint.alt1 + AltitudeTolerance
      [] constraint.type = "BETWEEN" ->
            /\ alt >= constraint.alt2 - AltitudeTolerance
            /\ alt <= constraint.alt1 + AltitudeTolerance
      [] constraint.type = "NONE" -> TRUE
      [] OTHER -> TRUE

\* Check if speed satisfies a constraint
SpeedSatisfies(spd, constraint) ==
    CASE constraint.type = "AT" ->
            /\ spd >= constraint.speed - SpeedTolerance
            /\ spd <= constraint.speed + SpeedTolerance
      [] constraint.type = "AT_OR_ABOVE" ->
            spd >= constraint.speed - SpeedTolerance
      [] constraint.type = "AT_OR_BELOW" ->
            spd <= constraint.speed + SpeedTolerance
      [] constraint.type = "NONE" -> TRUE
      [] OTHER -> TRUE

\* Check if two altitude constraints can be simultaneously satisfied
ConstraintsCompatible(c1, c2) ==
    \* NONE constraints are always compatible
    IF c1.type = "NONE" \/ c2.type = "NONE" THEN TRUE
    \* Two AT constraints must have same altitude
    ELSE IF c1.type = "AT" /\ c2.type = "AT" THEN
        c1.alt1 = c2.alt1
    \* AT with AT_OR_ABOVE
    ELSE IF c1.type = "AT" /\ c2.type = "AT_OR_ABOVE" THEN
        c1.alt1 >= c2.alt1
    ELSE IF c1.type = "AT_OR_ABOVE" /\ c2.type = "AT" THEN
        c2.alt1 >= c1.alt1
    \* AT with AT_OR_BELOW
    ELSE IF c1.type = "AT" /\ c2.type = "AT_OR_BELOW" THEN
        c1.alt1 <= c2.alt1
    ELSE IF c1.type = "AT_OR_BELOW" /\ c2.type = "AT" THEN
        c2.alt1 <= c1.alt1
    \* AT_OR_ABOVE with AT_OR_BELOW
    ELSE IF c1.type = "AT_OR_ABOVE" /\ c2.type = "AT_OR_BELOW" THEN
        c1.alt1 <= c2.alt1  \* Floor <= Ceiling
    ELSE IF c1.type = "AT_OR_BELOW" /\ c2.type = "AT_OR_ABOVE" THEN
        c2.alt1 <= c1.alt1  \* Floor <= Ceiling
    \* Same type constraints
    ELSE IF c1.type = "AT_OR_ABOVE" /\ c2.type = "AT_OR_ABOVE" THEN
        TRUE  \* Can always satisfy max of both
    ELSE IF c1.type = "AT_OR_BELOW" /\ c2.type = "AT_OR_BELOW" THEN
        TRUE  \* Can always satisfy min of both
    ELSE TRUE

\* Number of legs in the route
MaxLeg == Cardinality(Legs)

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ route \in [Legs -> Waypoints]
    /\ altConstraints \in [Legs -> AltConstraint]
    /\ speedConstraints \in [Legs -> SpdConstraint]
    /\ currentLeg = 0  \* Not yet started
    /\ aircraftAltitude = 0  \* On ground
    /\ aircraftSpeed = 0
    /\ flightRule \in FlightRules
    /\ hasIFRClearance = FALSE
    /\ hasSID = FALSE
    /\ hasSTAR = FALSE
    /\ hasApproach = FALSE
    /\ status = "PREFLIGHT"

(***************************************************************************
 * Actions
 ***************************************************************************)

\* Obtain IFR clearance (required before IFR departure)
ObtainIFRClearance ==
    /\ status = "PREFLIGHT"
    /\ flightRule = "IFR"
    /\ ~hasIFRClearance
    /\ hasIFRClearance' = TRUE
    /\ UNCHANGED <<route, altConstraints, speedConstraints, currentLeg,
                   aircraftAltitude, aircraftSpeed, flightRule, hasSID,
                   hasSTAR, hasApproach, status>>

\* Receive SID assignment
ReceiveSID ==
    /\ status = "PREFLIGHT"
    /\ (flightRule = "IFR" => hasIFRClearance)  \* IFR needs clearance first
    /\ ~hasSID
    /\ hasSID' = TRUE
    /\ UNCHANGED <<route, altConstraints, speedConstraints, currentLeg,
                   aircraftAltitude, aircraftSpeed, flightRule, hasIFRClearance,
                   hasSTAR, hasApproach, status>>

\* Begin departure (start flying the route)
BeginDeparture ==
    /\ status = "PREFLIGHT"
    /\ (flightRule = "IFR" => hasIFRClearance)  \* IFR clearance required
    /\ currentLeg' = 1  \* Start at first leg
    /\ status' = "DEPARTING"
    /\ UNCHANGED <<route, altConstraints, speedConstraints, aircraftAltitude,
                   aircraftSpeed, flightRule, hasIFRClearance, hasSID,
                   hasSTAR, hasApproach>>

\* Aircraft reaches altitude/speed for current leg
UpdateAircraftState(newAlt, newSpd) ==
    /\ status \in {"DEPARTING", "ENROUTE", "ARRIVING"}
    /\ currentLeg > 0
    /\ newAlt \in 0..MaxAltitude
    /\ newSpd \in 0..MaxSpeed
    /\ aircraftAltitude' = newAlt
    /\ aircraftSpeed' = newSpd
    /\ UNCHANGED <<route, altConstraints, speedConstraints, currentLeg,
                   flightRule, hasIFRClearance, hasSID, hasSTAR, hasApproach, status>>

\* Advance to next waypoint (when constraints met)
AdvanceLeg ==
    /\ status \in {"DEPARTING", "ENROUTE", "ARRIVING"}
    /\ currentLeg > 0
    /\ currentLeg < MaxLeg
    \* Must satisfy current leg's constraints before advancing
    /\ AltitudeSatisfies(aircraftAltitude, altConstraints[currentLeg])
    /\ SpeedSatisfies(aircraftSpeed, speedConstraints[currentLeg])
    /\ currentLeg' = currentLeg + 1
    /\ status' = IF currentLeg + 1 = MaxLeg THEN "ARRIVING" ELSE "ENROUTE"
    /\ UNCHANGED <<route, altConstraints, speedConstraints, aircraftAltitude,
                   aircraftSpeed, flightRule, hasIFRClearance, hasSID,
                   hasSTAR, hasApproach>>

\* Receive STAR assignment (for arrival)
ReceiveSTAR ==
    /\ status = "ENROUTE"
    /\ ~hasSTAR
    /\ hasSTAR' = TRUE
    /\ UNCHANGED <<route, altConstraints, speedConstraints, currentLeg,
                   aircraftAltitude, aircraftSpeed, flightRule, hasIFRClearance,
                   hasSID, hasApproach, status>>

\* Receive approach clearance
ReceiveApproach ==
    /\ status \in {"ENROUTE", "ARRIVING"}
    /\ ~hasApproach
    /\ hasApproach' = TRUE
    /\ UNCHANGED <<route, altConstraints, speedConstraints, currentLeg,
                   aircraftAltitude, aircraftSpeed, flightRule, hasIFRClearance,
                   hasSID, hasSTAR, status>>

\* Complete the flight
ArriveAtDestination ==
    /\ status = "ARRIVING"
    /\ currentLeg = MaxLeg
    /\ hasApproach  \* Must have approach clearance to land
    \* Must satisfy final leg constraints
    /\ AltitudeSatisfies(aircraftAltitude, altConstraints[MaxLeg])
    /\ SpeedSatisfies(aircraftSpeed, speedConstraints[MaxLeg])
    /\ status' = "ARRIVED"
    /\ aircraftAltitude' = 0  \* On ground
    /\ aircraftSpeed' = 0
    /\ UNCHANGED <<route, altConstraints, speedConstraints, currentLeg,
                   flightRule, hasIFRClearance, hasSID, hasSTAR, hasApproach>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ ObtainIFRClearance
    \/ ReceiveSID
    \/ BeginDeparture
    \/ \E alt \in 0..MaxAltitude, spd \in 0..MaxSpeed:
        UpdateAircraftState(alt, spd)
    \/ AdvanceLeg
    \/ ReceiveSTAR
    \/ ReceiveApproach
    \/ ArriveAtDestination

vars == <<route, altConstraints, speedConstraints, currentLeg, aircraftAltitude,
          aircraftSpeed, flightRule, hasIFRClearance, hasSID, hasSTAR, hasApproach,
          status>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* IFR flights must have clearance before departing
IFRClearanceRequired ==
    (flightRule = "IFR" /\ status /= "PREFLIGHT") => hasIFRClearance

\* Aircraft must satisfy constraints at each waypoint before advancing
ConstraintsSatisfiedBeforeAdvance ==
    (status \in {"DEPARTING", "ENROUTE", "ARRIVING"} /\ currentLeg > 0) =>
        /\ AltitudeSatisfies(aircraftAltitude, altConstraints[currentLeg])
        /\ SpeedSatisfies(aircraftSpeed, speedConstraints[currentLeg])

\* Route leg sequence must be monotonically increasing
ValidLegSequence ==
    (status /= "PREFLIGHT" /\ status /= "ARRIVED") =>
        (currentLeg >= 1 /\ currentLeg <= MaxLeg)

\* Cannot arrive without approach clearance
ApproachRequiredForArrival ==
    status = "ARRIVED" => hasApproach

\* No conflicting altitude constraints in the route
\* (Adjacent legs should have compatible constraints for continuous flight)
NoConflictingConstraints ==
    \A l1, l2 \in Legs:
        (l2 = l1 + 1) => ConstraintsCompatible(altConstraints[l1], altConstraints[l2])

\* Combined safety invariant
Safety ==
    /\ IFRClearanceRequired
    /\ ValidLegSequence
    /\ ApproachRequiredForArrival

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Flight eventually completes (requires fairness)
RouteEventuallyCompletes ==
    status /= "ARRIVED" ~> status = "ARRIVED"

\* IFR flights eventually get clearance
IFREventuallyCleared ==
    (flightRule = "IFR" /\ ~hasIFRClearance) ~> hasIFRClearance

\* Aircraft eventually advances through each leg
LegsEventuallyAdvance ==
    \A l \in 1..(MaxLeg-1):
        currentLeg = l ~> currentLeg > l

(***************************************************************************
 * Constraint Validation Helpers
 ***************************************************************************)

\* Check if a route's constraints are all satisfiable
RouteConstraintsSatisfiable ==
    \* There exists an altitude profile that satisfies all constraints
    \E altProfile \in [Legs -> 0..MaxAltitude]:
        \A l \in Legs:
            AltitudeSatisfies(altProfile[l], altConstraints[l])

\* Check for altitude conflicts between adjacent legs
\* (e.g., Leg 1 says "AT 100" and Leg 2 says "AT 200" with no transition possible)
AdjacentConstraintsValid ==
    \A l \in 1..(MaxLeg-1):
        LET c1 == altConstraints[l]
            c2 == altConstraints[l+1]
        IN ConstraintsCompatible(c1, c2)

(***************************************************************************
 * Flight Progress Tracking
 ***************************************************************************)

\* Current progress as percentage
FlightProgress ==
    IF status = "ARRIVED" THEN 100
    ELSE IF status = "PREFLIGHT" THEN 0
    ELSE (currentLeg * 100) \div MaxLeg

\* Remaining legs to destination
RemainingLegs ==
    IF status = "ARRIVED" THEN 0
    ELSE MaxLeg - currentLeg

(***************************************************************************
 * Fairness Specification
 ***************************************************************************)

\* Weak fairness ensures actions are eventually taken if continuously enabled
Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(ObtainIFRClearance)
    /\ WF_vars(BeginDeparture)
    /\ WF_vars(AdvanceLeg)
    /\ WF_vars(ArriveAtDestination)

\* Full specification with liveness
LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Waypoints = {w1, w2, w3, w4, w5}
 *   Legs = {1, 2, 3, 4, 5}
 *   FlightRules = {"IFR", "VFR"}
 *   ConstraintTypes = {"AT", "AT_OR_ABOVE", "AT_OR_BELOW", "BETWEEN", "NONE"}
 *   MaxAltitude = 40  \* 4000 ft abstracted
 *   MaxSpeed = 35     \* 350 kt abstracted
 *   AltitudeTolerance = 1
 *   SpeedTolerance = 1
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety
 * PROPERTIES RouteEventuallyCompletes (with Fairness)
 ***************************************************************************)

=============================================================================

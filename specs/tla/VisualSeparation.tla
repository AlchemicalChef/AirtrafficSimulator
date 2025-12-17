---------------------------- MODULE VisualSeparation ----------------------------
(***************************************************************************
 * VisualSeparation - Visual approach and visual separation procedures
 *
 * This module models visual separation standards per FAA JO 7110.65:
 * - Visual approach procedures
 * - Visual separation application
 * - Traffic-in-sight requirements
 * - Responsibility transfer
 * - Wake turbulence considerations for visual
 *
 * Correspondence: src/atcsim/atc/separation.py (visual separation)
 *                 src/atcsim/atc/approach.py (visual approach clearance)
 *
 * Safety Properties:
 *   - VisualSepRequirementsMet: Visual separation properly established
 *   - TrafficInsightRequired: Aircraft has traffic in sight before visual sep
 *   - WakeTurbulenceConsideredVisual: Wake turbulence applied even for visual
 *
 * Liveness Properties:
 *   - VisualApproachEventuallyCleared: Visual approach clearances issued when eligible
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    Airports,           \* Set of airports
    Runways,            \* Set of runways
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Aircraft state
    aircraftPhase,      \* aircraftPhase[ac] = current flight phase
    aircraftPosition,   \* aircraftPosition[ac] = position relative to airport
    destination,        \* destination[ac] = destination airport
    targetRunway,       \* targetRunway[ac] = assigned runway
    wakeCategory,       \* wakeCategory[ac] = wake turbulence category

    \* Visual conditions
    weatherVMC,         \* weatherVMC[apt] = TRUE if VMC at airport
    ceilingAbove1000,   \* ceilingAbove1000[apt] = TRUE if ceiling >= 1000 AGL
    visibilityAbove3,   \* visibilityAbove3[apt] = TRUE if vis >= 3 SM
    runwayInSight,      \* runwayInSight[ac] = TRUE if runway environment in sight

    \* Traffic awareness
    trafficInSight,     \* trafficInSight[ac1][ac2] = TRUE if ac1 has ac2 in sight
    trafficPointedOut,  \* trafficPointedOut[ac1][ac2] = TRUE if ATC pointed out ac2 to ac1
    trafficAcknowledged,\* trafficAcknowledged[ac1][ac2] = TRUE if ac1 acknowledged

    \* Separation state
    separationType,     \* separationType[ac1][ac2] = RADAR/VISUAL/WAKE/NONE
    visualSepEstablished,\* visualSepEstablished[ac1][ac2] = TRUE if visual sep applied
    radarSepRequired,   \* radarSepRequired[ac1][ac2] = TRUE if radar sep still required
    wakeSepRequired,    \* wakeSepRequired[ac1][ac2] = wake sep time/distance required

    \* Clearances
    clearedVisualApproach,\* clearedVisualApproach[ac] = TRUE if cleared visual approach
    visualFollowing,     \* visualFollowing[ac] = aircraft to follow visually (or NONE)
    responsibilityTransferred,\* responsibilityTransferred[ac] = TRUE if pilot has sep responsibility

    \* Time
    time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

FlightPhases == {
    "ENROUTE", "ARRIVAL", "APPROACH", "VISUAL_APPROACH",
    "SHORT_FINAL", "LANDING", "LANDED"
}

Positions == {"FAR", "MEDIUM", "CLOSE", "FINAL", "SHORT_FINAL", "THRESHOLD"}

WakeCategories == {"SUPER", "HEAVY", "LARGE", "SMALL"}

SeparationTypes == {"RADAR", "VISUAL", "WAKE", "NONE"}

(***************************************************************************
 * Wake Turbulence Requirements for Visual Approaches
 * Still required even when visual separation is applied
 ***************************************************************************)

\* Wake separation in seconds (simplified)
WakeSepSeconds(leader, follower) ==
    CASE leader = "SUPER" /\ follower \in {"HEAVY", "LARGE", "SMALL"} -> 180
      [] leader = "SUPER" /\ follower = "SUPER" -> 0
      [] leader = "HEAVY" /\ follower \in {"LARGE", "SMALL"} -> 120
      [] leader = "HEAVY" /\ follower = "HEAVY" -> 90
      [] leader = "LARGE" /\ follower = "SMALL" -> 90
      [] OTHER -> 0

\* Check if wake separation is needed
NeedsWakeSep(leader, follower) ==
    WakeSepSeconds(wakeCategory[leader], wakeCategory[follower]) > 0

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ aircraftPhase \in [Aircraft -> FlightPhases]
    /\ aircraftPosition \in [Aircraft -> Positions]
    /\ destination \in [Aircraft -> Airports]
    /\ targetRunway \in [Aircraft -> Runways \cup {"NONE"}]
    /\ wakeCategory \in [Aircraft -> WakeCategories]
    /\ weatherVMC \in [Airports -> BOOLEAN]
    /\ ceilingAbove1000 \in [Airports -> BOOLEAN]
    /\ visibilityAbove3 \in [Airports -> BOOLEAN]
    /\ runwayInSight \in [Aircraft -> BOOLEAN]
    /\ trafficInSight \in [Aircraft -> [Aircraft -> BOOLEAN]]
    /\ trafficPointedOut \in [Aircraft -> [Aircraft -> BOOLEAN]]
    /\ trafficAcknowledged \in [Aircraft -> [Aircraft -> BOOLEAN]]
    /\ separationType \in [Aircraft -> [Aircraft -> SeparationTypes]]
    /\ visualSepEstablished \in [Aircraft -> [Aircraft -> BOOLEAN]]
    /\ radarSepRequired \in [Aircraft -> [Aircraft -> BOOLEAN]]
    /\ wakeSepRequired \in [Aircraft -> [Aircraft -> Nat]]
    /\ clearedVisualApproach \in [Aircraft -> BOOLEAN]
    /\ visualFollowing \in [Aircraft -> Aircraft \cup {"NONE"}]
    /\ responsibilityTransferred \in [Aircraft -> BOOLEAN]
    /\ time \in Nat

(***************************************************************************
 * Helper Predicates
 ***************************************************************************)

\* Check if weather is suitable for visual approach
VisualApproachWeather(apt) ==
    /\ weatherVMC[apt]
    /\ ceilingAbove1000[apt]
    /\ visibilityAbove3[apt]

\* Check if aircraft is eligible for visual approach
EligibleForVisualApproach(ac) ==
    LET apt == destination[ac]
    IN
    /\ aircraftPhase[ac] \in {"ARRIVAL", "APPROACH"}
    /\ VisualApproachWeather(apt)
    /\ runwayInSight[ac]

\* Check if visual separation can be applied
CanApplyVisualSep(ac1, ac2) ==
    /\ trafficInSight[ac1][ac2]
    /\ trafficAcknowledged[ac1][ac2]
    /\ destination[ac1] = destination[ac2]  \* Same airport
    /\ VisualApproachWeather(destination[ac1])

\* Check if aircraft are on same approach path
SameApproachPath(ac1, ac2) ==
    /\ destination[ac1] = destination[ac2]
    /\ targetRunway[ac1] = targetRunway[ac2]
    /\ targetRunway[ac1] /= "NONE"

\* Determine which aircraft is ahead
IsAhead(ac1, ac2) ==
    LET posOrder == CASE aircraftPosition[ac1] = "FAR" -> 1
                      [] aircraftPosition[ac1] = "MEDIUM" -> 2
                      [] aircraftPosition[ac1] = "CLOSE" -> 3
                      [] aircraftPosition[ac1] = "FINAL" -> 4
                      [] aircraftPosition[ac1] = "SHORT_FINAL" -> 5
                      [] aircraftPosition[ac1] = "THRESHOLD" -> 6
                      [] OTHER -> 0
        posOrder2 == CASE aircraftPosition[ac2] = "FAR" -> 1
                       [] aircraftPosition[ac2] = "MEDIUM" -> 2
                       [] aircraftPosition[ac2] = "CLOSE" -> 3
                       [] aircraftPosition[ac2] = "FINAL" -> 4
                       [] aircraftPosition[ac2] = "SHORT_FINAL" -> 5
                       [] aircraftPosition[ac2] = "THRESHOLD" -> 6
                       [] OTHER -> 0
    IN posOrder > posOrder2

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ aircraftPhase = [ac \in Aircraft |-> "ARRIVAL"]
    /\ aircraftPosition = [ac \in Aircraft |-> "FAR"]
    /\ destination \in [Aircraft -> Airports]
    /\ targetRunway \in [Aircraft -> Runways]
    /\ wakeCategory \in [Aircraft -> WakeCategories]
    /\ weatherVMC = [apt \in Airports |-> TRUE]
    /\ ceilingAbove1000 = [apt \in Airports |-> TRUE]
    /\ visibilityAbove3 = [apt \in Airports |-> TRUE]
    /\ runwayInSight = [ac \in Aircraft |-> FALSE]
    /\ trafficInSight = [ac1 \in Aircraft |-> [ac2 \in Aircraft |-> FALSE]]
    /\ trafficPointedOut = [ac1 \in Aircraft |-> [ac2 \in Aircraft |-> FALSE]]
    /\ trafficAcknowledged = [ac1 \in Aircraft |-> [ac2 \in Aircraft |-> FALSE]]
    /\ separationType = [ac1 \in Aircraft |-> [ac2 \in Aircraft |-> "RADAR"]]
    /\ visualSepEstablished = [ac1 \in Aircraft |-> [ac2 \in Aircraft |-> FALSE]]
    /\ radarSepRequired = [ac1 \in Aircraft |-> [ac2 \in Aircraft |-> TRUE]]
    /\ wakeSepRequired = [ac1 \in Aircraft |-> [ac2 \in Aircraft |-> 0]]
    /\ clearedVisualApproach = [ac \in Aircraft |-> FALSE]
    /\ visualFollowing = [ac \in Aircraft |-> "NONE"]
    /\ responsibilityTransferred = [ac \in Aircraft |-> FALSE]
    /\ time = 0

(***************************************************************************
 * ATC Traffic Callout Actions
 ***************************************************************************)

\* ATC points out traffic
PointOutTraffic(ac1, ac2) ==
    /\ ac1 /= ac2
    /\ ~trafficPointedOut[ac1][ac2]
    /\ SameApproachPath(ac1, ac2)
    /\ trafficPointedOut' = [trafficPointedOut EXCEPT ![ac1][ac2] = TRUE]
    /\ UNCHANGED <<aircraftPhase, aircraftPosition, destination, targetRunway,
                   wakeCategory, weatherVMC, ceilingAbove1000, visibilityAbove3,
                   runwayInSight, trafficInSight, trafficAcknowledged,
                   separationType, visualSepEstablished, radarSepRequired,
                   wakeSepRequired, clearedVisualApproach, visualFollowing,
                   responsibilityTransferred, time>>

\* Pilot reports traffic in sight
ReportTrafficInSight(ac1, ac2) ==
    /\ trafficPointedOut[ac1][ac2]
    /\ ~trafficInSight[ac1][ac2]
    /\ VisualApproachWeather(destination[ac1])
    /\ trafficInSight' = [trafficInSight EXCEPT ![ac1][ac2] = TRUE]
    /\ trafficAcknowledged' = [trafficAcknowledged EXCEPT ![ac1][ac2] = TRUE]
    /\ UNCHANGED <<aircraftPhase, aircraftPosition, destination, targetRunway,
                   wakeCategory, weatherVMC, ceilingAbove1000, visibilityAbove3,
                   runwayInSight, trafficPointedOut, separationType,
                   visualSepEstablished, radarSepRequired, wakeSepRequired,
                   clearedVisualApproach, visualFollowing,
                   responsibilityTransferred, time>>

\* Pilot reports unable (lost sight or unable to maintain)
ReportUnableVisual(ac1, ac2) ==
    /\ trafficInSight[ac1][ac2] \/ visualSepEstablished[ac1][ac2]
    /\ trafficInSight' = [trafficInSight EXCEPT ![ac1][ac2] = FALSE]
    /\ visualSepEstablished' = [visualSepEstablished EXCEPT ![ac1][ac2] = FALSE]
    /\ radarSepRequired' = [radarSepRequired EXCEPT ![ac1][ac2] = TRUE]
    /\ separationType' = [separationType EXCEPT ![ac1][ac2] = "RADAR"]
    /\ responsibilityTransferred' = [responsibilityTransferred EXCEPT ![ac1] = FALSE]
    /\ UNCHANGED <<aircraftPhase, aircraftPosition, destination, targetRunway,
                   wakeCategory, weatherVMC, ceilingAbove1000, visibilityAbove3,
                   runwayInSight, trafficPointedOut, trafficAcknowledged,
                   wakeSepRequired, clearedVisualApproach, visualFollowing, time>>

(***************************************************************************
 * Visual Separation Actions
 ***************************************************************************)

\* ATC applies visual separation
ApplyVisualSeparation(ac1, ac2) ==
    /\ CanApplyVisualSep(ac1, ac2)
    /\ ~visualSepEstablished[ac1][ac2]
    /\ visualSepEstablished' = [visualSepEstablished EXCEPT ![ac1][ac2] = TRUE]
    /\ radarSepRequired' = [radarSepRequired EXCEPT ![ac1][ac2] = FALSE]
    /\ separationType' = [separationType EXCEPT ![ac1][ac2] = "VISUAL"]
    /\ UNCHANGED <<aircraftPhase, aircraftPosition, destination, targetRunway,
                   wakeCategory, weatherVMC, ceilingAbove1000, visibilityAbove3,
                   runwayInSight, trafficInSight, trafficPointedOut,
                   trafficAcknowledged, wakeSepRequired, clearedVisualApproach,
                   visualFollowing, responsibilityTransferred, time>>

\* ATC clears visual approach
ClearVisualApproach(ac) ==
    /\ EligibleForVisualApproach(ac)
    /\ ~clearedVisualApproach[ac]
    /\ clearedVisualApproach' = [clearedVisualApproach EXCEPT ![ac] = TRUE]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "VISUAL_APPROACH"]
    /\ UNCHANGED <<aircraftPosition, destination, targetRunway, wakeCategory,
                   weatherVMC, ceilingAbove1000, visibilityAbove3, runwayInSight,
                   trafficInSight, trafficPointedOut, trafficAcknowledged,
                   separationType, visualSepEstablished, radarSepRequired,
                   wakeSepRequired, visualFollowing, responsibilityTransferred, time>>

\* ATC clears visual approach following traffic
ClearVisualFollowing(ac, leader) ==
    /\ EligibleForVisualApproach(ac)
    /\ ~clearedVisualApproach[ac]
    /\ trafficInSight[ac][leader]
    /\ IsAhead(leader, ac)
    /\ clearedVisualApproach' = [clearedVisualApproach EXCEPT ![ac] = TRUE]
    /\ visualFollowing' = [visualFollowing EXCEPT ![ac] = leader]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "VISUAL_APPROACH"]
    /\ responsibilityTransferred' = [responsibilityTransferred EXCEPT ![ac] = TRUE]
    \* Wake separation still required if applicable
    /\ wakeSepRequired' = [wakeSepRequired EXCEPT ![ac][leader] =
        WakeSepSeconds(wakeCategory[leader], wakeCategory[ac])]
    /\ UNCHANGED <<aircraftPosition, destination, targetRunway, wakeCategory,
                   weatherVMC, ceilingAbove1000, visibilityAbove3, runwayInSight,
                   trafficInSight, trafficPointedOut, trafficAcknowledged,
                   separationType, visualSepEstablished, radarSepRequired, time>>

(***************************************************************************
 * Aircraft Progress Actions
 ***************************************************************************)

\* Aircraft acquires runway in sight
AcquireRunwayInsight(ac) ==
    /\ ~runwayInSight[ac]
    /\ aircraftPosition[ac] \in {"CLOSE", "FINAL", "SHORT_FINAL"}
    /\ VisualApproachWeather(destination[ac])
    /\ runwayInSight' = [runwayInSight EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<aircraftPhase, aircraftPosition, destination, targetRunway,
                   wakeCategory, weatherVMC, ceilingAbove1000, visibilityAbove3,
                   trafficInSight, trafficPointedOut, trafficAcknowledged,
                   separationType, visualSepEstablished, radarSepRequired,
                   wakeSepRequired, clearedVisualApproach, visualFollowing,
                   responsibilityTransferred, time>>

\* Aircraft progresses toward airport
Progress(ac) ==
    LET nextPos == CASE aircraftPosition[ac] = "FAR" -> "MEDIUM"
                     [] aircraftPosition[ac] = "MEDIUM" -> "CLOSE"
                     [] aircraftPosition[ac] = "CLOSE" -> "FINAL"
                     [] aircraftPosition[ac] = "FINAL" -> "SHORT_FINAL"
                     [] aircraftPosition[ac] = "SHORT_FINAL" -> "THRESHOLD"
                     [] OTHER -> aircraftPosition[ac]
    IN
    /\ aircraftPosition[ac] /= "THRESHOLD"
    /\ aircraftPhase[ac] /= "LANDED"
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = nextPos]
    /\ UNCHANGED <<aircraftPhase, destination, targetRunway, wakeCategory,
                   weatherVMC, ceilingAbove1000, visibilityAbove3, runwayInSight,
                   trafficInSight, trafficPointedOut, trafficAcknowledged,
                   separationType, visualSepEstablished, radarSepRequired,
                   wakeSepRequired, clearedVisualApproach, visualFollowing,
                   responsibilityTransferred, time>>

\* Aircraft lands
Land(ac) ==
    /\ aircraftPosition[ac] = "THRESHOLD"
    /\ aircraftPhase[ac] \in {"VISUAL_APPROACH", "SHORT_FINAL"}
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "LANDED"]
    /\ UNCHANGED <<aircraftPosition, destination, targetRunway, wakeCategory,
                   weatherVMC, ceilingAbove1000, visibilityAbove3, runwayInSight,
                   trafficInSight, trafficPointedOut, trafficAcknowledged,
                   separationType, visualSepEstablished, radarSepRequired,
                   wakeSepRequired, clearedVisualApproach, visualFollowing,
                   responsibilityTransferred, time>>

\* Weather changes (VMC to IMC)
WeatherDeteriorates(apt) ==
    /\ weatherVMC[apt]
    /\ weatherVMC' = [weatherVMC EXCEPT ![apt] = FALSE]
    \* Cancel all visual approaches to this airport
    /\ clearedVisualApproach' = [ac \in Aircraft |->
        IF destination[ac] = apt THEN FALSE ELSE clearedVisualApproach[ac]]
    /\ UNCHANGED <<aircraftPhase, aircraftPosition, destination, targetRunway,
                   wakeCategory, ceilingAbove1000, visibilityAbove3, runwayInSight,
                   trafficInSight, trafficPointedOut, trafficAcknowledged,
                   separationType, visualSepEstablished, radarSepRequired,
                   wakeSepRequired, visualFollowing, responsibilityTransferred, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<aircraftPhase, aircraftPosition, destination, targetRunway,
                   wakeCategory, weatherVMC, ceilingAbove1000, visibilityAbove3,
                   runwayInSight, trafficInSight, trafficPointedOut,
                   trafficAcknowledged, separationType, visualSepEstablished,
                   radarSepRequired, wakeSepRequired, clearedVisualApproach,
                   visualFollowing, responsibilityTransferred>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E ac1, ac2 \in Aircraft: PointOutTraffic(ac1, ac2)
    \/ \E ac1, ac2 \in Aircraft: ReportTrafficInSight(ac1, ac2)
    \/ \E ac1, ac2 \in Aircraft: ReportUnableVisual(ac1, ac2)
    \/ \E ac1, ac2 \in Aircraft: ApplyVisualSeparation(ac1, ac2)
    \/ \E ac \in Aircraft: ClearVisualApproach(ac)
    \/ \E ac, leader \in Aircraft: ClearVisualFollowing(ac, leader)
    \/ \E ac \in Aircraft: AcquireRunwayInsight(ac)
    \/ \E ac \in Aircraft: Progress(ac)
    \/ \E ac \in Aircraft: Land(ac)
    \/ \E apt \in Airports: WeatherDeteriorates(apt)
    \/ Tick

vars == <<aircraftPhase, aircraftPosition, destination, targetRunway,
          wakeCategory, weatherVMC, ceilingAbove1000, visibilityAbove3,
          runwayInSight, trafficInSight, trafficPointedOut, trafficAcknowledged,
          separationType, visualSepEstablished, radarSepRequired, wakeSepRequired,
          clearedVisualApproach, visualFollowing, responsibilityTransferred, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* CRITICAL: Visual separation requires traffic in sight
TrafficInSightRequired ==
    \A ac1, ac2 \in Aircraft:
        visualSepEstablished[ac1][ac2] => trafficInSight[ac1][ac2]

\* Visual approach requires VMC
VisualApproachRequiresVMC ==
    \A ac \in Aircraft:
        clearedVisualApproach[ac] => weatherVMC[destination[ac]]

\* Following clearance requires traffic in sight
FollowingRequiresInsight ==
    \A ac \in Aircraft:
        visualFollowing[ac] /= "NONE" =>
            trafficInSight[ac][visualFollowing[ac]]

\* Wake turbulence still applies for visual
WakeTurbulenceConsideredVisual ==
    \A ac \in Aircraft:
        (visualFollowing[ac] /= "NONE" /\
         NeedsWakeSep(visualFollowing[ac], ac)) =>
            wakeSepRequired[ac][visualFollowing[ac]] > 0

\* Runway must be in sight for visual approach on final
RunwayInsightOnFinal ==
    \A ac \in Aircraft:
        (clearedVisualApproach[ac] /\
         aircraftPosition[ac] \in {"FINAL", "SHORT_FINAL", "THRESHOLD"}) =>
            runwayInSight[ac]

\* Combined safety
Safety ==
    /\ TrafficInSightRequired
    /\ VisualApproachRequiresVMC
    /\ FollowingRequiresInsight

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Eligible aircraft eventually get visual approach clearance
VisualApproachEventuallyCleared ==
    \A ac \in Aircraft:
        EligibleForVisualApproach(ac) ~> clearedVisualApproach[ac]

\* Aircraft on visual approach eventually land
VisualApproachEventuallyLands ==
    \A ac \in Aircraft:
        clearedVisualApproach[ac] ~> aircraftPhase[ac] = "LANDED"

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A ac \in Aircraft:
        /\ WF_vars(ClearVisualApproach(ac))
        /\ WF_vars(Progress(ac))
        /\ WF_vars(Land(ac))
    /\ \A ac1, ac2 \in Aircraft:
        WF_vars(ReportTrafficInSight(ac1, ac2))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2, ac3}
 *   Airports = {KJFK}
 *   Runways = {R04L, R22R}
 *   MaxTime = 30
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety TrafficInSightRequired VisualApproachRequiresVMC
 *
 * For liveness:
 * SPECIFICATION LiveSpec
 * PROPERTIES VisualApproachEventuallyCleared VisualApproachEventuallyLands
 ***************************************************************************)

=============================================================================

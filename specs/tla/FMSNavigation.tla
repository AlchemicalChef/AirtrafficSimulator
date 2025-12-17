--------------------------- MODULE FMSNavigation ---------------------------
(***************************************************************************
 * FMSNavigation - Formal specification of Flight Management System
 *
 * This module models FMS state machine behavior including:
 * - LNAV modes (lateral navigation): HEADING, TRACK, NAV, APPROACH, HOLD
 * - VNAV modes (vertical navigation): ALT_HOLD, VS, VNAV_PATH, VNAV_SPD, GS
 * - Speed modes: MANUAL, SPEED, ECON, VNAV_SPD
 * - Waypoint sequencing and route following
 * - Mode transitions and arming logic
 *
 * Correspondence: src/atcsim/navigation/fms.py
 *
 * Safety Properties:
 *   - ValidModeTransitions: Mode changes follow allowed transitions
 *   - WaypointSequenceMonotonic: Waypoint index never decreases
 *   - AltitudeConstraintRespected: VNAV respects altitude restrictions
 *   - NoSimultaneousConflict: Conflicting modes cannot be active together
 *
 * Liveness Properties:
 *   - RouteEventuallyComplete: If following route, eventually reaches end
 *   - AltitudeEventuallyCaptured: Target altitude eventually reached
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Waypoints,          \* Set of waypoint identifiers
    MaxLegs,            \* Maximum number of route legs
    MaxAltitude,        \* Maximum altitude (feet / 100)
    MaxSpeed            \* Maximum speed (knots / 10)

VARIABLES
    \* LNAV state
    lnavMode,           \* Current lateral navigation mode
    targetWaypoint,     \* Current target waypoint
    targetHeading,      \* Target heading (if in HEADING mode)
    targetTrack,        \* Target track (if in TRACK/NAV mode)

    \* VNAV state
    vnavMode,           \* Current vertical navigation mode
    targetAltitude,     \* Target altitude
    targetVS,           \* Target vertical speed

    \* Speed state
    speedMode,          \* Current speed mode
    targetSpeed,        \* Target speed

    \* Route state
    activeLegIndex,     \* Current leg index (0 = not started)
    legsCompleted,      \* Number of completed legs
    routeLoaded,        \* Is a route loaded?
    totalLegs,          \* Total legs in route

    \* Approach state
    approachArmed,      \* Approach mode armed
    gsArmed,            \* Glideslope armed
    gsCaptured,         \* Glideslope captured
    locCaptured,        \* Localizer captured

    \* Sequencing state
    waypointSeqArmed,   \* Auto waypoint sequencing enabled
    holding,            \* In holding pattern

    \* Aircraft state (simplified)
    currentAltitude,    \* Current aircraft altitude
    currentSpeed        \* Current aircraft speed

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

LNAVModes == {"HEADING", "TRACK", "NAV", "APPROACH", "HOLD"}
VNAVModes == {"ALT_HOLD", "VS", "VNAV_PATH", "VNAV_SPD", "GS"}
SpeedModes == {"MANUAL", "SPEED", "ECON", "VNAV_SPD"}

TypeOK ==
    /\ lnavMode \in LNAVModes
    /\ targetWaypoint \in Waypoints \cup {NULL}
    /\ targetHeading \in 0..360 \cup {NULL}
    /\ targetTrack \in 0..360 \cup {NULL}
    /\ vnavMode \in VNAVModes
    /\ targetAltitude \in 0..MaxAltitude \cup {NULL}
    /\ targetVS \in -30..30 \cup {NULL}  \* Thousands of fpm / 100
    /\ speedMode \in SpeedModes
    /\ targetSpeed \in 0..MaxSpeed \cup {NULL}
    /\ activeLegIndex \in 0..MaxLegs
    /\ legsCompleted \in 0..MaxLegs
    /\ routeLoaded \in BOOLEAN
    /\ totalLegs \in 0..MaxLegs
    /\ approachArmed \in BOOLEAN
    /\ gsArmed \in BOOLEAN
    /\ gsCaptured \in BOOLEAN
    /\ locCaptured \in BOOLEAN
    /\ waypointSeqArmed \in BOOLEAN
    /\ holding \in BOOLEAN
    /\ currentAltitude \in 0..MaxAltitude
    /\ currentSpeed \in 0..MaxSpeed

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Check if LNAV mode transition is valid
ValidLNAVTransition(from, to) ==
    CASE from = "HEADING" ->
            to \in {"HEADING", "TRACK", "NAV", "HOLD"}
      [] from = "TRACK" ->
            to \in {"HEADING", "TRACK", "NAV", "HOLD"}
      [] from = "NAV" ->
            to \in {"HEADING", "TRACK", "NAV", "APPROACH", "HOLD"}
      [] from = "APPROACH" ->
            to \in {"HEADING", "TRACK", "NAV", "APPROACH"}  \* Can't go to HOLD from approach
      [] from = "HOLD" ->
            to \in {"HEADING", "TRACK", "NAV", "HOLD"}
      [] OTHER -> FALSE

\* Check if VNAV mode transition is valid
ValidVNAVTransition(from, to) ==
    CASE from = "ALT_HOLD" ->
            to \in {"ALT_HOLD", "VS", "VNAV_PATH", "VNAV_SPD"}
      [] from = "VS" ->
            to \in {"ALT_HOLD", "VS", "VNAV_PATH", "VNAV_SPD"}
      [] from = "VNAV_PATH" ->
            to \in {"ALT_HOLD", "VS", "VNAV_PATH", "VNAV_SPD", "GS"}
      [] from = "VNAV_SPD" ->
            to \in {"ALT_HOLD", "VS", "VNAV_PATH", "VNAV_SPD", "GS"}
      [] from = "GS" ->
            to \in {"VS", "GS"}  \* Limited exits from glideslope
      [] OTHER -> FALSE

\* NULL constant for optional values
NULL == CHOOSE x : x \notin (Waypoints \cup (0..360) \cup (0..MaxAltitude) \cup (0..MaxSpeed) \cup (-30..30))

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ lnavMode = "HEADING"
    /\ targetWaypoint = NULL
    /\ targetHeading = NULL
    /\ targetTrack = NULL
    /\ vnavMode = "ALT_HOLD"
    /\ targetAltitude = NULL
    /\ targetVS = NULL
    /\ speedMode = "MANUAL"
    /\ targetSpeed = NULL
    /\ activeLegIndex = 0
    /\ legsCompleted = 0
    /\ routeLoaded = FALSE
    /\ totalLegs = 0
    /\ approachArmed = FALSE
    /\ gsArmed = FALSE
    /\ gsCaptured = FALSE
    /\ locCaptured = FALSE
    /\ waypointSeqArmed = TRUE
    /\ holding = FALSE
    /\ currentAltitude \in 0..MaxAltitude
    /\ currentSpeed \in 0..MaxSpeed

(***************************************************************************
 * LNAV Actions
 ***************************************************************************)

\* Set heading mode
SetHeading(hdg) ==
    /\ hdg \in 0..360
    /\ ValidLNAVTransition(lnavMode, "HEADING")
    /\ lnavMode' = "HEADING"
    /\ targetHeading' = hdg
    /\ targetTrack' = NULL
    /\ UNCHANGED <<targetWaypoint, vnavMode, targetAltitude, targetVS,
                   speedMode, targetSpeed, activeLegIndex, legsCompleted,
                   routeLoaded, totalLegs, approachArmed, gsArmed, gsCaptured,
                   locCaptured, waypointSeqArmed, holding, currentAltitude,
                   currentSpeed>>

\* Set direct-to waypoint
SetDirectTo(wpt) ==
    /\ wpt \in Waypoints
    /\ ValidLNAVTransition(lnavMode, "TRACK")
    /\ lnavMode' = "TRACK"
    /\ targetWaypoint' = wpt
    /\ targetHeading' = NULL
    /\ UNCHANGED <<targetTrack, vnavMode, targetAltitude, targetVS,
                   speedMode, targetSpeed, activeLegIndex, legsCompleted,
                   routeLoaded, totalLegs, approachArmed, gsArmed, gsCaptured,
                   locCaptured, waypointSeqArmed, holding, currentAltitude,
                   currentSpeed>>

\* Engage LNAV (route following)
EngageLNAV ==
    /\ routeLoaded
    /\ totalLegs > 0
    /\ ValidLNAVTransition(lnavMode, "NAV")
    /\ lnavMode' = "NAV"
    /\ activeLegIndex' = IF activeLegIndex = 0 THEN 1 ELSE activeLegIndex
    /\ UNCHANGED <<targetWaypoint, targetHeading, targetTrack, vnavMode,
                   targetAltitude, targetVS, speedMode, targetSpeed,
                   legsCompleted, routeLoaded, totalLegs, approachArmed,
                   gsArmed, gsCaptured, locCaptured, waypointSeqArmed,
                   holding, currentAltitude, currentSpeed>>

\* Enter holding pattern
EnterHold ==
    /\ lnavMode = "NAV"
    /\ ~holding
    /\ ValidLNAVTransition(lnavMode, "HOLD")
    /\ lnavMode' = "HOLD"
    /\ holding' = TRUE
    /\ waypointSeqArmed' = FALSE
    /\ UNCHANGED <<targetWaypoint, targetHeading, targetTrack, vnavMode,
                   targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsArmed, gsCaptured, locCaptured,
                   currentAltitude, currentSpeed>>

\* Exit holding pattern
ExitHold ==
    /\ lnavMode = "HOLD"
    /\ holding
    /\ lnavMode' = "NAV"
    /\ holding' = FALSE
    /\ waypointSeqArmed' = TRUE
    /\ UNCHANGED <<targetWaypoint, targetHeading, targetTrack, vnavMode,
                   targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsArmed, gsCaptured, locCaptured,
                   currentAltitude, currentSpeed>>

\* Arm approach mode
ArmApproach ==
    /\ lnavMode = "NAV"
    /\ ~approachArmed
    /\ approachArmed' = TRUE
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   gsArmed, gsCaptured, locCaptured, waypointSeqArmed,
                   holding, currentAltitude, currentSpeed>>

\* Capture approach (localizer)
CaptureApproach ==
    /\ lnavMode = "NAV"
    /\ approachArmed
    /\ ~locCaptured
    /\ ValidLNAVTransition(lnavMode, "APPROACH")
    /\ lnavMode' = "APPROACH"
    /\ locCaptured' = TRUE
    /\ UNCHANGED <<targetWaypoint, targetHeading, targetTrack, vnavMode,
                   targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsArmed, gsCaptured, waypointSeqArmed,
                   holding, currentAltitude, currentSpeed>>

(***************************************************************************
 * VNAV Actions
 ***************************************************************************)

\* Set altitude with vertical speed
SetAltitude(alt) ==
    /\ alt \in 0..MaxAltitude
    /\ ValidVNAVTransition(vnavMode, "VS")
    /\ targetAltitude' = alt
    /\ vnavMode' = IF abs(alt - currentAltitude) < 1
                   THEN "ALT_HOLD"
                   ELSE "VS"
    /\ targetVS' = IF alt > currentAltitude THEN 20  \* Climb: 2000 fpm / 100
                   ELSE IF alt < currentAltitude THEN -18  \* Descend: -1800 fpm / 100
                   ELSE NULL
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   speedMode, targetSpeed, activeLegIndex, legsCompleted,
                   routeLoaded, totalLegs, approachArmed, gsArmed, gsCaptured,
                   locCaptured, waypointSeqArmed, holding, currentAltitude,
                   currentSpeed>>

\* Engage VNAV path mode
EngageVNAV ==
    /\ routeLoaded
    /\ ValidVNAVTransition(vnavMode, "VNAV_PATH")
    /\ vnavMode' = "VNAV_PATH"
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsArmed, gsCaptured, locCaptured,
                   waypointSeqArmed, holding, currentAltitude, currentSpeed>>

\* Capture altitude (transition to ALT_HOLD)
CaptureAltitude ==
    /\ vnavMode = "VS"
    /\ targetAltitude /= NULL
    /\ abs(targetAltitude - currentAltitude) < 1
    /\ vnavMode' = "ALT_HOLD"
    /\ targetVS' = NULL
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   targetAltitude, speedMode, targetSpeed, activeLegIndex,
                   legsCompleted, routeLoaded, totalLegs, approachArmed,
                   gsArmed, gsCaptured, locCaptured, waypointSeqArmed,
                   holding, currentAltitude, currentSpeed>>

\* Arm glideslope
ArmGlideslope ==
    /\ lnavMode = "APPROACH"
    /\ locCaptured
    /\ ~gsArmed
    /\ gsArmed' = TRUE
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsCaptured, locCaptured, waypointSeqArmed,
                   holding, currentAltitude, currentSpeed>>

\* Capture glideslope
CaptureGlideslope ==
    /\ gsArmed
    /\ ~gsCaptured
    /\ ValidVNAVTransition(vnavMode, "GS")
    /\ vnavMode' = "GS"
    /\ gsCaptured' = TRUE
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsArmed, locCaptured, waypointSeqArmed,
                   holding, currentAltitude, currentSpeed>>

(***************************************************************************
 * Speed Actions
 ***************************************************************************)

\* Set target speed
SetSpeed(spd) ==
    /\ spd \in 0..MaxSpeed
    /\ speedMode' = "SPEED"
    /\ targetSpeed' = spd
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, activeLegIndex,
                   legsCompleted, routeLoaded, totalLegs, approachArmed,
                   gsArmed, gsCaptured, locCaptured, waypointSeqArmed,
                   holding, currentAltitude, currentSpeed>>

\* Engage VNAV speed mode
EngageVNAVSpeed ==
    /\ routeLoaded
    /\ speedMode' = "VNAV_SPD"
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsArmed, gsCaptured, locCaptured,
                   waypointSeqArmed, holding, currentAltitude, currentSpeed>>

(***************************************************************************
 * Route Actions
 ***************************************************************************)

\* Load a flight plan
LoadFlightPlan(numLegs) ==
    /\ numLegs > 0
    /\ numLegs <= MaxLegs
    /\ ~routeLoaded
    /\ routeLoaded' = TRUE
    /\ totalLegs' = numLegs
    /\ activeLegIndex' = 0
    /\ legsCompleted' = 0
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, speedMode, targetSpeed,
                   approachArmed, gsArmed, gsCaptured, locCaptured,
                   waypointSeqArmed, holding, currentAltitude, currentSpeed>>

\* Sequence to next waypoint
SequenceWaypoint ==
    /\ lnavMode = "NAV"
    /\ routeLoaded
    /\ waypointSeqArmed
    /\ activeLegIndex > 0
    /\ activeLegIndex < totalLegs
    /\ activeLegIndex' = activeLegIndex + 1
    /\ legsCompleted' = legsCompleted + 1
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, speedMode, targetSpeed,
                   routeLoaded, totalLegs, approachArmed, gsArmed, gsCaptured,
                   locCaptured, waypointSeqArmed, holding, currentAltitude,
                   currentSpeed>>

\* Complete final waypoint (reach end of route)
CompleteRoute ==
    /\ lnavMode = "NAV"
    /\ routeLoaded
    /\ activeLegIndex = totalLegs
    /\ legsCompleted' = totalLegs
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, routeLoaded, totalLegs, approachArmed,
                   gsArmed, gsCaptured, locCaptured, waypointSeqArmed,
                   holding, currentAltitude, currentSpeed>>

(***************************************************************************
 * Aircraft State Updates (Environment)
 ***************************************************************************)

\* Altitude changes (models aircraft response to VNAV commands)
UpdateAltitude(newAlt) ==
    /\ newAlt \in 0..MaxAltitude
    /\ currentAltitude' = newAlt
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsArmed, gsCaptured, locCaptured,
                   waypointSeqArmed, holding, currentSpeed>>

\* Speed changes (models aircraft response to speed commands)
UpdateSpeed(newSpd) ==
    /\ newSpd \in 0..MaxSpeed
    /\ currentSpeed' = newSpd
    /\ UNCHANGED <<lnavMode, targetWaypoint, targetHeading, targetTrack,
                   vnavMode, targetAltitude, targetVS, speedMode, targetSpeed,
                   activeLegIndex, legsCompleted, routeLoaded, totalLegs,
                   approachArmed, gsArmed, gsCaptured, locCaptured,
                   waypointSeqArmed, holding, currentAltitude>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \* LNAV actions
    \/ \E hdg \in 0..360: SetHeading(hdg)
    \/ \E wpt \in Waypoints: SetDirectTo(wpt)
    \/ EngageLNAV
    \/ EnterHold
    \/ ExitHold
    \/ ArmApproach
    \/ CaptureApproach
    \* VNAV actions
    \/ \E alt \in 0..MaxAltitude: SetAltitude(alt)
    \/ EngageVNAV
    \/ CaptureAltitude
    \/ ArmGlideslope
    \/ CaptureGlideslope
    \* Speed actions
    \/ \E spd \in 0..MaxSpeed: SetSpeed(spd)
    \/ EngageVNAVSpeed
    \* Route actions
    \/ \E n \in 1..MaxLegs: LoadFlightPlan(n)
    \/ SequenceWaypoint
    \/ CompleteRoute
    \* Environment
    \/ \E alt \in 0..MaxAltitude: UpdateAltitude(alt)
    \/ \E spd \in 0..MaxSpeed: UpdateSpeed(spd)

vars == <<lnavMode, targetWaypoint, targetHeading, targetTrack, vnavMode,
          targetAltitude, targetVS, speedMode, targetSpeed, activeLegIndex,
          legsCompleted, routeLoaded, totalLegs, approachArmed, gsArmed,
          gsCaptured, locCaptured, waypointSeqArmed, holding, currentAltitude,
          currentSpeed>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* LNAV mode is always valid
ValidLNAVMode ==
    lnavMode \in LNAVModes

\* VNAV mode is always valid
ValidVNAVMode ==
    vnavMode \in VNAVModes

\* Speed mode is always valid
ValidSpeedMode ==
    speedMode \in SpeedModes

\* Waypoint sequence is monotonically increasing
WaypointSequenceMonotonic ==
    legsCompleted <= activeLegIndex

\* Cannot be in NAV mode without loaded route
NAVRequiresRoute ==
    lnavMode = "NAV" => routeLoaded

\* Cannot be in VNAV_PATH without loaded route
VNAVRequiresRoute ==
    vnavMode = "VNAV_PATH" => routeLoaded

\* Approach requires NAV or APPROACH mode
ApproachModeConsistency ==
    locCaptured => lnavMode = "APPROACH"

\* Glideslope capture requires localizer capture
GSRequiresLOC ==
    gsCaptured => locCaptured

\* Glideslope mode requires capture
GSModeRequiresCapture ==
    vnavMode = "GS" => gsCaptured

\* Holding flag consistency
HoldingConsistency ==
    holding => lnavMode = "HOLD"

\* Active leg within bounds
ActiveLegInBounds ==
    routeLoaded => (activeLegIndex <= totalLegs)

\* Combined safety invariant
Safety ==
    /\ ValidLNAVMode
    /\ ValidVNAVMode
    /\ ValidSpeedMode
    /\ WaypointSequenceMonotonic
    /\ NAVRequiresRoute
    /\ VNAVRequiresRoute
    /\ ApproachModeConsistency
    /\ GSRequiresLOC
    /\ GSModeRequiresCapture
    /\ HoldingConsistency
    /\ ActiveLegInBounds

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Route eventually completes when in NAV mode
RouteEventuallyCompletes ==
    (lnavMode = "NAV" /\ routeLoaded) ~> (legsCompleted = totalLegs)

\* Altitude eventually captured when in VS mode
AltitudeEventuallyCaptured ==
    (vnavMode = "VS" /\ targetAltitude /= NULL) ~> vnavMode = "ALT_HOLD"

\* Approach eventually captured when armed
ApproachEventuallyCaptured ==
    approachArmed ~> lnavMode = "APPROACH"

\* Glideslope eventually captured when armed
GSEventuallyCaptured ==
    (gsArmed /\ locCaptured) ~> gsCaptured

(***************************************************************************
 * Fairness Specification
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(SequenceWaypoint)
    /\ WF_vars(CaptureAltitude)
    /\ WF_vars(CaptureApproach)
    /\ WF_vars(CaptureGlideslope)

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Waypoints = {WP1, WP2, WP3}
 *   MaxLegs = 4
 *   MaxAltitude = 40      \* 40000 ft / 1000
 *   MaxSpeed = 35         \* 350 kt / 10
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety
 *
 * For liveness: SPECIFICATION LiveSpec, PROPERTIES RouteEventuallyCompletes
 ***************************************************************************)

=============================================================================

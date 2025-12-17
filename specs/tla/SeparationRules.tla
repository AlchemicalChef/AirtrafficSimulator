--------------------------- MODULE SeparationRules ---------------------------
(***************************************************************************
 * SeparationRules - Formal specification of FAA 7110.65 separation standards
 *
 * This module models aircraft separation requirements including:
 * - Radar separation (3nm terminal, 5nm enroute)
 * - Wake turbulence separation
 * - Vertical separation (RVSM)
 * - Conflict detection and prediction
 *
 * Correspondence: src/atcsim/atc/separation.py (SeparationManager)
 *
 * Safety Properties:
 *   - SafeSeparation: No two aircraft violate separation minimums
 *   - WakeTurbulenceSafe: Wake turbulence intervals maintained
 *
 * Liveness Properties:
 *   - ConflictsResolved: Detected conflicts eventually resolved
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft callsigns
    WakeCategories,     \* {Super, Heavy, Large, Small, Light}
    MaxPosition,        \* Maximum coordinate value (grid-based positions)
    TerminalRadius,     \* Radius defining terminal airspace
    MaxAltitude         \* Maximum altitude (feet / 100)

VARIABLES
    positions,          \* positions[a] = [x, y, alt] for aircraft a
    velocities,         \* velocities[a] = [vx, vy, vz] velocity components
    wakeCategory,       \* wakeCategory[a] = wake turbulence category
    isTerminal,         \* isTerminal[a] = TRUE if in terminal airspace
    conflicts,          \* Set of current conflict pairs
    time                \* Simulation time

(***************************************************************************
 * Constants for Separation Standards (in nautical miles * 10 for integers)
 ***************************************************************************)

\* Base radar separation (nm * 10)
TerminalSeparation == 30      \* 3.0 nm
EnrouteSeparation == 50       \* 5.0 nm

\* Vertical separation (feet / 100)
StandardVertical == 10        \* 1000 ft
RVSMVertical == 10            \* 1000 ft (FL290-FL410)
HighAltitudeVertical == 20    \* 2000 ft (above FL410)

\* Wake turbulence separation matrix (nm * 10)
\* WakeSeparation[leader][follower]
\* Categories: Super, Heavy, Large, Small, Light
\* Based on FAA JO 7110.65 and RECAT standards
WakeSep(leader, follower) ==
    CASE leader = "Super" /\ follower = "Super" -> 30   \* No additional wake sep
      [] leader = "Super" /\ follower = "Heavy" -> 60   \* 6.0 nm
      [] leader = "Super" /\ follower = "Large" -> 70   \* 7.0 nm
      [] leader = "Super" /\ follower = "Small" -> 80   \* 8.0 nm
      [] leader = "Super" /\ follower = "Light" -> 80   \* 8.0 nm
      [] leader = "Heavy" /\ follower = "Super" -> 30   \* No wake concern
      [] leader = "Heavy" /\ follower = "Heavy" -> 40   \* 4.0 nm
      [] leader = "Heavy" /\ follower = "Large" -> 50   \* 5.0 nm
      [] leader = "Heavy" /\ follower = "Small" -> 60   \* 6.0 nm
      [] leader = "Heavy" /\ follower = "Light" -> 60   \* 6.0 nm
      [] leader = "Large" /\ follower = "Super" -> 30   \* No wake concern
      [] leader = "Large" /\ follower = "Heavy" -> 30   \* No wake concern
      [] leader = "Large" /\ follower = "Large" -> 30   \* No additional wake sep
      [] leader = "Large" /\ follower = "Small" -> 40   \* 4.0 nm
      [] leader = "Large" /\ follower = "Light" -> 50   \* 5.0 nm (corrected per FAA JO 7110.65)
      [] leader = "Small" /\ follower = "Small" -> 30   \* No additional wake sep
      [] leader = "Small" /\ follower = "Light" -> 40   \* 4.0 nm (corrected per FAA JO 7110.65)
      [] OTHER -> 30  \* Default minimum (same category or lighter behind heavier)

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

Position == [x: 0..MaxPosition, y: 0..MaxPosition, alt: 0..MaxAltitude]
Velocity == [vx: -100..100, vy: -100..100, vz: -50..50]

TypeOK ==
    /\ positions \in [Aircraft -> Position]
    /\ velocities \in [Aircraft -> Velocity]
    /\ wakeCategory \in [Aircraft -> WakeCategories]
    /\ isTerminal \in [Aircraft -> BOOLEAN]
    /\ conflicts \subseteq (Aircraft \X Aircraft)
    /\ time \in Nat

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Calculate lateral distance between two aircraft (simplified grid distance)
LateralDistance(a1, a2) ==
    LET p1 == positions[a1]
        p2 == positions[a2]
        dx == p1.x - p2.x
        dy == p1.y - p2.y
    IN \* Approximation of sqrt(dx^2 + dy^2) using Manhattan for model checking
       IF dx >= 0 /\ dy >= 0 THEN dx + dy
       ELSE IF dx >= 0 THEN dx + (-dy)
       ELSE IF dy >= 0 THEN (-dx) + dy
       ELSE (-dx) + (-dy)

\* Calculate vertical separation
VerticalSeparation(a1, a2) ==
    LET alt1 == positions[a1].alt
        alt2 == positions[a2].alt
    IN IF alt1 >= alt2 THEN alt1 - alt2 ELSE alt2 - alt1

\* Get required lateral separation based on airspace type and wake category
RequiredLateral(a1, a2) ==
    LET baseSep == IF isTerminal[a1] \/ isTerminal[a2]
                   THEN TerminalSeparation
                   ELSE EnrouteSeparation
        wakeSep == WakeSep(wakeCategory[a1], wakeCategory[a2])
    IN IF wakeSep > baseSep THEN wakeSep ELSE baseSep

\* Get required vertical separation
RequiredVertical(a1, a2) ==
    LET alt1 == positions[a1].alt
        alt2 == positions[a2].alt
        \* RVSM applies FL290-FL410 (290-410 in our units)
        inRVSM1 == alt1 >= 290 /\ alt1 <= 410
        inRVSM2 == alt2 >= 290 /\ alt2 <= 410
        \* Above FL410 requires 2000ft separation
        aboveRVSM1 == alt1 > 410
        aboveRVSM2 == alt2 > 410
    IN IF aboveRVSM1 \/ aboveRVSM2 THEN HighAltitudeVertical
       ELSE IF inRVSM1 /\ inRVSM2 THEN RVSMVertical
       ELSE StandardVertical

\* Check if two aircraft are properly separated
AreSeparated(a1, a2) ==
    \/ LateralDistance(a1, a2) >= RequiredLateral(a1, a2)
    \/ VerticalSeparation(a1, a2) >= RequiredVertical(a1, a2)

\* Check if aircraft are on diverging headings (simplified)
AreDiverging(a1, a2) ==
    LET v1 == velocities[a1]
        v2 == velocities[a2]
        p1 == positions[a1]
        p2 == positions[a2]
        \* Relative position
        dx == p2.x - p1.x
        dy == p2.y - p1.y
        \* Relative velocity (are they moving apart?)
        relVx == v2.vx - v1.vx
        relVy == v2.vy - v1.vy
        \* Dot product of relative position and relative velocity
        \* Positive means moving apart
        dotProduct == dx * relVx + dy * relVy
    IN dotProduct > 0

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ positions \in [Aircraft -> Position]
    /\ velocities \in [Aircraft -> Velocity]
    /\ wakeCategory \in [Aircraft -> WakeCategories]
    /\ isTerminal \in [Aircraft -> BOOLEAN]
    /\ conflicts = {}
    /\ time = 0

(***************************************************************************
 * Actions
 ***************************************************************************)

\* Helper: Compute new position for aircraft a given current state
NewPosition(a) ==
    LET p == positions[a]
        v == velocities[a]
        newX == IF p.x + v.vx < 0 THEN 0
                ELSE IF p.x + v.vx > MaxPosition THEN MaxPosition
                ELSE p.x + v.vx
        newY == IF p.y + v.vy < 0 THEN 0
                ELSE IF p.y + v.vy > MaxPosition THEN MaxPosition
                ELSE p.y + v.vy
        newAlt == IF p.alt + v.vz < 0 THEN 0
                  ELSE IF p.alt + v.vz > MaxAltitude THEN MaxAltitude
                  ELSE p.alt + v.vz
    IN [x |-> newX, y |-> newY, alt |-> newAlt]

\* Update conflict detection based on NEW positions (after move)
DetectConflictsAfterMove(newPositions) ==
    LET AreSeparatedNew(a1, a2) ==
        LET p1 == newPositions[a1]
            p2 == newPositions[a2]
            dx == IF p1.x >= p2.x THEN p1.x - p2.x ELSE p2.x - p1.x
            dy == IF p1.y >= p2.y THEN p1.y - p2.y ELSE p2.y - p1.y
            latDist == dx + dy  \* Manhattan approximation
            vertSep == IF p1.alt >= p2.alt THEN p1.alt - p2.alt ELSE p2.alt - p1.alt
        IN latDist >= RequiredLateral(a1, a2) \/ vertSep >= RequiredVertical(a1, a2)
    IN {<<a1, a2>> \in Aircraft \X Aircraft: a1 /= a2 /\ ~AreSeparatedNew(a1, a2)}

\* ATC issues vector to resolve conflict (change velocity)
IssueVector(a, newVx, newVy) ==
    /\ velocities' = [velocities EXCEPT ![a] = [@ EXCEPT !.vx = newVx, !.vy = newVy]]
    /\ UNCHANGED <<positions, wakeCategory, isTerminal, conflicts, time>>

\* ATC issues altitude change
IssueAltitude(a, newVz) ==
    /\ velocities' = [velocities EXCEPT ![a] = [@ EXCEPT !.vz = newVz]]
    /\ UNCHANGED <<positions, wakeCategory, isTerminal, conflicts, time>>

\* Time step: all aircraft move atomically
TimeStep ==
    LET newPositions == [a \in Aircraft |-> NewPosition(a)]
    IN /\ positions' = newPositions
       /\ conflicts' = DetectConflictsAfterMove(newPositions)
       /\ time' = time + 1
       /\ UNCHANGED <<velocities, wakeCategory, isTerminal>>

\* Aircraft enters/exits terminal airspace
UpdateTerminalStatus(a) ==
    LET p == positions[a]
        distFromCenter == p.x + p.y  \* Simplified center distance
        nowTerminal == distFromCenter < TerminalRadius
    IN /\ isTerminal' = [isTerminal EXCEPT ![a] = nowTerminal]
       /\ UNCHANGED <<positions, velocities, wakeCategory, conflicts, time>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ TimeStep
    \/ \E a \in Aircraft, vx \in -10..10, vy \in -10..10:
        IssueVector(a, vx, vy)
    \/ \E a \in Aircraft, vz \in -5..5:
        IssueAltitude(a, vz)
    \/ \E a \in Aircraft:
        UpdateTerminalStatus(a)

vars == <<positions, velocities, wakeCategory, isTerminal, conflicts, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* THE CRITICAL SAFETY INVARIANT
\* No two aircraft ever violate separation requirements
SafeSeparation ==
    \A a1, a2 \in Aircraft:
        a1 /= a2 => AreSeparated(a1, a2)

\* Wake turbulence separation is maintained for following aircraft
WakeTurbulenceSafe ==
    \A a1, a2 \in Aircraft:
        a1 /= a2 =>
            LET wake == WakeSep(wakeCategory[a1], wakeCategory[a2])
            IN LateralDistance(a1, a2) >= wake
               \/ VerticalSeparation(a1, a2) >= StandardVertical

\* Conflicts set accurately reflects separation state
ConflictsAccurate ==
    \A a1, a2 \in Aircraft:
        (<<a1, a2>> \in conflicts) <=> (a1 /= a2 /\ ~AreSeparated(a1, a2))

\* Combined safety
Safety == SafeSeparation

(***************************************************************************
 * Liveness Properties (require fairness)
 ***************************************************************************)

\* If a conflict exists, it is eventually resolved
ConflictEventuallyResolved ==
    \A a1, a2 \in Aircraft:
        <<a1, a2>> \in conflicts ~> <<a1, a2>> \notin conflicts

\* Aircraft with non-zero velocity eventually change position
\* (This is a simplified progress property)
AircraftMakesProgress ==
    \A a \in Aircraft:
        (velocities[a].vx /= 0 \/ velocities[a].vy /= 0 \/ velocities[a].vz /= 0)
            ~> (positions'[a] /= positions[a])

(***************************************************************************
 * Conflict Severity Levels
 ***************************************************************************)

\* Compute conflict severity based on separation margins
ConflictSeverity(a1, a2) ==
    IF a1 = a2 THEN "NONE"
    ELSE
        LET latSep == LateralDistance(a1, a2)
            vertSep == VerticalSeparation(a1, a2)
            reqLat == RequiredLateral(a1, a2)
            reqVert == RequiredVertical(a1, a2)
            latMargin == latSep - reqLat
            vertMargin == vertSep - reqVert
        IN IF latMargin < 0 /\ vertMargin < 0 THEN "VIOLATION"
           ELSE IF latMargin < 10 \/ vertMargin < 2 THEN "WARNING"
           ELSE IF latMargin < 20 \/ vertMargin < 5 THEN "CAUTION"
           ELSE IF latMargin < 30 \/ vertMargin < 10 THEN "ADVISORY"
           ELSE "NONE"

\* No violations (most severe conflict level)
NoViolations ==
    \A a1, a2 \in Aircraft:
        a1 /= a2 => ConflictSeverity(a1, a2) /= "VIOLATION"

(***************************************************************************
 * Predictive Conflict Detection
 ***************************************************************************)

\* Project position forward by t time steps
ProjectPosition(a, t) ==
    LET p == positions[a]
        v == velocities[a]
    IN [x |-> p.x + v.vx * t,
        y |-> p.y + v.vy * t,
        alt |-> p.alt + v.vz * t]

\* Check if conflict predicted within horizon
PredictedConflict(a1, a2, horizon) ==
    \E t \in 1..horizon:
        LET proj1 == ProjectPosition(a1, t)
            proj2 == ProjectPosition(a2, t)
            \* Simplified projected distance
            projDist == IF proj1.x >= proj2.x THEN proj1.x - proj2.x ELSE proj2.x - proj1.x
                      + IF proj1.y >= proj2.y THEN proj1.y - proj2.y ELSE proj2.y - proj1.y
            projVertSep == IF proj1.alt >= proj2.alt
                           THEN proj1.alt - proj2.alt
                           ELSE proj2.alt - proj1.alt
        IN projDist < RequiredLateral(a1, a2) /\ projVertSep < RequiredVertical(a1, a2)

\* Warning if conflict predicted in next 5 time steps
ProactiveWarning ==
    {<<a1, a2>> \in Aircraft \X Aircraft:
        a1 /= a2 /\ PredictedConflict(a1, a2, 5)}

(***************************************************************************
 * Fairness Specification
 *
 * Required for liveness properties to hold. Without fairness, the system
 * could infinitely delay conflict resolution actions.
 ***************************************************************************)

\* Weak fairness on the entire Next action ensures progress
\* Strong fairness on conflict resolution ensures conflicts are addressed
Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(TimeStep)
    \* If a conflict exists and can be resolved by issuing a vector, eventually do so
    /\ \A a1, a2 \in Aircraft:
        SF_vars(
            <<a1, a2>> \in conflicts /\
            \E vx, vy \in -10..10:
                /\ IssueVector(a1, vx, vy)
                /\ AreDiverging(a1, a2)
        )

\* Full specification with fairness for liveness checking
LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * NOTE: Use small bounds to avoid state explosion. Position/altitude
 * values are abstracted to small integers for tractable model checking.
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2}
 *   WakeCategories = {"Heavy", "Large", "Small"}
 *   MaxPosition = 10          \* Reduced from 100 for tractability
 *   TerminalRadius = 3        \* Reduced proportionally
 *   MaxAltitude = 50          \* Reduced from 500 for tractability
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK SafeSeparation NoViolations
 *
 * For larger simulations, consider:
 * - Symmetry reduction on Aircraft
 * - Abstracting positions to regions (TERMINAL, ENROUTE, etc.)
 * - Using simulation instead of exhaustive model checking
 ***************************************************************************)

=============================================================================

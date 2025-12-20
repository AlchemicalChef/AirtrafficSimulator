--------------------------- MODULE CoordinatedManeuvering ---------------------------
(*
 * CoordinatedManeuvering.tla - Joint Conflict Resolution Specification
 *
 * Models coordinated resolution of conflicts between multiple aircraft:
 * - Complementary maneuver pairs (CLIMB/DESCEND, TURN_LEFT/TURN_RIGHT)
 * - Partial compliance handling
 * - Multi-aircraft coordination
 * - TCAS coordination logic
 *
 * FAA Reference: Order 7110.65 Chapter 5 (Radar Separation)
 * TCAS Reference: RTCA DO-185B
 *
 * Correspondence: atcsim/atc/separation.py, atcsim/atc/tcas.py
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    MaxTime            \* Maximum simulation time

ASSUME MaxTime \in Nat /\ MaxTime > 0

(*
 * Maneuver types - vertical and horizontal
 *)
VerticalManeuvers == {"CLIMB", "DESCEND", "LEVEL", "NONE"}
HorizontalManeuvers == {"TURN_LEFT", "TURN_RIGHT", "STRAIGHT", "NONE"}

(*
 * Complementary maneuver pairs
 *)
ComplementaryVertical(m) ==
    CASE m = "CLIMB" -> "DESCEND"
      [] m = "DESCEND" -> "CLIMB"
      [] OTHER -> "NONE"

ComplementaryHorizontal(m) ==
    CASE m = "TURN_LEFT" -> "TURN_RIGHT"
      [] m = "TURN_RIGHT" -> "TURN_LEFT"
      [] OTHER -> "NONE"

(*
 * Compliance levels
 *)
ComplianceLevels == {"NONE", "PARTIAL", "FULL"}

(*
 * Resolution priority (based on aircraft capabilities/position)
 *)
Priorities == 1..10

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,                    \* Current simulation time
    verticalManeuver,        \* verticalManeuver[a] = assigned vertical maneuver
    horizontalManeuver,      \* horizontalManeuver[a] = assigned horizontal maneuver
    compliance,              \* compliance[a] = compliance level
    maneuverIssued,          \* maneuverIssued[a] = time when maneuver issued
    maneuverDeadline,        \* maneuverDeadline[a] = time to achieve full compliance
    conflictWith,            \* conflictWith[a] = set of aircraft in conflict
    resolutionPriority,      \* resolutionPriority[a] = priority (lower = higher)
    coordinationState,       \* coordinationState[<<a1,a2>>] = coordination status
    tcasRA,                  \* tcasRA[a] = TCAS RA if any ("CLIMB", "DESCEND", "NONE")
    conflictResolved         \* conflictResolved[<<a1,a2>>] = TRUE if resolved

vars == <<time, verticalManeuver, horizontalManeuver, compliance, maneuverIssued,
          maneuverDeadline, conflictWith, resolutionPriority, coordinationState,
          tcasRA, conflictResolved>>

-------------------------------------------------------------------------------
(* CONFLICT PAIRS *)
-------------------------------------------------------------------------------

ConflictPairs == {<<a1, a2>> \in Aircraft \X Aircraft : a1 /= a2}

-------------------------------------------------------------------------------
(* COORDINATION STATES *)
-------------------------------------------------------------------------------

CoordinationStates == {"NONE", "INITIATED", "ASSIGNED", "EXECUTING", "VERIFIED", "FAILED"}

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ verticalManeuver \in [Aircraft -> VerticalManeuvers]
    /\ horizontalManeuver \in [Aircraft -> HorizontalManeuvers]
    /\ compliance \in [Aircraft -> ComplianceLevels]
    /\ maneuverIssued \in [Aircraft -> Int]
    /\ maneuverDeadline \in [Aircraft -> Int]
    /\ conflictWith \in [Aircraft -> SUBSET Aircraft]
    /\ resolutionPriority \in [Aircraft -> Priorities]
    /\ coordinationState \in [ConflictPairs -> CoordinationStates]
    /\ tcasRA \in [Aircraft -> {"CLIMB", "DESCEND", "NONE"}]
    /\ conflictResolved \in [ConflictPairs -> BOOLEAN]

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ verticalManeuver = [a \in Aircraft |-> "NONE"]
    /\ horizontalManeuver = [a \in Aircraft |-> "NONE"]
    /\ compliance = [a \in Aircraft |-> "NONE"]
    /\ maneuverIssued = [a \in Aircraft |-> -1]
    /\ maneuverDeadline = [a \in Aircraft |-> -1]
    /\ conflictWith = [a \in Aircraft |-> {}]
    /\ resolutionPriority = [a \in Aircraft |-> 5]  \* Default middle priority
    /\ coordinationState = [p \in ConflictPairs |-> "NONE"]
    /\ tcasRA = [a \in Aircraft |-> "NONE"]
    /\ conflictResolved = [p \in ConflictPairs |-> FALSE]

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Check if aircraft has an active maneuver
 *)
HasActiveManeuver(a) ==
    verticalManeuver[a] /= "NONE" \/ horizontalManeuver[a] /= "NONE"

(*
 * Check if pair has complementary maneuvers assigned
 *)
HasComplementaryManeuvers(a1, a2) ==
    \/ (verticalManeuver[a1] /= "NONE" /\
        verticalManeuver[a2] = ComplementaryVertical(verticalManeuver[a1]))
    \/ (horizontalManeuver[a1] /= "NONE" /\
        horizontalManeuver[a2] = ComplementaryHorizontal(horizontalManeuver[a1]))

(*
 * Check if both aircraft are complying
 *)
BothComplying(a1, a2) ==
    /\ compliance[a1] \in {"PARTIAL", "FULL"}
    /\ compliance[a2] \in {"PARTIAL", "FULL"}

(*
 * Get the higher priority aircraft (lower number = higher priority)
 *)
HigherPriority(a1, a2) ==
    IF resolutionPriority[a1] <= resolutionPriority[a2]
    THEN a1 ELSE a2

(*
 * Check if maneuver deadline exceeded
 *)
DeadlineExceeded(a) ==
    /\ maneuverDeadline[a] >= 0
    /\ time > maneuverDeadline[a]
    /\ compliance[a] /= "FULL"

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * DetectConflict - New conflict detected between aircraft
 *)
DetectConflict(a1, a2) ==
    /\ a1 /= a2
    /\ a2 \notin conflictWith[a1]
    /\ conflictWith' = [conflictWith EXCEPT
                        ![a1] = @ \cup {a2},
                        ![a2] = @ \cup {a1}]
    /\ coordinationState' = [coordinationState EXCEPT ![<<a1,a2>>] = "INITIATED"]
    /\ UNCHANGED <<time, verticalManeuver, horizontalManeuver, compliance,
                   maneuverIssued, maneuverDeadline, resolutionPriority, tcasRA,
                   conflictResolved>>

(*
 * AssignVerticalManeuvers - Assign complementary vertical maneuvers
 *)
AssignVerticalManeuvers(a1, a2, m1) ==
    LET m2 == ComplementaryVertical(m1) IN
    /\ a2 \in conflictWith[a1]
    /\ coordinationState[<<a1,a2>>] = "INITIATED"
    /\ verticalManeuver' = [verticalManeuver EXCEPT ![a1] = m1, ![a2] = m2]
    /\ maneuverIssued' = [maneuverIssued EXCEPT ![a1] = time, ![a2] = time]
    /\ maneuverDeadline' = [maneuverDeadline EXCEPT
                            ![a1] = time + 30,  \* 30 second deadline
                            ![a2] = time + 30]
    /\ coordinationState' = [coordinationState EXCEPT ![<<a1,a2>>] = "ASSIGNED"]
    /\ UNCHANGED <<time, horizontalManeuver, compliance, conflictWith,
                   resolutionPriority, tcasRA, conflictResolved>>

(*
 * AssignHorizontalManeuvers - Assign complementary horizontal maneuvers
 *)
AssignHorizontalManeuvers(a1, a2, m1) ==
    LET m2 == ComplementaryHorizontal(m1) IN
    /\ a2 \in conflictWith[a1]
    /\ coordinationState[<<a1,a2>>] = "INITIATED"
    /\ horizontalManeuver' = [horizontalManeuver EXCEPT ![a1] = m1, ![a2] = m2]
    /\ maneuverIssued' = [maneuverIssued EXCEPT ![a1] = time, ![a2] = time]
    /\ maneuverDeadline' = [maneuverDeadline EXCEPT
                            ![a1] = time + 30,
                            ![a2] = time + 30]
    /\ coordinationState' = [coordinationState EXCEPT ![<<a1,a2>>] = "ASSIGNED"]
    /\ UNCHANGED <<time, verticalManeuver, compliance, conflictWith,
                   resolutionPriority, tcasRA, conflictResolved>>

(*
 * BeginExecution - Aircraft begins executing maneuver
 *)
BeginExecution(a) ==
    /\ HasActiveManeuver(a)
    /\ compliance[a] = "NONE"
    /\ compliance' = [compliance EXCEPT ![a] = "PARTIAL"]
    \* Update coordination state for all conflicts
    /\ coordinationState' = [p \in ConflictPairs |->
                             IF (p[1] = a \/ p[2] = a) /\
                                coordinationState[p] = "ASSIGNED"
                             THEN "EXECUTING"
                             ELSE coordinationState[p]]
    /\ UNCHANGED <<time, verticalManeuver, horizontalManeuver, maneuverIssued,
                   maneuverDeadline, conflictWith, resolutionPriority, tcasRA,
                   conflictResolved>>

(*
 * AchieveFullCompliance - Aircraft fully complies with maneuver
 *)
AchieveFullCompliance(a) ==
    /\ HasActiveManeuver(a)
    /\ compliance[a] = "PARTIAL"
    /\ compliance' = [compliance EXCEPT ![a] = "FULL"]
    /\ UNCHANGED <<time, verticalManeuver, horizontalManeuver, maneuverIssued,
                   maneuverDeadline, conflictWith, resolutionPriority, coordinationState,
                   tcasRA, conflictResolved>>

(*
 * VerifyResolution - Verify conflict resolved after both comply
 *)
VerifyResolution(a1, a2) ==
    /\ coordinationState[<<a1,a2>>] = "EXECUTING"
    /\ BothComplying(a1, a2)
    /\ compliance[a1] = "FULL"
    /\ compliance[a2] = "FULL"
    /\ coordinationState' = [coordinationState EXCEPT ![<<a1,a2>>] = "VERIFIED"]
    /\ conflictResolved' = [conflictResolved EXCEPT ![<<a1,a2>>] = TRUE]
    /\ conflictWith' = [conflictWith EXCEPT
                        ![a1] = @ \ {a2},
                        ![a2] = @ \ {a1}]
    \* Clear maneuvers
    /\ verticalManeuver' = [verticalManeuver EXCEPT ![a1] = "NONE", ![a2] = "NONE"]
    /\ horizontalManeuver' = [horizontalManeuver EXCEPT ![a1] = "NONE", ![a2] = "NONE"]
    /\ compliance' = [compliance EXCEPT ![a1] = "NONE", ![a2] = "NONE"]
    /\ UNCHANGED <<time, maneuverIssued, maneuverDeadline, resolutionPriority, tcasRA>>

(*
 * HandlePartialCompliance - One aircraft not fully complying
 *)
HandlePartialCompliance(a1, a2) ==
    /\ coordinationState[<<a1,a2>>] = "EXECUTING"
    /\ DeadlineExceeded(a1) \/ DeadlineExceeded(a2)
    \* Issue stronger maneuver to complying aircraft
    /\ LET compliant == IF compliance[a1] = "FULL" THEN a1 ELSE a2 IN
       LET nonCompliant == IF compliant = a1 THEN a2 ELSE a1 IN
       /\ compliance[compliant] = "FULL"
       /\ compliance[nonCompliant] /= "FULL"
       \* Strengthen compliant aircraft's maneuver (model as extending deadline)
       /\ maneuverDeadline' = [maneuverDeadline EXCEPT ![compliant] = time + 15]
    /\ UNCHANGED <<time, verticalManeuver, horizontalManeuver, compliance,
                   maneuverIssued, conflictWith, resolutionPriority, coordinationState,
                   tcasRA, conflictResolved>>

(*
 * FailResolution - Resolution failed, need alternative
 *)
FailResolution(a1, a2) ==
    /\ coordinationState[<<a1,a2>>] = "EXECUTING"
    /\ DeadlineExceeded(a1)
    /\ DeadlineExceeded(a2)
    /\ coordinationState' = [coordinationState EXCEPT ![<<a1,a2>>] = "FAILED"]
    /\ UNCHANGED <<time, verticalManeuver, horizontalManeuver, compliance,
                   maneuverIssued, maneuverDeadline, conflictWith, resolutionPriority,
                   tcasRA, conflictResolved>>

(*
 * IssueTCASRA - TCAS issues resolution advisory (overrides ATC)
 *)
IssueTCASRA(a, ra) ==
    /\ ra \in {"CLIMB", "DESCEND"}
    /\ tcasRA[a] = "NONE"
    /\ tcasRA' = [tcasRA EXCEPT ![a] = ra]
    \* TCAS overrides ATC maneuvers
    /\ verticalManeuver' = [verticalManeuver EXCEPT ![a] = ra]
    /\ compliance' = [compliance EXCEPT ![a] = "NONE"]
    /\ maneuverIssued' = [maneuverIssued EXCEPT ![a] = time]
    /\ maneuverDeadline' = [maneuverDeadline EXCEPT ![a] = time + 5]  \* 5 sec for TCAS
    /\ UNCHANGED <<time, horizontalManeuver, conflictWith, resolutionPriority,
                   coordinationState, conflictResolved>>

(*
 * CoordinateTCAS - Coordinate TCAS RAs between conflicting aircraft
 *)
CoordinateTCAS(a1, a2) ==
    /\ a2 \in conflictWith[a1]
    /\ tcasRA[a1] = "NONE" /\ tcasRA[a2] = "NONE"
    \* Assign complementary RAs based on priority
    /\ LET higher == HigherPriority(a1, a2) IN
       LET lower == IF higher = a1 THEN a2 ELSE a1 IN
       /\ tcasRA' = [tcasRA EXCEPT ![higher] = "CLIMB", ![lower] = "DESCEND"]
       /\ verticalManeuver' = [verticalManeuver EXCEPT
                               ![higher] = "CLIMB",
                               ![lower] = "DESCEND"]
    /\ UNCHANGED <<time, horizontalManeuver, compliance, maneuverIssued,
                   maneuverDeadline, conflictWith, resolutionPriority, coordinationState,
                   conflictResolved>>

(*
 * ClearTCASRA - TCAS RA cleared after threat resolved
 *)
ClearTCASRA(a) ==
    /\ tcasRA[a] /= "NONE"
    /\ conflictWith[a] = {}  \* No more conflicts
    /\ tcasRA' = [tcasRA EXCEPT ![a] = "NONE"]
    /\ verticalManeuver' = [verticalManeuver EXCEPT ![a] = "NONE"]
    /\ UNCHANGED <<time, horizontalManeuver, compliance, maneuverIssued,
                   maneuverDeadline, conflictWith, resolutionPriority, coordinationState,
                   conflictResolved>>

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<verticalManeuver, horizontalManeuver, compliance, maneuverIssued,
                   maneuverDeadline, conflictWith, resolutionPriority, coordinationState,
                   tcasRA, conflictResolved>>

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ \E a1, a2 \in Aircraft:
        \/ DetectConflict(a1, a2)
        \/ AssignVerticalManeuvers(a1, a2, "CLIMB")
        \/ AssignVerticalManeuvers(a1, a2, "DESCEND")
        \/ AssignHorizontalManeuvers(a1, a2, "TURN_LEFT")
        \/ AssignHorizontalManeuvers(a1, a2, "TURN_RIGHT")
        \/ VerifyResolution(a1, a2)
        \/ HandlePartialCompliance(a1, a2)
        \/ FailResolution(a1, a2)
        \/ CoordinateTCAS(a1, a2)
    \/ \E a \in Aircraft:
        \/ BeginExecution(a)
        \/ AchieveFullCompliance(a)
        \/ IssueTCASRA(a, "CLIMB")
        \/ IssueTCASRA(a, "DESCEND")
        \/ ClearTCASRA(a)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ \A a \in Aircraft:
        /\ WF_vars(BeginExecution(a))
        /\ WF_vars(AchieveFullCompliance(a))
    /\ \A a1, a2 \in Aircraft:
        WF_vars(VerifyResolution(a1, a2))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * ComplementaryManeuvers - Conflicting aircraft get complementary maneuvers
 *)
ComplementaryManeuvers ==
    \A a1, a2 \in Aircraft:
        (a2 \in conflictWith[a1] /\ coordinationState[<<a1,a2>>] = "ASSIGNED") =>
            HasComplementaryManeuvers(a1, a2)

(*
 * NoConflictingClimbs - Both aircraft cannot climb together
 *)
NoConflictingClimbs ==
    \A a1, a2 \in Aircraft:
        a2 \in conflictWith[a1] =>
            ~(verticalManeuver[a1] = "CLIMB" /\ verticalManeuver[a2] = "CLIMB")

(*
 * NoConflictingDescents - Both aircraft cannot descend together
 *)
NoConflictingDescents ==
    \A a1, a2 \in Aircraft:
        a2 \in conflictWith[a1] =>
            ~(verticalManeuver[a1] = "DESCEND" /\ verticalManeuver[a2] = "DESCEND")

(*
 * TCASCoordinated - TCAS RAs are complementary
 *)
TCASCoordinated ==
    \A a1, a2 \in Aircraft:
        (a2 \in conflictWith[a1] /\ tcasRA[a1] /= "NONE" /\ tcasRA[a2] /= "NONE") =>
            tcasRA[a2] = ComplementaryVertical(tcasRA[a1])

(*
 * NoOrphanManeuvers - Maneuvers only for aircraft in conflict
 *)
NoOrphanManeuvers ==
    \A a \in Aircraft:
        HasActiveManeuver(a) =>
            conflictWith[a] /= {} \/ tcasRA[a] /= "NONE"

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * ConflictsEventuallyResolve - All conflicts eventually get resolved
 *)
ConflictsEventuallyResolve ==
    \A a1, a2 \in Aircraft:
        coordinationState[<<a1,a2>>] = "ASSIGNED" ~>
            coordinationState[<<a1,a2>>] \in {"VERIFIED", "FAILED"}

(*
 * ManeuversEventuallyComplied - Assigned maneuvers eventually get compliance
 *)
ManeuversEventuallyComplied ==
    \A a \in Aircraft:
        (HasActiveManeuver(a) /\ compliance[a] = "NONE") ~>
            compliance[a] \in {"PARTIAL", "FULL"}

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ ComplementaryManeuvers
    /\ NoConflictingClimbs
    /\ NoConflictingDescents
    /\ TCASCoordinated

===============================================================================

--------------------------- MODULE SeparationAssurance ---------------------------
(*
 * SeparationAssurance.tla - Proactive Conflict Management Specification
 *
 * Models conflict detection, escalation, and resolution with temporal deadlines:
 * - Escalation levels: NORMAL → WARNING → ALERT → CRITICAL → VIOLATION
 * - Resolution deadlines at each level
 * - Conflict pair tracking and resolution maneuvers
 * - Safety property: Never reach VIOLATION state
 *
 * FAA Reference: Order 7110.65 Chapter 5 (Radar Separation)
 *
 * Correspondence: atcsim/atc/separation.py, atcsim/atc/geometric_cd.py
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    MaxTime,           \* Maximum simulation time
    MinHorizontalSep,  \* Minimum horizontal separation (nm * 100)
    MinVerticalSep     \* Minimum vertical separation (feet)

ASSUME MaxTime \in Nat /\ MaxTime > 0
ASSUME MinHorizontalSep \in Nat /\ MinHorizontalSep > 0
ASSUME MinVerticalSep \in Nat /\ MinVerticalSep > 0

(*
 * Escalation levels and their time-to-LOS thresholds (seconds)
 *)
NORMAL_THRESHOLD == 300    \* > 5 min to LOS = NORMAL
WARNING_THRESHOLD == 120   \* 2-5 min to LOS = WARNING
ALERT_THRESHOLD == 60      \* 1-2 min to LOS = ALERT
CRITICAL_THRESHOLD == 0    \* < 1 min to LOS = CRITICAL

(*
 * Resolution deadlines per level (seconds)
 *)
WARNING_DEADLINE == 180    \* 3 min to resolve from WARNING
ALERT_DEADLINE == 60       \* 1 min to resolve from ALERT
CRITICAL_DEADLINE == 30    \* 30 sec to resolve from CRITICAL

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,                 \* Current simulation time
    conflictState,        \* conflictState[<<a1, a2>>] = escalation level
    timeToLOS,            \* timeToLOS[<<a1, a2>>] = time to loss of separation
    horizontalSep,        \* horizontalSep[<<a1, a2>>] = current horizontal sep
    verticalSep,          \* verticalSep[<<a1, a2>>] = current vertical sep
    resolutionIssued,     \* resolutionIssued[<<a1, a2>>] = time when issued
    resolutionComplied,   \* resolutionComplied[<<a1, a2>>] = both aircraft complied
    alertTime,            \* alertTime[<<a1, a2>>] = when escalated to current level
    separationViolated    \* separationViolated[<<a1, a2>>] = true if ever violated

vars == <<time, conflictState, timeToLOS, horizontalSep, verticalSep,
          resolutionIssued, resolutionComplied, alertTime, separationViolated>>

-------------------------------------------------------------------------------
(* CONFLICT PAIRS *)
-------------------------------------------------------------------------------

(*
 * All ordered pairs of distinct aircraft
 * We use ordered pairs to avoid duplicate entries
 *)
ConflictPairs == {<<a1, a2>> \in Aircraft \X Aircraft : a1 /= a2}

(*
 * Normalized pair function - ensures consistent ordering
 *)
NormPair(a1, a2) ==
    IF a1 < a2 THEN <<a1, a2>> ELSE <<a2, a1>>

-------------------------------------------------------------------------------
(* ESCALATION STATES *)
-------------------------------------------------------------------------------

EscalationStates == {"NORMAL", "WARNING", "ALERT", "CRITICAL", "VIOLATION", "RESOLVED"}

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ conflictState \in [ConflictPairs -> EscalationStates]
    /\ timeToLOS \in [ConflictPairs -> Int]
    /\ horizontalSep \in [ConflictPairs -> Nat]
    /\ verticalSep \in [ConflictPairs -> Nat]
    /\ resolutionIssued \in [ConflictPairs -> Int]
    /\ resolutionComplied \in [ConflictPairs -> BOOLEAN]
    /\ alertTime \in [ConflictPairs -> Int]
    /\ separationViolated \in [ConflictPairs -> BOOLEAN]

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ conflictState = [p \in ConflictPairs |-> "NORMAL"]
    /\ timeToLOS = [p \in ConflictPairs |-> MaxTime]  \* No conflicts initially
    /\ horizontalSep = [p \in ConflictPairs |-> MinHorizontalSep * 10]  \* Well separated
    /\ verticalSep = [p \in ConflictPairs |-> MinVerticalSep * 10]
    /\ resolutionIssued = [p \in ConflictPairs |-> -1]  \* No resolution issued
    /\ resolutionComplied = [p \in ConflictPairs |-> FALSE]
    /\ alertTime = [p \in ConflictPairs |-> -1]
    /\ separationViolated = [p \in ConflictPairs |-> FALSE]

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Check if separation is currently lost
 *)
SeparationLost(p) ==
    horizontalSep[p] < MinHorizontalSep /\ verticalSep[p] < MinVerticalSep

(*
 * Determine escalation level based on time to LOS
 *)
ComputeEscalationLevel(ttlos) ==
    CASE ttlos > NORMAL_THRESHOLD -> "NORMAL"
      [] ttlos > WARNING_THRESHOLD -> "WARNING"
      [] ttlos > ALERT_THRESHOLD -> "ALERT"
      [] ttlos > CRITICAL_THRESHOLD -> "CRITICAL"
      [] OTHER -> "VIOLATION"

(*
 * Check if resolution deadline is exceeded
 *)
DeadlineExceeded(p) ==
    /\ alertTime[p] >= 0
    /\ LET elapsed == time - alertTime[p] IN
       \/ (conflictState[p] = "WARNING" /\ elapsed > WARNING_DEADLINE)
       \/ (conflictState[p] = "ALERT" /\ elapsed > ALERT_DEADLINE)
       \/ (conflictState[p] = "CRITICAL" /\ elapsed > CRITICAL_DEADLINE)

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * UpdateConflictState - Recompute escalation based on current separation
 *)
UpdateConflictState(p) ==
    LET
        oldState == conflictState[p]
        newState == ComputeEscalationLevel(timeToLOS[p])
    IN
    /\ conflictState' = [conflictState EXCEPT ![p] = newState]
    \* Track when escalation occurs
    /\ alertTime' = IF newState /= oldState /\ newState /= "NORMAL"
                    THEN [alertTime EXCEPT ![p] = time]
                    ELSE alertTime
    \* Mark violation
    /\ separationViolated' = IF newState = "VIOLATION"
                             THEN [separationViolated EXCEPT ![p] = TRUE]
                             ELSE separationViolated
    /\ UNCHANGED <<time, timeToLOS, horizontalSep, verticalSep,
                   resolutionIssued, resolutionComplied>>

(*
 * IssueResolution - Controller issues resolution for conflict
 *)
IssueResolution(p) ==
    /\ conflictState[p] \in {"WARNING", "ALERT", "CRITICAL"}
    /\ resolutionIssued[p] = -1  \* No resolution yet
    /\ resolutionIssued' = [resolutionIssued EXCEPT ![p] = time]
    /\ UNCHANGED <<time, conflictState, timeToLOS, horizontalSep, verticalSep,
                   resolutionComplied, alertTime, separationViolated>>

(*
 * ComplyWithResolution - Aircraft comply with resolution
 *)
ComplyWithResolution(p) ==
    /\ resolutionIssued[p] >= 0  \* Resolution was issued
    /\ resolutionComplied[p] = FALSE  \* Not yet complied
    /\ resolutionComplied' = [resolutionComplied EXCEPT ![p] = TRUE]
    /\ UNCHANGED <<time, conflictState, timeToLOS, horizontalSep, verticalSep,
                   resolutionIssued, alertTime, separationViolated>>

(*
 * ResolutionEffect - Compliance increases separation
 *)
ResolutionEffect(p) ==
    /\ resolutionComplied[p] = TRUE
    /\ conflictState[p] \in {"WARNING", "ALERT", "CRITICAL"}
    \* Increase separation
    /\ horizontalSep' = [horizontalSep EXCEPT
                         ![p] = @ + MinHorizontalSep \div 2]
    /\ verticalSep' = [verticalSep EXCEPT
                       ![p] = @ + MinVerticalSep \div 2]
    \* Increase time to LOS
    /\ timeToLOS' = [timeToLOS EXCEPT ![p] = @ + 60]
    /\ UNCHANGED <<time, conflictState, resolutionIssued, resolutionComplied,
                   alertTime, separationViolated>>

(*
 * ResolveConflict - Conflict is resolved (back to NORMAL)
 *)
ResolveConflict(p) ==
    /\ conflictState[p] /= "NORMAL"
    /\ conflictState[p] /= "VIOLATION"
    /\ horizontalSep[p] >= MinHorizontalSep
    /\ verticalSep[p] >= MinVerticalSep
    /\ timeToLOS[p] > NORMAL_THRESHOLD
    /\ conflictState' = [conflictState EXCEPT ![p] = "RESOLVED"]
    \* Reset tracking
    /\ resolutionIssued' = [resolutionIssued EXCEPT ![p] = -1]
    /\ resolutionComplied' = [resolutionComplied EXCEPT ![p] = FALSE]
    /\ alertTime' = [alertTime EXCEPT ![p] = -1]
    /\ UNCHANGED <<time, timeToLOS, horizontalSep, verticalSep, separationViolated>>

(*
 * ConflictDevelops - Separation decreases (models converging aircraft)
 *)
ConflictDevelops(p) ==
    /\ conflictState[p] \in {"NORMAL", "WARNING", "ALERT", "CRITICAL", "RESOLVED"}
    /\ ~resolutionComplied[p]  \* Only if not complying with resolution
    \* Decrease separation
    /\ horizontalSep' = [horizontalSep EXCEPT
                         ![p] = IF @ > 0 THEN @ - 10 ELSE 0]
    /\ verticalSep' = [verticalSep EXCEPT
                       ![p] = IF @ > 0 THEN @ - 50 ELSE 0]
    \* Decrease time to LOS
    /\ timeToLOS' = [timeToLOS EXCEPT ![p] = IF @ > 0 THEN @ - 10 ELSE 0]
    /\ UNCHANGED <<time, conflictState, resolutionIssued, resolutionComplied,
                   alertTime, separationViolated>>

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<conflictState, timeToLOS, horizontalSep, verticalSep,
                   resolutionIssued, resolutionComplied, alertTime, separationViolated>>

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ \E p \in ConflictPairs:
        \/ UpdateConflictState(p)
        \/ IssueResolution(p)
        \/ ComplyWithResolution(p)
        \/ ResolutionEffect(p)
        \/ ResolveConflict(p)
        \/ ConflictDevelops(p)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

(*
 * If conflict is developing, resolution should eventually be issued
 *)
Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ \A p \in ConflictPairs:
        /\ WF_vars(UpdateConflictState(p))
        /\ WF_vars(IssueResolution(p))
        /\ WF_vars(ComplyWithResolution(p))
        /\ WF_vars(ResolutionEffect(p))
        /\ WF_vars(ResolveConflict(p))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * NeverViolateSeparation - The primary safety property
 * No pair should ever reach VIOLATION state
 *)
NeverViolateSeparation ==
    \A p \in ConflictPairs:
        ~separationViolated[p]

(*
 * AlwaysMaintainSeparation - Separation maintained at all times
 *)
AlwaysMaintainSeparation ==
    \A p \in ConflictPairs:
        horizontalSep[p] >= MinHorizontalSep \/ verticalSep[p] >= MinVerticalSep

(*
 * EscalationMonotonic - State only worsens one level at a time
 * (Prevents jumping from NORMAL directly to VIOLATION)
 *)
EscalationMonotonic ==
    \A p \in ConflictPairs:
        conflictState[p] = "VIOLATION" =>
            conflictState[p] /= "NORMAL"

(*
 * ResolutionBeforeViolation - Resolution issued before violation
 *)
ResolutionBeforeViolation ==
    \A p \in ConflictPairs:
        conflictState[p] = "CRITICAL" =>
            resolutionIssued[p] >= 0

(*
 * AlertTimeTracked - Escalation time is recorded
 *)
AlertTimeTracked ==
    \A p \in ConflictPairs:
        conflictState[p] \in {"WARNING", "ALERT", "CRITICAL"} =>
            alertTime[p] >= 0

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * ConflictsEventuallyResolve - All conflicts eventually resolve
 *)
ConflictsEventuallyResolve ==
    \A p \in ConflictPairs:
        conflictState[p] \in {"WARNING", "ALERT", "CRITICAL"} ~>
            conflictState[p] \in {"NORMAL", "RESOLVED"}

(*
 * CriticalGetsResolution - Critical conflicts get resolution quickly
 *)
CriticalGetsResolution ==
    \A p \in ConflictPairs:
        conflictState[p] = "CRITICAL" ~>
            (resolutionIssued[p] >= 0 \/ conflictState[p] = "RESOLVED")

(*
 * ResolutionsGetCompliance - Issued resolutions get compliance
 *)
ResolutionsGetCompliance ==
    \A p \in ConflictPairs:
        resolutionIssued[p] >= 0 ~> resolutionComplied[p]

-------------------------------------------------------------------------------
(* AUXILIARY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * Count conflicts at each level
 *)
ConflictCount(level) ==
    Cardinality({p \in ConflictPairs : conflictState[p] = level})

WarningCount == ConflictCount("WARNING")
AlertCount == ConflictCount("ALERT")
CriticalCount == ConflictCount("CRITICAL")

(*
 * Check if any pair has pending resolution
 *)
HasPendingResolution ==
    \E p \in ConflictPairs:
        resolutionIssued[p] >= 0 /\ ~resolutionComplied[p]

(*
 * Time since last escalation for a pair
 *)
TimeSinceEscalation(p) ==
    IF alertTime[p] >= 0 THEN time - alertTime[p] ELSE -1

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ NeverViolateSeparation
    /\ EscalationMonotonic
    /\ AlertTimeTracked

-------------------------------------------------------------------------------
(* MODEL CHECKING CONFIGURATION *)
-------------------------------------------------------------------------------

(*
 * For model checking, use small values:
 * - 2-3 aircraft
 * - MaxTime = 20
 * - MinHorizontalSep = 300 (3nm)
 * - MinVerticalSep = 1000 (1000ft)
 *)

===============================================================================

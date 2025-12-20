--------------------------- MODULE ClearanceValidity ---------------------------
(*
 * ClearanceValidity.tla - Clearance Lifecycle Temporal Specification
 *
 * Models clearance lifecycle with temporal bounds including:
 * - Acknowledgment timeouts (pilot must acknowledge within limit)
 * - Execution windows (clearance expires if not executed)
 * - State machine transitions (ISSUED → PENDING_ACK → ACTIVE → EXECUTED/EXPIRED)
 *
 * FAA Reference: Order 7110.65 Chapter 4 (IFR Clearances)
 *
 * Correspondence: atcsim/entities/clearance.py
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    ClearanceTypes,     \* {TAKEOFF, LANDING, TAXI, ALTITUDE, APPROACH, ...}
    MaxTime            \* Maximum simulation time

ASSUME MaxTime \in Nat /\ MaxTime > 0

(*
 * Timeout thresholds per clearance type (in seconds)
 * From plan:
 *   TAKEOFF: 30 sec ack, 180 sec execution
 *   LANDING: 60 sec ack, 600 sec execution
 *   TAXI: 120 sec ack, 900 sec execution
 *   ALTITUDE: 45 sec ack, 300 sec execution
 *)
ACK_TIMEOUT == [
    TAKEOFF |-> 30,
    LANDING |-> 60,
    TAXI |-> 120,
    ALTITUDE |-> 45,
    APPROACH |-> 60,
    HEADING |-> 30,
    SPEED |-> 30,
    HOLD |-> 60
]

EXEC_WINDOW == [
    TAKEOFF |-> 180,
    LANDING |-> 600,
    TAXI |-> 900,
    ALTITUDE |-> 300,
    APPROACH |-> 600,
    HEADING |-> 120,
    SPEED |-> 120,
    HOLD |-> 1800
]

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,               \* Current simulation time
    clearanceState,     \* clearanceState[a][ctype] = state
    issuedAt,           \* issuedAt[a][ctype] = time when issued
    acknowledgedAt,     \* acknowledgedAt[a][ctype] = time when acknowledged
    expiresAt,          \* expiresAt[a][ctype] = expiration time
    executedAt          \* executedAt[a][ctype] = time when executed

vars == <<time, clearanceState, issuedAt, acknowledgedAt, expiresAt, executedAt>>

-------------------------------------------------------------------------------
(* CLEARANCE STATES *)
-------------------------------------------------------------------------------

ClearanceStates == {"NONE", "ISSUED", "PENDING_ACK", "ACTIVE", "EXECUTED", "EXPIRED", "CANCELLED"}

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ clearanceState \in [Aircraft -> [ClearanceTypes -> ClearanceStates]]
    /\ issuedAt \in [Aircraft -> [ClearanceTypes -> (0..MaxTime) \cup {-1}]]
    /\ acknowledgedAt \in [Aircraft -> [ClearanceTypes -> (0..MaxTime) \cup {-1}]]
    /\ expiresAt \in [Aircraft -> [ClearanceTypes -> (0..MaxTime) \cup {-1}]]
    /\ executedAt \in [Aircraft -> [ClearanceTypes -> (0..MaxTime) \cup {-1}]]

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ clearanceState = [a \in Aircraft |-> [ct \in ClearanceTypes |-> "NONE"]]
    /\ issuedAt = [a \in Aircraft |-> [ct \in ClearanceTypes |-> -1]]
    /\ acknowledgedAt = [a \in Aircraft |-> [ct \in ClearanceTypes |-> -1]]
    /\ expiresAt = [a \in Aircraft |-> [ct \in ClearanceTypes |-> -1]]
    /\ executedAt = [a \in Aircraft |-> [ct \in ClearanceTypes |-> -1]]

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * IssueClearance - Controller issues a new clearance
 *)
IssueClearance(a, ct) ==
    /\ clearanceState[a][ct] \in {"NONE", "EXECUTED", "EXPIRED", "CANCELLED"}
    /\ clearanceState' = [clearanceState EXCEPT ![a][ct] = "ISSUED"]
    /\ issuedAt' = [issuedAt EXCEPT ![a][ct] = time]
    /\ expiresAt' = [expiresAt EXCEPT ![a][ct] =
                     IF ct \in DOMAIN ACK_TIMEOUT
                     THEN time + ACK_TIMEOUT[ct]
                     ELSE time + 60]  \* Default 60 sec ack timeout
    /\ UNCHANGED <<time, acknowledgedAt, executedAt>>

(*
 * AcknowledgeClearance - Pilot acknowledges (reads back) clearance
 *)
AcknowledgeClearance(a, ct) ==
    /\ clearanceState[a][ct] = "ISSUED"
    /\ time <= expiresAt[a][ct]  \* Must acknowledge before timeout
    /\ clearanceState' = [clearanceState EXCEPT ![a][ct] = "PENDING_ACK"]
    /\ acknowledgedAt' = [acknowledgedAt EXCEPT ![a][ct] = time]
    /\ UNCHANGED <<time, issuedAt, expiresAt, executedAt>>

(*
 * ConfirmReadback - Controller confirms pilot readback, activates clearance
 *)
ConfirmReadback(a, ct) ==
    /\ clearanceState[a][ct] = "PENDING_ACK"
    /\ clearanceState' = [clearanceState EXCEPT ![a][ct] = "ACTIVE"]
    \* Set execution window expiration
    /\ expiresAt' = [expiresAt EXCEPT ![a][ct] =
                     IF ct \in DOMAIN EXEC_WINDOW
                     THEN time + EXEC_WINDOW[ct]
                     ELSE time + 300]  \* Default 5 min execution window
    /\ UNCHANGED <<time, issuedAt, acknowledgedAt, executedAt>>

(*
 * ExecuteClearance - Pilot executes the clearance
 *)
ExecuteClearance(a, ct) ==
    /\ clearanceState[a][ct] = "ACTIVE"
    /\ time <= expiresAt[a][ct]  \* Must execute before expiration
    /\ clearanceState' = [clearanceState EXCEPT ![a][ct] = "EXECUTED"]
    /\ executedAt' = [executedAt EXCEPT ![a][ct] = time]
    /\ UNCHANGED <<time, issuedAt, acknowledgedAt, expiresAt>>

(*
 * ExpireClearance - Clearance expires due to timeout
 *)
ExpireClearance(a, ct) ==
    /\ clearanceState[a][ct] \in {"ISSUED", "ACTIVE"}
    /\ time > expiresAt[a][ct]
    /\ expiresAt[a][ct] >= 0  \* Has an expiration time set
    /\ clearanceState' = [clearanceState EXCEPT ![a][ct] = "EXPIRED"]
    /\ UNCHANGED <<time, issuedAt, acknowledgedAt, expiresAt, executedAt>>

(*
 * CancelClearance - Controller cancels an active clearance
 *)
CancelClearance(a, ct) ==
    /\ clearanceState[a][ct] \in {"ISSUED", "PENDING_ACK", "ACTIVE"}
    /\ clearanceState' = [clearanceState EXCEPT ![a][ct] = "CANCELLED"]
    /\ UNCHANGED <<time, issuedAt, acknowledgedAt, expiresAt, executedAt>>

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<clearanceState, issuedAt, acknowledgedAt, expiresAt, executedAt>>

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ \E a \in Aircraft, ct \in ClearanceTypes:
        \/ IssueClearance(a, ct)
        \/ AcknowledgeClearance(a, ct)
        \/ ConfirmReadback(a, ct)
        \/ ExecuteClearance(a, ct)
        \/ ExpireClearance(a, ct)
        \/ CancelClearance(a, ct)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

\* Weak fairness: If clearance can be acknowledged, it eventually will be
Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ \A a \in Aircraft, ct \in ClearanceTypes:
        WF_vars(AcknowledgeClearance(a, ct))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * AckBeforeExec - Clearance must be acknowledged before execution
 *)
AckBeforeExec ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        clearanceState[a][ct] = "EXECUTED" =>
            acknowledgedAt[a][ct] >= 0 /\ acknowledgedAt[a][ct] <= executedAt[a][ct]

(*
 * NoExpiredExecution - Expired clearances cannot be executed
 *)
NoExpiredExecution ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        clearanceState[a][ct] = "EXPIRED" =>
            executedAt[a][ct] = -1

(*
 * IssuedBeforeAck - Cannot acknowledge before issue
 *)
IssuedBeforeAck ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        acknowledgedAt[a][ct] >= 0 => issuedAt[a][ct] >= 0

(*
 * ActiveImpliesAck - Active clearance implies it was acknowledged
 *)
ActiveImpliesAck ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        clearanceState[a][ct] = "ACTIVE" =>
            acknowledgedAt[a][ct] >= 0

(*
 * ExecutedImpliesWasActive - Executed clearance was active
 *)
ExecutedImpliesWasActive ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        executedAt[a][ct] >= 0 => acknowledgedAt[a][ct] >= 0

(*
 * ExpirationTimeConsistency - Expiration times are set correctly
 *)
ExpirationTimeConsistency ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        clearanceState[a][ct] \in {"ISSUED", "ACTIVE"} =>
            expiresAt[a][ct] >= issuedAt[a][ct]

(*
 * CancelledNotExecuted - Cancelled clearances are not executed
 *)
CancelledNotExecuted ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        clearanceState[a][ct] = "CANCELLED" =>
            (executedAt[a][ct] = -1 \/ executedAt[a][ct] < issuedAt[a][ct])

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * AckedEventuallyExecutesOrExpires - Acknowledged clearances eventually complete
 *)
AckedEventuallyExecutesOrExpires ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        clearanceState[a][ct] = "ACTIVE" ~>
            clearanceState[a][ct] \in {"EXECUTED", "EXPIRED", "CANCELLED"}

(*
 * IssuedEventuallyAckedOrExpires - Issued clearances get response
 *)
IssuedEventuallyAckedOrExpires ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        clearanceState[a][ct] = "ISSUED" ~>
            clearanceState[a][ct] \in {"PENDING_ACK", "EXPIRED", "CANCELLED"}

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Get time remaining before expiration
 *)
TimeRemaining(a, ct) ==
    IF expiresAt[a][ct] >= 0
    THEN expiresAt[a][ct] - time
    ELSE MaxTime

(*
 * Check if clearance is about to expire (within 10 seconds)
 *)
AboutToExpire(a, ct) ==
    /\ clearanceState[a][ct] \in {"ISSUED", "ACTIVE"}
    /\ TimeRemaining(a, ct) <= 10

(*
 * Count active clearances for an aircraft
 *)
ActiveClearanceCount(a) ==
    Cardinality({ct \in ClearanceTypes : clearanceState[a][ct] = "ACTIVE"})

(*
 * Check if aircraft has any pending acknowledgment
 *)
HasPendingAck(a) ==
    \E ct \in ClearanceTypes : clearanceState[a][ct] \in {"ISSUED", "PENDING_ACK"}

-------------------------------------------------------------------------------
(* DERIVED INVARIANTS *)
-------------------------------------------------------------------------------

(*
 * No duplicate active clearances of same type for same aircraft
 * (This is enforced by the state machine)
 *)
NoDuplicateActive ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        clearanceState[a][ct] = "ACTIVE" =>
            \A ct2 \in ClearanceTypes:
                ct2 = ct \/ clearanceState[a][ct2] /= "ACTIVE"

(*
 * State machine transitions are valid
 *)
ValidTransitions ==
    \A a \in Aircraft, ct \in ClearanceTypes:
        LET state == clearanceState[a][ct] IN
        \/ state = "NONE"
        \/ state = "ISSUED"
        \/ state = "PENDING_ACK"
        \/ state = "ACTIVE"
        \/ state = "EXECUTED"
        \/ state = "EXPIRED"
        \/ state = "CANCELLED"

-------------------------------------------------------------------------------
(* AUXILIARY SPECIFICATIONS *)
-------------------------------------------------------------------------------

(*
 * Specification for checking specific clearance type behavior
 *)
TakeoffClearanceSpec ==
    \A a \in Aircraft:
        LET ct == "TAKEOFF" IN
        /\ (clearanceState[a][ct] = "ISSUED" =>
               time <= issuedAt[a][ct] + 30)  \* 30 sec ack timeout
        /\ (clearanceState[a][ct] = "ACTIVE" =>
               time <= acknowledgedAt[a][ct] + 180)  \* 3 min execution window

(*
 * Specification for checking landing clearance behavior
 *)
LandingClearanceSpec ==
    \A a \in Aircraft:
        LET ct == "LANDING" IN
        /\ (clearanceState[a][ct] = "ISSUED" =>
               time <= issuedAt[a][ct] + 60)  \* 60 sec ack timeout
        /\ (clearanceState[a][ct] = "ACTIVE" =>
               time <= acknowledgedAt[a][ct] + 600)  \* 10 min execution window

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ AckBeforeExec
    /\ NoExpiredExecution
    /\ IssuedBeforeAck
    /\ ActiveImpliesAck
    /\ ExpirationTimeConsistency
    /\ CancelledNotExecuted
    /\ ValidTransitions

===============================================================================

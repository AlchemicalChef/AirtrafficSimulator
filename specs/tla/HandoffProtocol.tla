--------------------------- MODULE HandoffProtocol ---------------------------
(***************************************************************************
 * HandoffProtocol - Formal specification of ATC controller handoff
 *
 * This module models the transfer of control responsibility for aircraft
 * between controller positions (e.g., Tower -> TRACON -> Center).
 *
 * Correspondence: src/atcsim/atc/controller.py (Handoff, HandoffManager)
 *
 * Safety Properties:
 *   - UniqueOwnership: Every aircraft has exactly one controlling position
 *   - NoOrphanAircraft: No aircraft without a controller
 *   - BoundedPendingTime: No handoff remains pending beyond timeout + retries
 *
 * Liveness Properties:
 *   - HandoffCompletion: Every initiated handoff eventually completes or is rejected
 *   - PendingEventuallyResolves: Pending handoffs eventually complete, timeout, or cancel
 *
 * Deadlock Freedom:
 *   - NoDeadlock: The system can always make progress
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,         \* Set of aircraft callsigns
    Positions,        \* Set of controller positions (e.g., "LC1", "APP", "DEP")
    MaxTime,          \* Maximum simulation time for bounded model checking
    NULL,             \* Sentinel value for "no handoff in progress"
    HANDOFF_TIMEOUT,  \* Time units before a pending handoff times out
    MAX_RETRIES       \* Maximum number of retry attempts before cancellation

VARIABLES
    ownership,      \* ownership[a] = position that controls aircraft a
    handoffs,       \* handoffs[a] = current handoff state for aircraft a (or NULL)
    radarIdent,     \* radarIdent[a] = set of positions that have radar identified aircraft a
    time,           \* Simulation time counter
    pending         \* Set of pending handoff requests

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Handoff states (COMPLETE is implicit - handoff is cleared when complete)
\* Added CANCELLED state for handoffs that exceed max retries
HandoffStates == {"INITIATED", "ACCEPTED", "FREQ_ISSUED", "REJECTED", "CANCELLED"}

\* A handoff record - now includes retry_count for timeout handling
HandoffRecord == [
    from: Positions,
    to: Positions,
    state: HandoffStates,
    initiated_at: 0..MaxTime,
    accepted_at: (0..MaxTime) \cup {-1},
    completed_at: (0..MaxTime) \cup {-1},
    retry_count: 0..MAX_RETRIES,
    last_attempt_at: 0..MaxTime    \* Time of last initiation/retry attempt
]

\* NULL is now defined as a CONSTANT - configure in TLC as model value

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ ownership \in [Aircraft -> Positions]
    /\ \A a \in Aircraft:
        handoffs[a] = NULL \/ handoffs[a] \in HandoffRecord
    /\ radarIdent \in [Aircraft -> SUBSET Positions]
    /\ time \in Nat
    /\ time <= MaxTime
    /\ pending \subseteq Aircraft

(***************************************************************************
 * Helper Operators
 ***************************************************************************)

\* Check if a handoff has timed out (time since last attempt exceeds timeout)
IsTimedOut(a) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].state = "INITIATED"
    /\ time - handoffs[a].last_attempt_at >= HANDOFF_TIMEOUT

\* Check if a handoff can be retried (hasn't exceeded max retries)
CanRetry(a) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].retry_count < MAX_RETRIES

\* Check if a handoff has exhausted all retries
RetriesExhausted(a) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].retry_count >= MAX_RETRIES

\* Calculate the maximum time a handoff can remain pending
\* (initial attempt + all retries, each with timeout period)
MaxPendingTime == (MAX_RETRIES + 1) * HANDOFF_TIMEOUT

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ ownership \in [Aircraft -> Positions]  \* Non-deterministic initial assignment
    /\ handoffs = [a \in Aircraft |-> NULL]   \* No handoffs in progress
    /\ radarIdent = [a \in Aircraft |-> {ownership[a]}]  \* Initially identified by owner
    /\ time = 0
    /\ pending = {}

(***************************************************************************
 * Actions
 ***************************************************************************)

\* Controller q establishes radar identification of aircraft a
\* (Required before receiving controller can accept handoff)
RadarIdentify(a, q) ==
    /\ q \notin radarIdent[a]                 \* Not already identified
    /\ radarIdent' = [radarIdent EXCEPT ![a] = @ \cup {q}]
    /\ UNCHANGED <<ownership, handoffs, pending, time>>

\* Controller p initiates handoff of aircraft a to controller q
\* PRECONDITION: Receiving controller q must have radar identified aircraft a
InitiateHandoff(a, p, q) ==
    /\ ownership[a] = p                       \* p must currently own the aircraft
    /\ handoffs[a] = NULL                     \* No handoff already in progress
    /\ p /= q                                 \* Can't handoff to self
    /\ q \in radarIdent[a]                    \* CRITICAL: q must have radar identified a
    /\ handoffs' = [handoffs EXCEPT ![a] = [
            from |-> p,
            to |-> q,
            state |-> "INITIATED",
            initiated_at |-> time,
            accepted_at |-> -1,
            completed_at |-> -1,
            retry_count |-> 0,
            last_attempt_at |-> time
       ]]
    /\ pending' = pending \cup {a}
    /\ UNCHANGED <<ownership, radarIdent, time>>

\* Receiving controller q accepts the handoff
AcceptHandoff(a, q) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].state = "INITIATED"
    /\ handoffs[a].to = q                     \* q is the intended recipient
    /\ handoffs' = [handoffs EXCEPT ![a] = [
            @ EXCEPT !.state = "ACCEPTED",
                     !.accepted_at = time
       ]]
    /\ UNCHANGED <<ownership, radarIdent, pending, time>>

\* Transferring controller issues frequency change to pilot
IssueFrequencyChange(a, p) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].state = "ACCEPTED"
    /\ handoffs[a].from = p                   \* p is the transferring controller
    /\ handoffs' = [handoffs EXCEPT ![a] = [
            @ EXCEPT !.state = "FREQ_ISSUED"
       ]]
    /\ UNCHANGED <<ownership, radarIdent, pending, time>>

\* Pilot checks in on new frequency, completing the handoff
CompleteHandoff(a, q) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].state = "FREQ_ISSUED"
    /\ handoffs[a].to = q
    \* Transfer ownership
    /\ ownership' = [ownership EXCEPT ![a] = q]
    /\ handoffs' = [handoffs EXCEPT ![a] = NULL]
    /\ pending' = pending \ {a}
    /\ UNCHANGED <<radarIdent, time>>

\* Receiving controller rejects the handoff
RejectHandoff(a, q, reason) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].state = "INITIATED"
    /\ handoffs[a].to = q
    /\ handoffs' = [handoffs EXCEPT ![a] = [
            @ EXCEPT !.state = "REJECTED"
       ]]
    /\ UNCHANGED <<ownership, radarIdent, pending, time>>

\* Clear a rejected handoff (return to normal state)
ClearRejectedHandoff(a) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].state = "REJECTED"
    /\ handoffs' = [handoffs EXCEPT ![a] = NULL]
    /\ pending' = pending \ {a}
    /\ UNCHANGED <<ownership, radarIdent, time>>

\* Clear a cancelled handoff (return to normal state)
ClearCancelledHandoff(a) ==
    /\ handoffs[a] /= NULL
    /\ handoffs[a].state = "CANCELLED"
    /\ handoffs' = [handoffs EXCEPT ![a] = NULL]
    /\ pending' = pending \ {a}
    /\ UNCHANGED <<ownership, radarIdent, time>>

(***************************************************************************
 * Timeout Handling Actions
 ***************************************************************************)

\* Retry a timed-out handoff (if retries remaining)
\* This resets the handoff to INITIATED state with incremented retry count
RetryHandoff(a) ==
    /\ IsTimedOut(a)
    /\ CanRetry(a)
    /\ handoffs' = [handoffs EXCEPT ![a] = [
            @ EXCEPT !.state = "INITIATED",
                     !.retry_count = @ + 1,
                     !.last_attempt_at = time
       ]]
    /\ UNCHANGED <<ownership, radarIdent, pending, time>>

\* Cancel a handoff after max retries exhausted
\* Aircraft remains with original controller
CancelHandoff(a) ==
    /\ IsTimedOut(a)
    /\ RetriesExhausted(a)
    /\ handoffs' = [handoffs EXCEPT ![a] = [
            @ EXCEPT !.state = "CANCELLED"
       ]]
    /\ UNCHANGED <<ownership, radarIdent, pending, time>>

\* Combined timeout action: either retry or cancel based on retry count
TimeoutHandoff(a) ==
    \/ RetryHandoff(a)
    \/ CancelHandoff(a)

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<ownership, handoffs, radarIdent, pending>>

(***************************************************************************
 * Complete Specification
 ***************************************************************************)

Next ==
    \/ \E a \in Aircraft, q \in Positions:
        RadarIdentify(a, q)
    \/ \E a \in Aircraft, p \in Positions, q \in Positions:
        InitiateHandoff(a, p, q)
    \/ \E a \in Aircraft, q \in Positions:
        AcceptHandoff(a, q)
    \/ \E a \in Aircraft, p \in Positions:
        IssueFrequencyChange(a, p)
    \/ \E a \in Aircraft, q \in Positions:
        CompleteHandoff(a, q)
    \/ \E a \in Aircraft, q \in Positions:
        RejectHandoff(a, q, "workload")
    \/ \E a \in Aircraft:
        ClearRejectedHandoff(a)
    \/ \E a \in Aircraft:
        ClearCancelledHandoff(a)
    \/ \E a \in Aircraft:
        TimeoutHandoff(a)
    \/ Tick

vars == <<ownership, handoffs, radarIdent, time, pending>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* Every aircraft has exactly one controller
\* NOTE: This is trivially true given ownership \in [Aircraft -> Positions]
\* because each aircraft maps to exactly one position by definition.
\* Included for documentation and to catch any future changes that might break this.
UniqueOwnership ==
    \A a \in Aircraft:
        Cardinality({p \in Positions: ownership[a] = p}) = 1

\* No aircraft is without a controller
NoOrphanAircraft ==
    \A a \in Aircraft: ownership[a] \in Positions

\* During handoff, the original controller retains responsibility until completion
ResponsibilityDuringHandoff ==
    \A a \in Aircraft:
        (handoffs[a] /= NULL /\ handoffs[a].state \in {"INITIATED", "ACCEPTED", "FREQ_ISSUED"})
            => ownership[a] = handoffs[a].from

\* A controller can only hand off aircraft they own
\* (handoff.from must match current ownership)
CanOnlyHandoffOwned ==
    \A a \in Aircraft:
        handoffs[a] /= NULL => handoffs[a].from = ownership[a]

\* CRITICAL: Receiving controller must have radar identified aircraft before handoff
\* (This is enforced in InitiateHandoff action, verified here as invariant)
RadarIdentRequired ==
    \A a \in Aircraft:
        handoffs[a] /= NULL => handoffs[a].to \in radarIdent[a]

\* NEW: Bounded pending time - handoffs cannot exceed maximum pending duration
\* A handoff that has been pending longer than (MAX_RETRIES + 1) * HANDOFF_TIMEOUT
\* must have either completed, been rejected, or been cancelled
BoundedPendingTime ==
    \A a \in Aircraft:
        (handoffs[a] /= NULL /\ handoffs[a].state = "INITIATED")
            => (time - handoffs[a].initiated_at <= MaxPendingTime)

\* NEW: Retry count is always within bounds
RetryCountBounded ==
    \A a \in Aircraft:
        handoffs[a] /= NULL => handoffs[a].retry_count <= MAX_RETRIES

\* Combined safety invariant
Safety ==
    /\ UniqueOwnership
    /\ NoOrphanAircraft
    /\ ResponsibilityDuringHandoff
    /\ RadarIdentRequired
    /\ BoundedPendingTime
    /\ RetryCountBounded

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Every initiated handoff eventually completes or is rejected or is cancelled
\* (Requires fairness assumptions)
HandoffEventuallyCompletes ==
    \A a \in Aircraft:
        (handoffs[a] /= NULL /\ handoffs[a].state = "INITIATED")
            ~> (handoffs[a] = NULL \/ handoffs[a].state \in {"REJECTED", "CANCELLED"})

\* No handoff stays pending forever
NoPermanentPending ==
    \A a \in Aircraft:
        a \in pending ~> a \notin pending

\* NEW: Pending handoffs eventually resolve (complete, timeout with cancel, or reject)
\* This is the key liveness property for timeout handling
PendingEventuallyResolves ==
    \A a \in Aircraft:
        (handoffs[a] /= NULL /\ handoffs[a].state = "INITIATED")
            ~> (handoffs[a] = NULL
                \/ handoffs[a].state = "REJECTED"
                \/ handoffs[a].state = "CANCELLED"
                \/ handoffs[a].state = "ACCEPTED")

\* NEW: A timed-out handoff is eventually handled (retried or cancelled)
TimeoutEventuallyHandled ==
    \A a \in Aircraft:
        IsTimedOut(a) ~> (~IsTimedOut(a) \/ handoffs[a].state = "CANCELLED")

(***************************************************************************
 * Deadlock Freedom
 ***************************************************************************)

\* The system can always make progress (either handoff progresses or time advances)
NoDeadlock ==
    \/ \E a \in Aircraft, q \in Positions:
        ENABLED RadarIdentify(a, q)
    \/ \E a \in Aircraft, p \in Positions, q \in Positions:
        ENABLED InitiateHandoff(a, p, q)
    \/ \E a \in Aircraft, q \in Positions:
        ENABLED AcceptHandoff(a, q)
    \/ \E a \in Aircraft, p \in Positions:
        ENABLED IssueFrequencyChange(a, p)
    \/ \E a \in Aircraft, q \in Positions:
        ENABLED CompleteHandoff(a, q)
    \/ \E a \in Aircraft, q \in Positions:
        ENABLED RejectHandoff(a, q, "workload")
    \/ \E a \in Aircraft:
        ENABLED ClearRejectedHandoff(a)
    \/ \E a \in Aircraft:
        ENABLED ClearCancelledHandoff(a)
    \/ \E a \in Aircraft:
        ENABLED TimeoutHandoff(a)
    \/ ENABLED Tick

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

\* Weak fairness: If an action is continuously enabled, it eventually happens
\* Added fairness for timeout handling actions
Fairness ==
    /\ WF_vars(Next)
    /\ \A a \in Aircraft, q \in Positions:
        WF_vars(AcceptHandoff(a, q) \/ RejectHandoff(a, q, "workload"))
    /\ \A a \in Aircraft, p \in Positions:
        WF_vars(IssueFrequencyChange(a, p))
    /\ \A a \in Aircraft, q \in Positions:
        WF_vars(CompleteHandoff(a, q))
    /\ \A a \in Aircraft:
        WF_vars(ClearRejectedHandoff(a))
    /\ \A a \in Aircraft:
        WF_vars(ClearCancelledHandoff(a))
    /\ \A a \in Aircraft:
        WF_vars(TimeoutHandoff(a))
    /\ WF_vars(Tick)  \* Time must eventually advance

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * To check this model:
 * 1. Create HandoffProtocol.cfg with:
 *    CONSTANTS
 *      Aircraft = {a1, a2}
 *      Positions = {Tower, Approach, Center}
 *      MaxTime = 20
 *      NULL = NULL (model value)
 *      HANDOFF_TIMEOUT = 3
 *      MAX_RETRIES = 2
 *
 *    SPECIFICATION Spec
 *    INVARIANTS TypeOK Safety CanOnlyHandoffOwned
 *    PROPERTIES HandoffEventuallyCompletes NoPermanentPending
 *               PendingEventuallyResolves TimeoutEventuallyHandled
 *
 * 2. Run TLC model checker
 *
 * Suggested constant values for tractable model checking:
 *   - Aircraft: 1-2 aircraft (state space grows rapidly)
 *   - Positions: 2-3 positions
 *   - MaxTime: 15-25 (enough for timeouts and retries)
 *   - HANDOFF_TIMEOUT: 2-3 (small for faster exploration)
 *   - MAX_RETRIES: 1-2 (limits retry state explosion)
 *
 * State space considerations:
 *   - Each retry adds states proportional to timeout period
 *   - Total states ~ O(|Aircraft| * |Positions|^2 * MaxTime * MAX_RETRIES)
 ***************************************************************************)

=============================================================================

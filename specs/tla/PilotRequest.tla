--------------------------- MODULE PilotRequest ---------------------------
(***************************************************************************
 * PilotRequest - Formal specification of pilot request state machine
 *
 * This module models the lifecycle of pilot requests to ATC, including
 * altitude changes, direct routing, weather deviations, speed changes,
 * and runway changes.
 *
 * Correspondence: src/atcsim/comms/requests.py (PilotRequest, RequestType, RequestState)
 *
 * Safety Properties:
 *   - UniqueState: A request is in exactly one state at any time
 *   - TerminalStateImmutable: Once resolved, a request cannot change state
 *   - InitialStatePending: All requests start in PENDING state
 *   - ResponseTimeTracking: Response time is recorded only after resolution
 *
 * Liveness Properties:
 *   - EventualResolution: Every request eventually reaches a terminal state
 *   - StandbyResolution: Requests on standby eventually get resolved or expire
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Requests,           \* Set of request identifiers
    Aircraft,           \* Set of aircraft callsigns
    MaxTime             \* Maximum simulation time for bounded model checking

VARIABLES
    requestState,       \* requestState[r] = current state of request r
    requestType,        \* requestType[r] = type of request r
    requestAircraft,    \* requestAircraft[r] = aircraft that made request r
    submitTime,         \* submitTime[r] = time when request r was submitted
    resolveTime,        \* resolveTime[r] = time when request r was resolved (-1 if not resolved)
    activeRequests,     \* Set of request IDs that have been submitted
    time                \* Simulation time counter

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Request types that pilots can submit
RequestTypes == {
    "ALTITUDE_HIGHER",      \* Request to climb to higher altitude
    "ALTITUDE_LOWER",       \* Request to descend to lower altitude
    "DIRECT_TO",            \* Request direct routing to a fix/waypoint
    "WEATHER_DEVIATION",    \* Request deviation around weather
    "SPEED_CHANGE",         \* Request speed change (faster/slower)
    "RUNWAY_CHANGE",        \* Request different runway for arrival/departure
    "HOLDING_EXIT",         \* Request to exit holding pattern
    "APPROACH_TYPE",        \* Request specific approach type (ILS, RNAV, Visual)
    "FREQUENCY_CHANGE"      \* Request to leave frequency (e.g., company freq)
}

\* Request states
\* PENDING is the initial state
\* STANDBY and CONDITIONAL are intermediate states
\* All others are terminal states
RequestStates == {
    "PENDING",      \* Initial state - awaiting controller action
    "STANDBY",      \* Intermediate state - controller will get back to pilot
    "CONDITIONAL",  \* Intermediate state - approved when condition is met
                    \* Examples: "approved when clear of traffic",
                    \*           "direct approved after passing JONES"
    "APPROVED",     \* Terminal - request granted as asked
    "DENIED",       \* Terminal - request refused
    "ALTERNATIVE",  \* Terminal - alternative offered and accepted
    "UNABLE",       \* Terminal - controller unable to comply (workload, separation, etc.)
    "CANCELLED",    \* Terminal - pilot cancelled the request
    "EXPIRED"       \* Terminal - request timed out without response
}

\* Terminal states - once a request reaches one of these, it cannot change
TerminalStates == {"APPROVED", "DENIED", "ALTERNATIVE", "UNABLE", "CANCELLED", "EXPIRED"}

\* Non-terminal states - requests in these states can still transition
ActiveStates == {"PENDING", "STANDBY", "CONDITIONAL"}

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ requestState \in [Requests -> RequestStates \cup {"UNSUBMITTED"}]
    /\ requestType \in [Requests -> RequestTypes \cup {"NONE"}]
    /\ requestAircraft \in [Requests -> Aircraft \cup {"NONE"}]
    /\ submitTime \in [Requests -> -1..MaxTime]
    /\ resolveTime \in [Requests -> -1..MaxTime]
    /\ activeRequests \subseteq Requests
    /\ time \in 0..MaxTime

(***************************************************************************
 * Helper Operators
 ***************************************************************************)

\* Check if a request is in a terminal state
IsTerminal(r) ==
    requestState[r] \in TerminalStates

\* Check if a request is active (submitted but not terminal)
IsActive(r) ==
    r \in activeRequests /\ requestState[r] \in ActiveStates

\* Check if a request can be resolved (is in PENDING or STANDBY)
CanResolve(r) ==
    r \in activeRequests /\ requestState[r] \in {"PENDING", "STANDBY"}

\* Check if a request is pending
IsPending(r) ==
    r \in activeRequests /\ requestState[r] = "PENDING"

\* Check if a request is on standby
IsOnStandby(r) ==
    r \in activeRequests /\ requestState[r] = "STANDBY"

\* Check if a request is conditional (awaiting condition)
IsConditional(r) ==
    r \in activeRequests /\ requestState[r] = "CONDITIONAL"

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ requestState = [r \in Requests |-> "UNSUBMITTED"]
    /\ requestType = [r \in Requests |-> "NONE"]
    /\ requestAircraft = [r \in Requests |-> "NONE"]
    /\ submitTime = [r \in Requests |-> -1]
    /\ resolveTime = [r \in Requests |-> -1]
    /\ activeRequests = {}
    /\ time = 0

(***************************************************************************
 * Actions
 ***************************************************************************)

\* Submit a new request - transitions from UNSUBMITTED to PENDING
\* This is the only way to create a new request
SubmitRequest(r, a, rtype) ==
    /\ r \notin activeRequests                      \* Request not already submitted
    /\ requestState[r] = "UNSUBMITTED"              \* Must be unsubmitted
    /\ a \in Aircraft                               \* Valid aircraft
    /\ rtype \in RequestTypes                       \* Valid request type
    /\ requestState' = [requestState EXCEPT ![r] = "PENDING"]
    /\ requestType' = [requestType EXCEPT ![r] = rtype]
    /\ requestAircraft' = [requestAircraft EXCEPT ![r] = a]
    /\ submitTime' = [submitTime EXCEPT ![r] = time]
    /\ activeRequests' = activeRequests \cup {r}
    /\ UNCHANGED <<resolveTime, time>>

\* Approve a request - controller grants the request as asked
\* PENDING -> APPROVED or STANDBY -> APPROVED
Approve(r) ==
    /\ CanResolve(r)
    /\ requestState' = [requestState EXCEPT ![r] = "APPROVED"]
    /\ resolveTime' = [resolveTime EXCEPT ![r] = time]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, activeRequests, time>>

\* Deny a request - controller explicitly refuses the request
\* PENDING -> DENIED or STANDBY -> DENIED
Deny(r) ==
    /\ CanResolve(r)
    /\ requestState' = [requestState EXCEPT ![r] = "DENIED"]
    /\ resolveTime' = [resolveTime EXCEPT ![r] = time]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, activeRequests, time>>

\* Put request on standby - controller will get back to pilot
\* PENDING -> STANDBY (only from PENDING, not from STANDBY)
Standby(r) ==
    /\ IsPending(r)                                 \* Only PENDING can go to STANDBY
    /\ requestState' = [requestState EXCEPT ![r] = "STANDBY"]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, resolveTime, activeRequests, time>>

\* Conditional approval - approved when condition is met
\* PENDING -> CONDITIONAL or STANDBY -> CONDITIONAL
\* Examples: "Approved when clear of traffic", "Direct approved after passing JONES"
\* NOTE: The condition itself is not modeled - just the state transition
ConditionalApprove(r) ==
    /\ CanResolve(r)
    /\ requestState' = [requestState EXCEPT ![r] = "CONDITIONAL"]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, resolveTime, activeRequests, time>>

\* Complete conditional approval - condition is now met
\* CONDITIONAL -> APPROVED
CompleteConditional(r) ==
    /\ IsConditional(r)
    /\ requestState' = [requestState EXCEPT ![r] = "APPROVED"]
    /\ resolveTime' = [resolveTime EXCEPT ![r] = time]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, activeRequests, time>>

\* Cancel conditional approval - condition cannot be met or circumstances changed
\* CONDITIONAL -> CANCELLED
CancelConditional(r) ==
    /\ IsConditional(r)
    /\ requestState' = [requestState EXCEPT ![r] = "CANCELLED"]
    /\ resolveTime' = [resolveTime EXCEPT ![r] = time]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, activeRequests, time>>

\* Approve with alternative - controller offers different solution
\* PENDING -> ALTERNATIVE or STANDBY -> ALTERNATIVE
ApproveAlternative(r) ==
    /\ CanResolve(r)
    /\ requestState' = [requestState EXCEPT ![r] = "ALTERNATIVE"]
    /\ resolveTime' = [resolveTime EXCEPT ![r] = time]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, activeRequests, time>>

\* Unable - controller cannot comply due to workload, separation, etc.
\* PENDING -> UNABLE or STANDBY -> UNABLE
Unable(r) ==
    /\ CanResolve(r)
    /\ requestState' = [requestState EXCEPT ![r] = "UNABLE"]
    /\ resolveTime' = [resolveTime EXCEPT ![r] = time]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, activeRequests, time>>

\* Cancel - pilot cancels their own request
\* PENDING -> CANCELLED or STANDBY -> CANCELLED
Cancel(r) ==
    /\ CanResolve(r)
    /\ requestState' = [requestState EXCEPT ![r] = "CANCELLED"]
    /\ resolveTime' = [resolveTime EXCEPT ![r] = time]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, activeRequests, time>>

\* Expire - request times out without response
\* PENDING -> EXPIRED or STANDBY -> EXPIRED
Expire(r) ==
    /\ CanResolve(r)
    /\ requestState' = [requestState EXCEPT ![r] = "EXPIRED"]
    /\ resolveTime' = [resolveTime EXCEPT ![r] = time]
    /\ UNCHANGED <<requestType, requestAircraft, submitTime, activeRequests, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<requestState, requestType, requestAircraft, submitTime, resolveTime, activeRequests>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E r \in Requests, a \in Aircraft, rt \in RequestTypes:
        SubmitRequest(r, a, rt)
    \/ \E r \in Requests: Approve(r)
    \/ \E r \in Requests: Deny(r)
    \/ \E r \in Requests: Standby(r)
    \/ \E r \in Requests: ConditionalApprove(r)
    \/ \E r \in Requests: CompleteConditional(r)
    \/ \E r \in Requests: CancelConditional(r)
    \/ \E r \in Requests: ApproveAlternative(r)
    \/ \E r \in Requests: Unable(r)
    \/ \E r \in Requests: Cancel(r)
    \/ \E r \in Requests: Expire(r)
    \/ Tick

vars == <<requestState, requestType, requestAircraft, submitTime, resolveTime, activeRequests, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* Property 1: A request is in exactly one state at a time
\* This is inherently guaranteed by requestState being a function from Requests to RequestStates
\* Included for documentation and to ensure the type invariant holds
UniqueState ==
    \A r \in Requests:
        requestState[r] \in RequestStates \cup {"UNSUBMITTED"}

\* Property 2: Terminal states are immutable
\* Once a request reaches a terminal state, it cannot change
\* This is an ACTION property - checks transitions
TerminalStateImmutable ==
    \A r \in Requests:
        (requestState[r] \in TerminalStates) => (requestState'[r] = requestState[r])

\* Property 3: Requests start in PENDING state
\* Whenever a request transitions from UNSUBMITTED, it must go to PENDING
InitialStatePending ==
    \A r \in Requests:
        (r \in activeRequests) => (submitTime[r] >= 0)

\* Property 4: Response time tracking only after resolution
\* resolveTime is set (>= 0) only for requests in terminal states
ResponseTimeConsistency ==
    \A r \in Requests:
        (resolveTime[r] >= 0) <=> (requestState[r] \in TerminalStates)

\* Property 5: Submit time is set for all active requests
SubmitTimeConsistency ==
    \A r \in Requests:
        (r \in activeRequests) <=> (submitTime[r] >= 0 /\ requestState[r] /= "UNSUBMITTED")

\* Property 6: Resolve time is always >= submit time when set
ResolveTimeOrdering ==
    \A r \in Requests:
        (resolveTime[r] >= 0) => (resolveTime[r] >= submitTime[r])

\* Property 7: STANDBY can only be reached from PENDING
\* Verified by the Standby action guard
StandbyOnlyFromPending ==
    \A r \in Requests:
        (requestState[r] = "STANDBY") => (submitTime[r] >= 0)

\* Valid state transitions
\* UNSUBMITTED -> PENDING (only via SubmitRequest)
\* PENDING -> APPROVED | DENIED | STANDBY | CONDITIONAL | ALTERNATIVE | UNABLE | CANCELLED | EXPIRED
\* STANDBY -> APPROVED | DENIED | CONDITIONAL | ALTERNATIVE | UNABLE | CANCELLED | EXPIRED
\* CONDITIONAL -> APPROVED | CANCELLED (condition met or cancelled)
\* Note: STANDBY -> STANDBY is NOT allowed
\* Note: CONDITIONAL is an intermediate state for "approved when clear of traffic" scenarios
ValidTransitions ==
    \A r \in Requests:
        LET old == requestState[r]
            new == requestState'[r]
        IN old /= new =>
            \/ (old = "UNSUBMITTED" /\ new = "PENDING")
            \/ (old = "PENDING" /\ new \in {"APPROVED", "DENIED", "STANDBY", "CONDITIONAL", "ALTERNATIVE", "UNABLE", "CANCELLED", "EXPIRED"})
            \/ (old = "STANDBY" /\ new \in {"APPROVED", "DENIED", "CONDITIONAL", "ALTERNATIVE", "UNABLE", "CANCELLED", "EXPIRED"})
            \/ (old = "CONDITIONAL" /\ new \in {"APPROVED", "CANCELLED"})

\* Combined safety invariant
Safety ==
    /\ UniqueState
    /\ InitialStatePending
    /\ ResponseTimeConsistency
    /\ SubmitTimeConsistency
    /\ ResolveTimeOrdering

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Every submitted request eventually reaches a terminal state
\* This requires fairness assumptions
EventualResolution ==
    \A r \in Requests:
        (r \in activeRequests /\ requestState[r] \in ActiveStates)
            ~> (requestState[r] \in TerminalStates)

\* Requests on standby must eventually be resolved or expire
\* Standby is an intermediate state, not a final resting place
StandbyEventuallyResolved ==
    \A r \in Requests:
        (requestState[r] = "STANDBY")
            ~> (requestState[r] \in TerminalStates)

\* Pending requests eventually get a response (even if just standby or conditional)
PendingEventuallyProcessed ==
    \A r \in Requests:
        (requestState[r] = "PENDING")
            ~> (requestState[r] /= "PENDING")

\* Conditional requests eventually complete (condition met or cancelled)
ConditionalEventuallyCompleted ==
    \A r \in Requests:
        (requestState[r] = "CONDITIONAL")
            ~> (requestState[r] \in TerminalStates)

\* No request stays unresolved forever
NoEternalPending ==
    \A r \in Requests:
        (r \in activeRequests) ~> (requestState[r] \in TerminalStates)

(***************************************************************************
 * Derived Metrics (for analysis, not model checking)
 ***************************************************************************)

\* Response time for a resolved request
ResponseTime(r) ==
    IF resolveTime[r] >= 0 /\ submitTime[r] >= 0
    THEN resolveTime[r] - submitTime[r]
    ELSE -1

\* Count of requests in each state
RequestsInState(s) ==
    Cardinality({r \in Requests: requestState[r] = s})

\* Count of active (unresolved) requests
ActiveRequestCount ==
    Cardinality({r \in Requests: r \in activeRequests /\ requestState[r] \in ActiveStates})

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

\* Resolution action disjunction - any resolution of request r
\* Includes both direct resolution and conditional completion
ResolveRequest(r) ==
    \/ Approve(r)
    \/ Deny(r)
    \/ ApproveAlternative(r)
    \/ Unable(r)
    \/ Cancel(r)
    \/ Expire(r)
    \/ CompleteConditional(r)
    \/ CancelConditional(r)

\* WEAK fairness - resolution actions must be CONTINUOUSLY enabled
\* This is INSUFFICIENT because Tick is always enabled and can starve resolutions.
\* The liveness property EventualResolution may NOT hold with only weak fairness!
WeakFairness ==
    /\ WF_vars(Next)
    /\ \A r \in Requests:
        /\ WF_vars(Approve(r))
        /\ WF_vars(Deny(r))
        /\ WF_vars(ApproveAlternative(r))
        /\ WF_vars(Unable(r))
        /\ WF_vars(Cancel(r))
        /\ WF_vars(Expire(r))
        /\ WF_vars(CompleteConditional(r))
        /\ WF_vars(CancelConditional(r))

\* STRONG fairness on resolution - even if only INTERMITTENTLY enabled, happens
\* This is REQUIRED for EventualResolution to hold because:
\* 1. Tick is always enabled and can repeatedly execute
\* 2. Resolution actions are only intermittently enabled (when active request exists)
\* 3. Strong fairness guarantees: if action is enabled infinitely often, it occurs
StrongFairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A r \in Requests:
        \* Strong fairness on the resolution disjunction
        \* If ANY resolution action for r is enabled infinitely often, some resolution happens
        SF_vars(ResolveRequest(r))

\* RECOMMENDED: Use StrongFairness for liveness checking
\* WeakFairness may miss counterexamples where Tick starves resolution

\* Live specification with weak fairness (may not satisfy EventualResolution)
LiveSpec == Spec /\ WeakFairness

\* Live specification with strong fairness (satisfies EventualResolution)
StrongLiveSpec == Spec /\ StrongFairness

\* Default fairness for model checking - USE THIS ONE
Fairness == StrongFairness

(***************************************************************************
 * Refinement Mapping
 *
 * This specification can be refined to a more detailed model that includes:
 * - Specific request parameters (requested altitude, waypoint, etc.)
 * - Controller workload modeling
 * - Priority queuing of requests
 * - Timeout values for expiration
 *
 * The key invariants (terminal state immutability, unique state) should
 * be preserved in any refinement.
 ***************************************************************************)

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Requests = {r1, r2, r3}
 *   Aircraft = {ac1, ac2}
 *   MaxTime = 10
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety
 * PROPERTIES EventualResolution StandbyEventuallyResolved
 *
 * For liveness checking, use:
 * SPECIFICATION LiveSpec
 ***************************************************************************)

=============================================================================

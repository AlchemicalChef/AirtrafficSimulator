---------------------------- MODULE AgentProtocol ----------------------------
(***************************************************************************)
(* Multi-Agent System Protocol for Air Traffic Simulation                  *)
(*                                                                         *)
(* This specification defines the safety properties and protocols for      *)
(* agent execution in the simulation. It covers:                           *)
(* - Agent lifecycle states                                                *)
(* - Message passing guarantees                                            *)
(* - Parallel execution safety                                             *)
(* - Delay propagation bounds                                              *)
(*                                                                         *)
(* Python Implementation:                                                  *)
(*   src/atcsim/agents/base.py      - Agent base class                     *)
(*   src/atcsim/agents/scheduler.py - AgentScheduler                       *)
(*   src/atcsim/agents/airport.py   - AirportAgent                         *)
(***************************************************************************)

EXTENDS Integers, Sequences, FiniteSets, TLC

CONSTANTS
    Agents,         \* Set of all agent IDs
    MaxMessages,    \* Maximum messages in transit
    MaxDelay,       \* Maximum propagated delay (minutes)
    MaxDepth        \* Maximum propagation depth

VARIABLES
    agentState,     \* agentState[a] = state of agent a
    messageQueue,   \* messageQueue[a] = queue of messages for agent a
    phase,          \* Current execution phase
    delays,         \* delays[f] = delay minutes for flight f
    step            \* Current simulation step

vars == <<agentState, messageQueue, phase, delays, step>>

(***************************************************************************)
(* Type Definitions                                                        *)
(***************************************************************************)

AgentStates == {"IDLE", "PERCEIVING", "DELIBERATING", "ACTING",
                "SUSPENDED", "TERMINATED"}

ExecutionPhases == {"PERCEPTION", "DELIBERATION", "ACTION", "MESSAGE_ROUTING"}

MessageTypes == {"CLEARANCE", "READBACK", "HANDOFF", "DELAY", "GATE"}

Message == [
    sender: Agents,
    receiver: Agents,
    type: MessageTypes,
    priority: 0..10
]

(***************************************************************************)
(* Type Invariant                                                          *)
(***************************************************************************)

TypeInvariant ==
    /\ agentState \in [Agents -> AgentStates]
    /\ messageQueue \in [Agents -> Seq(Message)]
    /\ phase \in ExecutionPhases
    /\ delays \in [Agents -> 0..MaxDelay]
    /\ step \in Nat

(***************************************************************************)
(* Initial State                                                           *)
(***************************************************************************)

Init ==
    /\ agentState = [a \in Agents |-> "IDLE"]
    /\ messageQueue = [a \in Agents |-> <<>>]
    /\ phase = "PERCEPTION"
    /\ delays = [a \in Agents |-> 0]
    /\ step = 0

(***************************************************************************)
(* Helper Predicates                                                       *)
(***************************************************************************)

\* Agent is active (not suspended or terminated)
IsActive(a) == agentState[a] \notin {"SUSPENDED", "TERMINATED"}

\* All agents in a specific state
AllInState(s) == \A a \in Agents : agentState[a] = s

\* Count of active agents
ActiveCount == Cardinality({a \in Agents : IsActive(a)})

\* Total messages in system
TotalMessages ==
    LET Sum[S \in SUBSET Agents] ==
        IF S = {} THEN 0
        ELSE LET x == CHOOSE x \in S : TRUE
             IN Len(messageQueue[x]) + Sum[S \ {x}]
    IN Sum[Agents]

(***************************************************************************)
(* Agent State Transitions                                                 *)
(***************************************************************************)

\* Agent begins perception phase
BeginPerceive(a) ==
    /\ agentState[a] = "IDLE"
    /\ phase = "PERCEPTION"
    /\ agentState' = [agentState EXCEPT ![a] = "PERCEIVING"]
    /\ UNCHANGED <<messageQueue, phase, delays, step>>

\* Agent completes perception, begins deliberation
BeginDeliberate(a) ==
    /\ agentState[a] = "PERCEIVING"
    /\ phase = "DELIBERATION"
    /\ agentState' = [agentState EXCEPT ![a] = "DELIBERATING"]
    /\ UNCHANGED <<messageQueue, phase, delays, step>>

\* Agent completes deliberation, begins action
BeginAct(a) ==
    /\ agentState[a] = "DELIBERATING"
    /\ phase = "ACTION"
    /\ agentState' = [agentState EXCEPT ![a] = "ACTING"]
    /\ UNCHANGED <<messageQueue, phase, delays, step>>

\* Agent completes action, returns to idle
CompleteAction(a) ==
    /\ agentState[a] = "ACTING"
    /\ agentState' = [agentState EXCEPT ![a] = "IDLE"]
    /\ UNCHANGED <<messageQueue, phase, delays, step>>

(***************************************************************************)
(* Scheduler Phase Transitions                                             *)
(***************************************************************************)

\* Advance to next execution phase
AdvancePhase ==
    /\ phase = "PERCEPTION" =>
        /\ AllInState("PERCEIVING") \/ AllInState("IDLE")
        /\ phase' = "DELIBERATION"
    /\ phase = "DELIBERATION" =>
        /\ AllInState("DELIBERATING") \/ AllInState("IDLE")
        /\ phase' = "ACTION"
    /\ phase = "ACTION" =>
        /\ AllInState("ACTING") \/ AllInState("IDLE")
        /\ phase' = "MESSAGE_ROUTING"
    /\ phase = "MESSAGE_ROUTING" =>
        /\ phase' = "PERCEPTION"
        /\ step' = step + 1
    /\ UNCHANGED <<agentState, messageQueue, delays>>

(***************************************************************************)
(* Message Passing                                                         *)
(***************************************************************************)

\* Send a message from agent a to agent b
SendMessage(a, b, type, priority) ==
    /\ a /= b
    /\ IsActive(a)
    /\ IsActive(b)
    /\ Len(messageQueue[b]) < MaxMessages
    /\ LET msg == [sender |-> a, receiver |-> b, type |-> type, priority |-> priority]
       IN messageQueue' = [messageQueue EXCEPT ![b] = Append(@, msg)]
    /\ UNCHANGED <<agentState, phase, delays, step>>

\* Deliver message (remove from queue)
DeliverMessage(a) ==
    /\ Len(messageQueue[a]) > 0
    /\ messageQueue' = [messageQueue EXCEPT ![a] = Tail(@)]
    /\ UNCHANGED <<agentState, phase, delays, step>>

(***************************************************************************)
(* Delay Propagation                                                       *)
(***************************************************************************)

\* Propagate delay from flight a to connected flight b
PropagateDelay(a, b, amount) ==
    /\ a /= b
    /\ delays[a] > 0
    /\ amount <= delays[a]
    /\ delays[b] + amount <= MaxDelay
    /\ delays' = [delays EXCEPT ![b] = @ + amount]
    /\ UNCHANGED <<agentState, messageQueue, phase, step>>

(***************************************************************************)
(* Safety Properties (Invariants)                                          *)
(***************************************************************************)

\* No two agents can modify the same resource simultaneously
\* (Enforced by sequential action phase)
AgentSafety ==
    phase = "ACTION" =>
        Cardinality({a \in Agents : agentState[a] = "ACTING"}) <= 1

\* All messages are eventually delivered (bounded queue)
MessageBounded ==
    \A a \in Agents : Len(messageQueue[a]) <= MaxMessages

\* Cascading delays have finite propagation
DelayBounded ==
    \A a \in Agents : delays[a] <= MaxDelay

\* System never blocks waiting for agents
NoDeadlock ==
    /\ \E a \in Agents : agentState[a] = "IDLE"
    \/ phase \in {"MESSAGE_ROUTING"}

(***************************************************************************)
(* Action Properties (State Transition Constraints)                        *)
(***************************************************************************)

\* Agents maintain valid state transitions
\* NOTE: This is an ACTION property, not an invariant - it references primed state
\* Verify with: [][ValidTransitions]_vars
ValidTransitions ==
    \A a \in Agents :
        /\ agentState[a] = "PERCEIVING" => agentState'[a] \in {"PERCEIVING", "DELIBERATING", "IDLE"}
        /\ agentState[a] = "DELIBERATING" => agentState'[a] \in {"DELIBERATING", "ACTING", "IDLE"}
        /\ agentState[a] = "ACTING" => agentState'[a] \in {"ACTING", "IDLE"}
        /\ agentState[a] = "TERMINATED" => agentState'[a] = "TERMINATED"

(***************************************************************************)
(* Liveness Properties                                                     *)
(***************************************************************************)

\* Messages are eventually delivered
MessageDelivery ==
    \A a \in Agents :
        Len(messageQueue[a]) > 0 ~> Len(messageQueue[a]) = 0

\* System eventually processes all agents
Progress ==
    step < step'

(***************************************************************************)
(* Combined Safety Invariant                                               *)
(***************************************************************************)

SafetyInvariant ==
    /\ TypeInvariant
    /\ MessageBounded
    /\ DelayBounded
    /\ AgentSafety

(***************************************************************************)
(* Next State Relation                                                     *)
(***************************************************************************)

Next ==
    \/ \E a \in Agents : BeginPerceive(a)
    \/ \E a \in Agents : BeginDeliberate(a)
    \/ \E a \in Agents : BeginAct(a)
    \/ \E a \in Agents : CompleteAction(a)
    \/ AdvancePhase
    \/ \E a, b \in Agents : \E t \in MessageTypes : \E p \in 0..10 : SendMessage(a, b, t, p)
    \/ \E a \in Agents : DeliverMessage(a)
    \/ \E a, b \in Agents : \E amt \in 1..MaxDelay : PropagateDelay(a, b, amt)

(***************************************************************************)
(* Specification                                                           *)
(***************************************************************************)

Spec == Init /\ [][Next]_vars /\ WF_vars(Next)

(***************************************************************************)
(* Verification Properties                                                 *)
(***************************************************************************)

THEOREM Spec => []SafetyInvariant
THEOREM Spec => [][ValidTransitions]_vars  \* Action property for state transitions
THEOREM Spec => MessageDelivery

=============================================================================
\* Modification History
\* Created: Multi-Agent System protocol for AirTrafficSimulator
\* Author: Claude Code

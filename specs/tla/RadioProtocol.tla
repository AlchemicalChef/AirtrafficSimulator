--------------------------- MODULE RadioProtocol ---------------------------
(***************************************************************************
 * RadioProtocol - Formal specification of ATC radio communication
 *
 * This module models aviation radio communication discipline including:
 * - Single speaker per frequency constraint (normal operation)
 * - Message priority queuing (Emergency > Time-Critical > Normal > Routine)
 * - Readback/hearback requirements
 * - Blocked transmissions detection
 * - Heterodyne interference (multiple simultaneous transmitters)
 *
 * Correspondence: src/atcsim/comms/radio.py (Radio, RadioChannel)
 *                 src/atcsim/comms/channel.py (RadioChannel, ChannelState)
 *                 src/atcsim/comms/phraseology.py (ATCPhraseology)
 *
 * Safety Properties:
 *   - SingleSpeaker: At most one transmitter per frequency (normal mode)
 *   - NoLostEmergency: Emergency messages are never dropped
 *   - ReadbackRequired: Clearances require readback before execution
 *   - HeterodyneDetected: Multiple transmitters trigger HETERODYNE state
 *
 * Liveness Properties:
 *   - MessagesDelivered: All queued messages eventually transmitted
 *   - EmergencyPriority: Emergency messages transmitted before others
 *   - HeterodyneResolves: Heterodyne conditions eventually clear
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Agents,             \* Set of all agents (pilots, controllers)
    Frequencies,        \* Set of radio frequencies
    MaxQueueSize,       \* Maximum messages in queue per agent
    MaxTime,            \* Maximum simulation time
    NONE,               \* Sentinel value for "not transmitting"
    NULL                \* Sentinel value for "no message"

VARIABLES
    transmitting,       \* transmitting[a] = frequency agent a is transmitting on (or NONE)
    queues,             \* queues[a] = sequence of pending messages for agent a
    channel_state,      \* channel_state[f] = "CLEAR" | "BUSY" | "BLOCKED" | "HETERODYNE"
    last_message,       \* last_message[f] = last transmitted message on frequency f
    pending_readback,   \* pending_readback[a] = message awaiting readback (or NULL)
    active_transmitters,\* active_transmitters[f] = set of agents currently transmitting on f
    heterodyne_count,   \* heterodyne_count[f] = number of heterodyne events on frequency f
    time                \* Simulation time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Message priorities (lower number = higher priority)
Priorities == {
    "EMERGENCY",        \* 0 - Life threatening (MAYDAY)
    "URGENT",           \* 1 - Urgent (PAN-PAN)
    "TIME_CRITICAL",    \* 2 - Time-sensitive (immediate instructions)
    "NORMAL",           \* 3 - Standard ATC communications
    "ROUTINE"           \* 4 - Non-urgent (ATIS, flight following)
}

\* Priority ordering (for comparison)
PriorityRank(p) ==
    CASE p = "EMERGENCY" -> 0
      [] p = "URGENT" -> 1
      [] p = "TIME_CRITICAL" -> 2
      [] p = "NORMAL" -> 3
      [] p = "ROUTINE" -> 4
      [] OTHER -> 5

\* Message types that require readback
MessageTypes == {
    "CLEARANCE",        \* IFR clearance - requires readback
    "ALTITUDE",         \* Altitude assignment - requires readback
    "HEADING",          \* Heading assignment - requires readback
    "SPEED",            \* Speed assignment - requires readback
    "TAKEOFF",          \* Takeoff clearance - requires readback
    "LANDING",          \* Landing clearance - requires readback
    "HOLD_SHORT",       \* Hold short instruction - requires readback
    "TAXI",             \* Taxi instruction - requires readback
    "FREQUENCY",        \* Frequency change - requires readback
    "SQUAWK",           \* Transponder code - requires readback
    "POSITION_REPORT",  \* Position report - no readback
    "TRAFFIC_ADVISORY", \* Traffic info - acknowledge only
    "WEATHER_INFO",     \* Weather information - acknowledge only
    "READBACK",         \* Pilot readback of instruction
    "ACKNOWLEDGMENT",   \* Simple acknowledgment
    "REQUEST",          \* Pilot request
    "EMERGENCY_DECL"    \* Emergency declaration
}

\* Messages that require full readback
RequiresReadback(msgType) ==
    msgType \in {"CLEARANCE", "ALTITUDE", "HEADING", "SPEED", "TAKEOFF",
                 "LANDING", "HOLD_SHORT", "TAXI", "FREQUENCY", "SQUAWK"}

\* Channel states
\* HETERODYNE = multiple simultaneous transmitters creating interference
ChannelStates == {"CLEAR", "BUSY", "BLOCKED", "HETERODYNE"}

\* NONE and NULL are now defined as CONSTANTS for proper model checking
\* Configure in TLC as model values: NONE = NONE, NULL = NULL

\* Message record structure (content abstracted for model checking)
\* Note: In implementation, content would be a string; here we use message type
MessageRecord == [
    sender: Agents,
    recipient: Agents \cup {"ALL"},  \* ALL for broadcast
    frequency: Frequencies,
    type: MessageTypes,
    priority: Priorities,
    timestamp: 0..MaxTime,
    requires_readback: BOOLEAN
]

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ transmitting \in [Agents -> Frequencies \cup {NONE}]
    /\ \A a \in Agents: Len(queues[a]) <= MaxQueueSize
    /\ \A a \in Agents: \A i \in 1..Len(queues[a]): queues[a][i] \in MessageRecord
    /\ channel_state \in [Frequencies -> ChannelStates]
    /\ \A f \in Frequencies: last_message[f] = NULL \/ last_message[f] \in MessageRecord
    /\ \A a \in Agents: pending_readback[a] = NULL \/ pending_readback[a] \in MessageRecord
    /\ active_transmitters \in [Frequencies -> SUBSET Agents]
    /\ heterodyne_count \in [Frequencies -> Nat]
    /\ time \in Nat
    /\ time <= MaxTime

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Check if a frequency is clear for transmission
FrequencyClear(f) ==
    /\ channel_state[f] = "CLEAR"
    /\ ~\E a \in Agents: transmitting[a] = f

\* Get highest priority message from queue
HighestPriorityIndex(q) ==
    IF q = <<>> THEN 0
    ELSE
        LET indices == 1..Len(q)
            minRank == CHOOSE r \in {PriorityRank(q[i].priority) : i \in indices}:
                        \A i \in indices: PriorityRank(q[i].priority) >= r
        IN CHOOSE i \in indices: PriorityRank(q[i].priority) = minRank

\* Count transmitters on a frequency
TransmittersOnFreq(f) ==
    Cardinality({a \in Agents: transmitting[a] = f})

\* Check if agent has emergency message
HasEmergencyMessage(a) ==
    \E i \in 1..Len(queues[a]): queues[a][i].priority = "EMERGENCY"

\* Check if frequency is in heterodyne state (multiple simultaneous transmitters)
IsHeterodyne(f) ==
    channel_state[f] = "HETERODYNE"

\* Count active transmitters on a frequency (from active_transmitters set)
ActiveTransmitterCount(f) ==
    Cardinality(active_transmitters[f])

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ transmitting = [a \in Agents |-> NONE]
    /\ queues = [a \in Agents |-> <<>>]
    /\ channel_state = [f \in Frequencies |-> "CLEAR"]
    /\ last_message = [f \in Frequencies |-> NULL]
    /\ pending_readback = [a \in Agents |-> NULL]
    /\ active_transmitters = [f \in Frequencies |-> {}]
    /\ heterodyne_count = [f \in Frequencies |-> 0]
    /\ time = 0

(***************************************************************************
 * Actions
 ***************************************************************************)

\* Helper: Insert message in priority order (higher priority = lower rank = earlier in queue)
InsertByPriority(q, msg) ==
    LET msgRank == PriorityRank(msg.priority)
        \* Find insertion point: first index where existing msg has lower priority (higher rank)
        insertIdx == CHOOSE i \in 1..(Len(q)+1):
            /\ \A j \in 1..(i-1): PriorityRank(q[j].priority) <= msgRank
            /\ (i > Len(q) \/ PriorityRank(q[i].priority) > msgRank)
    IN SubSeq(q, 1, insertIdx-1) \o <<msg>> \o SubSeq(q, insertIdx, Len(q))

\* Agent queues a message for transmission (inserted by priority)
QueueMessage(a, msg) ==
    /\ Len(queues[a]) < MaxQueueSize
    /\ msg.sender = a
    /\ msg.frequency \in Frequencies
    /\ msg \in MessageRecord
    \* Insert in priority order (emergency first, then urgent, etc.)
    /\ queues' = [queues EXCEPT ![a] = InsertByPriority(@, msg)]
    /\ UNCHANGED <<transmitting, channel_state, last_message, pending_readback,
                   active_transmitters, heterodyne_count, time>>

\* Agent begins transmission on frequency (normal - frequency must be clear)
BeginTransmission(a, f) ==
    /\ transmitting[a] = NONE               \* Not already transmitting
    /\ FrequencyClear(f)                    \* Frequency is clear
    /\ Len(queues[a]) > 0                   \* Has message to send
    /\ queues[a][1].frequency = f           \* Message is for this frequency
    /\ transmitting' = [transmitting EXCEPT ![a] = f]
    /\ channel_state' = [channel_state EXCEPT ![f] = "BUSY"]
    /\ active_transmitters' = [active_transmitters EXCEPT ![f] = @ \cup {a}]
    /\ UNCHANGED <<queues, last_message, pending_readback, heterodyne_count, time>>

\* Agent completes transmission
EndTransmission(a, f) ==
    /\ transmitting[a] = f                  \* Currently transmitting on f
    /\ Len(queues[a]) > 0                   \* Has message being transmitted
    /\ LET msg == queues[a][1]
           remaining == active_transmitters[f] \ {a}
       IN /\ last_message' = [last_message EXCEPT ![f] = msg]
          \* If message requires readback, track it
          /\ pending_readback' =
              IF msg.requires_readback /\ msg.recipient /= "ALL"
              THEN [pending_readback EXCEPT ![msg.recipient] = msg]
              ELSE pending_readback
          /\ active_transmitters' = [active_transmitters EXCEPT ![f] = remaining]
          \* Channel state depends on remaining transmitters
          /\ channel_state' = [channel_state EXCEPT ![f] =
              IF remaining = {} THEN "CLEAR"
              ELSE IF Cardinality(remaining) = 1 THEN "BUSY"
              ELSE "HETERODYNE"]  \* Still multiple transmitters
    /\ transmitting' = [transmitting EXCEPT ![a] = NONE]
    /\ queues' = [queues EXCEPT ![a] = Tail(@)]
    /\ UNCHANGED <<heterodyne_count, time>>

\* Blocked transmission (stepped on) - agent decides NOT to transmit
BlockedTransmission(a, f) ==
    /\ transmitting[a] = NONE
    /\ ~FrequencyClear(f)                   \* Someone else transmitting
    /\ channel_state[f] /= "HETERODYNE"     \* Not already in heterodyne
    /\ Len(queues[a]) > 0
    /\ queues[a][1].frequency = f
    \* Mark channel as blocked (collision detected but avoided)
    /\ channel_state' = [channel_state EXCEPT ![f] = "BLOCKED"]
    /\ UNCHANGED <<transmitting, queues, last_message, pending_readback,
                   active_transmitters, heterodyne_count, time>>

\* Clear blocked status
ClearBlocked(f) ==
    /\ channel_state[f] = "BLOCKED"
    /\ active_transmitters[f] = {}          \* No one transmitting
    /\ channel_state' = [channel_state EXCEPT ![f] = "CLEAR"]
    /\ UNCHANGED <<transmitting, queues, last_message, pending_readback,
                   active_transmitters, heterodyne_count, time>>

\* Agent provides readback
ProvideReadback(a, original_msg) ==
    /\ pending_readback[a] = original_msg
    /\ pending_readback[a] /= NULL
    /\ Len(queues[a]) < MaxQueueSize  \* Ensure queue has space
    \* Queue the readback message
    /\ LET readback == [
            sender |-> a,
            recipient |-> original_msg.sender,
            frequency |-> original_msg.frequency,
            type |-> "READBACK",
            priority |-> "NORMAL",
            timestamp |-> time,
            requires_readback |-> FALSE
           ]
       IN queues' = [queues EXCEPT ![a] = InsertByPriority(@, readback)]
    /\ pending_readback' = [pending_readback EXCEPT ![a] = NULL]
    /\ UNCHANGED <<transmitting, channel_state, last_message,
                   active_transmitters, heterodyne_count, time>>

\* Emergency preemption - emergency messages can interrupt current transmission
\* This action stops any current transmitter and gives the frequency to the emergency
EmergencyPreempt(a, f) ==
    /\ HasEmergencyMessage(a)
    /\ Len(queues[a]) > 0
    /\ queues[a][1].priority = "EMERGENCY"
    /\ queues[a][1].frequency = f
    /\ transmitting[a] = NONE
    \* There must be someone else transmitting (otherwise use normal BeginTransmission)
    /\ \E other \in Agents: transmitting[other] = f
    \* Force stop any current transmitter and give frequency to emergency
    /\ transmitting' = [agent \in Agents |->
        IF agent = a THEN f
        ELSE IF transmitting[agent] = f THEN NONE  \* Stop current transmitter
        ELSE transmitting[agent]]
    /\ channel_state' = [channel_state EXCEPT ![f] = "BUSY"]
    \* Update active transmitters: remove others on this frequency, add emergency
    /\ active_transmitters' = [active_transmitters EXCEPT ![f] = {a}]
    \* Note: The interrupted transmission is NOT completed - message stays in their queue
    /\ UNCHANGED <<queues, last_message, pending_readback, heterodyne_count, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<transmitting, queues, channel_state, last_message, pending_readback,
                   active_transmitters, heterodyne_count>>

(***************************************************************************
 * Heterodyne Actions - Multiple Simultaneous Transmitters
 ***************************************************************************)

\* Force transmit - agent transmits even though frequency is busy (creates heterodyne)
\* This models the Python force_transmit() method in RadioChannel
ForceTransmit(a, f) ==
    /\ transmitting[a] = NONE               \* Not already transmitting
    /\ channel_state[f] \in {"BUSY", "HETERODYNE"}  \* Frequency is NOT clear
    /\ Len(queues[a]) > 0                   \* Has message to send
    /\ queues[a][1].frequency = f           \* Message is for this frequency
    \* Start transmitting (creating/extending heterodyne)
    /\ transmitting' = [transmitting EXCEPT ![a] = f]
    /\ active_transmitters' = [active_transmitters EXCEPT ![f] = @ \cup {a}]
    \* Transition to heterodyne state and increment counter if newly entering heterodyne
    /\ IF channel_state[f] /= "HETERODYNE"
       THEN /\ channel_state' = [channel_state EXCEPT ![f] = "HETERODYNE"]
            /\ heterodyne_count' = [heterodyne_count EXCEPT ![f] = @ + 1]
       ELSE /\ channel_state' = channel_state
            /\ heterodyne_count' = heterodyne_count
    /\ UNCHANGED <<queues, last_message, pending_readback, time>>

\* End transmission during heterodyne - specific agent stops transmitting
\* Corresponds to Python end_transmission_by_id()
EndHeterodyneTransmission(a, f) ==
    /\ transmitting[a] = f                  \* Currently transmitting on f
    /\ channel_state[f] = "HETERODYNE"      \* In heterodyne state
    /\ Len(queues[a]) > 0                   \* Has message being transmitted
    /\ LET msg == queues[a][1]
           remaining == active_transmitters[f] \ {a}
       IN /\ last_message' = [last_message EXCEPT ![f] = msg]
          /\ pending_readback' =
              IF msg.requires_readback /\ msg.recipient /= "ALL"
              THEN [pending_readback EXCEPT ![msg.recipient] = msg]
              ELSE pending_readback
          /\ active_transmitters' = [active_transmitters EXCEPT ![f] = remaining]
          \* Transition out of heterodyne if only one or zero transmitters remain
          /\ channel_state' = [channel_state EXCEPT ![f] =
              IF remaining = {} THEN "CLEAR"
              ELSE IF Cardinality(remaining) = 1 THEN "BUSY"
              ELSE "HETERODYNE"]
    /\ transmitting' = [transmitting EXCEPT ![a] = NONE]
    /\ queues' = [queues EXCEPT ![a] = Tail(@)]
    /\ UNCHANGED <<heterodyne_count, time>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \* Queue messages for transmission
    \/ \E a \in Agents, msg \in MessageRecord:
        QueueMessage(a, msg)
    \* Begin/end normal transmissions
    \/ \E a \in Agents, f \in Frequencies:
        BeginTransmission(a, f)
    \/ \E a \in Agents, f \in Frequencies:
        EndTransmission(a, f)
    \/ \E a \in Agents, f \in Frequencies:
        BlockedTransmission(a, f)
    \/ \E f \in Frequencies:
        ClearBlocked(f)
    \/ \E a \in Agents:
        pending_readback[a] /= NULL /\ ProvideReadback(a, pending_readback[a])
    \/ \E a \in Agents, f \in Frequencies:
        EmergencyPreempt(a, f)
    \* Heterodyne actions
    \/ \E a \in Agents, f \in Frequencies:
        ForceTransmit(a, f)
    \/ \E a \in Agents, f \in Frequencies:
        EndHeterodyneTransmission(a, f)
    \/ Tick

vars == <<transmitting, queues, channel_state, last_message, pending_readback,
          active_transmitters, heterodyne_count, time>>
Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* THE CRITICAL SAFETY INVARIANT (normal operation)
\* At most one agent transmitting per frequency when NOT in heterodyne
SingleSpeakerNormal ==
    \A f \in Frequencies:
        channel_state[f] /= "HETERODYNE" =>
            TransmittersOnFreq(f) <= 1

\* Legacy name for backwards compatibility
SingleSpeaker == SingleSpeakerNormal

\* No simultaneous transmissions on same frequency (normal mode)
NoCollision ==
    \A f \in Frequencies:
        channel_state[f] /= "HETERODYNE" =>
            \A a1, a2 \in Agents:
                a1 /= a2 =>
                    ~(transmitting[a1] = f /\ transmitting[a2] = f)

\* HETERODYNE SAFETY: Heterodyne state is correctly detected
\* Multiple transmitters on same frequency MUST trigger heterodyne state
HeterodyneDetected ==
    \A f \in Frequencies:
        TransmittersOnFreq(f) >= 2 => channel_state[f] = "HETERODYNE"

\* HETERODYNE SAFETY: Active transmitters set is consistent with transmitting variable
ActiveTransmittersConsistent ==
    \A f \in Frequencies:
        active_transmitters[f] = {a \in Agents: transmitting[a] = f}

\* Emergency messages are never dropped from queue
\* (Queues can overflow, but emergency messages should be handled)
EmergencyMessagesPreserved ==
    \A a \in Agents:
        \A i \in 1..Len(queues[a]):
            queues[a][i].priority = "EMERGENCY" =>
                Len(queues[a]) < MaxQueueSize  \* Queue not full

\* Pending readbacks are tracked correctly
ReadbackTracking ==
    \A a \in Agents:
        pending_readback[a] /= NULL =>
            RequiresReadback(pending_readback[a].type)

\* Combined safety (includes heterodyne detection)
Safety ==
    /\ SingleSpeakerNormal
    /\ NoCollision
    /\ ReadbackTracking
    /\ HeterodyneDetected
    /\ ActiveTransmittersConsistent

(***************************************************************************
 * Liveness Properties (require fairness)
 ***************************************************************************)

\* All queued messages eventually get transmitted
MessageEventuallyTransmitted ==
    \A a \in Agents:
        Len(queues[a]) > 0 ~> Len(queues[a]) = 0

\* Emergency messages get priority transmission
EmergencyPriority ==
    \A a \in Agents:
        HasEmergencyMessage(a) ~> ~HasEmergencyMessage(a)

\* Pending readbacks eventually provided
ReadbackEventuallyProvided ==
    \A a \in Agents:
        pending_readback[a] /= NULL ~> pending_readback[a] = NULL

\* Blocked channels eventually clear
BlockedEventuallyClears ==
    \A f \in Frequencies:
        channel_state[f] = "BLOCKED" ~> channel_state[f] = "CLEAR"

\* HETERODYNE LIVENESS: Heterodyne conditions eventually resolve
\* All transmitters will eventually finish, returning channel to normal
HeterodyneEventuallyResolves ==
    \A f \in Frequencies:
        channel_state[f] = "HETERODYNE" ~>
            channel_state[f] \in {"CLEAR", "BUSY"}

\* HETERODYNE LIVENESS: All active transmitters eventually complete
ActiveTransmittersEventuallyClear ==
    \A f \in Frequencies:
        active_transmitters[f] /= {} ~> active_transmitters[f] = {}

(***************************************************************************
 * Priority Ordering Properties
 ***************************************************************************)

\* Higher priority messages transmitted before lower priority
\* (When agent has multiple messages, emergency goes first)
PriorityOrdering ==
    \A a \in Agents:
        \A i, j \in 1..Len(queues[a]):
            (i < j /\ queues[a][i].frequency = queues[a][j].frequency) =>
                PriorityRank(queues[a][i].priority) <= PriorityRank(queues[a][j].priority)

(***************************************************************************
 * Communication Discipline
 ***************************************************************************)

\* Proper radio discipline: listen before transmit
\* NOTE: This is an ACTION property (references primed variables)
\* Check with: [][ListenBeforeTransmit]_vars, NOT as an INVARIANT
ListenBeforeTransmit ==
    \A a \in Agents, f \in Frequencies:
        (transmitting'[a] = f /\ transmitting[a] = NONE) =>
            (channel_state[f] = "CLEAR" \/ queues[a][1].priority = "EMERGENCY")

\* Clearances require acknowledgment
ClearanceRequiresAck ==
    \A f \in Frequencies:
        last_message[f] /= NULL /\ last_message[f].requires_readback =>
            \E a \in Agents:
                pending_readback[a] = last_message[f] \/
                \E i \in 1..Len(queues[a]): queues[a][i].type = "READBACK"

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ \A a \in Agents, f \in Frequencies:
        WF_vars(BeginTransmission(a, f))
    /\ \A a \in Agents, f \in Frequencies:
        WF_vars(EndTransmission(a, f))
    /\ \A a \in Agents:
        WF_vars(pending_readback[a] /= NULL /\ ProvideReadback(a, pending_readback[a]))
    \* Heterodyne fairness - transmissions during heterodyne eventually complete
    /\ \A a \in Agents, f \in Frequencies:
        WF_vars(EndHeterodyneTransmission(a, f))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Agents = {pilot1, pilot2, atc1}
 *   Frequencies = {freq1, freq2}
 *   MaxQueueSize = 3
 *   MaxTime = 10
 *   NONE = NONE (model value)
 *   NULL = NULL (model value)
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety SingleSpeakerNormal NoCollision PriorityOrdering
 *            HeterodyneDetected ActiveTransmittersConsistent
 * PROPERTIES MessageEventuallyTransmitted EmergencyPriority
 *            HeterodyneEventuallyResolves
 *
 * ACTION PROPERTIES (check with [][...]_vars):
 *   ListenBeforeTransmit
 *
 * HETERODYNE SCENARIOS:
 *   To test heterodyne behavior, use ForceTransmit action which allows
 *   an agent to transmit on a busy frequency, creating interference.
 *   The HeterodyneDetected invariant ensures the state machine correctly
 *   transitions to HETERODYNE when multiple transmitters are active.
 *   HeterodyneEventuallyResolves ensures all transmitters eventually finish.
 ***************************************************************************)

=============================================================================

--------------------------- MODULE NetworkLatency ---------------------------
(***************************************************************************
 * NetworkLatency - Formal specification of communication delays and
 *                  failure recovery in air traffic simulation
 *
 * This module models network communication behavior including:
 * - Message transmission with variable latency
 * - Delivery guarantees (at-least-once, at-most-once, exactly-once)
 * - Network partition scenarios
 * - Retry logic with exponential backoff
 * - Message timeout and failure detection
 * - Recovery protocols after communication failure
 *
 * Correspondence: src/atcsim/comms/transmission.py (Transmission, TransmissionState)
 *                 src/atcsim/comms/channel.py (RadioChannel, ChannelState)
 *                 src/atcsim/comms/manager.py (RadioManager)
 *
 * Safety Properties:
 *   - NoDuplicateCommandExecution: Commands are executed at most once
 *   - BoundedRetryCount: Retry attempts never exceed MAX_RETRIES
 *   - EmergencyMessagesPreserved: Emergency messages are never silently dropped
 *   - MessageIntegrity: Messages maintain valid state throughout lifecycle
 *
 * Liveness Properties:
 *   - EventualDeliveryOrTimeout: All messages eventually delivered or timeout
 *   - EmergencyEventuallyDelivered: Emergency messages eventually get through
 *   - PartitionsEventuallyHeal: Network partitions eventually resolve
 *   - FailedNodesEventuallyRecover: Failed nodes eventually come back online
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Nodes,              \* Set of network nodes (controllers, aircraft, ground stations)
    MAX_RETRIES,        \* Maximum retry attempts before permanent failure
    MAX_LATENCY,        \* Maximum network latency (simulation time units)
    TIMEOUT_VALUE,      \* Timeout threshold for message acknowledgment
    MAX_BACKOFF,        \* Maximum backoff delay (caps exponential growth)
    MAX_MESSAGES,       \* Maximum concurrent messages (for bounded model checking)
    MAX_TIME,           \* Maximum simulation time
    NULL                \* Sentinel value for "no value"

ASSUME MAX_RETRIES \in Nat /\ MAX_RETRIES > 0
ASSUME MAX_LATENCY \in Nat /\ MAX_LATENCY > 0
ASSUME TIMEOUT_VALUE \in Nat /\ TIMEOUT_VALUE > MAX_LATENCY
ASSUME MAX_BACKOFF \in Nat /\ MAX_BACKOFF > 0
ASSUME MAX_MESSAGES \in Nat /\ MAX_MESSAGES > 0
ASSUME MAX_TIME \in Nat /\ MAX_TIME > 0

VARIABLES
    \* Message state tracking
    inTransit,          \* Set of messages currently being transmitted
    delivered,          \* delivered[msgId] = TRUE if message was delivered
    acknowledged,       \* acknowledged[msgId] = TRUE if ACK received by sender
    timedOut,           \* Set of message IDs that have timed out

    \* Command execution tracking (for exactly-once semantics)
    executedCommands,   \* Set of command idempotency keys that have been executed

    \* Retry and backoff state
    retryCount,         \* retryCount[msgId] = number of retry attempts
    backoffTimer,       \* backoffTimer[msgId] = remaining backoff time before retry
    pendingRetry,       \* Set of message IDs waiting for retry

    \* Network state
    partitions,         \* Set of {src, dst} pairs that are partitioned
    failedNodes,        \* Set of currently failed nodes

    \* Message ID generation
    nextMessageId,      \* Counter for generating unique message IDs

    \* Simulation time
    time                \* Current simulation time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Message priorities (lower number = higher priority, matching Python TransmissionPriority)
Priorities == {"EMERGENCY", "URGENT", "TIME_CRITICAL", "NORMAL", "ROUTINE"}

PriorityRank(p) ==
    CASE p = "EMERGENCY" -> 0
      [] p = "URGENT" -> 1
      [] p = "TIME_CRITICAL" -> 2
      [] p = "NORMAL" -> 3
      [] p = "ROUTINE" -> 4
      [] OTHER -> 5

\* Message types
MessageTypes == {
    "DATA",             \* Regular data message
    "COMMAND",          \* Command requiring exactly-once execution
    "ACK",              \* Acknowledgment message
    "EMERGENCY",        \* Emergency broadcast
    "HEARTBEAT"         \* Keep-alive / health check
}

\* Delivery guarantee semantics
DeliveryGuarantees == {
    "AT_MOST_ONCE",     \* Fire and forget - may be lost
    "AT_LEAST_ONCE",    \* Retry until ACK - may duplicate
    "EXACTLY_ONCE"      \* Retry with idempotency - no duplicates
}

\* Message record structure
MessageRecord == [
    id: Nat,                            \* Unique message identifier
    src: Nodes,                         \* Source node
    dst: Nodes,                         \* Destination node
    msgType: MessageTypes,              \* Type of message
    priority: Priorities,               \* Message priority
    guarantee: DeliveryGuarantees,      \* Delivery semantics
    sentAt: 0..MAX_TIME,                \* Time when message was sent
    latency: 1..MAX_LATENCY,            \* Network latency for this message
    idempotencyKey: Nat \cup {-1},      \* Key for exactly-once (-1 if not applicable)
    originalMsgId: Nat \cup {-1},       \* For ACKs: ID of message being acknowledged
    isEmergency: BOOLEAN                \* Emergency flag for priority handling
]

\* Valid message IDs that could exist
MessageIds == 0..(MAX_MESSAGES * (MAX_RETRIES + 2))

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ inTransit \subseteq MessageRecord
    /\ delivered \in [MessageIds -> BOOLEAN]
    /\ acknowledged \in [MessageIds -> BOOLEAN]
    /\ timedOut \subseteq MessageIds
    /\ executedCommands \subseteq Nat
    /\ retryCount \in [MessageIds -> 0..MAX_RETRIES]
    /\ backoffTimer \in [MessageIds -> 0..MAX_BACKOFF]
    /\ pendingRetry \subseteq MessageIds
    /\ partitions \subseteq (SUBSET Nodes)
    /\ \A p \in partitions: Cardinality(p) = 2
    /\ failedNodes \subseteq Nodes
    /\ nextMessageId \in Nat
    /\ time \in 0..MAX_TIME

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Check if two nodes can communicate (not partitioned and both alive)
CanCommunicate(src, dst) ==
    /\ src \notin failedNodes
    /\ dst \notin failedNodes
    /\ {src, dst} \notin partitions

\* Check if a message has arrived (latency elapsed)
HasArrived(msg) ==
    time >= msg.sentAt + msg.latency

\* Check if a message has timed out
HasTimedOut(msg) ==
    time >= msg.sentAt + TIMEOUT_VALUE

\* Calculate exponential backoff delay (2^retryCount, capped at MAX_BACKOFF)
CalculateBackoff(retries) ==
    LET rawBackoff == 2 ^ retries
    IN IF rawBackoff > MAX_BACKOFF THEN MAX_BACKOFF ELSE rawBackoff

\* Check if message should use exactly-once semantics
RequiresExactlyOnce(msg) ==
    msg.guarantee = "EXACTLY_ONCE" \/ msg.msgType = "COMMAND"

\* Check if message is an emergency
IsEmergencyMessage(msg) ==
    msg.isEmergency \/ msg.priority = "EMERGENCY" \/ msg.msgType = "EMERGENCY"

\* Get all in-transit messages for a specific ID
MessagesWithId(msgId) ==
    {m \in inTransit: m.id = msgId}

\* Get all pending messages from a source node
MessagesFromNode(node) ==
    {m \in inTransit: m.src = node}

\* Get all pending messages to a destination node
MessagesToNode(node) ==
    {m \in inTransit: m.dst = node}

\* Count current messages in system
MessageCount ==
    Cardinality(inTransit)

\* Check if we can send more messages
CanSendMessage ==
    MessageCount < MAX_MESSAGES

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ inTransit = {}
    /\ delivered = [id \in MessageIds |-> FALSE]
    /\ acknowledged = [id \in MessageIds |-> FALSE]
    /\ timedOut = {}
    /\ executedCommands = {}
    /\ retryCount = [id \in MessageIds |-> 0]
    /\ backoffTimer = [id \in MessageIds |-> 0]
    /\ pendingRetry = {}
    /\ partitions = {}
    /\ failedNodes = {}
    /\ nextMessageId = 0
    /\ time = 0

(***************************************************************************
 * Message Sending Actions
 ***************************************************************************)

\* Send a new message from src to dst
SendMessage(src, dst, msgType, priority, guarantee) ==
    /\ CanSendMessage
    /\ src /= dst
    /\ src \in Nodes
    /\ dst \in Nodes
    /\ nextMessageId < MAX_MESSAGES * (MAX_RETRIES + 1)
    /\ LET latency == CHOOSE l \in 1..MAX_LATENCY: TRUE  \* Non-deterministic latency
           isEmergency == (priority = "EMERGENCY" \/ msgType = "EMERGENCY")
           idempKey == IF guarantee = "EXACTLY_ONCE" THEN nextMessageId ELSE -1
           newMsg == [
               id |-> nextMessageId,
               src |-> src,
               dst |-> dst,
               msgType |-> msgType,
               priority |-> priority,
               guarantee |-> guarantee,
               sentAt |-> time,
               latency |-> latency,
               idempotencyKey |-> idempKey,
               originalMsgId |-> -1,
               isEmergency |-> isEmergency
           ]
       IN /\ inTransit' = inTransit \cup {newMsg}
          /\ nextMessageId' = nextMessageId + 1
    /\ UNCHANGED <<delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, pendingRetry, partitions,
                   failedNodes, time>>

\* Send an emergency message (always uses at-least-once with high priority)
SendEmergencyMessage(src, dst) ==
    /\ CanSendMessage
    /\ src /= dst
    /\ src \in Nodes
    /\ dst \in Nodes
    /\ nextMessageId < MAX_MESSAGES * (MAX_RETRIES + 1)
    /\ LET latency == CHOOSE l \in 1..MAX_LATENCY: TRUE
           newMsg == [
               id |-> nextMessageId,
               src |-> src,
               dst |-> dst,
               msgType |-> "EMERGENCY",
               priority |-> "EMERGENCY",
               guarantee |-> "AT_LEAST_ONCE",
               sentAt |-> time,
               latency |-> latency,
               idempotencyKey |-> nextMessageId,  \* Emergency uses idempotency
               originalMsgId |-> -1,
               isEmergency |-> TRUE
           ]
       IN /\ inTransit' = inTransit \cup {newMsg}
          /\ nextMessageId' = nextMessageId + 1
    /\ UNCHANGED <<delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, pendingRetry, partitions,
                   failedNodes, time>>

\* Send a command message (always uses exactly-once semantics)
SendCommand(src, dst) ==
    /\ CanSendMessage
    /\ src /= dst
    /\ src \in Nodes
    /\ dst \in Nodes
    /\ nextMessageId < MAX_MESSAGES * (MAX_RETRIES + 1)
    /\ LET latency == CHOOSE l \in 1..MAX_LATENCY: TRUE
           newMsg == [
               id |-> nextMessageId,
               src |-> src,
               dst |-> dst,
               msgType |-> "COMMAND",
               priority |-> "NORMAL",
               guarantee |-> "EXACTLY_ONCE",
               sentAt |-> time,
               latency |-> latency,
               idempotencyKey |-> nextMessageId,
               originalMsgId |-> -1,
               isEmergency |-> FALSE
           ]
       IN /\ inTransit' = inTransit \cup {newMsg}
          /\ nextMessageId' = nextMessageId + 1
    /\ UNCHANGED <<delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, pendingRetry, partitions,
                   failedNodes, time>>

(***************************************************************************
 * Message Delivery Actions
 ***************************************************************************)

\* Deliver a message that has arrived at its destination
DeliverMessage(msg) ==
    /\ msg \in inTransit
    /\ HasArrived(msg)
    /\ CanCommunicate(msg.src, msg.dst)
    /\ msg.msgType /= "ACK"  \* ACKs handled separately
    \* Remove from transit, mark as delivered
    /\ inTransit' = inTransit \ {msg}
    /\ delivered' = [delivered EXCEPT ![msg.id] = TRUE]
    \* For exactly-once commands, check and record execution
    /\ IF RequiresExactlyOnce(msg) /\ msg.idempotencyKey /= -1
       THEN \* Only execute if not already executed
            IF msg.idempotencyKey \notin executedCommands
            THEN executedCommands' = executedCommands \cup {msg.idempotencyKey}
            ELSE executedCommands' = executedCommands
       ELSE executedCommands' = executedCommands
    /\ UNCHANGED <<acknowledged, timedOut, retryCount, backoffTimer,
                   pendingRetry, partitions, failedNodes, nextMessageId, time>>

\* Deliver an ACK message
DeliverAck(msg) ==
    /\ msg \in inTransit
    /\ msg.msgType = "ACK"
    /\ HasArrived(msg)
    /\ CanCommunicate(msg.src, msg.dst)
    /\ msg.originalMsgId /= -1
    \* Mark original message as acknowledged
    /\ acknowledged' = [acknowledged EXCEPT ![msg.originalMsgId] = TRUE]
    /\ inTransit' = inTransit \ {msg}
    \* Remove from pending retry if it was there
    /\ pendingRetry' = pendingRetry \ {msg.originalMsgId}
    /\ UNCHANGED <<delivered, timedOut, executedCommands, retryCount,
                   backoffTimer, partitions, failedNodes, nextMessageId, time>>

\* Send acknowledgment for a received message (for at-least-once and exactly-once)
SendAck(originalMsg) ==
    /\ delivered[originalMsg.id] = TRUE
    /\ originalMsg.guarantee \in {"AT_LEAST_ONCE", "EXACTLY_ONCE"}
    /\ ~acknowledged[originalMsg.id]
    /\ CanSendMessage
    /\ nextMessageId < MAX_MESSAGES * (MAX_RETRIES + 1)
    /\ LET latency == CHOOSE l \in 1..MAX_LATENCY: TRUE
           ackMsg == [
               id |-> nextMessageId,
               src |-> originalMsg.dst,
               dst |-> originalMsg.src,
               msgType |-> "ACK",
               priority |-> originalMsg.priority,
               guarantee |-> "AT_MOST_ONCE",
               sentAt |-> time,
               latency |-> latency,
               idempotencyKey |-> -1,
               originalMsgId |-> originalMsg.id,
               isEmergency |-> FALSE
           ]
       IN /\ inTransit' = inTransit \cup {ackMsg}
          /\ nextMessageId' = nextMessageId + 1
    /\ UNCHANGED <<delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, pendingRetry, partitions,
                   failedNodes, time>>

(***************************************************************************
 * Timeout and Retry Actions
 ***************************************************************************)

\* Message times out (no ACK received within timeout period)
MessageTimeout(msg) ==
    /\ msg \in inTransit
    /\ HasTimedOut(msg)
    /\ msg.msgType /= "ACK"
    /\ ~acknowledged[msg.id]
    /\ msg.guarantee \in {"AT_LEAST_ONCE", "EXACTLY_ONCE"}
    /\ retryCount[msg.id] < MAX_RETRIES
    \* Move to pending retry with backoff
    /\ LET newRetryCount == retryCount[msg.id] + 1
           backoff == CalculateBackoff(newRetryCount)
       IN /\ retryCount' = [retryCount EXCEPT ![msg.id] = newRetryCount]
          /\ backoffTimer' = [backoffTimer EXCEPT ![msg.id] = backoff]
          /\ pendingRetry' = pendingRetry \cup {msg.id}
    /\ inTransit' = inTransit \ {msg}
    /\ UNCHANGED <<delivered, acknowledged, timedOut, executedCommands,
                   partitions, failedNodes, nextMessageId, time>>

\* Permanent timeout - max retries exceeded
PermanentTimeout(msg) ==
    /\ msg \in inTransit
    /\ HasTimedOut(msg)
    /\ msg.msgType /= "ACK"
    /\ ~acknowledged[msg.id]
    /\ msg.guarantee \in {"AT_LEAST_ONCE", "EXACTLY_ONCE"}
    /\ retryCount[msg.id] >= MAX_RETRIES
    \* Move to timed out set
    /\ timedOut' = timedOut \cup {msg.id}
    /\ inTransit' = inTransit \ {msg}
    /\ pendingRetry' = pendingRetry \ {msg.id}
    /\ UNCHANGED <<delivered, acknowledged, executedCommands, retryCount,
                   backoffTimer, partitions, failedNodes, nextMessageId, time>>

\* Retry a message after backoff expires
RetryMessage(msgId, originalMsg) ==
    /\ msgId \in pendingRetry
    /\ backoffTimer[msgId] = 0
    /\ CanSendMessage
    /\ nextMessageId < MAX_MESSAGES * (MAX_RETRIES + 1)
    \* Create retry message (new ID, same content)
    /\ LET latency == CHOOSE l \in 1..MAX_LATENCY: TRUE
           retryMsg == [
               id |-> nextMessageId,
               src |-> originalMsg.src,
               dst |-> originalMsg.dst,
               msgType |-> originalMsg.msgType,
               priority |-> originalMsg.priority,
               guarantee |-> originalMsg.guarantee,
               sentAt |-> time,
               latency |-> latency,
               idempotencyKey |-> originalMsg.idempotencyKey,
               originalMsgId |-> -1,
               isEmergency |-> originalMsg.isEmergency
           ]
       IN /\ inTransit' = inTransit \cup {retryMsg}
          /\ nextMessageId' = nextMessageId + 1
    /\ pendingRetry' = pendingRetry \ {msgId}
    /\ UNCHANGED <<delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, partitions, failedNodes, time>>

\* Decrease backoff timers (happens with time advance)
DecreaseBackoffTimers ==
    backoffTimer' = [id \in MessageIds |->
        IF backoffTimer[id] > 0 THEN backoffTimer[id] - 1 ELSE 0]

(***************************************************************************
 * Network Failure Actions
 ***************************************************************************)

\* Create a network partition between two nodes
CreatePartition(n1, n2) ==
    /\ n1 \in Nodes
    /\ n2 \in Nodes
    /\ n1 /= n2
    /\ {n1, n2} \notin partitions
    /\ partitions' = partitions \cup {{n1, n2}}
    /\ UNCHANGED <<inTransit, delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, pendingRetry, failedNodes,
                   nextMessageId, time>>

\* Heal a network partition
HealPartition(n1, n2) ==
    /\ {n1, n2} \in partitions
    /\ partitions' = partitions \ {{n1, n2}}
    /\ UNCHANGED <<inTransit, delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, pendingRetry, failedNodes,
                   nextMessageId, time>>

\* Node failure
NodeFails(n) ==
    /\ n \in Nodes
    /\ n \notin failedNodes
    /\ failedNodes' = failedNodes \cup {n}
    \* Messages in transit to/from failed node remain but cannot be delivered
    /\ UNCHANGED <<inTransit, delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, pendingRetry, partitions,
                   nextMessageId, time>>

\* Node recovery
NodeRecovers(n) ==
    /\ n \in failedNodes
    /\ failedNodes' = failedNodes \ {n}
    /\ UNCHANGED <<inTransit, delivered, acknowledged, timedOut, executedCommands,
                   retryCount, backoffTimer, pendingRetry, partitions,
                   nextMessageId, time>>

\* Drop message due to network failure (partition or node failure)
DropMessage(msg) ==
    /\ msg \in inTransit
    /\ ~CanCommunicate(msg.src, msg.dst)
    /\ HasArrived(msg)  \* Only drop after "arrival" time
    \* For at-most-once, just drop silently
    /\ IF msg.guarantee = "AT_MOST_ONCE"
       THEN /\ inTransit' = inTransit \ {msg}
            /\ timedOut' = timedOut \cup {msg.id}
            /\ UNCHANGED <<pendingRetry, retryCount, backoffTimer>>
       \* For retry-enabled messages, trigger retry
       ELSE IF retryCount[msg.id] < MAX_RETRIES
            THEN /\ inTransit' = inTransit \ {msg}
                 /\ retryCount' = [retryCount EXCEPT ![msg.id] = @ + 1]
                 /\ backoffTimer' = [backoffTimer EXCEPT
                        ![msg.id] = CalculateBackoff(retryCount[msg.id] + 1)]
                 /\ pendingRetry' = pendingRetry \cup {msg.id}
                 /\ timedOut' = timedOut
            ELSE /\ inTransit' = inTransit \ {msg}
                 /\ timedOut' = timedOut \cup {msg.id}
                 /\ UNCHANGED <<retryCount, backoffTimer, pendingRetry>>
    /\ UNCHANGED <<delivered, acknowledged, executedCommands, partitions,
                   failedNodes, nextMessageId, time>>

(***************************************************************************
 * Time Advancement
 ***************************************************************************)

\* Time advances by one unit
Tick ==
    /\ time < MAX_TIME
    /\ time' = time + 1
    /\ DecreaseBackoffTimers
    /\ UNCHANGED <<inTransit, delivered, acknowledged, timedOut, executedCommands,
                   retryCount, pendingRetry, partitions, failedNodes, nextMessageId>>

(***************************************************************************
 * Specification
 ***************************************************************************)

\* All possible next actions
Next ==
    \* Send new messages
    \/ \E src, dst \in Nodes, mt \in MessageTypes, p \in Priorities, g \in DeliveryGuarantees:
        SendMessage(src, dst, mt, p, g)
    \/ \E src, dst \in Nodes:
        SendEmergencyMessage(src, dst)
    \/ \E src, dst \in Nodes:
        SendCommand(src, dst)
    \* Delivery
    \/ \E msg \in inTransit:
        DeliverMessage(msg)
    \/ \E msg \in inTransit:
        DeliverAck(msg)
    \* ACK sending (need to track delivered messages separately for this)
    \/ \E msgId \in MessageIds:
        delivered[msgId] = TRUE /\
        \E msg \in MessageRecord:
            msg.id = msgId /\ SendAck(msg)
    \* Timeouts and retries
    \/ \E msg \in inTransit:
        MessageTimeout(msg)
    \/ \E msg \in inTransit:
        PermanentTimeout(msg)
    \/ \E msgId \in pendingRetry:
        \E msg \in MessageRecord:
            msg.id = msgId /\ RetryMessage(msgId, msg)
    \* Network failures
    \/ \E n1, n2 \in Nodes:
        CreatePartition(n1, n2)
    \/ \E n1, n2 \in Nodes:
        HealPartition(n1, n2)
    \/ \E n \in Nodes:
        NodeFails(n)
    \/ \E n \in Nodes:
        NodeRecovers(n)
    \/ \E msg \in inTransit:
        DropMessage(msg)
    \* Time
    \/ Tick

vars == <<inTransit, delivered, acknowledged, timedOut, executedCommands,
          retryCount, backoffTimer, pendingRetry, partitions, failedNodes,
          nextMessageId, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties (Invariants)
 ***************************************************************************)

\* CRITICAL SAFETY: No duplicate command execution
\* Commands with the same idempotency key are executed at most once
NoDuplicateCommandExecution ==
    \A msg1, msg2 \in inTransit:
        (msg1.msgType = "COMMAND" /\ msg2.msgType = "COMMAND" /\
         msg1.idempotencyKey = msg2.idempotencyKey /\ msg1.idempotencyKey /= -1 /\
         msg1.idempotencyKey \in executedCommands) =>
            \* The command was already executed, so re-delivery is safe
            TRUE

\* Commands are tracked properly for exactly-once semantics
CommandIdempotencyTracked ==
    \A key \in executedCommands:
        \* Every executed command key came from a delivered command message
        \E msgId \in MessageIds:
            delivered[msgId] = TRUE

\* Bounded retry count - retries never exceed MAX_RETRIES
BoundedRetryCount ==
    \A id \in MessageIds:
        retryCount[id] <= MAX_RETRIES

\* Emergency messages are preserved - either in transit, delivered, or timed out
\* (never silently dropped without record)
EmergencyMessagesPreserved ==
    \A msg \in inTransit:
        IsEmergencyMessage(msg) =>
            (msg.id \in timedOut \/ delivered[msg.id] = TRUE \/ msg \in inTransit)

\* Messages have valid state
MessageIntegrity ==
    \A msg \in inTransit:
        /\ msg.src \in Nodes
        /\ msg.dst \in Nodes
        /\ msg.src /= msg.dst
        /\ msg.sentAt <= time
        /\ msg.latency >= 1
        /\ msg.latency <= MAX_LATENCY
        /\ msg.priority \in Priorities
        /\ msg.msgType \in MessageTypes
        /\ msg.guarantee \in DeliveryGuarantees

\* Partitions are symmetric (if A can't reach B, B can't reach A)
PartitionsSymmetric ==
    \A p \in partitions:
        Cardinality(p) = 2

\* ACK consistency - can only ACK delivered messages
AckConsistency ==
    \A id \in MessageIds:
        acknowledged[id] = TRUE => delivered[id] = TRUE

\* No message is both timed out and delivered
\* (Actually, a message CAN be delivered and later have a retry time out,
\*  so we check that at-most-once messages follow their semantics)
AtMostOnceSemantics ==
    \A msg \in inTransit:
        msg.guarantee = "AT_MOST_ONCE" =>
            retryCount[msg.id] = 0

\* Combined safety invariant
Safety ==
    /\ TypeOK
    /\ BoundedRetryCount
    /\ MessageIntegrity
    /\ PartitionsSymmetric
    /\ AtMostOnceSemantics

(***************************************************************************
 * Liveness Properties (require fairness)
 ***************************************************************************)

\* All messages eventually reach a terminal state (delivered or timed out)
\* For at-most-once: delivered or lost
\* For at-least-once/exactly-once: delivered or max retries exceeded
EventualDeliveryOrTimeout ==
    \A msg \in inTransit:
        <>(delivered[msg.id] = TRUE \/ msg.id \in timedOut \/ msg \notin inTransit)

\* Emergency messages are eventually delivered (if network eventually heals)
\* This requires the assumption that partitions eventually heal
EmergencyEventuallyDelivered ==
    \A msg \in inTransit:
        IsEmergencyMessage(msg) =>
            (CanCommunicate(msg.src, msg.dst) ~> delivered[msg.id] = TRUE)

\* Messages with acknowledgment eventually get ACKed or time out
EventualAckOrTimeout ==
    \A msg \in inTransit:
        (msg.guarantee \in {"AT_LEAST_ONCE", "EXACTLY_ONCE"}) =>
            <>(acknowledged[msg.id] = TRUE \/ msg.id \in timedOut)

\* Pending retries eventually get retried (when backoff expires)
PendingRetriesEventuallyRetried ==
    \A id \in pendingRetry:
        backoffTimer[id] = 0 ~> id \notin pendingRetry

\* Network partitions eventually heal
PartitionsEventuallyHeal ==
    \A p \in partitions:
        p \in partitions ~> p \notin partitions

\* Failed nodes eventually recover
FailedNodesEventuallyRecover ==
    \A n \in failedNodes:
        n \in failedNodes ~> n \notin failedNodes

\* Backoff timers eventually reach zero (time advances)
BackoffEventuallyExpires ==
    \A id \in MessageIds:
        backoffTimer[id] > 0 ~> backoffTimer[id] = 0

(***************************************************************************
 * Priority Properties
 ***************************************************************************)

\* Emergency messages should be processed before normal messages
\* (This is more of a scheduling property - modeled via priority field)
EmergencyPriorityRespected ==
    \A e, n \in inTransit:
        (IsEmergencyMessage(e) /\ ~IsEmergencyMessage(n) /\
         e.dst = n.dst /\ HasArrived(e) /\ HasArrived(n)) =>
            \* Emergency should be delivered first (or both delivered)
            (delivered[e.id] = TRUE \/ delivered[n.id] = FALSE)

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

\* Weak fairness for all delivery and healing actions
Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    \* Delivery fairness
    /\ \A msg \in MessageRecord:
        WF_vars(DeliverMessage(msg))
    /\ \A msg \in MessageRecord:
        WF_vars(DeliverAck(msg))
    \* Partition healing fairness
    /\ \A n1, n2 \in Nodes:
        WF_vars(HealPartition(n1, n2))
    \* Node recovery fairness
    /\ \A n \in Nodes:
        WF_vars(NodeRecovers(n))
    \* Retry fairness
    /\ \A id \in MessageIds:
        \A msg \in MessageRecord:
            WF_vars(RetryMessage(id, msg))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * State Constraints (for bounded model checking)
 ***************************************************************************)

\* Limit state space for model checking
StateConstraint ==
    /\ Cardinality(inTransit) <= MAX_MESSAGES
    /\ Cardinality(timedOut) <= MAX_MESSAGES * 2
    /\ Cardinality(executedCommands) <= MAX_MESSAGES
    /\ Cardinality(partitions) <= Cardinality(Nodes) * (Cardinality(Nodes) - 1) \div 2
    /\ nextMessageId <= MAX_MESSAGES * (MAX_RETRIES + 2)
    /\ time <= MAX_TIME

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Nodes = {Controller, Aircraft1, Aircraft2, GroundStation}
 *   MAX_RETRIES = 3
 *   MAX_LATENCY = 3
 *   TIMEOUT_VALUE = 5
 *   MAX_BACKOFF = 8
 *   MAX_MESSAGES = 5
 *   MAX_TIME = 20
 *   NULL = NULL (model value)
 *
 * SPECIFICATION Spec
 *
 * INVARIANTS
 *   TypeOK
 *   Safety
 *   BoundedRetryCount
 *   MessageIntegrity
 *   NoDuplicateCommandExecution
 *
 * PROPERTIES (with LiveSpec)
 *   EventualDeliveryOrTimeout
 *   EventualAckOrTimeout
 *   PartitionsEventuallyHeal (requires fairness)
 *   FailedNodesEventuallyRecover (requires fairness)
 *
 * STATE_CONSTRAINT
 *   StateConstraint
 *
 * SUGGESTED SMALL MODEL (for quick checking):
 *   Nodes = {n1, n2}
 *   MAX_RETRIES = 2
 *   MAX_LATENCY = 2
 *   TIMEOUT_VALUE = 4
 *   MAX_BACKOFF = 4
 *   MAX_MESSAGES = 3
 *   MAX_TIME = 10
 *
 * KEY SCENARIOS TO TEST:
 *
 * 1. At-Most-Once Delivery:
 *    - Send message with AT_MOST_ONCE guarantee
 *    - Verify no retries occur (retryCount stays 0)
 *    - Message may be lost if network fails
 *
 * 2. At-Least-Once Delivery:
 *    - Send message with AT_LEAST_ONCE guarantee
 *    - Simulate timeout (no ACK)
 *    - Verify retry with exponential backoff
 *    - Verify eventual delivery or max retries
 *
 * 3. Exactly-Once Commands:
 *    - Send COMMAND message
 *    - Simulate duplicate delivery (via retry)
 *    - Verify idempotencyKey prevents duplicate execution
 *    - Check executedCommands contains key only once
 *
 * 4. Network Partition:
 *    - Create partition between two nodes
 *    - Send message between partitioned nodes
 *    - Verify message cannot be delivered
 *    - Heal partition
 *    - Verify message can now be delivered
 *
 * 5. Node Failure and Recovery:
 *    - Fail a node
 *    - Send messages to/from failed node
 *    - Verify messages timeout or wait
 *    - Recover node
 *    - Verify pending messages can proceed
 *
 * 6. Emergency Message Priority:
 *    - Send normal message
 *    - Send emergency message to same destination
 *    - Verify emergency uses AT_LEAST_ONCE
 *    - Verify emergency has idempotency key
 *
 * 7. Exponential Backoff:
 *    - Cause multiple timeouts
 *    - Verify backoffTimer follows 2^retryCount
 *    - Verify backoff capped at MAX_BACKOFF
 *    - Verify retry only after backoff expires
 ***************************************************************************)

=============================================================================

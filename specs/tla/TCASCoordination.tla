--------------------------- MODULE TCASCoordination ---------------------------
(***************************************************************************
 * TCASCoordination - Formal specification of TCAS II coordination logic
 *
 * This module models the coordinated resolution advisory (RA) process
 * between two TCAS-equipped aircraft to ensure complementary maneuvers.
 *
 * Correspondence:
 *   PRISM: specs/prism/dtmc/tcas_performance.pm
 *   Python: src/atcsim/atc/tcas_model.py, src/atcsim/agents/integration.py
 *
 * Key Features:
 *   - Mode S data link coordination between aircraft
 *   - Complementary RA selection (one climbs, one descends)
 *   - Sense reversal when initial RA ineffective
 *   - ATC notification and coordination
 *
 * Safety Properties:
 *   - ComplementaryRAs: Aircraft never receive same-direction RAs
 *   - NoCollision: Vertical separation always maintained or increasing
 *   - CoordinationBeforeRA: RAs only issued after successful coordination
 *   - SenseReversalCorrect: Sense reversal produces complementary maneuvers
 *
 * Liveness Properties:
 *   - RAEventuallyIssued: If collision course, RA eventually issued
 *   - ConflictEventuallyResolved: All conflicts eventually resolve
 *
 * References:
 *   - TCAS II Version 7.1 (DO-185B)
 *   - FAA AC 20-131A
 *   - Eurocontrol ACAS Guide
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of exactly 2 aircraft in encounter
    MaxTime,            \* Maximum simulation time for bounded checking
    TAU,                \* Time to collision threshold for TA (seconds)
    ALIM,               \* Altitude limit for RA (feet)
    DMOD,               \* Distance modification (horizontal threshold)
    NULL                \* Sentinel value

ASSUME Cardinality(Aircraft) = 2  \* TCAS coordination is pairwise

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* TCAS alert states (matching TCAS II logic)
TCASStates == {"CLEAR", "PROXIMATE", "TA", "RA", "COORDINATING", "MANEUVERING", "RESOLVED"}

\* RA sense (vertical direction)
RASense == {"CLIMB", "DESCEND", "LEVEL_OFF", "MONITOR_VS", NULL}

\* RA strength (rate of climb/descent)
RAStrength == {"PREVENTIVE", "CORRECTIVE", "INCREASE", "REVERSAL"}

\* Pilot response types
PilotResponses == {"COMPLYING", "DELAYING", "OPPOSITE", "IGNORING", NULL}

\* Coordination message types (Mode S data link)
CoordMessageTypes == {"INTENT", "RESOLUTION", "REVERSAL", "CLEAR"}

\* Aircraft state record
AircraftRecord == [
    callsign: Aircraft,
    altitude: Int,                    \* Feet MSL
    vertical_speed: Int,              \* Feet per minute
    tcas_state: TCASStates,
    ra_sense: RASense,
    ra_strength: RAStrength \cup {NULL},
    pilot_response: PilotResponses,
    coord_intent_received: BOOLEAN,   \* Received coordination from other aircraft
    coord_intent_sent: BOOLEAN        \* Sent coordination to other aircraft
]

\* Coordination message record
CoordMessage == [
    from: Aircraft,
    to: Aircraft,
    type: CoordMessageTypes,
    sense: RASense,
    timestamp: Nat
]

VARIABLES
    aircraft,           \* aircraft[a] = AircraftRecord
    messages,           \* Pending coordination messages
    time,               \* Current simulation time
    closestApproach,    \* Minimum vertical separation achieved
    collision,          \* Whether collision occurred
    encounter_id        \* Unique encounter identifier

(***************************************************************************
 * Type Invariant
 ***************************************************************************)

TypeOK ==
    /\ aircraft \in [Aircraft -> AircraftRecord]
    /\ messages \subseteq CoordMessage
    /\ time \in 0..MaxTime
    /\ closestApproach \in Int
    /\ collision \in BOOLEAN
    /\ encounter_id \in Nat

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Get the other aircraft in the encounter
OtherAircraft(a) ==
    CHOOSE b \in Aircraft : b /= a

\* Calculate vertical separation
VerticalSeparation ==
    LET ac_list == SetToSeq(Aircraft)
    IN Abs(aircraft[ac_list[1]].altitude - aircraft[ac_list[2]].altitude)

\* Check if aircraft are on collision course
OnCollisionCourse ==
    LET ac_list == SetToSeq(Aircraft)
        a1 == ac_list[1]
        a2 == ac_list[2]
        alt_diff == aircraft[a1].altitude - aircraft[a2].altitude
        vs_diff == aircraft[a1].vertical_speed - aircraft[a2].vertical_speed
    IN
    \* Converging: separation decreasing
    (alt_diff > 0 /\ vs_diff < 0) \/
    (alt_diff < 0 /\ vs_diff > 0) \/
    (alt_diff = 0 /\ aircraft[a1].vertical_speed /= aircraft[a2].vertical_speed)

\* Determine appropriate RA sense for an aircraft
\* The aircraft with lower altitude should climb, higher should descend
AppropriateRASense(a) ==
    LET other == OtherAircraft(a)
    IN
    IF aircraft[a].altitude < aircraft[other].altitude
    THEN "CLIMB"
    ELSE IF aircraft[a].altitude > aircraft[other].altitude
    THEN "DESCEND"
    ELSE \* Same altitude - use callsign as tiebreaker (deterministic)
        IF a < other THEN "CLIMB" ELSE "DESCEND"

\* Check if RAs are complementary
AreComplementary(sense1, sense2) ==
    \/ (sense1 = "CLIMB" /\ sense2 = "DESCEND")
    \/ (sense1 = "DESCEND" /\ sense2 = "CLIMB")
    \/ (sense1 = "LEVEL_OFF" /\ sense2 \in {"CLIMB", "DESCEND"})
    \/ (sense2 = "LEVEL_OFF" /\ sense1 \in {"CLIMB", "DESCEND"})

\* Check if coordination is complete for both aircraft
CoordinationComplete ==
    \A a \in Aircraft:
        aircraft[a].coord_intent_received /\ aircraft[a].coord_intent_sent

\* Get pending messages for an aircraft
PendingMessagesFor(a) ==
    {m \in messages : m.to = a}

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ aircraft = [a \in Aircraft |-> [
            callsign |-> a,
            altitude |-> 35000 + (IF a = CHOOSE x \in Aircraft : TRUE THEN 0 ELSE 1000),
            vertical_speed |-> IF a = CHOOSE x \in Aircraft : TRUE THEN -1000 ELSE 1000,
            tcas_state |-> "CLEAR",
            ra_sense |-> NULL,
            ra_strength |-> NULL,
            pilot_response |-> NULL,
            coord_intent_received |-> FALSE,
            coord_intent_sent |-> FALSE
       ]]
    /\ messages = {}
    /\ time = 0
    /\ closestApproach = 99999
    /\ collision = FALSE
    /\ encounter_id = 1

(***************************************************************************
 * Actions - TCAS State Machine
 ***************************************************************************)

\* Traffic Advisory (TA) issued when within TAU seconds of collision
IssueTA(a) ==
    /\ aircraft[a].tcas_state = "CLEAR"
    /\ OnCollisionCourse
    /\ VerticalSeparation < 2000  \* Within TA threshold
    /\ time < MaxTime
    /\ aircraft' = [aircraft EXCEPT ![a].tcas_state = "TA"]
    /\ UNCHANGED <<messages, time, closestApproach, collision, encounter_id>>

\* Begin coordination process (Mode S data link)
BeginCoordination(a) ==
    LET other == OtherAircraft(a)
        intent_sense == AppropriateRASense(a)
    IN
    /\ aircraft[a].tcas_state = "TA"
    /\ ~aircraft[a].coord_intent_sent
    /\ VerticalSeparation < 1000  \* Closer, need RA
    /\ time < MaxTime
    /\ messages' = messages \cup {[
            from |-> a,
            to |-> other,
            type |-> "INTENT",
            sense |-> intent_sense,
            timestamp |-> time
       ]}
    /\ aircraft' = [aircraft EXCEPT
            ![a].tcas_state = "COORDINATING",
            ![a].coord_intent_sent = TRUE
       ]
    /\ UNCHANGED <<time, closestApproach, collision, encounter_id>>

\* Receive coordination message
ReceiveCoordination(a) ==
    /\ PendingMessagesFor(a) /= {}
    /\ time < MaxTime
    /\ LET msg == CHOOSE m \in PendingMessagesFor(a) : TRUE
       IN
       /\ messages' = messages \ {msg}
       /\ aircraft' = [aircraft EXCEPT
               ![a].coord_intent_received = TRUE
          ]
    /\ UNCHANGED <<time, closestApproach, collision, encounter_id>>

\* Issue Resolution Advisory after coordination
IssueRA(a) ==
    LET other == OtherAircraft(a)
        my_sense == AppropriateRASense(a)
        other_sense == aircraft[other].ra_sense
    IN
    /\ aircraft[a].tcas_state = "COORDINATING"
    /\ aircraft[a].coord_intent_received
    /\ aircraft[a].coord_intent_sent
    /\ time < MaxTime
    \* Only issue if RAs will be complementary
    /\ (other_sense = NULL \/ AreComplementary(my_sense, other_sense))
    /\ aircraft' = [aircraft EXCEPT
            ![a].tcas_state = "RA",
            ![a].ra_sense = my_sense,
            ![a].ra_strength = "CORRECTIVE"
       ]
    /\ UNCHANGED <<messages, time, closestApproach, collision, encounter_id>>

\* Pilot responds to RA
PilotRespond(a, response) ==
    /\ aircraft[a].tcas_state = "RA"
    /\ aircraft[a].pilot_response = NULL
    /\ response \in {"COMPLYING", "DELAYING", "OPPOSITE", "IGNORING"}
    /\ time < MaxTime
    /\ aircraft' = [aircraft EXCEPT
            ![a].tcas_state = "MANEUVERING",
            ![a].pilot_response = response
       ]
    /\ UNCHANGED <<messages, time, closestApproach, collision, encounter_id>>

\* Aircraft executes maneuver based on RA and pilot response
ExecuteManeuver(a) ==
    /\ aircraft[a].tcas_state = "MANEUVERING"
    /\ time < MaxTime
    /\ LET current_vs == aircraft[a].vertical_speed
           target_vs == CASE aircraft[a].ra_sense = "CLIMB" -> 1500
                          [] aircraft[a].ra_sense = "DESCEND" -> -1500
                          [] aircraft[a].ra_sense = "LEVEL_OFF" -> 0
                          [] OTHER -> current_vs
           response == aircraft[a].pilot_response
           actual_vs == CASE response = "COMPLYING" -> target_vs
                          [] response = "DELAYING" -> (current_vs + target_vs) \div 2
                          [] response = "OPPOSITE" -> -target_vs
                          [] response = "IGNORING" -> current_vs
                          [] OTHER -> current_vs
       IN
       aircraft' = [aircraft EXCEPT
           ![a].vertical_speed = actual_vs,
           ![a].altitude = @ + (actual_vs \div 60)  \* Per second update
       ]
    /\ UNCHANGED <<messages, time, closestApproach, collision, encounter_id>>

\* Sense reversal when current RA is not effective
SenseReversal(a) ==
    LET other == OtherAircraft(a)
        current_sense == aircraft[a].ra_sense
        new_sense == IF current_sense = "CLIMB" THEN "DESCEND"
                     ELSE IF current_sense = "DESCEND" THEN "CLIMB"
                     ELSE current_sense
    IN
    /\ aircraft[a].tcas_state = "MANEUVERING"
    /\ VerticalSeparation < 500  \* Still too close
    /\ ~AreComplementary(aircraft[a].ra_sense, aircraft[other].ra_sense)
    /\ time < MaxTime
    /\ aircraft' = [aircraft EXCEPT
            ![a].ra_sense = new_sense,
            ![a].ra_strength = "REVERSAL"
       ]
    /\ messages' = messages \cup {[
            from |-> a,
            to |-> other,
            type |-> "REVERSAL",
            sense |-> new_sense,
            timestamp |-> time
       ]}
    /\ UNCHANGED <<time, closestApproach, collision, encounter_id>>

\* Conflict resolved - return to clear
ResolveConflict(a) ==
    /\ aircraft[a].tcas_state \in {"RA", "MANEUVERING"}
    /\ VerticalSeparation >= 1000  \* Separation restored
    /\ ~OnCollisionCourse
    /\ time < MaxTime
    /\ aircraft' = [aircraft EXCEPT
            ![a].tcas_state = "RESOLVED",
            ![a].ra_sense = NULL,
            ![a].ra_strength = NULL,
            ![a].pilot_response = NULL,
            ![a].coord_intent_received = FALSE,
            ![a].coord_intent_sent = FALSE
       ]
    /\ messages' = messages \cup {[
            from |-> a,
            to |-> OtherAircraft(a),
            type |-> "CLEAR",
            sense |-> NULL,
            timestamp |-> time
       ]}
    /\ UNCHANGED <<time, closestApproach, collision, encounter_id>>

\* Time progresses
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ closestApproach' = IF VerticalSeparation < closestApproach
                          THEN VerticalSeparation
                          ELSE closestApproach
    /\ collision' = collision \/ (VerticalSeparation < 100)  \* NMAC threshold
    /\ UNCHANGED <<aircraft, messages, encounter_id>>

(***************************************************************************
 * Complete Specification
 ***************************************************************************)

Next ==
    \/ \E a \in Aircraft: IssueTA(a)
    \/ \E a \in Aircraft: BeginCoordination(a)
    \/ \E a \in Aircraft: ReceiveCoordination(a)
    \/ \E a \in Aircraft: IssueRA(a)
    \/ \E a \in Aircraft, r \in {"COMPLYING", "DELAYING", "OPPOSITE", "IGNORING"}:
        PilotRespond(a, r)
    \/ \E a \in Aircraft: ExecuteManeuver(a)
    \/ \E a \in Aircraft: SenseReversal(a)
    \/ \E a \in Aircraft: ResolveConflict(a)
    \/ Tick

vars == <<aircraft, messages, time, closestApproach, collision, encounter_id>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* PROPERTY 1: Aircraft with active RAs always have complementary senses
\* This is the core TCAS safety property
ComplementaryRAs ==
    LET ac_list == SetToSeq(Aircraft)
        a1 == ac_list[1]
        a2 == ac_list[2]
    IN
    (aircraft[a1].ra_sense /= NULL /\ aircraft[a2].ra_sense /= NULL)
        => AreComplementary(aircraft[a1].ra_sense, aircraft[a2].ra_sense)

\* PROPERTY 2: No collision occurs (vertical separation maintained)
NoCollision ==
    ~collision

\* PROPERTY 3: RAs only issued after coordination phase
\* Cannot be in RA state without having sent and received coordination
CoordinationBeforeRA ==
    \A a \in Aircraft:
        aircraft[a].tcas_state = "RA"
            => (aircraft[a].coord_intent_sent /\ aircraft[a].coord_intent_received)

\* PROPERTY 4: Sense reversal produces valid complementary maneuvers
SenseReversalCorrect ==
    LET ac_list == SetToSeq(Aircraft)
        a1 == ac_list[1]
        a2 == ac_list[2]
    IN
    (aircraft[a1].ra_strength = "REVERSAL" \/ aircraft[a2].ra_strength = "REVERSAL")
        => AreComplementary(aircraft[a1].ra_sense, aircraft[a2].ra_sense)

\* PROPERTY 5: TA always precedes RA
TAPrecedesRA ==
    \A a \in Aircraft:
        aircraft[a].tcas_state = "RA"
            => aircraft[OtherAircraft(a)].tcas_state \in {"TA", "COORDINATING", "RA", "MANEUVERING", "RESOLVED"}

\* PROPERTY 6: Messages are always between different aircraft
ValidMessages ==
    \A m \in messages: m.from /= m.to

\* Combined safety invariant
Safety ==
    /\ TypeOK
    /\ ComplementaryRAs
    /\ NoCollision
    /\ CoordinationBeforeRA
    /\ SenseReversalCorrect
    /\ ValidMessages

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* If on collision course with TA, RA eventually issued
RAEventuallyIssued ==
    \A a \in Aircraft:
        (aircraft[a].tcas_state = "TA" /\ OnCollisionCourse)
            ~> (aircraft[a].tcas_state \in {"RA", "MANEUVERING", "RESOLVED"})

\* All conflicts eventually resolve
ConflictEventuallyResolved ==
    \A a \in Aircraft:
        (aircraft[a].tcas_state \in {"RA", "MANEUVERING"})
            ~> (aircraft[a].tcas_state = "RESOLVED" \/ collision)

\* Coordination messages eventually delivered
MessagesEventuallyDelivered ==
    \A a \in Aircraft:
        (aircraft[a].coord_intent_sent /\ ~aircraft[OtherAircraft(a)].coord_intent_received)
            ~> (aircraft[OtherAircraft(a)].coord_intent_received)

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A a \in Aircraft:
        /\ WF_vars(ReceiveCoordination(a))
        /\ WF_vars(IssueRA(a))
        /\ WF_vars(ExecuteManeuver(a))
        /\ WF_vars(ResolveConflict(a))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Auxiliary Definitions
 ***************************************************************************)

\* Track closest approach for analysis
MinSeparation == closestApproach

\* Count active RAs
ActiveRACount ==
    Cardinality({a \in Aircraft : aircraft[a].tcas_state \in {"RA", "MANEUVERING"}})

\* Check if both aircraft coordinated
BothCoordinated ==
    \A a \in Aircraft: aircraft[a].coord_intent_sent /\ aircraft[a].coord_intent_received

\* Deadlock freedom
NoDeadlock ==
    \/ time >= MaxTime
    \/ ENABLED Tick
    \/ \E a \in Aircraft:
        \/ ENABLED IssueTA(a)
        \/ ENABLED BeginCoordination(a)
        \/ ENABLED ReceiveCoordination(a)
        \/ ENABLED IssueRA(a)
        \/ ENABLED ExecuteManeuver(a)
        \/ ENABLED ResolveConflict(a)

=============================================================================

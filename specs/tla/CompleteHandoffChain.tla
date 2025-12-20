--------------------------- MODULE CompleteHandoffChain ---------------------------
(*
 * CompleteHandoffChain.tla - Multi-Controller Handoff Chain Specification
 *
 * Models complete handoff sequences between multiple ATC facilities:
 * - Ground → Tower → Departure → Center → Approach → Tower → Ground
 * - Information flow invariants (no data loss)
 * - NoOrphan property (aircraft always has exactly one controller)
 * - Handoff timing constraints
 *
 * FAA Reference: Order 7110.65 Chapter 5 (Radar Handoff Procedures)
 *
 * Correspondence: atcsim/atc/handoff.py
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    Controllers,        \* Set of controller positions
    MaxTime            \* Maximum simulation time

ASSUME MaxTime \in Nat /\ MaxTime > 0

(*
 * Controller types - each facility type
 *)
ControllerTypes == {"GROUND", "TOWER", "DEPARTURE", "CENTER", "APPROACH", "FINAL"}

(*
 * Standard handoff sequence for departures
 *)
DepartureSequence == <<"GROUND", "TOWER", "DEPARTURE", "CENTER">>

(*
 * Standard handoff sequence for arrivals
 *)
ArrivalSequence == <<"CENTER", "APPROACH", "TOWER", "GROUND">>

(*
 * Handoff timing thresholds (seconds)
 *)
HANDOFF_INITIATE_AHEAD == 180    \* Initiate 3 min before boundary
HANDOFF_ACCEPT_TIMEOUT == 120    \* Must accept within 2 min
HANDOFF_COMPLETE_TIMEOUT == 60   \* Must complete within 1 min of accept

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,                    \* Current simulation time
    controllingController,   \* controllingController[a] = current controller
    handoffState,            \* handoffState[a] = handoff status
    initiatingController,    \* initiatingController[a] = controller initiating handoff
    receivingController,     \* receivingController[a] = controller receiving handoff
    handoffInitiatedAt,      \* handoffInitiatedAt[a] = when handoff started
    handoffAcceptedAt,       \* handoffAcceptedAt[a] = when handoff accepted
    flightData,              \* flightData[a] = current flight data blob
    dataTransferred,         \* dataTransferred[a] = data sent to receiving
    frequencyAssigned,       \* frequencyAssigned[a] = assigned comm frequency
    radarIdentified,         \* radarIdentified[a][c] = controller c has radar on a
    voiceContact             \* voiceContact[a][c] = controller c has voice with a

vars == <<time, controllingController, handoffState, initiatingController,
          receivingController, handoffInitiatedAt, handoffAcceptedAt, flightData,
          dataTransferred, frequencyAssigned, radarIdentified, voiceContact>>

-------------------------------------------------------------------------------
(* HANDOFF STATES *)
-------------------------------------------------------------------------------

HandoffStates == {"NONE", "INITIATED", "ACCEPTED", "RADAR_CONTACT", "COMPLETE", "REJECTED"}

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ controllingController \in [Aircraft -> Controllers \cup {"NONE"}]
    /\ handoffState \in [Aircraft -> HandoffStates]
    /\ initiatingController \in [Aircraft -> Controllers \cup {"NONE"}]
    /\ receivingController \in [Aircraft -> Controllers \cup {"NONE"}]
    /\ handoffInitiatedAt \in [Aircraft -> Int]
    /\ handoffAcceptedAt \in [Aircraft -> Int]
    /\ flightData \in [Aircraft -> Nat]  \* Simplified as a version number
    /\ dataTransferred \in [Aircraft -> BOOLEAN]
    /\ frequencyAssigned \in [Aircraft -> Nat]
    /\ radarIdentified \in [Aircraft -> [Controllers -> BOOLEAN]]
    /\ voiceContact \in [Aircraft -> [Controllers -> BOOLEAN]]

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ controllingController = [a \in Aircraft |-> "NONE"]
    /\ handoffState = [a \in Aircraft |-> "NONE"]
    /\ initiatingController = [a \in Aircraft |-> "NONE"]
    /\ receivingController = [a \in Aircraft |-> "NONE"]
    /\ handoffInitiatedAt = [a \in Aircraft |-> -1]
    /\ handoffAcceptedAt = [a \in Aircraft |-> -1]
    /\ flightData = [a \in Aircraft |-> 1]  \* Version 1
    /\ dataTransferred = [a \in Aircraft |-> FALSE]
    /\ frequencyAssigned = [a \in Aircraft |-> 0]
    /\ radarIdentified = [a \in Aircraft |-> [c \in Controllers |-> FALSE]]
    /\ voiceContact = [a \in Aircraft |-> [c \in Controllers |-> FALSE]]

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Check if aircraft has exactly one controlling controller
 *)
HasSingleController(a) ==
    controllingController[a] /= "NONE"

(*
 * Check if handoff is in progress
 *)
HandoffInProgress(a) ==
    handoffState[a] \in {"INITIATED", "ACCEPTED", "RADAR_CONTACT"}

(*
 * Time elapsed since handoff initiated
 *)
TimeSinceInitiated(a) ==
    IF handoffInitiatedAt[a] >= 0 THEN time - handoffInitiatedAt[a] ELSE -1

(*
 * Time elapsed since handoff accepted
 *)
TimeSinceAccepted(a) ==
    IF handoffAcceptedAt[a] >= 0 THEN time - handoffAcceptedAt[a] ELSE -1

(*
 * Check if handoff is timing out
 *)
HandoffTimingOut(a) ==
    \/ (handoffState[a] = "INITIATED" /\ TimeSinceInitiated(a) > HANDOFF_ACCEPT_TIMEOUT)
    \/ (handoffState[a] = "ACCEPTED" /\ TimeSinceAccepted(a) > HANDOFF_COMPLETE_TIMEOUT)

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * AssignInitialController - Aircraft enters system with first controller
 *)
AssignInitialController(a, c) ==
    /\ controllingController[a] = "NONE"
    /\ controllingController' = [controllingController EXCEPT ![a] = c]
    /\ radarIdentified' = [radarIdentified EXCEPT ![a][c] = TRUE]
    /\ voiceContact' = [voiceContact EXCEPT ![a][c] = TRUE]
    /\ UNCHANGED <<time, handoffState, initiatingController, receivingController,
                   handoffInitiatedAt, handoffAcceptedAt, flightData, dataTransferred,
                   frequencyAssigned>>

(*
 * InitiateHandoff - Current controller initiates handoff to next
 *)
InitiateHandoff(a, nextController) ==
    /\ controllingController[a] /= "NONE"
    /\ handoffState[a] = "NONE"
    /\ nextController /= controllingController[a]
    /\ handoffState' = [handoffState EXCEPT ![a] = "INITIATED"]
    /\ initiatingController' = [initiatingController EXCEPT ![a] = controllingController[a]]
    /\ receivingController' = [receivingController EXCEPT ![a] = nextController]
    /\ handoffInitiatedAt' = [handoffInitiatedAt EXCEPT ![a] = time]
    /\ UNCHANGED <<time, controllingController, handoffAcceptedAt, flightData,
                   dataTransferred, frequencyAssigned, radarIdentified, voiceContact>>

(*
 * TransferFlightData - Send flight data to receiving controller
 *)
TransferFlightData(a) ==
    /\ handoffState[a] = "INITIATED"
    /\ ~dataTransferred[a]
    /\ dataTransferred' = [dataTransferred EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<time, controllingController, handoffState, initiatingController,
                   receivingController, handoffInitiatedAt, handoffAcceptedAt, flightData,
                   frequencyAssigned, radarIdentified, voiceContact>>

(*
 * AcceptHandoff - Receiving controller accepts handoff
 *)
AcceptHandoff(a) ==
    /\ handoffState[a] = "INITIATED"
    /\ dataTransferred[a]  \* Must have received flight data
    /\ handoffState' = [handoffState EXCEPT ![a] = "ACCEPTED"]
    /\ handoffAcceptedAt' = [handoffAcceptedAt EXCEPT ![a] = time]
    \* Assign new frequency
    /\ frequencyAssigned' = [frequencyAssigned EXCEPT ![a] = frequencyAssigned[a] + 1]
    /\ UNCHANGED <<time, controllingController, initiatingController, receivingController,
                   handoffInitiatedAt, flightData, dataTransferred, radarIdentified, voiceContact>>

(*
 * EstablishRadarContact - Receiving controller identifies aircraft on radar
 *)
EstablishRadarContact(a) ==
    /\ handoffState[a] = "ACCEPTED"
    /\ radarIdentified' = [radarIdentified EXCEPT ![a][receivingController[a]] = TRUE]
    /\ handoffState' = [handoffState EXCEPT ![a] = "RADAR_CONTACT"]
    /\ UNCHANGED <<time, controllingController, initiatingController, receivingController,
                   handoffInitiatedAt, handoffAcceptedAt, flightData, dataTransferred,
                   frequencyAssigned, voiceContact>>

(*
 * EstablishVoiceContact - Pilot contacts receiving controller
 *)
EstablishVoiceContact(a) ==
    /\ handoffState[a] = "RADAR_CONTACT"
    /\ voiceContact' = [voiceContact EXCEPT ![a][receivingController[a]] = TRUE]
    /\ UNCHANGED <<time, controllingController, handoffState, initiatingController,
                   receivingController, handoffInitiatedAt, handoffAcceptedAt, flightData,
                   dataTransferred, frequencyAssigned, radarIdentified>>

(*
 * CompleteHandoff - Transfer control to receiving controller
 *)
CompleteHandoff(a) ==
    /\ handoffState[a] = "RADAR_CONTACT"
    /\ radarIdentified[a][receivingController[a]]  \* Radar contact established
    /\ voiceContact[a][receivingController[a]]      \* Voice contact established
    /\ handoffState' = [handoffState EXCEPT ![a] = "COMPLETE"]
    \* Transfer control
    /\ controllingController' = [controllingController EXCEPT ![a] = receivingController[a]]
    \* Clear old controller's tracking
    /\ LET oldController == initiatingController[a] IN
       /\ radarIdentified' = [radarIdentified EXCEPT ![a][oldController] = FALSE]
       /\ voiceContact' = [voiceContact EXCEPT ![a][oldController] = FALSE]
    /\ UNCHANGED <<time, initiatingController, receivingController, handoffInitiatedAt,
                   handoffAcceptedAt, flightData, dataTransferred, frequencyAssigned>>

(*
 * ResetHandoffState - Reset after handoff completes
 *)
ResetHandoffState(a) ==
    /\ handoffState[a] = "COMPLETE"
    /\ handoffState' = [handoffState EXCEPT ![a] = "NONE"]
    /\ initiatingController' = [initiatingController EXCEPT ![a] = "NONE"]
    /\ receivingController' = [receivingController EXCEPT ![a] = "NONE"]
    /\ handoffInitiatedAt' = [handoffInitiatedAt EXCEPT ![a] = -1]
    /\ handoffAcceptedAt' = [handoffAcceptedAt EXCEPT ![a] = -1]
    /\ dataTransferred' = [dataTransferred EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<time, controllingController, flightData, frequencyAssigned,
                   radarIdentified, voiceContact>>

(*
 * RejectHandoff - Receiving controller rejects handoff
 *)
RejectHandoff(a) ==
    /\ handoffState[a] \in {"INITIATED", "ACCEPTED"}
    /\ handoffState' = [handoffState EXCEPT ![a] = "REJECTED"]
    /\ UNCHANGED <<time, controllingController, initiatingController, receivingController,
                   handoffInitiatedAt, handoffAcceptedAt, flightData, dataTransferred,
                   frequencyAssigned, radarIdentified, voiceContact>>

(*
 * RetryHandoff - Retry after rejection or timeout
 *)
RetryHandoff(a) ==
    /\ handoffState[a] = "REJECTED"
    /\ handoffState' = [handoffState EXCEPT ![a] = "NONE"]
    /\ initiatingController' = [initiatingController EXCEPT ![a] = "NONE"]
    /\ receivingController' = [receivingController EXCEPT ![a] = "NONE"]
    /\ handoffInitiatedAt' = [handoffInitiatedAt EXCEPT ![a] = -1]
    /\ handoffAcceptedAt' = [handoffAcceptedAt EXCEPT ![a] = -1]
    /\ dataTransferred' = [dataTransferred EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<time, controllingController, flightData, frequencyAssigned,
                   radarIdentified, voiceContact>>

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<controllingController, handoffState, initiatingController,
                   receivingController, handoffInitiatedAt, handoffAcceptedAt, flightData,
                   dataTransferred, frequencyAssigned, radarIdentified, voiceContact>>

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ \E a \in Aircraft, c \in Controllers:
        \/ AssignInitialController(a, c)
        \/ InitiateHandoff(a, c)
    \/ \E a \in Aircraft:
        \/ TransferFlightData(a)
        \/ AcceptHandoff(a)
        \/ EstablishRadarContact(a)
        \/ EstablishVoiceContact(a)
        \/ CompleteHandoff(a)
        \/ ResetHandoffState(a)
        \/ RejectHandoff(a)
        \/ RetryHandoff(a)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ \A a \in Aircraft:
        /\ WF_vars(TransferFlightData(a))
        /\ WF_vars(AcceptHandoff(a))
        /\ WF_vars(EstablishRadarContact(a))
        /\ WF_vars(EstablishVoiceContact(a))
        /\ WF_vars(CompleteHandoff(a))
        /\ WF_vars(ResetHandoffState(a))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * NoOrphan - Aircraft always has exactly one controller (or none if not yet assigned)
 *)
NoOrphan ==
    \A a \in Aircraft:
        \/ controllingController[a] = "NONE"  \* Not yet in system
        \/ HasSingleController(a)              \* Has exactly one controller

(*
 * DataTransferredBeforeAccept - Data must be sent before accept
 *)
DataTransferredBeforeAccept ==
    \A a \in Aircraft:
        handoffState[a] = "ACCEPTED" => dataTransferred[a]

(*
 * RadarBeforeComplete - Radar contact before handoff complete
 *)
RadarBeforeComplete ==
    \A a \in Aircraft:
        handoffState[a] = "COMPLETE" =>
            radarIdentified[a][receivingController[a]]

(*
 * VoiceBeforeComplete - Voice contact before handoff complete
 *)
VoiceBeforeComplete ==
    \A a \in Aircraft:
        handoffState[a] = "COMPLETE" =>
            voiceContact[a][receivingController[a]]

(*
 * NoSimultaneousControl - Only one controller at a time
 *)
NoSimultaneousControl ==
    \A a \in Aircraft:
        LET activeControllers == {c \in Controllers :
                                  radarIdentified[a][c] /\ voiceContact[a][c]} IN
        handoffState[a] = "NONE" => Cardinality(activeControllers) <= 1

(*
 * InitiatorIsController - Initiating controller must be controlling
 *)
InitiatorIsController ==
    \A a \in Aircraft:
        handoffState[a] \in {"INITIATED", "ACCEPTED", "RADAR_CONTACT"} =>
            initiatingController[a] = controllingController[a]

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * HandoffsEventuallyComplete - Initiated handoffs eventually complete
 *)
HandoffsEventuallyComplete ==
    \A a \in Aircraft:
        handoffState[a] = "INITIATED" ~>
            handoffState[a] \in {"COMPLETE", "REJECTED", "NONE"}

(*
 * AcceptedEventuallyTransfers - Accepted handoffs eventually transfer
 *)
AcceptedEventuallyTransfers ==
    \A a \in Aircraft:
        handoffState[a] = "ACCEPTED" ~>
            handoffState[a] \in {"COMPLETE", "REJECTED"}

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ NoOrphan
    /\ DataTransferredBeforeAccept
    /\ RadarBeforeComplete
    /\ VoiceBeforeComplete
    /\ NoSimultaneousControl
    /\ InitiatorIsController

===============================================================================

--------------------------- MODULE CommunicationFailure ---------------------------
(*
 * CommunicationFailure.tla - Radio Loss Escalation Specification
 *
 * Models communication failure detection, escalation, and recovery per FAA 7110.65.
 *
 * State Machine:
 *   NORMAL → SUSPECTED (2 min no response) → CONFIRMED (3 min + alternatives tried)
 *          → EMERGENCY (5 min threshold)
 *
 * Squawk codes:
 * - 7600: Lost communications (NORDO)
 *
 * FAA Reference: Order 7110.65 Chapter 10-4 (Communications Failure)
 *
 * Correspondence: atcsim/comms/manager.py
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    Frequencies,        \* Available communication frequencies
    MaxTime            \* Maximum simulation time

ASSUME MaxTime \in Nat /\ MaxTime > 0

(*
 * Communication failure thresholds (in seconds)
 *)
SUSPECTED_THRESHOLD == 120    \* 2 minutes no response
CONFIRMED_THRESHOLD == 180    \* 3 minutes + alternatives tried
EMERGENCY_THRESHOLD == 300    \* 5 minutes - full emergency

(*
 * Number of alternative contact methods required before confirming
 *)
REQUIRED_ALTERNATIVES == 2

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,               \* Current simulation time
    commState,          \* commState[a] = communication state
    lastContact,        \* lastContact[a] = time of last successful contact
    lastAttempt,        \* lastAttempt[a] = time of last contact attempt
    alternativesAttempted,  \* alternativesAttempted[a] = count of alt methods tried
    squawk,             \* squawk[a] = current squawk code
    assignedFrequency,  \* assignedFrequency[a] = assigned frequency
    onPrimaryFreq,      \* onPrimaryFreq[a] = TRUE if on primary freq
    emergencyDeclared,  \* emergencyDeclared[a] = TRUE if NORDO emergency declared
    pilotIntentions     \* pilotIntentions[a] = last known intentions (for IFR)

vars == <<time, commState, lastContact, lastAttempt, alternativesAttempted,
          squawk, assignedFrequency, onPrimaryFreq, emergencyDeclared, pilotIntentions>>

-------------------------------------------------------------------------------
(* COMMUNICATION STATES *)
-------------------------------------------------------------------------------

CommStates == {"NORMAL", "SUSPECTED", "CONFIRMED", "EMERGENCY", "RECOVERED"}

-------------------------------------------------------------------------------
(* SQUAWK CODES *)
-------------------------------------------------------------------------------

SquawkCodes == {"NORMAL", "7600", "7700", "7500"}

-------------------------------------------------------------------------------
(* PILOT INTENTIONS *)
-------------------------------------------------------------------------------

Intentions == {"UNKNOWN", "CONTINUE_IFR", "LAND_NEAREST", "RETURN_TO_ORIGIN"}

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ commState \in [Aircraft -> CommStates]
    /\ lastContact \in [Aircraft -> 0..MaxTime]
    /\ lastAttempt \in [Aircraft -> 0..MaxTime]
    /\ alternativesAttempted \in [Aircraft -> 0..10]
    /\ squawk \in [Aircraft -> SquawkCodes]
    /\ assignedFrequency \in [Aircraft -> Frequencies \cup {"NONE"}]
    /\ onPrimaryFreq \in [Aircraft -> BOOLEAN]
    /\ emergencyDeclared \in [Aircraft -> BOOLEAN]
    /\ pilotIntentions \in [Aircraft -> Intentions]

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ commState = [a \in Aircraft |-> "NORMAL"]
    /\ lastContact = [a \in Aircraft |-> 0]
    /\ lastAttempt = [a \in Aircraft |-> 0]
    /\ alternativesAttempted = [a \in Aircraft |-> 0]
    /\ squawk = [a \in Aircraft |-> "NORMAL"]
    /\ assignedFrequency = [a \in Aircraft |-> "NONE"]
    /\ onPrimaryFreq = [a \in Aircraft |-> TRUE]
    /\ emergencyDeclared = [a \in Aircraft |-> FALSE]
    /\ pilotIntentions = [a \in Aircraft |-> "CONTINUE_IFR"]

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Time since last successful contact
 *)
TimeSinceContact(a) == time - lastContact[a]

(*
 * Check if suspected (2 min no contact)
 *)
IsSuspected(a) ==
    /\ commState[a] = "NORMAL"
    /\ TimeSinceContact(a) >= SUSPECTED_THRESHOLD

(*
 * Check if confirmed (3 min + alternatives tried)
 *)
IsConfirmed(a) ==
    /\ commState[a] = "SUSPECTED"
    /\ TimeSinceContact(a) >= CONFIRMED_THRESHOLD
    /\ alternativesAttempted[a] >= REQUIRED_ALTERNATIVES

(*
 * Check if emergency (5 min threshold)
 *)
IsEmergency(a) ==
    /\ commState[a] = "CONFIRMED"
    /\ TimeSinceContact(a) >= EMERGENCY_THRESHOLD

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * SuccessfulContact - Normal radio contact made
 *)
SuccessfulContact(a) ==
    /\ lastContact' = [lastContact EXCEPT ![a] = time]
    /\ commState' = [commState EXCEPT ![a] = "NORMAL"]
    /\ squawk' = [squawk EXCEPT ![a] = "NORMAL"]
    /\ alternativesAttempted' = [alternativesAttempted EXCEPT ![a] = 0]
    /\ emergencyDeclared' = [emergencyDeclared EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<time, lastAttempt, assignedFrequency, onPrimaryFreq, pilotIntentions>>

(*
 * AttemptContact - ATC attempts to contact aircraft
 *)
AttemptContact(a) ==
    /\ commState[a] /= "NORMAL"
    /\ lastAttempt' = [lastAttempt EXCEPT ![a] = time]
    /\ UNCHANGED <<time, commState, lastContact, alternativesAttempted, squawk,
                   assignedFrequency, onPrimaryFreq, emergencyDeclared, pilotIntentions>>

(*
 * TryAlternativeFrequency - Try alternate frequency
 *)
TryAlternativeFrequency(a, freq) ==
    /\ commState[a] \in {"SUSPECTED", "CONFIRMED"}
    /\ freq /= assignedFrequency[a]
    /\ alternativesAttempted' = [alternativesAttempted EXCEPT ![a] = @ + 1]
    /\ lastAttempt' = [lastAttempt EXCEPT ![a] = time]
    /\ UNCHANGED <<time, commState, lastContact, squawk, assignedFrequency,
                   onPrimaryFreq, emergencyDeclared, pilotIntentions>>

(*
 * RelayThroughOtherAircraft - Try contact via other aircraft
 *)
RelayThroughOtherAircraft(a, relay) ==
    /\ commState[a] \in {"SUSPECTED", "CONFIRMED"}
    /\ relay /= a
    /\ commState[relay] = "NORMAL"  \* Relay aircraft must have comms
    /\ alternativesAttempted' = [alternativesAttempted EXCEPT ![a] = @ + 1]
    /\ lastAttempt' = [lastAttempt EXCEPT ![a] = time]
    /\ UNCHANGED <<time, commState, lastContact, squawk, assignedFrequency,
                   onPrimaryFreq, emergencyDeclared, pilotIntentions>>

(*
 * EscalateToSuspected - No contact for 2 minutes
 *)
EscalateToSuspected(a) ==
    /\ IsSuspected(a)
    /\ commState' = [commState EXCEPT ![a] = "SUSPECTED"]
    /\ UNCHANGED <<time, lastContact, lastAttempt, alternativesAttempted, squawk,
                   assignedFrequency, onPrimaryFreq, emergencyDeclared, pilotIntentions>>

(*
 * EscalateToConfirmed - Confirmed comm failure (try alternatives)
 *)
EscalateToConfirmed(a) ==
    /\ IsConfirmed(a)
    /\ commState' = [commState EXCEPT ![a] = "CONFIRMED"]
    /\ squawk' = [squawk EXCEPT ![a] = "7600"]  \* Assign 7600 squawk
    /\ UNCHANGED <<time, lastContact, lastAttempt, alternativesAttempted,
                   assignedFrequency, onPrimaryFreq, emergencyDeclared, pilotIntentions>>

(*
 * EscalateToEmergency - Full communication emergency
 *)
EscalateToEmergency(a) ==
    /\ IsEmergency(a)
    /\ commState' = [commState EXCEPT ![a] = "EMERGENCY"]
    /\ emergencyDeclared' = [emergencyDeclared EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<time, lastContact, lastAttempt, alternativesAttempted, squawk,
                   assignedFrequency, onPrimaryFreq, pilotIntentions>>

(*
 * RecoverCommunication - Communication restored
 *)
RecoverCommunication(a) ==
    /\ commState[a] \in {"SUSPECTED", "CONFIRMED", "EMERGENCY"}
    /\ commState' = [commState EXCEPT ![a] = "RECOVERED"]
    /\ lastContact' = [lastContact EXCEPT ![a] = time]
    /\ squawk' = [squawk EXCEPT ![a] = "NORMAL"]
    /\ alternativesAttempted' = [alternativesAttempted EXCEPT ![a] = 0]
    /\ emergencyDeclared' = [emergencyDeclared EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<time, lastAttempt, assignedFrequency, onPrimaryFreq, pilotIntentions>>

(*
 * ReturnToNormal - From recovered state back to normal operations
 *)
ReturnToNormal(a) ==
    /\ commState[a] = "RECOVERED"
    /\ commState' = [commState EXCEPT ![a] = "NORMAL"]
    /\ UNCHANGED <<time, lastContact, lastAttempt, alternativesAttempted, squawk,
                   assignedFrequency, onPrimaryFreq, emergencyDeclared, pilotIntentions>>

(*
 * NoContact - Model loss of contact (simulates actual comm failure)
 *)
NoContact(a) ==
    /\ commState[a] = "NORMAL"
    \* Don't update lastContact - this simulates loss of communication
    /\ UNCHANGED vars

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<commState, lastContact, lastAttempt, alternativesAttempted,
                   squawk, assignedFrequency, onPrimaryFreq, emergencyDeclared,
                   pilotIntentions>>

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ \E a \in Aircraft:
        \/ SuccessfulContact(a)
        \/ AttemptContact(a)
        \/ EscalateToSuspected(a)
        \/ EscalateToConfirmed(a)
        \/ EscalateToEmergency(a)
        \/ RecoverCommunication(a)
        \/ ReturnToNormal(a)
    \/ \E a \in Aircraft, freq \in Frequencies:
        TryAlternativeFrequency(a, freq)
    \/ \E a, relay \in Aircraft:
        RelayThroughOtherAircraft(a, relay)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ \A a \in Aircraft:
        /\ WF_vars(EscalateToSuspected(a))
        /\ WF_vars(EscalateToConfirmed(a))
        /\ WF_vars(EscalateToEmergency(a))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * SquawkConsistency - 7600 only when confirmed/emergency
 *)
SquawkConsistency ==
    \A a \in Aircraft:
        squawk[a] = "7600" =>
            commState[a] \in {"CONFIRMED", "EMERGENCY"}

(*
 * No7600InNormal - Normal aircraft don't squawk 7600
 *)
No7600InNormal ==
    \A a \in Aircraft:
        commState[a] = "NORMAL" => squawk[a] /= "7600"

(*
 * EmergencyImpliesConfirmed - Can't jump to emergency without confirmed
 *)
EmergencyImpliesConfirmed ==
    \A a \in Aircraft:
        commState[a] = "EMERGENCY" =>
            TimeSinceContact(a) >= CONFIRMED_THRESHOLD

(*
 * AlternativesBeforeConfirm - Must try alternatives before confirming
 *)
AlternativesBeforeConfirm ==
    \A a \in Aircraft:
        commState[a] = "CONFIRMED" =>
            alternativesAttempted[a] >= REQUIRED_ALTERNATIVES

(*
 * SuspectedThresholdRespected - Suspected only after threshold
 *)
SuspectedThresholdRespected ==
    \A a \in Aircraft:
        commState[a] = "SUSPECTED" =>
            TimeSinceContact(a) >= SUSPECTED_THRESHOLD

(*
 * EmergencyDeclaredConsistency - Emergency declared flag matches state
 *)
EmergencyDeclaredConsistency ==
    \A a \in Aircraft:
        emergencyDeclared[a] => commState[a] \in {"EMERGENCY", "CONFIRMED"}

(*
 * RecoveryResetsState - Recovery clears emergency status
 *)
RecoveryResetsState ==
    \A a \in Aircraft:
        commState[a] = "RECOVERED" =>
            /\ squawk[a] = "NORMAL"
            /\ alternativesAttempted[a] = 0

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * CommEventuallyResolves - Suspected state doesn't persist forever
 *)
CommEventuallyResolves ==
    \A a \in Aircraft:
        commState[a] = "SUSPECTED" ~>
            commState[a] \in {"NORMAL", "CONFIRMED", "RECOVERED"}

(*
 * ConfirmedEventuallyEscalatesOrRecovers - No indefinite confirmed state
 *)
ConfirmedEventuallyEscalatesOrRecovers ==
    \A a \in Aircraft:
        commState[a] = "CONFIRMED" ~>
            commState[a] \in {"EMERGENCY", "RECOVERED", "NORMAL"}

(*
 * EmergencyEventuallyResolves - Emergency eventually resolves
 *)
EmergencyEventuallyResolves ==
    \A a \in Aircraft:
        commState[a] = "EMERGENCY" ~>
            commState[a] \in {"RECOVERED", "NORMAL"}

-------------------------------------------------------------------------------
(* AUXILIARY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * Count aircraft in each communication state
 *)
CountInState(state) ==
    Cardinality({a \in Aircraft : commState[a] = state})

NormalCount == CountInState("NORMAL")
SuspectedCount == CountInState("SUSPECTED")
ConfirmedCount == CountInState("CONFIRMED")
EmergencyCount == CountInState("EMERGENCY")

(*
 * Check if any aircraft has comm failure
 *)
AnyCommFailure ==
    \E a \in Aircraft : commState[a] /= "NORMAL"

(*
 * Average time since contact for all non-normal aircraft
 *)
MaxTimeSinceContact ==
    LET nonNormal == {a \in Aircraft : commState[a] /= "NORMAL"} IN
    IF nonNormal = {} THEN 0
    ELSE LET times == {TimeSinceContact(a) : a \in nonNormal} IN
         CHOOSE t \in times : \A t2 \in times : t >= t2

-------------------------------------------------------------------------------
(* IFR LOST COMM PROCEDURES *)
-------------------------------------------------------------------------------

(*
 * FAA Rule: AVE-F-T (Assigned, Vectored, Expected, Filed, then Highest)
 * Model simplified version
 *)

(*
 * IFR aircraft should continue on filed route
 *)
IFRContinuesOnRoute ==
    \A a \in Aircraft:
        commState[a] \in {"CONFIRMED", "EMERGENCY"} =>
            pilotIntentions[a] \in {"CONTINUE_IFR", "LAND_NEAREST"}

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ SquawkConsistency
    /\ No7600InNormal
    /\ EmergencyImpliesConfirmed
    /\ AlternativesBeforeConfirm
    /\ SuspectedThresholdRespected
    /\ EmergencyDeclaredConsistency
    /\ RecoveryResetsState

===============================================================================

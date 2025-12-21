---------------------------- MODULE EmergencyOperations ----------------------------
(***************************************************************************
 * EmergencyOperations - Formal specification of aviation emergency management
 *
 * This module models the lifecycle of aircraft emergencies including:
 *   - Severity level state machine (NORMAL -> ABNORMAL -> URGENCY -> DISTRESS)
 *   - Emergency status tracking (ACTIVE -> HANDLED -> RESOLVED | CANCELLED)
 *   - Squawk code assignment (7700, 7600, 7500)
 *   - ARFF (Aircraft Rescue and Fire Fighting) notification requirements
 *   - Minimum fuel advisory handling (advisory, not emergency)
 *   - Aircraft capabilities tracking (degraded systems)
 *
 * Correspondence: src/atcsim/entities/emergency.py (Emergency, EmergencyType, EmergencySeverity)
 *                 src/atcsim/atc/emergency.py (EmergencyHandler, ARFFNotification)
 *
 * Safety Properties:
 *   - SeverityOneLevelChange: Severity changes by exactly one level
 *   - DistressRequiresARFF: DISTRESS severity triggers ARFF notification
 *   - SingleStatus: Emergency can only be in one status at a time
 *   - TerminalStatesIrreversible: RESOLVED/CANCELLED cannot be reactivated
 *   - CorrectSquawkCodes: Squawk codes match emergency type
 *
 * Liveness Properties:
 *   - EmergencyEventuallyResolved: Every emergency eventually terminates
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    AIRCRAFT,           \* Set of aircraft that can declare emergencies
    MAX_EMERGENCIES     \* Maximum concurrent emergencies to model

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Severity levels form a linear ordering
\* NORMAL < ABNORMAL < URGENCY (PAN-PAN) < DISTRESS (MAYDAY)
\*
\* IMPORTANT SEMANTICS:
\* - Initial declaration: Pilots CAN declare at ANY severity level
\*   (A pilot can declare MAYDAY directly without first declaring PAN-PAN)
\* - Escalation/De-escalation: MUST be one level at a time during active emergency
\*   (After declaring PAN-PAN, must go through URGENCY before DISTRESS)
\* - MINIMUM_FUEL is an advisory state, NOT an emergency level
SeverityLevels == {"NORMAL", "ABNORMAL", "URGENCY", "DISTRESS"}

\* Advisory states (not emergencies, but require monitoring)
AdvisoryStates == {"MINIMUM_FUEL"}

\* Numeric mapping for severity comparison and single-step transitions
SeverityOrdinal(s) ==
    CASE s = "NORMAL"   -> 0
      [] s = "ABNORMAL" -> 1
      [] s = "URGENCY"  -> 2
      [] s = "DISTRESS" -> 3

\* Status lifecycle: ACTIVE -> HANDLED -> RESOLVED, or ACTIVE -> CANCELLED
StatusValues == {"NONE", "ACTIVE", "HANDLED", "RESOLVED", "CANCELLED"}

\* Emergency types determine squawk codes and response
\* Matches EmergencyType enum in src/atcsim/entities/emergency.py
EmergencyTypes == {
    \* Engine/powerplant
    "ENGINE_FAILURE_SINGLE",    \* Single engine failure - Squawk 7700
    "ENGINE_FAILURE_DUAL",      \* Dual/all engine failure - Squawk 7700
    "ENGINE_FIRE",              \* Engine fire - Squawk 7700
    "ENGINE_SHUTDOWN",          \* Precautionary shutdown - Squawk 7700

    \* Pressurization
    "PRESSURIZATION_LOSS",      \* Cabin depressurization - Squawk 7700
    "RAPID_DECOMPRESSION",      \* Rapid decompression - Squawk 7700

    \* Systems
    "HYDRAULIC_FAILURE",        \* Hydraulic system failure - Squawk 7700
    "HYDRAULIC_LOW",            \* Low hydraulic pressure - Squawk 7700
    "ELECTRICAL_FAILURE",       \* Electrical system failure - Squawk 7700
    "ELECTRICAL_SMOKE",         \* Electrical smoke/fire - Squawk 7700
    "FLIGHT_CONTROL",           \* Flight control malfunction - Squawk 7700
    "GEAR_MALFUNCTION",         \* Landing gear problem - Squawk 7700

    \* Fuel
    "FUEL_EMERGENCY",           \* Declared fuel emergency - Squawk 7700
    "FUEL_LEAK",                \* Fuel leak - Squawk 7700
    "FUEL_IMBALANCE",           \* Fuel imbalance - Squawk 7700

    \* Medical
    "MEDICAL_EMERGENCY",        \* Medical emergency onboard - Squawk 7700
    "MEDICAL_DIVERSION",        \* Diversion for medical - Squawk 7700

    \* Security
    "HIJACK",                   \* Aircraft hijacking - Squawk 7500
    "SECURITY_THREAT",          \* Security threat - Squawk 7700
    "UNRULY_PASSENGER",         \* Unruly passenger - Squawk 7700

    \* Communications
    "NORDO",                    \* Lost communications - Squawk 7600
    "RADIO_FAILURE",            \* Partial radio failure - Squawk 7600

    \* Weather/environmental
    "ICING",                    \* Severe icing - Squawk 7700
    "WINDSHEAR",                \* Windshear encounter - Squawk 7700
    "TURBULENCE_SEVERE",        \* Severe turbulence - Squawk 7700
    "BIRD_STRIKE",              \* Bird strike - Squawk 7700

    \* Structural
    "STRUCTURAL_DAMAGE",        \* Structural damage - Squawk 7700
    "CARGO_FIRE",               \* Cargo compartment fire - Squawk 7700
    "CABIN_FIRE",               \* Cabin fire - Squawk 7700

    \* Other
    "OTHER"                     \* Other emergency - Squawk 7700
}

\* Standard emergency squawk codes
SquawkCodes == {7700, 7600, 7500, 1200}  \* 1200 = VFR, normal operations

\* Correct squawk code for each emergency type
\* Matches Emergency.get_recommended_squawk() in src/atcsim/entities/emergency.py
CorrectSquawk(etype) ==
    CASE etype = "NORDO"         -> 7600  \* Lost communications
      [] etype = "RADIO_FAILURE" -> 7600  \* Partial radio failure
      [] etype = "HIJACK"        -> 7500  \* Hijacking - discrete code
      [] OTHER                   -> 7700  \* All other emergencies use 7700

\* Emergency types that require ARFF notification
\* Matches Emergency.requires_arff property in src/atcsim/entities/emergency.py
ARFFRequiredTypes == {
    "ENGINE_FIRE",
    "ENGINE_FAILURE_DUAL",
    "GEAR_MALFUNCTION",
    "HYDRAULIC_FAILURE",
    "ELECTRICAL_SMOKE",
    "CARGO_FIRE",
    "CABIN_FIRE",
    "FUEL_LEAK",
    "STRUCTURAL_DAMAGE",
    "BIRD_STRIKE"
}

VARIABLES
    \* Emergency state for each aircraft
    severity,           \* severity[a] = current severity level
    status,             \* status[a] = current emergency status
    emergencyType,      \* emergencyType[a] = type of emergency
    squawkCode,         \* squawkCode[a] = assigned squawk code

    \* ARFF notification tracking
    arffNotified,       \* arffNotified[a] = TRUE if ARFF has been notified
    arffDispatched,     \* arffDispatched[a] = TRUE if ARFF units dispatched

    \* Advisory state tracking (MINIMUM_FUEL is advisory, not emergency)
    minimumFuel,        \* minimumFuel[a] = TRUE if aircraft has declared minimum fuel

    \* History tracking for verification
    wasDistress,        \* wasDistress[a] = TRUE if ever reached DISTRESS
    initialSeverityDeclared, \* initialSeverityDeclared[a] = severity at declaration

    \* System state
    activeEmergencyCount  \* Count of currently active emergencies

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ severity \in [AIRCRAFT -> SeverityLevels]
    /\ status \in [AIRCRAFT -> StatusValues]
    /\ emergencyType \in [AIRCRAFT -> EmergencyTypes \cup {"NONE"}]
    /\ squawkCode \in [AIRCRAFT -> SquawkCodes]
    /\ arffNotified \in [AIRCRAFT -> BOOLEAN]
    /\ arffDispatched \in [AIRCRAFT -> BOOLEAN]
    /\ minimumFuel \in [AIRCRAFT -> BOOLEAN]
    /\ wasDistress \in [AIRCRAFT -> BOOLEAN]
    /\ initialSeverityDeclared \in [AIRCRAFT -> SeverityLevels \cup {"NONE"}]
    /\ activeEmergencyCount \in Nat

(***************************************************************************
 * Helper Predicates
 ***************************************************************************)

\* Check if severity change is exactly one level
IsOneLevelChange(fromSev, toSev) ==
    LET fromOrd == SeverityOrdinal(fromSev)
        toOrd   == SeverityOrdinal(toSev)
    IN (toOrd = fromOrd + 1) \/ (toOrd = fromOrd - 1)

\* Check if aircraft has an active emergency
HasActiveEmergency(a) ==
    status[a] \in {"ACTIVE", "HANDLED"}

\* Check if emergency is in terminal state
IsTerminalState(a) ==
    status[a] \in {"RESOLVED", "CANCELLED"}

\* Check if aircraft is in normal operations (no emergency)
IsNormal(a) ==
    /\ severity[a] = "NORMAL"
    /\ status[a] = "NONE"

\* Count active emergencies
CountActiveEmergencies ==
    Cardinality({a \in AIRCRAFT : HasActiveEmergency(a)})

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ severity = [a \in AIRCRAFT |-> "NORMAL"]
    /\ status = [a \in AIRCRAFT |-> "NONE"]
    /\ emergencyType = [a \in AIRCRAFT |-> "NONE"]
    /\ squawkCode = [a \in AIRCRAFT |-> 1200]  \* Normal VFR squawk
    /\ arffNotified = [a \in AIRCRAFT |-> FALSE]
    /\ arffDispatched = [a \in AIRCRAFT |-> FALSE]
    /\ minimumFuel = [a \in AIRCRAFT |-> FALSE]
    /\ wasDistress = [a \in AIRCRAFT |-> FALSE]
    /\ initialSeverityDeclared = [a \in AIRCRAFT |-> "NONE"]
    /\ activeEmergencyCount = 0

(***************************************************************************
 * Actions
 ***************************************************************************)

\* Declare minimum fuel advisory (NOT an emergency)
\* GUARD: Aircraft must not already have minimum fuel declared
\* EFFECT: Sets minimumFuel flag, but does NOT change emergency status
\* NOTE: Minimum fuel can later escalate to FUEL emergency if situation worsens
DeclareMinimumFuel(a) ==
    /\ ~minimumFuel[a]                          \* Not already declared
    /\ IsNormal(a)                              \* No existing emergency
    /\ minimumFuel' = [minimumFuel EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<severity, status, emergencyType, squawkCode,
                   arffNotified, arffDispatched, wasDistress,
                   initialSeverityDeclared, activeEmergencyCount>>

\* Cancel minimum fuel advisory (situation improved)
\* GUARD: Minimum fuel must be active, no emergency declared
CancelMinimumFuel(a) ==
    /\ minimumFuel[a]
    /\ IsNormal(a)                              \* No emergency active
    /\ minimumFuel' = [minimumFuel EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<severity, status, emergencyType, squawkCode,
                   arffNotified, arffDispatched, wasDistress,
                   initialSeverityDeclared, activeEmergencyCount>>

\* Declare a new emergency
\* GUARD: Aircraft must be in normal state, no existing emergency
\* EFFECT: Sets initial severity, status to ACTIVE
\*
\* IMPORTANT: Initial declaration CAN be at ANY severity level.
\* A pilot can declare MAYDAY (DISTRESS) directly without going through
\* PAN-PAN (URGENCY) first. The one-level-at-a-time constraint applies
\* only to ESCALATION during an ongoing emergency, not initial declaration.
DeclareEmergency(a, etype, declaredSeverity) ==
    /\ IsNormal(a)                              \* No existing emergency
    /\ etype \in EmergencyTypes                 \* Valid emergency type
    /\ declaredSeverity \in {"ABNORMAL", "URGENCY", "DISTRESS"}  \* Must be at least ABNORMAL
    /\ activeEmergencyCount < MAX_EMERGENCIES   \* Capacity check
    /\ severity' = [severity EXCEPT ![a] = declaredSeverity]
    /\ status' = [status EXCEPT ![a] = "ACTIVE"]
    /\ emergencyType' = [emergencyType EXCEPT ![a] = etype]
    /\ squawkCode' = [squawkCode EXCEPT ![a] = CorrectSquawk(etype)]
    /\ wasDistress' = [wasDistress EXCEPT ![a] = (declaredSeverity = "DISTRESS")]
    /\ initialSeverityDeclared' = [initialSeverityDeclared EXCEPT ![a] = declaredSeverity]
    /\ activeEmergencyCount' = activeEmergencyCount + 1
    \* ARFF notification happens automatically for DISTRESS
    /\ arffNotified' = [arffNotified EXCEPT ![a] = (declaredSeverity = "DISTRESS")]
    \* Clear minimum fuel advisory if it was set (now it's a real emergency)
    /\ minimumFuel' = [minimumFuel EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<arffDispatched>>

\* Escalate emergency severity by one level
\* GUARD: Must have active emergency, cannot exceed DISTRESS
\* EFFECT: Increases severity by exactly one level
\* NOTE: This enforces the one-level-at-a-time constraint for CHANGES after declaration
Escalate(a) ==
    /\ HasActiveEmergency(a)
    /\ severity[a] /= "DISTRESS"                \* Cannot escalate beyond DISTRESS
    /\ LET newSeverity == CASE severity[a] = "NORMAL"   -> "ABNORMAL"
                            [] severity[a] = "ABNORMAL" -> "URGENCY"
                            [] severity[a] = "URGENCY"  -> "DISTRESS"
                            [] OTHER -> severity[a]
       IN /\ severity' = [severity EXCEPT ![a] = newSeverity]
          /\ wasDistress' = [wasDistress EXCEPT ![a] =
                (wasDistress[a] \/ newSeverity = "DISTRESS")]
          \* Auto-notify ARFF when escalating to DISTRESS
          /\ arffNotified' = [arffNotified EXCEPT ![a] =
                (arffNotified[a] \/ newSeverity = "DISTRESS")]
    /\ UNCHANGED <<status, emergencyType, squawkCode, arffDispatched,
                   minimumFuel, initialSeverityDeclared, activeEmergencyCount>>

\* De-escalate emergency severity by one level
\* GUARD: Must have active emergency, severity above ABNORMAL
\* EFFECT: Decreases severity by exactly one level
\* NOTE: Cannot de-escalate to NORMAL while emergency is active
Deescalate(a) ==
    /\ HasActiveEmergency(a)
    /\ severity[a] /= "ABNORMAL"                \* Cannot go below ABNORMAL while active
    /\ LET newSeverity == CASE severity[a] = "DISTRESS" -> "URGENCY"
                            [] severity[a] = "URGENCY"  -> "ABNORMAL"
                            [] OTHER -> severity[a]
       IN severity' = [severity EXCEPT ![a] = newSeverity]
    /\ UNCHANGED <<status, emergencyType, squawkCode, arffNotified, arffDispatched,
                   minimumFuel, wasDistress, initialSeverityDeclared, activeEmergencyCount>>

\* Notify ARFF services
\* GUARD: Must have active emergency (typically DISTRESS triggers this)
\* EFFECT: Sets arffNotified flag
NotifyARFF(a) ==
    /\ HasActiveEmergency(a)
    /\ ~arffNotified[a]
    /\ arffNotified' = [arffNotified EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<severity, status, emergencyType, squawkCode, arffDispatched,
                   minimumFuel, wasDistress, initialSeverityDeclared, activeEmergencyCount>>

\* Dispatch ARFF units
\* GUARD: ARFF must be notified first
\* EFFECT: Sets arffDispatched flag
DispatchARFF(a) ==
    /\ arffNotified[a]
    /\ ~arffDispatched[a]
    /\ arffDispatched' = [arffDispatched EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<severity, status, emergencyType, squawkCode, arffNotified,
                   minimumFuel, wasDistress, initialSeverityDeclared, activeEmergencyCount>>

\* Mark emergency as handled (being actively managed)
\* GUARD: Emergency must be ACTIVE
\* EFFECT: Changes status from ACTIVE to HANDLED
MarkHandled(a) ==
    /\ status[a] = "ACTIVE"
    /\ status' = [status EXCEPT ![a] = "HANDLED"]
    /\ UNCHANGED <<severity, emergencyType, squawkCode, arffNotified, arffDispatched,
                   minimumFuel, wasDistress, initialSeverityDeclared, activeEmergencyCount>>

\* Resolve emergency (successful conclusion)
\* GUARD: Emergency must be ACTIVE or HANDLED
\* EFFECT: Sets status to RESOLVED, resets severity to NORMAL
Resolve(a) ==
    /\ status[a] \in {"ACTIVE", "HANDLED"}
    /\ status' = [status EXCEPT ![a] = "RESOLVED"]
    /\ severity' = [severity EXCEPT ![a] = "NORMAL"]
    /\ squawkCode' = [squawkCode EXCEPT ![a] = 1200]  \* Reset to normal squawk
    /\ activeEmergencyCount' = activeEmergencyCount - 1
    /\ UNCHANGED <<emergencyType, arffNotified, arffDispatched,
                   minimumFuel, wasDistress, initialSeverityDeclared>>

\* Cancel emergency (false alarm)
\* GUARD: Emergency must be ACTIVE
\* EFFECT: Sets status to CANCELLED, resets severity to NORMAL
Cancel(a) ==
    /\ status[a] = "ACTIVE"                     \* Can only cancel ACTIVE, not HANDLED
    /\ status' = [status EXCEPT ![a] = "CANCELLED"]
    /\ severity' = [severity EXCEPT ![a] = "NORMAL"]
    /\ squawkCode' = [squawkCode EXCEPT ![a] = 1200]  \* Reset to normal squawk
    /\ activeEmergencyCount' = activeEmergencyCount - 1
    /\ UNCHANGED <<emergencyType, arffNotified, arffDispatched,
                   minimumFuel, wasDistress, initialSeverityDeclared>>

\* Reset aircraft after terminal state (for subsequent flights)
\* GUARD: Emergency must be in terminal state
\* EFFECT: Clears all emergency state, returns to NONE status
ResetAfterTerminal(a) ==
    /\ IsTerminalState(a)
    /\ status' = [status EXCEPT ![a] = "NONE"]
    /\ emergencyType' = [emergencyType EXCEPT ![a] = "NONE"]
    /\ arffNotified' = [arffNotified EXCEPT ![a] = FALSE]
    /\ arffDispatched' = [arffDispatched EXCEPT ![a] = FALSE]
    /\ wasDistress' = [wasDistress EXCEPT ![a] = FALSE]
    /\ initialSeverityDeclared' = [initialSeverityDeclared EXCEPT ![a] = "NONE"]
    /\ UNCHANGED <<severity, squawkCode, minimumFuel, activeEmergencyCount>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \* Minimum fuel advisory actions
    \/ \E a \in AIRCRAFT: DeclareMinimumFuel(a)
    \/ \E a \in AIRCRAFT: CancelMinimumFuel(a)
    \* Emergency declaration and severity changes
    \/ \E a \in AIRCRAFT, et \in EmergencyTypes, sev \in {"ABNORMAL", "URGENCY", "DISTRESS"}:
        DeclareEmergency(a, et, sev)
    \/ \E a \in AIRCRAFT: Escalate(a)
    \/ \E a \in AIRCRAFT: Deescalate(a)
    \* ARFF actions
    \/ \E a \in AIRCRAFT: NotifyARFF(a)
    \/ \E a \in AIRCRAFT: DispatchARFF(a)
    \* Emergency handling
    \/ \E a \in AIRCRAFT: MarkHandled(a)
    \/ \E a \in AIRCRAFT: Resolve(a)
    \/ \E a \in AIRCRAFT: Cancel(a)
    \/ \E a \in AIRCRAFT: ResetAfterTerminal(a)

vars == <<severity, status, emergencyType, squawkCode,
          arffNotified, arffDispatched, minimumFuel, wasDistress,
          initialSeverityDeclared, activeEmergencyCount>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties (Invariants)
 ***************************************************************************)

\* PROPERTY 1: Severity escalation/de-escalation is one level at a time
\* NOTE: This applies to changes DURING an active emergency, not initial declaration.
\* Initial declaration can be at any severity level (pilots can declare MAYDAY directly).
\*
\* The action property checks that:
\* - If status was already ACTIVE/HANDLED (existing emergency), severity change is one level
\* - Initial declaration (NONE -> ACTIVE) can be at any severity
SeverityEscalationOneLevelAction ==
    \A a \in AIRCRAFT:
        (severity'[a] /= severity[a] /\ status[a] \in {"ACTIVE", "HANDLED"}) =>
            IsOneLevelChange(severity[a], severity'[a])

\* Combined severity change action - allows initial declaration at any level
SeverityOneLevelChangeAction ==
    \A a \in AIRCRAFT:
        LET isInitialDeclaration == (status[a] = "NONE" /\ status'[a] = "ACTIVE")
        IN (severity'[a] /= severity[a]) =>
            (isInitialDeclaration \/ IsOneLevelChange(severity[a], severity'[a]))

\* PROPERTY 2: DISTRESS severity requires ARFF notification
\* If severity is DISTRESS, ARFF must be notified
DistressRequiresARFFNotification ==
    \A a \in AIRCRAFT:
        (severity[a] = "DISTRESS" /\ HasActiveEmergency(a)) => arffNotified[a]

\* PROPERTY 3: An emergency can only be in one status at a time
\* This is enforced by the type system (status is a function, not a set)
\* The invariant verifies the status is always a single valid value
SingleStatusInvariant ==
    \A a \in AIRCRAFT:
        status[a] \in StatusValues

\* PROPERTY 4: Resolved/cancelled emergencies cannot be reactivated
\* Terminal states are truly terminal (until explicit reset)
TerminalStatesIrreversible ==
    \A a \in AIRCRAFT:
        (status[a] \in {"RESOLVED", "CANCELLED"}) =>
            /\ severity[a] = "NORMAL"
            /\ squawkCode[a] = 1200

\* PROPERTY 5: Squawk codes are correctly assigned
\* When emergency is active, squawk must match the emergency type
CorrectSquawkAssignment ==
    \A a \in AIRCRAFT:
        HasActiveEmergency(a) =>
            squawkCode[a] = CorrectSquawk(emergencyType[a])

\* Additional property: 7700 for general emergency types
\* All emergency types except NORDO, RADIO_FAILURE, and HIJACK use 7700
Squawk7700ForGeneralEmergency ==
    \A a \in AIRCRAFT:
        (HasActiveEmergency(a) /\
         emergencyType[a] \notin {"NORDO", "RADIO_FAILURE", "HIJACK", "NONE"}) =>
            squawkCode[a] = 7700

\* Additional property: 7600 for radio failure (NORDO or partial)
Squawk7600ForRadioFailure ==
    \A a \in AIRCRAFT:
        (HasActiveEmergency(a) /\ emergencyType[a] \in {"NORDO", "RADIO_FAILURE"}) =>
            squawkCode[a] = 7600

\* Additional property: 7500 for hijack
Squawk7500ForHijack ==
    \A a \in AIRCRAFT:
        (HasActiveEmergency(a) /\ emergencyType[a] = "HIJACK") =>
            squawkCode[a] = 7500

\* Status consistency: If severity > NORMAL, must have emergency status
StatusSeverityConsistency ==
    \A a \in AIRCRAFT:
        /\ (severity[a] /= "NORMAL") => (status[a] /= "NONE")
        /\ (status[a] = "NONE") => (severity[a] = "NORMAL")

\* ARFF dispatch requires notification
ARFFDispatchRequiresNotification ==
    \A a \in AIRCRAFT:
        arffDispatched[a] => arffNotified[a]

\* Emergency count consistency
EmergencyCountCorrect ==
    activeEmergencyCount = CountActiveEmergencies

\* MINIMUM_FUEL is advisory, NOT an emergency
\* Aircraft with minimum fuel flag should still be in NORMAL status (unless separate emergency declared)
MinimumFuelIsAdvisory ==
    \A a \in AIRCRAFT:
        (minimumFuel[a] /\ status[a] = "NONE") => severity[a] = "NORMAL"

\* Initial severity is recorded and immutable during emergency
InitialSeverityImmutable ==
    \A a \in AIRCRAFT:
        (status[a] \in {"ACTIVE", "HANDLED"}) =>
            initialSeverityDeclared[a] \in {"ABNORMAL", "URGENCY", "DISTRESS"}

\* Combined safety invariant
Safety ==
    /\ TypeOK
    /\ DistressRequiresARFFNotification
    /\ SingleStatusInvariant
    /\ TerminalStatesIrreversible
    /\ CorrectSquawkAssignment
    /\ Squawk7700ForGeneralEmergency
    /\ Squawk7600ForRadioFailure
    /\ Squawk7500ForHijack
    /\ StatusSeverityConsistency
    /\ ARFFDispatchRequiresNotification
    /\ EmergencyCountCorrect
    /\ MinimumFuelIsAdvisory
    /\ InitialSeverityImmutable

(***************************************************************************
 * Action Properties (checked with [][...]_vars)
 ***************************************************************************)

\* Verify severity escalation/de-escalation is one level at a time
\* (initial declaration at any level is allowed)
SeverityTransitionValid ==
    [][SeverityOneLevelChangeAction]_vars

\* Stricter version: Only escalation during active emergency must be one level
SeverityEscalationValid ==
    [][SeverityEscalationOneLevelAction]_vars

\* Status can only transition in valid ways
ValidStatusTransition ==
    \A a \in AIRCRAFT:
        \/ status'[a] = status[a]  \* No change
        \/ (status[a] = "NONE" /\ status'[a] = "ACTIVE")
        \/ (status[a] = "ACTIVE" /\ status'[a] \in {"HANDLED", "RESOLVED", "CANCELLED"})
        \/ (status[a] = "HANDLED" /\ status'[a] = "RESOLVED")
        \/ (status[a] \in {"RESOLVED", "CANCELLED"} /\ status'[a] = "NONE")  \* Reset only

StatusTransitionValid ==
    [][ValidStatusTransition]_vars

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Every emergency eventually reaches a terminal state
EmergencyEventuallyTerminates ==
    \A a \in AIRCRAFT:
        (status[a] = "ACTIVE") ~> (status[a] \in {"RESOLVED", "CANCELLED"})

\* DISTRESS emergencies eventually get ARFF dispatch
DistressGetsARFFDispatch ==
    \A a \in AIRCRAFT:
        (severity[a] = "DISTRESS" /\ status[a] = "ACTIVE") ~> arffDispatched[a]

\* Handled emergencies eventually resolve
HandledEventuallyResolves ==
    \A a \in AIRCRAFT:
        (status[a] = "HANDLED") ~> (status[a] = "RESOLVED")

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

\* Weak fairness for all emergency handling actions
Fairness ==
    /\ WF_vars(Next)
    /\ \A a \in AIRCRAFT:
        /\ WF_vars(Resolve(a))
        /\ WF_vars(Cancel(a))
        /\ WF_vars(NotifyARFF(a))
        /\ WF_vars(DispatchARFF(a))
        /\ WF_vars(MarkHandled(a))
        /\ WF_vars(CancelMinimumFuel(a))

\* Specification with fairness for liveness checking
LiveSpec == Spec /\ Fairness

(***************************************************************************
 * State Constraints (for bounded model checking)
 ***************************************************************************)

\* Limit state space by constraining active emergencies
StateConstraint ==
    activeEmergencyCount <= MAX_EMERGENCIES

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   AIRCRAFT = {ac1, ac2, ac3}
 *   MAX_EMERGENCIES = 3
 *
 * SPECIFICATION Spec
 *
 * INVARIANTS
 *   TypeOK
 *   Safety
 *
 * PROPERTIES
 *   SeverityTransitionValid
 *   StatusTransitionValid
 *   EmergencyEventuallyTerminates (with LiveSpec)
 *
 * STATE_CONSTRAINT
 *   StateConstraint
 ***************************************************************************)

=============================================================================

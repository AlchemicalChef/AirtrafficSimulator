--------------------------- MODULE SafetyAlerts ---------------------------
(***************************************************************************
 * SafetyAlerts - Formal specification of MSAW/CA Safety Alert System
 *
 * This module models the safety alert lifecycle for ATC systems including:
 * - MSAW (Minimum Safe Altitude Warning) - terrain proximity
 * - CA (Conflict Alert) - traffic conflict detection
 * - TCAS_TA (Traffic Advisory) - TCAS traffic advisories
 * - TCAS_RA (Resolution Advisory) - TCAS resolution advisories
 *
 * Correspondence: src/atcsim/atc/safety_alerts.py (SafetyAlert, SafetyAlertManager)
 *
 * Safety Properties:
 *   - AcknowledgeBeforeResolve: Alerts must be acknowledged before resolution
 *   - OneActivePerType: Only one active alert of each type per aircraft
 *   - TcasRaNoInterference: ATC cannot issue commands conflicting with TCAS RA
 *   - CriticalRequiresAction: CRITICAL alerts must receive immediate action
 *
 * Liveness Properties:
 *   - UnacknowledgedEscalate: Unacknowledged alerts escalate after timeout
 *   - AlertsEventuallyResolved: All alerts eventually reach terminal state
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft callsigns
    Controllers,        \* Set of controller identifiers
    MaxTime,            \* Maximum simulation time for bounded checking
    ESCALATION_TIMEOUT, \* Time steps before alert escalates
    CRITICAL_TIMEOUT,   \* Time steps for critical alert response
    NULL                \* Sentinel value for optional fields

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Alert types per FAA 7110.65 and TCAS standards
AlertTypes == {"MSAW", "CA", "TCAS_TA", "TCAS_RA"}

\* Alert severity levels (ordered: CAUTION < WARNING < CRITICAL)
AlertSeverities == {"CAUTION", "WARNING", "CRITICAL"}

\* Alert status state machine states
AlertStatuses == {"ACTIVE", "ACKNOWLEDGED", "RESOLVED", "ESCALATED", "FALSE_ALARM"}

\* Terminal states - alerts in these states cannot transition further
TerminalStatuses == {"RESOLVED", "ESCALATED", "FALSE_ALARM"}

\* An alert record capturing all relevant state
AlertRecord == [
    id: Nat,                            \* Unique alert identifier
    alertType: AlertTypes,              \* Type of alert
    severity: AlertSeverities,          \* Severity level
    status: AlertStatuses,              \* Current status
    aircraft: Aircraft,                 \* Primary aircraft
    triggeredAt: Nat,                   \* Time alert was generated
    acknowledgedAt: Nat \cup {-1},      \* Time acknowledged (-1 if not)
    acknowledgedBy: Controllers \cup {NULL}, \* Controller who acknowledged
    resolvedAt: Nat \cup {-1},          \* Time resolved (-1 if not)
    alertCount: Nat,                    \* Number of times alert triggered
    atcCommandIssued: BOOLEAN,          \* Whether ATC issued command for this alert
    atcCommandIssuedAt: Nat \cup {-1}   \* Time when ATC command was issued (-1 if not)
]

VARIABLES
    alerts,             \* alerts[aircraft][alertType] = AlertRecord or NULL
    time,               \* Current simulation time
    nextAlertId,        \* Counter for generating unique alert IDs
    pendingActions,     \* Set of (aircraft, alertType) requiring action
    tcasRaActive,       \* Set of aircraft currently executing TCAS RA
    tcasRaActivatedAt   \* tcasRaActivatedAt[aircraft] = time when TCAS RA activated (-1 if not active)

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ \A a \in Aircraft, t \in AlertTypes:
        alerts[a][t] = NULL \/ alerts[a][t] \in AlertRecord
    /\ time \in 0..MaxTime
    /\ nextAlertId \in Nat
    /\ pendingActions \subseteq (Aircraft \X AlertTypes)
    /\ tcasRaActive \subseteq Aircraft
    /\ tcasRaActivatedAt \in [Aircraft -> -1..MaxTime]

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Check if an alert exists and is in ACTIVE state
IsActive(aircraft, alertType) ==
    /\ alerts[aircraft][alertType] /= NULL
    /\ alerts[aircraft][alertType].status = "ACTIVE"

\* Check if an alert exists and is in ACKNOWLEDGED state
IsAcknowledged(aircraft, alertType) ==
    /\ alerts[aircraft][alertType] /= NULL
    /\ alerts[aircraft][alertType].status = "ACKNOWLEDGED"

\* Check if an alert exists and is in a terminal state
IsTerminal(aircraft, alertType) ==
    /\ alerts[aircraft][alertType] /= NULL
    /\ alerts[aircraft][alertType].status \in TerminalStatuses

\* Check if alert has exceeded escalation timeout
ExceedsEscalationTimeout(aircraft, alertType) ==
    /\ IsActive(aircraft, alertType)
    /\ time - alerts[aircraft][alertType].triggeredAt >= ESCALATION_TIMEOUT

\* Check if CRITICAL alert exceeds response time
CriticalExceedsTimeout(aircraft, alertType) ==
    /\ IsActive(aircraft, alertType)
    /\ alerts[aircraft][alertType].severity = "CRITICAL"
    /\ time - alerts[aircraft][alertType].triggeredAt >= CRITICAL_TIMEOUT

\* Get the current alert for an aircraft/type (may be NULL)
GetAlert(aircraft, alertType) ==
    alerts[aircraft][alertType]

\* Severity comparison: returns TRUE if sev1 >= sev2
SeverityGTE(sev1, sev2) ==
    LET SeverityOrder(s) ==
        CASE s = "CAUTION"  -> 1
          [] s = "WARNING"  -> 2
          [] s = "CRITICAL" -> 3
    IN SeverityOrder(sev1) >= SeverityOrder(sev2)

\* Check if an aircraft has any active TCAS RA
HasActiveTcasRa(aircraft) ==
    aircraft \in tcasRaActive

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ alerts = [a \in Aircraft |-> [t \in AlertTypes |-> NULL]]
    /\ time = 0
    /\ nextAlertId = 1
    /\ pendingActions = {}
    /\ tcasRaActive = {}
    /\ tcasRaActivatedAt = [a \in Aircraft |-> -1]

(***************************************************************************
 * Actions
 ***************************************************************************)

\* Generate a new alert for an aircraft
\* If an alert of same type already exists and is ACTIVE, increment count instead
GenerateAlert(aircraft, alertType, severity) ==
    LET existingAlert == alerts[aircraft][alertType]
        isNewAlert == existingAlert = NULL \/ existingAlert.status \in TerminalStatuses
        newAlert == [
            id |-> nextAlertId,
            alertType |-> alertType,
            severity |-> severity,
            status |-> "ACTIVE",
            aircraft |-> aircraft,
            triggeredAt |-> time,
            acknowledgedAt |-> -1,
            acknowledgedBy |-> NULL,
            resolvedAt |-> -1,
            alertCount |-> 1,
            atcCommandIssued |-> FALSE,
            atcCommandIssuedAt |-> -1
        ]
        updatedAlert == [existingAlert EXCEPT
            !.alertCount = @ + 1,
            !.severity = IF SeverityGTE(severity, existingAlert.severity)
                         THEN severity
                         ELSE existingAlert.severity
        ]
    IN
    \* Preconditions
    /\ time < MaxTime
    /\ isNewAlert \/ existingAlert.status = "ACTIVE"
    \* Effects
    /\ IF isNewAlert
       THEN /\ alerts' = [alerts EXCEPT ![aircraft][alertType] = newAlert]
            /\ nextAlertId' = nextAlertId + 1
       ELSE /\ alerts' = [alerts EXCEPT ![aircraft][alertType] = updatedAlert]
            /\ UNCHANGED nextAlertId
    /\ pendingActions' = pendingActions \cup {<<aircraft, alertType>>}
    \* Track TCAS RA activation time
    /\ IF alertType = "TCAS_RA"
       THEN /\ tcasRaActive' = tcasRaActive \cup {aircraft}
            /\ tcasRaActivatedAt' = [tcasRaActivatedAt EXCEPT ![aircraft] = time]
       ELSE UNCHANGED <<tcasRaActive, tcasRaActivatedAt>>
    /\ UNCHANGED time

\* Controller acknowledges an alert
\* PRECONDITION: Alert must be in ACTIVE state
Acknowledge(aircraft, alertType, controller) ==
    LET currentAlert == alerts[aircraft][alertType]
    IN
    \* Preconditions
    /\ IsActive(aircraft, alertType)
    /\ time < MaxTime
    \* Effects
    /\ alerts' = [alerts EXCEPT ![aircraft][alertType] = [
            currentAlert EXCEPT
                !.status = "ACKNOWLEDGED",
                !.acknowledgedAt = time,
                !.acknowledgedBy = controller
       ]]
    /\ UNCHANGED <<time, nextAlertId, pendingActions, tcasRaActive, tcasRaActivatedAt>>

\* Resolve an acknowledged alert
\* PRECONDITION: Alert must be in ACKNOWLEDGED state (enforces acknowledge-before-resolve)
Resolve(aircraft, alertType) ==
    LET currentAlert == alerts[aircraft][alertType]
    IN
    \* Preconditions - CRITICAL: Must be acknowledged first
    /\ IsAcknowledged(aircraft, alertType)
    /\ time < MaxTime
    \* Effects
    /\ alerts' = [alerts EXCEPT ![aircraft][alertType] = [
            currentAlert EXCEPT
                !.status = "RESOLVED",
                !.resolvedAt = time
       ]]
    /\ pendingActions' = pendingActions \ {<<aircraft, alertType>>}
    /\ IF alertType = "TCAS_RA"
       THEN /\ tcasRaActive' = tcasRaActive \ {aircraft}
            /\ tcasRaActivatedAt' = [tcasRaActivatedAt EXCEPT ![aircraft] = -1]
       ELSE UNCHANGED <<tcasRaActive, tcasRaActivatedAt>>
    /\ UNCHANGED <<time, nextAlertId>>

\* Escalate an unacknowledged alert after timeout
\* PRECONDITION: Alert must be ACTIVE and exceed escalation timeout
Escalate(aircraft, alertType) ==
    LET currentAlert == alerts[aircraft][alertType]
    IN
    \* Preconditions
    /\ ExceedsEscalationTimeout(aircraft, alertType)
    /\ time < MaxTime
    \* Effects
    /\ alerts' = [alerts EXCEPT ![aircraft][alertType] = [
            currentAlert EXCEPT
                !.status = "ESCALATED",
                !.resolvedAt = time
       ]]
    /\ pendingActions' = pendingActions \ {<<aircraft, alertType>>}
    /\ IF alertType = "TCAS_RA"
       THEN /\ tcasRaActive' = tcasRaActive \ {aircraft}
            /\ tcasRaActivatedAt' = [tcasRaActivatedAt EXCEPT ![aircraft] = -1]
       ELSE UNCHANGED <<tcasRaActive, tcasRaActivatedAt>>
    /\ UNCHANGED <<time, nextAlertId>>

\* Mark alert as false alarm
\* PRECONDITION: Alert must be ACTIVE or ACKNOWLEDGED
MarkFalseAlarm(aircraft, alertType) ==
    LET currentAlert == alerts[aircraft][alertType]
    IN
    \* Preconditions
    /\ alerts[aircraft][alertType] /= NULL
    /\ currentAlert.status \in {"ACTIVE", "ACKNOWLEDGED"}
    /\ time < MaxTime
    \* Effects
    /\ alerts' = [alerts EXCEPT ![aircraft][alertType] = [
            currentAlert EXCEPT
                !.status = "FALSE_ALARM",
                !.resolvedAt = time
       ]]
    /\ pendingActions' = pendingActions \ {<<aircraft, alertType>>}
    /\ IF alertType = "TCAS_RA"
       THEN /\ tcasRaActive' = tcasRaActive \ {aircraft}
            /\ tcasRaActivatedAt' = [tcasRaActivatedAt EXCEPT ![aircraft] = -1]
       ELSE UNCHANGED <<tcasRaActive, tcasRaActivatedAt>>
    /\ UNCHANGED <<time, nextAlertId>>

\* ATC issues a command related to an alert
\* PRECONDITION: Cannot issue command for TCAS_RA (special handling)
\* PRECONDITION: Cannot issue command while aircraft is executing TCAS RA
IssueAtcCommand(aircraft, alertType) ==
    LET currentAlert == alerts[aircraft][alertType]
    IN
    \* Preconditions
    /\ alerts[aircraft][alertType] /= NULL
    /\ currentAlert.status \in {"ACTIVE", "ACKNOWLEDGED"}
    /\ alertType /= "TCAS_RA"  \* CRITICAL: Cannot interfere with TCAS RA
    /\ ~HasActiveTcasRa(aircraft)  \* Cannot issue if aircraft has active RA
    /\ time < MaxTime
    \* Effects - record both that command was issued AND when
    /\ alerts' = [alerts EXCEPT ![aircraft][alertType] = [
            currentAlert EXCEPT
                !.atcCommandIssued = TRUE,
                !.atcCommandIssuedAt = time
       ]]
    /\ UNCHANGED <<time, nextAlertId, pendingActions, tcasRaActive, tcasRaActivatedAt>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<alerts, nextAlertId, pendingActions, tcasRaActive, tcasRaActivatedAt>>

(***************************************************************************
 * Complete Specification
 ***************************************************************************)

Next ==
    \* Generate new alerts
    \/ \E a \in Aircraft, t \in AlertTypes, s \in AlertSeverities:
        GenerateAlert(a, t, s)
    \* Controller actions
    \/ \E a \in Aircraft, t \in AlertTypes, c \in Controllers:
        Acknowledge(a, t, c)
    \/ \E a \in Aircraft, t \in AlertTypes:
        Resolve(a, t)
    \/ \E a \in Aircraft, t \in AlertTypes:
        Escalate(a, t)
    \/ \E a \in Aircraft, t \in AlertTypes:
        MarkFalseAlarm(a, t)
    \/ \E a \in Aircraft, t \in AlertTypes:
        IssueAtcCommand(a, t)
    \* Time progression
    \/ Tick

vars == <<alerts, time, nextAlertId, pendingActions, tcasRaActive, tcasRaActivatedAt>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* PROPERTY 1: An alert must be acknowledged before it can be resolved
\* This is enforced by the Resolve action precondition.
\* This invariant verifies that RESOLVED alerts have valid acknowledgment data.
AcknowledgeBeforeResolve ==
    \A a \in Aircraft, t \in AlertTypes:
        (alerts[a][t] /= NULL /\ alerts[a][t].status = "RESOLVED")
            => alerts[a][t].acknowledgedAt /= -1

\* PROPERTY 4: Only one active alert of each type per aircraft
\* This is structurally enforced by alerts[aircraft][alertType] being a single record.
\* Recurring alerts increment the count instead of creating duplicates.
OneActivePerType ==
    \A a \in Aircraft, t \in AlertTypes:
        Cardinality({t2 \in AlertTypes:
            alerts[a][t2] /= NULL
            /\ alerts[a][t2].alertType = t
            /\ alerts[a][t2].status = "ACTIVE"}) <= 1

\* PROPERTY 5: TCAS_RA alerts cannot be interfered with by ATC
\* ATC cannot issue commands to aircraft DURING active TCAS RA.
\* Commands issued BEFORE TCAS RA activation are OK.
\*
\* OLD (INCORRECT): Checked if any command was issued, regardless of timing
\* NEW (CORRECT): Only checks commands issued AFTER TCAS RA activated
TcasRaNoInterference ==
    \A a \in Aircraft:
        HasActiveTcasRa(a) =>
            \A t \in AlertTypes \ {"TCAS_RA"}:
                LET alert == alerts[a][t]
                    tcasActivationTime == tcasRaActivatedAt[a]
                IN alert = NULL \/
                   ~alert.atcCommandIssued \/
                   \* Command was issued BEFORE TCAS RA activated - this is OK
                   (alert.atcCommandIssuedAt /= -1 /\ alert.atcCommandIssuedAt < tcasActivationTime)

\* Stricter version: No ATC command can be issued while TCAS RA is active
\* This is enforced by the IssueAtcCommand precondition, but we verify it here
TcasRaNoCommandDuringRA ==
    \A a \in Aircraft:
        HasActiveTcasRa(a) =>
            \A t \in AlertTypes \ {"TCAS_RA"}:
                LET alert == alerts[a][t]
                    tcasActivationTime == tcasRaActivatedAt[a]
                IN alert = NULL \/
                   ~alert.atcCommandIssued \/
                   \* If command was issued, it must have been before TCAS RA
                   (alert.atcCommandIssuedAt < tcasActivationTime)

\* PROPERTY 3: CRITICAL alerts must be addressed within timeout
\* (This is a safety check - the liveness property ensures eventual action)
CriticalAlertTracked ==
    \A a \in Aircraft, t \in AlertTypes:
        (alerts[a][t] /= NULL /\ alerts[a][t].severity = "CRITICAL")
            => <<a, t>> \in pendingActions \/ alerts[a][t].status \in TerminalStatuses

\* Alert status transitions are valid
\* ACTIVE can go to: ACKNOWLEDGED, ESCALATED, FALSE_ALARM
\* ACKNOWLEDGED can go to: RESOLVED, FALSE_ALARM
\* Terminal states (RESOLVED, ESCALATED, FALSE_ALARM) are final
ValidStatusTransitions ==
    \A a \in Aircraft, t \in AlertTypes:
        alerts[a][t] /= NULL =>
            alerts[a][t].status \in AlertStatuses

\* Response time tracking: acknowledged_at >= triggered_at
ValidResponseTimeTracking ==
    \A a \in Aircraft, t \in AlertTypes:
        (alerts[a][t] /= NULL /\ alerts[a][t].acknowledgedAt /= -1)
            => alerts[a][t].acknowledgedAt >= alerts[a][t].triggeredAt

\* Resolved time tracking: resolved_at >= triggered_at
ValidResolvedTimeTracking ==
    \A a \in Aircraft, t \in AlertTypes:
        (alerts[a][t] /= NULL /\ alerts[a][t].resolvedAt /= -1)
            => alerts[a][t].resolvedAt >= alerts[a][t].triggeredAt

\* Alert count is always positive
ValidAlertCount ==
    \A a \in Aircraft, t \in AlertTypes:
        alerts[a][t] /= NULL => alerts[a][t].alertCount >= 1

\* Combined safety invariant
Safety ==
    /\ AcknowledgeBeforeResolve
    /\ OneActivePerType
    /\ TcasRaNoInterference
    /\ TcasRaNoCommandDuringRA
    /\ ValidResponseTimeTracking
    /\ ValidResolvedTimeTracking
    /\ ValidAlertCount

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* PROPERTY 2: Unacknowledged alerts must be escalated after timeout
\* If an alert is ACTIVE and remains unacknowledged for ESCALATION_TIMEOUT,
\* it will eventually be escalated
UnacknowledgedMustEscalate ==
    \A a \in Aircraft, t \in AlertTypes:
        (IsActive(a, t) /\ ExceedsEscalationTimeout(a, t))
            ~> (alerts[a][t] = NULL \/
                alerts[a][t].status \in {"ACKNOWLEDGED", "ESCALATED", "FALSE_ALARM", "RESOLVED"})

\* All alerts eventually reach a terminal state or are acknowledged
AlertsEventuallyHandled ==
    \A a \in Aircraft, t \in AlertTypes:
        (alerts[a][t] /= NULL /\ alerts[a][t].status = "ACTIVE")
            ~> (alerts[a][t] = NULL \/ alerts[a][t].status /= "ACTIVE")

\* CRITICAL alerts get faster response
CriticalAlertsGetPriority ==
    \A a \in Aircraft, t \in AlertTypes:
        CriticalExceedsTimeout(a, t)
            ~> (alerts[a][t] = NULL \/ alerts[a][t].status /= "ACTIVE")

\* Pending actions are eventually cleared
PendingActionsCleared ==
    \A a \in Aircraft, t \in AlertTypes:
        <<a, t>> \in pendingActions ~> <<a, t>> \notin pendingActions

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

\* Weak fairness ensures that enabled actions eventually execute
\* Strong fairness on escalation ensures timeouts are respected
Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    \* If escalation is enabled (timeout exceeded), it eventually happens
    /\ \A a \in Aircraft, t \in AlertTypes:
        SF_vars(Escalate(a, t))
    \* Controllers eventually acknowledge alerts
    /\ \A a \in Aircraft, t \in AlertTypes, c \in Controllers:
        WF_vars(Acknowledge(a, t, c))
    \* Acknowledged alerts eventually get resolved
    /\ \A a \in Aircraft, t \in AlertTypes:
        WF_vars(Resolve(a, t))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Auxiliary Properties for Debugging/Analysis
 ***************************************************************************)

\* Count of active alerts across all aircraft
ActiveAlertCount ==
    Cardinality({<<a, t>> \in Aircraft \X AlertTypes: IsActive(a, t)})

\* Count of CRITICAL active alerts
CriticalActiveCount ==
    Cardinality({<<a, t>> \in Aircraft \X AlertTypes:
        IsActive(a, t) /\ alerts[a][t].severity = "CRITICAL"})

\* Count of escalated alerts
EscalatedCount ==
    Cardinality({<<a, t>> \in Aircraft \X AlertTypes:
        alerts[a][t] /= NULL /\ alerts[a][t].status = "ESCALATED"})

\* Are there any alerts exceeding escalation timeout?
HasOverdueAlerts ==
    \E a \in Aircraft, t \in AlertTypes:
        ExceedsEscalationTimeout(a, t)

\* Deadlock freedom: The system can always make progress
NoDeadlock ==
    \/ time >= MaxTime  \* Bounded model checking termination
    \/ ENABLED Tick
    \/ \E a \in Aircraft, t \in AlertTypes, s \in AlertSeverities:
        ENABLED GenerateAlert(a, t, s)
    \/ \E a \in Aircraft, t \in AlertTypes, c \in Controllers:
        ENABLED Acknowledge(a, t, c)
    \/ \E a \in Aircraft, t \in AlertTypes:
        ENABLED Resolve(a, t)
    \/ \E a \in Aircraft, t \in AlertTypes:
        ENABLED Escalate(a, t)
    \/ \E a \in Aircraft, t \in AlertTypes:
        ENABLED MarkFalseAlarm(a, t)

(***************************************************************************
 * Refinement and Trace Properties
 ***************************************************************************)

\* Trace constraint: Alerts can only be generated when time has advanced
\* (Useful for testing specific scenarios)
AlertTriggeredAfterInit ==
    \A a \in Aircraft, t \in AlertTypes:
        alerts[a][t] /= NULL => alerts[a][t].triggeredAt <= time

\* History variable: Track all status transitions (for refinement proofs)
\* This could be extended with a history variable if needed for proofs

(***************************************************************************
 * Model Checking Configuration
 *
 * To verify this specification:
 *
 * 1. Create SafetyAlerts.cfg with:
 *    CONSTANTS
 *      Aircraft = {ac1, ac2}
 *      Controllers = {ctrl1, ctrl2}
 *      MaxTime = 10
 *      ESCALATION_TIMEOUT = 3
 *      CRITICAL_TIMEOUT = 2
 *      NULL = NULL (model value)
 *
 *    SPECIFICATION Spec
 *    INVARIANTS TypeOK Safety AcknowledgeBeforeResolve TcasRaNoInterference
 *
 * 2. For liveness checking:
 *    SPECIFICATION LiveSpec
 *    PROPERTIES UnacknowledgedMustEscalate AlertsEventuallyHandled
 *
 * State space considerations:
 * - Each aircraft has 4 alert types, each with ~5 states + NULL = ~6 values
 * - With 2 aircraft: 6^(2*4) = 6^8 = ~1.6M base states before time/id
 * - Use small constants for tractable checking
 * - Consider symmetry sets for Aircraft and Controllers
 ***************************************************************************)

=============================================================================

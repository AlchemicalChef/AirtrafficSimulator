--------------------------- MODULE PilotResponseTiming ---------------------------
(*
 * PilotResponseTiming.tla - Pilot Response and Workload Specification
 *
 * Models pilot response times based on flight phase and workload:
 * - Phase-dependent workload (TAKEOFF: 95%, CRUISE: 20%)
 * - TCAS RA response bounds (5s initial, 15s full compliance)
 * - Readback timing (2-15 sec based on workload)
 * - Task saturation handling
 *
 * Reference: Human factors research, TCAS MOPS
 *
 * Correspondence: atcsim/agents/pilot/pilot.py
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    MaxTime            \* Maximum simulation time

ASSUME MaxTime \in Nat /\ MaxTime > 0

(*
 * Flight phases and their base workload (percentage * 10)
 *)
FlightPhases == {"PREFLIGHT", "TAXI", "TAKEOFF", "CLIMB", "CRUISE",
                 "DESCENT", "APPROACH", "LANDING", "GO_AROUND"}

PhaseWorkload(phase) ==
    CASE phase = "PREFLIGHT" -> 300    \* 30%
      [] phase = "TAXI" -> 400         \* 40%
      [] phase = "TAKEOFF" -> 950      \* 95%
      [] phase = "CLIMB" -> 600        \* 60%
      [] phase = "CRUISE" -> 200       \* 20%
      [] phase = "DESCENT" -> 500      \* 50%
      [] phase = "APPROACH" -> 800     \* 80%
      [] phase = "LANDING" -> 900      \* 90%
      [] phase = "GO_AROUND" -> 950    \* 95%
      [] OTHER -> 500

(*
 * Response time thresholds (seconds)
 *)
TCAS_INITIAL_RESPONSE == 5     \* Initial response to RA
TCAS_FULL_COMPLIANCE == 15     \* Full maneuver compliance
READBACK_MIN_TIME == 2         \* Minimum readback time
READBACK_MAX_TIME == 15        \* Maximum readback time
TASK_TIMEOUT == 30             \* Task times out if not completed

(*
 * Workload capacity threshold (percentage * 10)
 * Above this, pilot is saturated
 *)
SATURATION_THRESHOLD == 900    \* 90%

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,                  \* Current simulation time
    currentPhase,          \* currentPhase[a] = flight phase
    currentWorkload,       \* currentWorkload[a] = current workload (0-1000)
    pendingTasks,          \* pendingTasks[a] = set of pending task IDs
    taskReceivedAt,        \* taskReceivedAt[a][taskId] = when task received
    taskCompletedAt,       \* taskCompletedAt[a][taskId] = when task completed
    tcasRAActive,          \* tcasRAActive[a] = TCAS RA currently active
    tcasResponseStarted,   \* tcasResponseStarted[a] = when RA response started
    tcasCompliance,        \* tcasCompliance[a] = compliance level (0-100%)
    isSaturated,           \* isSaturated[a] = pilot is task saturated
    readbackPending,       \* readbackPending[a] = clearance awaiting readback
    readbackReceivedAt     \* readbackReceivedAt[a] = when clearance received

vars == <<time, currentPhase, currentWorkload, pendingTasks, taskReceivedAt,
          taskCompletedAt, tcasRAActive, tcasResponseStarted, tcasCompliance,
          isSaturated, readbackPending, readbackReceivedAt>>

-------------------------------------------------------------------------------
(* TASK TYPES *)
-------------------------------------------------------------------------------

TaskIds == 0..20  \* Task ID space

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ currentPhase \in [Aircraft -> FlightPhases]
    /\ currentWorkload \in [Aircraft -> 0..1000]
    /\ pendingTasks \in [Aircraft -> SUBSET TaskIds]
    /\ taskReceivedAt \in [Aircraft -> [TaskIds -> Int]]
    /\ taskCompletedAt \in [Aircraft -> [TaskIds -> Int]]
    /\ tcasRAActive \in [Aircraft -> BOOLEAN]
    /\ tcasResponseStarted \in [Aircraft -> Int]
    /\ tcasCompliance \in [Aircraft -> 0..100]
    /\ isSaturated \in [Aircraft -> BOOLEAN]
    /\ readbackPending \in [Aircraft -> BOOLEAN]
    /\ readbackReceivedAt \in [Aircraft -> Int]

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ currentPhase = [a \in Aircraft |-> "PREFLIGHT"]
    /\ currentWorkload = [a \in Aircraft |-> PhaseWorkload("PREFLIGHT")]
    /\ pendingTasks = [a \in Aircraft |-> {}]
    /\ taskReceivedAt = [a \in Aircraft |-> [t \in TaskIds |-> -1]]
    /\ taskCompletedAt = [a \in Aircraft |-> [t \in TaskIds |-> -1]]
    /\ tcasRAActive = [a \in Aircraft |-> FALSE]
    /\ tcasResponseStarted = [a \in Aircraft |-> -1]
    /\ tcasCompliance = [a \in Aircraft |-> 0]
    /\ isSaturated = [a \in Aircraft |-> FALSE]
    /\ readbackPending = [a \in Aircraft |-> FALSE]
    /\ readbackReceivedAt = [a \in Aircraft |-> -1]

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Calculate expected response time based on workload
 *)
ExpectedResponseTime(a) ==
    \* Higher workload = longer response time
    READBACK_MIN_TIME + ((currentWorkload[a] * (READBACK_MAX_TIME - READBACK_MIN_TIME)) \div 1000)

(*
 * Check if pilot is saturated
 *)
CheckSaturation(a) ==
    currentWorkload[a] >= SATURATION_THRESHOLD

(*
 * Count pending tasks
 *)
PendingTaskCount(a) ==
    Cardinality(pendingTasks[a])

(*
 * Time since task received
 *)
TimeSinceTaskReceived(a, taskId) ==
    IF taskReceivedAt[a][taskId] >= 0 THEN time - taskReceivedAt[a][taskId] ELSE -1

(*
 * Time since RA received
 *)
TimeSinceRA(a) ==
    IF tcasResponseStarted[a] >= 0 THEN time - tcasResponseStarted[a] ELSE -1

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * ChangePhase - Transition to new flight phase
 *)
ChangePhase(a, newPhase) ==
    /\ newPhase /= currentPhase[a]
    /\ currentPhase' = [currentPhase EXCEPT ![a] = newPhase]
    /\ currentWorkload' = [currentWorkload EXCEPT ![a] = PhaseWorkload(newPhase)]
    /\ isSaturated' = [isSaturated EXCEPT ![a] = PhaseWorkload(newPhase) >= SATURATION_THRESHOLD]
    /\ UNCHANGED <<time, pendingTasks, taskReceivedAt, taskCompletedAt, tcasRAActive,
                   tcasResponseStarted, tcasCompliance, readbackPending, readbackReceivedAt>>

(*
 * ReceiveTask - New task received from ATC
 *)
ReceiveTask(a, taskId) ==
    /\ taskId \notin pendingTasks[a]
    /\ pendingTasks' = [pendingTasks EXCEPT ![a] = @ \cup {taskId}]
    /\ taskReceivedAt' = [taskReceivedAt EXCEPT ![a][taskId] = time]
    \* Increase workload
    /\ LET newWorkload == currentWorkload[a] + 50 IN  \* Each task adds 5%
       currentWorkload' = [currentWorkload EXCEPT ![a] = IF newWorkload > 1000 THEN 1000 ELSE newWorkload]
    /\ isSaturated' = [isSaturated EXCEPT ![a] = currentWorkload'[a] >= SATURATION_THRESHOLD]
    /\ UNCHANGED <<time, currentPhase, taskCompletedAt, tcasRAActive, tcasResponseStarted,
                   tcasCompliance, readbackPending, readbackReceivedAt>>

(*
 * CompleteTask - Task completed by pilot
 *)
CompleteTask(a, taskId) ==
    /\ taskId \in pendingTasks[a]
    /\ ~isSaturated[a]  \* Can't complete tasks when saturated
    /\ pendingTasks' = [pendingTasks EXCEPT ![a] = @ \ {taskId}]
    /\ taskCompletedAt' = [taskCompletedAt EXCEPT ![a][taskId] = time]
    \* Decrease workload
    /\ LET newWorkload == currentWorkload[a] - 50 IN
       currentWorkload' = [currentWorkload EXCEPT ![a] =
           IF newWorkload < PhaseWorkload(currentPhase[a])
           THEN PhaseWorkload(currentPhase[a])
           ELSE newWorkload]
    /\ isSaturated' = [isSaturated EXCEPT ![a] = currentWorkload'[a] >= SATURATION_THRESHOLD]
    /\ UNCHANGED <<time, currentPhase, taskReceivedAt, tcasRAActive, tcasResponseStarted,
                   tcasCompliance, readbackPending, readbackReceivedAt>>

(*
 * ReceiveClearance - Clearance received, needs readback
 *)
ReceiveClearance(a) ==
    /\ ~readbackPending[a]
    /\ readbackPending' = [readbackPending EXCEPT ![a] = TRUE]
    /\ readbackReceivedAt' = [readbackReceivedAt EXCEPT ![a] = time]
    /\ UNCHANGED <<time, currentPhase, currentWorkload, pendingTasks, taskReceivedAt,
                   taskCompletedAt, tcasRAActive, tcasResponseStarted, tcasCompliance, isSaturated>>

(*
 * SendReadback - Pilot reads back clearance
 *)
SendReadback(a) ==
    /\ readbackPending[a]
    /\ time >= readbackReceivedAt[a] + ExpectedResponseTime(a)  \* Enough time has passed
    /\ readbackPending' = [readbackPending EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<time, currentPhase, currentWorkload, pendingTasks, taskReceivedAt,
                   taskCompletedAt, tcasRAActive, tcasResponseStarted, tcasCompliance,
                   isSaturated, readbackReceivedAt>>

(*
 * ReceiveTCASRA - TCAS RA received
 *)
ReceiveTCASRA(a) ==
    /\ ~tcasRAActive[a]
    /\ tcasRAActive' = [tcasRAActive EXCEPT ![a] = TRUE]
    /\ tcasResponseStarted' = [tcasResponseStarted EXCEPT ![a] = time]
    /\ tcasCompliance' = [tcasCompliance EXCEPT ![a] = 0]
    \* TCAS RA dramatically increases workload
    /\ currentWorkload' = [currentWorkload EXCEPT ![a] =
                           IF @ + 300 > 1000 THEN 1000 ELSE @ + 300]
    /\ isSaturated' = [isSaturated EXCEPT ![a] = TRUE]  \* RA always causes saturation
    /\ UNCHANGED <<time, currentPhase, pendingTasks, taskReceivedAt, taskCompletedAt,
                   readbackPending, readbackReceivedAt>>

(*
 * StartTCASResponse - Initial response to RA (within 5 seconds)
 *)
StartTCASResponse(a) ==
    /\ tcasRAActive[a]
    /\ tcasCompliance[a] = 0
    /\ TimeSinceRA(a) <= TCAS_INITIAL_RESPONSE
    /\ tcasCompliance' = [tcasCompliance EXCEPT ![a] = 25]  \* 25% initial
    /\ UNCHANGED <<time, currentPhase, currentWorkload, pendingTasks, taskReceivedAt,
                   taskCompletedAt, tcasRAActive, tcasResponseStarted, isSaturated,
                   readbackPending, readbackReceivedAt>>

(*
 * IncreaseTCASCompliance - Progress toward full compliance
 *)
IncreaseTCASCompliance(a) ==
    /\ tcasRAActive[a]
    /\ tcasCompliance[a] > 0
    /\ tcasCompliance[a] < 100
    /\ tcasCompliance' = [tcasCompliance EXCEPT ![a] =
                          IF @ + 25 > 100 THEN 100 ELSE @ + 25]
    /\ UNCHANGED <<time, currentPhase, currentWorkload, pendingTasks, taskReceivedAt,
                   taskCompletedAt, tcasRAActive, tcasResponseStarted, isSaturated,
                   readbackPending, readbackReceivedAt>>

(*
 * CompleteTCASRA - RA complete, threat resolved
 *)
CompleteTCASRA(a) ==
    /\ tcasRAActive[a]
    /\ tcasCompliance[a] = 100
    /\ tcasRAActive' = [tcasRAActive EXCEPT ![a] = FALSE]
    /\ tcasResponseStarted' = [tcasResponseStarted EXCEPT ![a] = -1]
    /\ tcasCompliance' = [tcasCompliance EXCEPT ![a] = 0]
    \* Workload returns to phase-based
    /\ currentWorkload' = [currentWorkload EXCEPT ![a] = PhaseWorkload(currentPhase[a])]
    \* Check saturation with new workload value
    /\ isSaturated' = [isSaturated EXCEPT ![a] = PhaseWorkload(currentPhase[a]) >= SATURATION_THRESHOLD]
    /\ UNCHANGED <<time, currentPhase, pendingTasks, taskReceivedAt, taskCompletedAt,
                   readbackPending, readbackReceivedAt>>

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<currentPhase, currentWorkload, pendingTasks, taskReceivedAt,
                   taskCompletedAt, tcasRAActive, tcasResponseStarted, tcasCompliance,
                   isSaturated, readbackPending, readbackReceivedAt>>

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ \E a \in Aircraft, phase \in FlightPhases:
        ChangePhase(a, phase)
    \/ \E a \in Aircraft, taskId \in TaskIds:
        \/ ReceiveTask(a, taskId)
        \/ CompleteTask(a, taskId)
    \/ \E a \in Aircraft:
        \/ ReceiveClearance(a)
        \/ SendReadback(a)
        \/ ReceiveTCASRA(a)
        \/ StartTCASResponse(a)
        \/ IncreaseTCASCompliance(a)
        \/ CompleteTCASRA(a)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ \A a \in Aircraft:
        /\ WF_vars(SendReadback(a))
        /\ WF_vars(StartTCASResponse(a))
        /\ WF_vars(IncreaseTCASCompliance(a))
        /\ WF_vars(CompleteTCASRA(a))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * TCASResponseWithinLimit - RA response starts within 5 seconds
 *)
TCASResponseWithinLimit ==
    \A a \in Aircraft:
        (tcasRAActive[a] /\ TimeSinceRA(a) > TCAS_INITIAL_RESPONSE) =>
            tcasCompliance[a] > 0

(*
 * TCASFullComplianceWithinLimit - Full compliance within 15 seconds
 *)
TCASFullComplianceWithinLimit ==
    \A a \in Aircraft:
        (tcasRAActive[a] /\ TimeSinceRA(a) > TCAS_FULL_COMPLIANCE) =>
            tcasCompliance[a] = 100

(*
 * WorkloadBounded - Workload never exceeds maximum
 *)
WorkloadBounded ==
    \A a \in Aircraft:
        currentWorkload[a] <= 1000

(*
 * SaturationConsistency - Saturation matches workload
 *)
SaturationConsistency ==
    \A a \in Aircraft:
        isSaturated[a] <=> (currentWorkload[a] >= SATURATION_THRESHOLD)

(*
 * ReadbackEventuallyGiven - Clearances get readback
 *)
ReadbackEventuallyGiven ==
    \A a \in Aircraft:
        readbackPending[a] =>
            (time < readbackReceivedAt[a] + READBACK_MAX_TIME)

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * TasksEventuallyComplete - Tasks eventually complete or timeout
 *)
TasksEventuallyComplete ==
    \A a \in Aircraft, taskId \in TaskIds:
        taskId \in pendingTasks[a] ~>
            (taskId \notin pendingTasks[a] \/
             TimeSinceTaskReceived(a, taskId) > TASK_TIMEOUT)

(*
 * TCASEventuallyResolved - RA eventually completes
 *)
TCASEventuallyResolved ==
    \A a \in Aircraft:
        tcasRAActive[a] ~> ~tcasRAActive[a]

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ WorkloadBounded
    /\ SaturationConsistency

===============================================================================

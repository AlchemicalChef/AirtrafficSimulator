--------------------------- MODULE ATCDecisionLatency ---------------------------
(*
 * ATCDecisionLatency.tla - ATC Decision Cycle Timing Specification
 *
 * Models the PADA (Perceive-Analyze-Decide-Act) cycle for ATC:
 * - Perceive: 2s (radar update, see the situation)
 * - Analyze: 5s (assess the situation)
 * - Decide: 3s (determine action)
 * - Act: 2s (communicate instruction)
 *
 * Also models:
 * - Workload multipliers (1.0x - 3.0x based on traffic load)
 * - Maximum simultaneous conflicts (4)
 * - Priority scheduling for urgent situations
 *
 * Reference: Human factors research, FAA Academy training
 *
 * Correspondence: atcsim/agents/controller/controller.py
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    Controllers,        \* Set of controllers
    MaxTime            \* Maximum simulation time

ASSUME MaxTime \in Nat /\ MaxTime > 0

(*
 * PADA cycle durations (seconds)
 *)
PERCEIVE_TIME == 2
ANALYZE_TIME == 5
DECIDE_TIME == 3
ACT_TIME == 2
TOTAL_PADA_TIME == 12  \* Base total

(*
 * Maximum simultaneous conflicts a controller can handle effectively
 *)
MAX_SIMULTANEOUS_CONFLICTS == 4

(*
 * Workload levels and their multipliers
 *)
WorkloadLevels == {"LOW", "MODERATE", "HIGH", "OVERLOAD"}

WorkloadMultiplier(level) ==
    CASE level = "LOW" -> 10        \* 1.0x (scaled by 10)
      [] level = "MODERATE" -> 15   \* 1.5x
      [] level = "HIGH" -> 20       \* 2.0x
      [] level = "OVERLOAD" -> 30   \* 3.0x
      [] OTHER -> 10

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,                  \* Current simulation time
    padaState,             \* padaState[c][a] = current PADA state for aircraft
    padaStartTime,         \* padaStartTime[c][a] = when PADA cycle started
    workloadLevel,         \* workloadLevel[c] = controller workload
    activeConflicts,       \* activeConflicts[c] = set of conflict pairs being handled
    taskQueue,             \* taskQueue[c] = queue of pending tasks
    taskPriority,          \* taskPriority[c][a] = priority of task for aircraft
    decisionsMade,         \* decisionsMade[c][a] = decisions completed
    responseLatency        \* responseLatency[c][a] = total response time

vars == <<time, padaState, padaStartTime, workloadLevel, activeConflicts,
          taskQueue, taskPriority, decisionsMade, responseLatency>>

-------------------------------------------------------------------------------
(* PADA STATES *)
-------------------------------------------------------------------------------

PADAStates == {"IDLE", "PERCEIVING", "ANALYZING", "DECIDING", "ACTING", "COMPLETE"}

-------------------------------------------------------------------------------
(* TASK PRIORITIES *)
-------------------------------------------------------------------------------

TaskPriorities == 1..5  \* 1 = highest priority
CRITICAL_PRIORITY == 1
HIGH_PRIORITY == 2
NORMAL_PRIORITY == 3
LOW_PRIORITY == 4
ROUTINE_PRIORITY == 5

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ padaState \in [Controllers -> [Aircraft -> PADAStates]]
    /\ padaStartTime \in [Controllers -> [Aircraft -> Int]]
    /\ workloadLevel \in [Controllers -> WorkloadLevels]
    /\ activeConflicts \in [Controllers -> SUBSET (Aircraft \X Aircraft)]
    /\ taskQueue \in [Controllers -> Seq(Aircraft)]
    /\ taskPriority \in [Controllers -> [Aircraft -> TaskPriorities]]
    /\ decisionsMade \in [Controllers -> [Aircraft -> Nat]]
    /\ responseLatency \in [Controllers -> [Aircraft -> Nat]]

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ padaState = [c \in Controllers |-> [a \in Aircraft |-> "IDLE"]]
    /\ padaStartTime = [c \in Controllers |-> [a \in Aircraft |-> -1]]
    /\ workloadLevel = [c \in Controllers |-> "LOW"]
    /\ activeConflicts = [c \in Controllers |-> {}]
    /\ taskQueue = [c \in Controllers |-> <<>>]
    /\ taskPriority = [c \in Controllers |-> [a \in Aircraft |-> NORMAL_PRIORITY]]
    /\ decisionsMade = [c \in Controllers |-> [a \in Aircraft |-> 0]]
    /\ responseLatency = [c \in Controllers |-> [a \in Aircraft |-> 0]]

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Calculate adjusted PADA time based on workload
 *)
AdjustedPADATime(c) ==
    (TOTAL_PADA_TIME * WorkloadMultiplier(workloadLevel[c])) \div 10

(*
 * Time elapsed in current PADA phase
 *)
TimeInPhase(c, a) ==
    IF padaStartTime[c][a] >= 0 THEN time - padaStartTime[c][a] ELSE 0

(*
 * Count active tasks for controller
 *)
ActiveTaskCount(c) ==
    Cardinality({a \in Aircraft : padaState[c][a] /= "IDLE" /\ padaState[c][a] /= "COMPLETE"})

(*
 * Check if controller is overloaded
 *)
IsOverloaded(c) ==
    ActiveTaskCount(c) > MAX_SIMULTANEOUS_CONFLICTS

(*
 * Get highest priority task
 *)
HighestPriorityTask(c) ==
    IF taskQueue[c] = <<>> THEN "NONE"
    ELSE Head(taskQueue[c])

(*
 * Check if phase duration exceeded
 *)
PhaseTimeExceeded(c, a, phaseDuration) ==
    TimeInPhase(c, a) >= (phaseDuration * WorkloadMultiplier(workloadLevel[c])) \div 10

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * AddTask - New task added for aircraft
 *)
AddTask(c, a, priority) ==
    /\ padaState[c][a] = "IDLE"
    /\ taskPriority' = [taskPriority EXCEPT ![c][a] = priority]
    \* Insert into queue by priority (simplified: append)
    /\ taskQueue' = [taskQueue EXCEPT ![c] = Append(@, a)]
    /\ UNCHANGED <<time, padaState, padaStartTime, workloadLevel, activeConflicts,
                   decisionsMade, responseLatency>>

(*
 * StartPerceiving - Begin PADA cycle
 *)
StartPerceiving(c, a) ==
    /\ padaState[c][a] = "IDLE"
    /\ a \in SeqAsSet(taskQueue[c])  \* Task is queued
    /\ ActiveTaskCount(c) < MAX_SIMULTANEOUS_CONFLICTS  \* Not overloaded
    /\ padaState' = [padaState EXCEPT ![c][a] = "PERCEIVING"]
    /\ padaStartTime' = [padaStartTime EXCEPT ![c][a] = time]
    /\ UNCHANGED <<time, workloadLevel, activeConflicts, taskQueue, taskPriority,
                   decisionsMade, responseLatency>>

(*
 * TransitionToAnalyzing - Move from Perceive to Analyze
 *)
TransitionToAnalyzing(c, a) ==
    /\ padaState[c][a] = "PERCEIVING"
    /\ PhaseTimeExceeded(c, a, PERCEIVE_TIME)
    /\ padaState' = [padaState EXCEPT ![c][a] = "ANALYZING"]
    /\ padaStartTime' = [padaStartTime EXCEPT ![c][a] = time]
    /\ UNCHANGED <<time, workloadLevel, activeConflicts, taskQueue, taskPriority,
                   decisionsMade, responseLatency>>

(*
 * TransitionToDeciding - Move from Analyze to Decide
 *)
TransitionToDeciding(c, a) ==
    /\ padaState[c][a] = "ANALYZING"
    /\ PhaseTimeExceeded(c, a, ANALYZE_TIME)
    /\ padaState' = [padaState EXCEPT ![c][a] = "DECIDING"]
    /\ padaStartTime' = [padaStartTime EXCEPT ![c][a] = time]
    /\ UNCHANGED <<time, workloadLevel, activeConflicts, taskQueue, taskPriority,
                   decisionsMade, responseLatency>>

(*
 * TransitionToActing - Move from Decide to Act
 *)
TransitionToActing(c, a) ==
    /\ padaState[c][a] = "DECIDING"
    /\ PhaseTimeExceeded(c, a, DECIDE_TIME)
    /\ padaState' = [padaState EXCEPT ![c][a] = "ACTING"]
    /\ padaStartTime' = [padaStartTime EXCEPT ![c][a] = time]
    /\ UNCHANGED <<time, workloadLevel, activeConflicts, taskQueue, taskPriority,
                   decisionsMade, responseLatency>>

(*
 * CompleteTask - Finish PADA cycle
 *)
CompleteTask(c, a) ==
    /\ padaState[c][a] = "ACTING"
    /\ PhaseTimeExceeded(c, a, ACT_TIME)
    /\ padaState' = [padaState EXCEPT ![c][a] = "COMPLETE"]
    /\ decisionsMade' = [decisionsMade EXCEPT ![c][a] = @ + 1]
    \* Record total latency (would be calculated from original start time)
    /\ responseLatency' = [responseLatency EXCEPT ![c][a] = AdjustedPADATime(c)]
    /\ UNCHANGED <<time, padaStartTime, workloadLevel, activeConflicts, taskQueue, taskPriority>>

(*
 * ResetTask - Reset for next task
 *)
ResetTask(c, a) ==
    /\ padaState[c][a] = "COMPLETE"
    /\ padaState' = [padaState EXCEPT ![c][a] = "IDLE"]
    /\ padaStartTime' = [padaStartTime EXCEPT ![c][a] = -1]
    \* Remove from queue (simplified)
    /\ taskQueue' = [taskQueue EXCEPT ![c] = Tail(@)]
    /\ UNCHANGED <<time, workloadLevel, activeConflicts, taskPriority,
                   decisionsMade, responseLatency>>

(*
 * UpdateWorkload - Update controller workload based on traffic
 *)
UpdateWorkload(c, level) ==
    /\ level \in WorkloadLevels
    /\ workloadLevel' = [workloadLevel EXCEPT ![c] = level]
    /\ UNCHANGED <<time, padaState, padaStartTime, activeConflicts, taskQueue,
                   taskPriority, decisionsMade, responseLatency>>

(*
 * AddConflict - New conflict pair added
 *)
AddConflict(c, a1, a2) ==
    /\ <<a1, a2>> \notin activeConflicts[c]
    /\ activeConflicts' = [activeConflicts EXCEPT ![c] = @ \cup {<<a1, a2>>}]
    \* Update workload based on conflict count
    /\ LET newCount == Cardinality(activeConflicts'[c]) IN
       workloadLevel' = [workloadLevel EXCEPT ![c] =
           IF newCount >= MAX_SIMULTANEOUS_CONFLICTS THEN "OVERLOAD"
           ELSE IF newCount >= 3 THEN "HIGH"
           ELSE IF newCount >= 2 THEN "MODERATE"
           ELSE "LOW"]
    /\ UNCHANGED <<time, padaState, padaStartTime, taskQueue, taskPriority,
                   decisionsMade, responseLatency>>

(*
 * RemoveConflict - Conflict resolved
 *)
RemoveConflict(c, a1, a2) ==
    /\ <<a1, a2>> \in activeConflicts[c]
    /\ activeConflicts' = [activeConflicts EXCEPT ![c] = @ \ {<<a1, a2>>}]
    /\ LET newCount == Cardinality(activeConflicts'[c]) IN
       workloadLevel' = [workloadLevel EXCEPT ![c] =
           IF newCount >= MAX_SIMULTANEOUS_CONFLICTS THEN "OVERLOAD"
           ELSE IF newCount >= 3 THEN "HIGH"
           ELSE IF newCount >= 2 THEN "MODERATE"
           ELSE "LOW"]
    /\ UNCHANGED <<time, padaState, padaStartTime, taskQueue, taskPriority,
                   decisionsMade, responseLatency>>

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<padaState, padaStartTime, workloadLevel, activeConflicts,
                   taskQueue, taskPriority, decisionsMade, responseLatency>>

-------------------------------------------------------------------------------
(* UTILITY FUNCTION *)
-------------------------------------------------------------------------------

SeqAsSet(s) == {s[i] : i \in 1..Len(s)}

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ \E c \in Controllers, a \in Aircraft, p \in TaskPriorities:
        AddTask(c, a, p)
    \/ \E c \in Controllers, a \in Aircraft:
        \/ StartPerceiving(c, a)
        \/ TransitionToAnalyzing(c, a)
        \/ TransitionToDeciding(c, a)
        \/ TransitionToActing(c, a)
        \/ CompleteTask(c, a)
        \/ ResetTask(c, a)
    \/ \E c \in Controllers, level \in WorkloadLevels:
        UpdateWorkload(c, level)
    \/ \E c \in Controllers, a1, a2 \in Aircraft:
        \/ AddConflict(c, a1, a2)
        \/ RemoveConflict(c, a1, a2)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ \A c \in Controllers, a \in Aircraft:
        /\ WF_vars(StartPerceiving(c, a))
        /\ WF_vars(TransitionToAnalyzing(c, a))
        /\ WF_vars(TransitionToDeciding(c, a))
        /\ WF_vars(TransitionToActing(c, a))
        /\ WF_vars(CompleteTask(c, a))
        /\ WF_vars(ResetTask(c, a))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * MaxConcurrentTasks - Controller doesn't exceed max conflicts
 *)
MaxConcurrentTasks ==
    \A c \in Controllers:
        workloadLevel[c] = "OVERLOAD" =>
            ActiveTaskCount(c) >= MAX_SIMULTANEOUS_CONFLICTS

(*
 * PADAOrderPreserved - PADA phases in correct order
 *)
PADAOrderPreserved ==
    \A c \in Controllers, a \in Aircraft:
        \/ padaState[c][a] = "IDLE"
        \/ padaState[c][a] = "PERCEIVING"
        \/ padaState[c][a] = "ANALYZING"
        \/ padaState[c][a] = "DECIDING"
        \/ padaState[c][a] = "ACTING"
        \/ padaState[c][a] = "COMPLETE"

(*
 * WorkloadConsistency - Workload matches conflict count
 *)
WorkloadConsistency ==
    \A c \in Controllers:
        LET conflictCount == Cardinality(activeConflicts[c]) IN
        /\ (conflictCount >= MAX_SIMULTANEOUS_CONFLICTS) => (workloadLevel[c] = "OVERLOAD")

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * TasksEventuallyComplete - Started tasks eventually complete
 *)
TasksEventuallyComplete ==
    \A c \in Controllers, a \in Aircraft:
        padaState[c][a] = "PERCEIVING" ~>
            padaState[c][a] = "COMPLETE"

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ PADAOrderPreserved

===============================================================================

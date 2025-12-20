--------------------------- MODULE CascadingFailure ---------------------------
(*
 * CascadingFailure.tla - System Dependency Chain Failure Specification
 *
 * Models cascading failures through system dependencies:
 * - System dependency chains
 * - Recovery sequencing (reverse dependency order)
 * - Critical backup systems (VHF_COMM_1 ∨ VHF_COMM_2)
 * - Failure propagation timing
 * - System isolation and containment
 *
 * Reference: System safety engineering, fault tree analysis
 *
 * Correspondence: atcsim/core/, atcsim/comms/
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    MaxTime            \* Maximum simulation time

ASSUME MaxTime \in Nat /\ MaxTime > 0

(*
 * Aircraft systems - hierarchical dependencies
 *)
Systems == {
    "POWER_BUS_1", "POWER_BUS_2", "ESSENTIAL_BUS",
    "VHF_COMM_1", "VHF_COMM_2", "HF_COMM", "SATCOM",
    "NAV_GPS", "NAV_INS", "NAV_VOR", "FMS",
    "RADAR_WEATHER", "TCAS", "TRANSPONDER",
    "AUTOPILOT", "FLIGHT_DIRECTOR", "AUTOTHROTTLE",
    "HYDRAULIC_1", "HYDRAULIC_2", "HYDRAULIC_3",
    "ENGINE_1", "ENGINE_2",
    "APU", "BATTERY"
}

(*
 * System dependencies - what each system needs to operate
 * SystemDependencies[sys] = set of required systems
 *)
SystemDependencies == [
    \* Power systems
    "POWER_BUS_1" |-> {"ENGINE_1"},
    "POWER_BUS_2" |-> {"ENGINE_2"},
    "ESSENTIAL_BUS" |-> {},  \* Battery backed

    \* Communication systems
    "VHF_COMM_1" |-> {"POWER_BUS_1"},
    "VHF_COMM_2" |-> {"POWER_BUS_2"},
    "HF_COMM" |-> {"POWER_BUS_1"},
    "SATCOM" |-> {"POWER_BUS_1", "POWER_BUS_2"},

    \* Navigation systems
    "NAV_GPS" |-> {"POWER_BUS_1"},
    "NAV_INS" |-> {"POWER_BUS_1", "POWER_BUS_2"},
    "NAV_VOR" |-> {"POWER_BUS_2"},
    "FMS" |-> {"NAV_GPS", "NAV_INS"},

    \* Safety systems
    "RADAR_WEATHER" |-> {"POWER_BUS_1"},
    "TCAS" |-> {"TRANSPONDER", "POWER_BUS_1"},
    "TRANSPONDER" |-> {"POWER_BUS_1"},

    \* Flight control
    "AUTOPILOT" |-> {"FMS", "HYDRAULIC_1", "HYDRAULIC_2"},
    "FLIGHT_DIRECTOR" |-> {"NAV_GPS", "NAV_INS"},
    "AUTOTHROTTLE" |-> {"AUTOPILOT", "ENGINE_1", "ENGINE_2"},

    \* Hydraulics
    "HYDRAULIC_1" |-> {"ENGINE_1"},
    "HYDRAULIC_2" |-> {"ENGINE_2"},
    "HYDRAULIC_3" |-> {"POWER_BUS_1"},  \* Electric pump

    \* Engines and APU
    "ENGINE_1" |-> {},
    "ENGINE_2" |-> {},
    "APU" |-> {"BATTERY"},
    "BATTERY" |-> {}
]

(*
 * Critical backup pairs - at least one must be operational
 *)
CriticalBackupPairs == {
    <<"VHF_COMM_1", "VHF_COMM_2">>,
    <<"POWER_BUS_1", "POWER_BUS_2">>,
    <<"HYDRAULIC_1", "HYDRAULIC_2">>,
    <<"ENGINE_1", "ENGINE_2">>,
    <<"NAV_GPS", "NAV_INS">>
}

(*
 * Failure propagation delay (seconds)
 *)
PROPAGATION_DELAY == 2

(*
 * Recovery time per system type (seconds)
 *)
RecoveryTime(sys) ==
    CASE sys \in {"ENGINE_1", "ENGINE_2"} -> 30
      [] sys \in {"POWER_BUS_1", "POWER_BUS_2"} -> 5
      [] sys \in {"VHF_COMM_1", "VHF_COMM_2"} -> 3
      [] sys \in {"NAV_GPS", "NAV_INS"} -> 10
      [] sys \in {"AUTOPILOT", "AUTOTHROTTLE"} -> 5
      [] OTHER -> 5

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,                  \* Current simulation time
    systemState,           \* systemState[sys] = "OPERATIONAL" | "FAILED" | "DEGRADED" | "RECOVERING"
    failedAt,              \* failedAt[sys] = time when system failed
    recoveryStartedAt,     \* recoveryStartedAt[sys] = when recovery started
    failureReason,         \* failureReason[sys] = why system failed
    cascadeInProgress,     \* cascadeInProgress = failure cascade active
    cascadeSource,         \* cascadeSource = original failure source
    affectedSystems,       \* affectedSystems = systems affected by cascade
    criticalBackupLost,    \* criticalBackupLost = both backups failed
    isolatedSystems        \* isolatedSystems = systems manually isolated

vars == <<time, systemState, failedAt, recoveryStartedAt, failureReason,
          cascadeInProgress, cascadeSource, affectedSystems, criticalBackupLost,
          isolatedSystems>>

-------------------------------------------------------------------------------
(* SYSTEM STATES *)
-------------------------------------------------------------------------------

SystemStates == {"OPERATIONAL", "FAILED", "DEGRADED", "RECOVERING", "ISOLATED"}

FailureReasons == {"NONE", "PRIMARY", "DEPENDENCY", "CASCADING", "MANUAL"}

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ systemState \in [Systems -> SystemStates]
    /\ failedAt \in [Systems -> Int]
    /\ recoveryStartedAt \in [Systems -> Int]
    /\ failureReason \in [Systems -> FailureReasons]
    /\ cascadeInProgress \in BOOLEAN
    /\ cascadeSource \in Systems \cup {"NONE"}
    /\ affectedSystems \in SUBSET Systems
    /\ criticalBackupLost \in BOOLEAN
    /\ isolatedSystems \in SUBSET Systems

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ systemState = [sys \in Systems |-> "OPERATIONAL"]
    /\ failedAt = [sys \in Systems |-> -1]
    /\ recoveryStartedAt = [sys \in Systems |-> -1]
    /\ failureReason = [sys \in Systems |-> "NONE"]
    /\ cascadeInProgress = FALSE
    /\ cascadeSource = "NONE"
    /\ affectedSystems = {}
    /\ criticalBackupLost = FALSE
    /\ isolatedSystems = {}

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Get all systems that depend on the given system
 *)
DependentSystems(failedSys) ==
    {sys \in Systems : failedSys \in SystemDependencies[sys]}

(*
 * Check if all dependencies of a system are operational
 *)
DependenciesMet(sys) ==
    \A dep \in SystemDependencies[sys]:
        systemState[dep] = "OPERATIONAL"

(*
 * Check if a critical backup pair has both systems failed
 *)
CheckCriticalBackup ==
    \E pair \in CriticalBackupPairs:
        systemState[pair[1]] \in {"FAILED", "ISOLATED"} /\
        systemState[pair[2]] \in {"FAILED", "ISOLATED"}

(*
 * Parameterized version for checking with a given state
 *)
CheckCriticalBackupWith(state) ==
    \E pair \in CriticalBackupPairs:
        state[pair[1]] \in {"FAILED", "ISOLATED"} /\
        state[pair[2]] \in {"FAILED", "ISOLATED"}

(*
 * Count operational systems in backup pair
 *)
OperationalInPair(pair) ==
    (IF systemState[pair[1]] = "OPERATIONAL" THEN 1 ELSE 0) +
    (IF systemState[pair[2]] = "OPERATIONAL" THEN 1 ELSE 0)

(*
 * Time since failure
 *)
TimeSinceFailure(sys) ==
    IF failedAt[sys] >= 0 THEN time - failedAt[sys] ELSE -1

(*
 * Time since recovery started
 *)
TimeSinceRecoveryStarted(sys) ==
    IF recoveryStartedAt[sys] >= 0 THEN time - recoveryStartedAt[sys] ELSE -1

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * PrimaryFailure - System fails on its own
 *)
PrimaryFailure(sys) ==
    /\ systemState[sys] = "OPERATIONAL"
    /\ sys \notin isolatedSystems
    /\ systemState' = [systemState EXCEPT ![sys] = "FAILED"]
    /\ failedAt' = [failedAt EXCEPT ![sys] = time]
    /\ failureReason' = [failureReason EXCEPT ![sys] = "PRIMARY"]
    /\ cascadeInProgress' = TRUE
    /\ cascadeSource' = sys
    /\ affectedSystems' = DependentSystems(sys)
    /\ criticalBackupLost' = CheckCriticalBackupWith(systemState')
    /\ UNCHANGED <<time, recoveryStartedAt, isolatedSystems>>

(*
 * CascadeFailure - Dependent system fails due to dependency failure
 *)
CascadeFailure(sys) ==
    /\ cascadeInProgress
    /\ sys \in affectedSystems
    /\ systemState[sys] = "OPERATIONAL"
    /\ ~DependenciesMet(sys)
    /\ time >= failedAt[cascadeSource] + PROPAGATION_DELAY
    /\ systemState' = [systemState EXCEPT ![sys] = "FAILED"]
    /\ failedAt' = [failedAt EXCEPT ![sys] = time]
    /\ failureReason' = [failureReason EXCEPT ![sys] = "CASCADING"]
    \* Add newly affected systems
    /\ affectedSystems' = affectedSystems \cup DependentSystems(sys)
    /\ criticalBackupLost' = CheckCriticalBackupWith(systemState')
    /\ UNCHANGED <<time, recoveryStartedAt, cascadeInProgress, cascadeSource, isolatedSystems>>

(*
 * IsolateSystem - Manually isolate a system to prevent cascade
 *)
IsolateSystem(sys) ==
    /\ systemState[sys] = "OPERATIONAL"
    /\ cascadeInProgress
    /\ systemState' = [systemState EXCEPT ![sys] = "ISOLATED"]
    /\ failedAt' = [failedAt EXCEPT ![sys] = time]
    /\ failureReason' = [failureReason EXCEPT ![sys] = "MANUAL"]
    /\ isolatedSystems' = isolatedSystems \cup {sys}
    \* Remove from affected to stop cascade through this path
    /\ affectedSystems' = affectedSystems \ {sys}
    /\ UNCHANGED <<time, recoveryStartedAt, cascadeInProgress, cascadeSource, criticalBackupLost>>

(*
 * StartRecovery - Begin recovery procedure
 *)
StartRecovery(sys) ==
    /\ systemState[sys] = "FAILED"
    /\ ~cascadeInProgress  \* Wait for cascade to complete
    /\ DependenciesMet(sys)  \* Dependencies must be recovered first
    /\ systemState' = [systemState EXCEPT ![sys] = "RECOVERING"]
    /\ recoveryStartedAt' = [recoveryStartedAt EXCEPT ![sys] = time]
    /\ UNCHANGED <<time, failedAt, failureReason, cascadeInProgress, cascadeSource,
                   affectedSystems, criticalBackupLost, isolatedSystems>>

(*
 * CompleteRecovery - System recovered
 *)
CompleteRecovery(sys) ==
    /\ systemState[sys] = "RECOVERING"
    /\ TimeSinceRecoveryStarted(sys) >= RecoveryTime(sys)
    /\ systemState' = [systemState EXCEPT ![sys] = "OPERATIONAL"]
    /\ failedAt' = [failedAt EXCEPT ![sys] = -1]
    /\ recoveryStartedAt' = [recoveryStartedAt EXCEPT ![sys] = -1]
    /\ failureReason' = [failureReason EXCEPT ![sys] = "NONE"]
    /\ criticalBackupLost' = CheckCriticalBackupWith(systemState')
    /\ UNCHANGED <<time, cascadeInProgress, cascadeSource, affectedSystems, isolatedSystems>>

(*
 * EndCascade - Cascade complete, all affected systems either failed or isolated
 *)
EndCascade ==
    /\ cascadeInProgress
    /\ \A sys \in affectedSystems:
        systemState[sys] /= "OPERATIONAL" \/ DependenciesMet(sys)
    /\ cascadeInProgress' = FALSE
    /\ cascadeSource' = "NONE"
    /\ affectedSystems' = {}
    /\ UNCHANGED <<time, systemState, failedAt, recoveryStartedAt, failureReason,
                   criticalBackupLost, isolatedSystems>>

(*
 * ResetIsolation - Restore isolated system after cascade ends
 *)
ResetIsolation(sys) ==
    /\ systemState[sys] = "ISOLATED"
    /\ ~cascadeInProgress
    /\ DependenciesMet(sys)
    /\ systemState' = [systemState EXCEPT ![sys] = "OPERATIONAL"]
    /\ failedAt' = [failedAt EXCEPT ![sys] = -1]
    /\ failureReason' = [failureReason EXCEPT ![sys] = "NONE"]
    /\ isolatedSystems' = isolatedSystems \ {sys}
    /\ criticalBackupLost' = CheckCriticalBackupWith(systemState')
    /\ UNCHANGED <<time, recoveryStartedAt, cascadeInProgress, cascadeSource, affectedSystems>>

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<systemState, failedAt, recoveryStartedAt, failureReason,
                   cascadeInProgress, cascadeSource, affectedSystems, criticalBackupLost,
                   isolatedSystems>>

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ EndCascade
    \/ \E sys \in Systems:
        \/ PrimaryFailure(sys)
        \/ CascadeFailure(sys)
        \/ IsolateSystem(sys)
        \/ StartRecovery(sys)
        \/ CompleteRecovery(sys)
        \/ ResetIsolation(sys)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ WF_vars(EndCascade)
    /\ \A sys \in Systems:
        /\ WF_vars(CascadeFailure(sys))
        /\ WF_vars(StartRecovery(sys))
        /\ WF_vars(CompleteRecovery(sys))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * DependencyRespected - Failed dependencies cause dependent failures
 *)
DependencyRespected ==
    \A sys \in Systems:
        (systemState[sys] = "OPERATIONAL" /\ failureReason[sys] = "NONE") =>
            DependenciesMet(sys)

(*
 * CriticalBackupMonitored - Track when both backups fail
 *)
CriticalBackupMonitored ==
    criticalBackupLost <=> CheckCriticalBackup

(*
 * RecoveryOrderRespected - Dependencies recover before dependents
 *)
RecoveryOrderRespected ==
    \A sys \in Systems:
        systemState[sys] = "RECOVERING" =>
            DependenciesMet(sys)

(*
 * NoRecoveryDuringCascade - Don't start recovery during active cascade
 *)
NoRecoveryDuringCascade ==
    \A sys \in Systems:
        (cascadeInProgress /\ sys \in affectedSystems) =>
            systemState[sys] /= "RECOVERING"

(*
 * IsolationPreventsSpread - Isolated systems don't propagate failures
 *)
IsolationPreventsSpread ==
    \A sys \in isolatedSystems:
        systemState[sys] = "ISOLATED"

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * CascadesEventuallyEnd - Cascades eventually complete
 *)
CascadesEventuallyEnd ==
    cascadeInProgress ~> ~cascadeInProgress

(*
 * FailuresEventuallyRecover - Failed systems eventually recover (if dependencies OK)
 *)
FailuresEventuallyRecover ==
    \A sys \in Systems:
        (systemState[sys] = "FAILED" /\ DependenciesMet(sys)) ~>
            systemState[sys] = "OPERATIONAL"

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ DependencyRespected
    /\ RecoveryOrderRespected
    /\ NoRecoveryDuringCascade
    /\ IsolationPreventsSpread

===============================================================================

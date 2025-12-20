--------------------------- MODULE NavigationFailure ---------------------------
(*
 * NavigationFailure.tla - GPS/INS Navigation Failure Specification
 *
 * Models navigation system failures and fallback procedures:
 * - GPS/INS outage handling
 * - Fallback priority: GPS_INS → GPS → INS → VOR_DME → DEAD_RECKONING
 * - Position uncertainty propagation (0-0.5 nm/min drift)
 * - RNP/RNAV capability degradation
 *
 * FAA Reference: Advisory Circular 90-105A (RNP)
 *
 * Correspondence: atcsim/navigation/
 *)

EXTENDS Naturals, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    MaxTime            \* Maximum simulation time

ASSUME MaxTime \in Nat /\ MaxTime > 0

(*
 * Navigation sources in priority order
 *)
NavSources == {"GPS_INS", "GPS", "INS", "VOR_DME", "DEAD_RECKONING", "NONE"}

(*
 * Fallback priority (lower = higher priority)
 *)
NavPriority(src) ==
    CASE src = "GPS_INS" -> 1
      [] src = "GPS" -> 2
      [] src = "INS" -> 3
      [] src = "VOR_DME" -> 4
      [] src = "DEAD_RECKONING" -> 5
      [] src = "NONE" -> 6
      [] OTHER -> 6

(*
 * Position uncertainty drift rate (nm/min * 100, for integer math)
 * 0 = no drift, 50 = 0.5 nm/min
 *)
DriftRate(src) ==
    CASE src = "GPS_INS" -> 0      \* No drift
      [] src = "GPS" -> 0          \* No drift
      [] src = "INS" -> 10         \* 0.1 nm/min
      [] src = "VOR_DME" -> 20     \* 0.2 nm/min
      [] src = "DEAD_RECKONING" -> 50  \* 0.5 nm/min
      [] src = "NONE" -> 100       \* 1.0 nm/min (complete uncertainty)
      [] OTHER -> 100

(*
 * RNP capability per navigation source (nm * 100)
 * Lower = better accuracy
 *)
RNPCapability(src) ==
    CASE src = "GPS_INS" -> 1      \* RNP 0.01 (very precise)
      [] src = "GPS" -> 10         \* RNP 0.1
      [] src = "INS" -> 100        \* RNP 1.0 (degrades over time)
      [] src = "VOR_DME" -> 200    \* RNP 2.0
      [] src = "DEAD_RECKONING" -> 500  \* RNP 5.0
      [] src = "NONE" -> 1000      \* No RNP capability
      [] OTHER -> 1000

(*
 * Maximum position uncertainty before emergency (nm * 100)
 *)
MAX_UNCERTAINTY == 500  \* 5.0 nm

-------------------------------------------------------------------------------
(* VARIABLES *)
-------------------------------------------------------------------------------

VARIABLES
    time,                  \* Current simulation time
    primaryNavSource,      \* primaryNavSource[a] = current primary nav
    backupNavSource,       \* backupNavSource[a] = current backup nav
    navSourceHealth,       \* navSourceHealth[a][src] = TRUE if operational
    positionUncertainty,   \* positionUncertainty[a] = current uncertainty (nm * 100)
    lastGPSFix,            \* lastGPSFix[a] = time of last GPS fix
    currentRNP,            \* currentRNP[a] = current RNP capability
    requiredRNP,           \* requiredRNP[a] = required RNP for current procedure
    rnpCapable,            \* rnpCapable[a] = TRUE if meeting RNP requirements
    insAligned,            \* insAligned[a] = TRUE if INS is aligned
    failureDetected,       \* failureDetected[a] = failure condition detected
    recoveryInProgress     \* recoveryInProgress[a] = recovery procedure active

vars == <<time, primaryNavSource, backupNavSource, navSourceHealth, positionUncertainty,
          lastGPSFix, currentRNP, requiredRNP, rnpCapable, insAligned,
          failureDetected, recoveryInProgress>>

-------------------------------------------------------------------------------
(* TYPE INVARIANT *)
-------------------------------------------------------------------------------

TypeInvariant ==
    /\ time \in 0..MaxTime
    /\ primaryNavSource \in [Aircraft -> NavSources]
    /\ backupNavSource \in [Aircraft -> NavSources]
    /\ navSourceHealth \in [Aircraft -> [NavSources -> BOOLEAN]]
    /\ positionUncertainty \in [Aircraft -> 0..MAX_UNCERTAINTY+100]
    /\ lastGPSFix \in [Aircraft -> Int]
    /\ currentRNP \in [Aircraft -> 0..1000]
    /\ requiredRNP \in [Aircraft -> 0..1000]
    /\ rnpCapable \in [Aircraft -> BOOLEAN]
    /\ insAligned \in [Aircraft -> BOOLEAN]
    /\ failureDetected \in [Aircraft -> BOOLEAN]
    /\ recoveryInProgress \in [Aircraft -> BOOLEAN]

-------------------------------------------------------------------------------
(* INITIAL STATE *)
-------------------------------------------------------------------------------

Init ==
    /\ time = 0
    /\ primaryNavSource = [a \in Aircraft |-> "GPS_INS"]
    /\ backupNavSource = [a \in Aircraft |-> "INS"]
    /\ navSourceHealth = [a \in Aircraft |-> [src \in NavSources |-> TRUE]]
    /\ positionUncertainty = [a \in Aircraft |-> 0]
    /\ lastGPSFix = [a \in Aircraft |-> 0]
    /\ currentRNP = [a \in Aircraft |-> RNPCapability("GPS_INS")]
    /\ requiredRNP = [a \in Aircraft |-> 10]  \* Default RNP 0.1
    /\ rnpCapable = [a \in Aircraft |-> TRUE]
    /\ insAligned = [a \in Aircraft |-> TRUE]
    /\ failureDetected = [a \in Aircraft |-> FALSE]
    /\ recoveryInProgress = [a \in Aircraft |-> FALSE]

-------------------------------------------------------------------------------
(* HELPER FUNCTIONS *)
-------------------------------------------------------------------------------

(*
 * Get best available nav source
 *)
BestAvailableSource(a) ==
    IF navSourceHealth[a]["GPS_INS"] THEN "GPS_INS"
    ELSE IF navSourceHealth[a]["GPS"] THEN "GPS"
    ELSE IF navSourceHealth[a]["INS"] /\ insAligned[a] THEN "INS"
    ELSE IF navSourceHealth[a]["VOR_DME"] THEN "VOR_DME"
    ELSE IF navSourceHealth[a]["DEAD_RECKONING"] THEN "DEAD_RECKONING"
    ELSE "NONE"

(*
 * Time since last GPS fix
 *)
TimeSinceGPSFix(a) ==
    IF lastGPSFix[a] >= 0 THEN time - lastGPSFix[a] ELSE MaxTime

(*
 * Calculate INS drift accumulation
 *)
INSDrift(a) ==
    IF primaryNavSource[a] = "INS" THEN
        DriftRate("INS") * TimeSinceGPSFix(a) \div 60  \* per minute
    ELSE 0

(*
 * Check if RNP requirements are met
 *)
MeetsRNP(a) ==
    currentRNP[a] <= requiredRNP[a]

-------------------------------------------------------------------------------
(* ACTIONS *)
-------------------------------------------------------------------------------

(*
 * GPSFailure - GPS signal lost
 *)
GPSFailure(a) ==
    /\ navSourceHealth[a]["GPS"]
    /\ navSourceHealth' = [navSourceHealth EXCEPT ![a]["GPS"] = FALSE, ![a]["GPS_INS"] = FALSE]
    /\ failureDetected' = [failureDetected EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<time, primaryNavSource, backupNavSource, positionUncertainty, lastGPSFix,
                   currentRNP, requiredRNP, rnpCapable, insAligned, recoveryInProgress>>

(*
 * INSFailure - INS system failure
 *)
INSFailure(a) ==
    /\ navSourceHealth[a]["INS"]
    /\ navSourceHealth' = [navSourceHealth EXCEPT ![a]["INS"] = FALSE, ![a]["GPS_INS"] = FALSE]
    /\ failureDetected' = [failureDetected EXCEPT ![a] = TRUE]
    /\ insAligned' = [insAligned EXCEPT ![a] = FALSE]
    /\ UNCHANGED <<time, primaryNavSource, backupNavSource, positionUncertainty, lastGPSFix,
                   currentRNP, requiredRNP, rnpCapable, recoveryInProgress>>

(*
 * VORDMEFailure - Ground-based nav failure
 *)
VORDMEFailure(a) ==
    /\ navSourceHealth[a]["VOR_DME"]
    /\ navSourceHealth' = [navSourceHealth EXCEPT ![a]["VOR_DME"] = FALSE]
    /\ UNCHANGED <<time, primaryNavSource, backupNavSource, positionUncertainty, lastGPSFix,
                   currentRNP, requiredRNP, rnpCapable, insAligned, failureDetected, recoveryInProgress>>

(*
 * SwitchToBackup - Switch to backup navigation source
 *)
SwitchToBackup(a) ==
    /\ failureDetected[a]
    /\ ~navSourceHealth[a][primaryNavSource[a]]
    /\ LET newPrimary == BestAvailableSource(a) IN
       /\ primaryNavSource' = [primaryNavSource EXCEPT ![a] = newPrimary]
       /\ currentRNP' = [currentRNP EXCEPT ![a] = RNPCapability(newPrimary)]
       /\ rnpCapable' = [rnpCapable EXCEPT ![a] = RNPCapability(newPrimary) <= requiredRNP[a]]
       /\ recoveryInProgress' = [recoveryInProgress EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<time, backupNavSource, navSourceHealth, positionUncertainty, lastGPSFix,
                   requiredRNP, insAligned, failureDetected>>

(*
 * UpdatePositionUncertainty - Position uncertainty grows with time
 *)
UpdatePositionUncertainty(a) ==
    /\ primaryNavSource[a] \in {"INS", "DEAD_RECKONING"}
    /\ LET drift == DriftRate(primaryNavSource[a]) IN
       LET newUncertainty == positionUncertainty[a] + (drift \div 60) IN  \* Per second
       positionUncertainty' = [positionUncertainty EXCEPT ![a] =
                               IF newUncertainty > MAX_UNCERTAINTY + 100
                               THEN MAX_UNCERTAINTY + 100
                               ELSE newUncertainty]
    /\ UNCHANGED <<time, primaryNavSource, backupNavSource, navSourceHealth, lastGPSFix,
                   currentRNP, requiredRNP, rnpCapable, insAligned, failureDetected, recoveryInProgress>>

(*
 * GPSRecovery - GPS signal reacquired
 *)
GPSRecovery(a) ==
    /\ ~navSourceHealth[a]["GPS"]
    /\ navSourceHealth' = [navSourceHealth EXCEPT ![a]["GPS"] = TRUE]
    /\ lastGPSFix' = [lastGPSFix EXCEPT ![a] = time]
    /\ positionUncertainty' = [positionUncertainty EXCEPT ![a] = 0]  \* Reset uncertainty
    /\ UNCHANGED <<time, primaryNavSource, backupNavSource, currentRNP, requiredRNP,
                   rnpCapable, insAligned, failureDetected, recoveryInProgress>>

(*
 * RecoverGPSINS - GPS+INS recovered
 *)
RecoverGPSINS(a) ==
    /\ navSourceHealth[a]["GPS"]
    /\ navSourceHealth[a]["INS"]
    /\ insAligned[a]
    /\ navSourceHealth' = [navSourceHealth EXCEPT ![a]["GPS_INS"] = TRUE]
    /\ primaryNavSource' = [primaryNavSource EXCEPT ![a] = "GPS_INS"]
    /\ currentRNP' = [currentRNP EXCEPT ![a] = RNPCapability("GPS_INS")]
    /\ positionUncertainty' = [positionUncertainty EXCEPT ![a] = 0]
    /\ failureDetected' = [failureDetected EXCEPT ![a] = FALSE]
    /\ recoveryInProgress' = [recoveryInProgress EXCEPT ![a] = FALSE]
    /\ rnpCapable' = [rnpCapable EXCEPT ![a] = TRUE]
    /\ lastGPSFix' = [lastGPSFix EXCEPT ![a] = time]
    /\ UNCHANGED <<time, backupNavSource, insAligned, requiredRNP>>

(*
 * AlignINS - Align INS using GPS
 *)
AlignINS(a) ==
    /\ ~insAligned[a]
    /\ navSourceHealth[a]["GPS"]
    /\ insAligned' = [insAligned EXCEPT ![a] = TRUE]
    /\ UNCHANGED <<time, primaryNavSource, backupNavSource, navSourceHealth, positionUncertainty,
                   lastGPSFix, currentRNP, requiredRNP, rnpCapable, failureDetected, recoveryInProgress>>

(*
 * SetRequiredRNP - Set required RNP for current procedure
 *)
SetRequiredRNP(a, rnp) ==
    /\ rnp \in 0..1000
    /\ requiredRNP' = [requiredRNP EXCEPT ![a] = rnp]
    /\ rnpCapable' = [rnpCapable EXCEPT ![a] = currentRNP[a] <= rnp]
    /\ UNCHANGED <<time, primaryNavSource, backupNavSource, navSourceHealth, positionUncertainty,
                   lastGPSFix, currentRNP, insAligned, failureDetected, recoveryInProgress>>

(*
 * TimeAdvance - Advance simulation time
 *)
TimeAdvance ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<primaryNavSource, backupNavSource, navSourceHealth, positionUncertainty,
                   lastGPSFix, currentRNP, requiredRNP, rnpCapable, insAligned,
                   failureDetected, recoveryInProgress>>

-------------------------------------------------------------------------------
(* NEXT STATE RELATION *)
-------------------------------------------------------------------------------

Next ==
    \/ TimeAdvance
    \/ \E a \in Aircraft:
        \/ GPSFailure(a)
        \/ INSFailure(a)
        \/ VORDMEFailure(a)
        \/ SwitchToBackup(a)
        \/ UpdatePositionUncertainty(a)
        \/ GPSRecovery(a)
        \/ RecoverGPSINS(a)
        \/ AlignINS(a)
    \/ \E a \in Aircraft, rnp \in 0..1000:
        SetRequiredRNP(a, rnp)

-------------------------------------------------------------------------------
(* FAIRNESS CONDITIONS *)
-------------------------------------------------------------------------------

Fairness ==
    /\ WF_vars(TimeAdvance)
    /\ \A a \in Aircraft:
        /\ WF_vars(SwitchToBackup(a))
        /\ WF_vars(GPSRecovery(a))
        /\ WF_vars(RecoverGPSINS(a))

Spec == Init /\ [][Next]_vars /\ Fairness

-------------------------------------------------------------------------------
(* SAFETY PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * AlwaysHaveNavSource - Never have NONE as primary unless all failed
 *)
AlwaysHaveNavSource ==
    \A a \in Aircraft:
        primaryNavSource[a] = "NONE" =>
            \A src \in NavSources \ {"NONE", "DEAD_RECKONING"}:
                ~navSourceHealth[a][src]

(*
 * FallbackPriorityRespected - Using best available source
 *)
FallbackPriorityRespected ==
    \A a \in Aircraft:
        \A src \in NavSources:
            (navSourceHealth[a][src] /\ NavPriority(src) < NavPriority(primaryNavSource[a])) =>
                (src = "GPS_INS" => ~navSourceHealth[a]["GPS_INS"]) /\
                (src = "INS" => ~insAligned[a])

(*
 * UncertaintyBounded - Position uncertainty doesn't exceed maximum
 *)
UncertaintyBounded ==
    \A a \in Aircraft:
        positionUncertainty[a] <= MAX_UNCERTAINTY + 100

(*
 * RNPConsistency - RNP capability matches source
 *)
RNPConsistency ==
    \A a \in Aircraft:
        currentRNP[a] = RNPCapability(primaryNavSource[a])

(*
 * RNPCapabilityCorrect - rnpCapable flag correct
 *)
RNPCapabilityCorrect ==
    \A a \in Aircraft:
        rnpCapable[a] <=> (currentRNP[a] <= requiredRNP[a])

-------------------------------------------------------------------------------
(* LIVENESS PROPERTIES *)
-------------------------------------------------------------------------------

(*
 * FailuresEventuallyRecovered - Nav failures eventually recover
 *)
FailuresEventuallyRecovered ==
    \A a \in Aircraft:
        failureDetected[a] ~>
            (~failureDetected[a] \/ primaryNavSource[a] = "NONE")

(*
 * INSEventuallyAligns - INS aligns when GPS available
 *)
INSEventuallyAligns ==
    \A a \in Aircraft:
        (~insAligned[a] /\ navSourceHealth[a]["GPS"]) ~>
            insAligned[a]

-------------------------------------------------------------------------------
(* COMPOSITE INVARIANT *)
-------------------------------------------------------------------------------

SafetyInvariant ==
    /\ TypeInvariant
    /\ UncertaintyBounded
    /\ RNPConsistency

===============================================================================

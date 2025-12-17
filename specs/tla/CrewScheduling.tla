---------------------------- MODULE CrewScheduling ----------------------------
(***************************************************************************
 * CrewScheduling - FAR Part 117 crew fatigue and duty time specification
 *
 * This module models pilot duty and rest requirements including:
 * - Flight Duty Period (FDP) limits per 14 CFR Part 117
 * - Flight time limitations
 * - Rest period requirements
 * - Augmented crew operations (long-haul)
 * - Fatigue Risk Management
 * - Reserve duty requirements
 *
 * Correspondence: src/atcsim/agents/crew_scheduling.py (if implemented)
 *
 * Safety Properties:
 *   - FDPNotExceeded: Flight duty period within limits
 *   - FlightTimeNotExceeded: Cumulative flight time within limits
 *   - RestRequirementsMet: Required rest periods observed
 *   - FatigueCallRespected: Fatigue declarations honored
 *
 * Liveness Properties:
 *   - CrewEventuallyRests: All crew eventually get required rest
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    CrewMembers,        \* Set of crew members
    Flights,            \* Set of flights
    Bases,              \* Set of crew bases
    MaxFDP,             \* Maximum FDP in minutes (varies by start time)
    MaxFlightTime,      \* Maximum flight time per duty period
    MinRestPeriod,      \* Minimum rest period in minutes
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Crew state
    crewStatus,         \* crewStatus[c] = RESTING/ON_DUTY/FLYING/RESERVE
    currentBase,        \* currentBase[c] = current location/base
    isAcclimated,       \* isAcclimated[c] = TRUE if acclimated to local time

    \* Duty tracking
    dutyStartTime,      \* dutyStartTime[c] = when current duty period started
    flightTimeToday,    \* flightTimeToday[c] = flight time in current FDP
    fdpRemaining,       \* fdpRemaining[c] = FDP remaining in minutes
    flightTimeRemaining,\* flightTimeRemaining[c] = flight time remaining

    \* Rest tracking
    lastRestEnd,        \* lastRestEnd[c] = when last rest period ended
    restDuration,       \* restDuration[c] = duration of last rest
    consecutiveDaysOff, \* consecutiveDaysOff[c] = consecutive days off

    \* Cumulative limits (rolling)
    flightTime7Day,     \* flightTime7Day[c] = flight time in last 7 days
    flightTime28Day,    \* flightTime28Day[c] = flight time in last 28 days
    flightTime365Day,   \* flightTime365Day[c] = flight time in last 365 days

    \* Augmentation (for long-haul)
    isAugmented,        \* isAugmented[c] = TRUE if augmented crew operation
    restFacilityClass,  \* restFacilityClass[c] = Class 1/2/3 rest facility

    \* Fatigue management
    hasDeclaredFatigue, \* hasDeclaredFatigue[c] = TRUE if declared unfit
    fatigueRiskLevel,   \* fatigueRiskLevel[c] = LOW/MEDIUM/HIGH

    \* Flight assignments
    assignedFlight,     \* assignedFlight[c] = currently assigned flight
    flightDuration,     \* flightDuration[f] = duration of flight

    \* Time
    time,
    localTime           \* localTime[base] = local time at base (for FDP calculation)

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

CrewStatuses == {"RESTING", "ON_DUTY", "FLYING", "RESERVE", "OFF_DUTY"}

FatigueRiskLevels == {"LOW", "MEDIUM", "HIGH"}

RestFacilityClasses == {"CLASS_1", "CLASS_2", "CLASS_3", "NONE"}

(***************************************************************************
 * Part 117 FDP Limits (Table B)
 * Based on report time (local) and number of flight segments
 * Simplified: using start time buckets
 ***************************************************************************)

\* Maximum FDP based on start time (simplified buckets)
\* Times in local time (0-23 hours)
MaxFDPByStartTime(startHour, segments) ==
    \* Early morning starts (0000-0459): most restrictive
    IF startHour >= 0 /\ startHour < 5 THEN
        CASE segments = 1 -> 540    \* 9 hours
          [] segments = 2 -> 540
          [] segments = 3 -> 510    \* 8.5 hours
          [] segments >= 4 -> 480   \* 8 hours
          [] OTHER -> 540
    \* Morning starts (0500-1259): moderate
    ELSE IF startHour >= 5 /\ startHour < 13 THEN
        CASE segments = 1 -> 780    \* 13 hours
          [] segments = 2 -> 750    \* 12.5 hours
          [] segments = 3 -> 720    \* 12 hours
          [] segments >= 4 -> 690   \* 11.5 hours
          [] OTHER -> 780
    \* Afternoon/evening starts (1300-1659): moderate
    ELSE IF startHour >= 13 /\ startHour < 17 THEN
        CASE segments = 1 -> 720    \* 12 hours
          [] segments = 2 -> 690    \* 11.5 hours
          [] segments = 3 -> 660    \* 11 hours
          [] segments >= 4 -> 630   \* 10.5 hours
          [] OTHER -> 720
    \* Late evening starts (1700-2359): restrictive
    ELSE
        CASE segments = 1 -> 660    \* 11 hours
          [] segments = 2 -> 630    \* 10.5 hours
          [] segments = 3 -> 600    \* 10 hours
          [] segments >= 4 -> 570   \* 9.5 hours
          [] OTHER -> 660

\* Augmented crew FDP extension (hours)
AugmentedExtension(facilityClass) ==
    CASE facilityClass = "CLASS_1" -> 180  \* +3 hours
      [] facilityClass = "CLASS_2" -> 120  \* +2 hours
      [] facilityClass = "CLASS_3" -> 60   \* +1 hour
      [] OTHER -> 0

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ crewStatus \in [CrewMembers -> CrewStatuses]
    /\ currentBase \in [CrewMembers -> Bases]
    /\ isAcclimated \in [CrewMembers -> BOOLEAN]
    /\ dutyStartTime \in [CrewMembers -> 0..MaxTime]
    /\ flightTimeToday \in [CrewMembers -> 0..1200]  \* Up to 20 hours
    /\ fdpRemaining \in [CrewMembers -> 0..1200]
    /\ flightTimeRemaining \in [CrewMembers -> 0..1200]
    /\ lastRestEnd \in [CrewMembers -> 0..MaxTime]
    /\ restDuration \in [CrewMembers -> 0..3000]  \* Up to 50 hours
    /\ consecutiveDaysOff \in [CrewMembers -> 0..14]
    /\ flightTime7Day \in [CrewMembers -> 0..4200]   \* 70 hours max
    /\ flightTime28Day \in [CrewMembers -> 0..6000]  \* 100 hours max per 14 CFR 117.23(b)
    /\ flightTime365Day \in [CrewMembers -> 0..72000] \* 1200 hours max
    /\ isAugmented \in [CrewMembers -> BOOLEAN]
    /\ restFacilityClass \in [CrewMembers -> RestFacilityClasses]
    /\ hasDeclaredFatigue \in [CrewMembers -> BOOLEAN]
    /\ fatigueRiskLevel \in [CrewMembers -> FatigueRiskLevels]
    /\ assignedFlight \in [CrewMembers -> Flights \cup {"NONE"}]
    /\ flightDuration \in [Flights -> 0..1200]
    /\ time \in Nat
    /\ localTime \in [Bases -> 0..1439]  \* Minutes since midnight

(***************************************************************************
 * Helper Predicates
 ***************************************************************************)

\* Check if crew member is legal to fly
IsLegalToFly(c) ==
    /\ crewStatus[c] \in {"ON_DUTY", "RESERVE"}
    /\ ~hasDeclaredFatigue[c]
    /\ fdpRemaining[c] > 0
    /\ flightTimeRemaining[c] > 0
    /\ restDuration[c] >= MinRestPeriod  \* Had adequate rest

\* Check cumulative flight time limits per 14 CFR 117.23
CumulativeLimitsOK(c) ==
    /\ flightTime7Day[c] <= 4200    \* 70 hours in 7 days per 117.23(a)
    /\ flightTime28Day[c] <= 6000   \* 100 hours in 28 days per 117.23(b)
    /\ flightTime365Day[c] <= 72000 \* 1200 hours in 365 days per 117.23(c)

\* Check if rest period was adequate
RestWasAdequate(c) ==
    restDuration[c] >= MinRestPeriod

\* Current local hour at crew's base
LocalHour(c) ==
    localTime[currentBase[c]] \div 60

\* Effective FDP limit for crew member
EffectiveFDPLimit(c, segments) ==
    LET baseFDP == MaxFDPByStartTime(LocalHour(c), segments)
        augExt == IF isAugmented[c] THEN AugmentedExtension(restFacilityClass[c]) ELSE 0
    IN baseFDP + augExt

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ crewStatus = [c \in CrewMembers |-> "RESTING"]
    /\ currentBase \in [CrewMembers -> Bases]
    /\ isAcclimated = [c \in CrewMembers |-> TRUE]
    /\ dutyStartTime = [c \in CrewMembers |-> 0]
    /\ flightTimeToday = [c \in CrewMembers |-> 0]
    /\ fdpRemaining = [c \in CrewMembers |-> MaxFDP]
    /\ flightTimeRemaining = [c \in CrewMembers |-> MaxFlightTime]
    /\ lastRestEnd = [c \in CrewMembers |-> 0]
    /\ restDuration = [c \in CrewMembers |-> MinRestPeriod + 60]  \* Start rested
    /\ consecutiveDaysOff = [c \in CrewMembers |-> 2]
    /\ flightTime7Day = [c \in CrewMembers |-> 0]
    /\ flightTime28Day = [c \in CrewMembers |-> 0]
    /\ flightTime365Day = [c \in CrewMembers |-> 0]
    /\ isAugmented = [c \in CrewMembers |-> FALSE]
    /\ restFacilityClass = [c \in CrewMembers |-> "NONE"]
    /\ hasDeclaredFatigue = [c \in CrewMembers |-> FALSE]
    /\ fatigueRiskLevel = [c \in CrewMembers |-> "LOW"]
    /\ assignedFlight = [c \in CrewMembers |-> "NONE"]
    /\ flightDuration \in [Flights -> 60..600]  \* 1-10 hours
    /\ time = 0
    /\ localTime = [b \in Bases |-> 480]  \* Start at 0800 local

(***************************************************************************
 * Duty Actions
 ***************************************************************************)

\* Crew member reports for duty
ReportForDuty(c) ==
    /\ crewStatus[c] = "RESTING"
    /\ RestWasAdequate(c)
    /\ ~hasDeclaredFatigue[c]
    /\ CumulativeLimitsOK(c)
    /\ crewStatus' = [crewStatus EXCEPT ![c] = "ON_DUTY"]
    /\ dutyStartTime' = [dutyStartTime EXCEPT ![c] = time]
    /\ fdpRemaining' = [fdpRemaining EXCEPT ![c] = EffectiveFDPLimit(c, 1)]
    /\ flightTimeRemaining' = [flightTimeRemaining EXCEPT ![c] = MaxFlightTime]
    /\ flightTimeToday' = [flightTimeToday EXCEPT ![c] = 0]
    /\ UNCHANGED <<currentBase, isAcclimated, lastRestEnd, restDuration,
                   consecutiveDaysOff, flightTime7Day, flightTime28Day,
                   flightTime365Day, isAugmented, restFacilityClass,
                   hasDeclaredFatigue, fatigueRiskLevel, assignedFlight,
                   flightDuration, time, localTime>>

\* Assign crew to flight
AssignToFlight(c, f) ==
    /\ crewStatus[c] = "ON_DUTY"
    /\ assignedFlight[c] = "NONE"
    /\ IsLegalToFly(c)
    /\ flightDuration[f] <= flightTimeRemaining[c]
    /\ flightDuration[f] <= fdpRemaining[c]
    /\ assignedFlight' = [assignedFlight EXCEPT ![c] = f]
    /\ UNCHANGED <<crewStatus, currentBase, isAcclimated, dutyStartTime,
                   flightTimeToday, fdpRemaining, flightTimeRemaining,
                   lastRestEnd, restDuration, consecutiveDaysOff,
                   flightTime7Day, flightTime28Day, flightTime365Day,
                   isAugmented, restFacilityClass, hasDeclaredFatigue,
                   fatigueRiskLevel, flightDuration, time, localTime>>

\* Begin flying
BeginFlight(c) ==
    /\ crewStatus[c] = "ON_DUTY"
    /\ assignedFlight[c] /= "NONE"
    /\ crewStatus' = [crewStatus EXCEPT ![c] = "FLYING"]
    /\ UNCHANGED <<currentBase, isAcclimated, dutyStartTime, flightTimeToday,
                   fdpRemaining, flightTimeRemaining, lastRestEnd, restDuration,
                   consecutiveDaysOff, flightTime7Day, flightTime28Day,
                   flightTime365Day, isAugmented, restFacilityClass,
                   hasDeclaredFatigue, fatigueRiskLevel, assignedFlight,
                   flightDuration, time, localTime>>

\* Complete flight
CompleteFlight(c) ==
    LET f == assignedFlight[c]
        duration == flightDuration[f]
    IN
    /\ crewStatus[c] = "FLYING"
    /\ f /= "NONE"
    /\ crewStatus' = [crewStatus EXCEPT ![c] = "ON_DUTY"]
    /\ flightTimeToday' = [flightTimeToday EXCEPT ![c] = @ + duration]
    /\ fdpRemaining' = [fdpRemaining EXCEPT ![c] = @ - duration]
    /\ flightTimeRemaining' = [flightTimeRemaining EXCEPT ![c] = @ - duration]
    /\ flightTime7Day' = [flightTime7Day EXCEPT ![c] = @ + duration]
    /\ flightTime28Day' = [flightTime28Day EXCEPT ![c] = @ + duration]
    /\ flightTime365Day' = [flightTime365Day EXCEPT ![c] = @ + duration]
    /\ assignedFlight' = [assignedFlight EXCEPT ![c] = "NONE"]
    /\ UNCHANGED <<currentBase, isAcclimated, dutyStartTime, lastRestEnd,
                   restDuration, consecutiveDaysOff, isAugmented,
                   restFacilityClass, hasDeclaredFatigue, fatigueRiskLevel,
                   flightDuration, time, localTime>>

\* End duty and begin rest
EndDuty(c) ==
    /\ crewStatus[c] = "ON_DUTY"
    /\ assignedFlight[c] = "NONE"
    /\ crewStatus' = [crewStatus EXCEPT ![c] = "RESTING"]
    /\ lastRestEnd' = [lastRestEnd EXCEPT ![c] = time]
    /\ restDuration' = [restDuration EXCEPT ![c] = 0]
    /\ UNCHANGED <<currentBase, isAcclimated, dutyStartTime, flightTimeToday,
                   fdpRemaining, flightTimeRemaining, consecutiveDaysOff,
                   flightTime7Day, flightTime28Day, flightTime365Day,
                   isAugmented, restFacilityClass, hasDeclaredFatigue,
                   fatigueRiskLevel, assignedFlight, flightDuration, time, localTime>>

(***************************************************************************
 * Fatigue Management Actions
 ***************************************************************************)

\* Crew declares fatigue (pilot has final authority)
DeclareFatigue(c) ==
    /\ crewStatus[c] \in {"ON_DUTY", "RESERVE"}
    /\ ~hasDeclaredFatigue[c]
    /\ hasDeclaredFatigue' = [hasDeclaredFatigue EXCEPT ![c] = TRUE]
    /\ fatigueRiskLevel' = [fatigueRiskLevel EXCEPT ![c] = "HIGH"]
    /\ UNCHANGED <<crewStatus, currentBase, isAcclimated, dutyStartTime,
                   flightTimeToday, fdpRemaining, flightTimeRemaining,
                   lastRestEnd, restDuration, consecutiveDaysOff,
                   flightTime7Day, flightTime28Day, flightTime365Day,
                   isAugmented, restFacilityClass, assignedFlight,
                   flightDuration, time, localTime>>

\* Remove crew from duty after fatigue declaration
RemoveFromDuty(c) ==
    /\ hasDeclaredFatigue[c]
    /\ crewStatus[c] /= "RESTING"
    /\ crewStatus' = [crewStatus EXCEPT ![c] = "RESTING"]
    /\ lastRestEnd' = [lastRestEnd EXCEPT ![c] = time]
    /\ restDuration' = [restDuration EXCEPT ![c] = 0]
    /\ hasDeclaredFatigue' = [hasDeclaredFatigue EXCEPT ![c] = FALSE]
    /\ UNCHANGED <<currentBase, isAcclimated, dutyStartTime, flightTimeToday,
                   fdpRemaining, flightTimeRemaining, consecutiveDaysOff,
                   flightTime7Day, flightTime28Day, flightTime365Day,
                   isAugmented, restFacilityClass, fatigueRiskLevel,
                   assignedFlight, flightDuration, time, localTime>>

(***************************************************************************
 * Augmented Crew Actions
 ***************************************************************************)

\* Configure augmented operation
ConfigureAugmented(c, facilityClass) ==
    /\ crewStatus[c] = "ON_DUTY"
    /\ ~isAugmented[c]
    /\ facilityClass /= "NONE"
    /\ isAugmented' = [isAugmented EXCEPT ![c] = TRUE]
    /\ restFacilityClass' = [restFacilityClass EXCEPT ![c] = facilityClass]
    /\ fdpRemaining' = [fdpRemaining EXCEPT ![c] = @ + AugmentedExtension(facilityClass)]
    /\ UNCHANGED <<crewStatus, currentBase, isAcclimated, dutyStartTime,
                   flightTimeToday, flightTimeRemaining, lastRestEnd,
                   restDuration, consecutiveDaysOff, flightTime7Day,
                   flightTime28Day, flightTime365Day, hasDeclaredFatigue,
                   fatigueRiskLevel, assignedFlight, flightDuration, time, localTime>>

(***************************************************************************
 * Time Progression
 ***************************************************************************)

\* Rest time accumulates
RestAccumulates(c) ==
    /\ crewStatus[c] = "RESTING"
    /\ restDuration' = [restDuration EXCEPT ![c] = @ + 1]
    /\ UNCHANGED <<crewStatus, currentBase, isAcclimated, dutyStartTime,
                   flightTimeToday, fdpRemaining, flightTimeRemaining,
                   lastRestEnd, consecutiveDaysOff, flightTime7Day,
                   flightTime28Day, flightTime365Day, isAugmented,
                   restFacilityClass, hasDeclaredFatigue, fatigueRiskLevel,
                   assignedFlight, flightDuration, time, localTime>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ localTime' = [b \in Bases |-> (localTime[b] + 1) % 1440]
    /\ UNCHANGED <<crewStatus, currentBase, isAcclimated, dutyStartTime,
                   flightTimeToday, fdpRemaining, flightTimeRemaining,
                   lastRestEnd, restDuration, consecutiveDaysOff,
                   flightTime7Day, flightTime28Day, flightTime365Day,
                   isAugmented, restFacilityClass, hasDeclaredFatigue,
                   fatigueRiskLevel, assignedFlight, flightDuration>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E c \in CrewMembers: ReportForDuty(c)
    \/ \E c \in CrewMembers, f \in Flights: AssignToFlight(c, f)
    \/ \E c \in CrewMembers: BeginFlight(c)
    \/ \E c \in CrewMembers: CompleteFlight(c)
    \/ \E c \in CrewMembers: EndDuty(c)
    \/ \E c \in CrewMembers: DeclareFatigue(c)
    \/ \E c \in CrewMembers: RemoveFromDuty(c)
    \/ \E c \in CrewMembers, fc \in RestFacilityClasses: ConfigureAugmented(c, fc)
    \/ \E c \in CrewMembers: RestAccumulates(c)
    \/ Tick

vars == <<crewStatus, currentBase, isAcclimated, dutyStartTime, flightTimeToday,
          fdpRemaining, flightTimeRemaining, lastRestEnd, restDuration,
          consecutiveDaysOff, flightTime7Day, flightTime28Day, flightTime365Day,
          isAugmented, restFacilityClass, hasDeclaredFatigue, fatigueRiskLevel,
          assignedFlight, flightDuration, time, localTime>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* CRITICAL: FDP limits not exceeded
FDPNotExceeded ==
    \A c \in CrewMembers:
        crewStatus[c] \in {"ON_DUTY", "FLYING"} =>
            fdpRemaining[c] >= 0

\* CRITICAL: Flight time limits not exceeded per 14 CFR 117.23
FlightTimeNotExceeded ==
    \A c \in CrewMembers:
        /\ flightTimeToday[c] <= MaxFlightTime
        /\ flightTime7Day[c] <= 4200   \* 70 hours per 117.23(a)
        /\ flightTime28Day[c] <= 6000  \* 100 hours per 117.23(b)
        /\ flightTime365Day[c] <= 72000 \* 1200 hours per 117.23(c)

\* CRITICAL: Rest requirements met before duty
RestRequirementsMet ==
    \A c \in CrewMembers:
        crewStatus[c] = "ON_DUTY" =>
            restDuration[c] >= MinRestPeriod

\* CRITICAL: Fatigue declarations are honored
FatigueCallRespected ==
    \A c \in CrewMembers:
        hasDeclaredFatigue[c] => crewStatus[c] /= "FLYING"

\* No flying when illegal
NoIllegalFlying ==
    \A c \in CrewMembers:
        crewStatus[c] = "FLYING" =>
            /\ fdpRemaining[c] >= 0
            /\ flightTimeRemaining[c] >= 0
            /\ ~hasDeclaredFatigue[c]

\* Combined safety
Safety ==
    /\ FDPNotExceeded
    /\ FlightTimeNotExceeded
    /\ FatigueCallRespected
    /\ NoIllegalFlying

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Crew eventually gets required rest
CrewEventuallyRests ==
    \A c \in CrewMembers:
        crewStatus[c] \in {"ON_DUTY", "FLYING"} ~>
            crewStatus[c] = "RESTING"

\* Fatigued crew eventually removed from duty
FatiguedCrewRemoved ==
    \A c \in CrewMembers:
        hasDeclaredFatigue[c] ~> crewStatus[c] = "RESTING"

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A c \in CrewMembers:
        /\ WF_vars(EndDuty(c))
        /\ WF_vars(RestAccumulates(c))
        /\ SF_vars(RemoveFromDuty(c))  \* Strong fairness for fatigue removal

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   CrewMembers = {pilot1, pilot2, fo1}
 *   Flights = {f1, f2, f3}
 *   Bases = {JFK, LAX}
 *   MaxFDP = 780          \* 13 hours in minutes
 *   MaxFlightTime = 600   \* 10 hours in minutes
 *   MinRestPeriod = 600   \* 10 hours in minutes
 *   MaxTime = 2880        \* 48 hours in minutes
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety FDPNotExceeded FlightTimeNotExceeded
 *
 * For liveness:
 * SPECIFICATION LiveSpec
 * PROPERTIES CrewEventuallyRests FatiguedCrewRemoved
 ***************************************************************************)

=============================================================================

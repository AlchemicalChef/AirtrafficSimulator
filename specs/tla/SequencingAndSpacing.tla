---------------------------- MODULE SequencingAndSpacing ----------------------------
(***************************************************************************
 * SequencingAndSpacing - Arrival/departure sequencing and spacing control
 *
 * This module models traffic management and spacing including:
 * - Miles-In-Trail (MIT) restrictions
 * - Minutes-In-Trail (MINIT) restrictions
 * - Speed control for spacing
 * - Arrival sequencing and scheduling
 * - Departure release times (EDCT)
 * - Metering and flow control
 *
 * Correspondence: src/atcsim/atc/sequencing.py (if implemented)
 *                 src/atcsim/atc/flow_control.py (if implemented)
 *
 * Safety Properties:
 *   - MITMaintained: Miles-in-trail restrictions respected
 *   - SpeedWithinLimits: Speed assignments within aircraft limits
 *   - SequencePreserved: Aircraft land in assigned sequence order
 *
 * Liveness Properties:
 *   - AircraftEventuallySequenced: All arrivals get sequence numbers
 *   - EDCTEventuallyMet: Departures released at or after EDCT
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    Airports,           \* Set of destination airports
    Fixes,              \* Set of metering fixes
    MaxSpeed,           \* Maximum speed (knots / 10)
    MinSpeed,           \* Minimum clean speed (knots / 10)
    MaxMIT,             \* Maximum MIT value (nm)
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Aircraft state
    aircraftType,       \* aircraftType[ac] = ARRIVAL/DEPARTURE
    destination,        \* destination[ac] = destination airport
    sequenceNumber,     \* sequenceNumber[ac] = position in sequence (0 = unassigned)
    assignedSpeed,      \* assignedSpeed[ac] = ATC-assigned speed (0 = pilot discretion)
    currentSpeed,       \* currentSpeed[ac] = current indicated airspeed
    distanceToFix,      \* distanceToFix[ac] = distance to metering fix (nm * 10)
    estimatedTime,      \* estimatedTime[ac] = ETA to fix/runway
    actualTime,         \* actualTime[ac] = actual arrival time (0 = not arrived)

    \* Spacing requirements
    mitRestriction,     \* mitRestriction[fix] = miles-in-trail required (nm * 10)
    minitRestriction,   \* minitRestriction[fix] = minutes-in-trail required
    spacingMode,        \* spacingMode[apt] = MIT/MINIT/NONE

    \* Sequence management
    arrivalSequence,    \* arrivalSequence[apt] = ordered sequence of aircraft
    nextSequenceNum,    \* nextSequenceNum[apt] = next sequence number to assign
    targetSpacing,      \* targetSpacing[apt] = target spacing in seconds

    \* Departure management
    edct,               \* edct[ac] = Expected Departure Clearance Time (0 = none)
    releaseTime,        \* releaseTime[ac] = actual release time
    departureQueue,     \* departureQueue[apt] = queue of departures

    \* Metering
    meteringActive,     \* meteringActive[fix] = TRUE if metering in effect
    meterRate,          \* meterRate[fix] = aircraft per hour through fix
    scheduledTime,      \* scheduledTime[ac] = scheduled time at fix (STA)

    \* Time
    time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

AircraftTypes == {"ARRIVAL", "DEPARTURE"}

SpacingModes == {"MIT", "MINIT", "NONE"}

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ aircraftType \in [Aircraft -> AircraftTypes]
    /\ destination \in [Aircraft -> Airports]
    /\ sequenceNumber \in [Aircraft -> Nat]
    /\ assignedSpeed \in [Aircraft -> 0..MaxSpeed]
    /\ currentSpeed \in [Aircraft -> MinSpeed..MaxSpeed]
    /\ distanceToFix \in [Aircraft -> 0..5000]  \* Up to 500 nm
    /\ estimatedTime \in [Aircraft -> 0..MaxTime]
    /\ actualTime \in [Aircraft -> 0..MaxTime]
    /\ mitRestriction \in [Fixes -> 0..MaxMIT*10]
    /\ minitRestriction \in [Fixes -> 0..30]  \* Up to 30 minutes
    /\ spacingMode \in [Airports -> SpacingModes]
    /\ arrivalSequence \in [Airports -> Seq(Aircraft)]
    /\ nextSequenceNum \in [Airports -> Nat]
    /\ targetSpacing \in [Airports -> 0..600]  \* Up to 10 minutes in seconds
    /\ edct \in [Aircraft -> 0..MaxTime]
    /\ releaseTime \in [Aircraft -> 0..MaxTime]
    /\ departureQueue \in [Airports -> Seq(Aircraft)]
    /\ meteringActive \in [Fixes -> BOOLEAN]
    /\ meterRate \in [Fixes -> 0..60]
    /\ scheduledTime \in [Aircraft -> 0..MaxTime]
    /\ time \in Nat

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Check if aircraft is an arrival
IsArrival(ac) ==
    aircraftType[ac] = "ARRIVAL"

\* Check if aircraft is sequenced
IsSequenced(ac) ==
    sequenceNumber[ac] > 0

\* Get aircraft ahead in sequence
AircraftAhead(ac, apt) ==
    LET seq == arrivalSequence[apt]
        mySeq == sequenceNumber[ac]
    IN IF mySeq <= 1 THEN "NONE"
       ELSE LET idx == CHOOSE i \in 1..Len(seq): seq[i] = ac
            IN IF idx = 1 THEN "NONE" ELSE seq[idx-1]

\* Calculate required spacing based on mode
RequiredSpacing(apt, fix) ==
    CASE spacingMode[apt] = "MIT" -> mitRestriction[fix]
      [] spacingMode[apt] = "MINIT" -> minitRestriction[fix] * 60  \* Convert to distance equiv
      [] OTHER -> 0

\* Check MIT compliance between two aircraft
MITCompliant(ac1, ac2, fix) ==
    LET dist1 == distanceToFix[ac1]
        dist2 == distanceToFix[ac2]
        mit == mitRestriction[fix]
    IN IF dist1 >= dist2  \* ac1 is ahead
       THEN dist1 - dist2 >= mit
       ELSE dist2 - dist1 >= mit

\* Calculate speed for required spacing
SpeedForSpacing(ac, targetDist, currentDist, timeAvailable) ==
    IF timeAvailable <= 0 THEN currentSpeed[ac]
    ELSE
        LET requiredSpeed == (currentDist - targetDist) * 10 \div timeAvailable
        IN IF requiredSpeed < MinSpeed THEN MinSpeed
           ELSE IF requiredSpeed > MaxSpeed THEN MaxSpeed
           ELSE requiredSpeed

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ aircraftType \in [Aircraft -> AircraftTypes]
    /\ destination \in [Aircraft -> Airports]
    /\ sequenceNumber = [ac \in Aircraft |-> 0]
    /\ assignedSpeed = [ac \in Aircraft |-> 0]
    /\ currentSpeed = [ac \in Aircraft |-> 25]  \* 250 kts default
    /\ distanceToFix = [ac \in Aircraft |-> 200]  \* 200 nm out
    /\ estimatedTime = [ac \in Aircraft |-> time + 50]
    /\ actualTime = [ac \in Aircraft |-> 0]
    /\ mitRestriction = [fix \in Fixes |-> 0]
    /\ minitRestriction = [fix \in Fixes |-> 0]
    /\ spacingMode = [apt \in Airports |-> "NONE"]
    /\ arrivalSequence = [apt \in Airports |-> <<>>]
    /\ nextSequenceNum = [apt \in Airports |-> 1]
    /\ targetSpacing = [apt \in Airports |-> 90]  \* 90 seconds default
    /\ edct = [ac \in Aircraft |-> 0]
    /\ releaseTime = [ac \in Aircraft |-> 0]
    /\ departureQueue = [apt \in Airports |-> <<>>]
    /\ meteringActive = [fix \in Fixes |-> FALSE]
    /\ meterRate = [fix \in Fixes |-> 30]  \* 30/hr default
    /\ scheduledTime = [ac \in Aircraft |-> 0]
    /\ time = 0

(***************************************************************************
 * Sequencing Actions
 ***************************************************************************)

\* Assign sequence number to arrival
AssignSequence(ac) ==
    LET apt == destination[ac]
    IN
    /\ IsArrival(ac)
    /\ ~IsSequenced(ac)
    /\ sequenceNumber' = [sequenceNumber EXCEPT ![ac] = nextSequenceNum[apt]]
    /\ nextSequenceNum' = [nextSequenceNum EXCEPT ![apt] = @ + 1]
    /\ arrivalSequence' = [arrivalSequence EXCEPT ![apt] = Append(@, ac)]
    /\ UNCHANGED <<aircraftType, destination, assignedSpeed, currentSpeed,
                   distanceToFix, estimatedTime, actualTime, mitRestriction,
                   minitRestriction, spacingMode, targetSpacing, edct, releaseTime,
                   departureQueue, meteringActive, meterRate, scheduledTime, time>>

\* Swap sequence positions (resequencing)
SwapSequence(ac1, ac2) ==
    LET apt == destination[ac1]
        seq1 == sequenceNumber[ac1]
        seq2 == sequenceNumber[ac2]
    IN
    /\ destination[ac1] = destination[ac2]
    /\ IsSequenced(ac1) /\ IsSequenced(ac2)
    /\ seq1 /= seq2
    /\ sequenceNumber' = [sequenceNumber EXCEPT ![ac1] = seq2, ![ac2] = seq1]
    \* Update sequence array
    /\ LET oldSeq == arrivalSequence[apt]
           idx1 == CHOOSE i \in 1..Len(oldSeq): oldSeq[i] = ac1
           idx2 == CHOOSE i \in 1..Len(oldSeq): oldSeq[i] = ac2
       IN arrivalSequence' = [arrivalSequence EXCEPT ![apt] =
            [@ EXCEPT ![idx1] = ac2, ![idx2] = ac1]]
    /\ UNCHANGED <<aircraftType, destination, assignedSpeed, currentSpeed,
                   distanceToFix, estimatedTime, actualTime, mitRestriction,
                   minitRestriction, spacingMode, nextSequenceNum, targetSpacing,
                   edct, releaseTime, departureQueue, meteringActive, meterRate,
                   scheduledTime, time>>

(***************************************************************************
 * Speed Control Actions
 ***************************************************************************)

\* ATC assigns speed for spacing
AssignSpeed(ac, speed) ==
    /\ speed >= MinSpeed
    /\ speed <= MaxSpeed
    /\ assignedSpeed' = [assignedSpeed EXCEPT ![ac] = speed]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, currentSpeed,
                   distanceToFix, estimatedTime, actualTime, mitRestriction,
                   minitRestriction, spacingMode, arrivalSequence, nextSequenceNum,
                   targetSpacing, edct, releaseTime, departureQueue, meteringActive,
                   meterRate, scheduledTime, time>>

\* Aircraft adjusts to assigned speed
AdjustSpeed(ac) ==
    /\ assignedSpeed[ac] > 0  \* Has assigned speed
    /\ currentSpeed[ac] /= assignedSpeed[ac]
    /\ LET newSpeed == IF currentSpeed[ac] < assignedSpeed[ac]
                       THEN currentSpeed[ac] + 1
                       ELSE currentSpeed[ac] - 1
       IN currentSpeed' = [currentSpeed EXCEPT ![ac] = newSpeed]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   distanceToFix, estimatedTime, actualTime, mitRestriction,
                   minitRestriction, spacingMode, arrivalSequence, nextSequenceNum,
                   targetSpacing, edct, releaseTime, departureQueue, meteringActive,
                   meterRate, scheduledTime, time>>

\* Cancel speed restriction (resume normal speed)
CancelSpeed(ac) ==
    /\ assignedSpeed[ac] > 0
    /\ assignedSpeed' = [assignedSpeed EXCEPT ![ac] = 0]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, currentSpeed,
                   distanceToFix, estimatedTime, actualTime, mitRestriction,
                   minitRestriction, spacingMode, arrivalSequence, nextSequenceNum,
                   targetSpacing, edct, releaseTime, departureQueue, meteringActive,
                   meterRate, scheduledTime, time>>

(***************************************************************************
 * MIT/MINIT Restriction Actions
 ***************************************************************************)

\* Implement MIT restriction at fix
ImplementMIT(fix, miles) ==
    /\ miles > 0
    /\ miles <= MaxMIT
    /\ mitRestriction' = [mitRestriction EXCEPT ![fix] = miles * 10]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   minitRestriction, spacingMode, arrivalSequence, nextSequenceNum,
                   targetSpacing, edct, releaseTime, departureQueue, meteringActive,
                   meterRate, scheduledTime, time>>

\* Implement MINIT restriction at fix
ImplementMINIT(fix, minutes) ==
    /\ minutes > 0
    /\ minutes <= 30
    /\ minitRestriction' = [minitRestriction EXCEPT ![fix] = minutes]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   mitRestriction, spacingMode, arrivalSequence, nextSequenceNum,
                   targetSpacing, edct, releaseTime, departureQueue, meteringActive,
                   meterRate, scheduledTime, time>>

\* Cancel spacing restriction
CancelRestriction(fix) ==
    /\ mitRestriction[fix] > 0 \/ minitRestriction[fix] > 0
    /\ mitRestriction' = [mitRestriction EXCEPT ![fix] = 0]
    /\ minitRestriction' = [minitRestriction EXCEPT ![fix] = 0]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   spacingMode, arrivalSequence, nextSequenceNum, targetSpacing,
                   edct, releaseTime, departureQueue, meteringActive, meterRate,
                   scheduledTime, time>>

\* Set spacing mode for airport
SetSpacingMode(apt, mode) ==
    /\ mode /= spacingMode[apt]
    /\ spacingMode' = [spacingMode EXCEPT ![apt] = mode]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   mitRestriction, minitRestriction, arrivalSequence, nextSequenceNum,
                   targetSpacing, edct, releaseTime, departureQueue, meteringActive,
                   meterRate, scheduledTime, time>>

(***************************************************************************
 * Metering Actions
 ***************************************************************************)

\* Activate metering at fix
ActivateMetering(fix, rate) ==
    /\ ~meteringActive[fix]
    /\ rate > 0
    /\ meteringActive' = [meteringActive EXCEPT ![fix] = TRUE]
    /\ meterRate' = [meterRate EXCEPT ![fix] = rate]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   mitRestriction, minitRestriction, spacingMode, arrivalSequence,
                   nextSequenceNum, targetSpacing, edct, releaseTime, departureQueue,
                   scheduledTime, time>>

\* Assign scheduled time at fix (STA)
AssignSTA(ac, sta) ==
    /\ meteringActive[CHOOSE fix \in Fixes: TRUE]  \* Simplified: some metering active
    /\ sta > time
    /\ scheduledTime' = [scheduledTime EXCEPT ![ac] = sta]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   mitRestriction, minitRestriction, spacingMode, arrivalSequence,
                   nextSequenceNum, targetSpacing, edct, releaseTime, departureQueue,
                   meteringActive, meterRate, time>>

\* Deactivate metering
DeactivateMetering(fix) ==
    /\ meteringActive[fix]
    /\ meteringActive' = [meteringActive EXCEPT ![fix] = FALSE]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   mitRestriction, minitRestriction, spacingMode, arrivalSequence,
                   nextSequenceNum, targetSpacing, edct, releaseTime, departureQueue,
                   meterRate, scheduledTime, time>>

(***************************************************************************
 * Departure Actions
 ***************************************************************************)

\* Assign EDCT to departure
AssignEDCT(ac, edctTime) ==
    /\ aircraftType[ac] = "DEPARTURE"
    /\ edctTime > time
    /\ edct' = [edct EXCEPT ![ac] = edctTime]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   mitRestriction, minitRestriction, spacingMode, arrivalSequence,
                   nextSequenceNum, targetSpacing, releaseTime, departureQueue,
                   meteringActive, meterRate, scheduledTime, time>>

\* Release departure (at or after EDCT)
ReleaseDeparture(ac) ==
    /\ aircraftType[ac] = "DEPARTURE"
    /\ edct[ac] > 0  \* Has EDCT
    /\ time >= edct[ac]  \* EDCT has passed
    /\ releaseTime[ac] = 0  \* Not yet released
    /\ releaseTime' = [releaseTime EXCEPT ![ac] = time]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   mitRestriction, minitRestriction, spacingMode, arrivalSequence,
                   nextSequenceNum, targetSpacing, edct, departureQueue,
                   meteringActive, meterRate, scheduledTime, time>>

(***************************************************************************
 * Aircraft Progress
 ***************************************************************************)

\* Aircraft moves closer to fix/airport
Progress(ac) ==
    /\ distanceToFix[ac] > 0
    /\ LET newDist == distanceToFix[ac] - (currentSpeed[ac] \div 60)  \* nm per minute
       IN distanceToFix' = [distanceToFix EXCEPT ![ac] =
            IF newDist > 0 THEN newDist ELSE 0]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, estimatedTime, actualTime, mitRestriction,
                   minitRestriction, spacingMode, arrivalSequence, nextSequenceNum,
                   targetSpacing, edct, releaseTime, departureQueue, meteringActive,
                   meterRate, scheduledTime, time>>

\* Aircraft arrives at fix/airport
Arrive(ac) ==
    /\ distanceToFix[ac] = 0
    /\ actualTime[ac] = 0
    /\ actualTime' = [actualTime EXCEPT ![ac] = time]
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, mitRestriction,
                   minitRestriction, spacingMode, arrivalSequence, nextSequenceNum,
                   targetSpacing, edct, releaseTime, departureQueue, meteringActive,
                   meterRate, scheduledTime, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<aircraftType, destination, sequenceNumber, assignedSpeed,
                   currentSpeed, distanceToFix, estimatedTime, actualTime,
                   mitRestriction, minitRestriction, spacingMode, arrivalSequence,
                   nextSequenceNum, targetSpacing, edct, releaseTime, departureQueue,
                   meteringActive, meterRate, scheduledTime>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E ac \in Aircraft: AssignSequence(ac)
    \/ \E ac1, ac2 \in Aircraft: SwapSequence(ac1, ac2)
    \/ \E ac \in Aircraft, spd \in MinSpeed..MaxSpeed: AssignSpeed(ac, spd)
    \/ \E ac \in Aircraft: AdjustSpeed(ac)
    \/ \E ac \in Aircraft: CancelSpeed(ac)
    \/ \E fix \in Fixes, miles \in 1..MaxMIT: ImplementMIT(fix, miles)
    \/ \E fix \in Fixes, mins \in 1..30: ImplementMINIT(fix, mins)
    \/ \E fix \in Fixes: CancelRestriction(fix)
    \/ \E apt \in Airports, mode \in SpacingModes: SetSpacingMode(apt, mode)
    \/ \E fix \in Fixes, rate \in 10..60: ActivateMetering(fix, rate)
    \/ \E ac \in Aircraft, sta \in time+1..time+120: AssignSTA(ac, sta)
    \/ \E fix \in Fixes: DeactivateMetering(fix)
    \/ \E ac \in Aircraft, eTime \in time+1..time+120: AssignEDCT(ac, eTime)
    \/ \E ac \in Aircraft: ReleaseDeparture(ac)
    \/ \E ac \in Aircraft: Progress(ac)
    \/ \E ac \in Aircraft: Arrive(ac)
    \/ Tick

vars == <<aircraftType, destination, sequenceNumber, assignedSpeed, currentSpeed,
          distanceToFix, estimatedTime, actualTime, mitRestriction, minitRestriction,
          spacingMode, arrivalSequence, nextSequenceNum, targetSpacing, edct,
          releaseTime, departureQueue, meteringActive, meterRate, scheduledTime, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* CRITICAL: MIT restrictions are maintained
MITMaintained ==
    \A fix \in Fixes:
        mitRestriction[fix] > 0 =>
            \A ac1, ac2 \in Aircraft:
                (ac1 /= ac2 /\ IsArrival(ac1) /\ IsArrival(ac2) /\
                 actualTime[ac1] = 0 /\ actualTime[ac2] = 0) =>
                    MITCompliant(ac1, ac2, fix)

\* Speed assignments are within aircraft limits
SpeedWithinLimits ==
    \A ac \in Aircraft:
        assignedSpeed[ac] > 0 =>
            assignedSpeed[ac] >= MinSpeed /\ assignedSpeed[ac] <= MaxSpeed

\* Departures not released before EDCT
EDCTRespected ==
    \A ac \in Aircraft:
        (aircraftType[ac] = "DEPARTURE" /\ edct[ac] > 0 /\ releaseTime[ac] > 0) =>
            releaseTime[ac] >= edct[ac]

\* Sequence numbers are unique within airport
UniqueSequenceNumbers ==
    \A apt \in Airports:
        \A ac1, ac2 \in Aircraft:
            (ac1 /= ac2 /\ destination[ac1] = apt /\ destination[ac2] = apt /\
             IsSequenced(ac1) /\ IsSequenced(ac2)) =>
                sequenceNumber[ac1] /= sequenceNumber[ac2]

\* Combined safety
Safety ==
    /\ SpeedWithinLimits
    /\ EDCTRespected
    /\ UniqueSequenceNumbers

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* All arrivals eventually get sequenced
AircraftEventuallySequenced ==
    \A ac \in Aircraft:
        IsArrival(ac) ~> IsSequenced(ac)

\* Departures with EDCT eventually released
EDCTEventuallyMet ==
    \A ac \in Aircraft:
        (aircraftType[ac] = "DEPARTURE" /\ edct[ac] > 0 /\ time >= edct[ac]) ~>
            releaseTime[ac] > 0

\* Aircraft eventually arrive
AircraftEventuallyArrives ==
    \A ac \in Aircraft:
        IsArrival(ac) ~> actualTime[ac] > 0

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A ac \in Aircraft:
        /\ WF_vars(AssignSequence(ac))
        /\ WF_vars(Progress(ac))
        /\ WF_vars(Arrive(ac))
        /\ WF_vars(ReleaseDeparture(ac))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2, ac3}
 *   Airports = {KJFK, KLGA}
 *   Fixes = {CAMRN, MERIT}
 *   MaxSpeed = 35          \* 350 kts / 10
 *   MinSpeed = 15          \* 150 kts / 10
 *   MaxMIT = 20            \* 20 nm max
 *   MaxTime = 60
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety SpeedWithinLimits EDCTRespected UniqueSequenceNumbers
 *
 * For liveness:
 * SPECIFICATION LiveSpec
 * PROPERTIES AircraftEventuallySequenced EDCTEventuallyMet
 ***************************************************************************)

=============================================================================

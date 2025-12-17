---------------------------- MODULE HoldingPatterns ----------------------------
(***************************************************************************
 * HoldingPatterns - Holding stack management and EFC times specification
 *
 * This module models holding pattern operations including:
 * - Holding stack assignment and management
 * - Expect Further Clearance (EFC) times
 * - Stack release sequencing
 * - Holding fuel considerations
 * - Altitude layering in holds
 *
 * Correspondence: src/atcsim/atc/holding.py (if implemented)
 *                 src/atcsim/atc/sequencing.py (arrival sequencing)
 *
 * Safety Properties:
 *   - VerticalSeparationInHold: 1000 ft between aircraft in stack
 *   - EFCProvided: All holding aircraft have EFC times
 *   - FuelConsideredForRelease: Low fuel aircraft released first
 *
 * Liveness Properties:
 *   - HoldEventuallyEnds: Aircraft eventually released from hold
 *   - EFCEventuallyMet: Aircraft cleared before EFC expires
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    HoldingFixes,       \* Set of holding fixes/patterns
    Altitudes,          \* Set of available holding altitudes
    MaxHoldTime,        \* Maximum time in hold (minutes)
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Aircraft holding state
    holdingFix,         \* holdingFix[ac] = fix where holding (or NONE)
    holdingAltitude,    \* holdingAltitude[ac] = altitude in hold
    holdingDirection,   \* holdingDirection[ac] = RIGHT/LEFT turns
    entryType,          \* entryType[ac] = DIRECT/TEARDROP/PARALLEL
    efcTime,            \* efcTime[ac] = expect further clearance time
    timeInHold,         \* timeInHold[ac] = minutes spent holding
    fuelRemainingMins,  \* fuelRemainingMins[ac] = fuel remaining in minutes

    \* Stack management
    stackAtFix,         \* stackAtFix[fix] = sequence of aircraft (bottom to top)
    stackBottom,        \* stackBottom[fix] = minimum altitude for stack
    stackTop,           \* stackTop[fix] = maximum altitude for stack
    releaseSequence,    \* releaseSequence[fix] = order to release

    \* System state
    approachOpen,       \* approachOpen = TRUE if approach accepting traffic
    approachRate,       \* approachRate = aircraft per minute capacity
    lastRelease,        \* lastRelease = time of last release

    \* Time
    time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Holding directions
Directions == {"RIGHT", "LEFT"}

\* Entry types (per AIM)
EntryTypes == {"DIRECT", "TEARDROP", "PARALLEL", "NONE"}

\* Vertical separation in hold (feet / 100 for model)
HoldSeparation == 10  \* 1000 ft

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ holdingFix \in [Aircraft -> HoldingFixes \cup {"NONE"}]
    /\ holdingAltitude \in [Aircraft -> Altitudes \cup {0}]
    /\ holdingDirection \in [Aircraft -> Directions]
    /\ entryType \in [Aircraft -> EntryTypes]
    /\ efcTime \in [Aircraft -> 0..MaxTime]
    /\ timeInHold \in [Aircraft -> 0..MaxHoldTime]
    /\ fuelRemainingMins \in [Aircraft -> 0..300]  \* Up to 5 hours
    /\ stackAtFix \in [HoldingFixes -> Seq(Aircraft)]
    /\ stackBottom \in [HoldingFixes -> Altitudes]
    /\ stackTop \in [HoldingFixes -> Altitudes]
    /\ releaseSequence \in [HoldingFixes -> Seq(Aircraft)]
    /\ approachOpen \in BOOLEAN
    /\ approachRate \in 0..20
    /\ lastRelease \in 0..MaxTime
    /\ time \in Nat

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Check if aircraft is holding
IsHolding(ac) ==
    holdingFix[ac] /= "NONE"

\* Get aircraft at specific altitude in stack
AircraftAtAltitude(fix, alt) ==
    {ac \in Aircraft: holdingFix[ac] = fix /\ holdingAltitude[ac] = alt}

\* Get lowest aircraft in stack
LowestInStack(fix) ==
    IF stackAtFix[fix] = <<>>
    THEN "NONE"
    ELSE Head(stackAtFix[fix])

\* Count aircraft in stack at fix
StackSize(fix) ==
    Len(stackAtFix[fix])

\* Get next available altitude in stack (above current top)
NextStackAltitude(fix) ==
    IF StackSize(fix) = 0
    THEN stackBottom[fix]
    ELSE stackTop[fix] + HoldSeparation

\* Check if aircraft has minimum fuel (less than hold time + approach + reserve)
HasMinimumFuel(ac) ==
    fuelRemainingMins[ac] <= timeInHold[ac] + 30  \* 30 min reserve

\* Check if EFC is about to expire
EFCExpiring(ac) ==
    time >= efcTime[ac] - 5  \* Within 5 minutes of EFC

\* Check proper vertical separation from all other aircraft
ProperSeparation(ac, alt, fix) ==
    \A other \in Aircraft:
        (other /= ac /\ holdingFix[other] = fix) =>
            LET otherAlt == holdingAltitude[other]
            IN IF alt >= otherAlt
               THEN alt - otherAlt >= HoldSeparation
               ELSE otherAlt - alt >= HoldSeparation

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ holdingFix = [ac \in Aircraft |-> "NONE"]
    /\ holdingAltitude = [ac \in Aircraft |-> 0]
    /\ holdingDirection = [ac \in Aircraft |-> "RIGHT"]
    /\ entryType = [ac \in Aircraft |-> "NONE"]
    /\ efcTime = [ac \in Aircraft |-> 0]
    /\ timeInHold = [ac \in Aircraft |-> 0]
    /\ fuelRemainingMins = [ac \in Aircraft |-> 120]  \* 2 hours nominal
    /\ stackAtFix = [fix \in HoldingFixes |-> <<>>]
    /\ stackBottom = [fix \in HoldingFixes |-> 50]  \* 5000 ft / 100
    /\ stackTop = [fix \in HoldingFixes |-> 50]
    /\ releaseSequence = [fix \in HoldingFixes |-> <<>>]
    /\ approachOpen = TRUE
    /\ approachRate = 10
    /\ lastRelease = 0
    /\ time = 0

(***************************************************************************
 * ATC Holding Instructions
 ***************************************************************************)

\* ATC instructs aircraft to hold at fix
IssueHoldingClearance(ac, fix, direction, efc) ==
    /\ ~IsHolding(ac)
    /\ LET newAlt == NextStackAltitude(fix)
       IN
       /\ holdingFix' = [holdingFix EXCEPT ![ac] = fix]
       /\ holdingAltitude' = [holdingAltitude EXCEPT ![ac] = newAlt]
       /\ holdingDirection' = [holdingDirection EXCEPT ![ac] = direction]
       /\ entryType' = [entryType EXCEPT ![ac] = "DIRECT"]  \* Simplified
       /\ efcTime' = [efcTime EXCEPT ![ac] = efc]
       /\ stackAtFix' = [stackAtFix EXCEPT ![fix] = Append(@, ac)]
       /\ stackTop' = [stackTop EXCEPT ![fix] = newAlt]
       /\ UNCHANGED <<timeInHold, fuelRemainingMins, stackBottom,
                      releaseSequence, approachOpen, approachRate,
                      lastRelease, time>>

\* ATC updates EFC time
UpdateEFC(ac, newEfc) ==
    /\ IsHolding(ac)
    /\ newEfc > time
    /\ efcTime' = [efcTime EXCEPT ![ac] = newEfc]
    /\ UNCHANGED <<holdingFix, holdingAltitude, holdingDirection,
                   entryType, timeInHold, fuelRemainingMins, stackAtFix,
                   stackBottom, stackTop, releaseSequence, approachOpen,
                   approachRate, lastRelease, time>>

\* ATC releases aircraft from hold (cleared approach)
ReleaseFromHold(ac) ==
    LET fix == holdingFix[ac]
    IN
    /\ IsHolding(ac)
    /\ LowestInStack(fix) = ac  \* Must be bottom of stack
    /\ approachOpen
    /\ time - lastRelease >= 60 \div approachRate  \* Spacing
    /\ holdingFix' = [holdingFix EXCEPT ![ac] = "NONE"]
    /\ holdingAltitude' = [holdingAltitude EXCEPT ![ac] = 0]
    /\ entryType' = [entryType EXCEPT ![ac] = "NONE"]
    /\ efcTime' = [efcTime EXCEPT ![ac] = 0]
    /\ timeInHold' = [timeInHold EXCEPT ![ac] = 0]
    /\ stackAtFix' = [stackAtFix EXCEPT ![fix] = Tail(@)]
    /\ lastRelease' = time
    /\ UNCHANGED <<holdingDirection, fuelRemainingMins, stackBottom, stackTop,
                   releaseSequence, approachOpen, approachRate, time>>

\* ATC descends aircraft in stack (when lower level opens)
DescendInStack(ac) ==
    LET fix == holdingFix[ac]
        currentAlt == holdingAltitude[ac]
        newAlt == currentAlt - HoldSeparation
    IN
    /\ IsHolding(ac)
    /\ currentAlt > stackBottom[fix]
    /\ ProperSeparation(ac, newAlt, fix)
    /\ holdingAltitude' = [holdingAltitude EXCEPT ![ac] = newAlt]
    /\ UNCHANGED <<holdingFix, holdingDirection, entryType, efcTime,
                   timeInHold, fuelRemainingMins, stackAtFix, stackBottom,
                   stackTop, releaseSequence, approachOpen, approachRate,
                   lastRelease, time>>

\* Priority release for low fuel aircraft
PriorityRelease(ac) ==
    LET fix == holdingFix[ac]
    IN
    /\ IsHolding(ac)
    /\ HasMinimumFuel(ac)
    /\ approachOpen
    \* Aircraft gets moved to front of release queue (simplified: just release)
    /\ holdingFix' = [holdingFix EXCEPT ![ac] = "NONE"]
    /\ holdingAltitude' = [holdingAltitude EXCEPT ![ac] = 0]
    /\ entryType' = [entryType EXCEPT ![ac] = "NONE"]
    /\ efcTime' = [efcTime EXCEPT ![ac] = 0]
    /\ timeInHold' = [timeInHold EXCEPT ![ac] = 0]
    \* Remove from stack (may not be at bottom)
    /\ stackAtFix' = [stackAtFix EXCEPT ![fix] =
        SelectSeq(@, LAMBDA x: x /= ac)]
    /\ lastRelease' = time
    /\ UNCHANGED <<holdingDirection, fuelRemainingMins, stackBottom, stackTop,
                   releaseSequence, approachOpen, approachRate, time>>

(***************************************************************************
 * Holding Operations
 ***************************************************************************)

\* Time passes in hold
HoldTimePasses ==
    /\ \E ac \in Aircraft:
        /\ IsHolding(ac)
        /\ timeInHold' = [timeInHold EXCEPT ![ac] = @ + 1]
        /\ fuelRemainingMins' = [fuelRemainingMins EXCEPT ![ac] = @ - 1]
    /\ UNCHANGED <<holdingFix, holdingAltitude, holdingDirection, entryType,
                   efcTime, stackAtFix, stackBottom, stackTop, releaseSequence,
                   approachOpen, approachRate, lastRelease, time>>

\* Approach opens/closes
ToggleApproach ==
    /\ approachOpen' = ~approachOpen
    /\ UNCHANGED <<holdingFix, holdingAltitude, holdingDirection, entryType,
                   efcTime, timeInHold, fuelRemainingMins, stackAtFix,
                   stackBottom, stackTop, releaseSequence, approachRate,
                   lastRelease, time>>

\* Approach rate changes
ChangeApproachRate(newRate) ==
    /\ newRate /= approachRate
    /\ newRate >= 0
    /\ newRate <= 20
    /\ approachRate' = newRate
    /\ UNCHANGED <<holdingFix, holdingAltitude, holdingDirection, entryType,
                   efcTime, timeInHold, fuelRemainingMins, stackAtFix,
                   stackBottom, stackTop, releaseSequence, approachOpen,
                   lastRelease, time>>

\* Global time advance
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<holdingFix, holdingAltitude, holdingDirection, entryType,
                   efcTime, timeInHold, fuelRemainingMins, stackAtFix,
                   stackBottom, stackTop, releaseSequence, approachOpen,
                   approachRate, lastRelease>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E ac \in Aircraft, fix \in HoldingFixes, dir \in Directions, efc \in time+5..time+60:
        IssueHoldingClearance(ac, fix, dir, efc)
    \/ \E ac \in Aircraft, efc \in time+5..time+60:
        UpdateEFC(ac, efc)
    \/ \E ac \in Aircraft: ReleaseFromHold(ac)
    \/ \E ac \in Aircraft: DescendInStack(ac)
    \/ \E ac \in Aircraft: PriorityRelease(ac)
    \/ HoldTimePasses
    \/ ToggleApproach
    \/ \E rate \in 1..20: ChangeApproachRate(rate)
    \/ Tick

vars == <<holdingFix, holdingAltitude, holdingDirection, entryType,
          efcTime, timeInHold, fuelRemainingMins, stackAtFix, stackBottom,
          stackTop, releaseSequence, approachOpen, approachRate, lastRelease, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* CRITICAL: Vertical separation maintained in holding stack
VerticalSeparationInHold ==
    \A ac1, ac2 \in Aircraft:
        (ac1 /= ac2 /\ IsHolding(ac1) /\ IsHolding(ac2) /\
         holdingFix[ac1] = holdingFix[ac2]) =>
            LET alt1 == holdingAltitude[ac1]
                alt2 == holdingAltitude[ac2]
            IN IF alt1 >= alt2
               THEN alt1 - alt2 >= HoldSeparation
               ELSE alt2 - alt1 >= HoldSeparation

\* All holding aircraft have EFC times
EFCProvided ==
    \A ac \in Aircraft:
        IsHolding(ac) => efcTime[ac] > 0

\* EFC time is in the future
EFCInFuture ==
    \A ac \in Aircraft:
        IsHolding(ac) => efcTime[ac] >= time

\* Minimum fuel aircraft are prioritized (expressed as: if min fuel, shouldn't hold long)
MinFuelPrioritized ==
    \A ac \in Aircraft:
        (IsHolding(ac) /\ HasMinimumFuel(ac)) =>
            timeInHold[ac] <= 10  \* Should be released within 10 minutes

\* Stack is properly ordered (aircraft at higher altitudes entered later)
\* This is implicitly maintained by the IssueHoldingClearance action

\* Combined safety
Safety ==
    /\ VerticalSeparationInHold
    /\ EFCProvided

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Aircraft eventually released from hold
HoldEventuallyEnds ==
    \A ac \in Aircraft:
        IsHolding(ac) ~> ~IsHolding(ac)

\* EFC is eventually met (cleared before expiration)
EFCEventuallyMet ==
    \A ac \in Aircraft:
        (IsHolding(ac) /\ EFCExpiring(ac)) ~>
            (~IsHolding(ac) \/ efcTime[ac] > time)

\* Low fuel aircraft eventually released
MinFuelEventuallyReleased ==
    \A ac \in Aircraft:
        (IsHolding(ac) /\ HasMinimumFuel(ac)) ~> ~IsHolding(ac)

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ WF_vars(HoldTimePasses)
    /\ \A ac \in Aircraft:
        /\ WF_vars(ReleaseFromHold(ac))
        /\ SF_vars(PriorityRelease(ac))  \* Strong fairness for priority
        /\ WF_vars(DescendInStack(ac))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2, ac3}
 *   HoldingFixes = {CAMRN, MERIT}
 *   Altitudes = {50, 60, 70, 80, 90, 100}  \* 5000-10000 ft / 100
 *   MaxHoldTime = 60
 *   MaxTime = 120
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety VerticalSeparationInHold EFCProvided
 *
 * For liveness:
 * SPECIFICATION LiveSpec
 * PROPERTIES HoldEventuallyEnds MinFuelEventuallyReleased
 ***************************************************************************)

=============================================================================

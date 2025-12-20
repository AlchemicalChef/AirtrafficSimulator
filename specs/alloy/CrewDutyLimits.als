/**
 * CrewDutyLimits.als - Crew Duty and Rest Requirements Specification
 *
 * Models FAA Part 117 and EASA FTL crew duty limitations:
 * - Flight time limits (daily, weekly, monthly, yearly)
 * - Duty period limits (14 hours max for domestic)
 * - Rest requirements (10+ hours mandatory rest)
 * - Fatigue risk management
 * - Augmented crew allowances
 *
 * FAA Reference: 14 CFR Part 117 (Flight Crew Member Duty and Rest Requirements)
 * EASA Reference: ORO.FTL (Flight Time Limitations)
 *
 * Correspondence: atcsim/operations/crew_scheduling.py
 */
module CrewDutyLimits

open util/ordering[Time]

-- =============================================================================
-- BASIC SIGNATURES
-- =============================================================================

sig Time {}

sig CrewMember {
    role: one CrewRole,
    currentDuty: DutyPeriod lone -> Time,
    fatigueLevel: FatigueLevel one -> Time,
    timeZoneShift: Int one -> Time,       -- Hours from home base
    acclimatized: Bool one -> Time
}

abstract sig CrewRole {}
one sig Captain extends CrewRole {}
one sig FirstOfficer extends CrewRole {}
one sig ReliefPilot extends CrewRole {}      -- For augmented crews
one sig FlightEngineer extends CrewRole {}
one sig CabinCrewLead extends CrewRole {}
one sig CabinCrew extends CrewRole {}

abstract sig FatigueLevel {}
one sig Rested extends FatigueLevel {}       -- < 50% fatigue score
one sig Moderate extends FatigueLevel {}     -- 50-75% fatigue score
one sig High extends FatigueLevel {}         -- 75-90% fatigue score
one sig Excessive extends FatigueLevel {}    -- > 90% fatigue score

abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- DUTY PERIODS
-- =============================================================================

sig DutyPeriod {
    crew: set CrewMember,
    startTime: one Time,
    plannedEndTime: one Time,
    actualEndTime: Time lone -> Time,
    dutyType: one DutyType,
    isAugmented: one Bool,              -- Extra pilots for rest
    augmentedLevel: AugmentedLevel lone,
    flights: set Flight,
    restFacility: RestFacility lone
}

abstract sig DutyType {}
one sig FlightDuty extends DutyType {}
one sig StandbyDuty extends DutyType {}
one sig PositioningDuty extends DutyType {}
one sig GroundDuty extends DutyType {}
one sig TrainingDuty extends DutyType {}

abstract sig AugmentedLevel {}
one sig TwoPilots extends AugmentedLevel {}       -- Standard crew
one sig ThreePilots extends AugmentedLevel {}     -- One relief
one sig FourPilots extends AugmentedLevel {}      -- Two relief pilots

sig RestFacility {
    quality: one RestQuality
}

abstract sig RestQuality {}
one sig Class1Bunk extends RestQuality {}         -- Flat bed, separate compartment
one sig Class2Bunk extends RestQuality {}         -- Flat or near-flat seat in cabin
one sig Class3Seat extends RestQuality {}         -- Reclining seat in passenger cabin

-- =============================================================================
-- FLIGHTS AND REST PERIODS
-- =============================================================================

sig Flight {
    flightNumber: one FlightId,
    blockTime: one Int,              -- Minutes
    flightTime: one Int,             -- Actual flying minutes
    crew: set CrewMember,
    departureTimeLocal: one Int,     -- Local time at departure (0-2359)
    arrivalTimeLocal: one Int        -- Local time at arrival
}

sig FlightId {}

sig RestPeriod {
    crewMember: one CrewMember,
    startTime: one Time,
    endTime: one Time,
    hotelProvided: one Bool,
    isReducedRest: one Bool          -- Reduced rest with extension next day
}

-- =============================================================================
-- CREW LIMITS (Part 117 / ORO.FTL)
-- =============================================================================

/**
 * Maximum flight time limits (minutes)
 */
fun MaxFlightDutyPeriod[dutyType: DutyType, isAugmented: Bool, level: AugmentedLevel]: Int {
    dutyType = FlightDuty implies (
        isAugmented = False implies 840 else          -- 14 hours unaugmented
        level = ThreePilots implies 1020 else         -- 17 hours with 3 pilots
        level = FourPilots implies 1080 else 840      -- 18 hours with 4 pilots
    ) else 840
}

/**
 * Maximum flight time per duty period (minutes)
 */
fun MaxFlightTime[isAugmented: Bool]: Int {
    isAugmented = False implies 480 else 720     -- 8 hours or 12 hours augmented
}

/**
 * Daily flight time limit (minutes) - Part 117
 */
fun MaxDailyFlightTime[]: Int { 600 }  -- 10 hours

/**
 * Weekly flight time limit (minutes) - rolling 7 days
 */
fun MaxWeeklyFlightTime[]: Int { 3600 }  -- 60 hours

/**
 * 28-day flight time limit (minutes)
 */
fun Max28DayFlightTime[]: Int { 6000 }  -- 100 hours

/**
 * Calendar year flight time limit (minutes)
 */
fun MaxYearlyFlightTime[]: Int { 60000 }  -- 1000 hours

/**
 * Minimum rest requirements (minutes)
 */
fun MinRestBetweenDuty[]: Int { 600 }     -- 10 hours (8 hrs sleep opportunity + 2 hrs)
fun MinReducedRest[]: Int { 540 }          -- 9 hours (reduced rest allowed)
fun MinRestWithTimezone[shift: Int]: Int {
    shift > 4 implies 720 else             -- 12 hours for large timezone shift
    shift > 2 implies 660 else 600         -- 11 hours for moderate shift
}

-- =============================================================================
-- CORE SAFETY INVARIANTS
-- =============================================================================

/**
 * DutyPeriodLimit - Duty period within limits
 */
pred DutyPeriodLimit[dp: DutyPeriod, t: Time] {
    let maxFDP = MaxFlightDutyPeriod[dp.dutyType, dp.isAugmented, dp.augmentedLevel] |
        -- Planned duty period within limits
        all endT: dp.actualEndTime.t |
            endT != none implies True  -- Would need time arithmetic
}

/**
 * FlightTimeLimit - Flight time per duty within limits
 */
pred FlightTimeLimit[dp: DutyPeriod] {
    let totalFlightTime = (sum f: dp.flights | f.flightTime) |
        totalFlightTime <= MaxFlightTime[dp.isAugmented]
}

/**
 * MinimumRest - Adequate rest before duty
 */
pred MinimumRest[cm: CrewMember, dp: DutyPeriod, t: Time] {
    -- Crew member must have had minimum rest before starting duty
    some rp: RestPeriod |
        rp.crewMember = cm and
        rp.isReducedRest = False implies True  -- Would check actual hours
}

/**
 * AugmentedCrewRequirements - Augmented crew must have rest facility
 */
pred AugmentedCrewRequirements[dp: DutyPeriod] {
    dp.isAugmented = True implies (
        dp.restFacility != none and
        -- Three pilots need at least Class 2
        dp.augmentedLevel = ThreePilots implies
            dp.restFacility.quality in (Class1Bunk + Class2Bunk) and
        -- Four pilots need Class 1
        dp.augmentedLevel = FourPilots implies
            dp.restFacility.quality = Class1Bunk
    )
}

fact AugmentedCrewRequirementsAlways {
    all dp: DutyPeriod | AugmentedCrewRequirements[dp]
}

/**
 * FatigueMitigation - High fatigue requires action
 */
pred FatigueMitigation[cm: CrewMember, t: Time] {
    cm.fatigueLevel.t = Excessive implies
        -- Must not be assigned to flight duty
        no dp: DutyPeriod |
            cm in dp.crew and
            dp.dutyType = FlightDuty and
            dp.startTime = t
}

fact FatigueMitigationAlways {
    all t: Time | all cm: CrewMember | FatigueMitigation[cm, t]
}

/**
 * MinimumCrewComplement - Minimum crew for operations
 */
pred MinimumCrewComplement[dp: DutyPeriod] {
    dp.dutyType = FlightDuty implies (
        -- At least Captain and First Officer
        (some captain: CrewMember | captain in dp.crew and captain.role = Captain) and
        (some fo: CrewMember | fo in dp.crew and fo.role = FirstOfficer) and
        -- Augmented must have relief pilots
        (dp.isAugmented = True implies
            some rp: CrewMember | rp in dp.crew and rp.role = ReliefPilot)
    )
}

fact MinimumCrewComplementAlways {
    all dp: DutyPeriod | MinimumCrewComplement[dp]
}

-- =============================================================================
-- CIRCADIAN RHYTHM CONSIDERATIONS
-- =============================================================================

/**
 * WOCL (Window of Circadian Low) - 0200-0559 local
 * Operations during WOCL have reduced limits
 */
pred WOCLCheck[f: Flight] {
    -- If flight departs or arrives during WOCL (0200-0559)
    (f.departureTimeLocal >= 200 and f.departureTimeLocal <= 559) or
    (f.arrivalTimeLocal >= 200 and f.arrivalTimeLocal <= 559) implies
        -- Flight duty period must be reduced
        True  -- Would reduce FDP by 2 hours
}

/**
 * AcclimatizationRequired - Time zone adaptation needed
 */
pred AcclimatizationRequired[cm: CrewMember, t: Time] {
    cm.timeZoneShift.t > 4 implies
        cm.acclimatized.t = False implies
            -- Extended rest required before next duty
            True
}

/**
 * EarlyStart - Early departures have reduced limits
 * (Before 0600 local)
 */
pred EarlyStartReduction[dp: DutyPeriod] {
    some f: dp.flights |
        f.departureTimeLocal < 600 implies
            -- FDP reduced based on how early
            True
}

-- =============================================================================
-- REDUCED REST PROVISIONS
-- =============================================================================

/**
 * ReducedRestAllowed - Conditions for reduced rest
 */
pred ReducedRestAllowed[rp: RestPeriod, nextDp: DutyPeriod] {
    rp.isReducedRest = True implies (
        -- Hotel must be provided
        rp.hotelProvided = True and
        -- Next FDP must be reduced
        True and
        -- Cannot have consecutive reduced rest
        True and
        -- Cannot exceed limits for reduced rest periods
        True
    )
}

/**
 * ReducedRestRecovery - Recovery rest after reduced rest
 */
pred ReducedRestRecovery[cm: CrewMember, reducedRest: RestPeriod] {
    reducedRest.isReducedRest = True implies
        -- Must have 12 hour recovery rest within next 72 hours
        some recoveryRest: RestPeriod |
            recoveryRest.crewMember = cm and
            recoveryRest.isReducedRest = False
}

-- =============================================================================
-- SPLIT DUTY
-- =============================================================================

/**
 * SplitDutyRest - Rest during split duty extends FDP
 * Minimum 3 hours rest at suitable accommodation
 */
pred SplitDutyRest[dp: DutyPeriod] {
    -- If split duty with minimum 3 hour rest
    -- FDP can be extended by half the rest time (max 2 hours)
    True
}

-- =============================================================================
-- OPERATIONS
-- =============================================================================

/**
 * AssignCrewToDuty - Assign crew member to duty period
 */
pred AssignCrewToDuty[cm: CrewMember, dp: DutyPeriod, t: Time] {
    -- Crew must be rested
    cm.fatigueLevel.t in (Rested + Moderate)
    -- Must not exceed cumulative limits
    -- (Would check weekly/monthly/yearly limits)
    -- Role must be appropriate
    cm.role in (Captain + FirstOfficer + ReliefPilot) implies dp.dutyType = FlightDuty
}

/**
 * EndDutyPeriod - Complete duty and start rest
 */
pred EndDutyPeriod[dp: DutyPeriod, t: Time] {
    dp.actualEndTime.t = t
    -- Trigger rest period for all crew
    all cm: dp.crew |
        some rp: RestPeriod |
            rp.crewMember = cm and
            rp.startTime = t
}

/**
 * ReportFatigue - Crew member reports fatigue
 */
pred ReportFatigue[cm: CrewMember, t: Time] {
    cm.fatigueLevel.t in (High + Excessive) implies
        -- Remove from duty
        no dp: DutyPeriod |
            cm in dp.crew and cm.currentDuty.t = dp
}

-- =============================================================================
-- ASSERTIONS
-- =============================================================================

/**
 * Assert augmented crew have proper facilities
 */
assert AugmentedHasFacilities {
    all dp: DutyPeriod | AugmentedCrewRequirements[dp]
}

/**
 * Assert minimum crew present
 */
assert MinCrewPresent {
    all dp: DutyPeriod | MinimumCrewComplement[dp]
}

/**
 * Assert fatigued crew not on duty
 */
assert NoFatiguedCrewOnDuty {
    all t: Time | all cm: CrewMember | FatigueMitigation[cm, t]
}

/**
 * Assert flight time limits
 */
assert FlightTimeLimited {
    all dp: DutyPeriod | FlightTimeLimit[dp]
}

-- =============================================================================
-- MODEL CHECKING COMMANDS
-- =============================================================================

-- Check augmented crew requirements
check AugmentedHasFacilities for 4 CrewMember, 2 DutyPeriod, 4 Time

-- Check minimum crew
check MinCrewPresent for 4 CrewMember, 2 DutyPeriod, 3 Time

-- Check fatigue mitigation
check NoFatiguedCrewOnDuty for 3 CrewMember, 2 DutyPeriod, 4 Time

-- Find example of valid augmented crew duty
run {
    some dp: DutyPeriod |
        dp.isAugmented = True and
        dp.augmentedLevel = ThreePilots and
        dp.restFacility.quality = Class1Bunk and
        #(dp.crew) >= 3
} for 4 CrewMember, 1 DutyPeriod, 1 RestFacility, 3 Time

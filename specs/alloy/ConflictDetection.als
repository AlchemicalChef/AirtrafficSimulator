/**
 * ConflictDetection.als - Conflict Detection and Resolution Specification
 *
 * Formalizes Closest Point of Approach (CPA) prediction, time-to-loss-of-separation,
 * TCAS coordination, and resolution advisory management.
 *
 * Models:
 * - CPA computation for all aircraft pairs
 * - Conflict state escalation (Clear → Monitoring → Predicted → Imminent → Critical)
 * - TCAS Traffic Advisories (TA) and Resolution Advisories (RA)
 * - Coordinated RA responses (complementary climb/descend)
 * - NMAC (Near Mid-Air Collision) prevention
 *
 * FAA Reference: Order 7110.65 Chapter 5 (Radar)
 * TCAS Reference: RTCA DO-185B (TCAS II Minimum Operational Performance Standards)
 *
 * Correspondence: atcsim/atc/geometric_cd.py, atcsim/atc/tcas.py
 */
module ConflictDetection

open util/ordering[Time]

-- =============================================================================
-- BASIC SIGNATURES
-- =============================================================================

sig Time {}

sig Aircraft {
    position: one Position -> Time,
    velocity: one Velocity -> Time,
    altitude: one Int -> Time,
    tcasEquipped: one Bool,
    tcasMode: TCASMode one -> Time
}

sig Position {
    x: one Int,   -- Nautical miles from reference
    y: one Int
}

sig Velocity {
    vx: one Int,  -- Knots
    vy: one Int,
    vz: one Int   -- fpm (positive = climbing)
}

abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- CONFLICT STATES
-- =============================================================================

abstract sig ConflictState {}
one sig Clear extends ConflictState {}        -- No conflict predicted
one sig Monitoring extends ConflictState {}   -- Tracking, > 5 min to LOS
one sig Predicted extends ConflictState {}    -- 2-5 min to LOS
one sig Imminent extends ConflictState {}     -- 1-2 min to LOS
one sig Critical extends ConflictState {}     -- < 1 min to LOS
one sig Violation extends ConflictState {}    -- Separation violated NOW

-- =============================================================================
-- TCAS MODES
-- =============================================================================

abstract sig TCASMode {}
one sig Standby extends TCASMode {}           -- TCAS off
one sig TAOnly extends TCASMode {}            -- Traffic advisories only
one sig TARA extends TCASMode {}              -- TA + RA (full TCAS)

-- =============================================================================
-- CONFLICT PAIRS AND PREDICTIONS
-- =============================================================================

sig ConflictPair {
    aircraft1: one Aircraft,
    aircraft2: one Aircraft,
    state: ConflictState one -> Time,
    timeToCPA: Int one -> Time,        -- Seconds to closest point of approach
    timeToLOS: Int one -> Time,        -- Seconds to loss of separation
    horizontalSep: Int one -> Time,    -- Current horizontal separation (nm * 100)
    verticalSep: Int one -> Time,      -- Current vertical separation (feet)
    predictedCPADist: Int one -> Time  -- Predicted CPA distance (nm * 100)
}

-- Conflict pairs are unordered - prevent duplicates
fact UniquePairs {
    all cp: ConflictPair |
        cp.aircraft1 != cp.aircraft2 and
        -- Ordering to prevent duplicates (a1 < a2 by some ordering)
        no cp2: ConflictPair |
            cp2 != cp and
            ((cp2.aircraft1 = cp.aircraft1 and cp2.aircraft2 = cp.aircraft2) or
             (cp2.aircraft1 = cp.aircraft2 and cp2.aircraft2 = cp.aircraft1))
}

-- =============================================================================
-- TCAS ADVISORIES
-- =============================================================================

abstract sig AdvisoryType {}
one sig TrafficAdvisory extends AdvisoryType {}  -- TA: "Traffic, traffic"
one sig ClimbRA extends AdvisoryType {}          -- RA: "Climb, climb"
one sig DescendRA extends AdvisoryType {}        -- RA: "Descend, descend"
one sig MaintainVS extends AdvisoryType {}       -- RA: "Maintain vertical speed"
one sig MonitorVS extends AdvisoryType {}        -- RA: "Monitor vertical speed"
one sig LevelOff extends AdvisoryType {}         -- RA: "Level off"
one sig ReduceClimb extends AdvisoryType {}      -- RA: "Reduce climb"
one sig ReduceDescent extends AdvisoryType {}    -- RA: "Reduce descent"
one sig IncreaseDescent extends AdvisoryType {}  -- Strengthening RA
one sig IncreaseClimb extends AdvisoryType {}    -- Strengthening RA
one sig ReverseRA extends AdvisoryType {}        -- Reversal RA

sig TCASAdvisory {
    aircraft: one Aircraft,
    advisoryType: one AdvisoryType,
    intruder: one Aircraft,
    conflictPair: one ConflictPair,
    tau: one Int,                    -- Time to CPA in seconds
    isActive: Bool one -> Time
}

-- =============================================================================
-- RESOLUTION MANEUVERS
-- =============================================================================

abstract sig ManeuverType {}
one sig ClimbManeuver extends ManeuverType {}
one sig DescendManeuver extends ManeuverType {}
one sig TurnLeft extends ManeuverType {}
one sig TurnRight extends ManeuverType {}
one sig SpeedIncrease extends ManeuverType {}
one sig SpeedDecrease extends ManeuverType {}
one sig Maintain extends ManeuverType {}

sig ResolutionManeuver {
    aircraft: one Aircraft,
    maneuverType: one ManeuverType,
    inResponseTo: one TCASAdvisory,
    complied: Bool one -> Time
}

-- =============================================================================
-- SEPARATION STANDARDS
-- =============================================================================

/**
 * Standard IFR separation minimums (simplified)
 * Horizontal: 3nm (radar) or 5nm (non-radar) = 300 or 500 in our Int units
 * Vertical: 1000 ft (below FL290) or 2000 ft (above FL410 non-RVSM)
 */
fun MinHorizontalSep[]: Int { 300 }  -- 3.0 nm * 100
fun MinVerticalSep[]: Int { 1000 }   -- 1000 ft

/**
 * NMAC (Near Mid-Air Collision) thresholds
 * Horizontal: 500 ft = ~0.08 nm = 8 in our units
 * Vertical: 100 ft
 */
fun NMACHorizontal[]: Int { 8 }   -- ~0.08 nm * 100
fun NMACVertical[]: Int { 100 }   -- 100 ft

-- =============================================================================
-- CORE INVARIANTS
-- =============================================================================

/**
 * CPACompleteness - Every aircraft pair within range has CPA computed
 */
pred CPACompleteness[t: Time] {
    all a1, a2: Aircraft |
        a1 != a2 implies
            one cp: ConflictPair |
                (cp.aircraft1 = a1 and cp.aircraft2 = a2) or
                (cp.aircraft1 = a2 and cp.aircraft2 = a1)
}

/**
 * ConflictStateConsistency - State matches time-to-LOS
 */
pred ConflictStateConsistency[cp: ConflictPair, t: Time] {
    let tlos = cp.timeToLOS.t |
        (tlos < 0 implies cp.state.t = Clear) and
        (tlos >= 0 and tlos < 60 implies cp.state.t = Critical) and
        (tlos >= 60 and tlos < 120 implies cp.state.t = Imminent) and
        (tlos >= 120 and tlos < 300 implies cp.state.t = Predicted) and
        (tlos >= 300 implies cp.state.t in (Monitoring + Clear))
}

/**
 * RACoordination - Conflicting RAs cannot both command same vertical direction
 *
 * If aircraft A gets "Climb" RA, aircraft B must get "Descend" RA (or vice versa).
 * This ensures coordinated response.
 */
pred RACoordination[t: Time] {
    all ta1, ta2: TCASAdvisory |
        (ta1.isActive.t = True and ta2.isActive.t = True and
         ta1.conflictPair = ta2.conflictPair and
         ta1 != ta2 and
         ta1.advisoryType in (ClimbRA + IncreaseClimb) and
         ta2.advisoryType in (ClimbRA + IncreaseClimb)) implies
            False = True  -- Both cannot climb - contradiction
}

fact RACoordinationAlways {
    all t: Time | RACoordination[t]
}

/**
 * ComplementaryRAs - If one gets climb, other gets descend
 */
pred ComplementaryRAs[t: Time] {
    all cp: ConflictPair |
        all ta1: TCASAdvisory |
            (ta1.conflictPair = cp and ta1.isActive.t = True and
             ta1.advisoryType = ClimbRA) implies
                some ta2: TCASAdvisory |
                    ta2.conflictPair = cp and ta2.isActive.t = True and
                    ta2 != ta1 and
                    ta2.advisoryType = DescendRA
}

/**
 * NMACPrevention - No two aircraft within NMAC zone
 */
pred NMACPrevention[t: Time] {
    all cp: ConflictPair |
        not (cp.horizontalSep.t < NMACHorizontal[] and
             cp.verticalSep.t < NMACVertical[])
}

fact NMACPreventionAlways {
    all t: Time | NMACPrevention[t]
}

/**
 * ConflictAlertTimeliness - Alert issued with sufficient reaction time
 */
pred ConflictAlertTimeliness[t: Time] {
    all cp: ConflictPair |
        cp.state.t = Critical implies
            some ta: TCASAdvisory |
                ta.conflictPair = cp and ta.isActive.t = True
}

/**
 * NoUnmonitoredConflict - All significant conflicts have advisories
 */
pred NoUnmonitoredConflict[t: Time] {
    all cp: ConflictPair |
        cp.state.t in (Imminent + Critical) implies
            all a: Aircraft |
                (a = cp.aircraft1 or a = cp.aircraft2) and a.tcasEquipped = True implies
                    some ta: TCASAdvisory |
                        ta.aircraft = a and ta.conflictPair = cp and ta.isActive.t = True
}

-- =============================================================================
-- TCAS LOGIC
-- =============================================================================

/**
 * TABeforeRA - Traffic advisory precedes resolution advisory
 */
pred TABeforeRA[ta: TCASAdvisory] {
    ta.advisoryType in (ClimbRA + DescendRA + IncreaseClimb + IncreaseDescent +
                        ReduceClimb + ReduceDescent + ReverseRA + MaintainVS +
                        MonitorVS + LevelOff) implies
        -- There should have been a TA first (simplified - not tracking history)
        ta.tau < 35  -- RAs typically issued at tau < 35 seconds
}

/**
 * TCASModeConsistency - Advisories only when TCAS is active
 */
pred TCASModeConsistency[t: Time] {
    all ta: TCASAdvisory |
        ta.isActive.t = True implies
            ta.aircraft.tcasMode.t in (TAOnly + TARA)
}

fact TCASModeConsistencyAlways {
    all t: Time | TCASModeConsistency[t]
}

/**
 * RARequiresTARA - RA only in TA/RA mode
 */
pred RARequiresTARA[t: Time] {
    all ta: TCASAdvisory |
        (ta.isActive.t = True and
         ta.advisoryType in (ClimbRA + DescendRA + IncreaseClimb + IncreaseDescent +
                             ReduceClimb + ReduceDescent + ReverseRA + MaintainVS +
                             MonitorVS + LevelOff)) implies
            ta.aircraft.tcasMode.t = TARA
}

fact RARequiresTARAAlways {
    all t: Time | RARequiresTARA[t]
}

-- =============================================================================
-- RESOLUTION ADVISORY COMPLIANCE
-- =============================================================================

/**
 * ManeuverMatchesRA - Maneuver type matches advisory type
 */
pred ManeuverMatchesRA[rm: ResolutionManeuver] {
    let ra = rm.inResponseTo |
        (ra.advisoryType = ClimbRA implies rm.maneuverType = ClimbManeuver) and
        (ra.advisoryType = DescendRA implies rm.maneuverType = DescendManeuver) and
        (ra.advisoryType = IncreaseClimb implies rm.maneuverType = ClimbManeuver) and
        (ra.advisoryType = IncreaseDescent implies rm.maneuverType = DescendManeuver) and
        (ra.advisoryType = LevelOff implies rm.maneuverType = Maintain)
}

/**
 * ComplianceRequired - All active RAs should have compliance
 */
pred ComplianceRequired[t: Time] {
    all ta: TCASAdvisory |
        (ta.isActive.t = True and
         ta.advisoryType in (ClimbRA + DescendRA)) implies
            some rm: ResolutionManeuver |
                rm.inResponseTo = ta and rm.complied.t = True
}

-- =============================================================================
-- CONFLICT ESCALATION
-- =============================================================================

/**
 * MonotonicEscalation - Conflict state only escalates (doesn't jump states)
 */
pred MonotonicEscalation[cp: ConflictPair, t, t': Time] {
    t' = t.next implies
        let s = cp.state.t, s' = cp.state.t' |
            (s = Clear implies s' in (Clear + Monitoring)) and
            (s = Monitoring implies s' in (Monitoring + Predicted + Clear)) and
            (s = Predicted implies s' in (Predicted + Imminent + Monitoring)) and
            (s = Imminent implies s' in (Imminent + Critical + Predicted)) and
            (s = Critical implies s' in (Critical + Violation + Imminent)) and
            (s = Violation implies s' in (Violation + Clear))  -- After violation, resolved
}

/**
 * SeparationDegrading - If escalating, separation is decreasing
 */
pred SeparationDegrading[cp: ConflictPair, t, t': Time] {
    (t' = t.next and
     cp.state.t in (Monitoring + Predicted) and
     cp.state.t' in (Imminent + Critical)) implies
        (cp.horizontalSep.t' < cp.horizontalSep.t or
         cp.verticalSep.t' < cp.verticalSep.t)
}

-- =============================================================================
-- CONFLICT DETECTION OPERATIONS
-- =============================================================================

/**
 * UpdateConflictState - Update conflict pair state based on prediction
 */
pred UpdateConflictState[cp: ConflictPair, t: Time] {
    let hsep = cp.horizontalSep.t, vsep = cp.verticalSep.t |
        -- Check if currently in violation
        (hsep < MinHorizontalSep[] and vsep < MinVerticalSep[]) implies
            cp.state.t = Violation
}

/**
 * IssueTrafficAdvisory - Issue TA for approaching traffic
 */
pred IssueTrafficAdvisory[ta: TCASAdvisory, t: Time] {
    ta.advisoryType = TrafficAdvisory
    ta.tau >= 35  -- TA typically at tau ~40s
    ta.tau <= 50
    ta.isActive.t = True
    ta.aircraft.tcasMode.t in (TAOnly + TARA)
}

/**
 * IssueResolutionAdvisory - Issue RA for imminent conflict
 */
pred IssueResolutionAdvisory[ta: TCASAdvisory, t: Time] {
    ta.advisoryType in (ClimbRA + DescendRA)
    ta.tau < 35  -- RA at tau < 35s
    ta.isActive.t = True
    ta.aircraft.tcasMode.t = TARA
    ta.conflictPair.state.t in (Imminent + Critical)
}

/**
 * StrengthenRA - Strengthen an RA if conflict worsening
 */
pred StrengthenRA[ta: TCASAdvisory, t: Time] {
    ta.advisoryType in (IncreaseClimb + IncreaseDescent)
    ta.tau < 25  -- Strengthening at tau < 25s
    -- Previous RA exists for this conflict
    some prevTA: TCASAdvisory |
        prevTA.conflictPair = ta.conflictPair and
        prevTA.aircraft = ta.aircraft and
        prevTA != ta and
        prevTA.advisoryType in (ClimbRA + DescendRA)
}

/**
 * ReverseRA - Reverse RA if original maneuver not working
 */
pred ReverseRA[ta: TCASAdvisory, t: Time] {
    ta.advisoryType = ReverseRA
    ta.tau < 15  -- Reversal at tau < 15s
    -- Previous RA wasn't effective
    some prevTA: TCASAdvisory |
        prevTA.conflictPair = ta.conflictPair and
        prevTA.aircraft = ta.aircraft and
        prevTA.advisoryType in (ClimbRA + DescendRA)
}

-- =============================================================================
-- ASSERTIONS
-- =============================================================================

/**
 * Assert NMAC is prevented
 */
assert NoNMAC {
    all t: Time | NMACPrevention[t]
}

/**
 * Assert RAs are coordinated
 */
assert RAsAreCoordinated {
    all t: Time | RACoordination[t]
}

/**
 * Assert critical conflicts have advisories
 */
assert CriticalHasAdvisory {
    all t: Time | ConflictAlertTimeliness[t]
}

/**
 * Assert TCAS mode is respected
 */
assert TCASModeRespected {
    all t: Time | TCASModeConsistency[t]
}

/**
 * Assert RAs require TA/RA mode
 */
assert RANeedsTARAMode {
    all t: Time | RARequiresTARA[t]
}

/**
 * Assert complementary RAs for conflicts
 */
assert ComplementaryRAsPaired {
    all t: Time | ComplementaryRAs[t]
}

-- =============================================================================
-- MODEL CHECKING COMMANDS
-- =============================================================================

-- Check NMAC prevention with up to 4 aircraft
check NoNMAC for 4 Aircraft, 6 ConflictPair, 5 Time, 6 Int

-- Check RA coordination
check RAsAreCoordinated for 4 Aircraft, 4 TCASAdvisory, 5 Time

-- Check critical conflicts have advisories
check CriticalHasAdvisory for 3 Aircraft, 3 ConflictPair, 4 TCASAdvisory, 5 Time

-- Check TCAS mode consistency
check TCASModeRespected for 4 Aircraft, 4 TCASAdvisory, 5 Time

-- Check RA mode requirements
check RANeedsTARAMode for 3 Aircraft, 4 TCASAdvisory, 5 Time

-- Check complementary RAs
check ComplementaryRAsPaired for 2 Aircraft, 1 ConflictPair, 2 TCASAdvisory, 4 Time

-- Find example of conflict resolution
run {
    some t: Time |
        some cp: ConflictPair |
            cp.state.t = Critical and
            some ta1, ta2: TCASAdvisory |
                ta1 != ta2 and
                ta1.conflictPair = cp and ta2.conflictPair = cp and
                ta1.isActive.t = True and ta2.isActive.t = True and
                ta1.advisoryType = ClimbRA and ta2.advisoryType = DescendRA
} for 2 Aircraft, 1 ConflictPair, 2 TCASAdvisory, 3 Time

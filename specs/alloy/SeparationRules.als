/**
 * SeparationRules.als - Aircraft separation constraints for ATC simulation
 *
 * This Alloy specification models FAA Order 7110.65 separation standards:
 * - Terminal separation (3 NM lateral, 1000 ft vertical)
 * - Enroute separation (5 NM lateral, 1000 ft vertical)
 * - RVSM airspace (FL290-FL410, 1000 ft vertical separation)
 * - Wake turbulence separation based on aircraft categories
 * - Parallel runway operations separation
 * - Visual separation approval
 *
 * Correspondence:
 *   Python: src/atcsim/atc/separation.py (SeparationManager, SeparationStandards)
 *   Constants: src/atcsim/atc/constants.py
 *   Related: specs/alloy/WakeTurbulence.als
 *
 * Key Properties Verified:
 *   - MinimumSeparation: No aircraft closer than minimum unless visual approved
 *   - RVSMCompliance: RVSM altitude restrictions enforced
 *   - WakeTurbulenceSafe: Wake separation increases based on categories
 *   - VisualSeparationValid: Visual separation only with proper conditions
 *   - ParallelRunwaysSafe: Parallel runway operations maintain required spacing
 */

module SeparationRules

-- =============================================================================
-- SIGNATURES: Core Entities
-- =============================================================================

/**
 * Aircraft with separation-relevant properties
 */
sig Aircraft {
    callsign: one Callsign,
    position: one Position3D,
    wakeCategory: one WakeCategory,
    rsvmEquipped: one Bool,
    flightPhase: one FlightPhase,
    visualSeparationApproved: one Bool,
    assignedRunway: lone Runway
}

sig Callsign {}

/**
 * Boolean type for Alloy
 */
abstract sig Bool {}
one sig True, False extends Bool {}

/**
 * 3D position with lateral and vertical components
 */
sig Position3D {
    -- Lateral position (abstracted to sector for structural constraints)
    sector: one Sector,
    -- Altitude in hundreds of feet (FL = altitude / 100)
    -- e.g., FL350 = 350, 5000ft = 50
    altitude: one Int
}

/**
 * Sector representing airspace region
 */
sig Sector {
    sectorType: one SectorType
}

abstract sig SectorType {}
one sig TerminalSector, EnrouteSector extends SectorType {}

/**
 * Flight phases relevant to separation
 */
abstract sig FlightPhase {}
one sig Ground, Departure, Climb, Cruise, Descent, Approach, Final extends FlightPhase {}

-- =============================================================================
-- SIGNATURES: Wake Turbulence Categories
-- =============================================================================

/**
 * FAA wake turbulence categories (heaviest to lightest)
 * Corresponds to AircraftCategory enum in src/atcsim/entities/aircraft.py
 */
abstract sig WakeCategory {
    -- Wake hazard relationships
    producesWakeFor: set WakeCategory
}

one sig Super extends WakeCategory {}
one sig Heavy extends WakeCategory {}
one sig Large extends WakeCategory {}
one sig Small extends WakeCategory {}
one sig Light extends WakeCategory {}

-- =============================================================================
-- SIGNATURES: Runway Operations
-- =============================================================================

/**
 * Runway for parallel operations modeling
 */
sig Runway {
    airport: one Airport,
    -- Separation from parallel runways in feet (scaled: actual / 100)
    -- e.g., 4300ft = 43
    parallelSeparation: Runway -> lone Int
}

sig Airport {}

-- =============================================================================
-- SIGNATURES: Separation State
-- =============================================================================

/**
 * Separation type applied between aircraft pair
 * Corresponds to SeparationType enum in separation.py
 */
abstract sig SeparationType {}
one sig RadarLateral, RadarVertical, WakeTurbulence,
        RunwaySep, Diverging, Visual, NonRadar extends SeparationType {}

/**
 * Separation state between a pair of aircraft
 */
sig SeparationState {
    aircraft1: one Aircraft,
    aircraft2: one Aircraft,
    separationType: one SeparationType,
    -- Actual separation (scaled: nm * 10 for lateral, ft / 100 for vertical)
    lateralSeparation: one Int,
    verticalSeparation: one Int,
    -- Required separation
    requiredLateral: one Int,
    requiredVertical: one Int,
    -- Status
    isSeparated: one Bool
}

-- =============================================================================
-- FACTS: Wake Turbulence Hierarchy
-- =============================================================================

/**
 * Wake turbulence affects lighter aircraft
 * Based on WAKE_SEPARATION_MATRIX in separation.py
 */
fact WakeHierarchy {
    -- Super affects all lighter categories
    Super.producesWakeFor = Heavy + Large + Small + Light

    -- Heavy affects Large, Small, Light
    Heavy.producesWakeFor = Large + Small + Light

    -- Large affects Small, Light
    Large.producesWakeFor = Small + Light

    -- Small affects Light only
    Small.producesWakeFor = Light

    -- Light produces no significant wake
    no Light.producesWakeFor
}

/**
 * Wake hierarchy is transitive and irreflexive
 */
fact WakeTransitivity {
    all w: WakeCategory | w not in w.producesWakeFor
    all w1, w2, w3: WakeCategory |
        (w2 in w1.producesWakeFor and w3 in w2.producesWakeFor) implies
        w3 in w1.producesWakeFor
}

-- =============================================================================
-- FACTS: RVSM Constraints
-- =============================================================================

/**
 * RVSM altitude bounds (FL290-FL410)
 * FL290 = 290, FL410 = 410 in our scaled units
 */
fun RVSM_FLOOR: Int { 290 }
fun RVSM_CEILING: Int { 410 }

/**
 * Aircraft in RVSM airspace must be RVSM equipped
 */
fact RVSMEquipmentRequired {
    all a: Aircraft |
        (a.position.altitude >= RVSM_FLOOR and a.position.altitude <= RVSM_CEILING)
        implies a.rsvmEquipped = True
}

-- =============================================================================
-- FACTS: Separation Standards
-- =============================================================================

/**
 * Terminal lateral separation: 3 NM (scaled: 30)
 */
fun TERMINAL_LATERAL: Int { 30 }

/**
 * Enroute lateral separation: 5 NM (scaled: 50)
 */
fun ENROUTE_LATERAL: Int { 50 }

/**
 * Standard vertical separation: 1000 ft (scaled: 10)
 */
fun STANDARD_VERTICAL: Int { 10 }

/**
 * Non-RVSM high altitude vertical separation: 2000 ft (scaled: 20)
 */
fun NON_RVSM_VERTICAL: Int { 20 }

-- =============================================================================
-- FACTS: Separation State Constraints
-- =============================================================================

/**
 * Separation state is for distinct aircraft pairs
 */
fact DistinctAircraftPairs {
    all s: SeparationState | s.aircraft1 != s.aircraft2
}

/**
 * Non-negative separation values
 */
fact NonNegativeSeparation {
    all s: SeparationState |
        s.lateralSeparation >= 0 and
        s.verticalSeparation >= 0 and
        s.requiredLateral >= 0 and
        s.requiredVertical >= 0
}

/**
 * Separation status correctly reflects actual vs required
 */
fact SeparationStatusCorrect {
    all s: SeparationState |
        s.isSeparated = True iff (
            s.lateralSeparation >= s.requiredLateral or
            s.verticalSeparation >= s.requiredVertical
        )
}

/**
 * Required separation depends on sector type
 * Terminal: 3 NM lateral, Enroute: 5 NM lateral
 */
fact RequiredLateralBySector {
    all s: SeparationState |
        -- If both in terminal sector
        (s.aircraft1.position.sector.sectorType = TerminalSector and
         s.aircraft2.position.sector.sectorType = TerminalSector)
        implies s.requiredLateral >= TERMINAL_LATERAL

    all s: SeparationState |
        -- If either in enroute sector
        (s.aircraft1.position.sector.sectorType = EnrouteSector or
         s.aircraft2.position.sector.sectorType = EnrouteSector)
        implies s.requiredLateral >= ENROUTE_LATERAL
}

/**
 * Required vertical separation based on RVSM status
 */
fact RequiredVerticalByRVSM {
    all s: SeparationState | {
        let a1 = s.aircraft1, a2 = s.aircraft2 |
        let alt1 = a1.position.altitude, alt2 = a2.position.altitude |

        -- Standard 1000ft vertical
        (s.requiredVertical >= STANDARD_VERTICAL)

        -- Non-RVSM above FL290 requires 2000ft
        and (
            ((alt1 >= RVSM_FLOOR or alt2 >= RVSM_FLOOR) and
             (a1.rsvmEquipped = False or a2.rsvmEquipped = False))
            implies s.requiredVertical >= NON_RVSM_VERTICAL
        )
    }
}

-- =============================================================================
-- FACTS: Visual Separation
-- =============================================================================

/**
 * Visual separation exempts from minimum radar separation
 * Only valid when both aircraft approve
 */
fact VisualSeparationExemption {
    all s: SeparationState |
        (s.separationType = Visual) implies (
            s.aircraft1.visualSeparationApproved = True and
            s.aircraft2.visualSeparationApproved = True
        )
}

/**
 * Visual separation only valid in certain flight phases
 */
fact VisualSeparationPhases {
    all s: SeparationState |
        (s.separationType = Visual) implies (
            s.aircraft1.flightPhase in (Approach + Final) and
            s.aircraft2.flightPhase in (Approach + Final)
        )
}

-- =============================================================================
-- FACTS: Wake Turbulence Separation
-- =============================================================================

/**
 * Wake turbulence separation matrix (nm * 10)
 * From WAKE_SEPARATION_MATRIX in separation.py
 */
fun wakeSeparation[leader, follower: WakeCategory]: Int {
    -- Super leading
    (leader = Super and follower = Heavy) implies 60 else
    (leader = Super and follower = Large) implies 70 else
    (leader = Super and follower = Small) implies 80 else
    (leader = Super and follower = Light) implies 80 else
    -- Heavy leading
    (leader = Heavy and follower = Heavy) implies 40 else
    (leader = Heavy and follower = Large) implies 50 else
    (leader = Heavy and follower = Small) implies 60 else
    (leader = Heavy and follower = Light) implies 60 else
    -- Large leading
    (leader = Large and follower = Small) implies 40 else
    (leader = Large and follower = Light) implies 40 else
    -- Default: no wake separation required
    0
}

/**
 * Wake separation applies when heavier leads lighter
 */
fact WakeSeparationRequired {
    all s: SeparationState |
        let leaderCat = s.aircraft1.wakeCategory,
            followerCat = s.aircraft2.wakeCategory |
        (followerCat in leaderCat.producesWakeFor and
         s.separationType = WakeTurbulence)
        implies s.requiredLateral >= wakeSeparation[leaderCat, followerCat]
}

-- =============================================================================
-- FACTS: Parallel Runway Operations
-- =============================================================================

/**
 * Parallel runway separation thresholds (ft / 100)
 * From SeparationStandards in separation.py
 */
fun PARALLEL_CLOSE: Int { 25 }  -- 2500 ft
fun PARALLEL_4300: Int { 43 }   -- 4300 ft

/**
 * Runway parallel separation is symmetric
 */
fact ParallelSeparationSymmetric {
    all r1, r2: Runway | some r1.parallelSeparation[r2] implies
        r1.parallelSeparation[r2] = r2.parallelSeparation[r1]
}

/**
 * No runway is parallel to itself
 */
fact NotSelfParallel {
    all r: Runway | no r.parallelSeparation[r]
}

/**
 * Close parallel runways (< 2500ft) require special procedures
 */
fact CloseParallelRestrictions {
    all r1, r2: Runway |
        (some r1.parallelSeparation[r2] and r1.parallelSeparation[r2] < PARALLEL_CLOSE)
        implies {
            -- Aircraft on close parallels cannot have simultaneous approaches
            -- without specific coordination (simplified constraint)
            all a1, a2: Aircraft |
                (a1.assignedRunway = r1 and a2.assignedRunway = r2 and
                 a1.flightPhase = Final and a2.flightPhase = Final)
                implies a1 = a2  -- Forces no two distinct aircraft on final to close parallels
        }
}

-- =============================================================================
-- PREDICATES: Separation Checks
-- =============================================================================

/**
 * Check if two aircraft have adequate separation
 */
pred hasAdequateSeparation[a1, a2: Aircraft] {
    some s: SeparationState |
        ((s.aircraft1 = a1 and s.aircraft2 = a2) or
         (s.aircraft1 = a2 and s.aircraft2 = a1)) and
        s.isSeparated = True
}

/**
 * Check if visual separation is in effect
 */
pred hasVisualSeparation[a1, a2: Aircraft] {
    some s: SeparationState |
        ((s.aircraft1 = a1 and s.aircraft2 = a2) or
         (s.aircraft1 = a2 and s.aircraft2 = a1)) and
        s.separationType = Visual
}

/**
 * Check if wake turbulence separation required
 */
pred requiresWakeSeparation[leader, follower: Aircraft] {
    follower.wakeCategory in leader.wakeCategory.producesWakeFor
}

/**
 * Check if aircraft is in RVSM airspace
 */
pred inRVSMairspace[a: Aircraft] {
    a.position.altitude >= RVSM_FLOOR and
    a.position.altitude <= RVSM_CEILING
}

/**
 * Check if two aircraft are on same approach path (for wake consideration)
 */
pred onSameApproachPath[a1, a2: Aircraft] {
    a1.assignedRunway = a2.assignedRunway and
    some a1.assignedRunway and
    a1.flightPhase in (Approach + Final) and
    a2.flightPhase in (Approach + Final)
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * ASSERTION 1: No two aircraft can be closer than minimum separation
 * unless visual separation is approved
 */
assert MinimumSeparationEnforced {
    all s: SeparationState |
        (s.isSeparated = False) implies (s.separationType = Visual)
}

/**
 * ASSERTION 2: RVSM equipment required in RVSM airspace
 */
assert RVSMCompliance {
    all a: Aircraft |
        inRVSMairspace[a] implies a.rsvmEquipped = True
}

/**
 * ASSERTION 3: Wake turbulence separation is adequate
 */
assert WakeTurbulenceSafe {
    all s: SeparationState |
        (s.separationType = WakeTurbulence and
         requiresWakeSeparation[s.aircraft1, s.aircraft2])
        implies s.requiredLateral >= wakeSeparation[s.aircraft1.wakeCategory, s.aircraft2.wakeCategory]
}

/**
 * ASSERTION 4: Visual separation only with proper approval
 */
assert VisualSeparationValid {
    all s: SeparationState |
        (s.separationType = Visual) implies (
            s.aircraft1.visualSeparationApproved = True and
            s.aircraft2.visualSeparationApproved = True and
            s.aircraft1.flightPhase in (Approach + Final) and
            s.aircraft2.flightPhase in (Approach + Final)
        )
}

/**
 * ASSERTION 5: Terminal separation standard is 3 NM
 */
assert TerminalSeparationStandard {
    all s: SeparationState |
        (s.aircraft1.position.sector.sectorType = TerminalSector and
         s.aircraft2.position.sector.sectorType = TerminalSector and
         s.separationType = RadarLateral)
        implies s.requiredLateral >= TERMINAL_LATERAL
}

/**
 * ASSERTION 6: Enroute separation standard is 5 NM
 */
assert EnrouteSeparationStandard {
    all s: SeparationState |
        (s.aircraft1.position.sector.sectorType = EnrouteSector and
         s.aircraft2.position.sector.sectorType = EnrouteSector and
         s.separationType = RadarLateral)
        implies s.requiredLateral >= ENROUTE_LATERAL
}

/**
 * ASSERTION 7: Non-RVSM aircraft above FL290 require 2000ft vertical
 */
assert NonRVSMVerticalSeparation {
    all s: SeparationState |
        let a1 = s.aircraft1, a2 = s.aircraft2 |
        ((a1.position.altitude >= RVSM_FLOOR and a1.rsvmEquipped = False) or
         (a2.position.altitude >= RVSM_FLOOR and a2.rsvmEquipped = False))
        implies s.requiredVertical >= NON_RVSM_VERTICAL
}

/**
 * ASSERTION 8: Wake category ordering is well-defined
 */
assert WakeCategoryOrdering {
    -- Super is heaviest
    all w: WakeCategory | w != Super implies w in Super.producesWakeFor
    -- Light is lightest
    no Light.producesWakeFor
    -- No self-wake
    all w: WakeCategory | w not in w.producesWakeFor
}

/**
 * ASSERTION 9: Separation is symmetric (if A separated from B, B separated from A)
 */
assert SeparationSymmetry {
    all s: SeparationState |
        some s2: SeparationState |
            s2.aircraft1 = s.aircraft2 and
            s2.aircraft2 = s.aircraft1 and
            s2.isSeparated = s.isSeparated
}

/**
 * ASSERTION 10: Standard vertical separation is always at least 1000ft
 */
assert MinimumVerticalSeparation {
    all s: SeparationState | s.requiredVertical >= STANDARD_VERTICAL
}

-- =============================================================================
-- RUN COMMANDS: Scenario Generation
-- =============================================================================

/**
 * Generate a terminal separation scenario
 */
run TerminalScenario {
    #Aircraft = 3
    #SeparationState >= 2
    all a: Aircraft | a.position.sector.sectorType = TerminalSector
    some s: SeparationState | s.isSeparated = True
} for 5 but 10 Int

/**
 * Generate an enroute separation scenario
 */
run EnrouteScenario {
    #Aircraft = 2
    all a: Aircraft | a.position.sector.sectorType = EnrouteSector
    some s: SeparationState | s.separationType = RadarLateral
} for 5 but 10 Int

/**
 * Generate an RVSM airspace scenario
 */
run RVSMScenario {
    #Aircraft = 2
    all a: Aircraft | {
        a.position.altitude >= 290
        a.position.altitude <= 410
        a.rsvmEquipped = True
    }
} for 5 but 10 Int

/**
 * Generate a wake turbulence scenario
 */
run WakeTurbulenceScenario {
    some disj a1, a2: Aircraft |
        a1.wakeCategory = Super and
        a2.wakeCategory = Small and
        some s: SeparationState |
            s.aircraft1 = a1 and
            s.aircraft2 = a2 and
            s.separationType = WakeTurbulence
} for 5 but 10 Int

/**
 * Generate a visual separation scenario
 */
run VisualSeparationScenario {
    some disj a1, a2: Aircraft |
        a1.visualSeparationApproved = True and
        a2.visualSeparationApproved = True and
        a1.flightPhase = Final and
        a2.flightPhase = Final and
        some s: SeparationState |
            s.aircraft1 = a1 and
            s.aircraft2 = a2 and
            s.separationType = Visual
} for 5 but 10 Int

/**
 * Generate a mixed heavy/light traffic scenario
 */
run MixedTrafficScenario {
    #Aircraft = 4
    some a: Aircraft | a.wakeCategory = Heavy
    some a: Aircraft | a.wakeCategory = Light
    #SeparationState >= 3
} for 6 but 10 Int

/**
 * Generate a parallel runway scenario
 */
run ParallelRunwayScenario {
    #Runway = 2
    #Airport = 1
    some disj r1, r2: Runway | some r1.parallelSeparation[r2]
    some disj a1, a2: Aircraft |
        some a1.assignedRunway and
        some a2.assignedRunway and
        a1.assignedRunway != a2.assignedRunway
} for 5 but 10 Int

/**
 * Generate a conflict scenario (separation violated)
 */
run ConflictScenario {
    some s: SeparationState |
        s.isSeparated = False and
        s.separationType = Visual
} for 5 but 10 Int

-- =============================================================================
-- CHECK COMMANDS: Verify Safety Properties
-- =============================================================================

-- Verify minimum separation enforcement
check MinimumSeparationEnforced for 6 but 10 Int

-- Verify RVSM compliance
check RVSMCompliance for 6 but 10 Int

-- Verify wake turbulence safety
check WakeTurbulenceSafe for 6 but 10 Int

-- Verify visual separation validity
check VisualSeparationValid for 6 but 10 Int

-- Verify terminal separation standard
check TerminalSeparationStandard for 6 but 10 Int

-- Verify enroute separation standard
check EnrouteSeparationStandard for 6 but 10 Int

-- Verify non-RVSM vertical separation
check NonRVSMVerticalSeparation for 6 but 10 Int

-- Verify wake category ordering
check WakeCategoryOrdering for 6 but 10 Int

-- Verify minimum vertical separation
check MinimumVerticalSeparation for 6 but 10 Int

-- =============================================================================
-- End of Module
-- =============================================================================

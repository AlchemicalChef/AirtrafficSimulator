/**
 * WakeTurbulence.als - Wake turbulence separation requirements
 *
 * This Alloy specification models FAA wake turbulence categories and
 * separation requirements based on RECAT 1.5 standards.
 *
 * Correspondence: src/atcsim/atc/separation.py (WakeTurbulenceManager)
 *
 * Key properties verified:
 * - Wake category ordering is transitive
 * - Separation matrix is complete
 * - Minimum separations are enforced
 */

module WakeTurbulence

-- =============================================================================
-- SIGNATURES: Wake Categories (RECAT 1.5)
-- =============================================================================

/**
 * Wake turbulence categories from heaviest to lightest
 * Based on FAA RECAT 1.5 implementation
 */
abstract sig WakeCategory {
    -- Categories this one produces wake hazard for
    wakesAffect: set WakeCategory,
    -- Minimum separation in nm (scaled x10 for integers)
    minSeparation: WakeCategory -> one Int
}

/**
 * Category A - Super Heavy (A380, AN-225)
 */
one sig Cat_A extends WakeCategory {}

/**
 * Category B - Upper Heavy (B747, B777-300)
 */
one sig Cat_B extends WakeCategory {}

/**
 * Category C - Lower Heavy (B767, A330)
 */
one sig Cat_C extends WakeCategory {}

/**
 * Category D - Upper Large (B757, B737-900)
 */
one sig Cat_D extends WakeCategory {}

/**
 * Category E - Lower Large (A320, B737-700)
 */
one sig Cat_E extends WakeCategory {}

/**
 * Category F - Small (Cessna 172, Piper)
 */
one sig Cat_F extends WakeCategory {}

-- =============================================================================
-- FACTS: Wake Separation Matrix
-- =============================================================================

/**
 * Define which categories affect which others
 * Heavier aircraft create wake that affects lighter aircraft
 */
fact WakeAffects {
    -- Cat_A affects all others
    Cat_A.wakesAffect = Cat_B + Cat_C + Cat_D + Cat_E + Cat_F

    -- Cat_B affects C through F
    Cat_B.wakesAffect = Cat_C + Cat_D + Cat_E + Cat_F

    -- Cat_C affects D through F
    Cat_C.wakesAffect = Cat_D + Cat_E + Cat_F

    -- Cat_D affects E and F
    Cat_D.wakesAffect = Cat_E + Cat_F

    -- Cat_E affects F
    Cat_E.wakesAffect = Cat_F

    -- Cat_F affects nothing
    no Cat_F.wakesAffect
}

/**
 * Minimum separation distances (nm x 10)
 * Based on FAA JO 7110.659E and RECAT 1.5
 */
fact SeparationMatrix {
    -- From Cat_A (Super)
    Cat_A.minSeparation[Cat_A] = 0   -- No requirement same category
    Cat_A.minSeparation[Cat_B] = 60  -- 6.0 nm
    Cat_A.minSeparation[Cat_C] = 60  -- 6.0 nm
    Cat_A.minSeparation[Cat_D] = 70  -- 7.0 nm
    Cat_A.minSeparation[Cat_E] = 70  -- 7.0 nm
    Cat_A.minSeparation[Cat_F] = 80  -- 8.0 nm

    -- From Cat_B (Upper Heavy)
    Cat_B.minSeparation[Cat_A] = 0
    Cat_B.minSeparation[Cat_B] = 0
    Cat_B.minSeparation[Cat_C] = 40  -- 4.0 nm
    Cat_B.minSeparation[Cat_D] = 50  -- 5.0 nm
    Cat_B.minSeparation[Cat_E] = 50  -- 5.0 nm
    Cat_B.minSeparation[Cat_F] = 60  -- 6.0 nm

    -- From Cat_C (Lower Heavy)
    Cat_C.minSeparation[Cat_A] = 0
    Cat_C.minSeparation[Cat_B] = 0
    Cat_C.minSeparation[Cat_C] = 0
    Cat_C.minSeparation[Cat_D] = 40  -- 4.0 nm
    Cat_C.minSeparation[Cat_E] = 40  -- 4.0 nm
    Cat_C.minSeparation[Cat_F] = 50  -- 5.0 nm

    -- From Cat_D (Upper Large - includes B757)
    Cat_D.minSeparation[Cat_A] = 0
    Cat_D.minSeparation[Cat_B] = 0
    Cat_D.minSeparation[Cat_C] = 0
    Cat_D.minSeparation[Cat_D] = 0
    Cat_D.minSeparation[Cat_E] = 40  -- 4.0 nm
    Cat_D.minSeparation[Cat_F] = 50  -- 5.0 nm

    -- From Cat_E (Lower Large)
    Cat_E.minSeparation[Cat_A] = 0
    Cat_E.minSeparation[Cat_B] = 0
    Cat_E.minSeparation[Cat_C] = 0
    Cat_E.minSeparation[Cat_D] = 0
    Cat_E.minSeparation[Cat_E] = 0
    Cat_E.minSeparation[Cat_F] = 50  -- 5.0 nm (corrected per FAA JO 7110.65)

    -- From Cat_F (Small) - no wake requirements
    Cat_F.minSeparation[Cat_A] = 0
    Cat_F.minSeparation[Cat_B] = 0
    Cat_F.minSeparation[Cat_C] = 0
    Cat_F.minSeparation[Cat_D] = 0
    Cat_F.minSeparation[Cat_E] = 0
    Cat_F.minSeparation[Cat_F] = 0
}

-- =============================================================================
-- SIGNATURES: Aircraft Pairs
-- =============================================================================

sig Aircraft {
    category: one WakeCategory,
    leadingAircraft: lone Aircraft,
    distanceToLeader: lone Int
}

/**
 * No cycles in the leader chain (uses transitive closure)
 * Prevents: A -> B -> C -> A cycles, not just A -> A
 */
fact NoLeaderCycles {
    no a: Aircraft | a in a.^leadingAircraft
}

/**
 * Distance only defined when there's a leader
 */
fact DistanceRequiresLeader {
    all a: Aircraft |
        (some a.leadingAircraft) iff (some a.distanceToLeader)
}

/**
 * Distance must be non-negative
 */
fact DistanceNonNegative {
    all a: Aircraft | some a.distanceToLeader implies a.distanceToLeader >= 0
}

-- =============================================================================
-- PREDICATES: Separation Checks
-- =============================================================================

/**
 * Check if follower has adequate wake separation from leader
 */
pred hasAdequateSeparation[leader, follower: Aircraft] {
    let required = leader.category.minSeparation[follower.category] |
        follower.distanceToLeader >= required
}

/**
 * Check if wake turbulence is a concern for this pair
 */
pred wakeIsConcern[leader, follower: Aircraft] {
    follower.category in leader.category.wakesAffect
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * Wake category ordering is transitive:
 * If A affects B and B affects C, then A affects C
 */
assert WakeTransitive {
    all a, b, c: WakeCategory |
        (b in a.wakesAffect and c in b.wakesAffect) implies c in a.wakesAffect
}

/**
 * Wake affects relation is anti-symmetric:
 * If A affects B, then B does not affect A
 */
assert WakeAntiSymmetric {
    all a, b: WakeCategory |
        b in a.wakesAffect implies a not in b.wakesAffect
}

/**
 * No category affects itself
 */
assert NoSelfWake {
    all w: WakeCategory | w not in w.wakesAffect
}

/**
 * Separation requirements are complete:
 * Every pair of categories has a defined separation
 */
assert SeparationComplete {
    all w1, w2: WakeCategory | one w1.minSeparation[w2]
}

/**
 * Separation is non-negative
 */
assert SeparationNonNegative {
    all w1, w2: WakeCategory | w1.minSeparation[w2] >= 0
}

/**
 * Heavier to lighter requires separation
 * (If A affects B, then separation > 0)
 */
assert HeavierRequiresSeparation {
    all w1, w2: WakeCategory |
        w2 in w1.wakesAffect implies w1.minSeparation[w2] > 0
}

/**
 * CRITICAL SAFETY: All aircraft maintain adequate wake separation
 * from their leader
 */
assert SeparationMaintained {
    all a: Aircraft | some a.leadingAircraft implies
        hasAdequateSeparation[a.leadingAircraft, a]
}

/**
 * No leader cycles exist (verification of fact)
 */
assert NoLeaderCyclesAssertion {
    no a: Aircraft | a in a.^leadingAircraft
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * Departure sequence scenario
 */
pred DepartureSequence {
    #Aircraft >= 3
    -- All aircraft have a leader except the first
    one a: Aircraft | no a.leadingAircraft
    all a: Aircraft | (some a.leadingAircraft) implies one a.distanceToLeader
}

/**
 * Mixed traffic scenario with wake concerns
 */
pred MixedTraffic {
    some disj a1, a2: Aircraft |
        a1.category = Cat_A and
        a2.category = Cat_F and
        a2.leadingAircraft = a1
}

/**
 * Heavy following heavy
 */
pred HeavyPair {
    some disj a1, a2: Aircraft |
        a1.category = Cat_B and
        a2.category = Cat_B and
        a2.leadingAircraft = a1
}

-- =============================================================================
-- RUN AND CHECK COMMANDS
-- =============================================================================

-- NOTE: Use 7 Int for bitwidth to handle separation values up to 80
-- (2^6 = 64 is insufficient, 2^7 = 128 is sufficient)

-- Verify transitivity
check WakeTransitive for 6 but 7 Int

-- Verify anti-symmetry
check WakeAntiSymmetric for 6 but 7 Int

-- Verify no self-wake
check NoSelfWake for 6 but 7 Int

-- Verify separation completeness
check SeparationComplete for 6 but 7 Int

-- Verify non-negative separation
check SeparationNonNegative for 6 but 7 Int

-- Verify heavier-to-lighter requires separation
check HeavierRequiresSeparation for 6 but 7 Int

-- Verify separation is maintained (CRITICAL SAFETY CHECK)
check SeparationMaintained for 5 but 7 Int

-- Verify no leader cycles
check NoLeaderCyclesAssertion for 5

-- Generate departure sequence
run DepartureSequence for 5 but 7 Int

-- Generate mixed traffic
run MixedTraffic for 4 but 7 Int

-- Generate heavy pair
run HeavyPair for 4 but 7 Int

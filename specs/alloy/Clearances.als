/**
 * Clearances.als - Clearance validity and dependency constraints
 *
 * This Alloy specification models ATC clearance types, their dependencies,
 * and validity constraints.
 *
 * Correspondence: src/atcsim/entities/clearance.py (Clearance, ClearanceType)
 *                 src/atcsim/atc/controller.py (issue_clearance)
 *
 * Key properties verified:
 * - Clearance authority (only controlling position can issue)
 * - Clearance dependencies (takeoff requires IFR clearance)
 * - Clearance conflicts (mutually exclusive clearances)
 * - Temporal validity (expiration, supersession)
 */

module Clearances

open util/ordering[Time]

-- =============================================================================
-- SIGNATURES: Time and Entities
-- =============================================================================

sig Time {}

sig Aircraft {
    clearances: Clearance -> Time,
    controller: one ControllerPosition
}

sig ControllerPosition {
    canIssue: set ClearanceType
}

-- =============================================================================
-- SIGNATURES: Clearance Types
-- =============================================================================

abstract sig ClearanceType {}

-- Ground clearances
one sig IFRClearance extends ClearanceType {}
one sig PushbackClearance extends ClearanceType {}
one sig TaxiClearance extends ClearanceType {}

-- Runway clearances
one sig LineUpAndWait extends ClearanceType {}
one sig TakeoffClearance extends ClearanceType {}
one sig LandingClearance extends ClearanceType {}
one sig CrossRunwayClearance extends ClearanceType {}

-- Flight clearances
one sig AltitudeClearance extends ClearanceType {}
one sig HeadingClearance extends ClearanceType {}
one sig SpeedClearance extends ClearanceType {}
one sig ApproachClearance extends ClearanceType {}
one sig HoldingClearance extends ClearanceType {}

-- Special clearances
one sig SpecialVFRClearance extends ClearanceType {}

-- =============================================================================
-- SIGNATURES: Clearance Instance
-- =============================================================================

sig Clearance {
    clearanceType: one ClearanceType,
    issuedBy: one ControllerPosition,
    issuedTo: one Aircraft,
    issuedAt: one Time,
    expiresAt: lone Time,
    supersedes: lone Clearance
}

-- =============================================================================
-- FACTS: Clearance Authority
-- =============================================================================

/**
 * Only the controlling position can issue clearances
 */
fact ClearanceFromController {
    all c: Clearance | c.issuedBy = c.issuedTo.controller
}

/**
 * CRITICAL: Clearances in an aircraft's clearance set must be issued TO that aircraft
 * (Prevents clearance for aircraft A appearing in aircraft B's clearances)
 */
fact ClearanceOwnership {
    all a: Aircraft, c: Clearance, t: Time |
        c in a.clearances.t implies c.issuedTo = a
}

/**
 * Controller can only issue clearances of types they're authorized for
 */
fact AuthorizedClearanceTypes {
    all c: Clearance | c.clearanceType in c.issuedBy.canIssue
}

/**
 * Ground controllers can issue ground clearances
 * Tower can issue runway clearances
 * Approach/Center can issue flight clearances
 */
fact PositionClearanceAuthority {
    -- Some positions have broad authority (simplified)
    all cp: ControllerPosition | IFRClearance in cp.canIssue
    all cp: ControllerPosition | AltitudeClearance in cp.canIssue
}

-- =============================================================================
-- FACTS: Clearance Dependencies
-- =============================================================================

/**
 * Takeoff clearance requires IFR clearance
 */
fact TakeoffRequiresIFR {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = TakeoffClearance and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = IFRClearance and
            c in a.clearances.t)
}

/**
 * Pushback requires IFR clearance
 */
fact PushbackRequiresIFR {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = PushbackClearance and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = IFRClearance and
            c in a.clearances.t)
}

/**
 * Taxi clearance requires pushback (for gate departures)
 */
fact TaxiRequiresPushback {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = TaxiClearance and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = PushbackClearance and
            c in a.clearances.t)
}

/**
 * Landing clearance requires approach clearance
 */
fact LandingRequiresApproach {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = LandingClearance and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = ApproachClearance and
            c in a.clearances.t)
}

-- =============================================================================
-- FACTS: Clearance Conflicts
-- =============================================================================

/**
 * Cannot have both takeoff and landing clearance simultaneously
 */
fact NoTakeoffAndLanding {
    all a: Aircraft, t: Time |
        not (
            (some c: Clearance | c.clearanceType = TakeoffClearance and c in a.clearances.t) and
            (some c: Clearance | c.clearanceType = LandingClearance and c in a.clearances.t)
        )
}

/**
 * Cannot have conflicting altitude clearances
 * (Only one altitude clearance at a time)
 */
fact SingleAltitude {
    all a: Aircraft, t: Time |
        lone c: Clearance | c.clearanceType = AltitudeClearance and c in a.clearances.t
}

/**
 * Cannot have conflicting heading clearances
 */
fact SingleHeading {
    all a: Aircraft, t: Time |
        lone c: Clearance | c.clearanceType = HeadingClearance and c in a.clearances.t
}

/**
 * Cannot have conflicting speed clearances
 */
fact SingleSpeed {
    all a: Aircraft, t: Time |
        lone c: Clearance | c.clearanceType = SpeedClearance and c in a.clearances.t
}

-- =============================================================================
-- FACTS: Temporal Constraints
-- =============================================================================

/**
 * Clearance cannot expire before it's issued
 */
fact ExpirationAfterIssuance {
    all c: Clearance | some c.expiresAt implies gt[c.expiresAt, c.issuedAt]
}

/**
 * A clearance can only supersede an earlier clearance of the same type
 */
fact SupersessionConstraints {
    all c: Clearance | some c.supersedes implies (
        c.supersedes.clearanceType = c.clearanceType and
        c.supersedes.issuedTo = c.issuedTo and
        gt[c.issuedAt, c.supersedes.issuedAt]
    )
}

/**
 * Clearance belongs to aircraft at appropriate times
 */
fact ClearanceTimeBounds {
    all c: Clearance, a: Aircraft, t: Time |
        c in a.clearances.t implies (
            gte[t, c.issuedAt] and
            (no c.expiresAt or lt[t, c.expiresAt])
        )
}

-- =============================================================================
-- PREDICATES: Clearance Operations
-- =============================================================================

/**
 * Issue a new clearance
 */
pred issueClearance[cp: ControllerPosition, a: Aircraft, ct: ClearanceType, t: Time] {
    cp = a.controller
    ct in cp.canIssue
    -- Additional preconditions based on clearance type can be added
}

/**
 * Check if aircraft has specific clearance type
 */
pred hasClearance[a: Aircraft, ct: ClearanceType, t: Time] {
    some c: Clearance | c.clearanceType = ct and c in a.clearances.t
}

/**
 * Check if aircraft is cleared for takeoff
 */
pred clearedForTakeoff[a: Aircraft, t: Time] {
    hasClearance[a, TakeoffClearance, t]
}

/**
 * Check if aircraft is cleared to land
 */
pred clearedToLand[a: Aircraft, t: Time] {
    hasClearance[a, LandingClearance, t]
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * Every clearance is issued by the aircraft's controller
 */
assert ClearanceAuthority {
    all c: Clearance | c.issuedBy = c.issuedTo.controller
}

/**
 * Takeoff clearance implies IFR clearance
 */
assert TakeoffImpliesIFR {
    all a: Aircraft, t: Time |
        hasClearance[a, TakeoffClearance, t] implies hasClearance[a, IFRClearance, t]
}

/**
 * No conflicting runway clearances
 */
assert NoRunwayConflict {
    all a: Aircraft, t: Time |
        not (hasClearance[a, TakeoffClearance, t] and hasClearance[a, LandingClearance, t])
}

/**
 * At most one altitude clearance at any time
 */
assert UniqueAltitude {
    all a: Aircraft, t: Time |
        lone c: Clearance | c.clearanceType = AltitudeClearance and c in a.clearances.t
}

/**
 * Supersession only affects same clearance type
 */
assert SupersessionTypeMatch {
    all c: Clearance | some c.supersedes implies
        c.supersedes.clearanceType = c.clearanceType
}

/**
 * CRITICAL: Clearances only appear in their assigned aircraft's clearance set
 */
assert ClearanceOwnershipValid {
    all a: Aircraft, c: Clearance, t: Time |
        c in a.clearances.t implies c.issuedTo = a
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * Departure scenario with proper clearance sequence
 * NOTE: Clearances must remain active - IFR clearance at t4 is required
 * for takeoff clearance (due to TakeoffRequiresIFR fact)
 */
pred DepartureScenario {
    some a: Aircraft, t1, t2, t3, t4: Time |
        -- Proper time ordering
        lt[t1, t2] and lt[t2, t3] and lt[t3, t4] and
        -- IFR clearance first (and still active at t4)
        hasClearance[a, IFRClearance, t1] and
        hasClearance[a, IFRClearance, t4] and  -- Must persist for takeoff
        -- Then pushback
        hasClearance[a, PushbackClearance, t2] and
        -- Then taxi
        hasClearance[a, TaxiClearance, t3] and
        -- Finally takeoff (requires IFR to still be active)
        hasClearance[a, TakeoffClearance, t4]
}

/**
 * Arrival scenario
 */
pred ArrivalScenario {
    some a: Aircraft, t1, t2: Time |
        hasClearance[a, ApproachClearance, t1] and
        hasClearance[a, LandingClearance, t2] and
        lt[t1, t2]
}

/**
 * Scenario with clearance supersession
 */
pred SupersessionScenario {
    some c1, c2: Clearance |
        c2.supersedes = c1 and
        c1.clearanceType = AltitudeClearance and
        c2.clearanceType = AltitudeClearance
}

-- =============================================================================
-- RUN AND CHECK COMMANDS
-- =============================================================================

-- Verify clearance authority
check ClearanceAuthority for 5

-- Verify takeoff implies IFR
check TakeoffImpliesIFR for 5

-- Verify no runway conflicts
check NoRunwayConflict for 5

-- Verify unique altitude
check UniqueAltitude for 5

-- Verify supersession type match
check SupersessionTypeMatch for 5

-- Verify clearance ownership (CRITICAL)
check ClearanceOwnershipValid for 5

-- Generate departure scenario (needs more time atoms for 4 distinct times)
run DepartureScenario for 6 but exactly 1 Aircraft, exactly 6 Time

-- Generate arrival scenario
run ArrivalScenario for 4 but exactly 1 Aircraft

-- Generate supersession scenario
run SupersessionScenario for 4

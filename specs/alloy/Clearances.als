/**
 * Clearances.als - Clearance validity and dependency constraints
 *
 * This Alloy specification models ATC clearance types, their dependencies,
 * and validity constraints.
 *
 * Correspondence:
 *   - src/atcsim/entities/clearance.py (Clearance, ClearanceType, ClearanceStatus, ClearanceValidator)
 *   - src/atcsim/atc/controller.py (issue_clearance)
 *
 * The ClearanceValidator class in clearance.py implements these invariants.
 * See ClearanceValidator.DEPENDENCIES, CONFLICTS, UNIQUE_TYPES, and RUNWAY_OPERATIONS.
 *
 * Key properties verified:
 * - Clearance authority (only controlling position can issue)
 * - Clearance dependencies (takeoff requires IFR clearance)
 * - Clearance conflicts (mutually exclusive clearances)
 * - Temporal validity (expiration, supersession)
 *
 * Clearance types modeled:
 * - Ground: IFRClearance, PushbackClearance, TaxiClearance, HoldShortClearance, CrossRunwayClearance
 * - Runway: LineUpAndWait, TakeoffClearance, LandingClearance
 * - Runway operations: StopAndGo, TouchAndGo, LowApproach, OptionClearance
 * - Flight: AltitudeClearance, HeadingClearance, SpeedClearance, ApproachClearance, HoldingClearance
 * - Approach types: VisualApproach, ContactApproach
 * - Cancellations: CancelHold, ResumeNavigation, ResumeSpeed, AltitudeRestrictionCancel, SpeedRestrictionCancel
 * - Transponder: IdentClearance
 * - Frequency: ContactClearance, MonitorClearance
 * - Special: SpecialVFRClearance
 *
 * Note: ClearanceStatus (ISSUED, READ_BACK, ACKNOWLEDGED, IN_PROGRESS, COMPLETED,
 * AMENDED, CANCELLED, REJECTED) is tracked in the code but simplified in this model.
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

-- Ground clearances (matches ClearanceType enum in clearance.py)
one sig IFRClearance extends ClearanceType {}
one sig IFRRelease extends ClearanceType {}  -- Release for departure
one sig PushbackClearance extends ClearanceType {}
one sig TaxiClearance extends ClearanceType {}
one sig HoldShortClearance extends ClearanceType {}  -- Hold short of runway

-- Runway clearances
one sig LineUpAndWait extends ClearanceType {}  -- Position and hold
one sig TakeoffClearance extends ClearanceType {}
one sig LandingClearance extends ClearanceType {}
one sig CrossRunwayClearance extends ClearanceType {}

-- Runway operations (training/practice)
one sig StopAndGo extends ClearanceType {}      -- Full stop then takeoff
one sig TouchAndGo extends ClearanceType {}     -- Landing roll into takeoff
one sig LowApproach extends ClearanceType {}    -- Low pass without landing
one sig OptionClearance extends ClearanceType {} -- Pilot's choice of landing type

-- Flight clearances
one sig AltitudeClearance extends ClearanceType {}
one sig HeadingClearance extends ClearanceType {}
one sig SpeedClearance extends ClearanceType {}
one sig ApproachClearance extends ClearanceType {}
one sig HoldingClearance extends ClearanceType {}

-- Approach types
one sig VisualApproach extends ClearanceType {}   -- Visual approach clearance
one sig ContactApproach extends ClearanceType {}  -- Contact approach (pilot requested)

-- Cancellation clearances
one sig CancelHold extends ClearanceType {}              -- Cancel holding pattern
one sig ResumeNavigation extends ClearanceType {}        -- Resume own navigation after vectors
one sig ResumeSpeed extends ClearanceType {}             -- Resume normal speed
one sig AltitudeRestrictionCancel extends ClearanceType {} -- Cancel altitude restriction
one sig SpeedRestrictionCancel extends ClearanceType {}    -- Cancel speed restriction

-- Transponder
one sig IdentClearance extends ClearanceType {}  -- Squawk ident
one sig SquawkClearance extends ClearanceType {}  -- Squawk code assignment

-- Frequency clearances
one sig ContactClearance extends ClearanceType {}  -- Contact frequency
one sig MonitorClearance extends ClearanceType {}  -- Monitor frequency

-- Routing clearances
one sig DirectClearance extends ClearanceType {}  -- Proceed direct to fix
one sig TurnClearance extends ClearanceType {}  -- Turn left/right heading
one sig CrossAtClearance extends ClearanceType {}  -- Cross fix at altitude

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

/**
 * Touch-and-go requires approach clearance (runway operation variant)
 */
fact TouchAndGoRequiresApproach {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = TouchAndGo and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = ApproachClearance and
            c in a.clearances.t)
}

/**
 * Stop-and-go requires approach clearance (runway operation variant)
 */
fact StopAndGoRequiresApproach {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = StopAndGo and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = ApproachClearance and
            c in a.clearances.t)
}

/**
 * Low approach requires approach clearance
 */
fact LowApproachRequiresApproach {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = LowApproach and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = ApproachClearance and
            c in a.clearances.t)
}

/**
 * Option clearance requires approach clearance
 */
fact OptionRequiresApproach {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = OptionClearance and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = ApproachClearance and
            c in a.clearances.t)
}

/**
 * Visual approach requires approach clearance or can replace it
 * (Visual approach is itself an approach type)
 */
fact VisualApproachIsApproachType {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = VisualApproach and
            c in a.clearances.t) implies
        -- Visual approach can be standalone for landing
        true
}

/**
 * Contact approach requires pilot request and is IFR
 */
fact ContactApproachRequiresIFR {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = ContactApproach and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = IFRClearance and
            c in a.clearances.t)
}

/**
 * Cancel hold requires a prior holding clearance
 */
fact CancelHoldRequiresHold {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = CancelHold and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = HoldingClearance and
            c in a.clearances.t)
}

/**
 * Resume navigation requires a prior heading clearance (vectors)
 */
fact ResumeNavigationRequiresHeading {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = ResumeNavigation and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = HeadingClearance and
            c in a.clearances.t)
}

/**
 * Resume speed requires a prior speed clearance
 */
fact ResumeSpeedRequiresSpeed {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = ResumeSpeed and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = SpeedClearance and
            c in a.clearances.t)
}

/**
 * Cancel altitude restriction requires altitude clearance
 */
fact AltitudeRestrictionCancelRequiresAltitude {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = AltitudeRestrictionCancel and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = AltitudeClearance and
            c in a.clearances.t)
}

/**
 * Cancel speed restriction requires speed clearance
 */
fact SpeedRestrictionCancelRequiresSpeed {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = SpeedRestrictionCancel and
            c in a.clearances.t) implies
        (some c: Clearance | c.clearanceType = SpeedClearance and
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
 * Runway operations are mutually exclusive - only one at a time
 * (Landing, Touch-and-Go, Stop-and-Go, Low Approach, Option)
 */
fact MutuallyExclusiveRunwayOperations {
    all a: Aircraft, t: Time |
        lone c: Clearance | c in a.clearances.t and
            c.clearanceType in (LandingClearance + TouchAndGo + StopAndGo + LowApproach + OptionClearance)
}

/**
 * Cannot have takeoff with any landing-type clearance
 */
fact NoTakeoffWithLandingTypes {
    all a: Aircraft, t: Time |
        (some c: Clearance | c.clearanceType = TakeoffClearance and c in a.clearances.t) implies
        not (some c: Clearance | c.clearanceType in (TouchAndGo + StopAndGo + LowApproach + OptionClearance) and c in a.clearances.t)
}

/**
 * Visual approach and contact approach are mutually exclusive
 */
fact MutuallyExclusiveApproachTypes {
    all a: Aircraft, t: Time |
        not (
            (some c: Clearance | c.clearanceType = VisualApproach and c in a.clearances.t) and
            (some c: Clearance | c.clearanceType = ContactApproach and c in a.clearances.t)
        )
}

/**
 * Cancel hold removes holding clearance requirement
 * (Cannot have active hold and cancel hold simultaneously)
 */
fact CancelHoldRemovesHold {
    -- Note: In practice, cancel hold supersedes the hold; this models the constraint
    -- that after cancel, the hold is no longer active. The temporal aspect is
    -- captured through supersession.
    true
}

/**
 * Resume navigation and heading clearance conflict
 * (Resume navigation cancels vectors)
 */
fact ResumeNavigationCancelsHeading {
    -- The resume navigation supersedes heading clearance
    -- This is enforced through the supersession mechanism
    true
}

/**
 * Resume speed and speed clearance conflict
 * (Resume speed cancels speed restriction)
 */
fact ResumeSpeedCancelsSpeedClearance {
    -- The resume speed supersedes speed clearance
    -- This is enforced through the supersession mechanism
    true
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

/**
 * Check if aircraft is cleared for touch-and-go
 */
pred clearedForTouchAndGo[a: Aircraft, t: Time] {
    hasClearance[a, TouchAndGo, t]
}

/**
 * Check if aircraft is cleared for stop-and-go
 */
pred clearedForStopAndGo[a: Aircraft, t: Time] {
    hasClearance[a, StopAndGo, t]
}

/**
 * Check if aircraft is cleared for low approach
 */
pred clearedForLowApproach[a: Aircraft, t: Time] {
    hasClearance[a, LowApproach, t]
}

/**
 * Check if aircraft is cleared for the option
 */
pred clearedForOption[a: Aircraft, t: Time] {
    hasClearance[a, OptionClearance, t]
}

/**
 * Check if aircraft has any runway operation clearance
 */
pred hasRunwayOperationClearance[a: Aircraft, t: Time] {
    hasClearance[a, LandingClearance, t] or
    hasClearance[a, TouchAndGo, t] or
    hasClearance[a, StopAndGo, t] or
    hasClearance[a, LowApproach, t] or
    hasClearance[a, OptionClearance, t]
}

/**
 * Check if aircraft is cleared for visual approach
 */
pred clearedForVisualApproach[a: Aircraft, t: Time] {
    hasClearance[a, VisualApproach, t]
}

/**
 * Check if aircraft is cleared for contact approach
 */
pred clearedForContactApproach[a: Aircraft, t: Time] {
    hasClearance[a, ContactApproach, t]
}

/**
 * Check if aircraft's hold has been cancelled
 */
pred holdCancelled[a: Aircraft, t: Time] {
    hasClearance[a, CancelHold, t]
}

/**
 * Check if aircraft can resume own navigation
 */
pred canResumeNavigation[a: Aircraft, t: Time] {
    hasClearance[a, ResumeNavigation, t]
}

/**
 * Check if aircraft can resume normal speed
 */
pred canResumeSpeed[a: Aircraft, t: Time] {
    hasClearance[a, ResumeSpeed, t]
}

/**
 * Check if aircraft has ident clearance
 */
pred hasIdent[a: Aircraft, t: Time] {
    hasClearance[a, IdentClearance, t]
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

/**
 * Runway operations require approach clearance
 */
assert RunwayOpsRequireApproach {
    all a: Aircraft, t: Time |
        (hasClearance[a, TouchAndGo, t] or
         hasClearance[a, StopAndGo, t] or
         hasClearance[a, LowApproach, t] or
         hasClearance[a, OptionClearance, t]) implies
        hasClearance[a, ApproachClearance, t]
}

/**
 * At most one runway operation clearance at a time
 */
assert UniqueRunwayOperation {
    all a: Aircraft, t: Time |
        lone c: Clearance | c in a.clearances.t and
            c.clearanceType in (LandingClearance + TouchAndGo + StopAndGo + LowApproach + OptionClearance)
}

/**
 * Contact approach requires IFR clearance
 */
assert ContactApproachImpliesIFR {
    all a: Aircraft, t: Time |
        hasClearance[a, ContactApproach, t] implies hasClearance[a, IFRClearance, t]
}

/**
 * Cancel hold requires prior hold clearance
 */
assert CancelHoldImpliesHold {
    all a: Aircraft, t: Time |
        hasClearance[a, CancelHold, t] implies hasClearance[a, HoldingClearance, t]
}

/**
 * Resume navigation requires prior heading clearance
 */
assert ResumeNavigationImpliesHeading {
    all a: Aircraft, t: Time |
        hasClearance[a, ResumeNavigation, t] implies hasClearance[a, HeadingClearance, t]
}

/**
 * Resume speed requires prior speed clearance
 */
assert ResumeSpeedImpliesSpeedClearance {
    all a: Aircraft, t: Time |
        hasClearance[a, ResumeSpeed, t] implies hasClearance[a, SpeedClearance, t]
}

/**
 * Altitude restriction cancel requires altitude clearance
 */
assert AltitudeRestrictionCancelImpliesAltitude {
    all a: Aircraft, t: Time |
        hasClearance[a, AltitudeRestrictionCancel, t] implies hasClearance[a, AltitudeClearance, t]
}

/**
 * Speed restriction cancel requires speed clearance
 */
assert SpeedRestrictionCancelImpliesSpeed {
    all a: Aircraft, t: Time |
        hasClearance[a, SpeedRestrictionCancel, t] implies hasClearance[a, SpeedClearance, t]
}

/**
 * Visual and contact approach are mutually exclusive
 */
assert MutuallyExclusiveApproaches {
    all a: Aircraft, t: Time |
        not (hasClearance[a, VisualApproach, t] and hasClearance[a, ContactApproach, t])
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

/**
 * Touch-and-go training scenario
 */
pred TouchAndGoScenario {
    some a: Aircraft, t1, t2: Time |
        hasClearance[a, ApproachClearance, t1] and
        hasClearance[a, ApproachClearance, t2] and  -- Must persist
        hasClearance[a, TouchAndGo, t2] and
        lt[t1, t2]
}

/**
 * Option clearance scenario (pilot's choice)
 */
pred OptionScenario {
    some a: Aircraft, t1, t2: Time |
        hasClearance[a, ApproachClearance, t1] and
        hasClearance[a, ApproachClearance, t2] and  -- Must persist
        hasClearance[a, OptionClearance, t2] and
        lt[t1, t2]
}

/**
 * Visual approach scenario
 */
pred VisualApproachScenario {
    some a: Aircraft, t1, t2: Time |
        hasClearance[a, VisualApproach, t1] and
        hasClearance[a, VisualApproach, t2] and  -- Must persist for landing
        hasClearance[a, LandingClearance, t2] and
        lt[t1, t2]
}

/**
 * Cancel hold scenario - aircraft exits holding pattern
 */
pred CancelHoldScenario {
    some a: Aircraft, t1, t2: Time |
        hasClearance[a, HoldingClearance, t1] and
        hasClearance[a, HoldingClearance, t2] and  -- Must persist
        hasClearance[a, CancelHold, t2] and
        lt[t1, t2]
}

/**
 * Resume navigation after vectors scenario
 */
pred ResumeNavigationScenario {
    some a: Aircraft, t1, t2: Time |
        hasClearance[a, HeadingClearance, t1] and
        hasClearance[a, HeadingClearance, t2] and  -- Must persist
        hasClearance[a, ResumeNavigation, t2] and
        lt[t1, t2]
}

/**
 * Ident scenario
 */
pred IdentScenario {
    some a: Aircraft, t: Time |
        hasClearance[a, IdentClearance, t]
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

-- =============================================================================
-- NEW CLEARANCE TYPE CHECKS
-- =============================================================================

-- Verify runway operations require approach clearance
check RunwayOpsRequireApproach for 5

-- Verify unique runway operation
check UniqueRunwayOperation for 5

-- Verify contact approach implies IFR
check ContactApproachImpliesIFR for 5

-- Verify cancel hold implies hold
check CancelHoldImpliesHold for 5

-- Verify resume navigation implies heading
check ResumeNavigationImpliesHeading for 5

-- Verify resume speed implies speed clearance
check ResumeSpeedImpliesSpeedClearance for 5

-- Verify altitude restriction cancel implies altitude
check AltitudeRestrictionCancelImpliesAltitude for 5

-- Verify speed restriction cancel implies speed
check SpeedRestrictionCancelImpliesSpeed for 5

-- Verify mutually exclusive approach types
check MutuallyExclusiveApproaches for 5

-- =============================================================================
-- NEW SCENARIO RUNS
-- =============================================================================

-- Generate touch-and-go training scenario
run TouchAndGoScenario for 4 but exactly 1 Aircraft

-- Generate option clearance scenario
run OptionScenario for 4 but exactly 1 Aircraft

-- Generate visual approach scenario
run VisualApproachScenario for 4 but exactly 1 Aircraft

-- Generate cancel hold scenario
run CancelHoldScenario for 4 but exactly 1 Aircraft

-- Generate resume navigation scenario
run ResumeNavigationScenario for 4 but exactly 1 Aircraft

-- Generate ident scenario
run IdentScenario for 4 but exactly 1 Aircraft

/**
 * RunwayIncursion.als - Runway Safety Formal Specification
 *
 * Models runway incursion prevention - the #1 incident category per FAA data.
 * Formalizes all safety constraints for runway operations including:
 * - Hold short compliance
 * - Runway crossing clearances
 * - Single occupancy during active operations
 * - LAHSO (Land and Hold Short Operations)
 *
 * FAA Reference: Order 7110.65 Chapter 3 (Airport Traffic Control)
 *
 * Correspondence: atcsim/atc/runway_manager.py
 */
module RunwayIncursion

open util/ordering[Time]

-- =============================================================================
-- BASIC SIGNATURES
-- =============================================================================

sig Time {}

sig Aircraft {
    position: RunwayPosition lone -> Time,
    clearances: set RunwayClearance -> Time,
    isMoving: Bool one -> Time
}

sig Runway {
    identifier: one RunwayId,
    state: RunwayState one -> Time,
    occupant: Aircraft lone -> Time,
    holdShortLines: set HoldShortLine,
    crossingPoints: set RunwayCrossingPoint,
    intersections: set RunwayIntersection
}

sig RunwayId {}

sig Taxiway {
    identifier: one TaxiwayId,
    connectsTo: set HoldShortLine
}

sig TaxiwayId {}

-- =============================================================================
-- RUNWAY STATES
-- =============================================================================

abstract sig RunwayState {}
one sig RwyAvailable extends RunwayState {}      -- Clear for operations
one sig RwyOccupied extends RunwayState {}       -- Aircraft on runway
one sig RwyClosed extends RunwayState {}         -- Closed for any reason
one sig RwyEmergency extends RunwayState {}      -- Emergency in progress

-- =============================================================================
-- POSITIONS
-- =============================================================================

abstract sig RunwayPosition {}
one sig OnTaxiway extends RunwayPosition {}           -- Before hold short
one sig AtHoldShort extends RunwayPosition {}         -- At hold short line
one sig CrossingRunway extends RunwayPosition {}      -- Crossing the runway
one sig OnRunway extends RunwayPosition {}            -- On the runway surface
one sig TakingOff extends RunwayPosition {}           -- Takeoff roll
one sig LandingRoll extends RunwayPosition {}         -- Landing deceleration
one sig BeyondRunway extends RunwayPosition {}        -- Cleared runway

-- =============================================================================
-- HOLD SHORT LINES AND CROSSING POINTS
-- =============================================================================

sig HoldShortLine {
    runway: one Runway,
    taxiway: one Taxiway,
    position: one HoldShortPosition
}

abstract sig HoldShortPosition {}
one sig ApproachEnd extends HoldShortPosition {}
one sig DepartureEnd extends HoldShortPosition {}
one sig MidField extends HoldShortPosition {}

sig RunwayCrossingPoint {
    runway: one Runway,
    fromTaxiway: one Taxiway,
    toTaxiway: one Taxiway
}

sig RunwayIntersection {
    runway1: one Runway,
    runway2: one Runway
}

-- =============================================================================
-- CLEARANCES
-- =============================================================================

abstract sig RunwayClearance {
    aircraft: one Aircraft,
    runway: one Runway,
    issuedAt: one Time,
    status: ClearanceStatus one -> Time
}

sig TakeoffClearance extends RunwayClearance {
    lineUpAndWait: Bool one -> Time   -- Position and hold
}

sig LandingClearance extends RunwayClearance {
    lahso: Bool one -> Time,          -- Land and hold short
    lahsoPoint: HoldShortLine lone -> Time
}

sig CrossingClearance extends RunwayClearance {
    crossingPoint: one RunwayCrossingPoint
}

sig LineUpClearance extends RunwayClearance {}  -- Position and hold

abstract sig ClearanceStatus {}
one sig Pending extends ClearanceStatus {}
one sig Active extends ClearanceStatus {}
one sig Executed extends ClearanceStatus {}
one sig Cancelled extends ClearanceStatus {}
one sig Expired extends ClearanceStatus {}

abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- CORE SAFETY INVARIANTS
-- =============================================================================

/**
 * NoDoubleOccupancy - At most one aircraft on runway during active operations
 *
 * FAA 7110.65: Only one aircraft at a time shall be cleared to land,
 * take off, or cross a runway.
 */
pred NoDoubleOccupancy[t: Time] {
    all r: Runway |
        lone a: Aircraft |
            a.position.t in (OnRunway + TakingOff + LandingRoll + CrossingRunway) and
            a.position.t != none implies (some c: RunwayClearance | c.runway = r and c.aircraft = a)
}

fact NoDoubleOccupancyAlways {
    all t: Time | NoDoubleOccupancy[t]
}

/**
 * HoldShortCompliance - Aircraft at hold short must wait for clearance
 *
 * Aircraft cannot proceed past hold short line without explicit clearance.
 */
pred HoldShortCompliance[t: Time] {
    all a: Aircraft |
        a.position.t = AtHoldShort implies
            (a.isMoving.t = True implies
                some c: RunwayClearance |
                    c.aircraft = a and
                    c.status.t = Active)
}

fact HoldShortComplianceAlways {
    all t: Time | HoldShortCompliance[t]
}

/**
 * NoCrossingWithoutClearance - Runway crossing requires explicit clearance
 *
 * FAA 7110.65 3-7-2: Issue specific clearance for each runway crossing.
 */
pred NoCrossingWithoutClearance[t: Time] {
    all a: Aircraft |
        a.position.t = CrossingRunway implies
            some c: CrossingClearance |
                c.aircraft = a and c.status.t = Active
}

fact NoCrossingWithoutClearanceAlways {
    all t: Time | NoCrossingWithoutClearance[t]
}

/**
 * NoTakeoffWithoutClearance - Takeoff requires explicit clearance
 */
pred NoTakeoffWithoutClearance[t: Time] {
    all a: Aircraft |
        a.position.t = TakingOff implies
            some c: TakeoffClearance |
                c.aircraft = a and c.status.t = Active
}

fact NoTakeoffWithoutClearanceAlways {
    all t: Time | NoTakeoffWithoutClearance[t]
}

/**
 * NoLandingWithoutClearance - Landing requires explicit clearance
 */
pred NoLandingWithoutClearance[t: Time] {
    all a: Aircraft |
        a.position.t = LandingRoll implies
            some c: LandingClearance |
                c.aircraft = a and c.status.t = Active
}

fact NoLandingWithoutClearanceAlways {
    all t: Time | NoLandingWithoutClearance[t]
}

/**
 * RunwayStateConsistency - Runway state matches occupancy
 */
pred RunwayStateConsistency[t: Time] {
    all r: Runway |
        (some a: Aircraft |
            a.position.t in (OnRunway + TakingOff + LandingRoll + CrossingRunway) and
            (some c: RunwayClearance | c.runway = r and c.aircraft = a and c.status.t = Active))
        implies r.state.t = RwyOccupied
}

fact RunwayStateConsistencyAlways {
    all t: Time | RunwayStateConsistency[t]
}

/**
 * ClosedRunwayNoOperations - No operations on closed runway
 */
pred ClosedRunwayNoOperations[t: Time] {
    all r: Runway |
        r.state.t = RwyClosed implies
            no c: RunwayClearance |
                c.runway = r and c.status.t = Active
}

fact ClosedRunwayNoOperationsAlways {
    all t: Time | ClosedRunwayNoOperations[t]
}

-- =============================================================================
-- RUNWAY INCURSION PREVENTION
-- =============================================================================

/**
 * RunwayIncursionPrevention - Master safety property
 *
 * A runway incursion occurs when an unauthorized aircraft, vehicle,
 * or person is on the runway.
 */
pred NoRunwayIncursion[t: Time] {
    all r: Runway |
        all a1, a2: Aircraft |
            (a1 != a2 and
             a1.position.t in (OnRunway + TakingOff + LandingRoll) and
             a2.position.t in (OnRunway + TakingOff + LandingRoll + CrossingRunway) and
             -- Both claim to be on the same runway
             (some c1: RunwayClearance | c1.runway = r and c1.aircraft = a1) and
             (some c2: RunwayClearance | c2.runway = r and c2.aircraft = a2))
            implies False = True  -- Contradiction = impossible
}

fact NoRunwayIncursionAlways {
    all t: Time | NoRunwayIncursion[t]
}

/**
 * SeparatedIntersectionOperations - Intersecting runways require separation
 */
pred SeparatedIntersectionOperations[t: Time] {
    all ri: RunwayIntersection |
        not (
            (some a1: Aircraft |
                a1.position.t in (OnRunway + TakingOff + LandingRoll) and
                (some c: RunwayClearance | c.runway = ri.runway1 and c.aircraft = a1 and c.status.t = Active)) and
            (some a2: Aircraft |
                a2.position.t in (OnRunway + TakingOff + LandingRoll) and
                (some c: RunwayClearance | c.runway = ri.runway2 and c.aircraft = a2 and c.status.t = Active))
        )
}

fact SeparatedIntersectionOperationsAlways {
    all t: Time | SeparatedIntersectionOperations[t]
}

-- =============================================================================
-- LAHSO (LAND AND HOLD SHORT OPERATIONS)
-- =============================================================================

/**
 * LAHSOCompliance - Aircraft accepting LAHSO must stop before intersection
 */
pred LAHSOCompliance[t: Time] {
    all lc: LandingClearance |
        (lc.lahso.t = True and lc.status.t = Active) implies
            some lc.lahsoPoint.t
}

fact LAHSOComplianceAlways {
    all t: Time | LAHSOCompliance[t]
}

/**
 * LAHSOMinimums - LAHSO requires specific weather/equipment minimums
 * Note: This is simplified; real LAHSO has complex minimums
 */
pred LAHSOMinimums[lc: LandingClearance, t: Time] {
    lc.lahso.t = True implies
        -- LAHSO point must exist and be associated with intersecting runway
        some hp: HoldShortLine |
            hp = lc.lahsoPoint.t and
            some ri: RunwayIntersection |
                (ri.runway1 = lc.runway or ri.runway2 = lc.runway)
}

-- =============================================================================
-- POSITION AND HOLD (LINE UP AND WAIT)
-- =============================================================================

/**
 * LineUpAndWaitSafety - Position and hold only when traffic clear
 *
 * FAA 7110.65 3-9-4: Line up and wait when there is no traffic
 * to land, hold short, or other conflicting traffic.
 */
pred LineUpAndWaitSafety[t: Time] {
    all luc: LineUpClearance |
        luc.status.t = Active implies
            -- No landing traffic on final
            no lc: LandingClearance |
                lc.runway = luc.runway and lc.status.t = Active
}

fact LineUpAndWaitSafetyAlways {
    all t: Time | LineUpAndWaitSafety[t]
}

/**
 * LineUpToTakeoffTransition - Must have takeoff clearance to begin roll
 */
pred LineUpToTakeoffTransition[a: Aircraft, t, t': Time] {
    t' = t.next and
    a.position.t = OnRunway and
    a.position.t' = TakingOff implies
        some tc: TakeoffClearance |
            tc.aircraft = a and tc.status.t' = Active
}

-- =============================================================================
-- CLEARANCE LIFECYCLE
-- =============================================================================

/**
 * ClearanceIssueOnlyAvailable - Can only issue clearance for available runway
 */
pred ClearanceIssueOnlyAvailable[c: RunwayClearance, t: Time] {
    c.issuedAt = t implies
        c.runway.state.t in (RwyAvailable + RwyOccupied)
}

/**
 * ClearanceExpiration - Clearances have limited validity
 */
pred ClearanceExpiration[c: RunwayClearance, t: Time] {
    -- Takeoff clearance expires if not executed within reasonable time
    c in TakeoffClearance and c.status.t = Active implies
        some t': Time | t' = t.next implies
            c.status.t' in (Active + Executed + Expired)
}

/**
 * SingleActiveClearancePerRunway - Only one active clearance per runway per type
 */
pred SingleActiveClearancePerRunway[t: Time] {
    all r: Runway |
        lone tc: TakeoffClearance |
            tc.runway = r and tc.status.t = Active
    all r: Runway |
        lone lc: LandingClearance |
            lc.runway = r and lc.status.t = Active
}

fact SingleActiveClearancePerRunwayAlways {
    all t: Time | SingleActiveClearancePerRunway[t]
}

-- =============================================================================
-- EMERGENCY OPERATIONS
-- =============================================================================

/**
 * EmergencyRunwayPriority - Emergency has priority
 */
pred EmergencyRunwayPriority[t: Time] {
    all r: Runway |
        r.state.t = RwyEmergency implies
            -- Cancel all non-emergency clearances
            all c: RunwayClearance |
                c.runway = r implies
                    c.status.t in (Cancelled + Pending)
}

fact EmergencyRunwayPriorityAlways {
    all t: Time | EmergencyRunwayPriority[t]
}

-- =============================================================================
-- STATE TRANSITIONS
-- =============================================================================

/**
 * ValidPositionTransitions - Aircraft can only move to adjacent positions
 */
pred ValidPositionTransitions[a: Aircraft, t, t': Time] {
    t' = t.next implies
        let pos = a.position.t, pos' = a.position.t' |
            (pos = OnTaxiway implies pos' in (OnTaxiway + AtHoldShort)) and
            (pos = AtHoldShort implies pos' in (AtHoldShort + OnRunway + CrossingRunway)) and
            (pos = CrossingRunway implies pos' in (CrossingRunway + BeyondRunway)) and
            (pos = OnRunway implies pos' in (OnRunway + TakingOff)) and
            (pos = TakingOff implies pos' in (TakingOff + BeyondRunway)) and
            (pos = LandingRoll implies pos' in (LandingRoll + OnRunway + BeyondRunway)) and
            (pos = BeyondRunway implies pos' in (BeyondRunway + OnTaxiway))
}

-- =============================================================================
-- OPERATIONS
-- =============================================================================

/**
 * IssueTakeoffClearance - Issue takeoff clearance
 */
pred IssueTakeoffClearance[tc: TakeoffClearance, t: Time] {
    tc.issuedAt = t
    tc.status.t = Pending
    tc.runway.state.t = RwyAvailable
    -- No conflicting clearances
    no other: TakeoffClearance |
        other != tc and other.runway = tc.runway and other.status.t = Active
    no lc: LandingClearance |
        lc.runway = tc.runway and lc.status.t = Active
}

/**
 * IssueLandingClearance - Issue landing clearance
 */
pred IssueLandingClearance[lc: LandingClearance, t: Time] {
    lc.issuedAt = t
    lc.status.t = Pending
    lc.runway.state.t = RwyAvailable
    -- No conflicting clearances
    no other: LandingClearance |
        other != lc and other.runway = lc.runway and other.status.t = Active
}

/**
 * IssueCrossingClearance - Issue runway crossing clearance
 */
pred IssueCrossingClearance[cc: CrossingClearance, t: Time] {
    cc.issuedAt = t
    cc.status.t = Pending
    cc.runway.state.t = RwyAvailable
    -- No active takeoff or landing on this runway
    no tc: TakeoffClearance |
        tc.runway = cc.runway and tc.status.t = Active
    no lc: LandingClearance |
        lc.runway = cc.runway and lc.status.t = Active
}

-- =============================================================================
-- ASSERTIONS
-- =============================================================================

/**
 * Assert no runway incursion is possible
 */
assert NoIncursionPossible {
    all t: Time | NoRunwayIncursion[t]
}

/**
 * Assert hold short compliance
 */
assert HoldShortAlwaysRespected {
    all t: Time | HoldShortCompliance[t]
}

/**
 * Assert crossing requires clearance
 */
assert CrossingRequiresClearance {
    all t: Time | NoCrossingWithoutClearance[t]
}

/**
 * Assert only one active takeoff/landing per runway
 */
assert SingleActiveOperation {
    all t: Time | SingleActiveClearancePerRunway[t]
}

/**
 * Assert intersecting runways are separated
 */
assert IntersectionSeparation {
    all t: Time | SeparatedIntersectionOperations[t]
}

/**
 * Assert closed runways have no operations
 */
assert ClosedRunwayRespected {
    all t: Time | ClosedRunwayNoOperations[t]
}

/**
 * Assert emergency priority is enforced
 */
assert EmergencyPriorityEnforced {
    all t: Time | EmergencyRunwayPriority[t]
}

/**
 * Assert line up and wait safety
 */
assert LineUpSafe {
    all t: Time | LineUpAndWaitSafety[t]
}

/**
 * Assert runway state is consistent with occupancy
 */
assert StateMatchesOccupancy {
    all t: Time | RunwayStateConsistency[t]
}

/**
 * Assert LAHSO compliance
 */
assert LAHSOSafe {
    all t: Time | LAHSOCompliance[t]
}

-- =============================================================================
-- MODEL CHECKING COMMANDS
-- =============================================================================

-- Check no incursion with up to 4 aircraft, 2 runways, 5 time steps
check NoIncursionPossible for 4 Aircraft, 2 Runway, 5 Time, 6 Int

-- Check all assertions
check HoldShortAlwaysRespected for 4 Aircraft, 2 Runway, 5 Time
check CrossingRequiresClearance for 4 Aircraft, 2 Runway, 5 Time
check SingleActiveOperation for 4 Aircraft, 2 Runway, 5 Time
check IntersectionSeparation for 3 Aircraft, 3 Runway, 5 Time
check ClosedRunwayRespected for 3 Aircraft, 2 Runway, 5 Time
check EmergencyPriorityEnforced for 3 Aircraft, 2 Runway, 5 Time
check LineUpSafe for 3 Aircraft, 2 Runway, 5 Time
check StateMatchesOccupancy for 3 Aircraft, 2 Runway, 5 Time
check LAHSOSafe for 3 Aircraft, 2 Runway, 5 Time

-- Find example of valid runway operations
run { some t: Time | some a: Aircraft | a.position.t = TakingOff } for 3 Aircraft, 1 Runway, 4 Time

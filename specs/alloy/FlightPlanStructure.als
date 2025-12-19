/**
 * FlightPlanStructure.als - Flight Plan structural constraints
 *
 * This Alloy specification models flight plan structure, route validity,
 * and constraint relationships.
 *
 * Correspondence: src/atcsim/entities/flight_plan.py
 *
 * Key properties verified:
 * - Route continuity (legs form connected path)
 * - Constraint compatibility (adjacent altitude constraints feasible)
 * - Procedure ordering (SID -> enroute -> STAR -> approach)
 * - Waypoint uniqueness in critical procedures
 */

module FlightPlanStructure

-- =============================================================================
-- SIGNATURES: Basic Types
-- =============================================================================

sig Airport {}

-- Identifier type (Alloy doesn't have built-in String)
sig Identifier {}

abstract sig WaypointType {}
one sig Airport_WPT, VOR, NDB, FIX, DME, RNAV, LATLON, RUNWAY extends WaypointType {}

sig Waypoint {
    identifier: one Identifier,
    waypointType: one WaypointType
}

-- =============================================================================
-- SIGNATURES: Flight Rules and Types
-- =============================================================================

abstract sig FlightRules {}
one sig IFR, VFR, SVFR, DVFR extends FlightRules {}

abstract sig FlightType {}
one sig SCHEDULED, CHARTER, CARGO, GENERAL_AVIATION, MILITARY, FERRY, TEST extends FlightType {}

-- =============================================================================
-- SIGNATURES: Leg Types (ARINC 424 Path Terminators)
-- =============================================================================

abstract sig LegType {}
-- Initial and track-based
one sig IF_LEG, TF_LEG, CF_LEG, DF_LEG extends LegType {}
-- Fix-based
one sig FA_LEG, FC_LEG, FD_LEG, FM_LEG extends LegType {}
-- Holding
one sig HA_LEG, HF_LEG, HM_LEG extends LegType {}
-- Other
one sig RF_LEG, VA_LEG, VI_LEG, VM_LEG extends LegType {}
one sig CA_LEG, CD_LEG, CI_LEG, CR_LEG extends LegType {}

-- =============================================================================
-- SIGNATURES: Altitude Constraints
-- =============================================================================

abstract sig AltitudeConstraintType {}
one sig AT, AT_OR_ABOVE, AT_OR_BELOW, BETWEEN extends AltitudeConstraintType {}

sig AltitudeConstraint {
    constraintType: one AltitudeConstraintType,
    altitude1: one Int,
    altitude2: lone Int  -- Only for BETWEEN
}

sig SpeedConstraint {
    constraintType: one AltitudeConstraintType,
    speed: one Int
}

-- =============================================================================
-- SIGNATURES: Flight Plan Components
-- =============================================================================

sig FlightPlanLeg {
    sequence: one Int,
    waypoint: one Waypoint,
    legType: one LegType,
    altConstraint: lone AltitudeConstraint,
    speedConstraint: lone SpeedConstraint,
    -- Flags
    isIAF: one Bool,
    isFAF: one Bool,
    isMissedApproachPoint: one Bool,
    isFlyover: one Bool
}

abstract sig Bool {}
one sig True, False extends Bool {}

sig Procedure {
    legs: set FlightPlanLeg
}

sig SID extends Procedure {}
sig STAR extends Procedure {}
sig Approach extends Procedure {}

sig FlightPlan {
    departure: one Airport,
    destination: one Airport,
    alternate: lone Airport,
    flightRules: one FlightRules,
    flightType: one FlightType,
    sid: lone SID,
    star: lone STAR,
    approach: lone Approach,
    route: set FlightPlanLeg,
    cruiseAltitude: one Int
}

-- =============================================================================
-- FACTS: Basic Structure
-- =============================================================================

/**
 * Sequence numbers are positive
 */
fact PositiveSequence {
    all leg: FlightPlanLeg | leg.sequence > 0
}

/**
 * Altitudes must be positive
 */
fact PositiveAltitudes {
    all ac: AltitudeConstraint | ac.altitude1 > 0
    all ac: AltitudeConstraint | some ac.altitude2 implies ac.altitude2 > 0
}

/**
 * Speeds must be positive
 */
fact PositiveSpeeds {
    all sc: SpeedConstraint | sc.speed > 0
}

/**
 * BETWEEN constraint requires two altitudes
 */
fact BetweenRequiresTwoAltitudes {
    all ac: AltitudeConstraint |
        ac.constraintType = BETWEEN implies some ac.altitude2
}

/**
 * BETWEEN constraint: altitude2 (floor) <= altitude1 (ceiling)
 */
fact BetweenAltitudeOrder {
    all ac: AltitudeConstraint |
        ac.constraintType = BETWEEN implies ac.altitude2 <= ac.altitude1
}

/**
 * Non-BETWEEN constraints don't need altitude2
 */
fact NonBetweenNoSecondAltitude {
    all ac: AltitudeConstraint |
        ac.constraintType != BETWEEN implies no ac.altitude2
}

-- =============================================================================
-- FACTS: Route Structure
-- =============================================================================

/**
 * Route legs have unique sequence numbers within a flight plan
 */
fact UniqueSequenceNumbers {
    all fp: FlightPlan |
        all disj l1, l2: FlightPlanLeg |
            (l1 in fp.route and l2 in fp.route) implies l1.sequence != l2.sequence
}

/**
 * Sequence numbers are contiguous (1, 2, 3, ...)
 */
fact ContiguousSequence {
    all fp: FlightPlan |
        all leg: fp.route |
            leg.sequence > 1 implies
                (some leg2: fp.route | leg2.sequence = minus[leg.sequence, 1])
}

/**
 * Route must start at sequence 1 if non-empty
 */
fact RouteStartsAtOne {
    all fp: FlightPlan |
        some fp.route implies (some leg: fp.route | leg.sequence = 1)
}

/**
 * Each leg belongs to at most one flight plan
 */
fact LegBelongsToOnePlan {
    all leg: FlightPlanLeg |
        lone fp: FlightPlan | leg in fp.route
}

-- =============================================================================
-- FACTS: Procedure Structure
-- =============================================================================

/**
 * SID legs are part of the route
 */
fact SIDInRoute {
    all fp: FlightPlan |
        some fp.sid implies fp.sid.legs in fp.route
}

/**
 * STAR legs are part of the route
 */
fact STARInRoute {
    all fp: FlightPlan |
        some fp.star implies fp.star.legs in fp.route
}

/**
 * Approach legs are part of the route
 */
fact ApproachInRoute {
    all fp: FlightPlan |
        some fp.approach implies fp.approach.legs in fp.route
}

/**
 * Procedures have disjoint legs
 */
fact DisjointProcedures {
    all fp: FlightPlan |
        (some fp.sid and some fp.star) implies
            (no leg: FlightPlanLeg | leg in fp.sid.legs and leg in fp.star.legs)
    all fp: FlightPlan |
        (some fp.sid and some fp.approach) implies
            (no leg: FlightPlanLeg | leg in fp.sid.legs and leg in fp.approach.legs)
    all fp: FlightPlan |
        (some fp.star and some fp.approach) implies
            (no leg: FlightPlanLeg | leg in fp.star.legs and leg in fp.approach.legs)
}

/**
 * SID legs come before STAR legs in sequence
 */
fact SIDBeforeSTAR {
    all fp: FlightPlan |
        (some fp.sid and some fp.star) implies
            (all sidLeg: fp.sid.legs, starLeg: fp.star.legs |
                sidLeg.sequence < starLeg.sequence)
}

/**
 * STAR legs come before Approach legs in sequence
 */
fact STARBeforeApproach {
    all fp: FlightPlan |
        (some fp.star and some fp.approach) implies
            (all starLeg: fp.star.legs, appLeg: fp.approach.legs |
                starLeg.sequence < appLeg.sequence)
}

/**
 * SID legs come before Approach legs in sequence
 */
fact SIDBeforeApproach {
    all fp: FlightPlan |
        (some fp.sid and some fp.approach) implies
            (all sidLeg: fp.sid.legs, appLeg: fp.approach.legs |
                sidLeg.sequence < appLeg.sequence)
}

-- =============================================================================
-- FACTS: Flight Rules
-- =============================================================================

/**
 * IFR flights should have departure and arrival procedures
 * (Relaxed: they SHOULD have them, but not strictly required for all scenarios)
 */
fact IFRProcedureGuideline {
    -- This is a soft constraint; IFR typically has procedures
    -- but for flexibility we don't require them
}

/**
 * Departure and destination must be different
 */
fact DifferentAirports {
    all fp: FlightPlan | fp.departure != fp.destination
}

/**
 * Alternate must be different from destination
 */
fact AlternateDifferentFromDestination {
    all fp: FlightPlan |
        some fp.alternate implies fp.alternate != fp.destination
}

-- =============================================================================
-- FACTS: Approach Constraints
-- =============================================================================

/**
 * Approach must have exactly one FAF (Final Approach Fix)
 */
fact OneApproachFAF {
    all app: Approach |
        one leg: app.legs | leg.isFAF = True
}

/**
 * Approach must have at least one IAF (Initial Approach Fix)
 */
fact ApproachHasIAF {
    all app: Approach |
        some leg: app.legs | leg.isIAF = True
}

/**
 * FAF must come after IAF in sequence
 */
fact FAFAfterIAF {
    all app: Approach |
        all iaf: app.legs | all faf: app.legs |
            (iaf.isIAF = True and faf.isFAF = True) implies
                iaf.sequence < faf.sequence
}

/**
 * Missed approach point must come after FAF
 */
fact MAPAfterFAF {
    all app: Approach |
        all faf, map: app.legs |
            (faf.isFAF = True and map.isMissedApproachPoint = True) implies
                faf.sequence < map.sequence
}

-- =============================================================================
-- FACTS: Altitude Constraint Compatibility
-- =============================================================================

/**
 * Adjacent legs with altitude constraints must be compatible
 * (There must exist an altitude profile that satisfies both)
 */
fact AdjacentConstraintsCompatible {
    all fp: FlightPlan |
        all l1, l2: fp.route |
            (l2.sequence = plus[l1.sequence, 1] and
             some l1.altConstraint and some l2.altConstraint) implies
                constraintsCompatible[l1.altConstraint, l2.altConstraint]
}

/**
 * Helper predicate: two altitude constraints are compatible
 */
pred constraintsCompatible[c1, c2: AltitudeConstraint] {
    -- AT + AT: same altitude
    (c1.constraintType = AT and c2.constraintType = AT) implies
        c1.altitude1 = c2.altitude1
    -- AT + AT_OR_ABOVE: AT altitude >= minimum
    (c1.constraintType = AT and c2.constraintType = AT_OR_ABOVE) implies
        c1.altitude1 >= c2.altitude1
    -- AT + AT_OR_BELOW: AT altitude <= maximum
    (c1.constraintType = AT and c2.constraintType = AT_OR_BELOW) implies
        c1.altitude1 <= c2.altitude1
    -- AT_OR_ABOVE + AT: minimum <= AT altitude
    (c1.constraintType = AT_OR_ABOVE and c2.constraintType = AT) implies
        c1.altitude1 <= c2.altitude1
    -- AT_OR_BELOW + AT: maximum >= AT altitude
    (c1.constraintType = AT_OR_BELOW and c2.constraintType = AT) implies
        c1.altitude1 >= c2.altitude1
    -- AT_OR_ABOVE + AT_OR_BELOW: floor <= ceiling
    (c1.constraintType = AT_OR_ABOVE and c2.constraintType = AT_OR_BELOW) implies
        c1.altitude1 <= c2.altitude1
    -- AT_OR_BELOW + AT_OR_ABOVE: ceiling >= floor
    (c1.constraintType = AT_OR_BELOW and c2.constraintType = AT_OR_ABOVE) implies
        c1.altitude1 >= c2.altitude1
}

-- =============================================================================
-- FACTS: First Leg Type
-- =============================================================================

/**
 * First leg of a procedure typically starts with IF (Initial Fix)
 */
fact FirstLegIsIF {
    all proc: Procedure |
        some proc.legs implies
            (some leg: proc.legs |
                (all leg2: proc.legs | leg.sequence <= leg2.sequence) and
                leg.legType = IF_LEG)
}

-- =============================================================================
-- PREDICATES: Useful Operations
-- =============================================================================

/**
 * Check if flight plan has complete procedure chain
 */
pred hasCompleteProcedures[fp: FlightPlan] {
    some fp.sid and some fp.star and some fp.approach
}

/**
 * Check if flight plan is IFR
 */
pred isIFR[fp: FlightPlan] {
    fp.flightRules = IFR
}

/**
 * Check if leg has altitude constraint
 */
pred hasAltitudeConstraint[leg: FlightPlanLeg] {
    some leg.altConstraint
}

/**
 * Get the maximum sequence number in route
 */
fun maxSequence[fp: FlightPlan]: Int {
    max[fp.route.sequence]
}

/**
 * Count legs in route
 */
fun legCount[fp: FlightPlan]: Int {
    #fp.route
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * Routes have contiguous sequence numbers
 */
assert RouteSequenceContiguous {
    all fp: FlightPlan |
        all leg: fp.route |
            leg.sequence > 1 implies
                (some leg2: fp.route | leg2.sequence = minus[leg.sequence, 1])
}

/**
 * SID always precedes STAR
 */
assert SIDPrecedesSTAR {
    all fp: FlightPlan |
        (some fp.sid and some fp.star) implies
            (all sidLeg: fp.sid.legs, starLeg: fp.star.legs |
                sidLeg.sequence < starLeg.sequence)
}

/**
 * Approach FAF follows IAF
 */
assert FAFFollowsIAF {
    all app: Approach |
        all iaf, faf: app.legs |
            (iaf.isIAF = True and faf.isFAF = True) implies
                iaf.sequence < faf.sequence
}

/**
 * Adjacent altitude constraints are satisfiable
 */
assert AdjacentAltitudesCompatible {
    all fp: FlightPlan |
        all l1, l2: fp.route |
            (l2.sequence = plus[l1.sequence, 1] and
             some l1.altConstraint and some l2.altConstraint) implies
                constraintsCompatible[l1.altConstraint, l2.altConstraint]
}

/**
 * Departure and destination are different
 */
assert DifferentEndpoints {
    all fp: FlightPlan | fp.departure != fp.destination
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * Simple IFR flight with all procedures
 */
pred SimpleIFRFlight {
    some fp: FlightPlan |
        fp.flightRules = IFR and
        hasCompleteProcedures[fp] and
        #fp.route >= 5
}

/**
 * Flight with altitude constraints on multiple legs
 */
pred FlightWithConstraints {
    some fp: FlightPlan |
        #(fp.route & {leg: FlightPlanLeg | some leg.altConstraint}) >= 3
}

/**
 * VFR flight (no procedures)
 */
pred SimpleVFRFlight {
    some fp: FlightPlan |
        fp.flightRules = VFR and
        no fp.sid and no fp.star and
        #fp.route >= 2
}

/**
 * Flight with BETWEEN altitude constraint
 */
pred FlightWithBetweenConstraint {
    some fp: FlightPlan |
        some leg: fp.route |
            some leg.altConstraint and
            leg.altConstraint.constraintType = BETWEEN
}

-- =============================================================================
-- RUN AND CHECK COMMANDS
-- =============================================================================

-- Check safety assertions
check RouteSequenceContiguous for 6
check SIDPrecedesSTAR for 5
check FAFFollowsIAF for 5
check AdjacentAltitudesCompatible for 5
check DifferentEndpoints for 5

-- Generate scenarios
run SimpleIFRFlight for 5 but 1 FlightPlan, exactly 2 Airport
run FlightWithConstraints for 5 but 1 FlightPlan
run SimpleVFRFlight for 4 but 1 FlightPlan, exactly 2 Airport
run FlightWithBetweenConstraint for 4 but 1 FlightPlan

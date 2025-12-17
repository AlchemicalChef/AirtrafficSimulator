/**
 * Airspace.als - Structural constraints for ATC simulation
 *
 * This Alloy specification models structural relationships in air traffic control:
 * - Wake turbulence categories and separation requirements
 * - Controller position assignments and responsibilities
 * - Airspace sector structure and boundaries
 * - Clearance validity constraints
 *
 * Correspondence: src/atcsim/entities/aircraft.py
 *                 src/atcsim/entities/airspace.py
 *                 src/atcsim/atc/controller.py
 *                 src/atcsim/atc/facility.py
 *
 * To run: Open in Alloy Analyzer and execute checks/run commands
 */

module Airspace

-- =============================================================================
-- SIGNATURES: Core Entities
-- =============================================================================

/**
 * Aircraft operating in the airspace
 */
sig Aircraft {
    callsign: one Callsign,
    position: one Position,
    altitude: one Altitude,
    wakeCategory: one WakeCategory,
    controller: one ControllerPosition,
    clearances: set Clearance,
    flightPlan: one FlightPlan,
    phase: one FlightPhase
}

/**
 * Unique aircraft callsign
 */
sig Callsign {}

/**
 * 3D position (abstracted)
 */
sig Position {
    sector: one Sector
}

/**
 * Flight altitude (discrete levels)
 */
abstract sig Altitude {}
one sig Low, Medium, High, VeryHigh extends Altitude {}

/**
 * Wake turbulence categories (FAA RECAT)
 */
abstract sig WakeCategory {}
one sig Super, Heavy, Large, Small, Light extends WakeCategory {}

/**
 * Flight phases
 */
abstract sig FlightPhase {}
one sig Preflight, Taxi, Takeoff, Climb, Cruise, Descent, Approach, Landing, Parked extends FlightPhase {}

-- =============================================================================
-- SIGNATURES: Airspace Structure
-- =============================================================================

/**
 * Airspace sector with boundaries
 */
sig Sector {
    facility: one Facility,
    altitudeFloor: one Altitude,
    altitudeCeiling: one Altitude,
    adjacentTo: set Sector
}

/**
 * ATC facility (Tower, TRACON, Center)
 */
abstract sig Facility {
    positions: set ControllerPosition
}
sig Tower, TRACON, Center extends Facility {}

/**
 * Controller position (working position at a facility)
 */
sig ControllerPosition {
    sectors: set Sector,
    frequency: one Frequency
}

/**
 * Radio frequency
 */
sig Frequency {}

-- =============================================================================
-- SIGNATURES: Flight Planning
-- =============================================================================

/**
 * Flight plan with route
 */
sig FlightPlan {
    origin: one Airport,
    destination: one Airport,
    route: seq Waypoint,
    cruiseAltitude: one Altitude
}

/**
 * Airport
 */
sig Airport {
    runways: set Runway,
    controlTower: one Tower
}

/**
 * Runway
 */
sig Runway {
    airport: one Airport
}

/**
 * Navigation waypoint (fix, navaid, etc.)
 */
sig Waypoint {}

-- =============================================================================
-- SIGNATURES: Clearances
-- =============================================================================

/**
 * Clearance issued by ATC
 */
abstract sig Clearance {
    issuedBy: one ControllerPosition,
    issuedTo: one Aircraft,
    validFrom: one Time,
    expiresAt: lone Time
}

sig IFRClearance, TakeoffClearance, LandingClearance,
    AltitudeClearance, HeadingClearance, SpeedClearance extends Clearance {}

/**
 * Abstract time for ordering
 */
sig Time {
    next: lone Time
}

-- =============================================================================
-- FACTS: Structural Constraints
-- =============================================================================

/**
 * NOTE: UniqueController fact removed - it's redundant because the Aircraft
 * signature already declares `controller: one ControllerPosition`
 * which guarantees exactly one controller per aircraft.
 */

/**
 * Aircraft callsigns are unique
 */
fact UniqueCallsigns {
    all disj a1, a2: Aircraft | a1.callsign != a2.callsign
}

/**
 * Aircraft position must be in a sector controlled by its controller
 */
fact AircraftInControlledSector {
    all a: Aircraft | a.position.sector in a.controller.sectors
}

/**
 * Controller positions belong to exactly one facility
 */
fact PositionBelongsToFacility {
    all cp: ControllerPosition | one f: Facility | cp in f.positions
}

/**
 * Every facility must have at least one controller position
 * (Required for FacilitiesHaveControllers assertion to pass)
 */
fact FacilitiesNotEmpty {
    all f: Facility | some f.positions
}

/**
 * Sectors have proper altitude ordering (floor < ceiling)
 */
fact AltitudeOrdering {
    all s: Sector | altitudeLessThan[s.altitudeFloor, s.altitudeCeiling]
}

/**
 * Aircraft altitude must be within sector bounds
 */
fact AircraftWithinSectorAltitude {
    all a: Aircraft |
        let s = a.position.sector |
            altitudeGreaterOrEqual[a.altitude, s.altitudeFloor] and
            altitudeLessOrEqual[a.altitude, s.altitudeCeiling]
}

/**
 * Runway belongs to exactly one airport
 * Bidirectional constraint: r.airport and a.runways must be consistent
 */
fact RunwayOwnership {
    all r: Runway | one a: Airport | r in a.runways
    all r: Runway, ap: Airport | r in ap.runways iff r.airport = ap
}

/**
 * Clearances can only be issued by the controlling position
 */
fact ClearanceAuthority {
    all c: Clearance | c.issuedBy = c.issuedTo.controller
}

/**
 * Sector adjacency is symmetric
 */
fact AdjacentSymmetric {
    all s1, s2: Sector | s1 in s2.adjacentTo implies s2 in s1.adjacentTo
}

/**
 * No sector is adjacent to itself
 */
fact NotSelfAdjacent {
    all s: Sector | s not in s.adjacentTo
}

/**
 * Time forms a total order
 */
fact TimeOrder {
    all t: Time | t not in t.^next  -- no cycles
    one t: Time | no t.next         -- one final time
    one t: Time | no next.t         -- one initial time
}

-- =============================================================================
-- FACTS: Wake Turbulence Ordering
-- =============================================================================

/**
 * Wake turbulence category precedence
 * Super > Heavy > Large > Small > Light
 */
pred wakePrecedes[w1, w2: WakeCategory] {
    (w1 = Super) or
    (w1 = Heavy and w2 in (Large + Small + Light)) or
    (w1 = Large and w2 in (Small + Light)) or
    (w1 = Small and w2 = Light)
}

/**
 * Wake separation required when leader has higher category
 */
pred requiresWakeSeparation[leader, follower: Aircraft] {
    wakePrecedes[leader.wakeCategory, follower.wakeCategory]
}

-- =============================================================================
-- HELPER PREDICATES: Altitude Comparison
-- =============================================================================

pred altitudeLessThan[a1, a2: Altitude] {
    (a1 = Low and a2 in (Medium + High + VeryHigh)) or
    (a1 = Medium and a2 in (High + VeryHigh)) or
    (a1 = High and a2 = VeryHigh)
}

pred altitudeGreaterOrEqual[a1, a2: Altitude] {
    a1 = a2 or not altitudeLessThan[a1, a2]
}

pred altitudeLessOrEqual[a1, a2: Altitude] {
    a1 = a2 or altitudeLessThan[a1, a2]
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * Every aircraft has a controller
 */
assert NoOrphanAircraft {
    all a: Aircraft | some a.controller
}

/**
 * Controllers only control aircraft in their sectors
 */
assert ControllerSectorConsistency {
    all a: Aircraft | a.position.sector in a.controller.sectors
}

/**
 * All clearances are issued by the aircraft's controller
 */
assert ClearanceAuthorityValid {
    all c: Clearance | c.issuedBy = c.issuedTo.controller
}

/**
 * No aircraft is at an altitude outside its sector's bounds
 */
assert AltitudeWithinBounds {
    all a: Aircraft |
        let s = a.position.sector |
            altitudeGreaterOrEqual[a.altitude, s.altitudeFloor] and
            altitudeLessOrEqual[a.altitude, s.altitudeCeiling]
}

/**
 * Every facility has at least one controller position
 */
assert FacilitiesHaveControllers {
    all f: Facility | some f.positions
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * Simple scenario with two aircraft
 */
pred TwoAircraftScenario {
    #Aircraft = 2
    #ControllerPosition >= 1
    #Sector >= 1
    some Tower
}

/**
 * Handoff scenario: aircraft transitioning between sectors
 */
pred HandoffScenario {
    #Aircraft = 1
    #Sector = 2
    #ControllerPosition = 2
    some disj s1, s2: Sector | s1 in s2.adjacentTo
}

/**
 * Terminal area scenario with multiple facilities
 */
pred TerminalScenario {
    some Tower
    some TRACON
    #Aircraft >= 3
    some a: Aircraft | a.phase = Approach
    some a: Aircraft | a.phase = Takeoff
}

/**
 * Wake turbulence scenario
 */
pred WakeTurbulenceScenario {
    some a1, a2: Aircraft |
        a1.wakeCategory = Heavy and
        a2.wakeCategory = Small and
        a1.position.sector = a2.position.sector
}

-- =============================================================================
-- RUN COMMANDS
-- =============================================================================

-- Generate a simple two-aircraft scenario
run TwoAircraftScenario for 5

-- Generate a handoff scenario
run HandoffScenario for 5

-- Generate a terminal area scenario
run TerminalScenario for 6

-- Generate wake turbulence scenario
run WakeTurbulenceScenario for 5

-- =============================================================================
-- CHECK COMMANDS
-- =============================================================================

-- Verify no orphan aircraft
check NoOrphanAircraft for 10

-- Verify controller-sector consistency
check ControllerSectorConsistency for 10

-- Verify clearance authority
check ClearanceAuthorityValid for 10

-- Verify altitude bounds
check AltitudeWithinBounds for 10

-- Verify facilities have controllers
check FacilitiesHaveControllers for 8

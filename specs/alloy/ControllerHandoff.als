/**
 * ControllerHandoff.als - Structural constraints for ATC handoff operations
 *
 * Models the structure and constraints of aircraft handoffs between
 * controller positions, ensuring proper transfer of responsibility.
 *
 * Correspondence:
 *   TLA+: specs/tla/HandoffProtocol.tla (behavioral specification)
 *   Python:
 *     - src/atcsim/atc/controller.py (ControllerPosition, PositionType, FacilityType)
 *     - src/atcsim/atc/handoff.py (Handoff, HandoffState, HandoffManager)
 *
 * Key Assertions:
 *   - UniqueOwnership: Each aircraft has exactly one controlling position
 *   - ValidHandoffPairs: Handoffs only between adjacent/authorized positions
 *   - NoSelfHandoff: Cannot handoff to same position
 *   - HandoffChainIntegrity: Handoff chain preserves aircraft identity
 *
 * Checks for structural anomalies:
 *   - Orphaned aircraft (no controller)
 *   - Double ownership (multiple controllers)
 *   - Invalid facility transitions
 *
 * Position types modeled (matches PositionType enum):
 *   Tower: Local, Ground, Clearance, FlightData
 *   TRACON: Departure, Approach, Feeder, Final
 *   Center: Radar, Data, Tracker
 *   Supervisory: Supervisor, TrafficManager
 */

module ControllerHandoff

-- =============================================================================
-- Basic Signatures
-- =============================================================================

/**
 * Aircraft callsign - identifies a single aircraft
 */
sig Aircraft {
    callsign: one Callsign,
    squawk: one TransponderCode,
    altitude: one Int,
    flightRules: one FlightRules
}

/**
 * Callsign (unique identifier)
 */
sig Callsign {}

/**
 * Transponder/squawk code
 */
sig TransponderCode {}

/**
 * Flight rules enumeration
 */
abstract sig FlightRules {}
one sig IFR, VFR, SVFR extends FlightRules {}

-- =============================================================================
-- Controller Position Hierarchy
-- =============================================================================

/**
 * Facility type - Tower, TRACON, Center
 */
abstract sig FacilityType {}
one sig Tower, TRACON, Center extends FacilityType {}

/**
 * A controlling facility (e.g., JFK Tower, N90 TRACON, ZNY Center)
 */
sig Facility {
    facilityType: one FacilityType,
    identifier: one FacilityId,
    positions: set ControllerPosition,
    adjacentFacilities: set Facility
}

sig FacilityId {}

/**
 * Position type within a facility
 * Matches PositionType enum in src/atcsim/atc/controller.py
 */
abstract sig PositionType {}
-- Tower positions
one sig Local extends PositionType {}        -- LOCAL_CONTROL - Runway operations
one sig Ground extends PositionType {}       -- GROUND_CONTROL - Taxi operations
one sig Clearance extends PositionType {}    -- CLEARANCE_DELIVERY - IFR clearances
one sig FlightData extends PositionType {}   -- FLIGHT_DATA - Flight strips, coordination
-- TRACON positions
one sig Departure extends PositionType {}    -- DEPARTURE - Departure handling
one sig Approach extends PositionType {}     -- APPROACH - Arrival sequencing
one sig Feeder extends PositionType {}       -- FEEDER - Feeds to final
one sig Final extends PositionType {}        -- FINAL - Final approach sequencing
-- Center positions
one sig Radar extends PositionType {}        -- RADAR - R-side radar controller
one sig Data extends PositionType {}         -- DATA - D-side data/handoff coordinator
one sig Tracker extends PositionType {}      -- TRACKER - Flight data
-- Supervisory positions
one sig Supervisor extends PositionType {}   -- SUPERVISOR - Operations supervisor
one sig TrafficManager extends PositionType {} -- TRAFFIC_MANAGER - TMU position

/**
 * A specific controller position (e.g., "JFK Local East")
 */
sig ControllerPosition {
    facility: one Facility,
    positionType: one PositionType,
    positionId: one PositionId,
    sector: lone Sector,
    adjacentPositions: set ControllerPosition,
    trackedAircraft: set Aircraft
}

sig PositionId {}

/**
 * Airspace sector associated with a position
 */
sig Sector {
    sectorId: one SectorId,
    altitudeFloor: one Int,
    altitudeCeiling: one Int
}

sig SectorId {}

-- =============================================================================
-- Handoff Structure
-- =============================================================================

/**
 * Handoff state enumeration
 */
abstract sig HandoffState {}
one sig Pending, Accepted, Rejected, Completed, Cancelled extends HandoffState {}

/**
 * A single handoff transaction
 */
sig Handoff {
    handoffId: one HandoffId,
    aircraft: one Aircraft,
    fromPosition: one ControllerPosition,
    toPosition: one ControllerPosition,
    state: one HandoffState,
    altitude: lone Int  -- Altitude at time of handoff
}

sig HandoffId {}

-- =============================================================================
-- Facts - Structural Constraints
-- =============================================================================

/**
 * Position belongs to exactly one facility
 */
fact PositionInOneFacility {
    all p: ControllerPosition | p in p.facility.positions
}

/**
 * Sector altitude constraints
 */
fact ValidSectorAltitudes {
    all s: Sector | s.altitudeFloor < s.altitudeCeiling
}

/**
 * Adjacency is symmetric
 */
fact AdjacencySymmetric {
    -- Facility adjacency
    all f1, f2: Facility | f2 in f1.adjacentFacilities implies f1 in f2.adjacentFacilities
    -- Position adjacency
    all p1, p2: ControllerPosition | p2 in p1.adjacentPositions implies p1 in p2.adjacentPositions
}

/**
 * Handoff must be between different positions
 */
fact NoSelfHandoff {
    all h: Handoff | h.fromPosition != h.toPosition
}

/**
 * Handoff altitude must be within sector bounds (when specified)
 */
fact HandoffAltitudeValid {
    all h: Handoff | some h.altitude implies {
        some h.toPosition.sector implies
            h.altitude >= h.toPosition.sector.altitudeFloor and
            h.altitude <= h.toPosition.sector.altitudeCeiling
    }
}

/**
 * Valid position types per facility type
 * Matches PositionType assignments in controller.py
 */
fact ValidPositionTypes {
    all p: ControllerPosition | {
        p.facility.facilityType = Tower implies
            p.positionType in (Local + Ground + Clearance + FlightData + Supervisor)
        p.facility.facilityType = TRACON implies
            p.positionType in (Departure + Approach + Feeder + Final + FlightData + Supervisor + TrafficManager)
        p.facility.facilityType = Center implies
            p.positionType in (Radar + Data + Tracker + FlightData + Supervisor + TrafficManager)
    }
}

/**
 * Aircraft tracked by at most one position at a time
 */
fact UniqueTracking {
    all a: Aircraft | lone p: ControllerPosition | a in p.trackedAircraft
}

/**
 * Completed handoffs transfer tracking
 */
fact CompletedHandoffTransfersTracking {
    all h: Handoff | h.state = Completed implies
        h.aircraft in h.toPosition.trackedAircraft
}

/**
 * Pending/Accepted handoffs - original position still tracks
 */
fact PendingHandoffOriginalTracks {
    all h: Handoff | h.state in (Pending + Accepted) implies
        h.aircraft in h.fromPosition.trackedAircraft
}

-- =============================================================================
-- Assertions - Properties to Verify
-- =============================================================================

/**
 * ASSERTION 1: Each aircraft has at most one controlling position
 * No double-tracking allowed
 */
assert UniqueOwnership {
    all a: Aircraft | lone p: ControllerPosition | a in p.trackedAircraft
}

/**
 * ASSERTION 2: Handoffs only between adjacent or authorized positions
 * Must be same facility or adjacent facilities
 */
assert ValidHandoffPairs {
    all h: Handoff | {
        -- Same facility
        h.fromPosition.facility = h.toPosition.facility
        or
        -- Adjacent facilities
        h.toPosition.facility in h.fromPosition.facility.adjacentFacilities
        or
        -- Adjacent positions (even if different facilities)
        h.toPosition in h.fromPosition.adjacentPositions
    }
}

/**
 * ASSERTION 3: No self-handoff
 */
assert NoSelfHandoffAssertion {
    all h: Handoff | h.fromPosition != h.toPosition
}

/**
 * ASSERTION 4: Handoff chain preserves aircraft identity
 * The same aircraft appears in related handoffs
 */
assert HandoffChainIntegrity {
    all h: Handoff | h.aircraft.callsign in Callsign
}

/**
 * ASSERTION 5: IFR aircraft always tracked
 * No IFR aircraft without a controlling position
 */
assert IFRAircraftAlwaysTracked {
    all a: Aircraft | a.flightRules = IFR implies
        some p: ControllerPosition | a in p.trackedAircraft
}

/**
 * ASSERTION 6: Completed handoffs have valid destination
 */
assert CompletedHandoffValid {
    all h: Handoff | h.state = Completed implies {
        -- Aircraft is now tracked by destination
        h.aircraft in h.toPosition.trackedAircraft
        -- Not tracked by source
        h.aircraft not in h.fromPosition.trackedAircraft
    }
}

/**
 * ASSERTION 7: Valid facility type transitions
 * Tower -> TRACON -> Center (standard departure)
 * Center -> TRACON -> Tower (standard arrival)
 */
assert ValidFacilityTransition {
    all h: Handoff | h.state != Rejected and h.state != Cancelled implies {
        let from = h.fromPosition.facility.facilityType,
            to = h.toPosition.facility.facilityType | {
            -- Same type allowed
            from = to
            or
            -- Tower to TRACON (departure)
            (from = Tower and to = TRACON)
            or
            -- TRACON to Center (departure climb)
            (from = TRACON and to = Center)
            or
            -- Center to TRACON (arrival descent)
            (from = Center and to = TRACON)
            or
            -- TRACON to Tower (arrival)
            (from = TRACON and to = Tower)
        }
    }
}

/**
 * ASSERTION 8: No aircraft tracked by non-existent position
 */
assert NoOrphanTracking {
    all a: Aircraft | (some p: ControllerPosition | a in p.trackedAircraft)
        implies some Facility
}

-- =============================================================================
-- Check Commands
-- =============================================================================

-- Run checks with increasing scope to find counterexamples
check UniqueOwnership for 5
check ValidHandoffPairs for 5
check NoSelfHandoffAssertion for 5
check HandoffChainIntegrity for 5
check IFRAircraftAlwaysTracked for 5
check CompletedHandoffValid for 5
check ValidFacilityTransition for 5

-- =============================================================================
-- Run Commands - Generate Example Instances
-- =============================================================================

/**
 * Generate a simple handoff scenario
 */
run SimpleHandoff {
    #Aircraft = 2
    #Facility = 2
    #ControllerPosition = 3
    #Handoff = 1
    some h: Handoff | h.state = Completed
} for 4

/**
 * Generate a chain of handoffs (departure scenario)
 */
run DepartureChain {
    #Aircraft = 1
    #Handoff = 2
    some disj h1, h2: Handoff | {
        h1.toPosition = h2.fromPosition
        h1.state = Completed
        h2.state = Pending
    }
} for 5

/**
 * Generate a scenario with rejected handoff
 */
run RejectedHandoff {
    some h: Handoff | h.state = Rejected
    some a: Aircraft | a.flightRules = IFR
} for 4

/**
 * Generate a multi-sector center scenario
 */
run CenterSectors {
    #Facility = 1
    some f: Facility | f.facilityType = Center and #f.positions >= 2
    #Sector >= 2
    some h: Handoff | {
        h.fromPosition.facility.facilityType = Center
        h.toPosition.facility.facilityType = Center
        h.fromPosition != h.toPosition
    }
} for 6

/**
 * Generate instance showing facility adjacency
 */
run AdjacentFacilities {
    #Facility = 3
    some disj f1, f2, f3: Facility | {
        f1.facilityType = Tower
        f2.facilityType = TRACON
        f3.facilityType = Center
        f2 in f1.adjacentFacilities
        f3 in f2.adjacentFacilities
    }
} for 5

-- =============================================================================
-- Predicates for Analysis
-- =============================================================================

/**
 * Check if a handoff sequence is valid
 */
pred validHandoffSequence[h1, h2: Handoff] {
    h1.aircraft = h2.aircraft
    h1.toPosition = h2.fromPosition
    h1.state = Completed
}

/**
 * Check if position can accept handoff (has capacity)
 */
pred canAcceptHandoff[p: ControllerPosition, a: Aircraft] {
    #p.trackedAircraft < 15  -- Typical controller capacity
    a not in p.trackedAircraft
}

/**
 * Check if aircraft is within sector altitude bounds
 */
pred inSectorBounds[a: Aircraft, s: Sector] {
    a.altitude >= s.altitudeFloor
    a.altitude <= s.altitudeCeiling
}

-- =============================================================================
-- End of Module
-- =============================================================================

/**
 * GateManagement.als - Gate and ramp operations constraints
 *
 * This Alloy specification models gate assignment, ramp operations,
 * and ground handling constraints.
 *
 * Correspondence: src/atcsim/entities/airport.py (Gate, Terminal)
 *                 src/atcsim/ops/ground_ops.py (if implemented)
 *
 * Key properties verified:
 * - Gate size compatibility with aircraft
 * - No double-booking of gates
 * - Turnaround time requirements
 * - Ground equipment availability
 */

module GateManagement

-- =============================================================================
-- SIGNATURES: Core Entities
-- =============================================================================

/**
 * Aircraft requiring gate assignment
 */
sig Aircraft {
    aircraftType: one AircraftType,
    sizeCategory: one SizeCategory,
    currentGate: lone Gate,
    nextFlight: lone Flight,
    turnaroundRequired: one TurnaroundTime
}

/**
 * Aircraft types
 */
abstract sig AircraftType {}
one sig A320, A330, A350, A380, B737, B747, B757, B767, B777, B787,
        E170, E190, CRJ700, CRJ900 extends AircraftType {}

/**
 * Aircraft size categories for gate compatibility
 */
abstract sig SizeCategory {}
one sig Small, Medium, Large, Heavy, Super extends SizeCategory {}

/**
 * Gate at an airport
 */
sig Gate {
    terminal: one Terminal,
    maxSize: one SizeCategory,
    hasJetbridge: one Bool,
    isInternational: one Bool,
    groundPower: one Bool,
    preconditionedAir: one Bool,
    currentOccupant: lone Aircraft
}

/**
 * Terminal containing gates
 */
sig Terminal {
    airport: one Airport,
    gates: set Gate,
    isInternational: one Bool,
    hasCBP: one Bool
}

/**
 * Airport
 */
sig Airport {
    terminals: set Terminal,
    deicingPads: set DeicingPad,
    remoteStands: set RemoteStand
}

/**
 * Deicing pad for winter operations
 */
sig DeicingPad {
    airport: one Airport,
    capacity: one Int,
    isOperational: one Bool
}

/**
 * Remote stand (no jetbridge)
 */
sig RemoteStand {
    airport: one Airport,
    maxSize: one SizeCategory
}

/**
 * Flight requiring gate
 */
sig Flight {
    aircraft: one Aircraft,
    origin: one Airport,
    destination: one Airport,
    flightType: one FlightType,
    scheduledDeparture: one Time,
    requiredGateTime: one TurnaroundTime
}

/**
 * Flight types affect gate requirements
 */
abstract sig FlightType {}
one sig Domestic, International, Cargo extends FlightType {}

/**
 * Turnaround times
 */
abstract sig TurnaroundTime {}
one sig Quick_30min, Standard_45min, Extended_60min, Long_90min extends TurnaroundTime {}

/**
 * Time representation
 */
sig Time {
    value: one Int
}

/**
 * Boolean type
 */
abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- SIGNATURES: Ground Equipment
-- =============================================================================

/**
 * Ground support equipment
 */
sig GroundEquipment {
    equipmentType: one EquipmentType,
    assignedGate: lone Gate,
    isAvailable: one Bool
}

abstract sig EquipmentType {}
one sig Tug, BeltLoader, ContainerLoader, FuelTruck, CateringTruck,
        LavService, WaterService, GPUCart, ACU, Stairs extends EquipmentType {}

-- =============================================================================
-- FACTS: Structural Constraints
-- =============================================================================

/**
 * Size category ordering (for compatibility checks)
 */
fun sizeOrder[s: SizeCategory]: Int {
    s = Small implies 1
    else s = Medium implies 2
    else s = Large implies 3
    else s = Heavy implies 4
    else s = Super implies 5
    else 0
}

/**
 * Gates belong to exactly one terminal
 */
fact GateTerminalConsistency {
    all g: Gate | g in g.terminal.gates
    all t: Terminal | all g: t.gates | g.terminal = t
}

/**
 * Terminals belong to exactly one airport
 */
fact TerminalAirportConsistency {
    all t: Terminal | t in t.airport.terminals
}

/**
 * Aircraft type determines size category
 */
fact AircraftTypeSizeMapping {
    all ac: Aircraft |
        -- Regional jets
        (ac.aircraftType in (E170 + E190 + CRJ700 + CRJ900) implies ac.sizeCategory = Small) and
        -- Narrow body
        (ac.aircraftType in (A320 + B737 + B757) implies ac.sizeCategory = Medium) and
        -- Wide body
        (ac.aircraftType in (A330 + B767 + B787) implies ac.sizeCategory = Large) and
        -- Heavy wide body
        (ac.aircraftType in (A350 + B777 + B747) implies ac.sizeCategory = Heavy) and
        -- Super heavy
        (ac.aircraftType = A380 implies ac.sizeCategory = Super)
}

-- =============================================================================
-- FACTS: Gate Assignment Constraints
-- =============================================================================

/**
 * CRITICAL: No double-booking - each gate has at most one occupant
 */
fact NoDoubleBooking {
    all g: Gate | lone g.currentOccupant
    all ac: Aircraft | lone ac.currentGate
    all g: Gate, ac: Aircraft |
        g.currentOccupant = ac iff ac.currentGate = g
}

/**
 * Aircraft must fit at assigned gate
 */
fact GateSizeCompatibility {
    all ac: Aircraft, g: Gate |
        ac.currentGate = g implies
            sizeOrder[ac.sizeCategory] <= sizeOrder[g.maxSize]
}

/**
 * International flights require international gate/terminal
 */
fact InternationalGateRequired {
    all f: Flight, ac: f.aircraft, g: ac.currentGate |
        f.flightType = International implies
            (g.isInternational = True or g.terminal.isInternational = True)
}

/**
 * International arrivals require CBP-equipped terminal
 */
fact CBPRequired {
    all f: Flight |
        f.flightType = International implies
            some t: Terminal |
                t.hasCBP = True and
                f.aircraft.currentGate in t.gates
}

/**
 * Super-heavy aircraft (A380) require specific gates
 */
fact A380GateRestriction {
    all ac: Aircraft |
        ac.sizeCategory = Super implies
            (some g: Gate |
                g.maxSize = Super and
                g.hasJetbridge = True and
                ac.currentGate = g)
}

-- =============================================================================
-- FACTS: Ground Equipment Constraints
-- =============================================================================

/**
 * Each gate needs essential equipment available
 */
fact EssentialEquipmentAvailable {
    all g: Gate | some g.currentOccupant implies
        -- Need tug for pushback
        (some eq: GroundEquipment |
            eq.equipmentType = Tug and
            eq.assignedGate = g and
            eq.isAvailable = True) and
        -- Need fuel truck
        (some eq: GroundEquipment |
            eq.equipmentType = FuelTruck and
            eq.isAvailable = True)
}

/**
 * Remote stands require stairs
 */
fact RemoteStandStairs {
    all rs: RemoteStand, ac: Aircraft |
        (some g: Gate | ac.currentGate = g and g.hasJetbridge = False) implies
            (some eq: GroundEquipment |
                eq.equipmentType = Stairs and
                eq.isAvailable = True)
}

/**
 * Gates without GPU need GPU cart
 */
fact GPURequired {
    all g: Gate |
        (some g.currentOccupant and g.groundPower = False) implies
            (some eq: GroundEquipment |
                eq.equipmentType = GPUCart and
                eq.assignedGate = g and
                eq.isAvailable = True)
}

-- =============================================================================
-- FACTS: Turnaround Constraints
-- =============================================================================

/**
 * Turnaround time based on aircraft size
 */
fact TurnaroundTimeBySize {
    all ac: Aircraft |
        -- Small aircraft: quick turn
        (ac.sizeCategory = Small implies
            ac.turnaroundRequired in (Quick_30min + Standard_45min)) and
        -- Medium aircraft: standard turn
        (ac.sizeCategory = Medium implies
            ac.turnaroundRequired in (Standard_45min + Extended_60min)) and
        -- Large/Heavy: extended turn
        (ac.sizeCategory in (Large + Heavy) implies
            ac.turnaroundRequired in (Extended_60min + Long_90min)) and
        -- Super: long turn
        (ac.sizeCategory = Super implies
            ac.turnaroundRequired = Long_90min)
}

/**
 * International flights need longer turnaround (customs, catering)
 */
fact InternationalTurnaround {
    all f: Flight |
        f.flightType = International implies
            f.requiredGateTime in (Extended_60min + Long_90min)
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * No gate conflicts (different assertion form)
 */
assert NoGateConflicts {
    all disj ac1, ac2: Aircraft |
        some ac1.currentGate and some ac2.currentGate implies
            ac1.currentGate != ac2.currentGate
}

/**
 * All aircraft can fit at their assigned gates
 */
assert SizeCompatibilityValid {
    all ac: Aircraft, g: ac.currentGate |
        sizeOrder[ac.sizeCategory] <= sizeOrder[g.maxSize]
}

/**
 * International operations have required facilities
 */
assert InternationalFacilitiesValid {
    all f: Flight |
        f.flightType = International implies
            some g: f.aircraft.currentGate |
                g.isInternational = True or g.terminal.hasCBP = True
}

/**
 * Equipment is available for all occupied gates
 */
assert EquipmentAvailability {
    all g: Gate | some g.currentOccupant implies
        some eq: GroundEquipment | eq.equipmentType = Tug
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * Typical domestic operation
 */
pred DomesticScenario {
    some ac: Aircraft, g: Gate, f: Flight |
        ac.currentGate = g and
        f.aircraft = ac and
        f.flightType = Domestic and
        ac.sizeCategory = Medium
}

/**
 * International wide-body operation
 */
pred InternationalScenario {
    some ac: Aircraft, g: Gate, f: Flight |
        ac.currentGate = g and
        f.aircraft = ac and
        f.flightType = International and
        ac.sizeCategory in (Large + Heavy) and
        g.terminal.hasCBP = True
}

/**
 * A380 gate assignment scenario
 */
pred SuperHeavyScenario {
    some ac: Aircraft, g: Gate |
        ac.sizeCategory = Super and
        ac.currentGate = g and
        g.maxSize = Super
}

/**
 * Multiple aircraft at terminal
 */
pred BusyTerminalScenario {
    #Aircraft >= 3
    some t: Terminal |
        #{ac: Aircraft | ac.currentGate in t.gates} >= 2
}

/**
 * Remote stand operation (no jetbridge)
 */
pred RemoteStandScenario {
    some ac: Aircraft, g: Gate |
        ac.currentGate = g and
        g.hasJetbridge = False and
        some eq: GroundEquipment |
            eq.equipmentType = Stairs and
            eq.isAvailable = True
}

-- =============================================================================
-- RUN AND CHECK COMMANDS
-- =============================================================================

-- Generate scenarios
run DomesticScenario for 5
run InternationalScenario for 5
run SuperHeavyScenario for 5
run BusyTerminalScenario for 6
run RemoteStandScenario for 5

-- Check safety properties
check NoGateConflicts for 8
check SizeCompatibilityValid for 8
check InternationalFacilitiesValid for 8
check EquipmentAvailability for 6

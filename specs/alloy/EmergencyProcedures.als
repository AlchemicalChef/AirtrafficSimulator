/**
 * EmergencyProcedures.als - Emergency Declarations and Handling Specification
 *
 * Models emergency types, severity levels, priority rules, and resource allocation.
 * Covers all standard aviation emergency codes and procedures.
 *
 * Emergency Types:
 * - 7700: General emergency (MAYDAY)
 * - 7600: Lost communications (NORDO)
 * - 7500: Hijacking/unlawful interference
 *
 * FAA Reference: Order 7110.65 Chapter 10 (Emergency Procedures)
 *
 * Correspondence: atcsim/atc/emergency.py
 */
module EmergencyProcedures

open util/ordering[Time]

-- =============================================================================
-- BASIC SIGNATURES
-- =============================================================================

sig Time {}

sig Aircraft {
    currentEmergency: Emergency lone -> Time,
    squawk: SquawkCode one -> Time,
    fuelRemaining: Int one -> Time,      -- Minutes of fuel
    altitude: Int one -> Time,            -- Feet MSL
    paxOnBoard: Int one -> Time,          -- Passengers
    phase: FlightPhase one -> Time
}

abstract sig FlightPhase {}
one sig Preflight, Taxi, Takeoff, Climb, Cruise, Descent, Approach, Landing, Parked extends FlightPhase {}

abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- SQUAWK CODES
-- =============================================================================

abstract sig SquawkCode {}
one sig Squawk7700 extends SquawkCode {}  -- General emergency
one sig Squawk7600 extends SquawkCode {}  -- Lost communications
one sig Squawk7500 extends SquawkCode {}  -- Hijacking
one sig SquawkNormal extends SquawkCode {} -- Any normal discrete code

-- =============================================================================
-- EMERGENCY TYPES
-- =============================================================================

abstract sig EmergencyType {}
one sig EngineFailure extends EmergencyType {}
one sig EngineFireInFlight extends EmergencyType {}
one sig CabinFire extends EmergencyType {}
one sig SmokeInCockpit extends EmergencyType {}
one sig MedicalEmergency extends EmergencyType {}
one sig FuelEmergency extends EmergencyType {}
one sig HydraulicFailure extends EmergencyType {}
one sig ElectricalFailure extends EmergencyType {}
one sig PressurizationFailure extends EmergencyType {}
one sig LostCommunications extends EmergencyType {}
one sig SecurityThreat extends EmergencyType {}
one sig Hijacking extends EmergencyType {}
one sig BirdStrike extends EmergencyType {}
one sig WindshearEncounter extends EmergencyType {}
one sig ControlSurfaceFailure extends EmergencyType {}
one sig LandingGearFailure extends EmergencyType {}
one sig DualEngineFail extends EmergencyType {}

-- =============================================================================
-- EMERGENCY SEVERITY
-- =============================================================================

abstract sig EmergencySeverity {}
one sig Mayday extends EmergencySeverity {}    -- Immediate distress
one sig PanPan extends EmergencySeverity {}    -- Urgency
one sig Abnormal extends EmergencySeverity {}  -- Abnormal but manageable

-- =============================================================================
-- EMERGENCY DECLARATION
-- =============================================================================

sig Emergency {
    aircraft: one Aircraft,
    emergencyType: one EmergencyType,
    severity: one EmergencySeverity,
    declaredAt: one Time,
    status: EmergencyStatus one -> Time,
    assignedRunway: Runway lone -> Time,
    requiresCFR: Bool one -> Time,     -- Crash/Fire/Rescue
    requiresMedical: Bool one -> Time,
    priority: Int one -> Time          -- 1 = highest
}

abstract sig EmergencyStatus {}
one sig Declared extends EmergencyStatus {}
one sig BeingHandled extends EmergencyStatus {}
one sig OnFinalApproach extends EmergencyStatus {}
one sig Landed extends EmergencyStatus {}
one sig Resolved extends EmergencyStatus {}

sig Runway {
    identifier: one RunwayId,
    isAvailable: Bool one -> Time,
    isPreferred: Bool one -> Time      -- Longest/widest for emergencies
}

sig RunwayId {}

-- =============================================================================
-- CFR (CRASH/FIRE/RESCUE) RESOURCES
-- =============================================================================

sig CFRStation {
    equipment: set CFREquipment,
    responseTime: one Int,    -- Seconds
    isDeployed: Bool one -> Time,
    assignedTo: Emergency lone -> Time
}

abstract sig CFREquipment {}
one sig FireEngine extends CFREquipment {}
one sig RescueVehicle extends CFREquipment {}
one sig FoamTruck extends CFREquipment {}
one sig AmbulanceUnit extends CFREquipment {}
one sig CommandVehicle extends CFREquipment {}

-- =============================================================================
-- EMERGENCY-SQUAWK MAPPING
-- =============================================================================

/**
 * EmergencySquawkAssignment - Correct squawk for emergency type
 */
pred EmergencySquawkAssignment[e: Emergency, t: Time] {
    e.status.t in (Declared + BeingHandled + OnFinalApproach) implies (
        (e.emergencyType = LostCommunications implies
            e.aircraft.squawk.t = Squawk7600) and
        (e.emergencyType in (Hijacking + SecurityThreat) implies
            e.aircraft.squawk.t = Squawk7500) and
        (e.emergencyType in (EngineFailure + EngineFireInFlight + CabinFire +
                             SmokeInCockpit + FuelEmergency + DualEngineFail +
                             HydraulicFailure + ElectricalFailure +
                             PressurizationFailure + BirdStrike +
                             WindshearEncounter + ControlSurfaceFailure +
                             LandingGearFailure + MedicalEmergency) implies
            e.aircraft.squawk.t = Squawk7700)
    )
}

fact EmergencySquawkAssignmentAlways {
    all t: Time | all e: Emergency | EmergencySquawkAssignment[e, t]
}

-- =============================================================================
-- PRIORITY RULES
-- =============================================================================

/**
 * MaydayPriority - Mayday has highest priority
 */
pred MaydayPriority[t: Time] {
    all e1, e2: Emergency |
        (e1 != e2 and
         e1.status.t in (Declared + BeingHandled + OnFinalApproach) and
         e2.status.t in (Declared + BeingHandled + OnFinalApproach) and
         e1.severity = Mayday and e2.severity != Mayday) implies
            e1.priority.t < e2.priority.t  -- Lower number = higher priority
}

fact MaydayPriorityAlways {
    all t: Time | MaydayPriority[t]
}

/**
 * SeverityOrdering - Priority follows severity
 */
pred SeverityOrdering[e: Emergency, t: Time] {
    e.status.t in (Declared + BeingHandled) implies (
        (e.severity = Mayday implies e.priority.t = 1) and
        (e.severity = PanPan implies e.priority.t = 2) and
        (e.severity = Abnormal implies e.priority.t = 3)
    )
}

/**
 * EmergencyAircraftPriority - Emergency aircraft handled first
 */
pred EmergencyAircraftPriority[t: Time] {
    all e: Emergency |
        e.status.t in (Declared + BeingHandled + OnFinalApproach) implies
            -- No non-emergency aircraft on assigned runway
            e.assignedRunway.t != none implies
                no other: Aircraft |
                    other != e.aircraft and
                    other.currentEmergency.t = none
}

-- =============================================================================
-- FUEL EMERGENCY THRESHOLDS
-- =============================================================================

/**
 * Fuel emergency thresholds:
 * - MINIMUM FUEL: < 45 min (advisory, not emergency)
 * - EMERGENCY FUEL: < 30 min (PAN PAN)
 * - MAYDAY FUEL: < 15 min (MAYDAY)
 */
fun MinimumFuelThreshold[]: Int { 45 }
fun EmergencyFuelThreshold[]: Int { 30 }
fun MaydayFuelThreshold[]: Int { 15 }

pred FuelEmergencyEscalation[a: Aircraft, t: Time] {
    a.fuelRemaining.t < MaydayFuelThreshold[] implies
        some e: Emergency |
            e.aircraft = a and
            e.emergencyType = FuelEmergency and
            e.severity = Mayday and
            e.status.t = Declared
}

pred FuelPanPanEscalation[a: Aircraft, t: Time] {
    (a.fuelRemaining.t >= MaydayFuelThreshold[] and
     a.fuelRemaining.t < EmergencyFuelThreshold[]) implies
        some e: Emergency |
            e.aircraft = a and
            e.emergencyType = FuelEmergency and
            e.severity = PanPan and
            e.status.t = Declared
}

-- =============================================================================
-- CFR (CRASH/FIRE/RESCUE) REQUIREMENTS
-- =============================================================================

/**
 * CFRRequiredForFire - Fire emergencies require CFR standby
 */
pred CFRRequiredForFire[e: Emergency, t: Time] {
    e.emergencyType in (EngineFireInFlight + CabinFire + SmokeInCockpit) implies
        e.requiresCFR.t = True
}

/**
 * CFRRequiredForLandingGear - Gear problems require CFR standby
 */
pred CFRRequiredForGear[e: Emergency, t: Time] {
    e.emergencyType = LandingGearFailure implies
        e.requiresCFR.t = True
}

/**
 * MedicalRequiredForMedEmergency - Medical emergencies require ambulance
 */
pred MedicalRequired[e: Emergency, t: Time] {
    e.emergencyType = MedicalEmergency implies
        e.requiresMedical.t = True
}

/**
 * CFRDeployment - CFR deployed when required
 */
pred CFRDeployment[t: Time] {
    all e: Emergency |
        (e.requiresCFR.t = True and
         e.status.t in (BeingHandled + OnFinalApproach)) implies
            some cfr: CFRStation |
                cfr.isDeployed.t = True and
                cfr.assignedTo.t = e and
                FireEngine in cfr.equipment
}

-- =============================================================================
-- RUNWAY ASSIGNMENT
-- =============================================================================

/**
 * PreferredRunwayForEmergency - Assign best runway
 *
 * Considerations:
 * - Longest runway for landing gear issues
 * - Into-wind runway for control issues
 * - Runway closest to CFR station for fire
 */
pred PreferredRunwayAssignment[e: Emergency, t: Time] {
    e.status.t in (Declared + BeingHandled) implies
        some r: Runway |
            r.isAvailable.t = True and
            r.isPreferred.t = True and
            e.assignedRunway.t = r
}

/**
 * RunwayCleared - Runway cleared for emergency aircraft
 */
pred RunwayCleared[e: Emergency, t: Time] {
    e.status.t = OnFinalApproach and e.assignedRunway.t != none implies
        e.assignedRunway.t.isAvailable.t = True
}

-- =============================================================================
-- SEVERITY DETERMINATION
-- =============================================================================

/**
 * SeverityMapping - Emergency type determines severity
 */
pred SeverityMapping[e: Emergency] {
    -- MAYDAY emergencies (immediately life-threatening)
    (e.emergencyType in (DualEngineFail + EngineFireInFlight + CabinFire +
                         SmokeInCockpit + Hijacking + ControlSurfaceFailure)) implies
        e.severity = Mayday

    -- PAN PAN emergencies (urgent but not immediate danger)
    (e.emergencyType in (EngineFailure + HydraulicFailure + ElectricalFailure +
                         PressurizationFailure + LandingGearFailure +
                         MedicalEmergency + FuelEmergency + BirdStrike +
                         WindshearEncounter + SecurityThreat)) implies
        e.severity = PanPan

    -- Abnormal (manageable issues)
    (e.emergencyType = LostCommunications) implies
        e.severity in (PanPan + Abnormal)  -- Depends on circumstances
}

-- =============================================================================
-- STATE TRANSITIONS
-- =============================================================================

/**
 * ValidEmergencyTransitions - Emergency status progression
 */
pred ValidEmergencyTransitions[e: Emergency, t, t': Time] {
    t' = t.next implies
        let s = e.status.t, s' = e.status.t' |
            (s = Declared implies s' in (Declared + BeingHandled)) and
            (s = BeingHandled implies s' in (BeingHandled + OnFinalApproach)) and
            (s = OnFinalApproach implies s' in (OnFinalApproach + Landed)) and
            (s = Landed implies s' in (Landed + Resolved)) and
            (s = Resolved implies s' = Resolved)
}

-- =============================================================================
-- OPERATIONS
-- =============================================================================

/**
 * DeclareEmergency - Pilot declares emergency
 */
pred DeclareEmergency[e: Emergency, t: Time] {
    e.declaredAt = t
    e.status.t = Declared
    e.priority.t = (e.severity = Mayday implies 1 else (e.severity = PanPan implies 2 else 3))
}

/**
 * AcknowledgeEmergency - ATC acknowledges and begins handling
 */
pred AcknowledgeEmergency[e: Emergency, t: Time] {
    e.status.t = Declared
    e.status.t.next = BeingHandled
    -- Assign resources
    e.emergencyType in (EngineFireInFlight + CabinFire + SmokeInCockpit +
                        LandingGearFailure) implies e.requiresCFR.t = True
    e.emergencyType = MedicalEmergency implies e.requiresMedical.t = True
}

/**
 * ClearForEmergencyLanding - Clear runway for emergency aircraft
 */
pred ClearForEmergencyLanding[e: Emergency, r: Runway, t: Time] {
    e.status.t = BeingHandled
    r.isAvailable.t = True
    e.assignedRunway.t = r
    e.status.t.next = OnFinalApproach
}

-- =============================================================================
-- ASSERTIONS
-- =============================================================================

/**
 * Assert correct squawk assignment
 */
assert CorrectSquawk {
    all t: Time | all e: Emergency | EmergencySquawkAssignment[e, t]
}

/**
 * Assert Mayday priority
 */
assert MaydayHasPriority {
    all t: Time | MaydayPriority[t]
}

/**
 * Assert CFR deployed for fire emergencies
 */
assert CFRForFire {
    all t: Time | all e: Emergency |
        (e.emergencyType in (EngineFireInFlight + CabinFire) and
         e.status.t = OnFinalApproach) implies
            e.requiresCFR.t = True
}

/**
 * Assert fuel mayday at low fuel
 */
assert FuelMayday {
    all t: Time | all a: Aircraft |
        a.fuelRemaining.t < 15 implies
            some e: Emergency |
                e.aircraft = a and
                e.severity = Mayday
}

/**
 * Assert hijack squawk 7500
 */
assert HijackSquawk {
    all t: Time | all e: Emergency |
        e.emergencyType = Hijacking and e.status.t = Declared implies
            e.aircraft.squawk.t = Squawk7500
}

/**
 * Assert comm failure squawk 7600
 */
assert CommFailSquawk {
    all t: Time | all e: Emergency |
        e.emergencyType = LostCommunications and e.status.t = Declared implies
            e.aircraft.squawk.t = Squawk7600
}

-- =============================================================================
-- MODEL CHECKING COMMANDS
-- =============================================================================

-- Check squawk assignments
check CorrectSquawk for 3 Aircraft, 3 Emergency, 5 Time

-- Check priority rules
check MaydayHasPriority for 3 Aircraft, 3 Emergency, 5 Time

-- Check CFR deployment
check CFRForFire for 2 Aircraft, 2 Emergency, 2 CFRStation, 4 Time

-- Check special squawk codes
check HijackSquawk for 2 Aircraft, 2 Emergency, 4 Time
check CommFailSquawk for 2 Aircraft, 2 Emergency, 4 Time

-- Find example of emergency handling
run {
    some t: Time |
        some e: Emergency |
            e.severity = Mayday and
            e.status.t = OnFinalApproach and
            e.requiresCFR.t = True and
            e.assignedRunway.t != none
} for 2 Aircraft, 1 Emergency, 1 Runway, 2 CFRStation, 4 Time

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
 * Correspondence:
 *   - src/atcsim/entities/emergency.py (Emergency, EmergencyType, EmergencySeverity, EmergencyStatus)
 *   - src/atcsim/atc/emergency.py (EmergencyHandler, ARFFNotification)
 *
 * Note: MinimumFuelAdvisory is modeled separately as it is NOT an emergency.
 * See MinimumFuelAdvisory class in entities/emergency.py.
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
-- Matches EmergencyType enum in src/atcsim/entities/emergency.py
-- =============================================================================

abstract sig EmergencyType {}

-- Engine/powerplant emergencies
one sig EngineFailureSingle extends EmergencyType {}  -- Single engine failure
one sig EngineFailureDual extends EmergencyType {}    -- Dual/all engine failure
one sig EngineFire extends EmergencyType {}           -- Engine fire
one sig EngineShutdown extends EmergencyType {}       -- Precautionary shutdown

-- Pressurization emergencies
one sig PressurizationLoss extends EmergencyType {}   -- Cabin depressurization
one sig RapidDecompression extends EmergencyType {}   -- Rapid/explosive decompression

-- Systems emergencies
one sig HydraulicFailure extends EmergencyType {}     -- Hydraulic system failure
one sig HydraulicLow extends EmergencyType {}         -- Low hydraulic pressure
one sig ElectricalFailure extends EmergencyType {}    -- Electrical system failure
one sig ElectricalSmoke extends EmergencyType {}      -- Electrical smoke/fire
one sig FlightControl extends EmergencyType {}        -- Flight control malfunction
one sig GearMalfunction extends EmergencyType {}      -- Landing gear problem

-- Fuel emergencies
one sig FuelEmergency extends EmergencyType {}        -- Declared fuel emergency
one sig FuelLeak extends EmergencyType {}             -- Fuel leak
one sig FuelImbalance extends EmergencyType {}        -- Fuel imbalance

-- Medical emergencies
one sig MedicalEmergency extends EmergencyType {}     -- Medical emergency onboard
one sig MedicalDiversion extends EmergencyType {}     -- Diversion for medical

-- Security emergencies
one sig Hijacking extends EmergencyType {}            -- Aircraft hijacking (7500)
one sig SecurityThreat extends EmergencyType {}       -- Security threat
one sig UnrulyPassenger extends EmergencyType {}      -- Unruly passenger

-- Communications emergencies
one sig NORDO extends EmergencyType {}                -- Lost communications (7600)
one sig RadioFailure extends EmergencyType {}         -- Partial radio failure (7600)

-- Weather/environmental emergencies
one sig Icing extends EmergencyType {}                -- Severe icing
one sig Windshear extends EmergencyType {}            -- Windshear encounter
one sig TurbulenceSevere extends EmergencyType {}     -- Severe turbulence
one sig BirdStrike extends EmergencyType {}           -- Bird strike

-- Structural emergencies
one sig StructuralDamage extends EmergencyType {}     -- Structural damage
one sig CargoFire extends EmergencyType {}            -- Cargo compartment fire
one sig CabinFire extends EmergencyType {}            -- Cabin fire

-- Other
one sig OtherEmergency extends EmergencyType {}       -- Other emergency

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
    requiresARFF: Bool one -> Time,    -- Aircraft Rescue and Fire Fighting
    requiresMedical: Bool one -> Time,
    priority: Int one -> Time          -- 1 = highest
}

-- EmergencyStatus matches EmergencyStatus enum in src/atcsim/entities/emergency.py
abstract sig EmergencyStatus {}
one sig Active extends EmergencyStatus {}       -- Emergency is ongoing
one sig Handled extends EmergencyStatus {}      -- Emergency is being handled
one sig StatusResolved extends EmergencyStatus {}   -- Emergency has been resolved
one sig Cancelled extends EmergencyStatus {}    -- Emergency was cancelled (false alarm)

sig Runway {
    identifier: one RunwayId,
    isAvailable: Bool one -> Time,
    isPreferred: Bool one -> Time      -- Longest/widest for emergencies
}

sig RunwayId {}

-- =============================================================================
-- ARFF (AIRCRAFT RESCUE AND FIRE FIGHTING) RESOURCES
-- Matches ARFFNotification in src/atcsim/atc/emergency.py
-- =============================================================================

sig ARFFStation {
    equipment: set ARFFEquipment,
    responseTime: one Int,    -- Seconds
    isDeployed: Bool one -> Time,
    assignedTo: Emergency lone -> Time
}

abstract sig ARFFEquipment {}
one sig FireEngine extends ARFFEquipment {}
one sig RescueVehicle extends ARFFEquipment {}
one sig FoamTruck extends ARFFEquipment {}
one sig AmbulanceUnit extends ARFFEquipment {}
one sig CommandVehicle extends ARFFEquipment {}

-- =============================================================================
-- EMERGENCY-SQUAWK MAPPING
-- =============================================================================

/**
 * EmergencySquawkAssignment - Correct squawk for emergency type
 * Matches Emergency.get_recommended_squawk() in src/atcsim/entities/emergency.py
 */
pred EmergencySquawkAssignment[e: Emergency, t: Time] {
    e.status.t in (Active + Handled) implies (
        -- NORDO and RadioFailure get 7600
        (e.emergencyType in (NORDO + RadioFailure) implies
            e.aircraft.squawk.t = Squawk7600) and
        -- Hijacking gets 7500
        (e.emergencyType = Hijacking implies
            e.aircraft.squawk.t = Squawk7500) and
        -- All other emergencies get 7700
        (e.emergencyType in (EngineFailureSingle + EngineFailureDual + EngineFire + EngineShutdown +
                             PressurizationLoss + RapidDecompression +
                             HydraulicFailure + HydraulicLow + ElectricalFailure + ElectricalSmoke +
                             FlightControl + GearMalfunction +
                             FuelEmergency + FuelLeak + FuelImbalance +
                             MedicalEmergency + MedicalDiversion +
                             SecurityThreat + UnrulyPassenger +
                             Icing + Windshear + TurbulenceSevere + BirdStrike +
                             StructuralDamage + CargoFire + CabinFire + OtherEmergency) implies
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
         e1.status.t in (Active + Handled) and
         e2.status.t in (Active + Handled) and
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
    e.status.t in (Active + Handled) implies (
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
        e.status.t in (Active + Handled) implies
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
            e.status.t = Active
}

pred FuelPanPanEscalation[a: Aircraft, t: Time] {
    (a.fuelRemaining.t >= MaydayFuelThreshold[] and
     a.fuelRemaining.t < EmergencyFuelThreshold[]) implies
        some e: Emergency |
            e.aircraft = a and
            e.emergencyType = FuelEmergency and
            e.severity = PanPan and
            e.status.t = Active
}

-- =============================================================================
-- ARFF (AIRCRAFT RESCUE AND FIRE FIGHTING) REQUIREMENTS
-- Matches Emergency.requires_arff in src/atcsim/entities/emergency.py
-- =============================================================================

/**
 * ARFFRequiredForFire - Fire emergencies require ARFF standby
 */
pred ARFFRequiredForFire[e: Emergency, t: Time] {
    e.emergencyType in (EngineFire + CabinFire + CargoFire + ElectricalSmoke) implies
        e.requiresARFF.t = True
}

/**
 * ARFFRequiredForLandingGear - Gear problems require ARFF standby
 */
pred ARFFRequiredForGear[e: Emergency, t: Time] {
    e.emergencyType = GearMalfunction implies
        e.requiresARFF.t = True
}

/**
 * ARFFRequiredForDistress - DISTRESS (MAYDAY) always requires ARFF
 */
pred ARFFRequiredForDistress[e: Emergency, t: Time] {
    e.severity = Mayday implies
        e.requiresARFF.t = True
}

/**
 * ARFFRequiredTypes - All emergency types that require ARFF
 * Matches Emergency.requires_arff property
 */
pred ARFFRequired[e: Emergency, t: Time] {
    e.emergencyType in (EngineFire + EngineFailureDual + GearMalfunction +
                        HydraulicFailure + ElectricalSmoke + CargoFire + CabinFire +
                        FuelLeak + StructuralDamage + BirdStrike) implies
        e.requiresARFF.t = True
}

/**
 * MedicalRequiredForMedEmergency - Medical emergencies require ambulance
 */
pred MedicalRequired[e: Emergency, t: Time] {
    e.emergencyType in (MedicalEmergency + MedicalDiversion) implies
        e.requiresMedical.t = True
}

/**
 * ARFFDeployment - ARFF deployed when required
 */
pred ARFFDeployment[t: Time] {
    all e: Emergency |
        (e.requiresARFF.t = True and
         e.status.t = Handled) implies
            some arff: ARFFStation |
                arff.isDeployed.t = True and
                arff.assignedTo.t = e and
                FireEngine in arff.equipment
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
 * - Runway closest to ARFF station for fire
 */
pred PreferredRunwayAssignment[e: Emergency, t: Time] {
    e.status.t in (Active + Handled) implies
        some r: Runway |
            r.isAvailable.t = True and
            r.isPreferred.t = True and
            e.assignedRunway.t = r
}

/**
 * RunwayCleared - Runway cleared for emergency aircraft
 */
pred RunwayCleared[e: Emergency, t: Time] {
    e.status.t = Handled and e.assignedRunway.t != none implies
        e.assignedRunway.t.isAvailable.t = True
}

-- =============================================================================
-- SEVERITY DETERMINATION
-- =============================================================================

/**
 * SeverityMapping - Emergency type determines severity
 * Note: Initial declaration can be at ANY severity level.
 * This mapping shows typical/default severity based on type.
 */
pred SeverityMapping[e: Emergency] {
    -- MAYDAY emergencies (immediately life-threatening)
    (e.emergencyType in (EngineFailureDual + EngineFire + CabinFire + CargoFire +
                         ElectricalSmoke + Hijacking + FlightControl +
                         RapidDecompression)) implies
        e.severity = Mayday

    -- PAN PAN emergencies (urgent but not immediate danger)
    (e.emergencyType in (EngineFailureSingle + HydraulicFailure + ElectricalFailure +
                         PressurizationLoss + GearMalfunction +
                         MedicalEmergency + MedicalDiversion + FuelEmergency +
                         FuelLeak + BirdStrike + Windshear + TurbulenceSevere +
                         SecurityThreat + StructuralDamage)) implies
        e.severity = PanPan

    -- Abnormal (manageable issues)
    (e.emergencyType in (NORDO + RadioFailure)) implies
        e.severity in (PanPan + Abnormal)  -- Depends on circumstances
}

-- =============================================================================
-- STATE TRANSITIONS
-- =============================================================================

/**
 * ValidEmergencyTransitions - Emergency status progression
 * Matches EmergencyStatus enum and transition logic in entities/emergency.py
 */
pred ValidEmergencyTransitions[e: Emergency, t, t': Time] {
    t' = t.next implies
        let s = e.status.t, s' = e.status.t' |
            -- Active can go to Handled, Resolved, or Cancelled
            (s = Active implies s' in (Active + Handled + StatusResolved + Cancelled)) and
            -- Handled can go to Resolved
            (s = Handled implies s' in (Handled + StatusResolved)) and
            -- Resolved and Cancelled are terminal states
            (s = StatusResolved implies s' = StatusResolved) and
            (s = Cancelled implies s' = Cancelled)
}

-- =============================================================================
-- OPERATIONS
-- =============================================================================

/**
 * DeclareEmergency - Pilot declares emergency
 */
pred DeclareEmergency[e: Emergency, t: Time] {
    e.declaredAt = t
    e.status.t = Active
    e.priority.t = (e.severity = Mayday implies 1 else (e.severity = PanPan implies 2 else 3))
}

/**
 * AcknowledgeEmergency - ATC acknowledges and begins handling
 */
pred AcknowledgeEmergency[e: Emergency, t: Time] {
    e.status.t = Active
    e.status.t.next = Handled
    -- Assign resources based on emergency type (matches requires_arff property)
    e.emergencyType in (EngineFire + CabinFire + CargoFire + ElectricalSmoke +
                        GearMalfunction + EngineFailureDual + HydraulicFailure +
                        FuelLeak + StructuralDamage + BirdStrike) implies e.requiresARFF.t = True
    e.emergencyType in (MedicalEmergency + MedicalDiversion) implies e.requiresMedical.t = True
}

/**
 * CancelEmergency - Pilot cancels emergency (false alarm)
 */
pred CancelEmergency[e: Emergency, t: Time] {
    e.status.t = Active
    e.status.t.next = Cancelled
}

/**
 * ResolveEmergency - Emergency successfully resolved
 */
pred ResolveEmergency[e: Emergency, t: Time] {
    e.status.t in (Active + Handled)
    e.status.t.next = StatusResolved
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
 * Assert ARFF deployed for fire emergencies
 */
assert ARFFForFire {
    all t: Time | all e: Emergency |
        (e.emergencyType in (EngineFire + CabinFire + CargoFire) and
         e.status.t = Handled) implies
            e.requiresARFF.t = True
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
        e.emergencyType = Hijacking and e.status.t = Active implies
            e.aircraft.squawk.t = Squawk7500
}

/**
 * Assert comm failure squawk 7600 (NORDO or RadioFailure)
 */
assert CommFailSquawk {
    all t: Time | all e: Emergency |
        e.emergencyType in (NORDO + RadioFailure) and e.status.t = Active implies
            e.aircraft.squawk.t = Squawk7600
}

/**
 * Assert Cancelled status is terminal (cannot be reactivated)
 */
assert CancelledIsTerminal {
    all t, t': Time | all e: Emergency |
        e.status.t = Cancelled and t' = t.next implies
            e.status.t' = Cancelled
}

-- =============================================================================
-- MODEL CHECKING COMMANDS
-- =============================================================================

-- Check squawk assignments
check CorrectSquawk for 3 Aircraft, 3 Emergency, 5 Time

-- Check priority rules
check MaydayHasPriority for 3 Aircraft, 3 Emergency, 5 Time

-- Check ARFF deployment
check ARFFForFire for 2 Aircraft, 2 Emergency, 2 ARFFStation, 4 Time

-- Check special squawk codes
check HijackSquawk for 2 Aircraft, 2 Emergency, 4 Time
check CommFailSquawk for 2 Aircraft, 2 Emergency, 4 Time

-- Check terminal state
check CancelledIsTerminal for 2 Aircraft, 2 Emergency, 4 Time

-- Find example of emergency handling with ARFF
run {
    some t: Time |
        some e: Emergency |
            e.severity = Mayday and
            e.status.t = Handled and
            e.requiresARFF.t = True and
            e.assignedRunway.t != none
} for 2 Aircraft, 1 Emergency, 1 Runway, 2 ARFFStation, 4 Time

-- Find example of cancelled emergency
run {
    some t: Time |
        some e: Emergency |
            e.status.t = Cancelled
} for 2 Aircraft, 1 Emergency, 4 Time

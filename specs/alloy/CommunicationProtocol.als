/**
 * CommunicationProtocol.als - Radio Communication Protocol Specification
 *
 * Models radio communication rules, frequency assignment, and readback requirements:
 * - Frequency assignment and management
 * - Readback/hearback requirements
 * - Communication priority rules
 * - NORDO (no radio) procedures
 * - Blocking and interference
 *
 * FAA Reference: Order 7110.65 Chapter 2 (Communications)
 *
 * Correspondence: atcsim/comms/manager.py, atcsim/comms/radio.py
 */
module CommunicationProtocol

open util/ordering[Time]

-- =============================================================================
-- BASIC SIGNATURES
-- =============================================================================

sig Time {}

sig Aircraft {
    callsign: one Callsign,
    assignedFrequency: Frequency lone -> Time,
    transmitting: Bool one -> Time,
    squawk: SquawkCode one -> Time,
    communicationStatus: CommStatus one -> Time
}

sig Callsign {}

sig Controller {
    position: one PositionType,
    frequency: one Frequency,
    transmitting: Bool one -> Time,
    aircraftOnFrequency: set Aircraft -> Time
}

abstract sig PositionType {}
one sig GroundControl extends PositionType {}
one sig LocalControl extends PositionType {}   -- Tower
one sig Departure extends PositionType {}
one sig Approach extends PositionType {}
one sig Center extends PositionType {}
one sig Clearance extends PositionType {}

sig Frequency {
    value: one Int,           -- MHz * 1000 (e.g., 118500 = 118.500)
    isPrimary: one Bool,
    isEmergency: one Bool     -- 121.5 MHz
}

sig SquawkCode {
    code: one Int             -- 0000-7777 octal
}

abstract sig CommStatus {}
one sig NormalComm extends CommStatus {}
one sig LostComm extends CommStatus {}        -- NORDO
one sig ReducedComm extends CommStatus {}     -- Partial comm failure
one sig CommEmergency extends CommStatus {}

abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- MESSAGES AND TRANSMISSIONS
-- =============================================================================

abstract sig Message {
    sender: one (Aircraft + Controller),
    frequency: one Frequency,
    sentAt: one Time,
    received: Bool one -> Time,
    requiresReadback: one Bool
}

sig Clearance extends Message {
    aircraft: one Aircraft,
    clearanceType: one ClearanceType,
    readbackCorrect: Bool one -> Time
}

sig Readback extends Message {
    originalClearance: one Clearance
}

sig Acknowledgment extends Message {}

sig TrafficCall extends Message {
    targetAircraft: one Aircraft,
    trafficInfo: one TrafficInfo
}

abstract sig ClearanceType {}
one sig TakeoffClearanceType extends ClearanceType {}
one sig LandingClearanceType extends ClearanceType {}
one sig TaxiClearanceType extends ClearanceType {}
one sig AltitudeClearanceType extends ClearanceType {}
one sig HeadingClearanceType extends ClearanceType {}
one sig SpeedClearanceType extends ClearanceType {}
one sig HoldingClearanceType extends ClearanceType {}
one sig FrequencyChange extends ClearanceType {}

sig TrafficInfo {}

-- =============================================================================
-- SPECIAL FREQUENCIES
-- =============================================================================

/**
 * Emergency frequency: 121.5 MHz (guard)
 */
fun EmergencyFreqValue[]: Int { 121500 }

/**
 * Military emergency: 243.0 MHz
 */
fun MilitaryEmergencyFreqValue[]: Int { 243000 }

-- =============================================================================
-- SPECIAL SQUAWK CODES
-- =============================================================================

/**
 * Emergency squawk codes
 */
fun Squawk7700[]: Int { 7700 }  -- General emergency
fun Squawk7600[]: Int { 7600 }  -- Lost communications
fun Squawk7500[]: Int { 7500 }  -- Hijacking
fun Squawk1200[]: Int { 1200 }  -- VFR

-- =============================================================================
-- FREQUENCY ASSIGNMENT RULES
-- =============================================================================

/**
 * SingleFrequencyAssignment - Aircraft on one frequency at a time
 */
pred SingleFrequencyAssignment[a: Aircraft, t: Time] {
    lone a.assignedFrequency.t
}

fact SingleFrequencyAssignmentAlways {
    all t: Time | all a: Aircraft | SingleFrequencyAssignment[a, t]
}

/**
 * ControllerOwnsFrequency - Each frequency has one controller
 */
pred ControllerOwnsFrequency[f: Frequency] {
    one c: Controller | c.frequency = f
}

/**
 * AircraftOnControllerFrequency - Aircraft's frequency matches controller's
 */
pred AircraftOnControllerFrequency[a: Aircraft, c: Controller, t: Time] {
    a in c.aircraftOnFrequency.t implies
        a.assignedFrequency.t = c.frequency
}

fact AircraftOnControllerFrequencyAlways {
    all t: Time | all a: Aircraft | all c: Controller |
        AircraftOnControllerFrequency[a, c, t]
}

-- =============================================================================
-- READBACK REQUIREMENTS
-- =============================================================================

/**
 * ReadbackRequired - Certain clearances require readback
 *
 * FAA 7110.65: Runway assignments, headings, altitude, speed require readback
 */
pred ReadbackRequired[m: Clearance] {
    m.clearanceType in (TakeoffClearanceType + LandingClearanceType +
                        AltitudeClearanceType + HeadingClearanceType +
                        SpeedClearanceType + HoldingClearanceType) implies
        m.requiresReadback = True
}

/**
 * ReadbackMustMatch - Readback must match original clearance
 */
pred ReadbackMustMatch[c: Clearance, r: Readback, t: Time] {
    r.originalClearance = c implies
        c.readbackCorrect.t = True
}

/**
 * CorrectReadbackBeforeExecution - Correct readback before action
 */
pred CorrectReadbackBeforeExecution[c: Clearance, t: Time] {
    c.requiresReadback = True and c.received.t = True implies
        some r: Readback |
            r.originalClearance = c and
            c.readbackCorrect.t = True
}

-- =============================================================================
-- TRANSMISSION RULES
-- =============================================================================

/**
 * NoSimultaneousTransmission - Prevent blocking on same frequency
 */
pred NoSimultaneousTransmission[f: Frequency, t: Time] {
    let transmitters = {a: Aircraft | a.assignedFrequency.t = f and a.transmitting.t = True} +
                       {c: Controller | c.frequency = f and c.transmitting.t = True} |
        #transmitters <= 1
}

/**
 * ControllerPriority - Controller has priority over aircraft
 */
pred ControllerPriority[c: Controller, a: Aircraft, t: Time] {
    (c.frequency = a.assignedFrequency.t and
     c.transmitting.t = True) implies
        a.transmitting.t = False
}

/**
 * EmergencyPriority - Emergency traffic has priority
 */
pred EmergencyPriority[a: Aircraft, t: Time] {
    a.squawk.t.code = Squawk7700[] implies
        -- Aircraft gets transmission priority
        all other: Aircraft |
            other != a and other.assignedFrequency.t = a.assignedFrequency.t implies
                other.transmitting.t = False or a.transmitting.t = True
}

-- =============================================================================
-- LOST COMMUNICATIONS (NORDO)
-- =============================================================================

/**
 * NORDOProcedure - Lost comm aircraft squawks 7600
 */
pred NORDOProcedure[a: Aircraft, t: Time] {
    a.communicationStatus.t = LostComm implies
        a.squawk.t.code = Squawk7600[]
}

fact NORDOProcedureAlways {
    all t: Time | all a: Aircraft | NORDOProcedure[a, t]
}

/**
 * NORDOGuardFrequency - NORDO aircraft should monitor guard
 */
pred NORDOGuardFrequency[a: Aircraft, t: Time] {
    a.communicationStatus.t = LostComm implies
        -- Aircraft should monitor 121.5 (simplified as checking squawk)
        a.squawk.t.code = Squawk7600[]
}

-- =============================================================================
-- FREQUENCY CHANGE PROCEDURES
-- =============================================================================

/**
 * FrequencyChangeAcknowledged - Acknowledge frequency change before switching
 */
pred FrequencyChangeAcknowledged[a: Aircraft, oldFreq: Frequency, newFreq: Frequency, t: Time] {
    (a.assignedFrequency.t = oldFreq and a.assignedFrequency.(t.next) = newFreq) implies
        -- Must have acknowledged frequency change clearance
        some fc: Clearance |
            fc.clearanceType = FrequencyChange and
            fc.aircraft = a and
            fc.readbackCorrect.t = True
}

/**
 * CheckInOnNewFrequency - Report on new frequency
 */
pred CheckInOnNewFrequency[a: Aircraft, newFreq: Frequency, t, t': Time] {
    (t' = t.next and a.assignedFrequency.t' = newFreq and
     a.assignedFrequency.t != newFreq) implies
        -- Aircraft should transmit check-in
        a.transmitting.t' = True
}

-- =============================================================================
-- STANDARD PHRASEOLOGY
-- =============================================================================

/**
 * CallsignUsage - Callsign used in transmissions
 * (Simplified: all messages must have valid sender)
 */
pred CallsignUsage[m: Message] {
    m.sender != none
}

-- =============================================================================
-- OPERATIONS
-- =============================================================================

/**
 * TransmitClearance - Controller transmits clearance
 */
pred TransmitClearance[c: Controller, clr: Clearance, t: Time] {
    clr.sender = c
    clr.frequency = c.frequency
    clr.sentAt = t
    c.transmitting.t = True
    -- Target aircraft must be on controller's frequency
    clr.aircraft.assignedFrequency.t = c.frequency
}

/**
 * TransmitReadback - Aircraft transmits readback
 */
pred TransmitReadback[a: Aircraft, rb: Readback, t: Time] {
    rb.sender = a
    rb.frequency = a.assignedFrequency.t
    rb.sentAt = t
    a.transmitting.t = True
    -- Original clearance must have been received
    rb.originalClearance.received.t = True
}

/**
 * ConfirmReadback - Controller confirms correct readback
 */
pred ConfirmReadback[c: Controller, clr: Clearance, t: Time] {
    some rb: Readback |
        rb.originalClearance = clr and
        rb.received.t = True implies
            clr.readbackCorrect.(t.next) = True
}

-- =============================================================================
-- ASSERTIONS
-- =============================================================================

/**
 * Assert single frequency per aircraft
 */
assert SingleFrequency {
    all t: Time | all a: Aircraft | SingleFrequencyAssignment[a, t]
}

/**
 * Assert NORDO squawk
 */
assert NORDOSquawk {
    all t: Time | all a: Aircraft | NORDOProcedure[a, t]
}

/**
 * Assert aircraft on controller frequency
 */
assert OnControllerFreq {
    all t: Time | all a: Aircraft | all c: Controller |
        AircraftOnControllerFrequency[a, c, t]
}

/**
 * Assert readback required for critical clearances
 */
assert CriticalReadback {
    all c: Clearance |
        c.clearanceType in (TakeoffClearanceType + LandingClearanceType +
                            AltitudeClearanceType) implies
            c.requiresReadback = True
}

-- =============================================================================
-- MODEL CHECKING COMMANDS
-- =============================================================================

-- Check single frequency
check SingleFrequency for 3 Aircraft, 2 Controller, 3 Frequency, 4 Time

-- Check NORDO procedure
check NORDOSquawk for 3 Aircraft, 4 Time

-- Check controller frequency assignment
check OnControllerFreq for 3 Aircraft, 2 Controller, 3 Frequency, 4 Time

-- Find example of clearance with readback
run {
    some t: Time |
        some clr: Clearance |
            clr.requiresReadback = True and
            clr.readbackCorrect.t = True and
            some rb: Readback |
                rb.originalClearance = clr
} for 2 Aircraft, 1 Controller, 1 Frequency, 1 Clearance, 1 Readback, 3 Time

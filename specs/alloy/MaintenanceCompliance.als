/*
 * MaintenanceCompliance.als
 *
 * Alloy specification for aircraft maintenance compliance constraints.
 * Models structural relationships between aircraft, maintenance checks,
 * MEL items, and airworthiness directives.
 *
 * References:
 * - 14 CFR Part 43: Maintenance, Preventive Maintenance, Alterations
 * - 14 CFR 121.367: Maintenance Programs
 * - 14 CFR 121.628: Inoperable Instruments and Equipment (MEL)
 * - 14 CFR Part 39: Airworthiness Directives
 */

module MaintenanceCompliance

open util/ordering[Time]

/* =========================================================================
 * SIGNATURES - Basic Types
 * ========================================================================= */

sig Time {}

sig TailNumber {}

sig AircraftType {}

-- Identifier types (Alloy doesn't have built-in String)
sig ItemNumber {}       -- MEL item numbers
sig ADNumber {}         -- Airworthiness directive numbers
sig FacilityId {}       -- MRO facility identifiers
sig Location {}         -- Location identifiers
sig WorkPackageId {}    -- Work package identifiers

/* =========================================================================
 * AIRCRAFT
 * ========================================================================= */

abstract sig DispatchStatus {}
one sig Available, AOG, InMaintenance, Grounded extends DispatchStatus {}

sig Aircraft {
    tailNumber: one TailNumber,
    aircraftType: one AircraftType,
    dispatchStatus: DispatchStatus one -> Time,
    totalHours: Int one -> Time,
    totalCycles: Int one -> Time,
    melItems: set MELItem -> Time,
    openADs: set AirworthinessDirective -> Time,
    maintenanceRecord: one MaintenanceRecord
}

/* =========================================================================
 * MAINTENANCE CHECKS
 * ========================================================================= */

abstract sig CheckType {}
one sig ACheck, BCheck, CCheck, DCheck extends CheckType {}

sig MaintenanceRecord {
    aircraft: one Aircraft,
    hoursSinceACheck: Int one -> Time,
    hoursSinceCCheck: Int one -> Time,
    hoursSinceDCheck: Int one -> Time,
    daysSinceACheck: Int one -> Time,
    daysSinceCCheck: Int one -> Time,
    daysSinceDCheck: Int one -> Time,
    lastACheckDate: lone Time,
    lastCCheckDate: lone Time,
    lastDCheckDate: lone Time
}

sig CheckInterval {
    checkType: one CheckType,
    aircraftType: one AircraftType,
    maxHours: one Int,
    maxCycles: one Int,
    maxDays: one Int,
    typicalDurationHours: one Int,
    requiresHangar: one Bool
}

abstract sig Bool {}
one sig True, False extends Bool {}

/* =========================================================================
 * MINIMUM EQUIPMENT LIST (MEL)
 * ========================================================================= */

abstract sig MELCategory {}
one sig CatA, CatB, CatC, CatD extends MELCategory {}

sig MELItem {
    itemNumber: one ItemNumber,
    ataChapter: one Int,
    category: one MELCategory,
    aircraft: one Aircraft,
    deferredAt: one Time,
    expiresAt: one Time,
    isActive: Bool one -> Time
}

/* Helper: Get repair interval for MEL category */
fun melIntervalDays[cat: MELCategory]: Int {
    cat = CatA => 3 else
    cat = CatB => 3 else
    cat = CatC => 10 else
    120  -- CatD
}

/* =========================================================================
 * AIRWORTHINESS DIRECTIVES
 * ========================================================================= */

abstract sig ADPriority {}
one sig Routine, Priority, Emergency extends ADPriority {}

sig AirworthinessDirective {
    adNumber: one ADNumber,
    applicableTypes: set AircraftType,
    priority: one ADPriority,
    requiresGrounding: one Bool,
    isEmergency: one Bool
}

sig ADComplianceRecord {
    ad: one AirworthinessDirective,
    aircraft: one Aircraft,
    compliedAt: lone Time,
    isComplied: Bool one -> Time
}

/* =========================================================================
 * MRO FACILITIES
 * ========================================================================= */

sig MROFacility {
    facilityId: one FacilityId,
    location: one Location,
    hangarCapacity: one Int,
    currentAircraft: set Aircraft -> Time
}

sig WorkPackage {
    wpId: one WorkPackageId,
    aircraft: one Aircraft,
    facility: one MROFacility,
    checkType: one CheckType,
    scheduledStart: one Time,
    scheduledEnd: one Time,
    status: WorkPackageStatus one -> Time
}

abstract sig WorkPackageStatus {}
one sig Planned, Scheduled, InProgress, Completed, Cancelled extends WorkPackageStatus {}

/* =========================================================================
 * SAFETY CONSTRAINTS
 * ========================================================================= */

/*
 * SAFETY-1: No Dispatch With Overdue Check
 *
 * An aircraft cannot be in Available status if any maintenance check is overdue.
 * Per 14 CFR 121.367 - maintenance program compliance.
 */
pred noDispatchWithOverdueCheck[t: Time] {
    all a: Aircraft, mr: a.maintenanceRecord |
        let status = a.dispatchStatus.t |
        let hoursA = mr.hoursSinceACheck.t |
        let hoursC = mr.hoursSinceCCheck.t |
        let hoursD = mr.hoursSinceDCheck.t |
        -- If any check is overdue (simplified threshold)
        (hoursA > 500 or hoursC > 5000 or hoursD > 25000) =>
            status in (AOG + InMaintenance + Grounded)
}

/*
 * SAFETY-2: MEL Expiration Enforced
 *
 * An aircraft cannot dispatch with expired MEL items.
 * Per 14 CFR 121.628 - inoperable instruments and equipment.
 */
pred melExpirationEnforced[t: Time] {
    all a: Aircraft |
        some mel: a.melItems.t |
            mel.isActive.t = True and
            lte[mel.expiresAt, t]
        =>
            a.dispatchStatus.t in (AOG + Grounded)
}

/*
 * SAFETY-3: AD Compliance Required
 *
 * Aircraft with non-compliant grounding ADs cannot dispatch.
 * Per 14 CFR Part 39 - Airworthiness Directives.
 */
pred adComplianceRequired[t: Time] {
    all a: Aircraft |
        some ad: a.openADs.t |
            ad.requiresGrounding = True
        =>
            a.dispatchStatus.t = Grounded
}

/*
 * SAFETY-4: Emergency AD Grounding
 *
 * Emergency ADs must be complied with immediately - aircraft grounded.
 */
pred emergencyADGrounding[t: Time] {
    all a: Aircraft |
        some ad: a.openADs.t |
            ad.isEmergency = True
        =>
            a.dispatchStatus.t in (Grounded + InMaintenance)
}

/*
 * Combined Safety Invariant
 */
pred safetyInvariant[t: Time] {
    noDispatchWithOverdueCheck[t]
    melExpirationEnforced[t]
    adComplianceRequired[t]
    emergencyADGrounding[t]
}

/* =========================================================================
 * STRUCTURAL CONSTRAINTS
 * ========================================================================= */

/*
 * Aircraft has exactly one maintenance record
 */
fact aircraftMaintenanceRecordBijection {
    all a: Aircraft | one mr: MaintenanceRecord | mr.aircraft = a
    all mr: MaintenanceRecord | one a: Aircraft | mr.aircraft = a
}

/*
 * MEL items belong to exactly one aircraft
 */
fact melItemBelongsToOneAircraft {
    all mel: MELItem | one a: Aircraft | mel.aircraft = a
}

/*
 * Work packages assigned to valid facilities
 */
fact workPackageValidFacility {
    all wp: WorkPackage |
        wp.aircraft in wp.facility.currentAircraft.(wp.scheduledStart)
}

/*
 * Check intervals defined for each aircraft type and check type
 */
fact checkIntervalsDefined {
    all at: AircraftType, ct: CheckType |
        some ci: CheckInterval |
            ci.aircraftType = at and ci.checkType = ct
}

/*
 * MRO capacity not exceeded
 */
pred mroCapacityRespected[t: Time] {
    all f: MROFacility |
        #(f.currentAircraft.t) <= f.hangarCapacity
}

/*
 * Aircraft can only be in one MRO facility at a time
 */
fact aircraftSingleFacility {
    all t: Time, a: Aircraft |
        lone f: MROFacility | a in f.currentAircraft.t
}

/*
 * MEL expiration is after deferral
 */
fact melExpirationAfterDeferral {
    all mel: MELItem | lt[mel.deferredAt, mel.expiresAt]
}

/*
 * AD applicability constraint
 */
fact adApplicability {
    all a: Aircraft, ad: a.openADs.Time |
        a.aircraftType in ad.applicableTypes
}

/* =========================================================================
 * MEL CATEGORY CONSTRAINTS
 * ========================================================================= */

/*
 * Category A MEL items must be cleared before next flight
 * (simplified: within 3 days)
 */
pred categoryAMELConstraint[t: Time] {
    all a: Aircraft |
        all mel: a.melItems.t |
            mel.category = CatA and mel.isActive.t = True
        =>
            -- If Cat A item exists, aircraft should not dispatch
            -- until cleared (enforced by melExpirationEnforced)
            True
}

/* =========================================================================
 * CHECK HIERARCHY
 * ========================================================================= */

/*
 * D-check resets all lower check counters
 * C-check resets A-check counter
 */
pred checkHierarchy {
    -- This is a constraint on the state transitions, not static structure
    -- In Alloy, we model this as: if D-check completed, all counters are 0
    True
}

/* =========================================================================
 * ASSERTIONS
 * ========================================================================= */

/*
 * Assert: Safety invariant holds for all times
 */
assert SafetyInvariantHolds {
    all t: Time | safetyInvariant[t]
}

/*
 * Assert: MRO capacity always respected
 */
assert MROCapacityAlwaysRespected {
    all t: Time | mroCapacityRespected[t]
}

/*
 * Assert: Aircraft in maintenance has valid work package
 */
assert InMaintenanceHasWorkPackage {
    all t: Time, a: Aircraft |
        a.dispatchStatus.t = InMaintenance =>
            some wp: WorkPackage |
                wp.aircraft = a and
                wp.status.t in (Scheduled + InProgress)
}

/* =========================================================================
 * PREDICATES FOR ANALYSIS
 * ========================================================================= */

/*
 * Find scenario where aircraft must be grounded
 */
pred findGroundingScenario {
    some t: Time, a: Aircraft |
        a.dispatchStatus.t = Grounded and
        (some a.openADs.t or some mel: a.melItems.t | mel.isActive.t = True)
}

/*
 * Find scenario with MEL items expiring soon
 */
pred findMELExpiringScenario {
    some t: Time, a: Aircraft |
        some mel: a.melItems.t |
            mel.isActive.t = True
}

/* =========================================================================
 * RUN COMMANDS
 * ========================================================================= */

-- Check safety invariant holds
check SafetyInvariantHolds for 5 Aircraft, 10 Time, 5 MELItem, 3 AirworthinessDirective

-- Check MRO capacity
check MROCapacityAlwaysRespected for 5 Aircraft, 10 Time, 2 MROFacility

-- Find example with grounding
run findGroundingScenario for 3 Aircraft, 5 Time, 2 AirworthinessDirective

-- Find MEL scenario
run findMELExpiringScenario for 3 Aircraft, 5 Time, 3 MELItem

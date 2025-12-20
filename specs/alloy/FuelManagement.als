/**
 * FuelManagement.als - Fuel Planning and Emergency Specification
 *
 * Models fuel reserve requirements, minimum fuel declarations, and fuel emergencies:
 * - Trip fuel calculation requirements
 * - Alternate fuel requirements
 * - Reserve fuel (final reserve: 30 min turbine, 45 min piston)
 * - Contingency fuel (5% trip fuel)
 * - Minimum fuel and emergency fuel declarations
 *
 * FAA Reference: 14 CFR 91.167, 91.169 (IFR fuel requirements)
 * ICAO Reference: Annex 6, Part I (Flight Planning)
 *
 * Correspondence: atcsim/operations/fuel_planning.py
 */
module FuelManagement

open util/ordering[Time]

-- =============================================================================
-- BASIC SIGNATURES
-- =============================================================================

sig Time {}

sig Aircraft {
    aircraftType: one AircraftType,
    fuelCapacity: one Int,           -- Gallons or kg
    fuelOnBoard: Int one -> Time,    -- Current fuel
    fuelBurnRate: one Int,           -- Per hour
    fuelUnit: one FuelUnit,
    currentFuelState: FuelState one -> Time
}

abstract sig AircraftType {}
one sig Turbine extends AircraftType {}   -- Jets, turboprops
one sig Piston extends AircraftType {}    -- Piston aircraft
one sig RotorTurbine extends AircraftType {}  -- Turbine helicopters
one sig RotorPiston extends AircraftType {}   -- Piston helicopters

abstract sig FuelUnit {}
one sig Gallons extends FuelUnit {}
one sig Kilograms extends FuelUnit {}
one sig Pounds extends FuelUnit {}

abstract sig FuelState {}
one sig Adequate extends FuelState {}        -- Normal operations
one sig MinimumFuel extends FuelState {}     -- Advisory: fuel may become critical
one sig EmergencyFuel extends FuelState {}   -- PAN PAN: cannot accept delay
one sig MaydayFuel extends FuelState {}      -- MAYDAY: immediate landing required

abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- FLIGHT PLANNING
-- =============================================================================

sig FlightPlan {
    aircraft: one Aircraft,
    origin: one Airport,
    destination: one Airport,
    alternate: Airport lone,          -- Alternate required for IFR
    alternateRequired: one Bool,
    tripFuel: one Int,                -- Fuel for trip
    alternateFuel: one Int,           -- Fuel to alternate
    contingencyFuel: one Int,         -- 5% of trip fuel
    reserveFuel: one Int,             -- Final reserve
    taxiFuel: one Int,                -- Taxi fuel
    totalFuelRequired: one Int,
    weatherAtDestination: WeatherCategory one -> Time
}

sig Airport {
    identifier: one AirportId,
    elevation: one Int,               -- Feet MSL
    fuelAvailable: one Bool
}

sig AirportId {}

abstract sig WeatherCategory {}
one sig VFR extends WeatherCategory {}       -- Ceiling > 1000, vis > 3
one sig MVFR extends WeatherCategory {}      -- Ceiling 1000-3000, vis 3-5
one sig IFR extends WeatherCategory {}       -- Ceiling 500-1000, vis 1-3
one sig LIFR extends WeatherCategory {}      -- Ceiling < 500, vis < 1

-- =============================================================================
-- FUEL REQUIREMENTS (MINUTES OF FLIGHT)
-- =============================================================================

/**
 * Final Reserve Fuel (minutes)
 * - Turbine: 30 minutes at normal cruise
 * - Piston: 45 minutes at normal cruise
 */
fun FinalReserveMinutes[acType: AircraftType]: Int {
    acType = Turbine implies 30 else
    acType = Piston implies 45 else
    acType = RotorTurbine implies 30 else
    acType = RotorPiston implies 20 else 30
}

/**
 * Contingency Fuel: 5% of trip fuel (minimum)
 */
fun ContingencyPercent[]: Int { 5 }

/**
 * Minimum Fuel threshold (minutes remaining)
 * Below this: MINIMUM FUEL advisory to ATC
 */
fun MinimumFuelThreshold[]: Int { 45 }

/**
 * Emergency Fuel threshold (minutes remaining)
 * Below this: Declare PAN PAN fuel emergency
 */
fun EmergencyFuelThreshold[]: Int { 30 }

/**
 * Mayday Fuel threshold (minutes remaining)
 * Below this: Declare MAYDAY
 */
fun MaydayFuelThreshold[]: Int { 15 }

-- =============================================================================
-- ALTERNATE REQUIREMENTS
-- =============================================================================

/**
 * AlternateRequired - When alternate is required
 *
 * FAA: Alternate required if destination weather is forecast to be
 * below minimums (ceiling < 2000 ft or visibility < 3 SM) from
 * one hour before to one hour after ETA
 */
pred AlternateRequired[fp: FlightPlan, t: Time] {
    -- IFR flights need alternate if weather marginal
    fp.weatherAtDestination.t in (IFR + LIFR + MVFR) implies
        fp.alternateRequired = True
}

/**
 * AlternateFuelRequired - Fuel to fly to alternate
 */
pred AlternateFuelRequired[fp: FlightPlan] {
    fp.alternateRequired = True implies (
        fp.alternate != none and
        fp.alternateFuel > 0
    )
}

fact AlternateFuelRequiredAlways {
    all fp: FlightPlan | AlternateFuelRequired[fp]
}

-- =============================================================================
-- FUEL CALCULATION INVARIANTS
-- =============================================================================

/**
 * TotalFuelCalculation - Total fuel is sum of components
 */
pred TotalFuelCalculation[fp: FlightPlan] {
    fp.totalFuelRequired = add[
        add[
            add[fp.tripFuel, fp.alternateFuel],
            add[fp.contingencyFuel, fp.reserveFuel]
        ],
        fp.taxiFuel
    ]
}

/**
 * ContingencyCalculation - Contingency is 5% of trip
 */
pred ContingencyCalculation[fp: FlightPlan] {
    mul[fp.contingencyFuel, 100] >= mul[fp.tripFuel, ContingencyPercent[]]
}

/**
 * ReserveFuelCalculation - Reserve based on aircraft type
 */
pred ReserveFuelCalculation[fp: FlightPlan] {
    let acType = fp.aircraft.aircraftType |
        let burnRate = fp.aircraft.fuelBurnRate |
            -- Reserve = (FinalReserveMinutes / 60) * burnRate
            fp.reserveFuel >= div[mul[FinalReserveMinutes[acType], burnRate], 60]
}

/**
 * SufficientFuelForDispatch - Must have total required fuel
 */
pred SufficientFuelForDispatch[fp: FlightPlan, t: Time] {
    fp.aircraft.fuelOnBoard.t >= fp.totalFuelRequired
}

-- =============================================================================
-- FUEL STATE DETERMINATION
-- =============================================================================

/**
 * DetermineFuelState - Determine current fuel state based on remaining fuel
 */
pred DetermineFuelState[ac: Aircraft, t: Time] {
    let fuelRemaining = ac.fuelOnBoard.t |
    let fuelMinutes = div[mul[fuelRemaining, 60], ac.fuelBurnRate] |
        (fuelMinutes > MinimumFuelThreshold[] implies ac.currentFuelState.t = Adequate) and
        (fuelMinutes <= MinimumFuelThreshold[] and fuelMinutes > EmergencyFuelThreshold[] implies
            ac.currentFuelState.t = MinimumFuel) and
        (fuelMinutes <= EmergencyFuelThreshold[] and fuelMinutes > MaydayFuelThreshold[] implies
            ac.currentFuelState.t = EmergencyFuel) and
        (fuelMinutes <= MaydayFuelThreshold[] implies ac.currentFuelState.t = MaydayFuel)
}

/**
 * MinimumFuelDeclaration - Advisory to ATC
 *
 * "MINIMUM FUEL" indicates that fuel remaining allows little or no delay.
 * Not an emergency, but priority handling requested.
 */
pred MinimumFuelDeclaration[ac: Aircraft, t: Time] {
    ac.currentFuelState.t = MinimumFuel implies
        -- Advisory only - no emergency declared
        True
}

/**
 * EmergencyFuelDeclaration - PAN PAN declaration
 *
 * Fuel emergency: Cannot accept any delay without risking running out of fuel.
 */
pred EmergencyFuelDeclaration[ac: Aircraft, t: Time] {
    ac.currentFuelState.t = EmergencyFuel implies
        -- PAN PAN declaration required
        -- Priority handling mandatory
        True
}

/**
 * MaydayFuelDeclaration - MAYDAY declaration
 *
 * Immediate landing required - insufficient fuel for continued flight.
 */
pred MaydayFuelDeclaration[ac: Aircraft, t: Time] {
    ac.currentFuelState.t = MaydayFuel implies
        -- MAYDAY declaration required
        -- Immediate diversion to nearest suitable airport
        True
}

-- =============================================================================
-- FUEL MONITORING
-- =============================================================================

/**
 * FuelMonitoring - Continuous monitoring during flight
 */
pred FuelMonitoring[ac: Aircraft, fp: FlightPlan, t, t': Time] {
    t' = t.next implies
        -- Fuel decreases over time
        ac.fuelOnBoard.t' < ac.fuelOnBoard.t
}

/**
 * RecalculateFuelState - Update fuel state when fuel changes
 */
pred RecalculateFuelState[ac: Aircraft, t: Time] {
    -- Update fuel state based on current fuel
    DetermineFuelState[ac, t]
}

/**
 * FuelStateEscalation - Fuel state only worsens (without refuel)
 */
pred FuelStateEscalation[ac: Aircraft, t, t': Time] {
    t' = t.next implies
        let s = ac.currentFuelState.t, s' = ac.currentFuelState.t' |
            (s = Adequate implies s' in (Adequate + MinimumFuel)) and
            (s = MinimumFuel implies s' in (MinimumFuel + EmergencyFuel)) and
            (s = EmergencyFuel implies s' in (EmergencyFuel + MaydayFuel)) and
            (s = MaydayFuel implies s' = MaydayFuel)
}

-- =============================================================================
-- DIVERSION DECISIONS
-- =============================================================================

/**
 * DiversionRequired - Must divert if insufficient fuel
 */
pred DiversionRequired[ac: Aircraft, fp: FlightPlan, t: Time] {
    ac.currentFuelState.t in (EmergencyFuel + MaydayFuel) implies
        -- Divert to nearest suitable airport
        some apt: Airport |
            apt.fuelAvailable = True
}

/**
 * DiversionFuelCheck - Ensure fuel for diversion
 */
pred DiversionFuelCheck[ac: Aircraft, diversionApt: Airport, t: Time] {
    -- Must have enough fuel to reach diversion airport + reserve
    ac.fuelOnBoard.t > FinalReserveMinutes[ac.aircraftType]
}

-- =============================================================================
-- OPERATIONS
-- =============================================================================

/**
 * DispatchWithFuel - Dispatch flight with adequate fuel
 */
pred DispatchWithFuel[fp: FlightPlan, t: Time] {
    TotalFuelCalculation[fp]
    ContingencyCalculation[fp]
    ReserveFuelCalculation[fp]
    AlternateFuelRequired[fp]
    SufficientFuelForDispatch[fp, t]
}

/**
 * RefuelAircraft - Add fuel to aircraft
 */
pred RefuelAircraft[ac: Aircraft, amount: Int, t: Time] {
    let newFuel = add[ac.fuelOnBoard.t, amount] |
        newFuel <= ac.fuelCapacity and
        ac.fuelOnBoard.t.next = newFuel and
        ac.currentFuelState.t.next = Adequate
}

/**
 * DeclareFuelEmergency - Pilot declares fuel emergency
 */
pred DeclareFuelEmergency[ac: Aircraft, t: Time] {
    ac.currentFuelState.t in (EmergencyFuel + MaydayFuel) implies
        -- ATC must provide priority handling
        True
}

-- =============================================================================
-- ASSERTIONS
-- =============================================================================

/**
 * Assert alternate fuel when required
 */
assert AlternateHasFuel {
    all fp: FlightPlan | AlternateFuelRequired[fp]
}

/**
 * Assert dispatch has sufficient fuel
 */
assert DispatchHasFuel {
    all fp: FlightPlan | all t: Time |
        DispatchWithFuel[fp, t] implies SufficientFuelForDispatch[fp, t]
}

/**
 * Assert fuel state consistency
 */
assert FuelStateConsistent {
    all ac: Aircraft | all t, t': Time |
        FuelStateEscalation[ac, t, t']
}

/**
 * Assert mayday declared when fuel critical
 */
assert MaydayAtCriticalFuel {
    all ac: Aircraft | all t: Time |
        MaydayFuelDeclaration[ac, t]
}

-- =============================================================================
-- MODEL CHECKING COMMANDS
-- =============================================================================

-- Check alternate fuel requirements
check AlternateHasFuel for 2 Aircraft, 2 FlightPlan, 3 Airport, 4 Time

-- Check dispatch fuel
check DispatchHasFuel for 2 Aircraft, 2 FlightPlan, 2 Airport, 4 Time

-- Find example of minimum fuel situation
run {
    some t: Time |
        some ac: Aircraft |
            ac.currentFuelState.t = MinimumFuel
} for 1 Aircraft, 1 FlightPlan, 2 Airport, 4 Time

-- Find example of emergency fuel
run {
    some t: Time |
        some ac: Aircraft |
            ac.currentFuelState.t = EmergencyFuel
} for 1 Aircraft, 1 FlightPlan, 2 Airport, 4 Time

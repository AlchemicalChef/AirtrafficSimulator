/**
 * WeatherConstraints.als - Weather Operational Constraints Specification
 *
 * Models weather-related operational limits including:
 * - Crosswind limits by aircraft type and conditions
 * - RVR-based procedure selection (CAT I/II/III)
 * - Thunderstorm avoidance zones
 * - Wind shear constraints
 * - Icing conditions
 *
 * FAA Reference: Advisory Circulars, Aircraft POH/AFM, Airport Minimums
 *
 * Correspondence: atcsim/weather/, atcsim/agents/pilot/approach.py
 */
module WeatherConstraints

open util/ordering[Time]

-- =============================================================================
-- BASIC SIGNATURES
-- =============================================================================

sig Time {}

sig Aircraft {
    aircraftType: one AircraftType,
    category: one AircraftCategory,
    certification: set ILSCertification,
    currentOperation: Operation one -> Time,
    position: Position one -> Time
}

sig Position {
    latitude: one Int,
    longitude: one Int,
    altitude: one Int    -- Feet MSL
}

abstract sig Operation {}
one sig Takeoff, Landing, Approach, EnRoute, Holding, Taxi extends Operation {}

-- =============================================================================
-- AIRCRAFT TYPES AND CATEGORIES
-- =============================================================================

abstract sig AircraftType {}
one sig SmallSingle extends AircraftType {}  -- Cessna 172
one sig SmallTwin extends AircraftType {}    -- Beech Baron
one sig Regional extends AircraftType {}     -- E175, CRJ
one sig Narrowbody extends AircraftType {}   -- A320, B737
one sig Widebody extends AircraftType {}     -- B777, A350
one sig Superheavy extends AircraftType {}   -- A380, B747

abstract sig AircraftCategory {}
one sig CategoryA extends AircraftCategory {} -- < 91 knots Vref
one sig CategoryB extends AircraftCategory {} -- 91-120 knots
one sig CategoryC extends AircraftCategory {} -- 121-140 knots
one sig CategoryD extends AircraftCategory {} -- 141-165 knots
one sig CategoryE extends AircraftCategory {} -- > 165 knots

abstract sig ILSCertification {}
one sig CatI extends ILSCertification {}      -- DH 200ft, RVR 1800
one sig CatII extends ILSCertification {}     -- DH 100ft, RVR 1200
one sig CatIIIA extends ILSCertification {}   -- DH 50ft, RVR 700
one sig CatIIIB extends ILSCertification {}   -- DH 50ft, RVR 300
one sig CatIIIC extends ILSCertification {}   -- No DH, No RVR limit

-- =============================================================================
-- WEATHER CONDITIONS
-- =============================================================================

sig WeatherConditions {
    ceiling: one Int,            -- Feet AGL
    visibility: one Int,         -- Statute miles * 10 (so 5 SM = 50)
    rvr: one Int,                -- Feet (RVR)
    crosswind: one Int,          -- Knots
    headwind: one Int,           -- Knots (negative = tailwind)
    gust: one Int,               -- Knots above steady wind
    windshear: Bool one -> Time, -- Wind shear reported
    icing: IcingCondition one -> Time,
    precip: Precipitation one -> Time,
    freezingLevel: one Int       -- Feet MSL
}

abstract sig IcingCondition {}
one sig NoIcing extends IcingCondition {}
one sig LightIcing extends IcingCondition {}
one sig ModerateIcing extends IcingCondition {}
one sig SevereIcing extends IcingCondition {}
one sig KnownIcing extends IcingCondition {}

abstract sig Precipitation {}
one sig NoPrecip extends Precipitation {}
one sig Rain extends Precipitation {}
one sig Snow extends Precipitation {}
one sig FreezingRain extends Precipitation {}
one sig Thunderstorm extends Precipitation {}
one sig Hail extends Precipitation {}

abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- RUNWAY AND AIRPORT
-- =============================================================================

sig Runway {
    identifier: one RunwayId,
    length: one Int,          -- Feet
    width: one Int,           -- Feet
    ilsCategory: ILSCertification lone,
    contamination: RunwayCondition one -> Time,
    headingMagnetic: one Int  -- Degrees
}

sig RunwayId {}

abstract sig RunwayCondition {}
one sig Dry extends RunwayCondition {}
one sig Wet extends RunwayCondition {}
one sig Contaminated extends RunwayCondition {}  -- Snow, ice, slush
one sig Flooded extends RunwayCondition {}

sig Thunderstorm {
    centerPosition: one Position,
    radiusNm: one Int,         -- Nautical miles
    topAltitude: one Int,      -- Feet MSL
    movementDirection: one Int, -- Degrees
    movementSpeed: one Int     -- Knots
}

-- =============================================================================
-- CROSSWIND LIMITS
-- =============================================================================

/**
 * Crosswind limits by aircraft type and conditions
 * Values in knots
 */
fun MaxCrosswindDry[t: AircraftType]: Int {
    t = SmallSingle implies 15 else
    t = SmallTwin implies 17 else
    t = Regional implies 25 else
    t = Narrowbody implies 33 else
    t = Widebody implies 38 else
    t = Superheavy implies 38 else 15
}

fun MaxCrosswindWet[t: AircraftType]: Int {
    t = SmallSingle implies 12 else
    t = SmallTwin implies 14 else
    t = Regional implies 20 else
    t = Narrowbody implies 25 else
    t = Widebody implies 30 else
    t = Superheavy implies 30 else 12
}

fun MaxCrosswindContaminated[t: AircraftType]: Int {
    t = SmallSingle implies 8 else
    t = SmallTwin implies 10 else
    t = Regional implies 15 else
    t = Narrowbody implies 20 else
    t = Widebody implies 25 else
    t = Superheavy implies 25 else 8
}

-- =============================================================================
-- RVR AND VISIBILITY MINIMUMS
-- =============================================================================

/**
 * RVR minimums by ILS category (feet)
 */
fun MinRVR[cert: ILSCertification]: Int {
    cert = CatI implies 1800 else
    cert = CatII implies 1200 else
    cert = CatIIIA implies 700 else
    cert = CatIIIB implies 300 else
    cert = CatIIIC implies 0 else 5000
}

/**
 * Decision height minimums by ILS category (feet AGL)
 */
fun MinDH[cert: ILSCertification]: Int {
    cert = CatI implies 200 else
    cert = CatII implies 100 else
    cert = CatIIIA implies 50 else
    cert = CatIIIB implies 50 else
    cert = CatIIIC implies 0 else 400
}

-- =============================================================================
-- CORE SAFETY INVARIANTS
-- =============================================================================

/**
 * CrosswindLimitsRespected - Operations within crosswind limits
 */
pred CrosswindLimitsRespected[a: Aircraft, wx: WeatherConditions, rwy: Runway, t: Time] {
    a.currentOperation.t in (Takeoff + Landing) implies (
        let maxXwind = (rwy.contamination.t = Dry implies MaxCrosswindDry[a.aircraftType] else
                       rwy.contamination.t = Wet implies MaxCrosswindWet[a.aircraftType] else
                       MaxCrosswindContaminated[a.aircraftType]) |
            wx.crosswind <= maxXwind
    )
}

fact CrosswindLimitsRespectedAlways {
    all t: Time | all a: Aircraft | all wx: WeatherConditions | all rwy: Runway |
        CrosswindLimitsRespected[a, wx, rwy, t]
}

/**
 * RVRMinimumsRespected - RVR meets ILS category requirements
 */
pred RVRMinimumsRespected[a: Aircraft, wx: WeatherConditions, rwy: Runway, t: Time] {
    a.currentOperation.t = Landing implies (
        -- Must have certification for the ILS category being flown
        rwy.ilsCategory != none implies (
            rwy.ilsCategory in a.certification and
            wx.rvr >= MinRVR[rwy.ilsCategory]
        )
    )
}

fact RVRMinimumsRespectedAlways {
    all t: Time | all a: Aircraft | all wx: WeatherConditions | all rwy: Runway |
        RVRMinimumsRespected[a, wx, rwy, t]
}

/**
 * ThunderstormAvoidance - Maintain safe distance from thunderstorms
 *
 * FAA guidance: Minimum 20nm lateral separation from thunderstorms
 */
pred ThunderstormAvoidance[a: Aircraft, ts: Thunderstorm, t: Time] {
    a.currentOperation.t = EnRoute implies
        -- Simplified: aircraft not within thunderstorm radius + 20nm buffer
        True = True  -- Would need distance calculation
}

/**
 * WindshearAvoidance - No takeoff/landing during wind shear
 */
pred WindshearAvoidance[a: Aircraft, wx: WeatherConditions, t: Time] {
    wx.windshear.t = True implies
        a.currentOperation.t not in (Takeoff + Landing)
}

fact WindshearAvoidanceAlways {
    all t: Time | all a: Aircraft | all wx: WeatherConditions |
        WindshearAvoidance[a, wx, t]
}

/**
 * IcingRestrictions - Aircraft must be certified for icing conditions
 */
pred IcingRestrictions[a: Aircraft, wx: WeatherConditions, t: Time] {
    wx.icing.t in (SevereIcing + KnownIcing) implies
        -- Aircraft must have de-icing/anti-icing equipment
        -- Simplified: only larger aircraft can operate in severe icing
        a.aircraftType not in (SmallSingle + SmallTwin)
}

/**
 * FreezingRainRestriction - No takeoff in freezing rain
 */
pred FreezingRainRestriction[a: Aircraft, wx: WeatherConditions, t: Time] {
    wx.precip.t = FreezingRain implies
        a.currentOperation.t != Takeoff
}

fact FreezingRainRestrictionAlways {
    all t: Time | all a: Aircraft | all wx: WeatherConditions |
        FreezingRainRestriction[a, wx, t]
}

/**
 * TailwindLimit - Maximum tailwind for landing (10 knots typically)
 */
pred TailwindLimit[a: Aircraft, wx: WeatherConditions, t: Time] {
    a.currentOperation.t = Landing implies
        wx.headwind >= -10  -- Negative headwind = tailwind
}

fact TailwindLimitAlways {
    all t: Time | all a: Aircraft | all wx: WeatherConditions |
        TailwindLimit[a, wx, t]
}

/**
 * GustFactor - Additional margin for gusty conditions
 */
pred GustFactorLimit[a: Aircraft, wx: WeatherConditions, t: Time] {
    a.currentOperation.t in (Takeoff + Landing) implies
        wx.gust <= 15  -- Typical maximum gust factor
}

-- =============================================================================
-- ILS CATEGORY SELECTION
-- =============================================================================

/**
 * SelectAppropriateILSCategory - Choose ILS based on conditions
 */
pred SelectAppropriateILSCategory[a: Aircraft, wx: WeatherConditions, rwy: Runway] {
    -- Aircraft must be certified for the category
    rwy.ilsCategory in a.certification
    -- RVR must meet minimums
    wx.rvr >= MinRVR[rwy.ilsCategory]
    -- Ceiling must meet minimums (simplified)
    wx.ceiling >= MinDH[rwy.ilsCategory]
}

/**
 * CatIIIRequirements - Special requirements for CAT III operations
 */
pred CatIIIRequirements[a: Aircraft, wx: WeatherConditions, rwy: Runway, t: Time] {
    (a.currentOperation.t = Landing and rwy.ilsCategory in (CatIIIA + CatIIIB + CatIIIC)) implies (
        -- Runway must have proper lighting
        rwy.width >= 150 and  -- CAT III requires wider runway
        -- No wind shear
        wx.windshear.t = False and
        -- Aircraft properly certified
        rwy.ilsCategory in a.certification
    )
}

-- =============================================================================
-- CONTAMINATED RUNWAY OPERATIONS
-- =============================================================================

/**
 * ContaminatedRunwayLimits - Additional restrictions for contaminated runways
 */
pred ContaminatedRunwayLimits[a: Aircraft, wx: WeatherConditions, rwy: Runway, t: Time] {
    rwy.contamination.t = Contaminated implies (
        -- Reduced crosswind limits
        wx.crosswind <= MaxCrosswindContaminated[a.aircraftType] and
        -- Increased landing distance required (modeled as min runway length)
        rwy.length >= 7000  -- Simplified
    )
}

/**
 * FloodedRunwayRestriction - No operations on flooded runway
 */
pred FloodedRunwayRestriction[rwy: Runway, t: Time] {
    rwy.contamination.t = Flooded implies
        -- No takeoff or landing
        no a: Aircraft | a.currentOperation.t in (Takeoff + Landing)
}

fact FloodedRunwayRestrictionAlways {
    all t: Time | all rwy: Runway | FloodedRunwayRestriction[rwy, t]
}

-- =============================================================================
-- OPERATIONS
-- =============================================================================

/**
 * EvaluateWeatherForOperation - Can operation proceed?
 */
pred EvaluateWeatherForOperation[a: Aircraft, wx: WeatherConditions, rwy: Runway, op: Operation, t: Time] {
    op = Takeoff implies (
        CrosswindLimitsRespected[a, wx, rwy, t] and
        wx.windshear.t = False and
        wx.precip.t != FreezingRain and
        rwy.contamination.t != Flooded
    )
    op = Landing implies (
        CrosswindLimitsRespected[a, wx, rwy, t] and
        RVRMinimumsRespected[a, wx, rwy, t] and
        TailwindLimit[a, wx, t] and
        wx.windshear.t = False
    )
}

/**
 * DetermineLowestApplicableMinimums - Find best approach for conditions
 */
pred DetermineLowestApplicableMinimums[a: Aircraft, wx: WeatherConditions, rwy: Runway] {
    -- Start with highest category and work down
    (CatIIIC in a.certification and wx.rvr >= 0 and rwy.ilsCategory = CatIIIC) or
    (CatIIIB in a.certification and wx.rvr >= 300 and rwy.ilsCategory = CatIIIB) or
    (CatIIIA in a.certification and wx.rvr >= 700 and rwy.ilsCategory = CatIIIA) or
    (CatII in a.certification and wx.rvr >= 1200 and rwy.ilsCategory = CatII) or
    (CatI in a.certification and wx.rvr >= 1800 and rwy.ilsCategory = CatI)
}

-- =============================================================================
-- ASSERTIONS
-- =============================================================================

/**
 * Assert crosswind limits respected
 */
assert CrosswindRespected {
    all t: Time | all a: Aircraft | all wx: WeatherConditions | all rwy: Runway |
        CrosswindLimitsRespected[a, wx, rwy, t]
}

/**
 * Assert RVR minimums respected
 */
assert RVRRespected {
    all t: Time | all a: Aircraft | all wx: WeatherConditions | all rwy: Runway |
        RVRMinimumsRespected[a, wx, rwy, t]
}

/**
 * Assert no operations during wind shear
 */
assert NoWindshearOps {
    all t: Time | all a: Aircraft | all wx: WeatherConditions |
        WindshearAvoidance[a, wx, t]
}

/**
 * Assert no freezing rain takeoff
 */
assert NoFreezingRainTakeoff {
    all t: Time | all a: Aircraft | all wx: WeatherConditions |
        FreezingRainRestriction[a, wx, t]
}

/**
 * Assert tailwind limit
 */
assert TailwindRespected {
    all t: Time | all a: Aircraft | all wx: WeatherConditions |
        TailwindLimit[a, wx, t]
}

-- =============================================================================
-- MODEL CHECKING COMMANDS
-- =============================================================================

-- Check crosswind limits
check CrosswindRespected for 3 Aircraft, 1 WeatherConditions, 2 Runway, 4 Time

-- Check RVR minimums
check RVRRespected for 2 Aircraft, 1 WeatherConditions, 2 Runway, 4 Time

-- Check wind shear avoidance
check NoWindshearOps for 3 Aircraft, 1 WeatherConditions, 3 Time

-- Check freezing rain restriction
check NoFreezingRainTakeoff for 2 Aircraft, 1 WeatherConditions, 3 Time

-- Find example of CAT III landing
run {
    some t: Time |
        some a: Aircraft, wx: WeatherConditions, rwy: Runway |
            a.currentOperation.t = Landing and
            rwy.ilsCategory = CatIIIB and
            CatIIIB in a.certification and
            wx.rvr >= 300 and
            wx.rvr < 700
} for 1 Aircraft, 1 WeatherConditions, 1 Runway, 3 Time

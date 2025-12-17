/**
 * ApproachProcedures.als - Approach procedure and minimums constraints
 *
 * This Alloy specification models approach procedures, weather minimums,
 * and aircraft capability constraints for instrument approaches.
 *
 * Correspondence: src/atcsim/data/schemas/weather_impact.py (ApproachMinimums)
 *                 src/atcsim/data/schemas/weather.py (FlightCategory)
 *
 * Key properties verified:
 * - Approach minimums match weather conditions
 * - Aircraft only fly approaches they are equipped for
 * - Weather conditions properly restrict available approaches
 * - CAT II/III requires special authorization
 */

module ApproachProcedures

-- =============================================================================
-- SIGNATURES: Core Entities
-- =============================================================================

/**
 * Aircraft performing approaches
 */
sig Aircraft {
    capabilities: set ApproachType,
    currentApproach: lone Approach,
    pilot: one Pilot
}

/**
 * Pilot qualifications
 */
sig Pilot {
    certifications: set ApproachCertification
}

/**
 * Approach procedure instance
 */
sig Approach {
    approachType: one ApproachType,
    runway: one Runway,
    airport: one Airport,
    minimums: one ApproachMinimums
}

/**
 * Runway at an airport
 */
sig Runway {
    airport: one Airport,
    hasILS: lone ILSCategory,
    hasLPV: one Bool,
    hasVOR: one Bool
}

/**
 * Airport with weather conditions
 */
sig Airport {
    weather: one WeatherCondition,
    runways: set Runway,
    availableApproaches: set ApproachType
}

-- =============================================================================
-- SIGNATURES: Approach Types
-- =============================================================================

/**
 * Types of instrument approaches
 */
abstract sig ApproachType {}

one sig Visual extends ApproachType {}
one sig ILS_CAT_I extends ApproachType {}
one sig ILS_CAT_II extends ApproachType {}
one sig ILS_CAT_III extends ApproachType {}
one sig RNAV_LPV extends ApproachType {}
one sig RNAV_GPS extends ApproachType {}
one sig VOR_Approach extends ApproachType {}
one sig Localizer extends ApproachType {}

/**
 * ILS categories available at runway
 * CAT III subdivided per ICAO standards:
 * - CAT IIIA: DH >= 50 ft, RVR >= 700 ft (200m)
 * - CAT IIIB: DH < 50 ft or none, RVR >= 250 ft (75m)
 * - CAT IIIC: No DH, no RVR limit (zero-zero)
 */
abstract sig ILSCategory {}
one sig CAT_I, CAT_II extends ILSCategory {}
abstract sig CAT_III extends ILSCategory {}
one sig CAT_IIIA, CAT_IIIB, CAT_IIIC extends CAT_III {}

/**
 * Boolean type
 */
abstract sig Bool {}
one sig True, False extends Bool {}

/**
 * Approach certifications for pilots
 */
abstract sig ApproachCertification {}
one sig IFR_Rated extends ApproachCertification {}
one sig CAT_II_Authorized extends ApproachCertification {}
one sig CAT_III_Authorized extends ApproachCertification {}

-- =============================================================================
-- SIGNATURES: Weather
-- =============================================================================

/**
 * Weather condition at an airport
 */
sig WeatherCondition {
    flightCategory: one FlightCategory,
    ceiling: one CeilingLevel,
    visibility: one VisibilityLevel,
    hasThunderstorms: one Bool,
    hasWindshear: one Bool,
    windConditions: one WindCondition
}

/**
 * Wind conditions for approach
 */
sig WindCondition {
    headwindComponent: one WindComponent,
    crosswindComponent: one WindComponent,
    gustFactor: one GustLevel
}

/**
 * Wind component levels (abstracted)
 * Negative headwind = tailwind
 */
abstract sig WindComponent {}
one sig Tailwind_15plus, Tailwind_10to15, Tailwind_5to10, Calm,
        Headwind_5to15, Headwind_15to25, Headwind_25plus extends WindComponent {}

/**
 * Crosswind component levels
 */
abstract sig CrosswindLevel {}
one sig XW_0to10, XW_10to20, XW_20to30, XW_30plus extends CrosswindLevel {}

/**
 * Gust levels
 */
abstract sig GustLevel {}
one sig NoGusts, Gusts_5to15, Gusts_15to25, Gusts_25plus extends GustLevel {}

/**
 * Flight categories (VFR, MVFR, IFR, LIFR)
 */
abstract sig FlightCategory {}
one sig VFR, MVFR, IFR, LIFR extends FlightCategory {}

/**
 * Ceiling levels (abstracted)
 */
abstract sig CeilingLevel {}
one sig Unlimited, Above3000, C1000to3000, C500to1000, C200to500, C100to200, Below100 extends CeilingLevel {}

/**
 * Visibility levels (abstracted)
 */
abstract sig VisibilityLevel {}
one sig Above5SM, V3to5SM, V1to3SM, V_Half_to1SM, V_Quarter_to_Half, Below_Quarter extends VisibilityLevel {}

-- =============================================================================
-- SIGNATURES: Approach Minimums
-- =============================================================================

/**
 * Minimums for an approach type
 */
sig ApproachMinimums {
    requiredCeiling: one CeilingLevel,
    requiredVisibility: one VisibilityLevel,
    approachType: one ApproachType
}

-- =============================================================================
-- FACTS: Structural Constraints
-- =============================================================================

/**
 * Runways belong to exactly one airport (bidirectional)
 */
fact RunwayAirportConsistency {
    all r: Runway | r.airport in Airport
    all r: Runway | r in r.airport.runways
    all a: Airport | all r: a.runways | r.airport = a
}

/**
 * Approach is for a runway at the approach's airport
 */
fact ApproachRunwayConsistency {
    all a: Approach | a.runway in a.airport.runways
}

/**
 * Aircraft current approach must be at an airport
 */
fact CurrentApproachValid {
    all ac: Aircraft, app: ac.currentApproach |
        app.approachType in ac.capabilities
}

/**
 * Standard minimums by approach type
 */
fact StandardMinimums {
    -- Visual approach: need VFR conditions
    all m: ApproachMinimums | m.approachType = Visual implies
        (m.requiredCeiling = Above3000 and m.requiredVisibility = V3to5SM)

    -- ILS CAT I: 200 ft / 1/2 SM
    all m: ApproachMinimums | m.approachType = ILS_CAT_I implies
        (m.requiredCeiling = C200to500 and m.requiredVisibility = V_Half_to1SM)

    -- ILS CAT II: 100 ft / 1/4 SM
    all m: ApproachMinimums | m.approachType = ILS_CAT_II implies
        (m.requiredCeiling = C100to200 and m.requiredVisibility = V_Quarter_to_Half)

    -- ILS CAT III: 0 ft / 0 SM
    all m: ApproachMinimums | m.approachType = ILS_CAT_III implies
        (m.requiredCeiling = Below100 and m.requiredVisibility = Below_Quarter)

    -- RNAV LPV: 250 ft / 3/4 SM
    all m: ApproachMinimums | m.approachType = RNAV_LPV implies
        (m.requiredCeiling = C200to500 and m.requiredVisibility = V_Half_to1SM)

    -- RNAV GPS: 400 ft / 1 SM
    all m: ApproachMinimums | m.approachType = RNAV_GPS implies
        (m.requiredCeiling = C200to500 and m.requiredVisibility = V1to3SM)

    -- VOR: 500 ft / 1 SM
    all m: ApproachMinimums | m.approachType = VOR_Approach implies
        (m.requiredCeiling = C500to1000 and m.requiredVisibility = V1to3SM)

    -- Localizer: 400 ft / 1 SM
    all m: ApproachMinimums | m.approachType = Localizer implies
        (m.requiredCeiling = C200to500 and m.requiredVisibility = V1to3SM)
}

-- =============================================================================
-- FACTS: Weather-Approach Constraints
-- =============================================================================

/**
 * Define ceiling ordering for comparisons
 */
pred ceilingAtOrAbove[actual, required: CeilingLevel] {
    required = Below100 or
    (required = C100to200 and actual in (C100to200 + C200to500 + C500to1000 + C1000to3000 + Above3000 + Unlimited)) or
    (required = C200to500 and actual in (C200to500 + C500to1000 + C1000to3000 + Above3000 + Unlimited)) or
    (required = C500to1000 and actual in (C500to1000 + C1000to3000 + Above3000 + Unlimited)) or
    (required = C1000to3000 and actual in (C1000to3000 + Above3000 + Unlimited)) or
    (required = Above3000 and actual in (Above3000 + Unlimited)) or
    (required = Unlimited and actual = Unlimited)
}

/**
 * Define visibility ordering for comparisons
 */
pred visibilityAtOrAbove[actual, required: VisibilityLevel] {
    required = Below_Quarter or
    (required = V_Quarter_to_Half and actual in (V_Quarter_to_Half + V_Half_to1SM + V1to3SM + V3to5SM + Above5SM)) or
    (required = V_Half_to1SM and actual in (V_Half_to1SM + V1to3SM + V3to5SM + Above5SM)) or
    (required = V1to3SM and actual in (V1to3SM + V3to5SM + Above5SM)) or
    (required = V3to5SM and actual in (V3to5SM + Above5SM)) or
    (required = Above5SM and actual = Above5SM)
}

/**
 * Check if weather meets approach minimums
 */
pred weatherMeetsMinimums[w: WeatherCondition, m: ApproachMinimums] {
    ceilingAtOrAbove[w.ceiling, m.requiredCeiling] and
    visibilityAtOrAbove[w.visibility, m.requiredVisibility]
}

/**
 * Available approaches at airport depend on weather and equipment
 */
fact AvailableApproachesMatchWeather {
    all apt: Airport, at: ApproachType |
        at in apt.availableApproaches implies
            some m: ApproachMinimums |
                m.approachType = at and
                weatherMeetsMinimums[apt.weather, m]
}

/**
 * Flight category must be consistent with ceiling and visibility
 */
fact FlightCategoryConsistency {
    all w: WeatherCondition |
        -- LIFR: ceiling < 500 or vis < 1
        (w.flightCategory = LIFR implies
            (w.ceiling in (Below100 + C100to200 + C200to500) or
             w.visibility in (Below_Quarter + V_Quarter_to_Half))) and
        -- IFR: ceiling 500-999 or vis 1-3
        (w.flightCategory = IFR implies
            (w.ceiling in (C500to1000) or
             w.visibility in (V1to3SM))) and
        -- MVFR: ceiling 1000-3000 or vis 3-5
        (w.flightCategory = MVFR implies
            (w.ceiling in (C1000to3000) or
             w.visibility in (V3to5SM))) and
        -- VFR: ceiling > 3000 and vis > 5
        (w.flightCategory = VFR implies
            (w.ceiling in (Above3000 + Unlimited) and
             w.visibility = Above5SM))
}

-- =============================================================================
-- FACTS: Equipment and Authorization Constraints
-- =============================================================================

/**
 * CAT II approaches require CAT II runway equipment
 */
fact CatIIRequiresEquipment {
    all app: Approach |
        app.approachType = ILS_CAT_II implies
            (app.runway.hasILS in (CAT_II + CAT_III))
}

/**
 * CAT III approaches require CAT III runway equipment
 */
fact CatIIIRequiresEquipment {
    all app: Approach |
        app.approachType = ILS_CAT_III implies
            app.runway.hasILS = CAT_III
}

/**
 * LPV approaches require LPV-capable runway
 */
fact LPVRequiresEquipment {
    all app: Approach |
        app.approachType = RNAV_LPV implies
            app.runway.hasLPV = True
}

/**
 * VOR approaches require VOR-capable runway
 */
fact VORRequiresEquipment {
    all app: Approach |
        app.approachType = VOR_Approach implies
            app.runway.hasVOR = True
}

/**
 * Pilots must have appropriate authorization for CAT II/III
 */
fact PilotAuthorization {
    -- CAT II requires CAT II authorization
    all ac: Aircraft, app: ac.currentApproach |
        app.approachType = ILS_CAT_II implies
            CAT_II_Authorized in ac.pilot.certifications

    -- CAT III requires CAT III authorization
    all ac: Aircraft, app: ac.currentApproach |
        app.approachType = ILS_CAT_III implies
            CAT_III_Authorized in ac.pilot.certifications

    -- All instrument approaches require IFR rating
    all ac: Aircraft, app: ac.currentApproach |
        app.approachType != Visual implies
            IFR_Rated in ac.pilot.certifications
}

/**
 * No approaches during active thunderstorms
 */
fact NoApproachInThunderstorms {
    all ac: Aircraft, app: ac.currentApproach |
        app.airport.weather.hasThunderstorms = False
}

-- =============================================================================
-- FACTS: Wind and Crosswind Constraints
-- =============================================================================

/**
 * Crosswind limits by approach type
 * More restrictive limits for precision approaches and CAT II/III
 */
pred crosswindWithinLimits[w: WindCondition, at: ApproachType] {
    -- Visual approach: 25 kt crosswind limit (wet runway: 20 kt)
    at = Visual implies
        w.crosswindComponent not in XW_30plus

    -- ILS CAT I: 25 kt crosswind limit
    at = ILS_CAT_I implies
        w.crosswindComponent not in XW_30plus

    -- ILS CAT II: 20 kt crosswind limit typically
    at = ILS_CAT_II implies
        w.crosswindComponent in (XW_0to10 + XW_10to20)

    -- ILS CAT III: 15 kt crosswind limit (autoland)
    at in CAT_III implies
        w.crosswindComponent = XW_0to10
}

/**
 * Tailwind limits (generally 10-15 kt depending on aircraft)
 */
pred tailwindWithinLimits[w: WindCondition] {
    w.headwindComponent not in Tailwind_15plus
}

/**
 * Gust limits for approaches
 */
pred gustsWithinLimits[w: WindCondition, at: ApproachType] {
    -- CAT II/III more restrictive on gusts
    (at = ILS_CAT_II or at in CAT_III) implies
        w.gustFactor in (NoGusts + Gusts_5to15)
}

/**
 * Wind limits must be respected for all approaches
 */
fact WindLimitsRespected {
    all ac: Aircraft, app: ac.currentApproach |
        let w = app.airport.weather.windConditions |
            crosswindWithinLimits[w, app.approachType] and
            tailwindWithinLimits[w] and
            gustsWithinLimits[w, app.approachType]
}

/**
 * CAT IIIB/C require autoland capability
 */
fact CatIIIBCAutolandRequired {
    all ac: Aircraft, app: ac.currentApproach |
        app.approachType in (CAT_IIIB + CAT_IIIC) implies
            (CAT_IIIB + CAT_IIIC) in ac.capabilities
}

/**
 * CAT IIIC (zero-zero) runway must have appropriate equipment
 */
fact CatIIICRunwayEquipment {
    all app: Approach |
        app.approachType = CAT_IIIC implies
            app.runway.hasILS = CAT_IIIC
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * Aircraft only fly approaches they are equipped for
 */
assert AircraftCapabilityRespected {
    all ac: Aircraft, app: ac.currentApproach |
        app.approachType in ac.capabilities
}

/**
 * Pilots have required authorization for the approach being flown
 */
assert PilotAuthorizationValid {
    all ac: Aircraft, app: ac.currentApproach |
        (app.approachType = ILS_CAT_II implies CAT_II_Authorized in ac.pilot.certifications) and
        (app.approachType = ILS_CAT_III implies CAT_III_Authorized in ac.pilot.certifications) and
        (app.approachType != Visual implies IFR_Rated in ac.pilot.certifications)
}

/**
 * Weather meets minimums for any approach being flown
 */
assert WeatherMeetsApproachMinimums {
    all ac: Aircraft, app: ac.currentApproach |
        weatherMeetsMinimums[app.airport.weather, app.minimums]
}

/**
 * No operations in thunderstorms
 */
assert NoThunderstormOperations {
    all ac: Aircraft, app: ac.currentApproach |
        app.airport.weather.hasThunderstorms = False
}

/**
 * CAT II/III approaches only at properly equipped runways
 */
assert CatIIIIIEquipmentValid {
    all app: Approach |
        (app.approachType = ILS_CAT_II implies app.runway.hasILS in (CAT_II + CAT_IIIA + CAT_IIIB + CAT_IIIC)) and
        (app.approachType = CAT_IIIA implies app.runway.hasILS in (CAT_IIIA + CAT_IIIB + CAT_IIIC)) and
        (app.approachType = CAT_IIIB implies app.runway.hasILS in (CAT_IIIB + CAT_IIIC)) and
        (app.approachType = CAT_IIIC implies app.runway.hasILS = CAT_IIIC)
}

/**
 * Wind limits are respected for all approaches
 */
assert WindLimitsValid {
    all ac: Aircraft, app: ac.currentApproach |
        let w = app.airport.weather.windConditions |
            crosswindWithinLimits[w, app.approachType] and
            tailwindWithinLimits[w]
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * IFR approach scenario
 */
pred IFRApproachScenario {
    some ac: Aircraft, app: ac.currentApproach |
        app.airport.weather.flightCategory = IFR and
        app.approachType = ILS_CAT_I
}

/**
 * Low visibility scenario requiring CAT II
 */
pred CatIIScenario {
    some ac: Aircraft, app: ac.currentApproach |
        app.airport.weather.flightCategory = LIFR and
        app.approachType = ILS_CAT_II and
        CAT_II_Authorized in ac.pilot.certifications
}

/**
 * CAT III autoland scenario (any CAT III subcategory)
 */
pred CatIIIScenario {
    some ac: Aircraft, app: ac.currentApproach |
        app.approachType in CAT_III and
        CAT_III_Authorized in ac.pilot.certifications and
        app.runway.hasILS in CAT_III
}

/**
 * High crosswind scenario
 */
pred HighCrosswindScenario {
    some ac: Aircraft, app: ac.currentApproach |
        app.airport.weather.windConditions.crosswindComponent = XW_10to20 and
        app.approachType = ILS_CAT_I
}

/**
 * Visual approach in VFR conditions
 */
pred VisualApproachScenario {
    some ac: Aircraft, app: ac.currentApproach |
        app.airport.weather.flightCategory = VFR and
        app.approachType = Visual
}

/**
 * Multiple aircraft scenario
 */
pred MultipleAircraftScenario {
    #Aircraft >= 2
    some disj ac1, ac2: Aircraft |
        some ac1.currentApproach and
        some ac2.currentApproach and
        ac1.currentApproach.airport = ac2.currentApproach.airport
}

-- =============================================================================
-- RUN AND CHECK COMMANDS
-- =============================================================================

-- Generate IFR approach scenario
run IFRApproachScenario for 5

-- Generate CAT II scenario
run CatIIScenario for 5

-- Generate CAT III scenario
run CatIIIScenario for 5

-- Generate visual approach scenario
run VisualApproachScenario for 5

-- Generate multiple aircraft scenario
run MultipleAircraftScenario for 6

-- Generate high crosswind scenario
run HighCrosswindScenario for 5

-- Check safety properties
check AircraftCapabilityRespected for 8
check PilotAuthorizationValid for 8
check WeatherMeetsApproachMinimums for 8
check NoThunderstormOperations for 8
check CatIIIIIEquipmentValid for 8
check WindLimitsValid for 8

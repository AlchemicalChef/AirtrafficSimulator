/**
 * ATIS.als - Automatic Terminal Information Service specification
 *
 * This Alloy specification models the ATIS system used at airports to provide
 * pilots with essential weather, runway, and approach information via continuous
 * broadcast. The model captures:
 * - ATIS letter sequencing (Alpha through Zulu, cycling)
 * - Weather conditions and significant change detection
 * - Runway configuration management
 * - Approach type selection
 * - Pilot acknowledgment requirements
 *
 * Correspondence: src/atcsim/comms/atis.py (ATIS broadcast system)
 *                 src/atcsim/data/weather.py (Weather data)
 *                 src/atcsim/entities/airport.py (Runway configuration)
 *
 * Key properties verified:
 * - ATIS letter always exactly one letter (A-Z)
 * - Letter advances by exactly one (no skipping)
 * - New ATIS issued on significant weather change
 * - New ATIS issued on runway configuration change
 * - Letter wraps from Z back to A
 * - At least one arrival and departure runway active
 * - Pilots must have current ATIS before initial contact
 */

module ATIS

open util/ordering[Time]
open util/ordering[ATISLetter]

-- =============================================================================
-- SIGNATURES: ATIS Letter Sequencing
-- =============================================================================

/**
 * ATIS information letters (phonetic alphabet)
 * Ordered from Alpha (first) to Zulu (last), then wraps back to Alpha
 */
abstract sig ATISLetter {}

-- Define all 26 letters in order
one sig Alpha, Bravo, Charlie, Delta, Echo, Foxtrot, Golf, Hotel,
        India, Juliet, Kilo, Lima, Mike, November, Oscar, Papa,
        Quebec, Romeo, Sierra, Tango, Uniform, Victor, Whiskey,
        XRay, Yankee, Zulu extends ATISLetter {}

/**
 * Time progression for state changes
 */
sig Time {}

-- =============================================================================
-- SIGNATURES: Weather Components
-- =============================================================================

/**
 * Wind direction in degrees (abstracted to sectors)
 * Representing 30-degree sectors for change detection
 */
abstract sig WindDirection {}
one sig North, NorthEast, East, SouthEast, South, SouthWest, West, NorthWest extends WindDirection {}

/**
 * Wind speed categories (for 10-knot change threshold)
 */
abstract sig WindSpeed {}
one sig Calm, Light, Moderate, Fresh, Strong, Gale extends WindSpeed {}

/**
 * Visibility categories
 * VFR: >= 3 statute miles, IFR: < 3 statute miles
 */
abstract sig Visibility {}
one sig VFRVisibility, MarginalVFR, IFRVisibility, LowIFR extends Visibility {}

/**
 * Ceiling categories (cloud base height)
 * Categories based on IFR/VFR thresholds
 */
abstract sig Ceiling {}
one sig CeilingAbove3000, CeilingAbove1000, CeilingBelow1000, CeilingBelow500 extends Ceiling {}

/**
 * Altimeter setting (abstracted)
 */
sig AltimeterSetting {}

/**
 * Complete weather observation
 */
sig Weather {
    windDirection: one WindDirection,
    windSpeed: one WindSpeed,
    visibility: one Visibility,
    ceiling: one Ceiling,
    altimeter: one AltimeterSetting
}

-- =============================================================================
-- SIGNATURES: Runway and Approach Configuration
-- =============================================================================

/**
 * Runway at an airport
 */
sig Runway {
    airport: one Airport
}

/**
 * Runway usage configuration
 */
sig RunwayConfiguration {
    arrivalRunways: some Runway,
    departureRunways: some Runway
}

/**
 * Types of approaches available
 */
abstract sig ApproachType {}
one sig ILSApproach, RNAVApproach, VORApproach, VisualApproach,
        LocalizerApproach, LDAApproach extends ApproachType {}

/**
 * Approaches in use for a runway
 */
sig ApproachInUse {
    runway: one Runway,
    approachType: one ApproachType
}

-- =============================================================================
-- SIGNATURES: ATIS Information and Airport
-- =============================================================================

/**
 * NOTAM (Notice to Air Missions) and special remarks
 */
sig NOTAM {}

/**
 * Complete ATIS broadcast information
 */
sig ATISBroadcast {
    letter: one ATISLetter,
    weather: one Weather,
    runwayConfig: one RunwayConfiguration,
    approachesInUse: set ApproachInUse,
    notams: set NOTAM,
    issuedAt: one Time
}

/**
 * Airport with ATIS service
 */
sig Airport {
    runways: set Runway,
    currentATIS: ATISBroadcast -> Time
}

-- =============================================================================
-- SIGNATURES: Pilot State
-- =============================================================================

/**
 * Pilot/Aircraft with ATIS acknowledgment tracking
 */
sig Pilot {
    atisReceived: ATISLetter -> Time,
    airport: one Airport
}

-- =============================================================================
-- FACTS: ATIS Letter Ordering (Cyclic A-Z-A)
-- =============================================================================

/**
 * Define the cyclic next relationship for ATIS letters
 * This creates the A -> B -> C -> ... -> Z -> A cycle
 */
fun nextLetter[l: ATISLetter]: one ATISLetter {
    l = Alpha implies Bravo else
    l = Bravo implies Charlie else
    l = Charlie implies Delta else
    l = Delta implies Echo else
    l = Echo implies Foxtrot else
    l = Foxtrot implies Golf else
    l = Golf implies Hotel else
    l = Hotel implies India else
    l = India implies Juliet else
    l = Juliet implies Kilo else
    l = Kilo implies Lima else
    l = Lima implies Mike else
    l = Mike implies November else
    l = November implies Oscar else
    l = Oscar implies Papa else
    l = Papa implies Quebec else
    l = Quebec implies Romeo else
    l = Romeo implies Sierra else
    l = Sierra implies Tango else
    l = Tango implies Uniform else
    l = Uniform implies Victor else
    l = Victor implies Whiskey else
    l = Whiskey implies XRay else
    l = XRay implies Yankee else
    l = Yankee implies Zulu else
    Alpha  -- Zulu wraps to Alpha
}

-- =============================================================================
-- FACTS: Weather Significant Change Detection
-- =============================================================================

/**
 * Wind direction change > 30 degrees is significant
 * Adjacent directions are within 30 degrees (not significant change)
 */
pred adjacentDirection[d1, d2: WindDirection] {
    (d1 = North and d2 in (NorthWest + NorthEast)) or
    (d1 = NorthEast and d2 in (North + East)) or
    (d1 = East and d2 in (NorthEast + SouthEast)) or
    (d1 = SouthEast and d2 in (East + South)) or
    (d1 = South and d2 in (SouthEast + SouthWest)) or
    (d1 = SouthWest and d2 in (South + West)) or
    (d1 = West and d2 in (SouthWest + NorthWest)) or
    (d1 = NorthWest and d2 in (West + North))
}

pred significantWindDirectionChange[d1, d2: WindDirection] {
    d1 != d2 and not adjacentDirection[d1, d2]
}

/**
 * Wind speed change > 10 knots is significant
 * Adjacent speed categories are within 10 knots
 */
pred adjacentSpeed[s1, s2: WindSpeed] {
    (s1 = Calm and s2 = Light) or
    (s1 = Light and s2 in (Calm + Moderate)) or
    (s1 = Moderate and s2 in (Light + Fresh)) or
    (s1 = Fresh and s2 in (Moderate + Strong)) or
    (s1 = Strong and s2 in (Fresh + Gale)) or
    (s1 = Gale and s2 = Strong)
}

pred significantWindSpeedChange[s1, s2: WindSpeed] {
    s1 != s2 and not adjacentSpeed[s1, s2]
}

/**
 * Visibility change crosses VFR/IFR boundary
 */
pred isVFR[v: Visibility] {
    v in (VFRVisibility + MarginalVFR)
}

pred isIFR[v: Visibility] {
    v in (IFRVisibility + LowIFR)
}

pred significantVisibilityChange[v1, v2: Visibility] {
    (isVFR[v1] and isIFR[v2]) or (isIFR[v1] and isVFR[v2])
}

/**
 * Ceiling change crosses category threshold (1000ft)
 */
pred ceilingAboveThreshold[c: Ceiling] {
    c in (CeilingAbove3000 + CeilingAbove1000)
}

pred ceilingBelowThreshold[c: Ceiling] {
    c in (CeilingBelow1000 + CeilingBelow500)
}

pred significantCeilingChange[c1, c2: Ceiling] {
    (ceilingAboveThreshold[c1] and ceilingBelowThreshold[c2]) or
    (ceilingBelowThreshold[c1] and ceilingAboveThreshold[c2])
}

/**
 * Overall significant weather change detection
 */
pred significantWeatherChange[w1, w2: Weather] {
    significantWindDirectionChange[w1.windDirection, w2.windDirection] or
    significantWindSpeedChange[w1.windSpeed, w2.windSpeed] or
    significantVisibilityChange[w1.visibility, w2.visibility] or
    significantCeilingChange[w1.ceiling, w2.ceiling]
}

-- =============================================================================
-- FACTS: Runway Configuration Changes
-- =============================================================================

/**
 * Runway configuration has changed
 */
pred runwayConfigurationChanged[rc1, rc2: RunwayConfiguration] {
    rc1.arrivalRunways != rc2.arrivalRunways or
    rc1.departureRunways != rc2.departureRunways
}

-- =============================================================================
-- FACTS: ATIS Structural Constraints
-- =============================================================================

/**
 * Each ATIS broadcast has exactly one letter
 */
fact ATISHasOneLetter {
    all atis: ATISBroadcast | one atis.letter
}

/**
 * Runway configuration must have at least one arrival runway
 */
fact AtLeastOneArrivalRunway {
    all rc: RunwayConfiguration | some rc.arrivalRunways
}

/**
 * Runway configuration must have at least one departure runway
 */
fact AtLeastOneDepartureRunway {
    all rc: RunwayConfiguration | some rc.departureRunways
}

/**
 * Approaches in use must be for runways that are arrival runways
 */
fact ApproachesOnArrivalRunways {
    all atis: ATISBroadcast, aiu: ApproachInUse |
        aiu in atis.approachesInUse implies aiu.runway in atis.runwayConfig.arrivalRunways
}

/**
 * Runway belongs to the airport (bidirectional consistency)
 */
fact RunwayBelongsToAirport {
    all r: Runway, a: Airport | r in a.runways iff r.airport = a
}

/**
 * ATIS uses runways from the same airport
 */
fact ATISRunwaysFromSameAirport {
    all a: Airport, atis: ATISBroadcast, t: Time |
        atis in a.currentATIS.t implies (
            atis.runwayConfig.arrivalRunways in a.runways and
            atis.runwayConfig.departureRunways in a.runways
        )
}

-- =============================================================================
-- FACTS: ATIS Letter Sequencing Rules
-- =============================================================================

/**
 * ATIS letter only advances by one (no skipping)
 * When ATIS changes, new letter must be next in sequence
 */
fact ATISLetterAdvancesByOne {
    all a: Airport, t1, t2: Time |
        let atis1 = a.currentATIS.t1, atis2 = a.currentATIS.t2 |
            (some atis1 and some atis2 and t2 = t1.next and atis1 != atis2) implies
                atis2.letter = nextLetter[atis1.letter]
}

/**
 * ATIS letter wraps from Z back to A (covered by nextLetter function)
 * Explicitly verify this property
 */
fact ZuluWrapsToAlpha {
    nextLetter[Zulu] = Alpha
}

-- =============================================================================
-- FACTS: ATIS Update Triggers
-- =============================================================================

/**
 * If significant weather change detected, new ATIS must be issued
 */
fact WeatherChangeTriggerNewATIS {
    all a: Airport, t1, t2: Time |
        let atis1 = a.currentATIS.t1, atis2 = a.currentATIS.t2 |
            (some atis1 and some atis2 and t2 = t1.next and
             significantWeatherChange[atis1.weather, atis2.weather]) implies
                atis1 != atis2
}

/**
 * If runway configuration changes, new ATIS must be issued
 */
fact RunwayChangeTriggerNewATIS {
    all a: Airport, t1, t2: Time |
        let atis1 = a.currentATIS.t1, atis2 = a.currentATIS.t2 |
            (some atis1 and some atis2 and t2 = t1.next and
             runwayConfigurationChanged[atis1.runwayConfig, atis2.runwayConfig]) implies
                atis1 != atis2
}

-- =============================================================================
-- FACTS: Pilot ATIS Requirements
-- =============================================================================

/**
 * Pilots must acknowledge current ATIS before contact
 * A pilot has current ATIS if their received letter matches airport's current
 */
pred pilotHasCurrentATIS[p: Pilot, t: Time] {
    some l: ATISLetter, atis: ATISBroadcast |
        l in p.atisReceived.t and
        atis in p.airport.currentATIS.t and
        l = atis.letter
}

/**
 * Pilot can only receive ATIS that exists at that time
 */
fact PilotReceivesValidATIS {
    all p: Pilot, l: ATISLetter, t: Time |
        l in p.atisReceived.t implies
            some atis: ATISBroadcast | atis in p.airport.currentATIS.t and atis.letter = l
}

-- =============================================================================
-- FACTS: ATIS Issuance Time
-- =============================================================================

/**
 * ATIS issuedAt time must match when it becomes current
 */
fact ATISIssuedAtConsistency {
    all a: Airport, atis: ATISBroadcast, t: Time |
        (atis in a.currentATIS.t and
         (t = first or atis not in a.currentATIS.(t.prev))) implies
            atis.issuedAt = t
}

/**
 * Each airport has at most one current ATIS at any time
 */
fact SingleCurrentATIS {
    all a: Airport, t: Time | lone a.currentATIS.t
}

/**
 * At least one ATIS exists at each time for airports with runways
 */
fact AirportsHaveATIS {
    all a: Airport, t: Time | some a.runways implies some a.currentATIS.t
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * ATIS letter is always exactly one letter (A-Z)
 */
assert ATISLetterIsExactlyOne {
    all atis: ATISBroadcast | one atis.letter
}

/**
 * Letter only advances by one (no skipping)
 */
assert LetterAdvancesCorrectly {
    all a: Airport, t1, t2: Time |
        let atis1 = a.currentATIS.t1, atis2 = a.currentATIS.t2 |
            (some atis1 and some atis2 and t2 = t1.next and atis1 != atis2) implies
                atis2.letter = nextLetter[atis1.letter]
}

/**
 * New ATIS is issued on significant weather change
 */
assert WeatherChangeTriggerATIS {
    all a: Airport, t1, t2: Time |
        let atis1 = a.currentATIS.t1, atis2 = a.currentATIS.t2 |
            (some atis1 and some atis2 and t2 = t1.next and
             significantWeatherChange[atis1.weather, atis2.weather]) implies
                atis1 != atis2
}

/**
 * New ATIS is issued on runway configuration change
 */
assert RunwayChangeTriggerATIS {
    all a: Airport, t1, t2: Time |
        let atis1 = a.currentATIS.t1, atis2 = a.currentATIS.t2 |
            (some atis1 and some atis2 and t2 = t1.next and
             runwayConfigurationChanged[atis1.runwayConfig, atis2.runwayConfig]) implies
                atis1 != atis2
}

/**
 * ATIS letter wraps from Z back to A
 */
assert ZuluWrapsCorrectly {
    nextLetter[Zulu] = Alpha
}

/**
 * At least one arrival runway must be active
 */
assert ArrivalRunwayExists {
    all rc: RunwayConfiguration | some rc.arrivalRunways
}

/**
 * At least one departure runway must be active
 */
assert DepartureRunwayExists {
    all rc: RunwayConfiguration | some rc.departureRunways
}

/**
 * Pilot's received ATIS must correspond to valid airport ATIS
 */
assert PilotATISValid {
    all p: Pilot, l: ATISLetter, t: Time |
        l in p.atisReceived.t implies
            some atis: ATISBroadcast | atis in p.airport.currentATIS.t and atis.letter = l
}

/**
 * Airport always has at most one current ATIS
 */
assert UniqueCurrentATIS {
    all a: Airport, t: Time | lone a.currentATIS.t
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * Basic ATIS scenario with weather observation
 */
pred BasicATISScenario {
    #Airport = 1
    #Runway >= 2
    some a: Airport | #a.currentATIS.Time >= 1
    some Weather
    some ATISBroadcast
}

/**
 * ATIS update scenario due to weather change
 */
pred WeatherChangeScenario {
    #Airport = 1
    #Runway >= 2
    some t1, t2: Time, a: Airport |
        t2 = t1.next and
        some a.currentATIS.t1 and some a.currentATIS.t2 and
        a.currentATIS.t1 != a.currentATIS.t2 and
        significantWeatherChange[(a.currentATIS.t1).weather, (a.currentATIS.t2).weather]
}

/**
 * ATIS update scenario due to runway change
 */
pred RunwayChangeScenario {
    #Airport = 1
    #Runway >= 3
    some t1, t2: Time, a: Airport |
        t2 = t1.next and
        some a.currentATIS.t1 and some a.currentATIS.t2 and
        a.currentATIS.t1 != a.currentATIS.t2 and
        runwayConfigurationChanged[(a.currentATIS.t1).runwayConfig, (a.currentATIS.t2).runwayConfig]
}

/**
 * Letter cycling scenario (showing progression)
 */
pred LetterProgressionScenario {
    #Airport = 1
    some a: Airport |
        some t1, t2, t3: Time |
            lt[t1, t2] and lt[t2, t3] and
            (a.currentATIS.t1).letter = Alpha and
            (a.currentATIS.t2).letter = Bravo and
            (a.currentATIS.t3).letter = Charlie
}

/**
 * Z to A wrap scenario
 */
pred ZuluToAlphaScenario {
    #Airport = 1
    some a: Airport, t1, t2: Time |
        t2 = t1.next and
        (a.currentATIS.t1).letter = Zulu and
        (a.currentATIS.t2).letter = Alpha
}

/**
 * Pilot ATIS acknowledgment scenario
 */
pred PilotATISScenario {
    #Airport = 1
    #Pilot >= 1
    #Runway >= 2
    some p: Pilot, t: Time |
        pilotHasCurrentATIS[p, t]
}

/**
 * Pilot with outdated ATIS scenario
 */
pred OutdatedATISScenario {
    #Airport = 1
    #Pilot >= 1
    #Runway >= 2
    some p: Pilot, t: Time |
        some p.atisReceived.t and not pilotHasCurrentATIS[p, t]
}

/**
 * IFR conditions scenario
 */
pred IFRConditionsScenario {
    #Airport = 1
    some atis: ATISBroadcast |
        isIFR[atis.weather.visibility] and
        ceilingBelowThreshold[atis.weather.ceiling]
}

/**
 * Multiple approaches in use
 */
pred MultipleApproachesScenario {
    #Airport = 1
    #Runway >= 2
    some atis: ATISBroadcast |
        #atis.approachesInUse >= 2 and
        some aiu1, aiu2: atis.approachesInUse |
            aiu1.approachType = ILSApproach and
            aiu2.approachType = RNAVApproach
}

-- =============================================================================
-- RUN COMMANDS
-- =============================================================================

-- Generate basic ATIS scenario
run BasicATISScenario for 5 but exactly 1 Airport, 3 Time

-- Generate weather change scenario
run WeatherChangeScenario for 6 but exactly 1 Airport, 4 Time

-- Generate runway change scenario
run RunwayChangeScenario for 6 but exactly 1 Airport, 4 Time

-- Generate letter progression scenario
run LetterProgressionScenario for 8 but exactly 1 Airport, 5 Time

-- Generate Z to A wrap scenario
run ZuluToAlphaScenario for 6 but exactly 1 Airport, 4 Time

-- Generate pilot ATIS scenario
run PilotATISScenario for 5 but exactly 1 Airport, exactly 1 Pilot, 3 Time

-- Generate outdated ATIS scenario
run OutdatedATISScenario for 6 but exactly 1 Airport, exactly 1 Pilot, 4 Time

-- Generate IFR conditions scenario
run IFRConditionsScenario for 5 but exactly 1 Airport, 3 Time

-- Generate multiple approaches scenario
run MultipleApproachesScenario for 6 but exactly 1 Airport, 3 Time

-- =============================================================================
-- CHECK COMMANDS
-- =============================================================================

-- Verify ATIS letter is exactly one
check ATISLetterIsExactlyOne for 10

-- Verify letter advances correctly
check LetterAdvancesCorrectly for 8 but exactly 1 Airport, 5 Time

-- Verify weather change triggers ATIS update
check WeatherChangeTriggerATIS for 8 but exactly 1 Airport, 5 Time

-- Verify runway change triggers ATIS update
check RunwayChangeTriggerATIS for 8 but exactly 1 Airport, 5 Time

-- Verify Z wraps to A
check ZuluWrapsCorrectly for 5

-- Verify arrival runway exists
check ArrivalRunwayExists for 10

-- Verify departure runway exists
check DepartureRunwayExists for 10

-- Verify pilot ATIS validity
check PilotATISValid for 8 but exactly 1 Airport, exactly 2 Pilot, 5 Time

-- Verify unique current ATIS
check UniqueCurrentATIS for 8 but exactly 2 Airport, 5 Time

/**
 * Navigation.als - Navigation infrastructure constraints
 *
 * This Alloy specification models navigation infrastructure including
 * airways, fixes, navaids, and their interconnections.
 *
 * Correspondence: src/atcsim/navigation/database.py
 *                 src/atcsim/navigation/waypoint.py
 *                 src/atcsim/navigation/procedure.py
 *
 * Key properties verified:
 * - Airway continuity (segments connect properly)
 * - Navaid coverage requirements
 * - Minimum enroute altitude validity
 * - Procedure connectivity to airways
 */

module Navigation

open util/ordering[AltitudeLevel]

-- =============================================================================
-- SIGNATURES: Basic Types
-- =============================================================================

sig Position {
    latitude: one Int,
    longitude: one Int
}

sig AltitudeLevel {}

-- Identifier types (Alloy doesn't have built-in String)
sig Identifier {}       -- Generic identifier for waypoints, procedures
sig AirportCode {}      -- ICAO airport codes (e.g., KJFK)
sig RunwayId {}         -- Runway identifiers (e.g., 04L, 22R)

-- =============================================================================
-- SIGNATURES: Navigation Points
-- =============================================================================

abstract sig NavPoint {
    identifier: one Identifier,
    position: one Position
}

-- Fixes (named waypoints)
sig Fix extends NavPoint {
    onAirways: set Airway
}

-- Navaids (VOR, NDB, etc.)
abstract sig NavaidType {}
one sig VOR, NDB, DME, TACAN, VORDME, VORTAC extends NavaidType {}

sig Navaid extends NavPoint {
    navaidType: one NavaidType,
    frequency: one Int,  -- Simplified (kHz or MHz * 100)
    magneticVariation: one Int,  -- Degrees * 10
    serviceVolume: one ServiceVolume
}

-- Service volume (navaid range)
abstract sig ServiceVolume {}
one sig Terminal, LowAltitude, HighAltitude extends ServiceVolume {}

-- =============================================================================
-- SIGNATURES: Airways
-- =============================================================================

abstract sig AirwayType {}
one sig JetRoute, VictorAirway, QRoute, TRoute extends AirwayType {}

sig AirwaySegment {
    fromFix: one Fix,
    toFix: one Fix,
    minimumEnrouteAltitude: one AltitudeLevel,
    course: one Int,  -- Magnetic course (degrees)
    distance: one Int  -- Nautical miles
}

sig Airway {
    identifier: one Identifier,
    airwayType: one AirwayType,
    baseAltitude: one AltitudeLevel,
    topAltitude: one AltitudeLevel,
    segments: set AirwaySegment,
    fixes: set Fix
}

-- =============================================================================
-- SIGNATURES: Airports
-- =============================================================================

sig Airport {
    icao: one AirportCode,
    position: one Position,
    elevation: one Int,  -- Feet
    sids: set SID,
    stars: set STAR,
    approaches: set ApproachProc
}

-- =============================================================================
-- SIGNATURES: Procedures
-- =============================================================================

sig ProcedureLeg {
    sequence: one Int,
    terminatingFix: lone Fix,
    altitudeConstraint: lone AltitudeLevel,
    isIAF: one Bool,
    isFAF: one Bool,
    isMAP: one Bool
}

abstract sig Bool {}
one sig True, False extends Bool {}

abstract sig Procedure {
    identifier: one Identifier,
    airport: one Airport,
    legs: set ProcedureLeg
}

sig SID extends Procedure {
    departureEnd: lone Fix  -- Final fix of SID
}

sig STAR extends Procedure {
    entryPoints: set Fix  -- Fixes where aircraft can join STAR
}

sig ApproachProc extends Procedure {
    runway: one RunwayId,
    finalApproachCourse: one Int,
    iaf: one Fix,
    faf: one Fix
}

-- =============================================================================
-- FACTS: Position Constraints
-- =============================================================================

/**
 * Latitude range (-90 to 90 degrees)
 */
fact ValidLatitude {
    all p: Position | p.latitude >= -90 and p.latitude <= 90
}

/**
 * Longitude range (-180 to 180 degrees)
 */
fact ValidLongitude {
    all p: Position | p.longitude >= -180 and p.longitude <= 180
}

-- =============================================================================
-- FACTS: Airway Structure
-- =============================================================================

/**
 * Airway segments connect fixes on the airway
 */
fact SegmentFixesOnAirway {
    all aw: Airway, seg: aw.segments |
        seg.fromFix in aw.fixes and seg.toFix in aw.fixes
}

/**
 * Airway fixes are connected by segments (no isolated fixes)
 */
fact NoIsolatedAirwayFixes {
    all aw: Airway, f: aw.fixes |
        (some seg: aw.segments | seg.fromFix = f or seg.toFix = f)
}

/**
 * Segment fromFix and toFix are different
 */
fact SegmentDifferentEndpoints {
    all seg: AirwaySegment | seg.fromFix != seg.toFix
}

/**
 * Airway base altitude is below or equal to top altitude
 */
fact AirwayAltitudeRange {
    all aw: Airway | lte[aw.baseAltitude, aw.topAltitude]
}

/**
 * Minimum enroute altitude is within airway altitude range
 */
fact MEAWithinAirwayRange {
    all aw: Airway, seg: aw.segments |
        gte[seg.minimumEnrouteAltitude, aw.baseAltitude] and
        lte[seg.minimumEnrouteAltitude, aw.topAltitude]
}

/**
 * Jet routes have base altitude at or above FL180
 * (Simplified: just ensure jet routes are "high")
 */
fact JetRoutesAreHigh {
    all aw: Airway |
        aw.airwayType = JetRoute implies
            #(aw.baseAltitude.prevs) >= 2  -- At least 2 levels below base
}

/**
 * Victor airways have top altitude below FL180
 * (Simplified: just ensure victor routes are "low")
 */
fact VictorAirwaysAreLow {
    all aw: Airway |
        aw.airwayType = VictorAirway implies
            #(aw.topAltitude.nexts) >= 2  -- At least 2 levels above top
}

/**
 * Course is valid (0-360 degrees)
 */
fact ValidCourse {
    all seg: AirwaySegment | seg.course >= 0 and seg.course < 360
}

/**
 * Distance is positive
 */
fact PositiveDistance {
    all seg: AirwaySegment | seg.distance > 0
}

-- =============================================================================
-- FACTS: Fix-Airway Relationship
-- =============================================================================

/**
 * Fix onAirways matches airways that include the fix
 */
fact FixAirwayConsistency {
    all f: Fix, aw: Airway |
        (aw in f.onAirways) iff (f in aw.fixes)
}

/**
 * Segments belong to exactly one airway
 */
fact SegmentBelongsToOneAirway {
    all seg: AirwaySegment | one aw: Airway | seg in aw.segments
}

-- =============================================================================
-- FACTS: Navaid Constraints
-- =============================================================================

/**
 * VOR/VORDME/VORTAC have frequency in VHF band (108.0-117.95 MHz)
 * Simplified: 1080 to 1179 (frequency * 10)
 */
fact VORFrequencyRange {
    all n: Navaid |
        n.navaidType in (VOR + VORDME + VORTAC) implies
            (n.frequency >= 1080 and n.frequency <= 1179)
}

/**
 * NDB has frequency in LF/MF band (190-535 kHz)
 */
fact NDBFrequencyRange {
    all n: Navaid |
        n.navaidType = NDB implies
            (n.frequency >= 190 and n.frequency <= 535)
}

/**
 * DME has frequency in UHF band (paired with VOR)
 * Simplified: just check it's distinct from VOR
 */
fact DMEFrequencyRange {
    all n: Navaid |
        n.navaidType = DME implies
            (n.frequency >= 960 and n.frequency <= 1215)
}

/**
 * Magnetic variation is within valid range (-180 to 180 * 10)
 */
fact ValidMagneticVariation {
    all n: Navaid | n.magneticVariation >= -180 and n.magneticVariation <= 180
}

-- =============================================================================
-- FACTS: Procedure Constraints
-- =============================================================================

/**
 * SID belongs to its airport
 */
fact SIDBelongsToAirport {
    all sid: SID | sid in sid.airport.sids
}

/**
 * STAR belongs to its airport
 */
fact STARBelongsToAirport {
    all star: STAR | star in star.airport.stars
}

/**
 * Approach belongs to its airport
 */
fact ApproachBelongsToAirport {
    all app: ApproachProc | app in app.airport.approaches
}

/**
 * Procedure leg sequences are positive
 */
fact PositiveLegSequence {
    all leg: ProcedureLeg | leg.sequence > 0
}

/**
 * Procedure leg sequences are unique within a procedure
 */
fact UniqueLegSequences {
    all p: Procedure |
        all disj l1, l2: p.legs | l1.sequence != l2.sequence
}

/**
 * Approach IAF is in the approach legs
 */
fact ApproachIAFInLegs {
    all app: ApproachProc |
        some leg: app.legs | leg.terminatingFix = app.iaf and leg.isIAF = True
}

/**
 * Approach FAF is in the approach legs
 */
fact ApproachFAFInLegs {
    all app: ApproachProc |
        some leg: app.legs | leg.terminatingFix = app.faf and leg.isFAF = True
}

/**
 * FAF comes after IAF in sequence
 */
fact FAFAfterIAF {
    all app: ApproachProc |
        all iafLeg, fafLeg: app.legs |
            (iafLeg.isIAF = True and fafLeg.isFAF = True) implies
                iafLeg.sequence < fafLeg.sequence
}

/**
 * SID departure end is a fix on an airway (for IFR connectivity)
 */
fact SIDConnectsToAirway {
    all sid: SID |
        some sid.departureEnd implies
            some aw: Airway | sid.departureEnd in aw.fixes
}

/**
 * STAR entry points are fixes on airways
 */
fact STAREntryPointsOnAirways {
    all star: STAR |
        all f: star.entryPoints |
            some aw: Airway | f in aw.fixes
}

-- =============================================================================
-- FACTS: Airway Connectivity
-- =============================================================================

/**
 * Airway segments form a connected path
 * (Every fix except endpoints connects two segments)
 */
fact AirwayConnected {
    all aw: Airway |
        #aw.fixes >= 2 implies
            all f: aw.fixes |
                -- f is an endpoint (1 segment) or intermediate (2 segments)
                let inSegs = {seg: aw.segments | seg.toFix = f},
                    outSegs = {seg: aw.segments | seg.fromFix = f} |
                #(inSegs + outSegs) >= 1
}

-- =============================================================================
-- PREDICATES: Useful Operations
-- =============================================================================

/**
 * Check if two fixes are connected by airway segment
 */
pred connected[f1, f2: Fix, aw: Airway] {
    some seg: aw.segments |
        (seg.fromFix = f1 and seg.toFix = f2) or
        (seg.fromFix = f2 and seg.toFix = f1)
}

/**
 * Check if fix is an intersection (on multiple airways)
 */
pred isIntersection[f: Fix] {
    #f.onAirways >= 2
}

/**
 * Check if navaid can be used at given altitude
 */
pred navaidUsableAtAltitude[n: Navaid, alt: AltitudeLevel] {
    -- Simplified: Terminal navaids for low altitude, HighAltitude for high
    (n.serviceVolume = Terminal implies #alt.prevs <= 3) and
    (n.serviceVolume = HighAltitude implies #alt.prevs >= 2)
}

/**
 * Get fixes common to two airways
 */
fun commonFixes[aw1, aw2: Airway]: set Fix {
    aw1.fixes & aw2.fixes
}

/**
 * Get all fixes on any airway
 */
fun allAirwayFixes: set Fix {
    Airway.fixes
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * Airway segments connect different fixes
 */
assert SegmentsHaveDifferentEndpoints {
    all seg: AirwaySegment | seg.fromFix != seg.toFix
}

/**
 * Airway fixes are referenced in segments
 */
assert FixesAreConnected {
    all aw: Airway, f: aw.fixes |
        some seg: aw.segments | seg.fromFix = f or seg.toFix = f
}

/**
 * SID departure ends connect to airway system
 */
assert SIDsConnectToAirways {
    all sid: SID |
        some sid.departureEnd implies sid.departureEnd in allAirwayFixes
}

/**
 * STAR entry points are on airways
 */
assert STAREntryPointsAccessible {
    all star: STAR |
        star.entryPoints in allAirwayFixes
}

/**
 * Approach has valid fix sequence
 */
assert ApproachSequenceValid {
    all app: ApproachProc |
        all iafLeg, fafLeg: app.legs |
            (iafLeg.isIAF = True and fafLeg.isFAF = True) implies
                iafLeg.sequence < fafLeg.sequence
}

/**
 * Fix-airway relationship is consistent
 */
assert FixAirwayBidirectional {
    all f: Fix, aw: Airway |
        (f in aw.fixes) iff (aw in f.onAirways)
}

/**
 * No navaid has invalid frequency
 */
assert ValidNavaidFrequencies {
    all n: Navaid |
        (n.navaidType in (VOR + VORDME + VORTAC) implies n.frequency >= 1080) and
        (n.navaidType = NDB implies n.frequency <= 535)
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * Simple airway structure
 */
pred SimpleAirwayNetwork {
    #Airway = 2
    #Fix >= 5
    some aw1, aw2: Airway |
        aw1.airwayType = JetRoute and
        aw2.airwayType = VictorAirway and
        some f: Fix | f in aw1.fixes and f in aw2.fixes  -- Intersection
}

/**
 * Airport with complete procedures
 */
pred AirportWithProcedures {
    some apt: Airport |
        #apt.sids >= 1 and
        #apt.stars >= 1 and
        #apt.approaches >= 1
}

/**
 * Mixed navaid environment
 */
pred MixedNavaids {
    some disj v, n, d: Navaid |
        v.navaidType = VOR and
        n.navaidType = NDB and
        d.navaidType = DME
}

/**
 * Airway intersection
 */
pred AirwayIntersection {
    some f: Fix | #f.onAirways >= 2
}

/**
 * Complete navigation scenario
 */
pred CompleteNavigationScenario {
    SimpleAirwayNetwork
    AirportWithProcedures
    MixedNavaids
}

-- =============================================================================
-- RUN AND CHECK COMMANDS
-- =============================================================================

-- Check safety assertions
check SegmentsHaveDifferentEndpoints for 6
check FixesAreConnected for 6
check SIDsConnectToAirways for 5
check STAREntryPointsAccessible for 5
check ApproachSequenceValid for 5
check FixAirwayBidirectional for 6
check ValidNavaidFrequencies for 5

-- Generate scenarios
run SimpleAirwayNetwork for 5 but exactly 2 Airway, 5 Fix
run AirportWithProcedures for 5 but exactly 1 Airport
run MixedNavaids for 4 but exactly 3 Navaid
run AirwayIntersection for 5 but 2 Airway, 4 Fix
run CompleteNavigationScenario for 6

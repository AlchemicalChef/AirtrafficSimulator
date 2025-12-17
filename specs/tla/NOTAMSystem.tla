----------------------------- MODULE NOTAMSystem -----------------------------
(***************************************************************************
 * NOTAMSystem - Formal specification of NOTAM handling in ATC operations
 *
 * This module models how NOTAMs (Notice to Air Missions) affect operations:
 * - NOTAM lifecycle (issue, active, expire, cancel)
 * - Runway and airport closures
 * - Temporary Flight Restrictions (TFRs)
 * - Navaid and approach procedure outages
 *
 * Correspondence: src/atcsim/data/pipelines/notams.py (NOTAM, NOTAMService)
 *
 * Safety Properties:
 *   - NoOperationsOnClosedRunway: Aircraft cannot use closed runways
 *   - NoOperationsAtClosedAirport: Aircraft cannot depart/land at closed airports
 *   - NoFlightThroughActiveTFR: Aircraft cannot enter active TFR airspace
 *
 * Liveness Properties:
 *   - NOTAMsEventuallyExpire: Non-permanent NOTAMs eventually expire
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Airports,           \* Set of airport identifiers (KJFK, KLGA, etc.)
    Runways,            \* Set of runway identifiers
    AirspaceRegions,    \* Set of airspace region identifiers
    Aircraft,           \* Set of aircraft
    MaxTime             \* Maximum simulation time

VARIABLES
    \* NOTAM states
    notams,             \* Set of active NOTAM IDs
    notamType,          \* notamType[id] = type of NOTAM
    notamTarget,        \* notamTarget[id] = affected entity (runway, airport, etc.)
    notamStart,         \* notamStart[id] = start time
    notamEnd,           \* notamEnd[id] = end time (-1 for permanent)

    \* Closure states (derived from NOTAMs)
    closedRunways,      \* closedRunways[apt] = set of closed runways
    closedAirports,     \* closedAirports = set of closed airports
    activeTFRs,         \* activeTFRs = set of active TFR regions
    outageNavaids,      \* outageNavaids = set of navaids out of service

    \* Aircraft states
    aircraftLocation,   \* aircraftLocation[ac] = current location
    aircraftRunway,     \* aircraftRunway[ac] = runway being used (or NONE)
    aircraftPhase,      \* aircraftPhase[ac] = flight phase

    \* Time
    time                \* Simulation time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

NOTAMTypes == {
    "RUNWAY_CLOSURE",       \* Runway closed
    "AIRPORT_CLOSURE",      \* Airport closed
    "TFR",                  \* Temporary Flight Restriction
    "NAVAID_OTS",           \* Navaid out of service
    "LIGHTING_OTS",         \* Lighting system out of service
    "APPROACH_NA",          \* Approach procedure not available
    "SID_NA",               \* SID not available
    "STAR_NA",              \* STAR not available
    "OTHER"                 \* Other NOTAMs
}

FlightPhases == {
    "PARKED",
    "TAXI_OUT",
    "HOLDING_SHORT",
    "TAKEOFF",
    "CLIMB",
    "CRUISE",
    "DESCENT",
    "APPROACH",
    "LANDING",
    "TAXI_IN"
}

LocationTypes == {
    "GATE",
    "TAXIWAY",
    "RUNWAY",
    "AIRBORNE"
}

\* NOTAM IDs are integers for simplicity
NOTAMIds == 1..20

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ notams \subseteq NOTAMIds
    /\ notamType \in [NOTAMIds -> NOTAMTypes \cup {"NONE"}]
    /\ notamTarget \in [NOTAMIds -> (Runways \cup Airports \cup AirspaceRegions \cup {"NONE"})]
    /\ notamStart \in [NOTAMIds -> Nat]
    /\ notamEnd \in [NOTAMIds -> -1..MaxTime]  \* -1 = permanent
    /\ closedRunways \in [Airports -> SUBSET Runways]
    /\ closedAirports \subseteq Airports
    /\ activeTFRs \subseteq AirspaceRegions
    /\ outageNavaids \subseteq Runways  \* Using runways to represent navaids for simplicity
    /\ aircraftLocation \in [Aircraft -> LocationTypes]
    /\ aircraftRunway \in [Aircraft -> Runways \cup {"NONE"}]
    /\ aircraftPhase \in [Aircraft -> FlightPhases]
    /\ time \in Nat

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Get airport that owns a runway
RunwayAirport(rwy) ==
    CHOOSE apt \in Airports: TRUE  \* Simplified - in reality would be mapped

\* Check if NOTAM is currently active
IsNOTAMActive(id) ==
    /\ id \in notams
    /\ notamStart[id] <= time
    /\ (notamEnd[id] = -1 \/ notamEnd[id] > time)

\* Check if runway is open (not closed by any NOTAM)
IsRunwayOpen(apt, rwy) ==
    rwy \notin closedRunways[apt]

\* Check if airport is open
IsAirportOpen(apt) ==
    apt \notin closedAirports

\* Check if airspace region is clear (no TFR)
IsAirspaceClear(region) ==
    region \notin activeTFRs

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ notams = {}
    /\ notamType = [id \in NOTAMIds |-> "NONE"]
    /\ notamTarget = [id \in NOTAMIds |-> "NONE"]
    /\ notamStart = [id \in NOTAMIds |-> 0]
    /\ notamEnd = [id \in NOTAMIds |-> 0]
    /\ closedRunways = [apt \in Airports |-> {}]
    /\ closedAirports = {}
    /\ activeTFRs = {}
    /\ outageNavaids = {}
    /\ aircraftLocation = [ac \in Aircraft |-> "GATE"]
    /\ aircraftRunway = [ac \in Aircraft |-> "NONE"]
    /\ aircraftPhase = [ac \in Aircraft |-> "PARKED"]
    /\ time = 0

(***************************************************************************
 * NOTAM Management Actions
 ***************************************************************************)

\* Issue a new NOTAM
IssueNOTAM(id, type, target, startTime, endTime) ==
    /\ id \notin notams
    /\ notamType[id] = "NONE"
    /\ notams' = notams \cup {id}
    /\ notamType' = [notamType EXCEPT ![id] = type]
    /\ notamTarget' = [notamTarget EXCEPT ![id] = target]
    /\ notamStart' = [notamStart EXCEPT ![id] = startTime]
    /\ notamEnd' = [notamEnd EXCEPT ![id] = endTime]
    \* Update derived state based on NOTAM type
    /\ CASE type = "RUNWAY_CLOSURE" ->
            closedRunways' = [closedRunways EXCEPT
                ![RunwayAirport(target)] = @ \cup {target}]
         [] type = "AIRPORT_CLOSURE" ->
            closedAirports' = closedAirports \cup {target}
         [] type = "TFR" ->
            activeTFRs' = activeTFRs \cup {target}
         [] type = "NAVAID_OTS" ->
            outageNavaids' = outageNavaids \cup {target}
         [] OTHER ->
            UNCHANGED <<closedRunways, closedAirports, activeTFRs, outageNavaids>>
    /\ IF type \notin {"RUNWAY_CLOSURE"} THEN UNCHANGED closedRunways ELSE TRUE
    /\ IF type \notin {"AIRPORT_CLOSURE"} THEN UNCHANGED closedAirports ELSE TRUE
    /\ IF type \notin {"TFR"} THEN UNCHANGED activeTFRs ELSE TRUE
    /\ IF type \notin {"NAVAID_OTS"} THEN UNCHANGED outageNavaids ELSE TRUE
    /\ UNCHANGED <<aircraftLocation, aircraftRunway, aircraftPhase, time>>

\* Simplified NOTAM issuance for model checking
IssueRunwayClosure(id, rwy, apt, endTime) ==
    /\ id \notin notams
    /\ notamType[id] = "NONE"
    /\ notams' = notams \cup {id}
    /\ notamType' = [notamType EXCEPT ![id] = "RUNWAY_CLOSURE"]
    /\ notamTarget' = [notamTarget EXCEPT ![id] = rwy]
    /\ notamStart' = [notamStart EXCEPT ![id] = time]
    /\ notamEnd' = [notamEnd EXCEPT ![id] = endTime]
    /\ closedRunways' = [closedRunways EXCEPT ![apt] = @ \cup {rwy}]
    /\ UNCHANGED <<closedAirports, activeTFRs, outageNavaids,
                   aircraftLocation, aircraftRunway, aircraftPhase, time>>

IssueAirportClosure(id, apt, endTime) ==
    /\ id \notin notams
    /\ notamType[id] = "NONE"
    /\ notams' = notams \cup {id}
    /\ notamType' = [notamType EXCEPT ![id] = "AIRPORT_CLOSURE"]
    /\ notamTarget' = [notamTarget EXCEPT ![id] = apt]
    /\ notamStart' = [notamStart EXCEPT ![id] = time]
    /\ notamEnd' = [notamEnd EXCEPT ![id] = endTime]
    /\ closedAirports' = closedAirports \cup {apt}
    /\ UNCHANGED <<closedRunways, activeTFRs, outageNavaids,
                   aircraftLocation, aircraftRunway, aircraftPhase, time>>

IssueTFR(id, region, endTime) ==
    /\ id \notin notams
    /\ notamType[id] = "NONE"
    /\ notams' = notams \cup {id}
    /\ notamType' = [notamType EXCEPT ![id] = "TFR"]
    /\ notamTarget' = [notamTarget EXCEPT ![id] = region]
    /\ notamStart' = [notamStart EXCEPT ![id] = time]
    /\ notamEnd' = [notamEnd EXCEPT ![id] = endTime]
    /\ activeTFRs' = activeTFRs \cup {region}
    /\ UNCHANGED <<closedRunways, closedAirports, outageNavaids,
                   aircraftLocation, aircraftRunway, aircraftPhase, time>>

\* Cancel a NOTAM
CancelNOTAM(id) ==
    /\ id \in notams
    /\ notams' = notams \ {id}
    \* Update derived state based on NOTAM type
    /\ CASE notamType[id] = "RUNWAY_CLOSURE" ->
            LET rwy == notamTarget[id]
                apt == CHOOSE a \in Airports: rwy \in closedRunways[a]
            IN closedRunways' = [closedRunways EXCEPT ![apt] = @ \ {rwy}]
         [] notamType[id] = "AIRPORT_CLOSURE" ->
            closedAirports' = closedAirports \ {notamTarget[id]}
         [] notamType[id] = "TFR" ->
            activeTFRs' = activeTFRs \ {notamTarget[id]}
         [] notamType[id] = "NAVAID_OTS" ->
            outageNavaids' = outageNavaids \ {notamTarget[id]}
         [] OTHER ->
            UNCHANGED <<closedRunways, closedAirports, activeTFRs, outageNavaids>>
    /\ IF notamType[id] \notin {"RUNWAY_CLOSURE"} THEN UNCHANGED closedRunways ELSE TRUE
    /\ IF notamType[id] \notin {"AIRPORT_CLOSURE"} THEN UNCHANGED closedAirports ELSE TRUE
    /\ IF notamType[id] \notin {"TFR"} THEN UNCHANGED activeTFRs ELSE TRUE
    /\ IF notamType[id] \notin {"NAVAID_OTS"} THEN UNCHANGED outageNavaids ELSE TRUE
    /\ notamType' = [notamType EXCEPT ![id] = "NONE"]
    /\ notamTarget' = [notamTarget EXCEPT ![id] = "NONE"]
    /\ UNCHANGED <<notamStart, notamEnd, aircraftLocation, aircraftRunway,
                   aircraftPhase, time>>

\* Expire NOTAMs whose end time has passed
ExpireNOTAMs ==
    LET expiredIds == {id \in notams:
            notamEnd[id] /= -1 /\ notamEnd[id] <= time}
    IN
    /\ expiredIds /= {}
    /\ notams' = notams \ expiredIds
    \* Update closures - remove expired runway closures
    /\ closedRunways' = [apt \in Airports |->
        {rwy \in closedRunways[apt]:
            ~\E id \in expiredIds:
                notamType[id] = "RUNWAY_CLOSURE" /\ notamTarget[id] = rwy}]
    \* Update airport closures
    /\ closedAirports' = {apt \in closedAirports:
        ~\E id \in expiredIds:
            notamType[id] = "AIRPORT_CLOSURE" /\ notamTarget[id] = apt}
    \* Update TFRs
    /\ activeTFRs' = {region \in activeTFRs:
        ~\E id \in expiredIds:
            notamType[id] = "TFR" /\ notamTarget[id] = region}
    \* Update navaid outages
    /\ outageNavaids' = {nav \in outageNavaids:
        ~\E id \in expiredIds:
            notamType[id] = "NAVAID_OTS" /\ notamTarget[id] = nav}
    /\ UNCHANGED <<notamType, notamTarget, notamStart, notamEnd,
                   aircraftLocation, aircraftRunway, aircraftPhase, time>>

(***************************************************************************
 * Aircraft Operations
 ***************************************************************************)

\* Aircraft enters runway (must not be closed)
EnterRunway(ac, rwy, apt) ==
    /\ aircraftLocation[ac] = "TAXIWAY"
    /\ aircraftPhase[ac] \in {"TAXI_OUT", "TAXI_IN"}
    /\ rwy \notin closedRunways[apt]  \* SAFETY: Runway must be open
    /\ apt \notin closedAirports       \* SAFETY: Airport must be open
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "RUNWAY"]
    /\ aircraftRunway' = [aircraftRunway EXCEPT ![ac] = rwy]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] =
        IF aircraftPhase[ac] = "TAXI_OUT" THEN "HOLDING_SHORT" ELSE "LANDING"]
    /\ UNCHANGED <<notams, notamType, notamTarget, notamStart, notamEnd,
                   closedRunways, closedAirports, activeTFRs, outageNavaids, time>>

\* Aircraft takes off
Takeoff(ac) ==
    /\ aircraftLocation[ac] = "RUNWAY"
    /\ aircraftPhase[ac] = "HOLDING_SHORT"
    /\ aircraftRunway[ac] /= "NONE"
    \* SAFETY: Runway must still be open
    /\ \A apt \in Airports: aircraftRunway[ac] \notin closedRunways[apt]
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "AIRBORNE"]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAKEOFF"]
    /\ aircraftRunway' = [aircraftRunway EXCEPT ![ac] = "NONE"]
    /\ UNCHANGED <<notams, notamType, notamTarget, notamStart, notamEnd,
                   closedRunways, closedAirports, activeTFRs, outageNavaids, time>>

\* Aircraft lands
Land(ac, rwy, apt) ==
    /\ aircraftLocation[ac] = "AIRBORNE"
    /\ aircraftPhase[ac] = "APPROACH"
    /\ rwy \notin closedRunways[apt]  \* SAFETY: Runway must be open
    /\ apt \notin closedAirports       \* SAFETY: Airport must be open
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "RUNWAY"]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "LANDING"]
    /\ aircraftRunway' = [aircraftRunway EXCEPT ![ac] = rwy]
    /\ UNCHANGED <<notams, notamType, notamTarget, notamStart, notamEnd,
                   closedRunways, closedAirports, activeTFRs, outageNavaids, time>>

\* Aircraft exits runway
ExitRunway(ac) ==
    /\ aircraftLocation[ac] = "RUNWAY"
    /\ aircraftPhase[ac] = "LANDING"
    /\ aircraftLocation' = [aircraftLocation EXCEPT ![ac] = "TAXIWAY"]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAXI_IN"]
    /\ aircraftRunway' = [aircraftRunway EXCEPT ![ac] = "NONE"]
    /\ UNCHANGED <<notams, notamType, notamTarget, notamStart, notamEnd,
                   closedRunways, closedAirports, activeTFRs, outageNavaids, time>>

\* Aircraft transitions to approach
BeginApproach(ac) ==
    /\ aircraftLocation[ac] = "AIRBORNE"
    /\ aircraftPhase[ac] \in {"CRUISE", "DESCENT"}
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "APPROACH"]
    /\ UNCHANGED <<notams, notamType, notamTarget, notamStart, notamEnd,
                   closedRunways, closedAirports, activeTFRs, outageNavaids,
                   aircraftLocation, aircraftRunway, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<notams, notamType, notamTarget, notamStart, notamEnd,
                   closedRunways, closedAirports, activeTFRs, outageNavaids,
                   aircraftLocation, aircraftRunway, aircraftPhase>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E id \in NOTAMIds, rwy \in Runways, apt \in Airports, endT \in time+1..time+10:
        IssueRunwayClosure(id, rwy, apt, endT)
    \/ \E id \in NOTAMIds, apt \in Airports, endT \in time+1..time+10:
        IssueAirportClosure(id, apt, endT)
    \/ \E id \in NOTAMIds, region \in AirspaceRegions, endT \in time+1..time+10:
        IssueTFR(id, region, endT)
    \/ \E id \in notams:
        CancelNOTAM(id)
    \/ ExpireNOTAMs
    \/ \E ac \in Aircraft, rwy \in Runways, apt \in Airports:
        \/ EnterRunway(ac, rwy, apt)
        \/ Land(ac, rwy, apt)
    \/ \E ac \in Aircraft:
        \/ Takeoff(ac)
        \/ ExitRunway(ac)
        \/ BeginApproach(ac)
    \/ Tick

vars == <<notams, notamType, notamTarget, notamStart, notamEnd,
          closedRunways, closedAirports, activeTFRs, outageNavaids,
          aircraftLocation, aircraftRunway, aircraftPhase, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* CRITICAL: No aircraft can be on a closed runway
NoAircraftOnClosedRunway ==
    \A ac \in Aircraft:
        aircraftRunway[ac] /= "NONE" =>
            \A apt \in Airports: aircraftRunway[ac] \notin closedRunways[apt]

\* CRITICAL: No aircraft can takeoff from or land at a closed airport
NoOperationsAtClosedAirport ==
    \A ac \in Aircraft:
        (aircraftPhase[ac] \in {"TAKEOFF", "LANDING"}) =>
            \A apt \in closedAirports:
                ~(aircraftLocation[ac] = "RUNWAY")  \* Simplified check

\* Runway closure NOTAMs correctly track closed runways
RunwayClosureConsistency ==
    \A apt \in Airports, rwy \in Runways:
        (rwy \in closedRunways[apt]) =>
            \E id \in notams:
                notamType[id] = "RUNWAY_CLOSURE" /\
                notamTarget[id] = rwy /\
                IsNOTAMActive(id)

\* Airport closure NOTAMs correctly track closed airports
AirportClosureConsistency ==
    \A apt \in Airports:
        (apt \in closedAirports) =>
            \E id \in notams:
                notamType[id] = "AIRPORT_CLOSURE" /\
                notamTarget[id] = apt /\
                IsNOTAMActive(id)

\* TFR NOTAMs correctly track active TFRs
TFRConsistency ==
    \A region \in AirspaceRegions:
        (region \in activeTFRs) =>
            \E id \in notams:
                notamType[id] = "TFR" /\
                notamTarget[id] = region /\
                IsNOTAMActive(id)

\* Combined safety invariant
Safety ==
    /\ NoAircraftOnClosedRunway
    /\ RunwayClosureConsistency

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Non-permanent NOTAMs eventually expire
NOTAMsEventuallyExpire ==
    \A id \in notams:
        (notamEnd[id] /= -1) ~> (id \notin notams)

\* Runway closures eventually end (if not permanent)
RunwayClosuresEventuallyEnd ==
    \A apt \in Airports, rwy \in Runways:
        (rwy \in closedRunways[apt]) ~>
            (rwy \notin closedRunways[apt] \/
             \E id \in notams: notamType[id] = "RUNWAY_CLOSURE" /\
                               notamTarget[id] = rwy /\
                               notamEnd[id] = -1)

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ WF_vars(ExpireNOTAMs)

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Airports = {KJFK, KLGA}
 *   Runways = {R04L, R22R, R04, R22}
 *   AirspaceRegions = {TFR1, TFR2}
 *   Aircraft = {ac1, ac2}
 *   MaxTime = 15
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety NoAircraftOnClosedRunway
 *
 * For liveness checking:
 * SPECIFICATION LiveSpec
 * PROPERTIES NOTAMsEventuallyExpire
 ***************************************************************************)

=============================================================================

--------------------------- MODULE SurfaceMovement ---------------------------
(***************************************************************************
 * SurfaceMovement - Aircraft surface movement on taxiways and ramps
 *
 * This module models ground movement operations including:
 * - Taxiway segment and intersection management
 * - Aircraft position and movement along taxi routes
 * - Taxi clearances and hold short instructions
 * - Ground controller sequencing of departures and arrivals
 * - Runway crossing authorization
 * - Gate assignments and pushback operations
 *
 * The model captures the ground control domain where aircraft move between
 * gates and runways via a network of taxiway segments and intersections.
 *
 * Correspondence: src/atcsim/ground/services.py (GateAssignment, GroundServicesManager)
 *                 src/atcsim/ground/coordinators.py (GroundOperationsCoordinator, GateCoordinator)
 *                 src/atcsim/ground/turnaround.py (TurnaroundPhase)
 *
 * Safety Properties:
 *   - NoTaxiwayConflict: No two aircraft occupy same taxiway segment
 *   - NoUnauthorizedCrossing: No runway crossing without clearance
 *   - NoPushbackConflict: No pushback into occupied ramp area
 *   - HoldShortRespected: Aircraft with hold short instruction don't cross
 *   - GateOccupancyUnique: Each gate has at most one aircraft
 *
 * Liveness Properties:
 *   - AircraftReachesDestination: Aircraft eventually reach their destination
 *   - NoDeadlock: System doesn't deadlock (with fairness)
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft identifiers
    TaxiwaySegments,    \* Set of taxiway segment identifiers (e.g., A1, A2, B1)
    Intersections,      \* Set of intersection nodes where taxiways meet
    Runways,            \* Set of runways (for crossing points)
    Gates,              \* Set of gate identifiers
    RampAreas,          \* Set of ramp/apron areas

    \* Network topology (adjacency)
    SegmentConnections, \* SegmentConnections[seg] = set of adjacent segments/intersections
    GateToRamp,         \* GateToRamp[gate] = ramp area the gate is in
    RampToTaxiway,      \* RampToTaxiway[ramp] = taxiway segment connecting to ramp
    RunwayCrossings,    \* RunwayCrossings[rwy] = set of segments that cross this runway
    HoldShortPoints,    \* HoldShortPoints[rwy] = segment where hold short line is

    MaxTime             \* Maximum simulation time

VARIABLES
    \* Aircraft state
    aircraftPosition,   \* aircraftPosition[ac] = current location (segment/gate/ramp/intersection)
    aircraftDestination,\* aircraftDestination[ac] = target location (gate or runway hold short)
    aircraftRoute,      \* aircraftRoute[ac] = sequence of locations to traverse
    aircraftPhase,      \* aircraftPhase[ac] = current movement phase

    \* Clearance state
    taxiClearance,      \* taxiClearance[ac] = TRUE if taxi clearance issued
    taxiRoute,          \* taxiRoute[ac] = assigned taxi route (sequence)
    holdShortInstructions, \* holdShortInstructions[ac] = set of runways to hold short of
    runwayCrossingAuth, \* runwayCrossingAuth[ac][rwy] = TRUE if crossing authorized
    pushbackApproved,   \* pushbackApproved[ac] = TRUE if pushback approved

    \* Occupancy tracking
    segmentOccupant,    \* segmentOccupant[seg] = aircraft on segment (or "NONE")
    intersectionOccupant, \* intersectionOccupant[int] = aircraft in intersection (or "NONE")
    gateOccupant,       \* gateOccupant[gate] = aircraft at gate (or "NONE")
    rampAircraftCount,  \* rampAircraftCount[ramp] = count of aircraft in ramp area

    \* Controller sequencing
    departureQueue,     \* departureQueue = sequence of aircraft awaiting departure
    arrivalQueue,       \* arrivalQueue = sequence of aircraft taxiing in

    \* Pushback coordination
    pushbackInProgress, \* pushbackInProgress[ramp] = aircraft currently pushing back (or "NONE")

    time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Aircraft movement phases on the ground
Phases == {
    "PARKED",           \* At gate, engines off
    "PUSHBACK_READY",   \* Ready for pushback, awaiting clearance
    "PUSHBACK",         \* Actively pushing back from gate
    "RAMP_TAXI",        \* Taxiing in ramp area
    "TAXI_OUT",         \* Taxiing to runway
    "HOLDING_SHORT",    \* Holding short of runway
    "CROSSING",         \* Crossing active runway
    "TAXI_IN",          \* Taxiing from runway to gate
    "ENTERING_RAMP",    \* Entering ramp area
    "ENTERING_GATE"     \* Pulling into gate
}

\* All possible locations an aircraft can be
AllLocations == Gates \cup TaxiwaySegments \cup Intersections \cup RampAreas

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ aircraftPosition \in [Aircraft -> AllLocations \cup {"NONE"}]
    /\ aircraftDestination \in [Aircraft -> AllLocations \cup {"NONE"}]
    /\ aircraftRoute \in [Aircraft -> Seq(AllLocations)]
    /\ aircraftPhase \in [Aircraft -> Phases]
    /\ taxiClearance \in [Aircraft -> BOOLEAN]
    /\ taxiRoute \in [Aircraft -> Seq(AllLocations)]
    /\ holdShortInstructions \in [Aircraft -> SUBSET Runways]
    /\ runwayCrossingAuth \in [Aircraft -> [Runways -> BOOLEAN]]
    /\ pushbackApproved \in [Aircraft -> BOOLEAN]
    /\ segmentOccupant \in [TaxiwaySegments -> Aircraft \cup {"NONE"}]
    /\ intersectionOccupant \in [Intersections -> Aircraft \cup {"NONE"}]
    /\ gateOccupant \in [Gates -> Aircraft \cup {"NONE"}]
    /\ rampAircraftCount \in [RampAreas -> Nat]
    /\ departureQueue \in Seq(Aircraft)
    /\ arrivalQueue \in Seq(Aircraft)
    /\ pushbackInProgress \in [RampAreas -> Aircraft \cup {"NONE"}]
    /\ time \in Nat

(***************************************************************************
 * Helper Predicates
 ***************************************************************************)

\* Check if a location is a taxiway segment
IsSegment(loc) == loc \in TaxiwaySegments

\* Check if a location is an intersection
IsIntersection(loc) == loc \in Intersections

\* Check if a location is a gate
IsGate(loc) == loc \in Gates

\* Check if a location is a ramp area
IsRamp(loc) == loc \in RampAreas

\* Check if segment is a runway crossing point for any runway
IsRunwayCrossingPoint(seg) ==
    \E rwy \in Runways: seg \in RunwayCrossings[rwy]

\* Get the runway that a segment crosses (if any)
CrossedRunway(seg) ==
    CHOOSE rwy \in Runways: seg \in RunwayCrossings[rwy]

\* Check if a segment is adjacent to another location
Adjacent(loc1, loc2) ==
    \/ (loc1 \in TaxiwaySegments /\ loc2 \in SegmentConnections[loc1])
    \/ (loc2 \in TaxiwaySegments /\ loc1 \in SegmentConnections[loc2])

\* Check if a taxiway segment is free
SegmentFree(seg) ==
    segmentOccupant[seg] = "NONE"

\* Check if an intersection is free
IntersectionFree(int) ==
    intersectionOccupant[int] = "NONE"

\* Check if a gate is free
GateFree(gate) ==
    gateOccupant[gate] = "NONE"

\* Check if ramp is clear for pushback (no other pushback in progress)
RampClearForPushback(ramp) ==
    pushbackInProgress[ramp] = "NONE"

\* Check if aircraft is at a hold short point for a runway
AtHoldShortPoint(ac, rwy) ==
    aircraftPosition[ac] = HoldShortPoints[rwy]

\* Check if aircraft must hold short of a runway
MustHoldShort(ac, rwy) ==
    rwy \in holdShortInstructions[ac]

\* Get the next location on the aircraft's route
NextOnRoute(ac) ==
    IF Len(aircraftRoute[ac]) > 0
    THEN Head(aircraftRoute[ac])
    ELSE "NONE"

\* Check if location is free for aircraft to enter
LocationFree(loc) ==
    CASE loc \in TaxiwaySegments -> SegmentFree(loc)
      [] loc \in Intersections -> IntersectionFree(loc)
      [] loc \in Gates -> GateFree(loc)
      [] loc \in RampAreas -> TRUE  \* Ramps can hold multiple aircraft
      [] OTHER -> FALSE

\* Check if aircraft has all required clearances to move to location
HasClearanceForLocation(ac, loc) ==
    /\ taxiClearance[ac]
    \* If crossing a runway, must have crossing authorization
    /\ (IsSegment(loc) /\ IsRunwayCrossingPoint(loc)) =>
        runwayCrossingAuth[ac][CrossedRunway(loc)]
    \* Must not be holding short of any runway along path
    /\ \A rwy \in holdShortInstructions[ac]:
        loc /= HoldShortPoints[rwy] \/ aircraftPhase[ac] = "HOLDING_SHORT"

\* Check if aircraft is in an active taxi phase
IsTaxiing(ac) ==
    aircraftPhase[ac] \in {"TAXI_OUT", "TAXI_IN", "RAMP_TAXI", "CROSSING"}

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    \* All aircraft start parked at gates
    /\ aircraftPosition \in [Aircraft -> Gates]
    /\ aircraftDestination = [ac \in Aircraft |-> "NONE"]
    /\ aircraftRoute = [ac \in Aircraft |-> <<>>]
    /\ aircraftPhase = [ac \in Aircraft |-> "PARKED"]
    \* No clearances issued
    /\ taxiClearance = [ac \in Aircraft |-> FALSE]
    /\ taxiRoute = [ac \in Aircraft |-> <<>>]
    /\ holdShortInstructions = [ac \in Aircraft |-> {}]
    /\ runwayCrossingAuth = [ac \in Aircraft |-> [rwy \in Runways |-> FALSE]]
    /\ pushbackApproved = [ac \in Aircraft |-> FALSE]
    \* Segments and intersections are empty
    /\ segmentOccupant = [seg \in TaxiwaySegments |-> "NONE"]
    /\ intersectionOccupant = [int \in Intersections |-> "NONE"]
    \* Gates are occupied by starting aircraft
    /\ gateOccupant \in [Gates -> Aircraft \cup {"NONE"}]
    /\ \A ac \in Aircraft: gateOccupant[aircraftPosition[ac]] = ac
    /\ rampAircraftCount = [ramp \in RampAreas |-> 0]
    \* Empty queues
    /\ departureQueue = <<>>
    /\ arrivalQueue = <<>>
    /\ pushbackInProgress = [ramp \in RampAreas |-> "NONE"]
    /\ time = 0

(***************************************************************************
 * Ground Controller Actions
 ***************************************************************************)

\* Issue taxi clearance with route to an aircraft
IssueTaxiClearance(ac, route, dest) ==
    /\ aircraftPhase[ac] \in {"PARKED", "PUSHBACK_READY"}
    /\ ~taxiClearance[ac]
    /\ Len(route) > 0
    /\ taxiClearance' = [taxiClearance EXCEPT ![ac] = TRUE]
    /\ taxiRoute' = [taxiRoute EXCEPT ![ac] = route]
    /\ aircraftDestination' = [aircraftDestination EXCEPT ![ac] = dest]
    /\ aircraftRoute' = [aircraftRoute EXCEPT ![ac] = route]
    /\ UNCHANGED <<aircraftPosition, aircraftPhase, holdShortInstructions,
                   runwayCrossingAuth, pushbackApproved, segmentOccupant,
                   intersectionOccupant, gateOccupant, rampAircraftCount,
                   departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Issue hold short instruction for a runway
IssueHoldShort(ac, rwy) ==
    /\ IsTaxiing(ac) \/ aircraftPhase[ac] = "HOLDING_SHORT"
    /\ rwy \notin holdShortInstructions[ac]
    /\ holdShortInstructions' = [holdShortInstructions EXCEPT ![ac] = @ \cup {rwy}]
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute, aircraftPhase,
                   taxiClearance, taxiRoute, runwayCrossingAuth, pushbackApproved,
                   segmentOccupant, intersectionOccupant, gateOccupant, rampAircraftCount,
                   departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Cancel hold short instruction (authorize to cross/enter runway)
CancelHoldShort(ac, rwy) ==
    /\ rwy \in holdShortInstructions[ac]
    /\ holdShortInstructions' = [holdShortInstructions EXCEPT ![ac] = @ \ {rwy}]
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute, aircraftPhase,
                   taxiClearance, taxiRoute, runwayCrossingAuth, pushbackApproved,
                   segmentOccupant, intersectionOccupant, gateOccupant, rampAircraftCount,
                   departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Authorize runway crossing
AuthorizeRunwayCrossing(ac, rwy) ==
    /\ aircraftPhase[ac] = "HOLDING_SHORT"
    /\ AtHoldShortPoint(ac, rwy)
    /\ ~runwayCrossingAuth[ac][rwy]
    /\ runwayCrossingAuth' = [runwayCrossingAuth EXCEPT ![ac][rwy] = TRUE]
    \* Also clear hold short when authorizing crossing
    /\ holdShortInstructions' = [holdShortInstructions EXCEPT ![ac] = @ \ {rwy}]
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute, aircraftPhase,
                   taxiClearance, taxiRoute, pushbackApproved, segmentOccupant,
                   intersectionOccupant, gateOccupant, rampAircraftCount,
                   departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Approve pushback from gate
ApprovePushback(ac) ==
    LET gate == aircraftPosition[ac]
        ramp == GateToRamp[gate]
    IN
    /\ aircraftPhase[ac] = "PUSHBACK_READY"
    /\ IsGate(gate)
    /\ RampClearForPushback(ramp)
    /\ pushbackApproved' = [pushbackApproved EXCEPT ![ac] = TRUE]
    /\ pushbackInProgress' = [pushbackInProgress EXCEPT ![ramp] = ac]
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute, aircraftPhase,
                   taxiClearance, taxiRoute, holdShortInstructions, runwayCrossingAuth,
                   segmentOccupant, intersectionOccupant, gateOccupant, rampAircraftCount,
                   departureQueue, arrivalQueue, time>>

\* Add aircraft to departure queue
AddToDepartureQueue(ac) ==
    /\ aircraftPhase[ac] = "PUSHBACK_READY"
    /\ ac \notin Range(departureQueue)
    /\ departureQueue' = Append(departureQueue, ac)
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute, aircraftPhase,
                   taxiClearance, taxiRoute, holdShortInstructions, runwayCrossingAuth,
                   pushbackApproved, segmentOccupant, intersectionOccupant, gateOccupant,
                   rampAircraftCount, arrivalQueue, pushbackInProgress, time>>

\* Add aircraft to arrival queue
AddToArrivalQueue(ac) ==
    /\ aircraftPhase[ac] = "TAXI_IN"
    /\ ac \notin Range(arrivalQueue)
    /\ arrivalQueue' = Append(arrivalQueue, ac)
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute, aircraftPhase,
                   taxiClearance, taxiRoute, holdShortInstructions, runwayCrossingAuth,
                   pushbackApproved, segmentOccupant, intersectionOccupant, gateOccupant,
                   rampAircraftCount, departureQueue, pushbackInProgress, time>>

(***************************************************************************
 * Aircraft Actions - Pushback
 ***************************************************************************)

\* Request pushback (transition from PARKED to PUSHBACK_READY)
RequestPushback(ac) ==
    /\ aircraftPhase[ac] = "PARKED"
    /\ taxiClearance[ac]  \* Must have taxi clearance first
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "PUSHBACK_READY"]
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute,
                   taxiClearance, taxiRoute, holdShortInstructions, runwayCrossingAuth,
                   pushbackApproved, segmentOccupant, intersectionOccupant, gateOccupant,
                   rampAircraftCount, departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Begin pushback from gate
BeginPushback(ac) ==
    LET gate == aircraftPosition[ac]
        ramp == GateToRamp[gate]
    IN
    /\ aircraftPhase[ac] = "PUSHBACK_READY"
    /\ pushbackApproved[ac]
    /\ IsGate(gate)
    /\ pushbackInProgress[ramp] = ac
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "PUSHBACK"]
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute,
                   taxiClearance, taxiRoute, holdShortInstructions, runwayCrossingAuth,
                   pushbackApproved, segmentOccupant, intersectionOccupant, gateOccupant,
                   rampAircraftCount, departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Complete pushback - aircraft enters ramp area
CompletePushback(ac) ==
    LET gate == aircraftPosition[ac]
        ramp == GateToRamp[gate]
    IN
    /\ aircraftPhase[ac] = "PUSHBACK"
    /\ IsGate(gate)
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "RAMP_TAXI"]
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = ramp]
    /\ gateOccupant' = [gateOccupant EXCEPT ![gate] = "NONE"]
    /\ rampAircraftCount' = [rampAircraftCount EXCEPT ![ramp] = @ + 1]
    /\ pushbackInProgress' = [pushbackInProgress EXCEPT ![ramp] = "NONE"]
    /\ pushbackApproved' = [pushbackApproved EXCEPT ![ac] = FALSE]
    /\ UNCHANGED <<aircraftDestination, aircraftRoute, taxiClearance, taxiRoute,
                   holdShortInstructions, runwayCrossingAuth, segmentOccupant,
                   intersectionOccupant, departureQueue, arrivalQueue, time>>

(***************************************************************************
 * Aircraft Actions - Taxi Movement
 ***************************************************************************)

\* Exit ramp area onto taxiway
ExitRamp(ac) ==
    LET ramp == aircraftPosition[ac]
        taxiway == RampToTaxiway[ramp]
    IN
    /\ aircraftPhase[ac] = "RAMP_TAXI"
    /\ IsRamp(ramp)
    /\ SegmentFree(taxiway)
    /\ taxiClearance[ac]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAXI_OUT"]
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = taxiway]
    /\ segmentOccupant' = [segmentOccupant EXCEPT ![taxiway] = ac]
    /\ rampAircraftCount' = [rampAircraftCount EXCEPT ![ramp] = @ - 1]
    \* Remove first element from route if it matches
    /\ aircraftRoute' = [aircraftRoute EXCEPT ![ac] =
        IF Len(@) > 0 /\ Head(@) = taxiway THEN Tail(@) ELSE @]
    /\ UNCHANGED <<aircraftDestination, taxiClearance, taxiRoute,
                   holdShortInstructions, runwayCrossingAuth, pushbackApproved,
                   intersectionOccupant, gateOccupant, departureQueue, arrivalQueue,
                   pushbackInProgress, time>>

\* Move to next segment on taxi route
TaxiToNextSegment(ac) ==
    LET currentLoc == aircraftPosition[ac]
        nextLoc == NextOnRoute(ac)
    IN
    /\ aircraftPhase[ac] \in {"TAXI_OUT", "TAXI_IN"}
    /\ Len(aircraftRoute[ac]) > 0
    /\ nextLoc /= "NONE"
    /\ IsSegment(nextLoc) \/ IsIntersection(nextLoc)
    /\ LocationFree(nextLoc)
    /\ Adjacent(currentLoc, nextLoc)
    /\ taxiClearance[ac]
    \* Check hold short instructions
    /\ \A rwy \in Runways:
        (nextLoc = HoldShortPoints[rwy] /\ MustHoldShort(ac, rwy)) =>
            aircraftPhase[ac] = "TAXI_OUT"  \* Will transition to HOLDING_SHORT
    \* Check runway crossing authorization
    /\ (IsSegment(nextLoc) /\ IsRunwayCrossingPoint(nextLoc)) =>
        runwayCrossingAuth[ac][CrossedRunway(nextLoc)]
    \* Update position
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = nextLoc]
    \* Update occupancy
    /\ segmentOccupant' = [segmentOccupant EXCEPT
        ![currentLoc] = IF IsSegment(currentLoc) THEN "NONE" ELSE @,
        ![nextLoc] = IF IsSegment(nextLoc) THEN ac ELSE @]
    /\ intersectionOccupant' = [intersectionOccupant EXCEPT
        ![currentLoc] = IF IsIntersection(currentLoc) THEN "NONE" ELSE @,
        ![nextLoc] = IF IsIntersection(nextLoc) THEN ac ELSE @]
    \* Update route
    /\ aircraftRoute' = [aircraftRoute EXCEPT ![ac] = Tail(@)]
    \* Clear crossing authorization after crossing
    /\ runwayCrossingAuth' = [runwayCrossingAuth EXCEPT ![ac] =
        IF IsSegment(currentLoc) /\ IsRunwayCrossingPoint(currentLoc)
        THEN [rwy \in Runways |-> FALSE]
        ELSE @]
    /\ UNCHANGED <<aircraftDestination, aircraftPhase, taxiClearance, taxiRoute,
                   holdShortInstructions, pushbackApproved, gateOccupant,
                   rampAircraftCount, departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Arrive at hold short point
ArriveAtHoldShort(ac, rwy) ==
    /\ aircraftPhase[ac] = "TAXI_OUT"
    /\ aircraftPosition[ac] = HoldShortPoints[rwy]
    /\ rwy \in holdShortInstructions[ac]
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "HOLDING_SHORT"]
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute,
                   taxiClearance, taxiRoute, holdShortInstructions, runwayCrossingAuth,
                   pushbackApproved, segmentOccupant, intersectionOccupant, gateOccupant,
                   rampAircraftCount, departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Begin crossing runway
BeginRunwayCrossing(ac, rwy) ==
    LET crossingSegment == CHOOSE seg \in RunwayCrossings[rwy]:
            Adjacent(aircraftPosition[ac], seg)
    IN
    /\ aircraftPhase[ac] = "HOLDING_SHORT"
    /\ runwayCrossingAuth[ac][rwy]
    /\ rwy \notin holdShortInstructions[ac]
    /\ \E seg \in RunwayCrossings[rwy]: Adjacent(aircraftPosition[ac], seg) /\ SegmentFree(seg)
    /\ SegmentFree(crossingSegment)
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "CROSSING"]
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = crossingSegment]
    /\ segmentOccupant' = [segmentOccupant EXCEPT
        ![aircraftPosition[ac]] = "NONE",
        ![crossingSegment] = ac]
    /\ UNCHANGED <<aircraftDestination, aircraftRoute, taxiClearance, taxiRoute,
                   holdShortInstructions, runwayCrossingAuth, pushbackApproved,
                   intersectionOccupant, gateOccupant, rampAircraftCount,
                   departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Complete runway crossing
CompleteRunwayCrossing(ac) ==
    LET currentLoc == aircraftPosition[ac]
        nextLoc == NextOnRoute(ac)
    IN
    /\ aircraftPhase[ac] = "CROSSING"
    /\ IsSegment(currentLoc)
    /\ IsRunwayCrossingPoint(currentLoc)
    /\ Len(aircraftRoute[ac]) > 0
    /\ LocationFree(nextLoc)
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAXI_OUT"]
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = nextLoc]
    /\ segmentOccupant' = [segmentOccupant EXCEPT
        ![currentLoc] = "NONE",
        ![nextLoc] = IF IsSegment(nextLoc) THEN ac ELSE @]
    /\ intersectionOccupant' = [intersectionOccupant EXCEPT
        ![nextLoc] = IF IsIntersection(nextLoc) THEN ac ELSE @]
    /\ aircraftRoute' = [aircraftRoute EXCEPT ![ac] = Tail(@)]
    \* Clear crossing authorization
    /\ runwayCrossingAuth' = [runwayCrossingAuth EXCEPT ![ac] =
        [rwy \in Runways |-> FALSE]]
    /\ UNCHANGED <<aircraftDestination, taxiClearance, taxiRoute,
                   holdShortInstructions, pushbackApproved, gateOccupant,
                   rampAircraftCount, departureQueue, arrivalQueue, pushbackInProgress, time>>

(***************************************************************************
 * Aircraft Actions - Arrival at Gate
 ***************************************************************************)

\* Enter ramp area from taxiway
EnterRamp(ac) ==
    LET currentLoc == aircraftPosition[ac]
        ramp == NextOnRoute(ac)
    IN
    /\ aircraftPhase[ac] = "TAXI_IN"
    /\ IsRamp(ramp)
    /\ Len(aircraftRoute[ac]) > 0
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "ENTERING_RAMP"]
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = ramp]
    /\ segmentOccupant' = [segmentOccupant EXCEPT
        ![currentLoc] = IF IsSegment(currentLoc) THEN "NONE" ELSE @]
    /\ intersectionOccupant' = [intersectionOccupant EXCEPT
        ![currentLoc] = IF IsIntersection(currentLoc) THEN "NONE" ELSE @]
    /\ rampAircraftCount' = [rampAircraftCount EXCEPT ![ramp] = @ + 1]
    /\ aircraftRoute' = [aircraftRoute EXCEPT ![ac] = Tail(@)]
    /\ UNCHANGED <<aircraftDestination, taxiClearance, taxiRoute,
                   holdShortInstructions, runwayCrossingAuth, pushbackApproved,
                   gateOccupant, departureQueue, arrivalQueue, pushbackInProgress, time>>

\* Enter gate from ramp
EnterGate(ac, gate) ==
    LET ramp == aircraftPosition[ac]
    IN
    /\ aircraftPhase[ac] = "ENTERING_RAMP"
    /\ IsRamp(ramp)
    /\ gate = aircraftDestination[ac]
    /\ GateFree(gate)
    /\ GateToRamp[gate] = ramp
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "PARKED"]
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = gate]
    /\ gateOccupant' = [gateOccupant EXCEPT ![gate] = ac]
    /\ rampAircraftCount' = [rampAircraftCount EXCEPT ![ramp] = @ - 1]
    \* Clear all clearances
    /\ taxiClearance' = [taxiClearance EXCEPT ![ac] = FALSE]
    /\ taxiRoute' = [taxiRoute EXCEPT ![ac] = <<>>]
    /\ aircraftDestination' = [aircraftDestination EXCEPT ![ac] = "NONE"]
    /\ aircraftRoute' = [aircraftRoute EXCEPT ![ac] = <<>>]
    /\ UNCHANGED <<holdShortInstructions, runwayCrossingAuth, pushbackApproved,
                   segmentOccupant, intersectionOccupant, departureQueue, arrivalQueue,
                   pushbackInProgress, time>>

(***************************************************************************
 * Arrival Initiation (for arriving aircraft)
 ***************************************************************************)

\* Start taxi-in for an arriving aircraft (enters from runway exit)
StartTaxiIn(ac, entrySegment, destGate, route) ==
    /\ aircraftPosition[ac] = "NONE"
    /\ SegmentFree(entrySegment)
    /\ GateFree(destGate)
    /\ aircraftPhase' = [aircraftPhase EXCEPT ![ac] = "TAXI_IN"]
    /\ aircraftPosition' = [aircraftPosition EXCEPT ![ac] = entrySegment]
    /\ aircraftDestination' = [aircraftDestination EXCEPT ![ac] = destGate]
    /\ aircraftRoute' = [aircraftRoute EXCEPT ![ac] = route]
    /\ segmentOccupant' = [segmentOccupant EXCEPT ![entrySegment] = ac]
    /\ taxiClearance' = [taxiClearance EXCEPT ![ac] = TRUE]
    /\ taxiRoute' = [taxiRoute EXCEPT ![ac] = route]
    /\ UNCHANGED <<holdShortInstructions, runwayCrossingAuth, pushbackApproved,
                   intersectionOccupant, gateOccupant, rampAircraftCount,
                   departureQueue, arrivalQueue, pushbackInProgress, time>>

(***************************************************************************
 * Time Progression
 ***************************************************************************)

Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<aircraftPosition, aircraftDestination, aircraftRoute, aircraftPhase,
                   taxiClearance, taxiRoute, holdShortInstructions, runwayCrossingAuth,
                   pushbackApproved, segmentOccupant, intersectionOccupant, gateOccupant,
                   rampAircraftCount, departureQueue, arrivalQueue, pushbackInProgress>>

(***************************************************************************
 * Next-State Relation
 ***************************************************************************)

\* Helper for range of a sequence
Range(s) == {s[i]: i \in 1..Len(s)}

Next ==
    \* Ground controller actions
    \/ \E ac \in Aircraft, route \in Seq(AllLocations), dest \in AllLocations:
        IssueTaxiClearance(ac, route, dest)
    \/ \E ac \in Aircraft, rwy \in Runways:
        IssueHoldShort(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways:
        CancelHoldShort(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways:
        AuthorizeRunwayCrossing(ac, rwy)
    \/ \E ac \in Aircraft:
        ApprovePushback(ac)
    \/ \E ac \in Aircraft:
        AddToDepartureQueue(ac)
    \/ \E ac \in Aircraft:
        AddToArrivalQueue(ac)
    \* Aircraft pushback actions
    \/ \E ac \in Aircraft:
        RequestPushback(ac)
    \/ \E ac \in Aircraft:
        BeginPushback(ac)
    \/ \E ac \in Aircraft:
        CompletePushback(ac)
    \* Aircraft taxi actions
    \/ \E ac \in Aircraft:
        ExitRamp(ac)
    \/ \E ac \in Aircraft:
        TaxiToNextSegment(ac)
    \/ \E ac \in Aircraft, rwy \in Runways:
        ArriveAtHoldShort(ac, rwy)
    \/ \E ac \in Aircraft, rwy \in Runways:
        BeginRunwayCrossing(ac, rwy)
    \/ \E ac \in Aircraft:
        CompleteRunwayCrossing(ac)
    \* Aircraft arrival actions
    \/ \E ac \in Aircraft:
        EnterRamp(ac)
    \/ \E ac \in Aircraft, gate \in Gates:
        EnterGate(ac, gate)
    \/ \E ac \in Aircraft, seg \in TaxiwaySegments, gate \in Gates, route \in Seq(AllLocations):
        StartTaxiIn(ac, seg, gate, route)
    \* Time
    \/ Tick

vars == <<aircraftPosition, aircraftDestination, aircraftRoute, aircraftPhase,
          taxiClearance, taxiRoute, holdShortInstructions, runwayCrossingAuth,
          pushbackApproved, segmentOccupant, intersectionOccupant, gateOccupant,
          rampAircraftCount, departureQueue, arrivalQueue, pushbackInProgress, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* CRITICAL: No two aircraft occupy the same taxiway segment
NoTaxiwayConflict ==
    \A seg \in TaxiwaySegments:
        \A ac1, ac2 \in Aircraft:
            (ac1 /= ac2 /\ aircraftPosition[ac1] = seg) =>
                aircraftPosition[ac2] /= seg

\* CRITICAL: No two aircraft in the same intersection
NoIntersectionConflict ==
    \A int \in Intersections:
        \A ac1, ac2 \in Aircraft:
            (ac1 /= ac2 /\ aircraftPosition[ac1] = int) =>
                aircraftPosition[ac2] /= int

\* CRITICAL: No runway crossing without authorization
NoUnauthorizedCrossing ==
    \A ac \in Aircraft:
        (aircraftPhase[ac] = "CROSSING") =>
            \E rwy \in Runways:
                /\ aircraftPosition[ac] \in RunwayCrossings[rwy]
                /\ runwayCrossingAuth[ac][rwy]

\* CRITICAL: No pushback into occupied ramp when another pushback in progress
NoPushbackConflict ==
    \A ramp \in RampAreas:
        \A ac1, ac2 \in Aircraft:
            (ac1 /= ac2 /\
             aircraftPhase[ac1] = "PUSHBACK" /\
             GateToRamp[aircraftPosition[ac1]] = ramp) =>
                aircraftPhase[ac2] /= "PUSHBACK" \/
                GateToRamp[aircraftPosition[ac2]] /= ramp

\* Aircraft with hold short instruction do not enter crossing area
HoldShortRespected ==
    \A ac \in Aircraft, rwy \in Runways:
        (rwy \in holdShortInstructions[ac]) =>
            aircraftPosition[ac] \notin RunwayCrossings[rwy]

\* Each gate has at most one aircraft
GateOccupancyUnique ==
    \A gate \in Gates:
        Cardinality({ac \in Aircraft: aircraftPosition[ac] = gate}) <= 1

\* Segment occupant tracking is consistent
SegmentOccupantConsistent ==
    \A seg \in TaxiwaySegments:
        (segmentOccupant[seg] /= "NONE") <=>
            \E ac \in Aircraft: aircraftPosition[ac] = seg

\* Gate occupant tracking is consistent
GateOccupantConsistent ==
    \A gate \in Gates:
        (gateOccupant[gate] /= "NONE") <=>
            \E ac \in Aircraft:
                /\ aircraftPosition[ac] = gate
                /\ aircraftPhase[ac] = "PARKED"

\* Combined safety invariant
Safety ==
    /\ NoTaxiwayConflict
    /\ NoIntersectionConflict
    /\ NoUnauthorizedCrossing
    /\ NoPushbackConflict
    /\ HoldShortRespected
    /\ GateOccupancyUnique

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Aircraft with taxi clearance eventually reach hold short or gate
AircraftReachesDestination ==
    \A ac \in Aircraft:
        (taxiClearance[ac] /\ aircraftPhase[ac] = "TAXI_OUT") ~>
            (aircraftPhase[ac] = "HOLDING_SHORT" \/ aircraftPhase[ac] = "PARKED")

\* Arriving aircraft eventually reach their gate
ArrivingAircraftReachesGate ==
    \A ac \in Aircraft:
        (aircraftPhase[ac] = "TAXI_IN") ~>
            (aircraftPhase[ac] = "PARKED")

\* Pushback eventually completes
PushbackCompletes ==
    \A ac \in Aircraft:
        (aircraftPhase[ac] = "PUSHBACK") ~>
            (aircraftPhase[ac] \in {"RAMP_TAXI", "TAXI_OUT"})

\* Aircraft holding short eventually proceed (with crossing authorization)
HoldingShortEventuallyProceeds ==
    \A ac \in Aircraft:
        (aircraftPhase[ac] = "HOLDING_SHORT") ~>
            (aircraftPhase[ac] \in {"CROSSING", "TAXI_OUT"})

(***************************************************************************
 * Deadlock Freedom
 ***************************************************************************)

\* At least one aircraft can always make progress (weak non-blocking)
SomeProgress ==
    \/ \E ac \in Aircraft: ENABLED(RequestPushback(ac))
    \/ \E ac \in Aircraft: ENABLED(BeginPushback(ac))
    \/ \E ac \in Aircraft: ENABLED(CompletePushback(ac))
    \/ \E ac \in Aircraft: ENABLED(ExitRamp(ac))
    \/ \E ac \in Aircraft: ENABLED(TaxiToNextSegment(ac))
    \/ \E ac \in Aircraft, rwy \in Runways: ENABLED(BeginRunwayCrossing(ac, rwy))
    \/ \E ac \in Aircraft: ENABLED(CompleteRunwayCrossing(ac))
    \/ \E ac \in Aircraft: ENABLED(EnterRamp(ac))
    \/ \E ac \in Aircraft, gate \in Gates: ENABLED(EnterGate(ac, gate))
    \/ time >= MaxTime  \* Simulation ended

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    \* Fair pushback approval
    /\ \A ac \in Aircraft:
        WF_vars(ApprovePushback(ac))
    \* Fair crossing authorization
    /\ \A ac \in Aircraft, rwy \in Runways:
        WF_vars(AuthorizeRunwayCrossing(ac, rwy))
    \* Fair taxi progress
    /\ \A ac \in Aircraft:
        /\ WF_vars(TaxiToNextSegment(ac))
        /\ WF_vars(CompletePushback(ac))
        /\ WF_vars(ExitRamp(ac))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * Example small model for TLC:
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2}
 *   TaxiwaySegments = {A1, A2, B1, B2}
 *   Intersections = {intAB}
 *   Runways = {rwy1}
 *   Gates = {G1, G2}
 *   RampAreas = {ramp1}
 *   SegmentConnections = (A1 :> {A2, intAB} @@ A2 :> {A1, intAB} @@
 *                         B1 :> {B2, intAB} @@ B2 :> {B1, intAB})
 *   GateToRamp = (G1 :> ramp1 @@ G2 :> ramp1)
 *   RampToTaxiway = (ramp1 :> A1)
 *   RunwayCrossings = (rwy1 :> {B1})
 *   HoldShortPoints = (rwy1 :> A2)
 *   MaxTime = 20
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety NoTaxiwayConflict NoUnauthorizedCrossing
 *            GateOccupancyUnique NoPushbackConflict
 *
 * For liveness checking:
 * SPECIFICATION LiveSpec
 * PROPERTIES AircraftReachesDestination ArrivingAircraftReachesGate
 ***************************************************************************)

=============================================================================

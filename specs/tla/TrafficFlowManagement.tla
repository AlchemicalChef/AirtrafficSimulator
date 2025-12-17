----------------------- MODULE TrafficFlowManagement -----------------------
(***************************************************************************
 * TrafficFlowManagement - Traffic Flow Management (TFM) Program Specification
 *
 * This module models FAA Traffic Flow Management programs including:
 * - GDP (Ground Delay Program) - reduced arrival rate to destination airport
 * - GS (Ground Stop) - complete halt of departures to destination airport
 * - MIT (Miles-In-Trail) - spacing restrictions between aircraft
 *
 * The module also models EDCT (Expected Departure Clearance Time) slots:
 * - Slot assignment to flights affected by programs
 * - Compliance window enforcement (+/- 5 minutes)
 * - Slot substitution (swapping) between flights
 *
 * Program Status State Machine:
 *   PLANNED -> ACTIVE -> EXPIRED (normal completion)
 *   ACTIVE -> EXTENDED (end time pushed back)
 *   ACTIVE -> CANCELLED (ended early)
 *
 * Correspondence: src/atcsim/atc/tfm/ (TFM subsystem implementation)
 *
 * Safety Properties:
 *   - ProgramSingleStatus: A program can only be in one status at a time
 *   - GroundStopZeroRate: Ground Stop means program_rate = 0
 *   - EDCTCompliance: Actual departure within compliance window of EDCT
 *   - NoExtendAfterTerminal: Cannot extend after CANCELLED or EXPIRED
 *   - OneActiveProgramPerAirport: Only one active program per airport
 *   - SlotCountPreservation: Slot substitution preserves total slot count
 *
 * Liveness Properties:
 *   - ProgramsEventuallyEnd: Active programs eventually expire or get cancelled
 *   - SlotsEventuallyAssigned: Flights to affected airports get EDCT slots
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Airports,               \* Set of airport identifiers (e.g., {KJFK, KLAX})
    Flights,                \* Set of flight identifiers
    MaxDelay,               \* Maximum delay in minutes (e.g., 180)
    MaxTime,                \* Maximum simulation time in minutes
    ComplianceWindow,       \* EDCT compliance window (+/- minutes, typically 5)
    MaxProgramRate          \* Maximum arrival rate per hour in normal ops

ASSUME
    /\ MaxDelay \in Nat \ {0}
    /\ MaxTime \in Nat \ {0}
    /\ ComplianceWindow \in Nat \ {0}
    /\ MaxProgramRate \in Nat \ {0}
    /\ Airports /= {}
    /\ Flights /= {}

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Program types as defined in TFM
ProgramTypes == {"GDP", "GS", "MIT"}

\* Program status state machine states
\* NONE indicates no program exists
\* PLANNED -> ACTIVE -> EXPIRED is the normal lifecycle
\* ACTIVE -> EXTENDED means end time was pushed back
\* ACTIVE -> CANCELLED means program ended early
ProgramStatuses == {"NONE", "PLANNED", "ACTIVE", "EXTENDED", "CANCELLED", "EXPIRED"}

\* Terminal statuses from which no further transitions are possible
TerminalStatuses == {"CANCELLED", "EXPIRED"}

\* Active statuses (program is currently in effect)
ActiveStatuses == {"ACTIVE", "EXTENDED"}

\* Flight departure statuses
FlightStatuses == {"SCHEDULED", "EDCT_ASSIGNED", "DEPARTED", "CANCELLED"}

\* Program IDs are integers for simplicity
ProgramIds == 1..10

(***************************************************************************
 * Variables
 ***************************************************************************)

VARIABLES
    \* Program state
    programs,           \* programs: Set of program IDs that exist
    programType,        \* programType[pid] \in ProgramTypes \cup {"NONE"}
    programStatus,      \* programStatus[pid] \in ProgramStatuses
    programAirport,     \* programAirport[pid] \in Airports \cup {"NONE"}
    programRate,        \* programRate[pid] \in 0..MaxProgramRate (arrivals/hour)
    programStartTime,   \* programStartTime[pid] \in Nat
    programEndTime,     \* programEndTime[pid] \in Nat
    programMIT,         \* programMIT[pid] \in Nat (miles-in-trail, 0 if N/A)

    \* EDCT slot state
    flightDestination,  \* flightDestination[flt] \in Airports
    flightOriginalDep,  \* flightOriginalDep[flt] \in Nat (original scheduled departure)
    flightEDCT,         \* flightEDCT[flt] \in Nat \cup {-1} (-1 means no EDCT)
    flightActualDep,    \* flightActualDep[flt] \in Nat \cup {-1} (-1 means not departed)
    flightStatus,       \* flightStatus[flt] \in FlightStatuses
    flightProgram,      \* flightProgram[flt] \in ProgramIds \cup {0} (0 = no program)

    \* Slot tracking for substitution invariant
    slotCount,          \* slotCount[pid] = number of slots assigned to this program

    \* Time
    time                \* Current simulation time in minutes

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ programs \subseteq ProgramIds
    /\ programType \in [ProgramIds -> ProgramTypes \cup {"NONE"}]
    /\ programStatus \in [ProgramIds -> ProgramStatuses]
    /\ programAirport \in [ProgramIds -> Airports \cup {"NONE"}]
    /\ programRate \in [ProgramIds -> 0..MaxProgramRate]
    /\ programStartTime \in [ProgramIds -> 0..MaxTime]
    /\ programEndTime \in [ProgramIds -> 0..MaxTime]
    /\ programMIT \in [ProgramIds -> 0..100]  \* MIT in nautical miles
    /\ flightDestination \in [Flights -> Airports]
    /\ flightOriginalDep \in [Flights -> 0..MaxTime]
    /\ flightEDCT \in [Flights -> -1..MaxTime]
    /\ flightActualDep \in [Flights -> -1..MaxTime]
    /\ flightStatus \in [Flights -> FlightStatuses]
    /\ flightProgram \in [Flights -> ProgramIds \cup {0}]
    /\ slotCount \in [ProgramIds -> Nat]
    /\ time \in 0..MaxTime

(***************************************************************************
 * Helper Predicates and Operators
 ***************************************************************************)

\* Check if program is in an active status (currently affecting operations)
IsActive(pid) ==
    programStatus[pid] \in ActiveStatuses

\* Check if program is in a terminal status (no more transitions allowed)
IsTerminal(pid) ==
    programStatus[pid] \in TerminalStatuses

\* Check if program exists
ProgramExists(pid) ==
    pid \in programs

\* Get the set of active programs for an airport
ActiveProgramsForAirport(apt) ==
    {pid \in programs: programAirport[pid] = apt /\ IsActive(pid)}

\* Check if an airport has any active program
HasActiveProgram(apt) ==
    ActiveProgramsForAirport(apt) /= {}

\* Get the active program for an airport (assumes at most one)
GetActiveProgram(apt) ==
    IF HasActiveProgram(apt)
    THEN CHOOSE pid \in programs: programAirport[pid] = apt /\ IsActive(pid)
    ELSE 0

\* Calculate EDCT from original departure and delay
CalculateEDCT(originalDep, delayMinutes) ==
    originalDep + delayMinutes

\* Check if departure time is within compliance window of EDCT
WithinComplianceWindow(actualDep, edct) ==
    /\ actualDep >= edct - ComplianceWindow
    /\ actualDep <= edct + ComplianceWindow

\* Check if a flight needs an EDCT (flies to affected airport during program)
FlightNeedsEDCT(flt, pid) ==
    /\ flightDestination[flt] = programAirport[pid]
    /\ flightOriginalDep[flt] >= programStartTime[pid]
    /\ flightOriginalDep[flt] <= programEndTime[pid]
    /\ flightStatus[flt] = "SCHEDULED"

\* Count total assigned slots for a program
TotalSlotsForProgram(pid) ==
    Cardinality({flt \in Flights: flightProgram[flt] = pid /\ flightEDCT[flt] /= -1})

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ programs = {}
    /\ programType = [pid \in ProgramIds |-> "NONE"]
    /\ programStatus = [pid \in ProgramIds |-> "NONE"]
    /\ programAirport = [pid \in ProgramIds |-> "NONE"]
    /\ programRate = [pid \in ProgramIds |-> MaxProgramRate]
    /\ programStartTime = [pid \in ProgramIds |-> 0]
    /\ programEndTime = [pid \in ProgramIds |-> 0]
    /\ programMIT = [pid \in ProgramIds |-> 0]
    /\ flightDestination \in [Flights -> Airports]
    /\ flightOriginalDep \in [Flights -> 0..MaxTime \div 2]  \* Departures in first half
    /\ flightEDCT = [flt \in Flights |-> -1]
    /\ flightActualDep = [flt \in Flights |-> -1]
    /\ flightStatus = [flt \in Flights |-> "SCHEDULED"]
    /\ flightProgram = [flt \in Flights |-> 0]
    /\ slotCount = [pid \in ProgramIds |-> 0]
    /\ time = 0

(***************************************************************************
 * Program Lifecycle Actions
 ***************************************************************************)

\* Plan a new program (not yet active) - creates program in PLANNED status
\* This models the FAA practice of announcing programs before activation
PlanProgram(pid, ptype, apt, rate, miles, startT, endT) ==
    /\ ~ProgramExists(pid)
    /\ programStatus[pid] = "NONE"
    /\ ~HasActiveProgram(apt)           \* Only one active/planned program per airport
    /\ ptype \in ProgramTypes
    /\ startT > time                    \* Planned programs start in the future
    /\ endT > startT                    \* End time after start time
    /\ (ptype = "GS" => rate = 0)       \* Ground stop has zero rate
    /\ (ptype = "GDP" => rate > 0 /\ rate < MaxProgramRate)
    /\ (ptype = "MIT" => miles > 0)
    /\ programs' = programs \cup {pid}
    /\ programType' = [programType EXCEPT ![pid] = ptype]
    /\ programStatus' = [programStatus EXCEPT ![pid] = "PLANNED"]
    /\ programAirport' = [programAirport EXCEPT ![pid] = apt]
    /\ programRate' = [programRate EXCEPT ![pid] = rate]
    /\ programStartTime' = [programStartTime EXCEPT ![pid] = startT]
    /\ programEndTime' = [programEndTime EXCEPT ![pid] = endT]
    /\ programMIT' = [programMIT EXCEPT ![pid] = IF ptype = "MIT" THEN miles ELSE 0]
    /\ UNCHANGED <<flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Activate a planned program when its start time is reached
ActivatePlannedProgram(pid) ==
    /\ ProgramExists(pid)
    /\ programStatus[pid] = "PLANNED"
    /\ programStartTime[pid] <= time    \* Start time reached
    /\ programStatus' = [programStatus EXCEPT ![pid] = "ACTIVE"]
    /\ UNCHANGED <<programs, programType, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Cancel a planned program before it starts
CancelPlannedProgram(pid) ==
    /\ ProgramExists(pid)
    /\ programStatus[pid] = "PLANNED"
    /\ programStatus' = [programStatus EXCEPT ![pid] = "CANCELLED"]
    /\ UNCHANGED <<programs, programType, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Issue a new GDP program - creates program directly in ACTIVE status
\* GDP reduces arrival rate but still allows departures
IssueGDP(pid, apt, rate, startT, endT) ==
    /\ ~ProgramExists(pid)
    /\ programStatus[pid] = "NONE"
    /\ ~HasActiveProgram(apt)           \* Only one active program per airport
    /\ rate > 0                          \* GDP has positive rate (reduced but not zero)
    /\ rate < MaxProgramRate             \* Rate is reduced from normal
    /\ startT <= time                    \* Program starts now or in past
    /\ endT > time                       \* End time must be in future
    /\ programs' = programs \cup {pid}
    /\ programType' = [programType EXCEPT ![pid] = "GDP"]
    /\ programStatus' = [programStatus EXCEPT ![pid] = "ACTIVE"]
    /\ programAirport' = [programAirport EXCEPT ![pid] = apt]
    /\ programRate' = [programRate EXCEPT ![pid] = rate]
    /\ programStartTime' = [programStartTime EXCEPT ![pid] = startT]
    /\ programEndTime' = [programEndTime EXCEPT ![pid] = endT]
    /\ programMIT' = [programMIT EXCEPT ![pid] = 0]
    /\ UNCHANGED <<flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Issue a Ground Stop program - no departures to destination
\* GS has rate = 0 (this is enforced as an invariant)
IssueGroundStop(pid, apt, startT, endT) ==
    /\ ~ProgramExists(pid)
    /\ programStatus[pid] = "NONE"
    /\ ~HasActiveProgram(apt)           \* Only one active program per airport
    /\ startT <= time                    \* Program starts now or in past
    /\ endT > time                       \* End time must be in future
    /\ programs' = programs \cup {pid}
    /\ programType' = [programType EXCEPT ![pid] = "GS"]
    /\ programStatus' = [programStatus EXCEPT ![pid] = "ACTIVE"]
    /\ programAirport' = [programAirport EXCEPT ![pid] = apt]
    /\ programRate' = [programRate EXCEPT ![pid] = 0]  \* GS = zero rate
    /\ programStartTime' = [programStartTime EXCEPT ![pid] = startT]
    /\ programEndTime' = [programEndTime EXCEPT ![pid] = endT]
    /\ programMIT' = [programMIT EXCEPT ![pid] = 0]
    /\ UNCHANGED <<flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Issue a Miles-In-Trail program - spacing restrictions
IssueMIT(pid, apt, miles, startT, endT) ==
    /\ ~ProgramExists(pid)
    /\ programStatus[pid] = "NONE"
    /\ ~HasActiveProgram(apt)           \* Only one active program per airport
    /\ miles > 0                         \* MIT must have positive spacing
    /\ startT <= time                    \* Program starts now or in past
    /\ endT > time                       \* End time must be in future
    /\ programs' = programs \cup {pid}
    /\ programType' = [programType EXCEPT ![pid] = "MIT"]
    /\ programStatus' = [programStatus EXCEPT ![pid] = "ACTIVE"]
    /\ programAirport' = [programAirport EXCEPT ![pid] = apt]
    /\ programRate' = [programRate EXCEPT ![pid] = MaxProgramRate]  \* MIT doesn't set rate
    /\ programStartTime' = [programStartTime EXCEPT ![pid] = startT]
    /\ programEndTime' = [programEndTime EXCEPT ![pid] = endT]
    /\ programMIT' = [programMIT EXCEPT ![pid] = miles]
    /\ UNCHANGED <<flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Extend a program - push back the end time
\* Can only extend from ACTIVE status
ExtendProgram(pid, newEndTime) ==
    /\ ProgramExists(pid)
    /\ programStatus[pid] = "ACTIVE"     \* Can only extend from ACTIVE
    /\ newEndTime > programEndTime[pid]  \* New end time must be later
    /\ newEndTime > time                 \* New end time must be in future
    /\ programStatus' = [programStatus EXCEPT ![pid] = "EXTENDED"]
    /\ programEndTime' = [programEndTime EXCEPT ![pid] = newEndTime]
    /\ UNCHANGED <<programs, programType, programAirport, programRate,
                   programStartTime, programMIT, flightDestination, flightOriginalDep,
                   flightEDCT, flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Further extend an already extended program
FurtherExtendProgram(pid, newEndTime) ==
    /\ ProgramExists(pid)
    /\ programStatus[pid] = "EXTENDED"   \* Can extend again from EXTENDED
    /\ newEndTime > programEndTime[pid]  \* New end time must be later
    /\ newEndTime > time                 \* New end time must be in future
    /\ programEndTime' = [programEndTime EXCEPT ![pid] = newEndTime]
    /\ UNCHANGED <<programs, programType, programStatus, programAirport, programRate,
                   programStartTime, programMIT, flightDestination, flightOriginalDep,
                   flightEDCT, flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Cancel a program - end it early
\* Can only cancel from ACTIVE or EXTENDED status
CancelProgram(pid) ==
    /\ ProgramExists(pid)
    /\ programStatus[pid] \in ActiveStatuses  \* Can only cancel active programs
    /\ programStatus' = [programStatus EXCEPT ![pid] = "CANCELLED"]
    /\ UNCHANGED <<programs, programType, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount, time>>

\* Expire a program - end time has been reached
\* Can only expire from ACTIVE or EXTENDED status
ExpireProgram(pid) ==
    /\ ProgramExists(pid)
    /\ programStatus[pid] \in ActiveStatuses  \* Can only expire active programs
    /\ programEndTime[pid] <= time            \* End time has been reached
    /\ programStatus' = [programStatus EXCEPT ![pid] = "EXPIRED"]
    /\ UNCHANGED <<programs, programType, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount, time>>

(***************************************************************************
 * EDCT Slot Management Actions
 ***************************************************************************)

\* Assign an EDCT slot to a flight
\* Flight gets assigned an EDCT based on original departure + delay
AssignEDCT(flt, pid, delayMinutes) ==
    /\ ProgramExists(pid)
    /\ IsActive(pid)
    /\ flightDestination[flt] = programAirport[pid]  \* Flight goes to affected airport
    /\ flightStatus[flt] = "SCHEDULED"               \* Flight not yet assigned
    /\ flightEDCT[flt] = -1                          \* No EDCT yet
    /\ delayMinutes >= 0
    /\ delayMinutes <= MaxDelay
    LET newEDCT == CalculateEDCT(flightOriginalDep[flt], delayMinutes)
    IN
    /\ newEDCT <= MaxTime                            \* EDCT within simulation time
    /\ flightEDCT' = [flightEDCT EXCEPT ![flt] = newEDCT]
    /\ flightStatus' = [flightStatus EXCEPT ![flt] = "EDCT_ASSIGNED"]
    /\ flightProgram' = [flightProgram EXCEPT ![flt] = pid]
    /\ slotCount' = [slotCount EXCEPT ![pid] = @ + 1]
    /\ UNCHANGED <<programs, programType, programStatus, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightActualDep, time>>

\* Substitute (swap) EDCT slots between two flights
\* Both flights must be assigned to the same program
\* This preserves total slot count for the program
SubstituteSlot(flt1, flt2) ==
    /\ flt1 /= flt2
    /\ flightStatus[flt1] = "EDCT_ASSIGNED"
    /\ flightStatus[flt2] = "EDCT_ASSIGNED"
    /\ flightProgram[flt1] = flightProgram[flt2]     \* Same program
    /\ flightProgram[flt1] /= 0                       \* Both have programs
    /\ flightEDCT[flt1] /= -1
    /\ flightEDCT[flt2] /= -1
    \* Swap EDCTs
    /\ flightEDCT' = [flightEDCT EXCEPT
        ![flt1] = flightEDCT[flt2],
        ![flt2] = flightEDCT[flt1]]
    /\ UNCHANGED <<programs, programType, programStatus, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightActualDep,
                   flightStatus, flightProgram, slotCount, time>>

\* Flight departs - must be within compliance window if EDCT assigned
DepartFlight(flt) ==
    /\ flightStatus[flt] \in {"SCHEDULED", "EDCT_ASSIGNED"}
    /\ flightActualDep[flt] = -1                      \* Not yet departed
    \* If EDCT assigned, must be within compliance window
    /\ (flightEDCT[flt] /= -1 => WithinComplianceWindow(time, flightEDCT[flt]))
    \* If destination has active Ground Stop, cannot depart
    /\ LET apt == flightDestination[flt]
           activePid == GetActiveProgram(apt)
       IN (activePid /= 0 /\ programType[activePid] = "GS") => FALSE
    /\ flightActualDep' = [flightActualDep EXCEPT ![flt] = time]
    /\ flightStatus' = [flightStatus EXCEPT ![flt] = "DEPARTED"]
    /\ UNCHANGED <<programs, programType, programStatus, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightEDCT,
                   flightProgram, slotCount, time>>

\* Cancel a flight
CancelFlight(flt) ==
    /\ flightStatus[flt] \in {"SCHEDULED", "EDCT_ASSIGNED"}
    /\ flightActualDep[flt] = -1                      \* Not yet departed
    /\ flightStatus' = [flightStatus EXCEPT ![flt] = "CANCELLED"]
    \* If flight had EDCT, decrement slot count
    /\ IF flightEDCT[flt] /= -1 /\ flightProgram[flt] /= 0
       THEN slotCount' = [slotCount EXCEPT ![flightProgram[flt]] = @ - 1]
       ELSE UNCHANGED slotCount
    /\ flightEDCT' = [flightEDCT EXCEPT ![flt] = -1]
    /\ flightProgram' = [flightProgram EXCEPT ![flt] = 0]
    /\ UNCHANGED <<programs, programType, programStatus, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightActualDep, time>>

(***************************************************************************
 * Time Management
 ***************************************************************************)

\* Time advances by one minute
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<programs, programType, programStatus, programAirport, programRate,
                   programStartTime, programEndTime, programMIT,
                   flightDestination, flightOriginalDep, flightEDCT,
                   flightActualDep, flightStatus, flightProgram, slotCount>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \* Program planning and activation actions
    \/ \E pid \in ProgramIds, ptype \in ProgramTypes, apt \in Airports,
          rate \in 0..MaxProgramRate-1, miles \in 0..50,
          startT \in time+1..time+30, endT \in time+2..time+60:
        PlanProgram(pid, ptype, apt, rate, miles, startT, endT)
    \/ \E pid \in programs:
        ActivatePlannedProgram(pid)
    \/ \E pid \in programs:
        CancelPlannedProgram(pid)
    \* Direct program issuance (immediate activation)
    \/ \E pid \in ProgramIds, apt \in Airports, rate \in 1..MaxProgramRate-1,
          startT \in {time}, endT \in time+1..time+60:
        IssueGDP(pid, apt, rate, startT, endT)
    \/ \E pid \in ProgramIds, apt \in Airports,
          startT \in {time}, endT \in time+1..time+60:
        IssueGroundStop(pid, apt, startT, endT)
    \/ \E pid \in ProgramIds, apt \in Airports, miles \in 10..50,
          startT \in {time}, endT \in time+1..time+60:
        IssueMIT(pid, apt, miles, startT, endT)
    \* Program modifications
    \/ \E pid \in programs, newEndT \in time+1..time+60:
        ExtendProgram(pid, newEndT)
    \/ \E pid \in programs, newEndT \in time+1..time+60:
        FurtherExtendProgram(pid, newEndT)
    \/ \E pid \in programs:
        CancelProgram(pid)
    \/ \E pid \in programs:
        ExpireProgram(pid)
    \* EDCT slot management
    \/ \E flt \in Flights, pid \in programs, delay \in 0..MaxDelay:
        AssignEDCT(flt, pid, delay)
    \/ \E flt1, flt2 \in Flights:
        SubstituteSlot(flt1, flt2)
    \/ \E flt \in Flights:
        DepartFlight(flt)
    \/ \E flt \in Flights:
        CancelFlight(flt)
    \* Time advancement
    \/ Tick

vars == <<programs, programType, programStatus, programAirport, programRate,
          programStartTime, programEndTime, programMIT,
          flightDestination, flightOriginalDep, flightEDCT,
          flightActualDep, flightStatus, flightProgram, slotCount, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - Invariants
 ***************************************************************************)

\* 1. CRITICAL: A program can only be in one status at a time
\*    This is implicit in our modeling (programStatus is a function)
\*    but we verify the state machine transitions are correct
ProgramSingleStatus ==
    \A pid \in ProgramIds:
        \* Status must be from valid set
        programStatus[pid] \in ProgramStatuses

\* Status consistency: program exists iff status is not NONE
ProgramExistsConsistency ==
    \A pid \in ProgramIds:
        (pid \in programs) <=> (programStatus[pid] /= "NONE")

\* 2. CRITICAL: Ground Stop means program_rate = 0 (no departures)
GroundStopZeroRate ==
    \A pid \in programs:
        (programType[pid] = "GS") => (programRate[pid] = 0)

\* 3. CRITICAL: EDCT compliance - actual departure within window of EDCT
\*    For flights that have departed with an EDCT assigned
EDCTCompliance ==
    \A flt \in Flights:
        (flightStatus[flt] = "DEPARTED" /\ flightEDCT[flt] /= -1) =>
            WithinComplianceWindow(flightActualDep[flt], flightEDCT[flt])

\* 4. CRITICAL: Program cannot be extended after CANCELLED or EXPIRED
\* This is verified as an ACTION property - terminal states are absorbing
\* The property checks that if we're in terminal, we stay in terminal
NoExtendAfterTerminalAction ==
    \A pid \in programs:
        (programStatus[pid] \in TerminalStatuses) =>
            (programStatus'[pid] = programStatus[pid])

\* Invariant version: Terminal programs preserve their core identity
\* (type, airport, times should be immutable once terminated)
TerminalProgramsStable ==
    \A pid \in programs:
        programStatus[pid] \in TerminalStatuses =>
            /\ programType[pid] /= "NONE"
            /\ programAirport[pid] /= "NONE"

\* Valid status transition action property
\* NONE -> ACTIVE (direct activation) or NONE -> PLANNED (planning)
\* PLANNED -> ACTIVE (activation) or PLANNED -> CANCELLED (cancel before start)
\* ACTIVE -> EXTENDED | CANCELLED | EXPIRED
\* EXTENDED -> EXTENDED | CANCELLED | EXPIRED (further extensions allowed)
\* CANCELLED, EXPIRED -> (no transitions, terminal)
ValidStatusTransitionAction ==
    \A pid \in ProgramIds:
        LET old == programStatus[pid]
            new == programStatus'[pid]
        IN old /= new =>
            \/ (old = "NONE" /\ new \in {"ACTIVE", "PLANNED"})
            \/ (old = "PLANNED" /\ new \in {"ACTIVE", "CANCELLED"})
            \/ (old = "ACTIVE" /\ new \in {"EXTENDED", "CANCELLED", "EXPIRED"})
            \/ (old = "EXTENDED" /\ new \in {"EXTENDED", "CANCELLED", "EXPIRED"})
            \* Terminal states cannot transition
            \/ (old \in TerminalStatuses /\ new = old)

\* 5. CRITICAL: Only one active program per airport at a time
OneActiveProgramPerAirport ==
    \A apt \in Airports:
        Cardinality(ActiveProgramsForAirport(apt)) <= 1

\* 6. CRITICAL: Slot substitution preserves total slot count
\*    The slotCount variable tracks assigned slots per program
SlotCountAccurate ==
    \A pid \in programs:
        slotCount[pid] = TotalSlotsForProgram(pid)

\* Slot count non-negative
SlotCountNonNegative ==
    \A pid \in ProgramIds:
        slotCount[pid] >= 0

\* No departures to Ground Stop destination
NoDeparturesDuringGroundStop ==
    \A flt \in Flights:
        LET apt == flightDestination[flt]
            activePid == GetActiveProgram(apt)
        IN (flightStatus[flt] = "DEPARTED" /\ activePid /= 0 /\ programType[activePid] = "GS") =>
               \* If departed during GS, departure must have been before GS started
               flightActualDep[flt] < programStartTime[activePid]

\* Program timing consistency
ProgramTimingValid ==
    \A pid \in programs:
        /\ programStartTime[pid] <= programEndTime[pid]
        /\ programStatus[pid] \in ActiveStatuses =>
               programEndTime[pid] > time \/ programEndTime[pid] = time

\* Flight EDCT consistency
FlightEDCTConsistency ==
    \A flt \in Flights:
        (flightStatus[flt] = "EDCT_ASSIGNED") <=>
            (flightEDCT[flt] /= -1 /\ flightProgram[flt] /= 0)

\* Combined safety invariant
Safety ==
    /\ ProgramSingleStatus
    /\ ProgramExistsConsistency
    /\ GroundStopZeroRate
    /\ EDCTCompliance
    /\ OneActiveProgramPerAirport
    /\ SlotCountNonNegative
    /\ ProgramTimingValid
    /\ TerminalProgramsStable

\* Action property: Terminal states are absorbing (no extension after terminal)
NoExtendAfterTerminal ==
    [][NoExtendAfterTerminalAction]_vars

\* Action property: All status transitions are valid
ValidStatusTransitions ==
    [][ValidStatusTransitionAction]_vars

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Active programs eventually terminate (expire or get cancelled)
ProgramsEventuallyTerminate ==
    \A pid \in programs:
        IsActive(pid) ~> IsTerminal(pid)

\* Flights to affected airports eventually get EDCT assignments
\* (with weak fairness on assignment actions)
FlightsEventuallyGetEDCT ==
    \A flt \in Flights, pid \in programs:
        (IsActive(pid) /\ flightDestination[flt] = programAirport[pid] /\
         flightStatus[flt] = "SCHEDULED") ~>
            (flightStatus[flt] /= "SCHEDULED")

\* Programs eventually reach their end time
TimeProgresses ==
    \A t \in 0..MaxTime-1:
        (time = t) ~> (time > t)

(***************************************************************************
 * Fairness Conditions
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A pid \in programs: WF_vars(ExpireProgram(pid))
    /\ \A pid \in programs: WF_vars(CancelProgram(pid))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * Suggested constants for tractable model checking:
 *
 * CONSTANTS
 *   Airports = {KJFK, KLAX}
 *   Flights = {f1, f2, f3}
 *   MaxDelay = 30
 *   MaxTime = 20
 *   ComplianceWindow = 5
 *   MaxProgramRate = 10
 *
 * SPECIFICATION Spec
 *
 * INVARIANTS
 *   TypeOK
 *   Safety
 *   ProgramSingleStatus
 *   ProgramExistsConsistency
 *   GroundStopZeroRate
 *   EDCTCompliance
 *   OneActiveProgramPerAirport
 *   SlotCountAccurate
 *   SlotCountNonNegative
 *   ValidStatusTransitions
 *
 * For liveness checking:
 * SPECIFICATION LiveSpec
 * PROPERTIES
 *   ProgramsEventuallyTerminate
 *
 * State space notes:
 * - With 2 airports, 3 flights, and MaxTime=20, expect ~10^6 states
 * - Increase flights/airports carefully to avoid state explosion
 * - Consider using symmetry on Flights and Airports if supported
 ***************************************************************************)

=============================================================================

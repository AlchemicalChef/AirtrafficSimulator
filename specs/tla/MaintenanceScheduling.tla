--------------------------- MODULE MaintenanceScheduling ---------------------------
(*
 * Maintenance Scheduling and Compliance Specification
 *
 * This specification models aircraft maintenance check scheduling,
 * MEL (Minimum Equipment List) expiration tracking, and AD (Airworthiness
 * Directive) compliance per 14 CFR Parts 43, 91, and 121.
 *
 * Key Safety Properties:
 * - Aircraft cannot dispatch with overdue maintenance checks
 * - MEL items must be cleared before category expiration
 * - AD compliance is mandatory before flight
 *
 * References:
 * - 14 CFR 121.367: Maintenance, preventive maintenance, and alteration programs
 * - 14 CFR 121.628: Inoperable instruments and equipment (MEL)
 * - 14 CFR Part 39: Airworthiness Directives
 *)

EXTENDS Integers, Sequences, FiniteSets, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft tail numbers
    CheckTypes,         \* Set of check types: {A_CHECK, C_CHECK, D_CHECK}
    MELCategories,      \* Set of MEL categories: {A, B, C, D}
    MaxFlightHours,     \* Maximum flight hours in simulation
    MaxCycles,          \* Maximum cycles in simulation
    MaxCalendarDays     \* Maximum calendar days in simulation

(* Check interval thresholds - simplified for specification *)
CONSTANTS
    A_CHECK_HOURS,      \* A-check interval in flight hours (e.g., 500)
    C_CHECK_HOURS,      \* C-check interval in flight hours (e.g., 5000)
    D_CHECK_HOURS,      \* D-check interval in flight hours (e.g., 25000)
    A_CHECK_DAYS,       \* A-check calendar limit (e.g., 60)
    C_CHECK_DAYS,       \* C-check calendar limit (e.g., 600)
    D_CHECK_DAYS        \* D-check calendar limit (e.g., 2190)

(* MEL category expiration in days *)
CONSTANTS
    MEL_A_DAYS,         \* Category A: typically 3 days max
    MEL_B_DAYS,         \* Category B: 3 days
    MEL_C_DAYS,         \* Category C: 10 days
    MEL_D_DAYS          \* Category D: 120 days

ASSUME
    /\ A_CHECK_HOURS > 0
    /\ C_CHECK_HOURS > A_CHECK_HOURS
    /\ D_CHECK_HOURS > C_CHECK_HOURS
    /\ MEL_A_DAYS > 0
    /\ MEL_B_DAYS >= MEL_A_DAYS
    /\ MEL_C_DAYS >= MEL_B_DAYS
    /\ MEL_D_DAYS >= MEL_C_DAYS

(* -------------------------------------------------------------------------
 * STATE VARIABLES
 * ------------------------------------------------------------------------- *)

VARIABLES
    \* Aircraft maintenance state
    aircraftHours,          \* Aircraft -> total flight hours
    aircraftCycles,         \* Aircraft -> total cycles
    hoursSinceACheck,       \* Aircraft -> hours since last A-check
    hoursSinceCCheck,       \* Aircraft -> hours since last C-check
    hoursSinceDCheck,       \* Aircraft -> hours since last D-check
    daysSinceACheck,        \* Aircraft -> days since last A-check
    daysSinceCCheck,        \* Aircraft -> days since last C-check
    daysSinceDCheck,        \* Aircraft -> days since last D-check

    \* Dispatch status
    dispatchStatus,         \* Aircraft -> {"AVAILABLE", "AOG", "IN_MAINTENANCE", "GROUNDED"}

    \* MEL tracking
    melItems,               \* Aircraft -> Set of {itemId, category, daysRemaining}

    \* AD compliance
    openADs,                \* Aircraft -> Set of AD numbers not yet complied
    groundingADs,           \* Set of ADs that require grounding if non-compliant

    \* Simulation time
    currentDay,             \* Current simulation day
    currentHour             \* Current simulation hour (0-23)

vars == <<aircraftHours, aircraftCycles, hoursSinceACheck, hoursSinceCCheck,
          hoursSinceDCheck, daysSinceACheck, daysSinceCCheck, daysSinceDCheck,
          dispatchStatus, melItems, openADs, groundingADs, currentDay, currentHour>>

(* -------------------------------------------------------------------------
 * TYPE INVARIANTS
 * ------------------------------------------------------------------------- *)

TypeOK ==
    /\ aircraftHours \in [Aircraft -> 0..MaxFlightHours]
    /\ aircraftCycles \in [Aircraft -> 0..MaxCycles]
    /\ hoursSinceACheck \in [Aircraft -> 0..MaxFlightHours]
    /\ hoursSinceCCheck \in [Aircraft -> 0..MaxFlightHours]
    /\ hoursSinceDCheck \in [Aircraft -> 0..MaxFlightHours]
    /\ daysSinceACheck \in [Aircraft -> 0..MaxCalendarDays]
    /\ daysSinceCCheck \in [Aircraft -> 0..MaxCalendarDays]
    /\ daysSinceDCheck \in [Aircraft -> 0..MaxCalendarDays]
    /\ dispatchStatus \in [Aircraft -> {"AVAILABLE", "AOG", "IN_MAINTENANCE", "GROUNDED"}]
    /\ currentDay \in 0..MaxCalendarDays
    /\ currentHour \in 0..23

(* -------------------------------------------------------------------------
 * HELPER PREDICATES
 * ------------------------------------------------------------------------- *)

\* Check if A-check is due for an aircraft
ACheckDue(ac) ==
    \/ hoursSinceACheck[ac] >= A_CHECK_HOURS
    \/ daysSinceACheck[ac] >= A_CHECK_DAYS

\* Check if C-check is due for an aircraft
CCheckDue(ac) ==
    \/ hoursSinceCCheck[ac] >= C_CHECK_HOURS
    \/ daysSinceCCheck[ac] >= C_CHECK_DAYS

\* Check if D-check is due for an aircraft
DCheckDue(ac) ==
    \/ hoursSinceDCheck[ac] >= D_CHECK_HOURS
    \/ daysSinceDCheck[ac] >= D_CHECK_DAYS

\* Check if any maintenance check is overdue
CheckOverdue(ac) ==
    ACheckDue(ac) \/ CCheckDue(ac) \/ DCheckDue(ac)

\* Check if any MEL item has expired
MELExpired(ac) ==
    \E item \in melItems[ac]: item.daysRemaining <= 0

\* Check if aircraft has grounding AD non-compliant
HasGroundingAD(ac) ==
    openADs[ac] \cap groundingADs /= {}

\* Check if aircraft can legally dispatch
CanDispatch(ac) ==
    /\ dispatchStatus[ac] = "AVAILABLE"
    /\ ~CheckOverdue(ac)
    /\ ~MELExpired(ac)
    /\ ~HasGroundingAD(ac)

(* -------------------------------------------------------------------------
 * SAFETY INVARIANTS (CRITICAL)
 * ------------------------------------------------------------------------- *)

(*
 * SAFETY-1: No Flight With Overdue Check
 *
 * An aircraft with an overdue maintenance check cannot be in flight.
 * This is per 14 CFR 121.367 - maintenance program compliance.
 *)
NoFlightWithOverdueCheck ==
    \A ac \in Aircraft:
        CheckOverdue(ac) =>
            dispatchStatus[ac] \in {"AOG", "IN_MAINTENANCE", "GROUNDED"}

(*
 * SAFETY-2: MEL Expiration Enforced
 *
 * An aircraft with expired MEL items cannot dispatch.
 * Per 14 CFR 121.628 - inoperable instruments and equipment.
 *)
MELExpirationEnforced ==
    \A ac \in Aircraft:
        MELExpired(ac) =>
            dispatchStatus[ac] \in {"AOG", "GROUNDED"}

(*
 * SAFETY-3: AD Compliance Required
 *
 * An aircraft with non-compliant grounding ADs cannot dispatch.
 * Per 14 CFR Part 39 - Airworthiness Directives.
 *)
ADComplianceRequired ==
    \A ac \in Aircraft:
        HasGroundingAD(ac) =>
            dispatchStatus[ac] = "GROUNDED"

(*
 * SAFETY-4: Check Interval Compliance
 *
 * Aircraft checks must be performed within regulatory limits.
 * No aircraft should accumulate more than the maximum interval
 * without a check being completed.
 *)
CheckIntervalCompliance ==
    \A ac \in Aircraft:
        /\ hoursSinceACheck[ac] <= A_CHECK_HOURS + 50  \* Small grace period
        /\ hoursSinceCCheck[ac] <= C_CHECK_HOURS + 100
        /\ hoursSinceDCheck[ac] <= D_CHECK_HOURS + 200

(*
 * Combined Safety Invariant
 *)
SafetyInvariant ==
    /\ NoFlightWithOverdueCheck
    /\ MELExpirationEnforced
    /\ ADComplianceRequired

(* -------------------------------------------------------------------------
 * INITIAL STATE
 * ------------------------------------------------------------------------- *)

Init ==
    /\ aircraftHours = [ac \in Aircraft |-> 0]
    /\ aircraftCycles = [ac \in Aircraft |-> 0]
    /\ hoursSinceACheck = [ac \in Aircraft |-> 0]
    /\ hoursSinceCCheck = [ac \in Aircraft |-> 0]
    /\ hoursSinceDCheck = [ac \in Aircraft |-> 0]
    /\ daysSinceACheck = [ac \in Aircraft |-> 0]
    /\ daysSinceCCheck = [ac \in Aircraft |-> 0]
    /\ daysSinceDCheck = [ac \in Aircraft |-> 0]
    /\ dispatchStatus = [ac \in Aircraft |-> "AVAILABLE"]
    /\ melItems = [ac \in Aircraft |-> {}]
    /\ openADs = [ac \in Aircraft |-> {}]
    /\ groundingADs = {}
    /\ currentDay = 0
    /\ currentHour = 0

(* -------------------------------------------------------------------------
 * ACTIONS
 * ------------------------------------------------------------------------- *)

(*
 * LogFlight: Record a completed flight
 *
 * Increments flight hours and cycles, updates time since checks.
 * Aircraft must be in AVAILABLE status to fly.
 *)
LogFlight(ac, hours) ==
    /\ dispatchStatus[ac] = "AVAILABLE"
    /\ CanDispatch(ac)
    /\ hours > 0
    /\ aircraftHours' = [aircraftHours EXCEPT ![ac] = @ + hours]
    /\ aircraftCycles' = [aircraftCycles EXCEPT ![ac] = @ + 1]
    /\ hoursSinceACheck' = [hoursSinceACheck EXCEPT ![ac] = @ + hours]
    /\ hoursSinceCCheck' = [hoursSinceCCheck EXCEPT ![ac] = @ + hours]
    /\ hoursSinceDCheck' = [hoursSinceDCheck EXCEPT ![ac] = @ + hours]
    /\ UNCHANGED <<daysSinceACheck, daysSinceCCheck, daysSinceDCheck,
                   dispatchStatus, melItems, openADs, groundingADs,
                   currentDay, currentHour>>

(*
 * CompleteACheck: Complete an A-check
 *
 * Resets A-check counters. C-check and D-check counters unchanged.
 *)
CompleteACheck(ac) ==
    /\ dispatchStatus[ac] = "IN_MAINTENANCE"
    /\ hoursSinceACheck' = [hoursSinceACheck EXCEPT ![ac] = 0]
    /\ daysSinceACheck' = [daysSinceACheck EXCEPT ![ac] = 0]
    /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "AVAILABLE"]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, hoursSinceCCheck,
                   hoursSinceDCheck, daysSinceCCheck, daysSinceDCheck,
                   melItems, openADs, groundingADs, currentDay, currentHour>>

(*
 * CompleteCCheck: Complete a C-check
 *
 * Resets both A-check and C-check counters (C-check encompasses A-check work).
 *)
CompleteCCheck(ac) ==
    /\ dispatchStatus[ac] = "IN_MAINTENANCE"
    /\ hoursSinceACheck' = [hoursSinceACheck EXCEPT ![ac] = 0]
    /\ hoursSinceCCheck' = [hoursSinceCCheck EXCEPT ![ac] = 0]
    /\ daysSinceACheck' = [daysSinceACheck EXCEPT ![ac] = 0]
    /\ daysSinceCCheck' = [daysSinceCCheck EXCEPT ![ac] = 0]
    /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "AVAILABLE"]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, hoursSinceDCheck,
                   daysSinceDCheck, melItems, openADs, groundingADs,
                   currentDay, currentHour>>

(*
 * CompleteDCheck: Complete a D-check (heavy maintenance)
 *
 * Resets all check counters (D-check is comprehensive).
 *)
CompleteDCheck(ac) ==
    /\ dispatchStatus[ac] = "IN_MAINTENANCE"
    /\ hoursSinceACheck' = [hoursSinceACheck EXCEPT ![ac] = 0]
    /\ hoursSinceCCheck' = [hoursSinceCCheck EXCEPT ![ac] = 0]
    /\ hoursSinceDCheck' = [hoursSinceDCheck EXCEPT ![ac] = 0]
    /\ daysSinceACheck' = [daysSinceACheck EXCEPT ![ac] = 0]
    /\ daysSinceCCheck' = [daysSinceCCheck EXCEPT ![ac] = 0]
    /\ daysSinceDCheck' = [daysSinceDCheck EXCEPT ![ac] = 0]
    /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "AVAILABLE"]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, melItems, openADs,
                   groundingADs, currentDay, currentHour>>

(*
 * SendToMaintenance: Send aircraft to maintenance
 *
 * Changes dispatch status to IN_MAINTENANCE.
 *)
SendToMaintenance(ac) ==
    /\ dispatchStatus[ac] \in {"AVAILABLE", "AOG", "GROUNDED"}
    /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "IN_MAINTENANCE"]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, hoursSinceACheck,
                   hoursSinceCCheck, hoursSinceDCheck, daysSinceACheck,
                   daysSinceCCheck, daysSinceDCheck, melItems, openADs,
                   groundingADs, currentDay, currentHour>>

(*
 * GroundAircraft: Ground an aircraft
 *
 * Sets status to GROUNDED (typically due to check overdue or AD).
 *)
GroundAircraft(ac) ==
    /\ dispatchStatus[ac] = "AVAILABLE"
    /\ (CheckOverdue(ac) \/ HasGroundingAD(ac) \/ MELExpired(ac))
    /\ dispatchStatus' = [dispatchStatus EXCEPT ![ac] = "GROUNDED"]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, hoursSinceACheck,
                   hoursSinceCCheck, hoursSinceDCheck, daysSinceACheck,
                   daysSinceCCheck, daysSinceDCheck, melItems, openADs,
                   groundingADs, currentDay, currentHour>>

(*
 * DeferMELItem: Defer an inoperative item under MEL
 *
 * Adds an MEL item with category-based expiration.
 *)
DeferMELItem(ac, itemId, category) ==
    /\ dispatchStatus[ac] = "AVAILABLE"
    /\ category \in MELCategories
    /\ LET days == CASE category = "A" -> MEL_A_DAYS
                    [] category = "B" -> MEL_B_DAYS
                    [] category = "C" -> MEL_C_DAYS
                    [] category = "D" -> MEL_D_DAYS
                    [] OTHER -> 0
       IN melItems' = [melItems EXCEPT ![ac] =
                       @ \cup {[itemId |-> itemId,
                               category |-> category,
                               daysRemaining |-> days]}]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, hoursSinceACheck,
                   hoursSinceCCheck, hoursSinceDCheck, daysSinceACheck,
                   daysSinceCCheck, daysSinceDCheck, dispatchStatus,
                   openADs, groundingADs, currentDay, currentHour>>

(*
 * ClearMELItem: Clear/rectify an MEL item
 *)
ClearMELItem(ac, itemId) ==
    /\ \E item \in melItems[ac]: item.itemId = itemId
    /\ melItems' = [melItems EXCEPT ![ac] =
                    {item \in @ : item.itemId /= itemId}]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, hoursSinceACheck,
                   hoursSinceCCheck, hoursSinceDCheck, daysSinceACheck,
                   daysSinceCCheck, daysSinceDCheck, dispatchStatus,
                   openADs, groundingADs, currentDay, currentHour>>

(*
 * ComplyWithAD: Record AD compliance
 *)
ComplyWithAD(ac, adNumber) ==
    /\ adNumber \in openADs[ac]
    /\ openADs' = [openADs EXCEPT ![ac] = @ \ {adNumber}]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, hoursSinceACheck,
                   hoursSinceCCheck, hoursSinceDCheck, daysSinceACheck,
                   daysSinceCCheck, daysSinceDCheck, dispatchStatus,
                   melItems, groundingADs, currentDay, currentHour>>

(*
 * AdvanceDay: Advance simulation by one day
 *
 * Increments calendar counters and decrements MEL remaining days.
 *)
AdvanceDay ==
    /\ currentDay' = currentDay + 1
    /\ daysSinceACheck' = [ac \in Aircraft |-> daysSinceACheck[ac] + 1]
    /\ daysSinceCCheck' = [ac \in Aircraft |-> daysSinceCCheck[ac] + 1]
    /\ daysSinceDCheck' = [ac \in Aircraft |-> daysSinceDCheck[ac] + 1]
    \* Decrement MEL days remaining
    /\ melItems' = [ac \in Aircraft |->
                    {[item EXCEPT !.daysRemaining = @ - 1]
                     : item \in melItems[ac]}]
    /\ UNCHANGED <<aircraftHours, aircraftCycles, hoursSinceACheck,
                   hoursSinceCCheck, hoursSinceDCheck, dispatchStatus,
                   openADs, groundingADs, currentHour>>

(* -------------------------------------------------------------------------
 * NEXT STATE RELATION
 * ------------------------------------------------------------------------- *)

Next ==
    \/ \E ac \in Aircraft, hours \in 1..12: LogFlight(ac, hours)
    \/ \E ac \in Aircraft: CompleteACheck(ac)
    \/ \E ac \in Aircraft: CompleteCCheck(ac)
    \/ \E ac \in Aircraft: CompleteDCheck(ac)
    \/ \E ac \in Aircraft: SendToMaintenance(ac)
    \/ \E ac \in Aircraft: GroundAircraft(ac)
    \/ \E ac \in Aircraft, itemId \in 1..100, cat \in MELCategories:
           DeferMELItem(ac, itemId, cat)
    \/ \E ac \in Aircraft, itemId \in 1..100: ClearMELItem(ac, itemId)
    \/ AdvanceDay

(* -------------------------------------------------------------------------
 * SPECIFICATION
 * ------------------------------------------------------------------------- *)

Spec == Init /\ [][Next]_vars

(* -------------------------------------------------------------------------
 * LIVENESS PROPERTIES
 * ------------------------------------------------------------------------- *)

(*
 * LIVENESS-1: Aircraft eventually returns to service
 *
 * An aircraft in maintenance will eventually be released.
 *)
EventuallyReturnsToService ==
    \A ac \in Aircraft:
        dispatchStatus[ac] = "IN_MAINTENANCE" ~>
            dispatchStatus[ac] = "AVAILABLE"

(*
 * LIVENESS-2: MEL items eventually cleared
 *
 * All MEL items will eventually be rectified before expiration.
 *)
MELItemsEventuallyCleared ==
    \A ac \in Aircraft:
        melItems[ac] /= {} ~> melItems[ac] = {}

(*
 * LIVENESS-3: ADs eventually complied
 *
 * All open ADs will eventually be complied with.
 *)
ADsEventuallyComplied ==
    \A ac \in Aircraft:
        openADs[ac] /= {} ~> openADs[ac] = {}

(* -------------------------------------------------------------------------
 * FAIRNESS CONDITIONS
 *
 * Fairness assumptions ensure that enabled actions eventually occur,
 * which is necessary for liveness properties to hold. Without fairness,
 * the system could stutter indefinitely without making progress.
 * ------------------------------------------------------------------------- *)

(*
 * Weak fairness (WF) on the Next action ensures the system makes progress.
 * WF_vars(A) means: if action A is continuously enabled, it must eventually occur.
 *)

(*
 * Fairness on maintenance scheduling and completion actions.
 * These ensure aircraft in maintenance eventually get serviced and returned.
 *)
Fairness ==
    \* Basic progress: if any action is continuously enabled, it will occur
    /\ WF_vars(Next)
    \* Maintenance scheduling: aircraft needing maintenance eventually enter maintenance
    /\ \A ac \in Aircraft:
        WF_vars(SendToMaintenance(ac))
    \* Maintenance completion: aircraft in maintenance eventually complete checks
    /\ \A ac \in Aircraft:
        WF_vars(CompleteACheck(ac))
    /\ \A ac \in Aircraft:
        WF_vars(CompleteCCheck(ac))
    /\ \A ac \in Aircraft:
        WF_vars(CompleteDCheck(ac))
    \* MEL item clearing: deferred items are eventually rectified
    /\ \A ac \in Aircraft, itemId \in 1..100:
        WF_vars(ClearMELItem(ac, itemId))
    \* Grounding enforcement: aircraft with violations are grounded
    /\ \A ac \in Aircraft:
        WF_vars(GroundAircraft(ac))

(*
 * LiveSpec: Specification with fairness for liveness verification
 *
 * Use LiveSpec instead of Spec when model checking liveness properties
 * such as EventuallyReturnsToService, MELItemsEventuallyCleared, and
 * ADsEventuallyComplied.
 *)
LiveSpec == Spec /\ Fairness

(* -------------------------------------------------------------------------
 * MODEL CHECKING CONFIGURATION
 *
 * For safety checking (invariants):
 *   SPECIFICATION Spec
 *   INVARIANTS TypeOK SafetyInvariant CheckIntervalCompliance
 *              NoFlightWithOverdueCheck MELExpirationEnforced ADComplianceRequired
 *
 * For liveness checking (temporal properties):
 *   SPECIFICATION LiveSpec
 *   PROPERTIES EventuallyReturnsToService MELItemsEventuallyCleared ADsEventuallyComplied
 *
 * Suggested constant values for tractable model checking:
 *   Aircraft = {ac1, ac2}
 *   CheckTypes = {"A_CHECK", "C_CHECK", "D_CHECK"}
 *   MELCategories = {"A", "B", "C", "D"}
 *   MaxFlightHours = 100
 *   MaxCycles = 50
 *   MaxCalendarDays = 30
 *   A_CHECK_HOURS = 20
 *   C_CHECK_HOURS = 50
 *   D_CHECK_HOURS = 80
 *   A_CHECK_DAYS = 10
 *   C_CHECK_DAYS = 20
 *   D_CHECK_DAYS = 25
 *   MEL_A_DAYS = 3
 *   MEL_B_DAYS = 3
 *   MEL_C_DAYS = 5
 *   MEL_D_DAYS = 10
 *
 * Note: Liveness checking requires LiveSpec to ensure fairness conditions
 * are applied. Without fairness, liveness properties may fail due to
 * infinite stuttering or unfair scheduling.
 * ------------------------------------------------------------------------- *)

=============================================================================

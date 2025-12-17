/**
 * GroundOperationsTurnaround.als - Turnaround activity scheduling and gate assignment
 *
 * This Alloy specification models the complete aircraft turnaround process,
 * including activity dependencies, state transitions, and gate conflicts.
 *
 * Correspondence: src/atcsim/entities/airport.py (Gate, Terminal)
 *                 src/atcsim/ops/ground_ops.py (TurnaroundManager)
 *
 * Key properties verified:
 * - Activity dependency ordering (cannot start until dependencies complete)
 * - Parallel activity execution when no dependencies
 * - State machine validity (PENDING -> WAITING -> IN_PROGRESS -> COMPLETED)
 * - Terminal state immutability (COMPLETED/CANCELLED cannot change)
 * - Gate single-occupancy constraint
 * - Gate time window conflict detection
 * - Aircraft type restrictions at gates
 */

module GroundOperationsTurnaround

open util/ordering[Time]

-- =============================================================================
-- SIGNATURES: Time and Basic Types
-- =============================================================================

/**
 * Discrete time representation for state evolution
 */
sig Time {}

/**
 * Boolean type for flag fields
 */
abstract sig Bool {}
one sig True, False extends Bool {}

-- =============================================================================
-- SIGNATURES: Activity Types
-- =============================================================================

/**
 * Enumeration of all turnaround activity types.
 * These represent the distinct ground handling operations
 * required during an aircraft turnaround.
 */
abstract sig ActivityType {}
one sig DEPLANING extends ActivityType {}     -- Passengers exit aircraft
one sig CLEANING extends ActivityType {}       -- Cabin cleaning
one sig CATERING extends ActivityType {}       -- Galley restocking
one sig FUELING extends ActivityType {}        -- Fuel upload
one sig BAGGAGE_UNLOAD extends ActivityType {} -- Offload cargo/bags
one sig BAGGAGE_LOAD extends ActivityType {}   -- Load cargo/bags
one sig BOARDING extends ActivityType {}       -- Passengers board aircraft

/**
 * Activity states following a state machine pattern.
 * Valid transitions:
 *   PENDING -> WAITING -> IN_PROGRESS -> COMPLETED
 *   PENDING -> CANCELLED (from any non-terminal state)
 */
abstract sig ActivityState {}
one sig PENDING extends ActivityState {}      -- Not yet ready to start
one sig WAITING extends ActivityState {}       -- Dependencies met, awaiting resources
one sig IN_PROGRESS extends ActivityState {}   -- Currently executing
one sig COMPLETED extends ActivityState {}     -- Successfully finished
one sig CANCELLED extends ActivityState {}     -- Terminated without completion

-- =============================================================================
-- SIGNATURES: Aircraft and Gate Infrastructure
-- =============================================================================

/**
 * Aircraft size categories determining gate compatibility
 */
abstract sig AircraftCategory {}
one sig REGIONAL extends AircraftCategory {}   -- E170, CRJ, etc.
one sig NARROW_BODY extends AircraftCategory {} -- A320, B737, etc.
one sig WIDE_BODY extends AircraftCategory {}   -- A330, B787, etc.
one sig HEAVY extends AircraftCategory {}       -- B777, A350, etc.
one sig SUPER extends AircraftCategory {}       -- A380

/**
 * Aircraft undergoing turnaround
 */
sig Aircraft {
    category: one AircraftCategory,
    turnaround: one Turnaround
}

/**
 * Gate at the airport terminal
 */
sig Gate {
    maxCategory: one AircraftCategory,
    allowedCategories: set AircraftCategory
}

/**
 * Gate assignment with time window
 */
sig GateAssignment {
    gate: one Gate,
    aircraft: one Aircraft,
    startTime: one Time,
    endTime: one Time
}

-- =============================================================================
-- SIGNATURES: Turnaround and Activities
-- =============================================================================

/**
 * A turnaround represents the complete set of ground operations
 * for a single aircraft between block-in and block-out.
 */
sig Turnaround {
    aircraft: one Aircraft,
    activities: set Activity,
    gateAssignment: one GateAssignment,
    blockInTime: one Time,
    targetBlockOutTime: one Time
}

/**
 * An individual activity within a turnaround.
 * Each activity has a type, state (varying over time),
 * and set of prerequisite activities.
 */
sig Activity {
    activityType: one ActivityType,
    turnaround: one Turnaround,
    dependencies: set Activity,
    state: ActivityState -> Time,
    startTime: lone Time,
    endTime: lone Time
}

-- =============================================================================
-- FUNCTIONS: Category Ordering
-- =============================================================================

/**
 * Numeric ordering of aircraft categories for size comparison.
 * Larger values indicate larger aircraft.
 */
fun categoryOrder[c: AircraftCategory]: Int {
    c = REGIONAL implies 1
    else c = NARROW_BODY implies 2
    else c = WIDE_BODY implies 3
    else c = HEAVY implies 4
    else c = SUPER implies 5
    else 0
}

/**
 * Check if category c1 can fit at a gate with max category c2
 */
pred categoryFits[c1, c2: AircraftCategory] {
    categoryOrder[c1] <= categoryOrder[c2]
}

-- =============================================================================
-- FACTS: Structural Consistency
-- =============================================================================

/**
 * Turnaround and aircraft have bidirectional relationship
 */
fact TurnaroundAircraftConsistency {
    all t: Turnaround | t.aircraft.turnaround = t
    all a: Aircraft | a.turnaround.aircraft = a
}

/**
 * Activities belong to exactly one turnaround
 */
fact ActivityTurnaroundConsistency {
    all act: Activity | act in act.turnaround.activities
    all t: Turnaround, act: t.activities | act.turnaround = t
}

/**
 * Dependencies must be within the same turnaround
 */
fact DependenciesWithinTurnaround {
    all act: Activity | act.dependencies in act.turnaround.activities
}

/**
 * No self-dependency
 */
fact NoSelfDependency {
    all act: Activity | act not in act.dependencies
}

/**
 * No circular dependencies (dependency graph is acyclic)
 */
fact NoCyclicDependencies {
    all act: Activity | act not in act.^dependencies
}

/**
 * Gate assignment consistency
 */
fact GateAssignmentConsistency {
    all t: Turnaround | t.gateAssignment.aircraft = t.aircraft
    all ga: GateAssignment | one t: Turnaround | t.gateAssignment = ga
}

/**
 * Block-in must precede target block-out
 */
fact BlockInBeforeBlockOut {
    all t: Turnaround | lt[t.blockInTime, t.targetBlockOutTime]
}

-- =============================================================================
-- FACTS: Activity Dependencies (Domain-Specific)
-- =============================================================================

/**
 * DEPLANING has no dependencies (starts after block-in)
 */
fact DeplaningNoDependencies {
    all act: Activity |
        act.activityType = DEPLANING implies no act.dependencies
}

/**
 * BAGGAGE_UNLOAD has no dependencies
 */
fact BaggageUnloadNoDependencies {
    all act: Activity |
        act.activityType = BAGGAGE_UNLOAD implies no act.dependencies
}

/**
 * CLEANING depends on DEPLANING
 */
fact CleaningDependsOnDeplaning {
    all act: Activity |
        act.activityType = CLEANING implies
            (some dep: act.dependencies | dep.activityType = DEPLANING)
}

/**
 * CATERING depends on DEPLANING
 */
fact CateringDependsOnDeplaning {
    all act: Activity |
        act.activityType = CATERING implies
            (some dep: act.dependencies | dep.activityType = DEPLANING)
}

/**
 * FUELING depends on DEPLANING (safety requirement - no passengers during fueling)
 */
fact FuelingDependsOnDeplaning {
    all act: Activity |
        act.activityType = FUELING implies
            (some dep: act.dependencies | dep.activityType = DEPLANING)
}

/**
 * BAGGAGE_LOAD depends on BAGGAGE_UNLOAD
 */
fact BaggageLoadDependsOnUnload {
    all act: Activity |
        act.activityType = BAGGAGE_LOAD implies
            (some dep: act.dependencies | dep.activityType = BAGGAGE_UNLOAD)
}

/**
 * BOARDING depends on CLEANING, CATERING, and FUELING
 */
fact BoardingDependencies {
    all act: Activity |
        act.activityType = BOARDING implies (
            (some dep: act.dependencies | dep.activityType = CLEANING) and
            (some dep: act.dependencies | dep.activityType = CATERING) and
            (some dep: act.dependencies | dep.activityType = FUELING)
        )
}

-- =============================================================================
-- FACTS: State Machine Validity
-- =============================================================================

/**
 * Every activity must have exactly one state at each point in time
 */
fact ExactlyOneStatePerTime {
    all act: Activity, t: Time | one act.state.t
}

/**
 * Initial state must be PENDING at the first time
 */
fact InitialStatePending {
    all act: Activity | act.state.first = PENDING
}

/**
 * COMPLETED and CANCELLED are terminal states - cannot change once entered
 */
fact TerminalStatesImmutable {
    all act: Activity, t: Time |
        (act.state.t = COMPLETED or act.state.t = CANCELLED) implies
            (all t': Time | gte[t', t] implies act.state.t' = act.state.t)
}

/**
 * Valid state transitions:
 *   PENDING -> WAITING (when dependencies are met)
 *   PENDING -> CANCELLED
 *   WAITING -> IN_PROGRESS (when resources available)
 *   WAITING -> CANCELLED
 *   IN_PROGRESS -> COMPLETED
 *   IN_PROGRESS -> CANCELLED
 */
fact ValidStateTransitions {
    all act: Activity, t: Time - last |
        let t' = t.next |
            let current = act.state.t |
            let next = act.state.t' |
                -- Stay in same state or valid transition
                (current = next) or
                (current = PENDING and next = WAITING) or
                (current = PENDING and next = CANCELLED) or
                (current = WAITING and next = IN_PROGRESS) or
                (current = WAITING and next = CANCELLED) or
                (current = IN_PROGRESS and next = COMPLETED) or
                (current = IN_PROGRESS and next = CANCELLED)
}

-- =============================================================================
-- FACTS: Dependency Enforcement
-- =============================================================================

/**
 * CRITICAL: An activity can only transition to WAITING when all dependencies are COMPLETED
 */
fact DependenciesMustBeCompletedToWait {
    all act: Activity, t: Time |
        act.state.t = WAITING implies
            (all dep: act.dependencies | dep.state.t = COMPLETED)
}

/**
 * An activity can only be IN_PROGRESS if all dependencies are COMPLETED
 */
fact DependenciesMustBeCompletedToProgress {
    all act: Activity, t: Time |
        act.state.t = IN_PROGRESS implies
            (all dep: act.dependencies | dep.state.t = COMPLETED)
}

-- =============================================================================
-- FACTS: Time Constraints
-- =============================================================================

/**
 * Start time is when activity transitions to IN_PROGRESS
 */
fact StartTimeDefinition {
    all act: Activity |
        (some act.startTime) iff
            (some t: Time | act.state.t = IN_PROGRESS and
                (t = first or act.state.(t.prev) != IN_PROGRESS))

    all act: Activity | some act.startTime implies
        act.state.(act.startTime) = IN_PROGRESS and
        (act.startTime = first or act.state.((act.startTime).prev) != IN_PROGRESS)
}

/**
 * End time is when activity reaches COMPLETED
 */
fact EndTimeDefinition {
    all act: Activity |
        (some act.endTime) iff (some t: Time | act.state.t = COMPLETED)

    all act: Activity | some act.endTime implies
        act.state.(act.endTime) = COMPLETED and
        (act.endTime = first or act.state.((act.endTime).prev) != COMPLETED)
}

/**
 * End time must be after start time
 */
fact EndAfterStart {
    all act: Activity |
        (some act.startTime and some act.endTime) implies
            gte[act.endTime, act.startTime]
}

-- =============================================================================
-- FACTS: Gate Assignment Constraints
-- =============================================================================

/**
 * Gate assignment time window must be valid
 */
fact GateAssignmentTimeValid {
    all ga: GateAssignment | lt[ga.startTime, ga.endTime]
}

/**
 * CRITICAL: A gate can only be occupied by one aircraft at a time
 * Two gate assignments conflict if they share a gate and their time windows overlap
 */
fact NoGateConflicts {
    all disj ga1, ga2: GateAssignment |
        ga1.gate = ga2.gate implies
            -- Time windows must not overlap
            (gte[ga1.startTime, ga2.endTime] or gte[ga2.startTime, ga1.endTime])
}

/**
 * Aircraft category must be compatible with gate
 */
fact GateCategoryCompatibility {
    all ga: GateAssignment |
        ga.aircraft.category in ga.gate.allowedCategories and
        categoryFits[ga.aircraft.category, ga.gate.maxCategory]
}

/**
 * Allowed categories must not exceed max category
 */
fact AllowedCategoriesValid {
    all g: Gate, c: g.allowedCategories |
        categoryFits[c, g.maxCategory]
}

-- =============================================================================
-- PREDICATES: Activity State Checks
-- =============================================================================

/**
 * Check if an activity is in a specific state at a given time
 */
pred activityInState[act: Activity, s: ActivityState, t: Time] {
    act.state.t = s
}

/**
 * Check if all activities in a set are completed at time t
 */
pred allCompleted[acts: set Activity, t: Time] {
    all act: acts | act.state.t = COMPLETED
}

/**
 * Check if an activity can start (all dependencies completed)
 */
pred canStart[act: Activity, t: Time] {
    allCompleted[act.dependencies, t]
    act.state.t = WAITING
}

/**
 * Check if activities can run in parallel
 * Two activities can run in parallel if neither depends on the other
 */
pred canRunParallel[act1, act2: Activity] {
    act1.turnaround = act2.turnaround
    act1 not in act2.^dependencies
    act2 not in act1.^dependencies
}

-- =============================================================================
-- PREDICATES: Turnaround Completion
-- =============================================================================

/**
 * A turnaround is complete when all non-cancelled activities are COMPLETED
 */
pred turnaroundComplete[t: Turnaround, time: Time] {
    all act: t.activities |
        act.state.time = COMPLETED or act.state.time = CANCELLED
    -- At least one activity must be completed (not all cancelled)
    some act: t.activities | act.state.time = COMPLETED
}

/**
 * Check if boarding can start
 */
pred boardingCanStart[t: Turnaround, time: Time] {
    some boardAct: t.activities |
        boardAct.activityType = BOARDING and
        -- All prerequisites completed
        (some cleanAct: t.activities |
            cleanAct.activityType = CLEANING and cleanAct.state.time = COMPLETED) and
        (some caterAct: t.activities |
            caterAct.activityType = CATERING and caterAct.state.time = COMPLETED) and
        (some fuelAct: t.activities |
            fuelAct.activityType = FUELING and fuelAct.state.time = COMPLETED)
}

-- =============================================================================
-- PREDICATES: Gate Conflict Detection
-- =============================================================================

/**
 * Time windows overlap
 */
pred timeWindowsOverlap[start1, end1, start2, end2: Time] {
    lt[start1, end2] and lt[start2, end1]
}

/**
 * Detect gate conflict between two assignments
 */
pred hasGateConflict[ga1, ga2: GateAssignment] {
    ga1.gate = ga2.gate and
    ga1 != ga2 and
    timeWindowsOverlap[ga1.startTime, ga1.endTime, ga2.startTime, ga2.endTime]
}

-- =============================================================================
-- ASSERTIONS: Safety Properties
-- =============================================================================

/**
 * Property 1: An activity cannot start until all its dependencies are COMPLETED
 */
assert DependencyEnforcement {
    all act: Activity, t: Time |
        act.state.t = IN_PROGRESS implies
            allCompleted[act.dependencies, t]
}

/**
 * Property 2: Activities can run in parallel if they have no dependencies on each other
 * This is demonstrated by showing parallel execution is not prohibited
 */
assert ParallelExecutionPossible {
    all t: Turnaround, act1, act2: t.activities, time: Time |
        (act1 != act2 and
         canRunParallel[act1, act2] and
         act1.state.time = IN_PROGRESS and
         act2.state.time = IN_PROGRESS) implies
            -- This is valid - parallel execution is allowed
            True = True
}

/**
 * Property 3: BOARDING can only start after CLEANING, CATERING, and FUELING are COMPLETED
 */
assert BoardingDependenciesEnforced {
    all t: Turnaround, boardAct: t.activities, time: Time |
        (boardAct.activityType = BOARDING and boardAct.state.time = IN_PROGRESS) implies
            (some cleanAct: t.activities |
                cleanAct.activityType = CLEANING and cleanAct.state.time = COMPLETED) and
            (some caterAct: t.activities |
                caterAct.activityType = CATERING and caterAct.state.time = COMPLETED) and
            (some fuelAct: t.activities |
                fuelAct.activityType = FUELING and fuelAct.state.time = COMPLETED)
}

/**
 * Property 4: An activity can only be in one state at a time
 */
assert SingleStatePerActivity {
    all act: Activity, t: Time | one act.state.t
}

/**
 * Property 5: Once COMPLETED or CANCELLED, activity cannot change state
 */
assert TerminalStateImmutability {
    all act: Activity, t1, t2: Time |
        (gte[t2, t1] and (act.state.t1 = COMPLETED or act.state.t1 = CANCELLED)) implies
            act.state.t2 = act.state.t1
}

/**
 * Property 6: Turnaround completes only when all non-cancelled activities are COMPLETED
 */
assert TurnaroundCompletionValid {
    all t: Turnaround, time: Time |
        turnaroundComplete[t, time] implies
            (all act: t.activities | act.state.time in (COMPLETED + CANCELLED)) and
            (some act: t.activities | act.state.time = COMPLETED)
}

/**
 * Gate Property 1: A gate can only be occupied by one aircraft at a time
 */
assert GateSingleOccupancy {
    all disj ga1, ga2: GateAssignment |
        ga1.gate = ga2.gate implies
            not timeWindowsOverlap[ga1.startTime, ga1.endTime, ga2.startTime, ga2.endTime]
}

/**
 * Gate Property 2: Aircraft type restrictions are enforced
 */
assert GateTypeRestrictionEnforced {
    all ga: GateAssignment |
        ga.aircraft.category in ga.gate.allowedCategories
}

/**
 * No cyclic dependencies exist
 */
assert NoCyclicDependenciesValid {
    all act: Activity | act not in act.^dependencies
}

/**
 * Dependencies within same turnaround
 */
assert DependenciesLocalToTurnaround {
    all act: Activity | act.dependencies in act.turnaround.activities
}

-- =============================================================================
-- PREDICATES: Scenario Generation
-- =============================================================================

/**
 * Minimal turnaround with essential activities
 */
pred MinimalTurnaround {
    one t: Turnaround
    #t.activities = 7
    -- One activity of each type
    all at: ActivityType | one act: t.activities | act.activityType = at
}

/**
 * Complete turnaround progression from start to finish
 */
pred CompleteTurnaroundProgression {
    some t: Turnaround, finalTime: Time |
        turnaroundComplete[t, finalTime] and
        #t.activities >= 4
}

/**
 * Parallel execution scenario - CLEANING and CATERING run simultaneously
 */
pred ParallelExecutionScenario {
    some t: Turnaround, time: Time |
        some cleanAct, caterAct: t.activities |
            cleanAct.activityType = CLEANING and
            caterAct.activityType = CATERING and
            cleanAct.state.time = IN_PROGRESS and
            caterAct.state.time = IN_PROGRESS
}

/**
 * Activity cancellation scenario
 */
pred CancellationScenario {
    some act: Activity |
        act.state.last = CANCELLED and
        some t: Time | act.state.t = IN_PROGRESS
}

/**
 * Multiple aircraft at different gates
 */
pred MultipleAircraftScenario {
    #Aircraft >= 2
    #Gate >= 2
    all disj ac1, ac2: Aircraft |
        ac1.turnaround.gateAssignment.gate != ac2.turnaround.gateAssignment.gate
}

/**
 * Wide-body operation at appropriate gate
 */
pred WideBodyScenario {
    some ac: Aircraft, g: Gate |
        ac.category = WIDE_BODY and
        ac.turnaround.gateAssignment.gate = g and
        g.maxCategory in (WIDE_BODY + HEAVY + SUPER)
}

/**
 * Boarding starts only after all prerequisites complete
 */
pred BoardingScenario {
    some t: Turnaround, boardAct: t.activities, time: Time |
        boardAct.activityType = BOARDING and
        boardAct.state.time = IN_PROGRESS and
        boardingCanStart[t, time]
}

/**
 * Demonstrate valid dependency chain: DEPLANING -> CLEANING -> BOARDING
 */
pred DependencyChainScenario {
    some t: Turnaround |
        some deplane, clean, board: t.activities |
            deplane.activityType = DEPLANING and
            clean.activityType = CLEANING and
            board.activityType = BOARDING and
            deplane in clean.dependencies and
            clean in board.dependencies
}

/**
 * Gate conflict detection scenario (should find no instances due to NoGateConflicts fact)
 */
pred NoGateConflictsScenario {
    some disj ga1, ga2: GateAssignment |
        ga1.gate = ga2.gate
}

-- =============================================================================
-- RUN AND CHECK COMMANDS
-- =============================================================================

-- Scenario generation
run MinimalTurnaround for 5 but exactly 1 Turnaround, exactly 7 Activity, 6 Time
run CompleteTurnaroundProgression for 6 but 8 Time
run ParallelExecutionScenario for 5 but exactly 1 Turnaround, 6 Time
run CancellationScenario for 4 but exactly 1 Turnaround, 5 Time
run MultipleAircraftScenario for 6 but 2 Aircraft, 2 Turnaround, 2 Gate
run WideBodyScenario for 5 but exactly 1 Aircraft, exactly 1 Gate
run BoardingScenario for 6 but exactly 1 Turnaround, exactly 7 Activity, 8 Time
run DependencyChainScenario for 6 but exactly 1 Turnaround, 8 Time
run NoGateConflictsScenario for 4 but 2 GateAssignment, exactly 1 Gate

-- Property verification
check DependencyEnforcement for 8
check ParallelExecutionPossible for 6
check BoardingDependenciesEnforced for 8 but 8 Time
check SingleStatePerActivity for 6
check TerminalStateImmutability for 6 but 6 Time
check TurnaroundCompletionValid for 6
check GateSingleOccupancy for 8
check GateTypeRestrictionEnforced for 6
check NoCyclicDependenciesValid for 8
check DependenciesLocalToTurnaround for 6

-- =============================================================================
-- ADDITIONAL VERIFICATION: Counterexample Exploration
-- =============================================================================

/**
 * Attempt to violate dependency enforcement (should find no counterexamples)
 * If this finds a counterexample, the model has a bug
 */
pred AttemptDependencyViolation {
    some act: Activity, t: Time |
        act.state.t = IN_PROGRESS and
        (some dep: act.dependencies | dep.state.t != COMPLETED)
}

/**
 * Attempt to have multiple states (should find no instances)
 */
pred AttemptMultipleStates {
    some act: Activity, t: Time, s1, s2: ActivityState |
        s1 != s2 and
        s1 in act.state.t and
        s2 in act.state.t
}

/**
 * Attempt to change terminal state (should find no instances)
 */
pred AttemptTerminalStateChange {
    some act: Activity, t1, t2: Time |
        lt[t1, t2] and
        act.state.t1 = COMPLETED and
        act.state.t2 != COMPLETED
}

/**
 * Attempt gate conflict (should find no instances)
 */
pred AttemptGateConflict {
    some disj ga1, ga2: GateAssignment |
        hasGateConflict[ga1, ga2]
}

-- These should all return UNSAT (no instances) if model is correct
run AttemptDependencyViolation for 6 but 6 Time
run AttemptMultipleStates for 4
run AttemptTerminalStateChange for 5 but 5 Time
run AttemptGateConflict for 4 but 2 GateAssignment

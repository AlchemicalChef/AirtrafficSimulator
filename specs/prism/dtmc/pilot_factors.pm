// =============================================================================
// Pilot Human Factors Model
// Type: DTMC (Discrete-Time Markov Chain)
// Purpose: Model pilot decision-making under various human factors conditions
//
// Correspondence:
//   TLA+: specs/tla/StabilizedApproach.tla, specs/tla/FuelAndAlternates.tla
//   Python: src/atcsim/agents/human_factors.py, src/atcsim/agents/pilot.py
//
// Data Sources:
//   - FAA Human Factors Guidelines (AC 120-51E)
//   - NASA Aviation Safety Reporting System (ASRS)
//   - FAR Part 117 Fatigue Risk Management
//   - Eurocontrol Human Performance Studies
//
// Key Properties:
//   P_ERROR: P=? [ F "error" ] - Error probability under current conditions
//   P_CORRECT: P=? [ F "correct_response" ] - Correct response probability
//   R_RESPONSE: R{"response_time"}=? [ F "action_taken" ] - Expected response time
//
// Assumptions:
//   1. ATP-certified professional pilots
//   2. Two-crew cockpit with CRM
//   3. Normal aircraft systems (no failures)
//
// =============================================================================

dtmc

// -----------------------------------------------------------------------------
// Constants - Human factors probabilities from FAA/NASA data
// -----------------------------------------------------------------------------

// Base error rates (well-rested, low workload)
const double BASE_ERROR_RATE = 0.001;          // Baseline human error rate
const double BASE_RESPONSE_CORRECT = 0.995;    // Baseline correct response

// Fatigue modifiers (from FAR Part 117 and NASA fatigue studies)
const double FATIGUE_LOW_MULTIPLIER = 1.0;     // < 10 hours awake
const double FATIGUE_MODERATE_MULTIPLIER = 1.5; // 10-14 hours awake
const double FATIGUE_HIGH_MULTIPLIER = 3.0;    // > 14 hours awake
const double FATIGUE_SEVERE_MULTIPLIER = 6.0;  // > 18 hours or < 4 hrs sleep

// Workload modifiers
const double WORKLOAD_LOW_MULTIPLIER = 0.8;    // Below normal workload
const double WORKLOAD_NORMAL_MULTIPLIER = 1.0; // Normal workload
const double WORKLOAD_HIGH_MULTIPLIER = 1.8;   // High workload (multiple tasks)
const double WORKLOAD_OVERLOAD_MULTIPLIER = 3.5; // Task saturation

// Experience modifiers
const double EXPERIENCE_EXPERT_MULTIPLIER = 0.5;  // > 10,000 hours
const double EXPERIENCE_SENIOR_MULTIPLIER = 0.7;  // 5,000-10,000 hours
const double EXPERIENCE_JOURNEYMAN_MULTIPLIER = 1.0; // 1,500-5,000 hours
const double EXPERIENCE_NOVICE_MULTIPLIER = 2.0;  // < 1,500 hours

// Stress modifiers
const double STRESS_NORMAL_MULTIPLIER = 1.0;
const double STRESS_ELEVATED_MULTIPLIER = 1.5;
const double STRESS_HIGH_MULTIPLIER = 2.5;     // Emergency situation
const double STRESS_PANIC_MULTIPLIER = 5.0;    // Startle/panic response

// Communication factors
const double COMM_CLEAR_MULTIPLIER = 1.0;      // Clear communication
const double COMM_CONGESTED_MULTIPLIER = 1.3;  // Busy frequency
const double COMM_BLOCKED_MULTIPLIER = 2.0;    // Stepped-on transmission
const double COMM_LANGUAGE_MULTIPLIER = 1.5;   // Non-native English

// Readback error rates (from FAA/Eurocontrol studies)
const double P_READBACK_CORRECT = 0.95;        // Correct readback probability
const double P_READBACK_PARTIAL_ERROR = 0.03;  // Minor error (caught by controller)
const double P_READBACK_WRONG = 0.015;         // Significant error (not caught)
const double P_READBACK_MISS = 0.005;          // Complete miss (no readback)

// TCAS compliance rates (from FAA/Eurocontrol ACAS studies)
const double P_TCAS_COMPLY = 0.95;             // Follow TCAS RA
const double P_TCAS_DELAY = 0.03;              // Delayed response
const double P_TCAS_OPPOSITE = 0.015;          // Maneuver opposite
const double P_TCAS_IGNORE = 0.005;            // No response

// Go-around decision rates
const double P_GOAROUND_WHEN_REQUIRED = 0.92;  // Go-around when conditions require
const double P_CONTINUE_WHEN_STABLE = 0.99;    // Continue when stable
const double P_PREMATURE_GOAROUND = 0.01;      // Unnecessary go-around

// Parameter to select current fatigue level (0=low, 1=moderate, 2=high, 3=severe)
const int FATIGUE_LEVEL = 1;

// Parameter to select current workload (0=low, 1=normal, 2=high, 3=overload)
const int WORKLOAD_LEVEL = 1;

// Parameter to select experience level (0=expert, 1=senior, 2=journeyman, 3=novice)
const int EXPERIENCE_LEVEL = 2;

// Parameter to select stress level (0=normal, 1=elevated, 2=high, 3=panic)
const int STRESS_LEVEL = 0;

// -----------------------------------------------------------------------------
// Calculated effective probabilities
// -----------------------------------------------------------------------------

// Effective error multiplier combining all factors
formula fatigue_mult =
    FATIGUE_LEVEL = 0 ? FATIGUE_LOW_MULTIPLIER :
    FATIGUE_LEVEL = 1 ? FATIGUE_MODERATE_MULTIPLIER :
    FATIGUE_LEVEL = 2 ? FATIGUE_HIGH_MULTIPLIER :
    FATIGUE_SEVERE_MULTIPLIER;

formula workload_mult =
    WORKLOAD_LEVEL = 0 ? WORKLOAD_LOW_MULTIPLIER :
    WORKLOAD_LEVEL = 1 ? WORKLOAD_NORMAL_MULTIPLIER :
    WORKLOAD_LEVEL = 2 ? WORKLOAD_HIGH_MULTIPLIER :
    WORKLOAD_OVERLOAD_MULTIPLIER;

formula experience_mult =
    EXPERIENCE_LEVEL = 0 ? EXPERIENCE_EXPERT_MULTIPLIER :
    EXPERIENCE_LEVEL = 1 ? EXPERIENCE_SENIOR_MULTIPLIER :
    EXPERIENCE_LEVEL = 2 ? EXPERIENCE_JOURNEYMAN_MULTIPLIER :
    EXPERIENCE_NOVICE_MULTIPLIER;

formula stress_mult =
    STRESS_LEVEL = 0 ? STRESS_NORMAL_MULTIPLIER :
    STRESS_LEVEL = 1 ? STRESS_ELEVATED_MULTIPLIER :
    STRESS_LEVEL = 2 ? STRESS_HIGH_MULTIPLIER :
    STRESS_PANIC_MULTIPLIER;

// Combined error probability (capped at 0.5 for realism)
formula effective_error_rate = min(0.5,
    BASE_ERROR_RATE * fatigue_mult * workload_mult * experience_mult * stress_mult);

// Combined correct response probability
formula effective_correct_rate = max(0.5, 1.0 - effective_error_rate);

// -----------------------------------------------------------------------------
// State variables
// -----------------------------------------------------------------------------

module pilot_decision

    // Decision scenario state machine
    // 0 = idle, 1 = clearance_received, 2 = readback_required
    // 3 = tcas_alert, 4 = approach_decision
    // 5 = action_correct, 6 = action_error
    // 7 = error_caught, 8 = error_propagated
    state : [0..8] init 0;

    // Specific error type tracking
    // 0 = none, 1 = readback_error, 2 = tcas_noncompliance
    // 3 = unstabilized_continue, 4 = wrong_altitude, 5 = wrong_heading
    error_type : [0..5] init 0;

    // Response time tracking (simulation steps, ~1 second each)
    response_time : [0..30] init 0;

    // ---------------------------------------------------------------------
    // Transitions - Clearance/Readback Scenario
    // ---------------------------------------------------------------------

    // Receive ATC clearance - always progresses to readback
    [receive_clearance] state=0 ->
        1.0 : (state'=1) & (response_time'=0);

    // Prepare readback
    [prepare_readback] state=1 ->
        1.0 : (state'=2) & (response_time'=response_time+1);

    // Execute readback with human factors applied
    [readback] state=2 ->
        P_READBACK_CORRECT * effective_correct_rate :
            (state'=5) & (response_time'=response_time+2) +
        P_READBACK_PARTIAL_ERROR * (1 + effective_error_rate) :
            (state'=7) & (error_type'=1) & (response_time'=response_time+2) +
        P_READBACK_WRONG * (1 + effective_error_rate) :
            (state'=8) & (error_type'=1) & (response_time'=response_time+2) +
        P_READBACK_MISS * (1 + effective_error_rate) :
            (state'=8) & (error_type'=1) & (response_time'=response_time+5);

    // ---------------------------------------------------------------------
    // Transitions - TCAS Alert Scenario
    // ---------------------------------------------------------------------

    // Receive TCAS RA
    [tcas_ra] state=0 ->
        1.0 : (state'=3) & (response_time'=0);

    // Respond to TCAS RA with human factors
    [tcas_respond] state=3 ->
        P_TCAS_COMPLY * effective_correct_rate :
            (state'=5) & (response_time'=response_time+3) +
        P_TCAS_DELAY * (1 + effective_error_rate) :
            (state'=5) & (response_time'=response_time+8) +
        P_TCAS_OPPOSITE * (1 + effective_error_rate) :
            (state'=8) & (error_type'=2) & (response_time'=response_time+3) +
        P_TCAS_IGNORE * (1 + effective_error_rate) :
            (state'=8) & (error_type'=2) & (response_time'=response_time+15);

    // ---------------------------------------------------------------------
    // Transitions - Approach Decision Scenario
    // ---------------------------------------------------------------------

    // Reach approach decision point
    [approach_gate] state=0 ->
        1.0 : (state'=4) & (response_time'=0);

    // Make approach decision (go-around vs continue)
    // Scenario: approach is NOT stable (should go around)
    [decide_unstable] state=4 ->
        P_GOAROUND_WHEN_REQUIRED * effective_correct_rate :
            (state'=5) & (response_time'=response_time+2) +  // Correct go-around
        (1 - P_GOAROUND_WHEN_REQUIRED) * (1 + effective_error_rate) :
            (state'=8) & (error_type'=3) & (response_time'=response_time+1);  // Dangerous continue

    // Scenario: approach IS stable (should continue)
    [decide_stable] state=4 ->
        P_CONTINUE_WHEN_STABLE :
            (state'=5) & (response_time'=response_time+1) +  // Correct continue
        P_PREMATURE_GOAROUND :
            (state'=7) & (response_time'=response_time+2);   // Unnecessary go-around (inefficient but safe)

    // ---------------------------------------------------------------------
    // Terminal state handling
    // ---------------------------------------------------------------------

    // Absorbing states
    [done] state=5 | state=6 | state=7 | state=8 -> 1.0 : true;

endmodule

// -----------------------------------------------------------------------------
// Reward structures for quantitative analysis
// -----------------------------------------------------------------------------

// Response time reward (accumulates simulation steps)
rewards "response_time"
    state < 5 : 1;  // Count steps until terminal state
endrewards

// Error severity reward
rewards "error_severity"
    state=8 & error_type=1 : 10;   // Readback error
    state=8 & error_type=2 : 100;  // TCAS non-compliance
    state=8 & error_type=3 : 200;  // Unstabilized continue
    state=8 & error_type=4 : 30;   // Wrong altitude
    state=8 & error_type=5 : 20;   // Wrong heading
endrewards

// Workload contribution
rewards "workload"
    [receive_clearance] true : 1;
    [tcas_ra] true : 5;       // TCAS is high workload
    [approach_gate] true : 3;  // Approach is moderate workload
    [readback] true : 2;
endrewards

// Safety margin (positive = safe, negative = unsafe)
rewards "safety_margin"
    state=5 : 100;    // Correct action
    state=7 : 50;     // Error caught
    state=8 : -100;   // Error propagated
endrewards

// -----------------------------------------------------------------------------
// Labels for property specification
// -----------------------------------------------------------------------------

label "idle" = state=0;
label "clearance_received" = state=1;
label "readback_pending" = state=2;
label "tcas_active" = state=3;
label "approach_decision" = state=4;

label "correct_response" = state=5;
label "action_error" = state=6;
label "error_caught" = state=7;
label "error_propagated" = state=8;

label "error" = state=6 | state=8;
label "action_taken" = state>=5;
label "terminal" = state>=5;

label "readback_error" = error_type=1;
label "tcas_noncompliance" = error_type=2;
label "unstabilized_continue" = error_type=3;

label "fatigue_impaired" = FATIGUE_LEVEL >= 2;
label "workload_overload" = WORKLOAD_LEVEL >= 3;
label "high_stress" = STRESS_LEVEL >= 2;

// -----------------------------------------------------------------------------
// Sample properties (for use in .pctl file)
// -----------------------------------------------------------------------------
//
// // Error probability under current conditions
// P=? [ F "error" ]
//
// // Probability of correct TCAS response
// P=? [ F "correct_response" { "tcas_active" } ]
//
// // Expected response time
// R{"response_time"}=? [ F "action_taken" ]
//
// // Error rate at different fatigue levels
// P=? [ F "error" ] {FATIGUE_LEVEL=0}
// P=? [ F "error" ] {FATIGUE_LEVEL=1}
// P=? [ F "error" ] {FATIGUE_LEVEL=2}
// P=? [ F "error" ] {FATIGUE_LEVEL=3}
//
// =============================================================================

// =============================================================================
// TCAS Performance Model
// Type: DTMC (Discrete-Time Markov Chain)
// Purpose: Quantify TCAS detection rates, false alarms, and pilot compliance
//
// Correspondence:
//   TLA+: specs/tla/SafetyAlerts.tla
//   Python: src/atcsim/atc/safety_alerts.py
//
// Data Sources:
//   - FAA Advisory Circular AC 20-131A (TCAS II)
//   - Eurocontrol ACAS Performance Monitoring (2019-2023)
//   - FAA Safety Report on TCAS Events
//
// Key Properties:
//   P_COLLISION: P=? [ F "nmac" ] - Near mid-air collision probability
//   P_RESOLVED: P=? [ F "resolved" ] - Successful resolution probability
//   R_RESPONSE: R{"response_time"}=? [ F "resolved" ] - Expected response time
//
// Assumptions:
//   1. Single encounter scenario (two aircraft)
//   2. TCAS II with 7.0 software standard
//   3. Professional crew (ATP certificate holders)
//   4. Normal operating conditions (no equipment failures)
//
// =============================================================================

dtmc

// -----------------------------------------------------------------------------
// Constants - Industry standard values from FAA/Eurocontrol data
// -----------------------------------------------------------------------------

// Detection probabilities
const double P_DETECT = 0.97;           // Probability of detecting actual conflict
const double P_FALSE_POS = 0.02;        // False positive rate (nuisance alerts)
const double P_TRACK_UPDATE = 0.95;     // Probability of maintaining track

// Alert progression probabilities
const double P_TA_GIVEN_PROXIMITY = 0.85;    // TA issued given proximate traffic
const double P_RA_GIVEN_TA = 0.60;           // RA issued given TA (threat increases)
const double P_PREVENTIVE_RA = 0.30;         // Preventive (level off) vs corrective
const double P_CORRECTIVE_RA = 0.70;         // Corrective (climb/descend) RA

// Pilot response probabilities (from ASRS and FAA studies)
const double P_COMPLY = 0.95;           // Pilot follows RA guidance
const double P_OPPOSITE = 0.02;         // Pilot maneuvers opposite to RA
const double P_IGNORE = 0.03;           // Pilot ignores RA (no maneuver)

// Resolution probabilities
const double P_RESOLVE_COMPLY = 0.999;  // Resolution success given compliance
const double P_RESOLVE_IGNORE = 0.85;   // Resolution success despite ignoring RA
const double P_RESOLVE_OPPOSITE = 0.70; // Resolution success with opposite maneuver

// Coordination probabilities (multi-aircraft TCAS)
const double P_COORD_SUCCESS = 0.98;    // Successful RA coordination between aircraft

// Time constants (steps representing seconds)
const int TA_LEAD_TIME = 35;            // Traffic Advisory lead time (35 sec)
const int RA_LEAD_TIME = 25;            // Resolution Advisory lead time (25 sec)

// -----------------------------------------------------------------------------
// State variables
// -----------------------------------------------------------------------------

module tcas

    // Main state: 0=clear, 1=proximate, 2=ta_active, 3=ra_active,
    //             4=maneuvering, 5=resolved, 6=nmac
    state : [0..6] init 0;

    // Track if encounter is genuine (vs false positive)
    genuine : bool init true;

    // Pilot response tracking
    pilot_response : [0..3] init 0;  // 0=none, 1=comply, 2=opposite, 3=ignore

    // Time counter for modeling duration
    time : [0..60] init 0;

    // ---------------------------------------------------------------------
    // Transitions
    // ---------------------------------------------------------------------

    // From CLEAR state - detect traffic or remain clear
    [detect] state=0 & time<60 ->
        P_DETECT : (state'=1) & (genuine'=true) & (time'=time+1) +
        P_FALSE_POS : (state'=1) & (genuine'=false) & (time'=time+1) +
        (1-P_DETECT-P_FALSE_POS) : (state'=0) & (time'=time+1);

    // From PROXIMATE - issue TA or return to clear
    [ta_issue] state=1 & time<60 ->
        P_TA_GIVEN_PROXIMITY : (state'=2) & (time'=time+1) +
        (1-P_TA_GIVEN_PROXIMITY) : (state'=0) & (time'=time+1);

    // From TA_ACTIVE - escalate to RA or downgrade
    [ra_issue] state=2 & genuine & time<60 ->
        P_RA_GIVEN_TA : (state'=3) & (time'=time+1) +
        (1-P_RA_GIVEN_TA) : (state'=0) & (time'=time+1);  // TA clears

    // False positive TA - always clears without RA
    [ta_clear] state=2 & !genuine & time<60 ->
        1.0 : (state'=0) & (time'=time+1);

    // From RA_ACTIVE - pilot responds
    [pilot_respond] state=3 & time<60 ->
        P_COMPLY : (state'=4) & (pilot_response'=1) & (time'=time+1) +
        P_OPPOSITE : (state'=4) & (pilot_response'=2) & (time'=time+1) +
        P_IGNORE : (state'=4) & (pilot_response'=3) & (time'=time+1);

    // From MANEUVERING - resolve or NMAC based on response
    // Compliant maneuver
    [resolve_comply] state=4 & pilot_response=1 & time<60 ->
        P_RESOLVE_COMPLY : (state'=5) & (time'=time+1) +
        (1-P_RESOLVE_COMPLY) : (state'=6) & (time'=time+1);

    // Opposite maneuver (dangerous)
    [resolve_opposite] state=4 & pilot_response=2 & time<60 ->
        P_RESOLVE_OPPOSITE : (state'=5) & (time'=time+1) +
        (1-P_RESOLVE_OPPOSITE) : (state'=6) & (time'=time+1);

    // Ignored RA
    [resolve_ignore] state=4 & pilot_response=3 & time<60 ->
        P_RESOLVE_IGNORE : (state'=5) & (time'=time+1) +
        (1-P_RESOLVE_IGNORE) : (state'=6) & (time'=time+1);

    // Terminal states are absorbing
    [done] state=5 | state=6 -> 1.0 : true;

    // Timeout - if we reach max time without resolution
    [timeout] time>=60 & state<5 -> 1.0 : (state'=6);

endmodule

// -----------------------------------------------------------------------------
// Reward structures for quantitative analysis
// -----------------------------------------------------------------------------

// Response time reward (counts steps until resolution)
rewards "response_time"
    state<5 : 1;  // Accumulate 1 per step while not resolved
endrewards

// Fuel burn reward (additional fuel for maneuvering)
rewards "fuel_burn"
    state=4 & pilot_response=1 : 50;  // Compliance maneuver fuel (lbs)
    state=4 & pilot_response=2 : 100; // Opposite maneuver (more aggressive)
endrewards

// Safety margin reward (positive = safe, negative = dangerous)
rewards "safety_margin"
    state=5 : 1000;  // Resolved successfully
    state=6 : -1000; // NMAC occurred
endrewards

// Alert count reward
rewards "alerts"
    [ta_issue] true : 1;  // Count TAs
    [ra_issue] true : 2;  // RAs weighted more
endrewards

// -----------------------------------------------------------------------------
// Labels for property specification
// -----------------------------------------------------------------------------

label "clear" = state=0;
label "proximate" = state=1;
label "ta_active" = state=2;
label "ra_active" = state=3;
label "maneuvering" = state=4;
label "resolved" = state=5;
label "nmac" = state=6;

label "false_positive" = !genuine;
label "complied" = pilot_response=1;
label "opposite_maneuver" = pilot_response=2;
label "ignored_ra" = pilot_response=3;

label "terminal" = state=5 | state=6;
label "safe_outcome" = state=5;
label "unsafe_outcome" = state=6;

// =============================================================================
// Communication System Reliability Model
// Type: CTMC (Continuous-Time Markov Chain)
// Purpose: Model radio communication system reliability and failure modes
//
// Correspondence:
//   TLA+: specs/tla/RadioProtocol.tla
//   Python: src/atcsim/comms/channel.py, src/atcsim/comms/manager.py
//
// Data Sources:
//   - FAA Order 6000.15 (General Maintenance Handbook)
//   - FAA TSO reliability requirements
//   - ICAO Annex 10 (Aeronautical Telecommunications)
//   - Industry MTBF data for aviation VHF radios
//
// Key Properties:
//   P_COMM_LOSS: P=? [ F<=T "comm_loss" ] - Probability of communication loss
//   S_AVAILABLE: S=? [ "all_operational" ] - Steady-state availability
//   R_UPTIME: R{"uptime"}=? [ C<=24 ] - Expected uptime over 24 hours
//
// Assumptions:
//   1. Redundant VHF communication systems (primary + backup)
//   2. Professional ATC equipment meeting TSO standards
//   3. Normal operating environment (no extreme weather/EMI)
//   4. Continuous monitoring with failover capability
//
// =============================================================================

ctmc

// -----------------------------------------------------------------------------
// Constants - Failure rates and repair rates (per hour)
// -----------------------------------------------------------------------------

// ATC Ground Systems (from FAA Order 6000.15 requirements)
const double LAMBDA_VHF_PRIMARY = 0.00001;    // Primary VHF transmitter failure rate (1e-5/hr)
const double LAMBDA_VHF_BACKUP = 0.00001;     // Backup VHF transmitter failure rate
const double LAMBDA_VHF_RCVR = 0.000008;      // VHF receiver failure rate
const double LAMBDA_ANTENNA = 0.000002;       // Antenna system failure rate
const double LAMBDA_SWITCHING = 0.000005;     // Automatic switching unit failure

// Aircraft Systems (from TSO requirements)
const double LAMBDA_AC_VHF1 = 0.00002;        // Aircraft VHF COM 1 failure rate
const double LAMBDA_AC_VHF2 = 0.00002;        // Aircraft VHF COM 2 failure rate
const double LAMBDA_AC_VHF3 = 0.00003;        // Aircraft VHF COM 3 (if equipped)
const double LAMBDA_HEADSET = 0.00005;        // Pilot headset failure

// Environmental factors (affect all radio systems)
const double LAMBDA_INTERFERENCE = 0.001;     // Temporary interference event rate
const double LAMBDA_WEATHER_RF = 0.0005;      // Weather-induced RF degradation

// Repair/Recovery rates (per hour)
const double MU_VHF_PRIMARY = 1.0;            // Primary VHF repair (MTTR ~1 hr for hot spare)
const double MU_VHF_BACKUP = 0.5;             // Backup repair (MTTR ~2 hr)
const double MU_VHF_RCVR = 0.5;               // Receiver repair
const double MU_ANTENNA = 0.25;               // Antenna repair (MTTR ~4 hr)
const double MU_SWITCHING = 1.0;              // Switching unit repair

const double MU_AC_VHF = 0.0;                 // Aircraft VHF not repaired in flight (0)
const double MU_INTERFERENCE = 6.0;           // Interference clears quickly (MTTR ~10 min)
const double MU_WEATHER_RF = 2.0;             // Weather clears (MTTR ~30 min)

// Switchover parameters
const double SWITCHOVER_SUCCESS = 0.99;       // Probability of successful auto-switchover
const double SWITCHOVER_RATE = 60.0;          // Switchover completes in ~1 minute

// -----------------------------------------------------------------------------
// Module: ATC Ground Communication System
// -----------------------------------------------------------------------------

module atc_comm

    // Primary VHF transmitter state (0=operational, 1=failed)
    vhf_primary : [0..1] init 0;

    // Backup VHF transmitter state
    vhf_backup : [0..1] init 0;

    // VHF receiver state
    vhf_receiver : [0..1] init 0;

    // Antenna system state
    antenna : [0..1] init 0;

    // Automatic switching unit state
    switching : [0..1] init 0;

    // Currently active transmitter (0=primary, 1=backup, 2=none)
    active_tx : [0..2] init 0;

    // Primary VHF fails
    [primary_fail] vhf_primary=0 ->
        LAMBDA_VHF_PRIMARY : (vhf_primary'=1);

    // Primary VHF repaired
    [primary_repair] vhf_primary=1 ->
        MU_VHF_PRIMARY : (vhf_primary'=0);

    // Backup VHF fails
    [backup_fail] vhf_backup=0 ->
        LAMBDA_VHF_BACKUP : (vhf_backup'=1);

    // Backup VHF repaired
    [backup_repair] vhf_backup=1 ->
        MU_VHF_BACKUP : (vhf_backup'=0);

    // Receiver fails
    [receiver_fail] vhf_receiver=0 ->
        LAMBDA_VHF_RCVR : (vhf_receiver'=1);

    // Receiver repaired
    [receiver_repair] vhf_receiver=1 ->
        MU_VHF_RCVR : (vhf_receiver'=0);

    // Antenna fails
    [antenna_fail] antenna=0 ->
        LAMBDA_ANTENNA : (antenna'=1);

    // Antenna repaired
    [antenna_repair] antenna=1 ->
        MU_ANTENNA : (antenna'=0);

    // Switching unit fails
    [switching_fail] switching=0 ->
        LAMBDA_SWITCHING : (switching'=1);

    // Switching unit repaired
    [switching_repair] switching=1 ->
        MU_SWITCHING : (switching'=0);

    // Automatic switchover when primary fails (if switching unit works)
    [auto_switchover] vhf_primary=1 & vhf_backup=0 & switching=0 & active_tx=0 ->
        SWITCHOVER_RATE * SWITCHOVER_SUCCESS : (active_tx'=1) +
        SWITCHOVER_RATE * (1-SWITCHOVER_SUCCESS) : (active_tx'=2);

    // Manual switchover (slower, when auto-switch fails)
    [manual_switchover] vhf_primary=1 & vhf_backup=0 & active_tx=2 ->
        0.5 : (active_tx'=1);  // Manual switch takes ~2 minutes

    // Return to primary when repaired
    [return_primary] vhf_primary=0 & active_tx=1 ->
        SWITCHOVER_RATE : (active_tx'=0);

    // Both transmitters failed - critical comm loss
    [both_tx_fail] vhf_primary=1 & vhf_backup=1 & active_tx!=2 ->
        1.0 : (active_tx'=2);

endmodule

// -----------------------------------------------------------------------------
// Module: Aircraft Communication System
// -----------------------------------------------------------------------------

module aircraft_comm

    // VHF COM 1 state
    ac_vhf1 : [0..1] init 0;

    // VHF COM 2 state
    ac_vhf2 : [0..1] init 0;

    // Currently selected COM radio (1 or 2, 0 = neither working)
    ac_active_com : [0..2] init 1;

    // VHF COM 1 fails
    [ac_vhf1_fail] ac_vhf1=0 ->
        LAMBDA_AC_VHF1 : (ac_vhf1'=1);

    // VHF COM 2 fails
    [ac_vhf2_fail] ac_vhf2=0 ->
        LAMBDA_AC_VHF2 : (ac_vhf2'=1);

    // Switch to COM 2 when COM 1 fails
    [ac_switch_com2] ac_vhf1=1 & ac_vhf2=0 & ac_active_com=1 ->
        10.0 : (ac_active_com'=2);  // Pilot switches quickly

    // Switch to COM 1 when COM 2 fails (if COM 1 works)
    [ac_switch_com1] ac_vhf2=1 & ac_vhf1=0 & ac_active_com=2 ->
        10.0 : (ac_active_com'=1);

    // Both radios failed
    [ac_nordo] ac_vhf1=1 & ac_vhf2=1 & ac_active_com!=0 ->
        1.0 : (ac_active_com'=0);

endmodule

// -----------------------------------------------------------------------------
// Module: Environmental/External Factors
// -----------------------------------------------------------------------------

module environment

    // RF interference active
    interference : [0..1] init 0;

    // Weather RF degradation
    weather_degraded : [0..1] init 0;

    // Interference starts
    [interference_start] interference=0 ->
        LAMBDA_INTERFERENCE : (interference'=1);

    // Interference clears
    [interference_clear] interference=1 ->
        MU_INTERFERENCE : (interference'=0);

    // Weather degradation starts
    [weather_degrade] weather_degraded=0 ->
        LAMBDA_WEATHER_RF : (weather_degraded'=1);

    // Weather degradation clears
    [weather_clear] weather_degraded=1 ->
        MU_WEATHER_RF : (weather_degraded'=0);

endmodule

// -----------------------------------------------------------------------------
// Formulas for system state
// -----------------------------------------------------------------------------

// ATC can transmit
formula atc_tx_capable = (active_tx < 2) & (antenna = 0);

// ATC can receive
formula atc_rx_capable = (vhf_receiver = 0) & (antenna = 0);

// ATC fully operational
formula atc_operational = atc_tx_capable & atc_rx_capable;

// Aircraft can communicate
formula ac_comm_capable = (ac_active_com > 0);

// Full two-way communication possible
formula two_way_comm = atc_operational & ac_comm_capable & (interference = 0);

// Degraded communication (one-way or noisy)
formula degraded_comm = (atc_operational | ac_comm_capable) &
                        ((interference = 1) | (weather_degraded = 1));

// Complete communication loss
formula comm_loss = !atc_tx_capable | !atc_rx_capable | !ac_comm_capable;

// Critical failure (ATC ground system down)
formula atc_critical = (active_tx = 2) | (vhf_receiver = 1) | (antenna = 1);

// Aircraft NORDO (no radio)
formula ac_nordo_state = (ac_active_com = 0);

// -----------------------------------------------------------------------------
// Reward structures
// -----------------------------------------------------------------------------

// Uptime reward (accumulates while operational)
rewards "uptime"
    two_way_comm : 1;
endrewards

// Availability reward (1 when fully available, 0 otherwise)
rewards "availability"
    two_way_comm : 1;
    degraded_comm & !comm_loss : 0.5;
endrewards

// Failure impact (severity when failed)
rewards "failure_impact"
    comm_loss : 100;
    atc_critical : 50;
    ac_nordo_state : 30;
    degraded_comm : 10;
endrewards

// Repair cost (accumulates repair actions)
rewards "repair_cost"
    [primary_repair] true : 1000;
    [backup_repair] true : 1000;
    [receiver_repair] true : 800;
    [antenna_repair] true : 2000;
    [switching_repair] true : 500;
endrewards

// Switchover events
rewards "switchovers"
    [auto_switchover] true : 1;
    [manual_switchover] true : 2;
endrewards

// -----------------------------------------------------------------------------
// Labels for property specification
// -----------------------------------------------------------------------------

// System states
label "all_operational" = two_way_comm & (interference = 0) & (weather_degraded = 0);
label "operational" = two_way_comm;
label "degraded" = degraded_comm & !comm_loss;
label "comm_loss" = comm_loss;

// Component states
label "atc_tx_failed" = !atc_tx_capable;
label "atc_rx_failed" = !atc_rx_capable;
label "atc_critical" = atc_critical;
label "aircraft_nordo" = ac_nordo_state;

// Redundancy states
label "on_backup" = active_tx = 1;
label "no_redundancy_atc" = (vhf_primary = 1 | vhf_backup = 1);
label "no_redundancy_ac" = (ac_vhf1 = 1 | ac_vhf2 = 1);

// Environmental
label "interference_active" = interference = 1;
label "weather_impact" = weather_degraded = 1;

// Combined reliability labels
label "highly_available" = two_way_comm & !no_redundancy_atc & !no_redundancy_ac;
label "at_risk" = no_redundancy_atc | no_redundancy_ac;

// -----------------------------------------------------------------------------
// Sample properties (for use in .csl file)
// -----------------------------------------------------------------------------
//
// // Probability of communication loss within T hours
// P=? [ F<=T "comm_loss" ]
//
// // Steady-state probability of all systems operational
// S=? [ "all_operational" ]
//
// // Expected uptime over 8-hour shift
// R{"uptime"}=? [ C<=8 ]
//
// // Probability of ATC critical failure
// P=? [ F<=24 "atc_critical" ]
//
// // Expected number of switchovers per day
// R{"switchovers"}=? [ C<=24 ]
//
// // Transient availability at time T
// P=? [ "operational" {t=T} ]
//
// =============================================================================

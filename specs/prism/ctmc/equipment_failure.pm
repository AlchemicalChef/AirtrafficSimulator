// =============================================================================
// Equipment Failure Model
// Type: CTMC (Continuous-Time Markov Chain)
// Purpose: Model ATC and aircraft system reliability and failure cascades
//
// Correspondence:
//   TLA+: specs/tla/RadioProtocol.tla, specs/tla/FMSNavigation.tla
//   Alloy: specs/alloy/Navigation.als
//   Python: src/atcsim/navigation/database.py, src/atcsim/comms/manager.py
//
// Data Sources:
//   - FAA TSO (Technical Standard Orders) reliability requirements
//   - FAA Order 6000.15 - General Maintenance Handbook
//   - Aircraft manufacturer reliability data
//   - NTSB equipment failure statistics
//
// Key Properties:
//   P_COMM_LOSS: P=? [ F<=480 "comm_loss" ] - Comm failure in 8-hour shift
//   S_AVAILABLE: S=? ["all_operational"] - System availability
//   R_MTTR: R{"repair_time"}=? [ F "recovered" ] - Mean time to repair
//
// Assumptions:
//   1. Independent failure modes (no common cause failures modeled)
//   2. Repair rates based on FAA maintenance standards
//   3. No degraded operation modes (binary: working/failed)
//   4. Standard ATC facility equipment suite
//
// =============================================================================

ctmc

// -----------------------------------------------------------------------------
// Failure rates (per hour) - from FAA TSO and facility data
// Note: These are approximate values; real rates are proprietary
// -----------------------------------------------------------------------------

// Primary Surveillance Radar (PSR)
const double LAMBDA_PSR_FAIL = 1e-5;     // Very reliable
const double MU_PSR_REPAIR = 0.5;        // ~2 hour repair

// Secondary Surveillance Radar (SSR/Mode S)
const double LAMBDA_SSR_FAIL = 5e-6;     // More reliable than PSR
const double MU_SSR_REPAIR = 0.33;       // ~3 hour repair

// VHF Communication - Ground
const double LAMBDA_VHF_FAIL = 1e-5;
const double MU_VHF_REPAIR = 2.0;        // ~30 min repair (redundant)

// VOR Navigation Aid
const double LAMBDA_VOR_FAIL = 1e-6;
const double MU_VOR_REPAIR = 0.25;       // ~4 hour repair

// ILS (Localizer + Glideslope)
const double LAMBDA_ILS_FAIL = 5e-7;     // Very high reliability required
const double MU_ILS_REPAIR = 0.167;      // ~6 hour repair

// ATIS/D-ATIS
const double LAMBDA_ATIS_FAIL = 1e-4;    // Less critical
const double MU_ATIS_REPAIR = 1.0;       // ~1 hour repair

// Flight Data Processing (FDP)
const double LAMBDA_FDP_FAIL = 1e-6;
const double MU_FDP_REPAIR = 0.5;        // ~2 hour repair

// Radar Data Processing (RDP)
const double LAMBDA_RDP_FAIL = 1e-6;
const double MU_RDP_REPAIR = 0.5;        // ~2 hour repair

// Aircraft transponder
const double LAMBDA_XPDR_FAIL = 2e-6;
const double MU_XPDR_REPAIR = 0.0;       // Cannot repair in flight

// Aircraft VHF radio
const double LAMBDA_ACFT_VHF_FAIL = 3e-6;
const double MU_ACFT_VHF_REPAIR = 0.0;   // Cannot repair in flight

// Aircraft FMS
const double LAMBDA_FMS_FAIL = 1e-6;
const double MU_FMS_REPAIR = 0.0;        // Cannot repair in flight

// Backup/redundancy activation rates
const double MU_BACKUP_ACTIVATE = 60.0;  // ~1 minute to switch to backup

// -----------------------------------------------------------------------------
// Ground system states
// -----------------------------------------------------------------------------

module ground_systems

    // Primary Surveillance Radar
    psr : [0..2] init 2;  // 0=failed, 1=backup, 2=primary

    // Secondary Surveillance Radar
    ssr : [0..2] init 2;

    // VHF Communications (multiple frequencies)
    vhf : [0..3] init 3;  // Count of working frequencies (0-3)

    // VOR
    vor : [0..1] init 1;

    // ILS
    ils : [0..1] init 1;

    // ATIS
    atis : [0..1] init 1;

    // Flight Data Processing
    fdp : [0..2] init 2;

    // Radar Data Processing
    rdp : [0..2] init 2;

    // ---------------------------------------------------------------------
    // PSR transitions
    // ---------------------------------------------------------------------

    [psr_fail_primary] psr=2 ->
        LAMBDA_PSR_FAIL : (psr'=1);  // Fail to backup

    [psr_fail_backup] psr=1 ->
        LAMBDA_PSR_FAIL : (psr'=0);  // Total failure

    [psr_repair] psr=0 ->
        MU_PSR_REPAIR : (psr'=2);    // Repair restores primary

    [psr_restore] psr=1 ->
        MU_PSR_REPAIR : (psr'=2);    // Restore primary from backup

    // ---------------------------------------------------------------------
    // SSR transitions
    // ---------------------------------------------------------------------

    [ssr_fail_primary] ssr=2 ->
        LAMBDA_SSR_FAIL : (ssr'=1);

    [ssr_fail_backup] ssr=1 ->
        LAMBDA_SSR_FAIL : (ssr'=0);

    [ssr_repair] ssr<2 ->
        MU_SSR_REPAIR : (ssr'=2);

    // ---------------------------------------------------------------------
    // VHF transitions (multiple independent frequencies)
    // ---------------------------------------------------------------------

    [vhf_fail] vhf>0 ->
        LAMBDA_VHF_FAIL * vhf : (vhf'=vhf-1);  // Rate scales with count

    [vhf_repair] vhf<3 ->
        MU_VHF_REPAIR : (vhf'=vhf+1);

    // ---------------------------------------------------------------------
    // VOR transitions
    // ---------------------------------------------------------------------

    [vor_fail] vor=1 ->
        LAMBDA_VOR_FAIL : (vor'=0);

    [vor_repair] vor=0 ->
        MU_VOR_REPAIR : (vor'=1);

    // ---------------------------------------------------------------------
    // ILS transitions
    // ---------------------------------------------------------------------

    [ils_fail] ils=1 ->
        LAMBDA_ILS_FAIL : (ils'=0);

    [ils_repair] ils=0 ->
        MU_ILS_REPAIR : (ils'=1);

    // ---------------------------------------------------------------------
    // ATIS transitions
    // ---------------------------------------------------------------------

    [atis_fail] atis=1 ->
        LAMBDA_ATIS_FAIL : (atis'=0);

    [atis_repair] atis=0 ->
        MU_ATIS_REPAIR : (atis'=1);

    // ---------------------------------------------------------------------
    // FDP/RDP transitions
    // ---------------------------------------------------------------------

    [fdp_fail] fdp>0 ->
        LAMBDA_FDP_FAIL : (fdp'=fdp-1);

    [fdp_repair] fdp<2 ->
        MU_FDP_REPAIR : (fdp'=fdp+1);

    [rdp_fail] rdp>0 ->
        LAMBDA_RDP_FAIL : (rdp'=rdp-1);

    [rdp_repair] rdp<2 ->
        MU_RDP_REPAIR : (rdp'=rdp+1);

endmodule

// -----------------------------------------------------------------------------
// Aircraft system states (for single aircraft in system)
// -----------------------------------------------------------------------------

module aircraft_systems

    // Transponder
    xpdr : [0..1] init 1;

    // VHF radio (dual installation typical)
    acft_vhf : [0..2] init 2;

    // FMS
    fms : [0..1] init 1;

    // ---------------------------------------------------------------------
    // Aircraft system transitions (failures only - no in-flight repair)
    // ---------------------------------------------------------------------

    [xpdr_fail] xpdr=1 ->
        LAMBDA_XPDR_FAIL : (xpdr'=0);

    [acft_vhf_fail] acft_vhf>0 ->
        LAMBDA_ACFT_VHF_FAIL * acft_vhf : (acft_vhf'=acft_vhf-1);

    [fms_fail] fms=1 ->
        LAMBDA_FMS_FAIL : (fms'=0);

endmodule

// -----------------------------------------------------------------------------
// Reward structures
// -----------------------------------------------------------------------------

// System availability (per time unit)
rewards "availability"
    // Ground systems (weighted by criticality)
    psr=2 : 0.15;  psr=1 : 0.10;  // PSR primary/backup
    ssr=2 : 0.20;  ssr=1 : 0.15;  // SSR more critical
    vhf>=2 : 0.20; vhf=1 : 0.10;  // VHF redundancy
    ils=1 : 0.15;                  // ILS
    vor=1 : 0.05;                  // VOR less critical
    fdp=2 : 0.10;  fdp=1 : 0.05;  // FDP
    rdp=2 : 0.10;  rdp=1 : 0.05;  // RDP
    atis=1 : 0.05;                 // ATIS
endrewards

// Repair costs (normalized units)
rewards "repair_cost"
    [psr_repair] true : 1000;
    [ssr_repair] true : 800;
    [vhf_repair] true : 200;
    [vor_repair] true : 500;
    [ils_repair] true : 1500;
    [atis_repair] true : 100;
    [fdp_repair] true : 600;
    [rdp_repair] true : 600;
endrewards

// Time to repair tracking
rewards "repair_time"
    psr=0 | ssr=0 | vhf=0 | ils=0 | vor=0 : 1;
endrewards

// Operational impact
rewards "ops_impact"
    psr=0 & ssr=0 : 10;   // No radar - critical
    psr=0 : 3;             // No primary radar
    ssr=0 : 4;             // No secondary radar
    vhf=0 : 8;             // No communication
    ils=0 : 2;             // No ILS - visual only
    fdp=0 | rdp=0 : 5;    // No data processing
endrewards

// Safety risk factor
rewards "safety_risk"
    psr=0 & ssr=0 : 100;  // No radar - extreme risk
    vhf=0 & acft_vhf=0 : 50;  // Total comm loss
    ssr=0 & xpdr=0 : 30;  // No transponder tracking
endrewards

// -----------------------------------------------------------------------------
// Labels for property specification
// -----------------------------------------------------------------------------

// Ground system states
label "psr_operational" = psr>0;
label "ssr_operational" = ssr>0;
label "radar_available" = psr>0 | ssr>0;
label "no_radar" = psr=0 & ssr=0;

label "vhf_operational" = vhf>0;
label "comm_loss" = vhf=0;
label "full_comm" = vhf>=2;

label "navaid_operational" = vor=1 | ils=1;
label "ils_operational" = ils=1;
label "precision_available" = ils=1;

label "processing_operational" = fdp>0 & rdp>0;

// Aircraft system states
label "xpdr_operational" = xpdr=1;
label "acft_comm_available" = acft_vhf>0;
label "fms_operational" = fms=1;
label "nordo" = acft_vhf=0;

// Compound states
label "all_operational" = psr=2 & ssr=2 & vhf>=2 & ils=1 & vor=1 & fdp=2 & rdp=2 & xpdr=1 & acft_vhf=2 & fms=1;
label "degraded" = psr<2 | ssr<2 | vhf<2 | ils=0 | fdp<2 | rdp<2;
label "critical_failure" = (psr=0 & ssr=0) | vhf=0;
label "minimum_equipment" = (psr>0 | ssr>0) & vhf>0;

// Combined comm loss scenarios
label "total_comm_loss" = vhf=0 & acft_vhf=0;
label "ground_comm_loss" = vhf=0 & acft_vhf>0;
label "aircraft_comm_loss" = vhf>0 & acft_vhf=0;

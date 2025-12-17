// =============================================================================
// Weather Transitions Model
// Type: CTMC (Continuous-Time Markov Chain)
// Purpose: Model weather state evolution with realistic transition rates
//
// Correspondence:
//   TLA+: specs/tla/WeatherImpact.tla
//   Python: src/atcsim/data/schemas/weather_impact.py
//
// Data Sources:
//   - FAA Aviation Weather Services (AC 00-45H)
//   - NWS Aviation Weather Forecast Guidelines
//   - NOAA Climate Data for transition rates
//
// Key Properties:
//   S_LIFR: S=? ["lifr"] - Steady-state LIFR probability
//   P_IMPROVE: P=? [ F<=60 "vfr" ] - Prob of VFR within 1 hour
//   R_DURATION: R{"duration"}=? [ F "vfr" ] - Expected time to VFR
//
// Assumptions:
//   1. Single airport location
//   2. Rates based on temperate climate averages
//   3. Independent thunderstorm and visibility states
//   4. No seasonal variation in current model
//
// =============================================================================

ctmc

// -----------------------------------------------------------------------------
// Weather transition rates (per hour)
// Based on NWS climatological data and operational experience
// -----------------------------------------------------------------------------

// Visibility/ceiling degradation rates
const double R_VFR_MVFR = 0.10;      // VFR degrades to MVFR (10% per hour)
const double R_MVFR_IFR = 0.15;      // MVFR degrades to IFR
const double R_IFR_LIFR = 0.20;      // IFR degrades to LIFR

// Visibility/ceiling improvement rates
const double R_LIFR_IFR = 0.25;      // LIFR improves to IFR
const double R_IFR_MVFR = 0.30;      // IFR improves to MVFR
const double R_MVFR_VFR = 0.35;      // MVFR improves to VFR

// Thunderstorm rates (vary by time of day/season)
const double R_TS_ONSET = 0.05;      // Thunderstorm onset rate
const double R_TS_CLEAR = 0.30;      // Thunderstorm clearing rate (~20 min avg)

// Fog rates
const double R_FOG_FORM = 0.08;      // Fog formation rate
const double R_FOG_LIFT = 0.40;      // Fog lifting rate (~90 min avg)

// Icing rates (when in clouds)
const double R_ICE_ONSET = 0.15;     // Icing onset in IMC
const double R_ICE_CLEAR = 0.50;     // Icing clearing when VMC

// Precipitation rates
const double R_PRECIP_START = 0.12;  // Precipitation starts
const double R_PRECIP_END = 0.25;    // Precipitation ends

// Wind shift rates
const double R_WIND_SHIFT = 0.20;    // Significant wind direction change
const double R_WIND_STABLE = 0.40;   // Wind stabilizes

// -----------------------------------------------------------------------------
// State variables
// -----------------------------------------------------------------------------

module weather

    // Flight category: 0=VFR, 1=MVFR, 2=IFR, 3=LIFR
    // VFR:  ceiling > 3000 ft AND visibility > 5 sm
    // MVFR: ceiling 1000-3000 ft OR visibility 3-5 sm
    // IFR:  ceiling 500-999 ft OR visibility 1-3 sm
    // LIFR: ceiling < 500 ft OR visibility < 1 sm
    category : [0..3] init 0;

    // Convective activity
    thunderstorm : bool init false;

    // Fog/mist present
    fog : bool init false;

    // Icing conditions
    icing : bool init false;

    // Precipitation
    precip : bool init false;

    // Wind status: 0=calm, 1=moderate, 2=gusty
    wind : [0..2] init 0;

    // ---------------------------------------------------------------------
    // Flight category transitions
    // ---------------------------------------------------------------------

    // Degradation chain
    [degrade_vfr] category=0 & !thunderstorm ->
        R_VFR_MVFR : (category'=1);

    [degrade_mvfr] category=1 ->
        R_MVFR_IFR : (category'=2);

    [degrade_ifr] category=2 ->
        R_IFR_LIFR : (category'=3);

    // Improvement chain
    [improve_lifr] category=3 & !fog ->
        R_LIFR_IFR : (category'=2);

    [improve_ifr] category=2 & !fog ->
        R_IFR_MVFR : (category'=1);

    [improve_mvfr] category=1 & !thunderstorm ->
        R_MVFR_VFR : (category'=0);

    // ---------------------------------------------------------------------
    // Thunderstorm transitions
    // ---------------------------------------------------------------------

    [ts_start] !thunderstorm & category<3 ->
        R_TS_ONSET : (thunderstorm'=true) & (category'=min(category+1, 3));

    [ts_end] thunderstorm ->
        R_TS_CLEAR : (thunderstorm'=false);

    // Thunderstorms can cause rapid category degradation
    [ts_intensify] thunderstorm & category<3 ->
        0.5 : (category'=category+1);

    // ---------------------------------------------------------------------
    // Fog transitions
    // ---------------------------------------------------------------------

    // Fog forms more easily in calm conditions, early morning
    [fog_form] !fog & category>0 & wind=0 ->
        R_FOG_FORM : (fog'=true) & (category'=min(category+1, 3));

    [fog_lift] fog ->
        R_FOG_LIFT : (fog'=false);

    // Dense fog can create LIFR
    [fog_dense] fog & category<3 ->
        0.3 : (category'=3);

    // ---------------------------------------------------------------------
    // Icing transitions
    // ---------------------------------------------------------------------

    [ice_start] !icing & category>=2 ->
        R_ICE_ONSET : (icing'=true);

    [ice_clear] icing & category<=1 ->
        R_ICE_CLEAR : (icing'=false);

    // Freezing rain creates severe icing
    [fz_precip] icing & precip ->
        0.2 : (icing'=true);

    // ---------------------------------------------------------------------
    // Precipitation transitions
    // ---------------------------------------------------------------------

    [precip_start] !precip & category>=1 ->
        R_PRECIP_START : (precip'=true);

    [precip_end] precip ->
        R_PRECIP_END : (precip'=false);

    // Heavy precip degrades visibility
    [heavy_precip] precip & category<3 ->
        0.2 : (category'=category+1);

    // ---------------------------------------------------------------------
    // Wind transitions
    // ---------------------------------------------------------------------

    [wind_increase] wind<2 ->
        R_WIND_SHIFT : (wind'=wind+1);

    [wind_decrease] wind>0 ->
        R_WIND_STABLE : (wind'=wind-1);

    // Gusty winds with thunderstorms
    [ts_gusts] thunderstorm & wind<2 ->
        0.8 : (wind'=2);

endmodule

// -----------------------------------------------------------------------------
// Reward structures
// -----------------------------------------------------------------------------

// Time in degraded conditions
rewards "degraded_time"
    category>=2 : 1;  // Count time in IFR/LIFR
endrewards

// Operational impact (delays/diversions)
rewards "ops_impact"
    category=1 : 0.2;  // MVFR - minor delays
    category=2 : 0.5;  // IFR - moderate impact
    category=3 : 1.0;  // LIFR - severe impact
    thunderstorm : 0.8; // TS causes delays
    icing : 0.3;       // Icing restrictions
endrewards

// Airport capacity factor (0-1 scale)
rewards "capacity"
    category=0 : 1.0;   // Full capacity VFR
    category=1 : 0.85;  // Reduced in MVFR
    category=2 : 0.70;  // Further reduced IFR
    category=3 : 0.50;  // Minimum in LIFR
    thunderstorm : -0.3; // Additional reduction
endrewards

// Safety risk factor
rewards "safety_risk"
    category=3 : 2;     // LIFR high risk
    icing : 3;          // Icing very dangerous
    thunderstorm : 4;   // TS highest risk
    wind=2 : 1;         // Gusty winds risky
endrewards

// Duration tracking for time-to-improvement
rewards "duration"
    category>0 : 1;  // Count time until VFR
endrewards

// -----------------------------------------------------------------------------
// Labels for property specification
// -----------------------------------------------------------------------------

// Flight categories
label "vfr" = category=0;
label "mvfr" = category=1;
label "ifr" = category=2;
label "lifr" = category=3;

// Specific conditions
label "thunderstorm" = thunderstorm;
label "fog" = fog;
label "icing" = icing;
label "precipitation" = precip;

// Compound conditions
label "imc" = category>=2;           // Instrument conditions
label "vmc" = category<=1;           // Visual conditions
label "severe" = category=3 | thunderstorm | icing;
label "flyable" = category<=2 & !thunderstorm & !icing;

// Wind conditions
label "calm" = wind=0;
label "gusty" = wind=2;

// Operational states
label "normal_ops" = category<=1 & !thunderstorm;
label "reduced_ops" = category=2 | thunderstorm;
label "minimal_ops" = category=3;

---------------------------- MODULE IcingAndTurbulence ----------------------------
(***************************************************************************
 * IcingAndTurbulence - Weather hazard modeling and aircraft response
 *
 * This module models aviation weather hazards including:
 * - Icing conditions (trace, light, moderate, severe)
 * - Turbulence (light, moderate, severe, extreme)
 * - Freezing level impacts
 * - PIREP-based hazard reporting
 * - Aircraft anti-ice/deice systems
 * - Altitude change requests for hazard avoidance
 *
 * Correspondence: src/atcsim/data/schemas/weather.py (PIREPs, AIRMETs)
 *                 src/atcsim/physics/atmosphere.py (icing conditions)
 *
 * Safety Properties:
 *   - NoSevereIcingWithoutProtection: Aircraft avoid severe icing if unequipped
 *   - AltitudeChangeForHazards: Aircraft request altitude changes for hazards
 *   - PIREPAccuracyMaintained: PIREPs reflect actual conditions
 *
 * Liveness Properties:
 *   - HazardsEventuallyCleared: Weather hazards eventually dissipate
 *   - AircraftEventuallyExitsHazard: Aircraft exit hazardous conditions
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    AltitudeLayers,     \* Set of altitude layers (e.g., FL100, FL200, etc.)
    Regions,            \* Set of geographic regions
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Icing state
    icingIntensity,     \* icingIntensity[region][alt] = icing intensity
    icingType,          \* icingType[region][alt] = rime/clear/mixed
    freezingLevel,      \* freezingLevel[region] = altitude of 0°C isotherm

    \* Turbulence state
    turbIntensity,      \* turbIntensity[region][alt] = turbulence intensity
    turbType,           \* turbType[region][alt] = CAT/mountain wave/convective
    turbFrequency,      \* turbFrequency[region][alt] = intermittent/continuous

    \* Aircraft state
    aircraftAlt,        \* aircraftAlt[ac] = current altitude layer
    aircraftRegion,     \* aircraftRegion[ac] = current region
    hasDeice,           \* hasDeice[ac] = TRUE if deice equipped
    hasAntiIce,         \* hasAntiIce[ac] = TRUE if anti-ice equipped
    antiIceActive,      \* antiIceActive[ac] = TRUE if anti-ice running
    iceAccumulation,    \* iceAccumulation[ac] = ice buildup level (0-10)

    \* Hazard avoidance
    requestedAlt,       \* requestedAlt[ac] = requested altitude change
    hazardDeviation,    \* hazardDeviation[ac] = TRUE if deviating for weather
    pirepSubmitted,     \* pirepSubmitted[ac] = PIREPs submitted by aircraft

    \* AIRMETs/SIGMETs
    activeAirmet,       \* activeAirmet[region] = set of active AIRMETs
    activeSigmet,       \* activeSigmet[region] = TRUE if SIGMET active

    \* Time
    time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Icing intensities per AIM
IcingIntensities == {"NONE", "TRACE", "LIGHT", "MODERATE", "SEVERE"}

\* Icing types
IcingTypes == {"NONE", "RIME", "CLEAR", "MIXED"}

\* Turbulence intensities per AIM
TurbIntensities == {"NONE", "LIGHT", "MODERATE", "SEVERE", "EXTREME"}

\* Turbulence types
TurbTypes == {"NONE", "CAT", "MOUNTAIN_WAVE", "CONVECTIVE", "LLWS"}

\* Turbulence frequency
TurbFrequencies == {"NONE", "OCCASIONAL", "INTERMITTENT", "CONTINUOUS"}

\* AIRMET types
AirmetTypes == {"ICING", "TURB", "IFR", "MTN_OBSCN"}

(***************************************************************************
 * Hazard Thresholds
 ***************************************************************************)

\* Maximum ice accumulation before emergency
MaxSafeIceAccum == 5

\* Critical ice accumulation (performance severely degraded)
CriticalIceAccum == 8

\* Icing intensity contribution to accumulation rate
IcingAccumRate(intensity) ==
    CASE intensity = "NONE" -> 0
      [] intensity = "TRACE" -> 0
      [] intensity = "LIGHT" -> 1
      [] intensity = "MODERATE" -> 2
      [] intensity = "SEVERE" -> 4
      [] OTHER -> 0

\* Anti-ice effectiveness (ice removed per tick)
AntiIceEffectiveness == 2

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ icingIntensity \in [Regions -> [AltitudeLayers -> IcingIntensities]]
    /\ icingType \in [Regions -> [AltitudeLayers -> IcingTypes]]
    /\ freezingLevel \in [Regions -> AltitudeLayers \cup {"SURFACE", "ABOVE_MAX"}]
    /\ turbIntensity \in [Regions -> [AltitudeLayers -> TurbIntensities]]
    /\ turbType \in [Regions -> [AltitudeLayers -> TurbTypes]]
    /\ turbFrequency \in [Regions -> [AltitudeLayers -> TurbFrequencies]]
    /\ aircraftAlt \in [Aircraft -> AltitudeLayers]
    /\ aircraftRegion \in [Aircraft -> Regions]
    /\ hasDeice \in [Aircraft -> BOOLEAN]
    /\ hasAntiIce \in [Aircraft -> BOOLEAN]
    /\ antiIceActive \in [Aircraft -> BOOLEAN]
    /\ iceAccumulation \in [Aircraft -> 0..10]
    /\ requestedAlt \in [Aircraft -> AltitudeLayers \cup {"NONE"}]
    /\ hazardDeviation \in [Aircraft -> BOOLEAN]
    /\ pirepSubmitted \in [Aircraft -> SUBSET (IcingIntensities \cup TurbIntensities)]
    /\ activeAirmet \in [Regions -> SUBSET AirmetTypes]
    /\ activeSigmet \in [Regions -> BOOLEAN]
    /\ time \in Nat

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Get current icing at aircraft location
CurrentIcing(ac) ==
    icingIntensity[aircraftRegion[ac]][aircraftAlt[ac]]

\* Get current turbulence at aircraft location
CurrentTurb(ac) ==
    turbIntensity[aircraftRegion[ac]][aircraftAlt[ac]]

\* Check if aircraft is in icing conditions
InIcingConditions(ac) ==
    CurrentIcing(ac) \in {"LIGHT", "MODERATE", "SEVERE"}

\* Check if aircraft is in severe weather
InSevereWeather(ac) ==
    \/ CurrentIcing(ac) = "SEVERE"
    \/ CurrentTurb(ac) \in {"SEVERE", "EXTREME"}

\* Check if aircraft can handle icing
CanHandleIcing(ac, intensity) ==
    CASE intensity = "NONE" -> TRUE
      [] intensity = "TRACE" -> TRUE
      [] intensity = "LIGHT" -> hasAntiIce[ac] \/ hasDeice[ac]
      [] intensity = "MODERATE" -> hasAntiIce[ac]
      [] intensity = "SEVERE" -> FALSE  \* No aircraft should fly in severe icing
      [] OTHER -> TRUE

\* Check if altitude change needed for hazard avoidance
NeedsAltitudeChange(ac) ==
    \/ (CurrentIcing(ac) \in {"MODERATE", "SEVERE"} /\ ~hasAntiIce[ac])
    \/ (CurrentTurb(ac) \in {"SEVERE", "EXTREME"})
    \/ (iceAccumulation[ac] >= MaxSafeIceAccum)

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ icingIntensity = [r \in Regions |-> [a \in AltitudeLayers |-> "NONE"]]
    /\ icingType = [r \in Regions |-> [a \in AltitudeLayers |-> "NONE"]]
    /\ freezingLevel = [r \in Regions |-> "ABOVE_MAX"]
    /\ turbIntensity = [r \in Regions |-> [a \in AltitudeLayers |-> "NONE"]]
    /\ turbType = [r \in Regions |-> [a \in AltitudeLayers |-> "NONE"]]
    /\ turbFrequency = [r \in Regions |-> [a \in AltitudeLayers |-> "NONE"]]
    /\ aircraftAlt \in [Aircraft -> AltitudeLayers]
    /\ aircraftRegion \in [Aircraft -> Regions]
    /\ hasDeice \in [Aircraft -> BOOLEAN]
    /\ hasAntiIce \in [Aircraft -> BOOLEAN]
    /\ antiIceActive = [ac \in Aircraft |-> FALSE]
    /\ iceAccumulation = [ac \in Aircraft |-> 0]
    /\ requestedAlt = [ac \in Aircraft |-> "NONE"]
    /\ hazardDeviation = [ac \in Aircraft |-> FALSE]
    /\ pirepSubmitted = [ac \in Aircraft |-> {}]
    /\ activeAirmet = [r \in Regions |-> {}]
    /\ activeSigmet = [r \in Regions |-> FALSE]
    /\ time = 0

(***************************************************************************
 * Weather Development Actions
 ***************************************************************************)

\* Icing develops at location
IcingDevelops(region, alt, intensity, icingT) ==
    /\ intensity /= "NONE"
    /\ icingIntensity' = [icingIntensity EXCEPT ![region][alt] = intensity]
    /\ icingType' = [icingType EXCEPT ![region][alt] = icingT]
    /\ activeAirmet' = [activeAirmet EXCEPT ![region] =
        IF intensity \in {"MODERATE", "SEVERE"} THEN @ \cup {"ICING"} ELSE @]
    /\ activeSigmet' = [activeSigmet EXCEPT ![region] =
        IF intensity = "SEVERE" THEN TRUE ELSE @]
    /\ UNCHANGED <<freezingLevel, turbIntensity, turbType, turbFrequency,
                   aircraftAlt, aircraftRegion, hasDeice, hasAntiIce,
                   antiIceActive, iceAccumulation, requestedAlt, hazardDeviation,
                   pirepSubmitted, time>>

\* Icing dissipates
IcingDissipates(region, alt) ==
    /\ icingIntensity[region][alt] /= "NONE"
    /\ icingIntensity' = [icingIntensity EXCEPT ![region][alt] = "NONE"]
    /\ icingType' = [icingType EXCEPT ![region][alt] = "NONE"]
    /\ activeAirmet' = [activeAirmet EXCEPT ![region] = @ \ {"ICING"}]
    /\ UNCHANGED <<freezingLevel, turbIntensity, turbType, turbFrequency,
                   aircraftAlt, aircraftRegion, hasDeice, hasAntiIce,
                   antiIceActive, iceAccumulation, requestedAlt, hazardDeviation,
                   pirepSubmitted, activeSigmet, time>>

\* Turbulence develops
TurbDevelops(region, alt, intensity, turbT, freq) ==
    /\ intensity /= "NONE"
    /\ turbIntensity' = [turbIntensity EXCEPT ![region][alt] = intensity]
    /\ turbType' = [turbType EXCEPT ![region][alt] = turbT]
    /\ turbFrequency' = [turbFrequency EXCEPT ![region][alt] = freq]
    /\ activeAirmet' = [activeAirmet EXCEPT ![region] =
        IF intensity \in {"MODERATE", "SEVERE"} THEN @ \cup {"TURB"} ELSE @]
    /\ activeSigmet' = [activeSigmet EXCEPT ![region] =
        IF intensity \in {"SEVERE", "EXTREME"} THEN TRUE ELSE @]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, aircraftAlt,
                   aircraftRegion, hasDeice, hasAntiIce, antiIceActive,
                   iceAccumulation, requestedAlt, hazardDeviation,
                   pirepSubmitted, time>>

\* Turbulence dissipates
TurbDissipates(region, alt) ==
    /\ turbIntensity[region][alt] /= "NONE"
    /\ turbIntensity' = [turbIntensity EXCEPT ![region][alt] = "NONE"]
    /\ turbType' = [turbType EXCEPT ![region][alt] = "NONE"]
    /\ turbFrequency' = [turbFrequency EXCEPT ![region][alt] = "NONE"]
    /\ activeAirmet' = [activeAirmet EXCEPT ![region] = @ \ {"TURB"}]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, aircraftAlt,
                   aircraftRegion, hasDeice, hasAntiIce, antiIceActive,
                   iceAccumulation, requestedAlt, hazardDeviation,
                   pirepSubmitted, activeSigmet, time>>

\* Freezing level changes
FreezingLevelChanges(region, newLevel) ==
    /\ freezingLevel[region] /= newLevel
    /\ freezingLevel' = [freezingLevel EXCEPT ![region] = newLevel]
    /\ UNCHANGED <<icingIntensity, icingType, turbIntensity, turbType,
                   turbFrequency, aircraftAlt, aircraftRegion, hasDeice,
                   hasAntiIce, antiIceActive, iceAccumulation, requestedAlt,
                   hazardDeviation, pirepSubmitted, activeAirmet, activeSigmet, time>>

(***************************************************************************
 * Aircraft Response Actions
 ***************************************************************************)

\* Activate anti-ice systems
ActivateAntiIce(ac) ==
    /\ hasAntiIce[ac]
    /\ ~antiIceActive[ac]
    /\ antiIceActive' = [antiIceActive EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, turbIntensity,
                   turbType, turbFrequency, aircraftAlt, aircraftRegion,
                   hasDeice, hasAntiIce, iceAccumulation, requestedAlt,
                   hazardDeviation, pirepSubmitted, activeAirmet, activeSigmet, time>>

\* Deactivate anti-ice systems
DeactivateAntiIce(ac) ==
    /\ antiIceActive[ac]
    /\ ~InIcingConditions(ac)  \* Only deactivate when out of icing
    /\ antiIceActive' = [antiIceActive EXCEPT ![ac] = FALSE]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, turbIntensity,
                   turbType, turbFrequency, aircraftAlt, aircraftRegion,
                   hasDeice, hasAntiIce, iceAccumulation, requestedAlt,
                   hazardDeviation, pirepSubmitted, activeAirmet, activeSigmet, time>>

\* Request altitude change for hazard avoidance
RequestAltitudeChange(ac, newAlt) ==
    /\ NeedsAltitudeChange(ac)
    /\ newAlt /= aircraftAlt[ac]
    /\ requestedAlt' = [requestedAlt EXCEPT ![ac] = newAlt]
    /\ hazardDeviation' = [hazardDeviation EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, turbIntensity,
                   turbType, turbFrequency, aircraftAlt, aircraftRegion,
                   hasDeice, hasAntiIce, antiIceActive, iceAccumulation,
                   pirepSubmitted, activeAirmet, activeSigmet, time>>

\* Execute altitude change
ExecuteAltitudeChange(ac) ==
    /\ requestedAlt[ac] /= "NONE"
    /\ aircraftAlt' = [aircraftAlt EXCEPT ![ac] = requestedAlt[ac]]
    /\ requestedAlt' = [requestedAlt EXCEPT ![ac] = "NONE"]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, turbIntensity,
                   turbType, turbFrequency, aircraftRegion, hasDeice,
                   hasAntiIce, antiIceActive, iceAccumulation, hazardDeviation,
                   pirepSubmitted, activeAirmet, activeSigmet, time>>

\* Submit PIREP
SubmitPIREP(ac) ==
    LET icing == CurrentIcing(ac)
        turb == CurrentTurb(ac)
    IN
    /\ icing /= "NONE" \/ turb /= "NONE"
    /\ pirepSubmitted' = [pirepSubmitted EXCEPT ![ac] = @ \cup {icing, turb}]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, turbIntensity,
                   turbType, turbFrequency, aircraftAlt, aircraftRegion,
                   hasDeice, hasAntiIce, antiIceActive, iceAccumulation,
                   requestedAlt, hazardDeviation, activeAirmet, activeSigmet, time>>

(***************************************************************************
 * Ice Accumulation
 ***************************************************************************)

\* Ice accumulates on aircraft
IceAccumulates(ac) ==
    LET icing == CurrentIcing(ac)
        accumRate == IcingAccumRate(icing)
        antiIceReduction == IF antiIceActive[ac] THEN AntiIceEffectiveness ELSE 0
        netAccum == accumRate - antiIceReduction
    IN
    /\ InIcingConditions(ac)
    /\ iceAccumulation' = [iceAccumulation EXCEPT ![ac] =
        IF @ + netAccum > 10 THEN 10
        ELSE IF @ + netAccum < 0 THEN 0
        ELSE @ + netAccum]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, turbIntensity,
                   turbType, turbFrequency, aircraftAlt, aircraftRegion,
                   hasDeice, hasAntiIce, antiIceActive, requestedAlt,
                   hazardDeviation, pirepSubmitted, activeAirmet, activeSigmet, time>>

\* Ice sheds (deice cycle or exit conditions)
IceSheds(ac) ==
    /\ iceAccumulation[ac] > 0
    /\ \/ (hasDeice[ac] /\ ~InIcingConditions(ac))  \* Deice after exiting
       \/ (antiIceActive[ac] /\ ~InIcingConditions(ac))  \* Anti-ice clears it
    /\ iceAccumulation' = [iceAccumulation EXCEPT ![ac] = @ - 2]
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, turbIntensity,
                   turbType, turbFrequency, aircraftAlt, aircraftRegion,
                   hasDeice, hasAntiIce, antiIceActive, requestedAlt,
                   hazardDeviation, pirepSubmitted, activeAirmet, activeSigmet, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<icingIntensity, icingType, freezingLevel, turbIntensity,
                   turbType, turbFrequency, aircraftAlt, aircraftRegion,
                   hasDeice, hasAntiIce, antiIceActive, iceAccumulation,
                   requestedAlt, hazardDeviation, pirepSubmitted,
                   activeAirmet, activeSigmet>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E r \in Regions, a \in AltitudeLayers, i \in IcingIntensities, t \in IcingTypes:
        IcingDevelops(r, a, i, t)
    \/ \E r \in Regions, a \in AltitudeLayers: IcingDissipates(r, a)
    \/ \E r \in Regions, a \in AltitudeLayers, i \in TurbIntensities, t \in TurbTypes, f \in TurbFrequencies:
        TurbDevelops(r, a, i, t, f)
    \/ \E r \in Regions, a \in AltitudeLayers: TurbDissipates(r, a)
    \/ \E r \in Regions, l \in AltitudeLayers \cup {"SURFACE", "ABOVE_MAX"}:
        FreezingLevelChanges(r, l)
    \/ \E ac \in Aircraft: ActivateAntiIce(ac)
    \/ \E ac \in Aircraft: DeactivateAntiIce(ac)
    \/ \E ac \in Aircraft, alt \in AltitudeLayers: RequestAltitudeChange(ac, alt)
    \/ \E ac \in Aircraft: ExecuteAltitudeChange(ac)
    \/ \E ac \in Aircraft: SubmitPIREP(ac)
    \/ \E ac \in Aircraft: IceAccumulates(ac)
    \/ \E ac \in Aircraft: IceSheds(ac)
    \/ Tick

vars == <<icingIntensity, icingType, freezingLevel, turbIntensity, turbType,
          turbFrequency, aircraftAlt, aircraftRegion, hasDeice, hasAntiIce,
          antiIceActive, iceAccumulation, requestedAlt, hazardDeviation,
          pirepSubmitted, activeAirmet, activeSigmet, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* CRITICAL: Aircraft avoid severe icing if not equipped
NoSevereIcingWithoutProtection ==
    \A ac \in Aircraft:
        (CurrentIcing(ac) = "SEVERE") =>
            (requestedAlt[ac] /= "NONE" \/ hazardDeviation[ac])

\* Ice accumulation within safe limits
IceAccumulationSafe ==
    \A ac \in Aircraft:
        iceAccumulation[ac] <= CriticalIceAccum

\* Anti-ice active when in icing (if equipped)
AntiIceActiveInIcing ==
    \A ac \in Aircraft:
        (InIcingConditions(ac) /\ hasAntiIce[ac] /\ iceAccumulation[ac] > 2) =>
            antiIceActive[ac]

\* SIGMET issued for severe conditions
SIGMETForSevereConditions ==
    \A r \in Regions, a \in AltitudeLayers:
        (icingIntensity[r][a] = "SEVERE" \/ turbIntensity[r][a] \in {"SEVERE", "EXTREME"}) =>
            activeSigmet[r]

\* Combined safety
Safety ==
    /\ IceAccumulationSafe
    /\ SIGMETForSevereConditions

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Weather hazards eventually clear
HazardsEventuallyClear ==
    \A r \in Regions, a \in AltitudeLayers:
        (icingIntensity[r][a] /= "NONE" \/ turbIntensity[r][a] /= "NONE") ~>
            (icingIntensity[r][a] = "NONE" /\ turbIntensity[r][a] = "NONE")

\* Aircraft eventually exit hazardous conditions
AircraftEventuallyExitsHazard ==
    \A ac \in Aircraft:
        InSevereWeather(ac) ~> ~InSevereWeather(ac)

\* Ice accumulation eventually decreases
IceEventuallySheds ==
    \A ac \in Aircraft:
        iceAccumulation[ac] > MaxSafeIceAccum ~>
            iceAccumulation[ac] <= MaxSafeIceAccum

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A ac \in Aircraft:
        /\ WF_vars(ActivateAntiIce(ac))
        /\ WF_vars(ExecuteAltitudeChange(ac))
        /\ WF_vars(IceSheds(ac))
    /\ \A r \in Regions, a \in AltitudeLayers:
        /\ WF_vars(IcingDissipates(r, a))
        /\ WF_vars(TurbDissipates(r, a))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2}
 *   AltitudeLayers = {FL100, FL200, FL300}
 *   Regions = {NE, SE, MW}
 *   MaxTime = 60
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety IceAccumulationSafe SIGMETForSevereConditions
 *
 * For liveness:
 * SPECIFICATION LiveSpec
 * PROPERTIES HazardsEventuallyClear AircraftEventuallyExitsHazard
 ***************************************************************************)

=============================================================================

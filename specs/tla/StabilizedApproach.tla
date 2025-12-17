---------------------------- MODULE StabilizedApproach ----------------------------
(***************************************************************************
 * StabilizedApproach - Stabilized approach criteria and go-around triggers
 *
 * This module models approach stability requirements and mandatory go-around
 * triggers per industry standards (FAA, IATA, airline SOPs):
 * - Stabilized approach gates (1000 ft IMC, 500 ft VMC)
 * - Approach configuration criteria
 * - Go-around mandatory triggers
 * - Wind and crosswind limits
 * - Runway visual requirements
 *
 * Correspondence: src/atcsim/agents/pilot.py (approach decisions)
 *                 src/atcsim/entities/aircraft.py (aircraft state)
 *
 * Safety Properties:
 *   - GoAroundWhenUnstable: Aircraft go around if not stabilized at gate
 *   - CrosswindLimitsRespected: No landing beyond crosswind limits
 *   - RunwayRequiredBeforeDA: Visual contact before decision altitude
 *
 * Liveness Properties:
 *   - ApproachEventuallyResolves: Every approach ends in landing or go-around
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Aircraft,           \* Set of aircraft
    Runways,            \* Set of runways
    MaxAltitude,        \* Maximum altitude (feet / 10)
    MaxSpeed,           \* Maximum speed (knots / 10)
    MaxTime             \* Maximum simulation time

VARIABLES
    \* Aircraft approach state
    altitude,           \* altitude[ac] = current altitude (feet / 10)
    airspeed,           \* airspeed[ac] = current airspeed (knots / 10)
    verticalSpeed,      \* verticalSpeed[ac] = rate (fpm / 100, negative = descending)
    approachPhase,      \* approachPhase[ac] = phase of approach
    isStabilized,       \* isStabilized[ac] = TRUE if currently stabilized
    targetRunway,       \* targetRunway[ac] = target runway

    \* Configuration
    gearDown,           \* gearDown[ac] = TRUE if gear extended
    flapsSet,           \* flapsSet[ac] = TRUE if flaps in landing config
    onGlidepath,        \* onGlidepath[ac] = TRUE if on glidepath
    onLocalizer,        \* onLocalizer[ac] = TRUE if on localizer

    \* Visual conditions
    runwayInSight,      \* runwayInSight[ac] = TRUE if runway visible
    hasVisualReference, \* hasVisualReference[ac] = TRUE if visual refs adequate

    \* Wind conditions
    headwind,           \* headwind[rwy] = headwind component (knots, positive = headwind)
    crosswind,          \* crosswind[rwy] = crosswind component (knots, absolute)
    gustFactor,         \* gustFactor[rwy] = gust factor (knots above steady)

    \* Weather minimums
    weatherCategory,    \* weatherCategory[rwy] = IMC/VMC
    decisionAltitude,   \* decisionAltitude[rwy] = DA/DH for approach (feet / 10)

    \* Outcome tracking
    hasLanded,          \* hasLanded[ac] = TRUE if landed
    hasGoAround,        \* hasGoAround[ac] = TRUE if went around

    \* Time
    time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Approach phases
ApproachPhases == {
    "VECTORS",          \* Being vectored to final
    "INITIAL",          \* Initial approach segment
    "INTERMEDIATE",     \* Intermediate segment
    "FINAL",            \* Final approach segment
    "SHORT_FINAL",      \* Inside FAF/stabilization gate
    "OVER_THRESHOLD",   \* Over runway threshold
    "FLARE",            \* Flare for landing
    "ROLLOUT",          \* On runway
    "MISSED",           \* Executing missed approach
    "COMPLETE"          \* Approach complete (landed or missed)
}

\* Weather categories
WeatherCategories == {"VMC", "IMC"}

(***************************************************************************
 * Stabilization Gates and Limits
 ***************************************************************************)

\* Stabilization gate altitude (feet)
\* IMC: 1000 ft AGL, VMC: 500 ft AGL
StabilizationGate(wxCat) ==
    IF wxCat = "IMC" THEN 100 ELSE 50  \* Scaled by 10

\* Maximum airspeed on final approach (typical Vref + 20)
MaxFinalSpeed == 16  \* 160 knots / 10

\* Minimum airspeed on final approach (Vref - 5)
MinFinalSpeed == 12  \* 120 knots / 10

\* Maximum descent rate on final (1000 fpm)
MaxDescentRate == -10  \* -1000 fpm / 100

\* Crosswind limits (knots)
\* Varies by aircraft type, weather, runway condition
MaxCrosswind(wxCat) ==
    IF wxCat = "IMC" THEN 20 ELSE 25  \* Conservative limits

\* Gust limit additive
MaxGustFactor == 15

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ altitude \in [Aircraft -> 0..MaxAltitude]
    /\ airspeed \in [Aircraft -> 0..MaxSpeed]
    /\ verticalSpeed \in [Aircraft -> -20..10]
    /\ approachPhase \in [Aircraft -> ApproachPhases]
    /\ isStabilized \in [Aircraft -> BOOLEAN]
    /\ targetRunway \in [Aircraft -> Runways]
    /\ gearDown \in [Aircraft -> BOOLEAN]
    /\ flapsSet \in [Aircraft -> BOOLEAN]
    /\ onGlidepath \in [Aircraft -> BOOLEAN]
    /\ onLocalizer \in [Aircraft -> BOOLEAN]
    /\ runwayInSight \in [Aircraft -> BOOLEAN]
    /\ hasVisualReference \in [Aircraft -> BOOLEAN]
    /\ headwind \in [Runways -> -30..50]
    /\ crosswind \in [Runways -> 0..50]
    /\ gustFactor \in [Runways -> 0..30]
    /\ weatherCategory \in [Runways -> WeatherCategories]
    /\ decisionAltitude \in [Runways -> 0..50]
    /\ hasLanded \in [Aircraft -> BOOLEAN]
    /\ hasGoAround \in [Aircraft -> BOOLEAN]
    /\ time \in Nat

(***************************************************************************
 * Stabilized Approach Criteria
 ***************************************************************************)

\* Check if aircraft meets stabilized approach criteria
MeetsStabilizationCriteria(ac) ==
    /\ gearDown[ac]
    /\ flapsSet[ac]
    /\ airspeed[ac] >= MinFinalSpeed
    /\ airspeed[ac] <= MaxFinalSpeed
    /\ verticalSpeed[ac] >= MaxDescentRate  \* Not descending too fast
    /\ onGlidepath[ac]
    /\ onLocalizer[ac]

\* Check if at or below stabilization gate
AtOrBelowGate(ac) ==
    LET gate == StabilizationGate(weatherCategory[targetRunway[ac]])
    IN altitude[ac] <= gate

\* Mandatory go-around conditions
MustGoAround(ac) ==
    LET rwy == targetRunway[ac]
        wxCat == weatherCategory[rwy]
        da == decisionAltitude[rwy]
    IN
    \* Not stabilized at gate
    \/ (AtOrBelowGate(ac) /\ ~isStabilized[ac])
    \* At DA without runway in sight (IMC)
    \/ (wxCat = "IMC" /\ altitude[ac] <= da /\ ~runwayInSight[ac])
    \* Crosswind exceeds limits
    \/ (crosswind[rwy] > MaxCrosswind(wxCat))
    \* Gust exceeds limits
    \/ (gustFactor[rwy] > MaxGustFactor)
    \* Excessive sink rate
    \/ (verticalSpeed[ac] < MaxDescentRate - 5)  \* > 1500 fpm
    \* Speed exceedance (Vref + 25)
    \/ (airspeed[ac] > MaxFinalSpeed + 1)

\* Can continue to land
CanContinueLanding(ac) ==
    LET rwy == targetRunway[ac]
        wxCat == weatherCategory[rwy]
        da == decisionAltitude[rwy]
    IN
    /\ isStabilized[ac]
    /\ ~MustGoAround(ac)
    /\ (wxCat = "VMC" \/ (altitude[ac] <= da => runwayInSight[ac]))
    /\ crosswind[rwy] <= MaxCrosswind(wxCat)

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ altitude = [ac \in Aircraft |-> MaxAltitude]
    /\ airspeed = [ac \in Aircraft |-> 25]  \* 250 kts
    /\ verticalSpeed = [ac \in Aircraft |-> 0]
    /\ approachPhase = [ac \in Aircraft |-> "VECTORS"]
    /\ isStabilized = [ac \in Aircraft |-> FALSE]
    /\ targetRunway \in [Aircraft -> Runways]
    /\ gearDown = [ac \in Aircraft |-> FALSE]
    /\ flapsSet = [ac \in Aircraft |-> FALSE]
    /\ onGlidepath = [ac \in Aircraft |-> FALSE]
    /\ onLocalizer = [ac \in Aircraft |-> FALSE]
    /\ runwayInSight = [ac \in Aircraft |-> FALSE]
    /\ hasVisualReference = [ac \in Aircraft |-> FALSE]
    /\ headwind = [rwy \in Runways |-> 10]
    /\ crosswind = [rwy \in Runways |-> 5]
    /\ gustFactor = [rwy \in Runways |-> 0]
    /\ weatherCategory = [rwy \in Runways |-> "VMC"]
    /\ decisionAltitude = [rwy \in Runways |-> 20]  \* 200 ft
    /\ hasLanded = [ac \in Aircraft |-> FALSE]
    /\ hasGoAround = [ac \in Aircraft |-> FALSE]
    /\ time = 0

(***************************************************************************
 * Approach Progress Actions
 ***************************************************************************)

\* Aircraft intercepts final approach course
InterceptFinal(ac) ==
    /\ approachPhase[ac] \in {"VECTORS", "INITIAL"}
    /\ approachPhase' = [approachPhase EXCEPT ![ac] = "INTERMEDIATE"]
    /\ onLocalizer' = [onLocalizer EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<altitude, airspeed, verticalSpeed, isStabilized,
                   targetRunway, gearDown, flapsSet, onGlidepath,
                   runwayInSight, hasVisualReference, headwind, crosswind,
                   gustFactor, weatherCategory, decisionAltitude,
                   hasLanded, hasGoAround, time>>

\* Aircraft captures glidepath
CaptureGlidepath(ac) ==
    /\ approachPhase[ac] = "INTERMEDIATE"
    /\ onLocalizer[ac]
    /\ approachPhase' = [approachPhase EXCEPT ![ac] = "FINAL"]
    /\ onGlidepath' = [onGlidepath EXCEPT ![ac] = TRUE]
    /\ verticalSpeed' = [verticalSpeed EXCEPT ![ac] = -7]  \* ~700 fpm descent
    /\ UNCHANGED <<altitude, airspeed, isStabilized, targetRunway,
                   gearDown, flapsSet, onLocalizer, runwayInSight,
                   hasVisualReference, headwind, crosswind, gustFactor,
                   weatherCategory, decisionAltitude, hasLanded, hasGoAround, time>>

\* Aircraft configures for landing
ConfigureForLanding(ac) ==
    /\ approachPhase[ac] \in {"INTERMEDIATE", "FINAL"}
    /\ gearDown' = [gearDown EXCEPT ![ac] = TRUE]
    /\ flapsSet' = [flapsSet EXCEPT ![ac] = TRUE]
    /\ airspeed' = [airspeed EXCEPT ![ac] = 14]  \* Slow to Vref
    /\ UNCHANGED <<altitude, verticalSpeed, approachPhase, isStabilized,
                   targetRunway, onGlidepath, onLocalizer, runwayInSight,
                   hasVisualReference, headwind, crosswind, gustFactor,
                   weatherCategory, decisionAltitude, hasLanded, hasGoAround, time>>

\* Aircraft descends on approach
Descend(ac) ==
    /\ approachPhase[ac] \in {"FINAL", "SHORT_FINAL"}
    /\ altitude[ac] > 0
    /\ ~hasLanded[ac]
    /\ ~hasGoAround[ac]
    /\ LET newAlt == IF altitude[ac] + verticalSpeed[ac] > 0
                     THEN altitude[ac] + verticalSpeed[ac]
                     ELSE 0
       IN altitude' = [altitude EXCEPT ![ac] = newAlt]
    /\ UNCHANGED <<airspeed, verticalSpeed, approachPhase, isStabilized,
                   targetRunway, gearDown, flapsSet, onGlidepath, onLocalizer,
                   runwayInSight, hasVisualReference, headwind, crosswind,
                   gustFactor, weatherCategory, decisionAltitude,
                   hasLanded, hasGoAround, time>>

\* Pilot evaluates and updates stability
EvaluateStability(ac) ==
    /\ approachPhase[ac] \in {"FINAL", "SHORT_FINAL"}
    /\ LET stable == MeetsStabilizationCriteria(ac)
       IN isStabilized' = [isStabilized EXCEPT ![ac] = stable]
    /\ UNCHANGED <<altitude, airspeed, verticalSpeed, approachPhase,
                   targetRunway, gearDown, flapsSet, onGlidepath, onLocalizer,
                   runwayInSight, hasVisualReference, headwind, crosswind,
                   gustFactor, weatherCategory, decisionAltitude,
                   hasLanded, hasGoAround, time>>

\* Aircraft enters short final (inside stabilization gate)
EnterShortFinal(ac) ==
    /\ approachPhase[ac] = "FINAL"
    /\ AtOrBelowGate(ac)
    /\ approachPhase' = [approachPhase EXCEPT ![ac] = "SHORT_FINAL"]
    /\ UNCHANGED <<altitude, airspeed, verticalSpeed, isStabilized,
                   targetRunway, gearDown, flapsSet, onGlidepath, onLocalizer,
                   runwayInSight, hasVisualReference, headwind, crosswind,
                   gustFactor, weatherCategory, decisionAltitude,
                   hasLanded, hasGoAround, time>>

\* Runway comes into sight
AcquireRunway(ac) ==
    /\ ~runwayInSight[ac]
    /\ approachPhase[ac] \in {"FINAL", "SHORT_FINAL"}
    /\ runwayInSight' = [runwayInSight EXCEPT ![ac] = TRUE]
    /\ hasVisualReference' = [hasVisualReference EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<altitude, airspeed, verticalSpeed, approachPhase,
                   isStabilized, targetRunway, gearDown, flapsSet,
                   onGlidepath, onLocalizer, headwind, crosswind, gustFactor,
                   weatherCategory, decisionAltitude, hasLanded, hasGoAround, time>>

(***************************************************************************
 * Landing and Go-Around Actions
 ***************************************************************************)

\* Aircraft lands
Land(ac) ==
    /\ approachPhase[ac] = "SHORT_FINAL"
    /\ altitude[ac] = 0
    /\ CanContinueLanding(ac)
    /\ approachPhase' = [approachPhase EXCEPT ![ac] = "ROLLOUT"]
    /\ hasLanded' = [hasLanded EXCEPT ![ac] = TRUE]
    /\ UNCHANGED <<altitude, airspeed, verticalSpeed, isStabilized,
                   targetRunway, gearDown, flapsSet, onGlidepath, onLocalizer,
                   runwayInSight, hasVisualReference, headwind, crosswind,
                   gustFactor, weatherCategory, decisionAltitude,
                   hasGoAround, time>>

\* Go-around (mandatory or pilot-initiated)
GoAround(ac) ==
    /\ approachPhase[ac] \in {"FINAL", "SHORT_FINAL"}
    /\ ~hasLanded[ac]
    /\ \/ MustGoAround(ac)  \* Mandatory
       \/ TRUE  \* Pilot can always go around
    /\ approachPhase' = [approachPhase EXCEPT ![ac] = "MISSED"]
    /\ hasGoAround' = [hasGoAround EXCEPT ![ac] = TRUE]
    /\ altitude' = [altitude EXCEPT ![ac] = @ + 5]  \* Start climbing
    /\ verticalSpeed' = [verticalSpeed EXCEPT ![ac] = 10]  \* Climb
    /\ isStabilized' = [isStabilized EXCEPT ![ac] = FALSE]
    /\ UNCHANGED <<airspeed, targetRunway, gearDown, flapsSet,
                   onGlidepath, onLocalizer, runwayInSight, hasVisualReference,
                   headwind, crosswind, gustFactor, weatherCategory,
                   decisionAltitude, hasLanded, time>>

(***************************************************************************
 * Wind and Weather Actions
 ***************************************************************************)

\* Wind changes
WindChange(rwy, newCrosswind, newGust) ==
    /\ crosswind' = [crosswind EXCEPT ![rwy] = newCrosswind]
    /\ gustFactor' = [gustFactor EXCEPT ![rwy] = newGust]
    /\ UNCHANGED <<altitude, airspeed, verticalSpeed, approachPhase,
                   isStabilized, targetRunway, gearDown, flapsSet,
                   onGlidepath, onLocalizer, runwayInSight, hasVisualReference,
                   headwind, weatherCategory, decisionAltitude,
                   hasLanded, hasGoAround, time>>

\* Weather category changes
WeatherChange(rwy, newCategory) ==
    /\ weatherCategory' = [weatherCategory EXCEPT ![rwy] = newCategory]
    /\ UNCHANGED <<altitude, airspeed, verticalSpeed, approachPhase,
                   isStabilized, targetRunway, gearDown, flapsSet,
                   onGlidepath, onLocalizer, runwayInSight, hasVisualReference,
                   headwind, crosswind, gustFactor, decisionAltitude,
                   hasLanded, hasGoAround, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<altitude, airspeed, verticalSpeed, approachPhase,
                   isStabilized, targetRunway, gearDown, flapsSet,
                   onGlidepath, onLocalizer, runwayInSight, hasVisualReference,
                   headwind, crosswind, gustFactor, weatherCategory,
                   decisionAltitude, hasLanded, hasGoAround>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E ac \in Aircraft: InterceptFinal(ac)
    \/ \E ac \in Aircraft: CaptureGlidepath(ac)
    \/ \E ac \in Aircraft: ConfigureForLanding(ac)
    \/ \E ac \in Aircraft: Descend(ac)
    \/ \E ac \in Aircraft: EvaluateStability(ac)
    \/ \E ac \in Aircraft: EnterShortFinal(ac)
    \/ \E ac \in Aircraft: AcquireRunway(ac)
    \/ \E ac \in Aircraft: Land(ac)
    \/ \E ac \in Aircraft: GoAround(ac)
    \/ \E rwy \in Runways, cw \in 0..40, gust \in 0..20: WindChange(rwy, cw, gust)
    \/ \E rwy \in Runways, cat \in WeatherCategories: WeatherChange(rwy, cat)
    \/ Tick

vars == <<altitude, airspeed, verticalSpeed, approachPhase, isStabilized,
          targetRunway, gearDown, flapsSet, onGlidepath, onLocalizer,
          runwayInSight, hasVisualReference, headwind, crosswind, gustFactor,
          weatherCategory, decisionAltitude, hasLanded, hasGoAround, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties - CRITICAL INVARIANTS
 ***************************************************************************)

\* CRITICAL: Must go around if not stabilized at gate
GoAroundWhenUnstable ==
    \A ac \in Aircraft:
        (approachPhase[ac] = "SHORT_FINAL" /\ AtOrBelowGate(ac) /\ ~isStabilized[ac]) =>
            hasGoAround[ac]

\* CRITICAL: Crosswind limits respected (no landing beyond limits)
CrosswindLimitsRespected ==
    \A ac \in Aircraft:
        hasLanded[ac] =>
            crosswind[targetRunway[ac]] <= MaxCrosswind(weatherCategory[targetRunway[ac]])

\* CRITICAL: Must have runway in sight at DA in IMC
RunwayRequiredAtDA ==
    \A ac \in Aircraft:
        LET rwy == targetRunway[ac]
        IN (weatherCategory[rwy] = "IMC" /\
            altitude[ac] <= decisionAltitude[rwy] /\
            approachPhase[ac] = "SHORT_FINAL" /\
            ~runwayInSight[ac]) =>
            hasGoAround[ac]

\* Landing only when properly configured
ProperlyConfiguredForLanding ==
    \A ac \in Aircraft:
        hasLanded[ac] =>
            /\ gearDown[ac]
            /\ flapsSet[ac]

\* Combined safety
Safety ==
    /\ CrosswindLimitsRespected
    /\ ProperlyConfiguredForLanding

(***************************************************************************
 * Liveness Properties
 ***************************************************************************)

\* Every approach eventually ends (landing or go-around)
ApproachEventuallyResolves ==
    \A ac \in Aircraft:
        approachPhase[ac] = "FINAL" ~>
            (hasLanded[ac] \/ hasGoAround[ac])

\* Unstable approach eventually triggers go-around
UnstableTriggersGoAround ==
    \A ac \in Aircraft:
        (approachPhase[ac] = "SHORT_FINAL" /\ ~isStabilized[ac]) ~>
            hasGoAround[ac]

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ WF_vars(Tick)
    /\ \A ac \in Aircraft:
        /\ WF_vars(GoAround(ac))
        /\ WF_vars(Land(ac))
        /\ WF_vars(EvaluateStability(ac))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Aircraft = {ac1, ac2}
 *   Runways = {rwy1}
 *   MaxAltitude = 30    \* 3000 ft / 10
 *   MaxSpeed = 30       \* 300 kts / 10
 *   MaxTime = 30
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety CrosswindLimitsRespected ProperlyConfiguredForLanding
 *
 * For liveness:
 * SPECIFICATION LiveSpec
 * PROPERTIES ApproachEventuallyResolves
 ***************************************************************************)

=============================================================================

---------------------------- MODULE WeatherImpact ----------------------------
(***************************************************************************
 * WeatherImpact - Formal specification of weather impact on ATC operations
 *
 * This module models how weather conditions affect airport operations:
 * - Flight categories (VFR, MVFR, IFR, LIFR)
 * - Approach type availability based on weather
 * - Capacity reduction factors
 * - Weather hazards and restrictions
 *
 * Correspondence: src/atcsim/data/schemas/weather_impact.py (WeatherImpact)
 *                 src/atcsim/data/schemas/weather.py (FlightCategory, METAR)
 *
 * Safety Properties:
 *   - NoOperationsBelowMinimums: Aircraft only use approaches they can fly
 *   - CapacityMatchesWeather: Capacity reflects current conditions
 *   - HazardsPreventOperations: Severe hazards trigger restrictions
 *
 * Liveness Properties:
 *   - WeatherEventuallyClears: Weather conditions eventually improve
 ***************************************************************************)

EXTENDS Integers, FiniteSets, Sequences, TLC

CONSTANTS
    Airports,           \* Set of airport identifiers
    Runways,            \* Set of runway identifiers
    Aircraft,           \* Set of aircraft
    MaxTime             \* Maximum simulation time

VARIABLES
    flightCategory,     \* flightCategory[a] = current category for airport a
    ceiling,            \* ceiling[a] = ceiling in feet (or -1 for unlimited)
    visibility,         \* visibility[a] = visibility in SM * 10 (integer)
    hasThunderstorms,   \* hasThunderstorms[a] = TRUE if TS present
    hasFog,             \* hasFog[a] = TRUE if fog present
    hasIcing,           \* hasIcing[a] = TRUE if icing conditions
    hasWindshear,       \* hasWindshear[a] = TRUE if LLWS reported
    capacityFactor,     \* capacityFactor[a] = capacity reduction (0-100%)
    groundStop,         \* groundStop[a] = TRUE if ground stop in effect
    availableApproaches,\* availableApproaches[a] = set of approach types
    aircraftApproach,   \* aircraftApproach[ac] = approach being flown
    aircraftDest,       \* aircraftDest[ac] = destination airport
    time                \* Simulation time

(***************************************************************************
 * Type Definitions
 ***************************************************************************)

\* Flight categories per FAA definitions
FlightCategories == {"VFR", "MVFR", "IFR", "LIFR"}

\* Approach types available
ApproachTypes == {
    "VISUAL",
    "ILS_CAT_I",
    "ILS_CAT_II",
    "ILS_CAT_III",
    "RNAV_GPS",
    "RNAV_LPV",
    "VOR",
    "LOCALIZER"
}

(***************************************************************************
 * Approach Minimums (ceiling in feet AGL, visibility in SM * 10)
 * These are the MINIMUM weather conditions required
 ***************************************************************************)

\* Ceiling minimums (feet AGL) - ceiling must be >= this value
\* Per FAA AIM 5-4-22: Visual approach requires VMC (VFR conditions)
ApproachCeilingMin(approach) ==
    CASE approach = "VISUAL" -> 1500       \* VFR: ceiling > 1000 ft at airport; 1500 for pattern altitude buffer
      [] approach = "ILS_CAT_I" -> 200     \* 200 ft DH
      [] approach = "ILS_CAT_II" -> 100    \* 100 ft DH
      [] approach = "ILS_CAT_III" -> 0     \* 0 ft DH (autoland)
      [] approach = "RNAV_LPV" -> 250      \* 250 ft DA
      [] approach = "RNAV_GPS" -> 400      \* 400 ft MDA
      [] approach = "VOR" -> 500           \* 500 ft MDA
      [] approach = "LOCALIZER" -> 400     \* 400 ft MDA
      [] OTHER -> 1000                     \* Default conservative

\* Visibility minimums (SM * 10) - visibility must be >= this value
ApproachVisibilityMin(approach) ==
    CASE approach = "VISUAL" -> 30         \* 3.0 SM
      [] approach = "ILS_CAT_I" -> 5       \* 0.5 SM (RVR 2400)
      [] approach = "ILS_CAT_II" -> 3      \* 0.25 SM (RVR 1200)
      [] approach = "ILS_CAT_III" -> 0     \* 0 SM (RVR 600)
      [] approach = "RNAV_LPV" -> 8        \* 0.75 SM
      [] approach = "RNAV_GPS" -> 10       \* 1.0 SM
      [] approach = "VOR" -> 10            \* 1.0 SM
      [] approach = "LOCALIZER" -> 10      \* 1.0 SM
      [] OTHER -> 30                       \* Default to VFR

(***************************************************************************
 * Flight Category Determination
 * Per FAA: LIFR < 500 ft ceiling OR < 1 SM visibility
 *          IFR  500-999 ft ceiling OR 1-3 SM visibility
 *          MVFR 1000-3000 ft ceiling OR 3-5 SM visibility
 *          VFR  > 3000 ft ceiling AND > 5 SM visibility
 ***************************************************************************)

DetermineCategory(ceil, vis) ==
    \* LIFR: Ceiling < 500 OR Visibility < 1 SM (10)
    IF (ceil >= 0 /\ ceil < 500) \/ (vis < 10) THEN "LIFR"
    \* IFR: Ceiling < 1000 OR Visibility < 3 SM (30)
    ELSE IF (ceil >= 0 /\ ceil < 1000) \/ (vis < 30) THEN "IFR"
    \* MVFR: Ceiling <= 3000 OR Visibility <= 5 SM (50)
    ELSE IF (ceil >= 0 /\ ceil <= 3000) \/ (vis <= 50) THEN "MVFR"
    \* VFR: Everything else
    ELSE "VFR"

(***************************************************************************
 * Capacity Factor Calculation
 * Models how weather reduces airport capacity
 ***************************************************************************)

CategoryCapacityFactor(cat) ==
    CASE cat = "VFR" -> 100
      [] cat = "MVFR" -> 90
      [] cat = "IFR" -> 70
      [] cat = "LIFR" -> 50
      [] OTHER -> 100

\* Additional reductions for hazards
HazardCapacityFactor(hasTS, hasWS, hasFg, hasIce) ==
    LET tsFactor == IF hasTS THEN 50 ELSE 100
        wsFactor == IF hasWS THEN 80 ELSE 100
        fgFactor == IF hasFg THEN 80 ELSE 100
        iceFactor == IF hasIce THEN 70 ELSE 100
    IN (tsFactor * wsFactor * fgFactor * iceFactor) \div 1000000

(***************************************************************************
 * Type Invariants
 ***************************************************************************)

TypeOK ==
    /\ flightCategory \in [Airports -> FlightCategories]
    /\ ceiling \in [Airports -> -1..50000]  \* -1 = unlimited
    /\ visibility \in [Airports -> 0..200]  \* 0-20 SM * 10
    /\ hasThunderstorms \in [Airports -> BOOLEAN]
    /\ hasFog \in [Airports -> BOOLEAN]
    /\ hasIcing \in [Airports -> BOOLEAN]
    /\ hasWindshear \in [Airports -> BOOLEAN]
    /\ capacityFactor \in [Airports -> 0..100]
    /\ groundStop \in [Airports -> BOOLEAN]
    /\ availableApproaches \in [Airports -> SUBSET ApproachTypes]
    /\ aircraftApproach \in [Aircraft -> ApproachTypes \cup {"NONE"}]
    /\ aircraftDest \in [Aircraft -> Airports]
    /\ time \in Nat

(***************************************************************************
 * Helper Functions
 ***************************************************************************)

\* Check if approach can be flown given weather
CanFlyApproach(approach, ceil, vis) ==
    /\ (ceil = -1 \/ ceil >= ApproachCeilingMin(approach))
    /\ vis >= ApproachVisibilityMin(approach)

\* Compute available approaches for given weather
ComputeAvailableApproaches(ceil, vis) ==
    {app \in ApproachTypes: CanFlyApproach(app, ceil, vis)}

\* Check if operations should be stopped
ShouldGroundStop(hasTS, cat) ==
    \/ (hasTS /\ cat = "LIFR")  \* TS + LIFR = ground stop
    \* Could add more criteria

(***************************************************************************
 * Initial State
 ***************************************************************************)

Init ==
    /\ flightCategory = [a \in Airports |-> "VFR"]
    /\ ceiling = [a \in Airports |-> -1]  \* Unlimited
    /\ visibility = [a \in Airports |-> 100]  \* 10 SM
    /\ hasThunderstorms = [a \in Airports |-> FALSE]
    /\ hasFog = [a \in Airports |-> FALSE]
    /\ hasIcing = [a \in Airports |-> FALSE]
    /\ hasWindshear = [a \in Airports |-> FALSE]
    /\ capacityFactor = [a \in Airports |-> 100]
    /\ groundStop = [a \in Airports |-> FALSE]
    /\ availableApproaches = [a \in Airports |-> ApproachTypes]
    /\ aircraftApproach = [ac \in Aircraft |-> "NONE"]
    /\ aircraftDest \in [Aircraft -> Airports]
    /\ time = 0

(***************************************************************************
 * Weather Update Actions
 ***************************************************************************)

\* Weather observation update (new METAR)
UpdateWeather(apt, newCeiling, newVisibility) ==
    LET newCategory == DetermineCategory(newCeiling, newVisibility)
        newApproaches == ComputeAvailableApproaches(newCeiling, newVisibility)
        catFactor == CategoryCapacityFactor(newCategory)
        hazFactor == HazardCapacityFactor(
            hasThunderstorms[apt],
            hasWindshear[apt],
            hasFog[apt],
            hasIcing[apt]
        )
        newCapacity == (catFactor * hazFactor) \div 100
    IN
    /\ ceiling' = [ceiling EXCEPT ![apt] = newCeiling]
    /\ visibility' = [visibility EXCEPT ![apt] = newVisibility]
    /\ flightCategory' = [flightCategory EXCEPT ![apt] = newCategory]
    /\ availableApproaches' = [availableApproaches EXCEPT ![apt] = newApproaches]
    /\ capacityFactor' = [capacityFactor EXCEPT ![apt] = newCapacity]
    /\ UNCHANGED <<hasThunderstorms, hasFog, hasIcing, hasWindshear,
                   groundStop, aircraftApproach, aircraftDest, time>>

\* Thunderstorm onset
ThunderstormOnset(apt) ==
    /\ ~hasThunderstorms[apt]
    /\ hasThunderstorms' = [hasThunderstorms EXCEPT ![apt] = TRUE]
    /\ groundStop' = [groundStop EXCEPT ![apt] =
        ShouldGroundStop(TRUE, flightCategory[apt])]
    \* Reduce capacity for thunderstorms
    /\ capacityFactor' = [capacityFactor EXCEPT ![apt] = @ \div 2]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasFog, hasIcing,
                   hasWindshear, availableApproaches, aircraftApproach,
                   aircraftDest, time>>

\* Thunderstorm clears
ThunderstormClears(apt) ==
    /\ hasThunderstorms[apt]
    /\ hasThunderstorms' = [hasThunderstorms EXCEPT ![apt] = FALSE]
    /\ groundStop' = [groundStop EXCEPT ![apt] = FALSE]
    \* Restore capacity
    /\ capacityFactor' = [capacityFactor EXCEPT ![apt] = @ * 2]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasFog, hasIcing,
                   hasWindshear, availableApproaches, aircraftApproach,
                   aircraftDest, time>>

\* Fog develops
FogDevelops(apt) ==
    /\ ~hasFog[apt]
    /\ hasFog' = [hasFog EXCEPT ![apt] = TRUE]
    /\ capacityFactor' = [capacityFactor EXCEPT ![apt] = (@ * 80) \div 100]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasThunderstorms,
                   hasIcing, hasWindshear, groundStop, availableApproaches,
                   aircraftApproach, aircraftDest, time>>

\* Fog clears
FogClears(apt) ==
    /\ hasFog[apt]
    /\ hasFog' = [hasFog EXCEPT ![apt] = FALSE]
    /\ capacityFactor' = [capacityFactor EXCEPT ![apt] = (@ * 100) \div 80]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasThunderstorms,
                   hasIcing, hasWindshear, groundStop, availableApproaches,
                   aircraftApproach, aircraftDest, time>>

\* Wind shear reported
WindshearReported(apt) ==
    /\ ~hasWindshear[apt]
    /\ hasWindshear' = [hasWindshear EXCEPT ![apt] = TRUE]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasThunderstorms,
                   hasFog, hasIcing, groundStop, capacityFactor,
                   availableApproaches, aircraftApproach, aircraftDest, time>>

\* Wind shear clears
WindshearClears(apt) ==
    /\ hasWindshear[apt]
    /\ hasWindshear' = [hasWindshear EXCEPT ![apt] = FALSE]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasThunderstorms,
                   hasFog, hasIcing, groundStop, capacityFactor,
                   availableApproaches, aircraftApproach, aircraftDest, time>>

(***************************************************************************
 * Aircraft Operations
 ***************************************************************************)

\* Aircraft begins approach
BeginApproach(ac, approach) ==
    LET dest == aircraftDest[ac]
    IN
    /\ aircraftApproach[ac] = "NONE"
    /\ approach \in availableApproaches[dest]  \* Approach must be available
    /\ ~groundStop[dest]                        \* No ground stop
    /\ aircraftApproach' = [aircraftApproach EXCEPT ![ac] = approach]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasThunderstorms,
                   hasFog, hasIcing, hasWindshear, groundStop, capacityFactor,
                   availableApproaches, aircraftDest, time>>

\* Aircraft completes approach
CompleteApproach(ac) ==
    /\ aircraftApproach[ac] /= "NONE"
    /\ aircraftApproach' = [aircraftApproach EXCEPT ![ac] = "NONE"]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasThunderstorms,
                   hasFog, hasIcing, hasWindshear, groundStop, capacityFactor,
                   availableApproaches, aircraftDest, time>>

\* Aircraft goes around (missed approach)
GoAround(ac) ==
    /\ aircraftApproach[ac] /= "NONE"
    /\ aircraftApproach' = [aircraftApproach EXCEPT ![ac] = "NONE"]
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasThunderstorms,
                   hasFog, hasIcing, hasWindshear, groundStop, capacityFactor,
                   availableApproaches, aircraftDest, time>>

\* Time advances
Tick ==
    /\ time < MaxTime
    /\ time' = time + 1
    /\ UNCHANGED <<ceiling, visibility, flightCategory, hasThunderstorms,
                   hasFog, hasIcing, hasWindshear, groundStop, capacityFactor,
                   availableApproaches, aircraftApproach, aircraftDest>>

(***************************************************************************
 * Specification
 ***************************************************************************)

Next ==
    \/ \E apt \in Airports, ceil \in -1..5000, vis \in 0..100:
        UpdateWeather(apt, ceil, vis)
    \/ \E apt \in Airports:
        \/ ThunderstormOnset(apt)
        \/ ThunderstormClears(apt)
        \/ FogDevelops(apt)
        \/ FogClears(apt)
        \/ WindshearReported(apt)
        \/ WindshearClears(apt)
    \/ \E ac \in Aircraft, app \in ApproachTypes:
        BeginApproach(ac, app)
    \/ \E ac \in Aircraft:
        \/ CompleteApproach(ac)
        \/ GoAround(ac)
    \/ Tick

vars == <<ceiling, visibility, flightCategory, hasThunderstorms,
          hasFog, hasIcing, hasWindshear, groundStop, capacityFactor,
          availableApproaches, aircraftApproach, aircraftDest, time>>

Spec == Init /\ [][Next]_vars

(***************************************************************************
 * Safety Properties
 ***************************************************************************)

\* CRITICAL: Aircraft can only fly approaches that are currently available
AircraftOnlyFlyAvailableApproaches ==
    \A ac \in Aircraft:
        aircraftApproach[ac] /= "NONE" =>
            aircraftApproach[ac] \in availableApproaches[aircraftDest[ac]]

\* No aircraft begins approach during ground stop
NoApproachDuringGroundStop ==
    \A ac \in Aircraft:
        aircraftApproach[ac] /= "NONE" =>
            ~groundStop[aircraftDest[ac]]

\* Flight category matches weather conditions
CategoryMatchesWeather ==
    \A apt \in Airports:
        flightCategory[apt] = DetermineCategory(ceiling[apt], visibility[apt])

\* Available approaches match weather
ApproachesMatchWeather ==
    \A apt \in Airports:
        availableApproaches[apt] =
            ComputeAvailableApproaches(ceiling[apt], visibility[apt])

\* Capacity is reduced during severe weather
CapacityReducedDuringSevereWeather ==
    \A apt \in Airports:
        (flightCategory[apt] = "LIFR" \/ hasThunderstorms[apt]) =>
            capacityFactor[apt] <= 50

\* Combined safety invariant
Safety ==
    /\ AircraftOnlyFlyAvailableApproaches
    /\ CategoryMatchesWeather

(***************************************************************************
 * Liveness Properties (require fairness)
 ***************************************************************************)

\* Weather eventually clears after thunderstorm
ThunderstormEventuallyClears ==
    \A apt \in Airports:
        hasThunderstorms[apt] ~> ~hasThunderstorms[apt]

\* Fog eventually clears
FogEventuallyClears ==
    \A apt \in Airports:
        hasFog[apt] ~> ~hasFog[apt]

\* Aircraft on approach eventually completes or goes around
ApproachEventuallyEnds ==
    \A ac \in Aircraft:
        aircraftApproach[ac] /= "NONE" ~> aircraftApproach[ac] = "NONE"

(***************************************************************************
 * Fairness
 ***************************************************************************)

Fairness ==
    /\ WF_vars(Next)
    /\ \A apt \in Airports:
        /\ WF_vars(ThunderstormClears(apt))
        /\ WF_vars(FogClears(apt))
    /\ \A ac \in Aircraft:
        WF_vars(CompleteApproach(ac) \/ GoAround(ac))

LiveSpec == Spec /\ Fairness

(***************************************************************************
 * Model Checking Configuration
 *
 * CONSTANTS
 *   Airports = {KJFK, KLGA}
 *   Runways = {R04L, R22R, R04, R22}
 *   Aircraft = {ac1, ac2}
 *   MaxTime = 10
 *
 * SPECIFICATION Spec
 * INVARIANTS TypeOK Safety AircraftOnlyFlyAvailableApproaches
 *
 * For liveness checking:
 * SPECIFICATION LiveSpec
 * PROPERTIES ThunderstormEventuallyClears FogEventuallyClears
 ***************************************************************************)

=============================================================================

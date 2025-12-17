#!/bin/bash
# TLC Model Checker Runner for Air Traffic Simulator Specifications
#
# Usage:
#   ./run_tlc.sh                    # Run all specifications
#   ./run_tlc.sh HandoffProtocol    # Run specific specification
#   ./run_tlc.sh --help             # Show help
#
# Prerequisites:
#   - Java 11+ installed
#   - TLA+ tools jar downloaded (tla2tools.jar)
#
# Download TLA+ tools:
#   curl -L -o tla2tools.jar https://github.com/tlaplus/tlaplus/releases/latest/download/tla2tools.jar

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
TLA_DIR="$SCRIPT_DIR/tla"
RESULTS_DIR="$SCRIPT_DIR/results"

# TLA+ tools jar location (customize as needed)
TLA_JAR="${TLA_JAR:-$SCRIPT_DIR/tla2tools.jar}"

# Default options
WORKERS="${WORKERS:-4}"
MAX_STATES="${MAX_STATES:-1000000}"

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

usage() {
    echo "TLC Model Checker Runner for Air Traffic Simulator"
    echo ""
    echo "Usage: $0 [OPTIONS] [SPECIFICATION]"
    echo ""
    echo "Options:"
    echo "  -h, --help          Show this help message"
    echo "  -w, --workers N     Number of worker threads (default: 4)"
    echo "  -s, --states N      Maximum states to explore (default: 1000000)"
    echo "  -j, --jar PATH      Path to tla2tools.jar"
    echo "  -l, --list          List available specifications"
    echo "  -v, --verbose       Verbose output"
    echo ""
    echo "Specifications:"
    echo "  AircraftStateMachine   Flight phase transitions"
    echo "  AirportOperations      Capacity and runway management"
    echo "  CrewScheduling         Part 117 crew fatigue rules"
    echo "  FuelAndAlternates      Fuel state and diversion"
    echo "  HandoffProtocol        Controller handoff protocol"
    echo "  HoldingPatterns        Holding stack management"
    echo "  IcingAndTurbulence     Weather hazard modeling"
    echo "  NOTAMSystem            NOTAM lifecycle"
    echo "  RadioProtocol          Radio communication discipline"
    echo "  RunwaySafety           Runway incursion prevention"
    echo "  SeparationRules        FAA 7110.65 separation"
    echo "  SequencingAndSpacing   MIT, speed control, sequencing"
    echo "  StabilizedApproach     Stabilized approach criteria"
    echo "  VisualSeparation       Visual separation procedures"
    echo "  WeatherImpact          Weather effects on operations"
    echo ""
    echo "Examples:"
    echo "  $0                     # Run all specifications"
    echo "  $0 HandoffProtocol     # Run single specification"
    echo "  $0 -w 8 -s 5000000     # Run with 8 workers, 5M states max"
}

list_specs() {
    echo "Available TLA+ Specifications:"
    echo ""
    for spec in "$TLA_DIR"/*.tla; do
        name=$(basename "$spec" .tla)
        cfg="$TLA_DIR/$name.cfg"
        if [ -f "$cfg" ]; then
            status="${GREEN}[cfg]${NC}"
        else
            status="${YELLOW}[no cfg]${NC}"
        fi
        echo -e "  $name $status"
    done
}

check_prerequisites() {
    if ! command -v java &> /dev/null; then
        echo -e "${RED}Error: Java not found. Please install Java 11+.${NC}"
        exit 1
    fi

    if [ ! -f "$TLA_JAR" ]; then
        echo -e "${YELLOW}Warning: tla2tools.jar not found at $TLA_JAR${NC}"
        echo ""
        echo "Download it with:"
        echo "  curl -L -o $TLA_JAR https://github.com/tlaplus/tlaplus/releases/latest/download/tla2tools.jar"
        echo ""
        exit 1
    fi
}

run_tlc() {
    local spec_name="$1"
    local tla_file="$TLA_DIR/$spec_name.tla"
    local cfg_file="$TLA_DIR/$spec_name.cfg"
    local result_dir="$RESULTS_DIR/$spec_name"

    if [ ! -f "$tla_file" ]; then
        echo -e "${RED}Error: Specification $spec_name.tla not found${NC}"
        return 1
    fi

    if [ ! -f "$cfg_file" ]; then
        echo -e "${YELLOW}Warning: No configuration file for $spec_name, using defaults${NC}"
    fi

    mkdir -p "$result_dir"

    echo -e "${BLUE}Running TLC on $spec_name...${NC}"
    echo "  Workers: $WORKERS"
    echo "  Max states: $MAX_STATES"
    echo ""

    local start_time=$(date +%s)

    java -XX:+UseParallelGC \
         -Xmx4g \
         -jar "$TLA_JAR" \
         -workers "$WORKERS" \
         -maxSetSize "$MAX_STATES" \
         -config "$cfg_file" \
         -metadir "$result_dir" \
         "$tla_file" 2>&1 | tee "$result_dir/output.log"

    local exit_code=${PIPESTATUS[0]}
    local end_time=$(date +%s)
    local duration=$((end_time - start_time))

    echo ""
    if [ $exit_code -eq 0 ]; then
        echo -e "${GREEN}$spec_name: PASSED${NC} (${duration}s)"
    else
        echo -e "${RED}$spec_name: FAILED${NC} (exit code: $exit_code)"
    fi

    return $exit_code
}

run_all() {
    local passed=0
    local failed=0
    local total=0

    echo "=============================================="
    echo "Running all TLA+ specifications"
    echo "=============================================="
    echo ""

    for spec in "$TLA_DIR"/*.tla; do
        name=$(basename "$spec" .tla)
        cfg="$TLA_DIR/$name.cfg"

        if [ -f "$cfg" ]; then
            ((total++))
            if run_tlc "$name"; then
                ((passed++))
            else
                ((failed++))
            fi
            echo ""
            echo "----------------------------------------------"
            echo ""
        fi
    done

    echo ""
    echo "=============================================="
    echo "Summary: $passed passed, $failed failed (of $total)"
    echo "=============================================="

    [ $failed -eq 0 ]
}

# Parse arguments
VERBOSE=false
SPEC=""

while [[ $# -gt 0 ]]; do
    case $1 in
        -h|--help)
            usage
            exit 0
            ;;
        -l|--list)
            list_specs
            exit 0
            ;;
        -w|--workers)
            WORKERS="$2"
            shift 2
            ;;
        -s|--states)
            MAX_STATES="$2"
            shift 2
            ;;
        -j|--jar)
            TLA_JAR="$2"
            shift 2
            ;;
        -v|--verbose)
            VERBOSE=true
            shift
            ;;
        *)
            SPEC="$1"
            shift
            ;;
    esac
done

# Main execution
check_prerequisites

mkdir -p "$RESULTS_DIR"

if [ -n "$SPEC" ]; then
    run_tlc "$SPEC"
else
    run_all
fi

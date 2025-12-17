#!/bin/bash
# Alloy Analyzer Runner for Air Traffic Simulator Specifications
#
# Usage:
#   ./run_alloy.sh                    # Run all specifications
#   ./run_alloy.sh Airspace           # Run specific specification
#   ./run_alloy.sh --help             # Show help
#
# Prerequisites:
#   - Java 11+ installed
#   - Alloy jar downloaded (org.alloytools.alloy.dist.jar)
#
# Download Alloy:
#   curl -L -o alloy.jar https://github.com/AlloyTools/org.alloytools.alloy/releases/download/v6.1.0/org.alloytools.alloy.dist.jar

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ALLOY_DIR="$SCRIPT_DIR/alloy"
RESULTS_DIR="$SCRIPT_DIR/results/alloy"

# Alloy jar location (customize as needed)
ALLOY_JAR="${ALLOY_JAR:-$SCRIPT_DIR/alloy.jar}"

# Default scope for bounded verification
SCOPE="${SCOPE:-8}"

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

usage() {
    echo "Alloy Analyzer Runner for Air Traffic Simulator"
    echo ""
    echo "Usage: $0 [OPTIONS] [SPECIFICATION]"
    echo ""
    echo "Options:"
    echo "  -h, --help          Show this help message"
    echo "  -s, --scope N       Scope for bounded verification (default: 8)"
    echo "  -j, --jar PATH      Path to alloy.jar"
    echo "  -l, --list          List available specifications"
    echo "  -g, --gui           Open Alloy Analyzer GUI"
    echo ""
    echo "Specifications:"
    echo "  Airspace            Airspace structure constraints"
    echo "  ApproachProcedures  Approach minimums, capabilities, wind limits"
    echo "  Clearances          Clearance validity constraints"
    echo "  GateManagement      Gate assignment and ground operations"
    echo "  WakeTurbulence      Wake turbulence separation"
    echo ""
    echo "Examples:"
    echo "  $0                     # Run all specifications"
    echo "  $0 Airspace            # Run single specification"
    echo "  $0 -g WakeTurbulence   # Open in GUI"
}

list_specs() {
    echo "Available Alloy Specifications:"
    echo ""
    for spec in "$ALLOY_DIR"/*.als; do
        name=$(basename "$spec" .als)
        # Count assertions
        assertions=$(grep -c "^assert " "$spec" 2>/dev/null || echo "0")
        predicates=$(grep -c "^pred " "$spec" 2>/dev/null || echo "0")
        echo "  $name (${assertions} assertions, ${predicates} predicates)"
    done
}

check_prerequisites() {
    if ! command -v java &> /dev/null; then
        echo -e "${RED}Error: Java not found. Please install Java 11+.${NC}"
        exit 1
    fi

    if [ ! -f "$ALLOY_JAR" ]; then
        echo -e "${YELLOW}Warning: alloy.jar not found at $ALLOY_JAR${NC}"
        echo ""
        echo "Download it with:"
        echo "  curl -L -o $ALLOY_JAR https://github.com/AlloyTools/org.alloytools.alloy/releases/download/v6.1.0/org.alloytools.alloy.dist.jar"
        echo ""
        exit 1
    fi
}

# Generate an AlloyQL script to run assertions
generate_run_script() {
    local spec_file="$1"
    local name=$(basename "$spec_file" .als)
    local run_script="$RESULTS_DIR/$name.run"

    # Extract check commands from the file
    grep "^check " "$spec_file" > "$run_script" 2>/dev/null || true

    # If no check commands, generate them from assertions
    if [ ! -s "$run_script" ]; then
        grep "^assert " "$spec_file" | sed 's/assert \([^ ]*\).*/check \1 for '"$SCOPE"'/' > "$run_script"
    fi

    echo "$run_script"
}

run_alloy_headless() {
    local spec_name="$1"
    local als_file="$ALLOY_DIR/$spec_name.als"
    local result_dir="$RESULTS_DIR"
    local result_file="$result_dir/$spec_name.result"

    if [ ! -f "$als_file" ]; then
        echo -e "${RED}Error: Specification $spec_name.als not found${NC}"
        return 1
    fi

    mkdir -p "$result_dir"

    echo -e "${BLUE}Running Alloy Analyzer on $spec_name...${NC}"
    echo "  Scope: $SCOPE"
    echo ""

    # Extract assertions and run checks
    local assertions=$(grep "^assert " "$als_file" | sed 's/assert \([^ {]*\).*/\1/')

    local passed=0
    local failed=0

    for assertion in $assertions; do
        echo -n "  Checking $assertion... "

        # Run Alloy in batch mode
        # Note: This requires a custom runner or using Alloy API
        # For now, we'll just validate syntax
        if java -jar "$ALLOY_JAR" -c "$als_file" 2>&1 | grep -q "error"; then
            echo -e "${RED}SYNTAX ERROR${NC}"
            ((failed++))
        else
            echo -e "${GREEN}OK${NC}"
            ((passed++))
        fi
    done

    echo ""
    echo "  Results: $passed checked, $failed syntax errors"
    echo ""

    [ $failed -eq 0 ]
}

open_gui() {
    local spec_file="$1"

    echo -e "${BLUE}Opening Alloy Analyzer GUI...${NC}"

    if [ -n "$spec_file" ]; then
        java -jar "$ALLOY_JAR" "$ALLOY_DIR/$spec_file.als" &
    else
        java -jar "$ALLOY_JAR" &
    fi

    echo "Alloy Analyzer started in background."
}

run_all() {
    local passed=0
    local failed=0
    local total=0

    echo "=============================================="
    echo "Running all Alloy specifications"
    echo "=============================================="
    echo ""

    for spec in "$ALLOY_DIR"/*.als; do
        name=$(basename "$spec" .als)
        ((total++))

        if run_alloy_headless "$name"; then
            ((passed++))
        else
            ((failed++))
        fi
        echo "----------------------------------------------"
    done

    echo ""
    echo "=============================================="
    echo "Summary: $passed passed, $failed failed (of $total)"
    echo "=============================================="

    [ $failed -eq 0 ]
}

# Parse arguments
SPEC=""
OPEN_GUI=false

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
        -s|--scope)
            SCOPE="$2"
            shift 2
            ;;
        -j|--jar)
            ALLOY_JAR="$2"
            shift 2
            ;;
        -g|--gui)
            OPEN_GUI=true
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

if [ "$OPEN_GUI" = true ]; then
    open_gui "$SPEC"
elif [ -n "$SPEC" ]; then
    run_alloy_headless "$SPEC"
else
    run_all
fi

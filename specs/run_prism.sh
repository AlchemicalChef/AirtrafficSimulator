#!/bin/bash
# =============================================================================
# PRISM Model Checker Runner for Air Traffic Simulator
#
# Usage:
#   ./run_prism.sh                      # Run all models
#   ./run_prism.sh tcas_performance     # Run specific model
#   ./run_prism.sh -l                   # List available models
#   ./run_prism.sh -p safety.pctl model # Check with specific properties
#   ./run_prism.sh --help               # Show help
#
# Environment:
#   PRISM_PATH  - Path to PRISM executable (default: prism)
#   PRISM_HEAP  - Java heap size (default: 4g)
#
# =============================================================================

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PRISM_DIR="$SCRIPT_DIR/prism"
RESULTS_DIR="$PRISM_DIR/results"

# PRISM installation - try common locations
PRISM_PATH="${PRISM_PATH:-}"
if [ -z "$PRISM_PATH" ]; then
    if command -v prism &> /dev/null; then
        PRISM_PATH="prism"
    elif [ -f "/Applications/PRISM/bin/prism" ]; then
        PRISM_PATH="/Applications/PRISM/bin/prism"
    elif [ -f "/usr/local/bin/prism" ]; then
        PRISM_PATH="/usr/local/bin/prism"
    elif [ -f "$HOME/prism/bin/prism" ]; then
        PRISM_PATH="$HOME/prism/bin/prism"
    else
        PRISM_PATH="prism"  # Will fail with helpful error
    fi
fi

# Default options
PRISM_HEAP="${PRISM_HEAP:-4g}"
MAX_ITERS="${MAX_ITERS:-10000}"
EPSILON="${EPSILON:-1e-6}"
ENGINE="${ENGINE:-hybrid}"  # explicit, sparse, hybrid, mtbdd

# Color output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
CYAN='\033[0;36m'
NC='\033[0m'

# Statistics
TOTAL=0
PASSED=0
FAILED=0

usage() {
    cat << EOF
PRISM Model Checker Runner for Air Traffic Simulator

Usage: $0 [OPTIONS] [MODEL]

Options:
  -h, --help              Show this help message
  -l, --list              List available models
  -p, --properties FILE   Property file to check (relative to properties/)
  -c, --const KEY=VAL     Set constant value (can be repeated)
  -e, --engine ENGINE     PRISM engine: explicit|sparse|hybrid|mtbdd (default: $ENGINE)
  -s, --simulate N        Use simulation with N samples
  -v, --verbose           Verbose output
  --export FILE           Export results to CSV
  --dry-run               Show commands without executing

Model Types:
  dtmc/    Discrete-Time Markov Chains (probabilistic transitions)
  ctmc/    Continuous-Time Markov Chains (time-dependent rates)
  mdp/     Markov Decision Processes (non-determinism + probability)

Examples:
  $0                                  # Run all models
  $0 tcas_performance                 # Run specific DTMC model
  $0 weather_transitions              # Run specific CTMC model
  $0 -p safety.pctl tcas_performance  # Check with safety properties
  $0 -c "P_DETECT=0.99" tcas_performance  # Override constant
  $0 --simulate 100000 approach_success   # Use simulation

Property Types:
  PCTL - For DTMCs and MDPs:
    P=? [ F "collision" ]           Query probability
    P<=1e-9 [ F "collision" ]       Assert upper bound
    R{"delay"}=? [ F "arrived" ]    Query expected reward

  CSL - For CTMCs (steady-state and time-bounded):
    S=? [ "degraded" ]              Steady-state probability
    P=? [ F<=60 "recovered" ]       Time-bounded probability

EOF
}

check_prism() {
    if ! command -v "$PRISM_PATH" &> /dev/null && [ ! -f "$PRISM_PATH" ]; then
        echo -e "${RED}Error: PRISM not found at: $PRISM_PATH${NC}"
        echo ""
        echo "Please install PRISM from: https://www.prismmodelchecker.org/"
        echo "Or set PRISM_PATH environment variable to your installation."
        echo ""
        echo "Example:"
        echo "  export PRISM_PATH=/path/to/prism/bin/prism"
        exit 1
    fi
}

find_model() {
    local name="$1"
    for subdir in dtmc ctmc mdp; do
        local path="$PRISM_DIR/$subdir/${name}.pm"
        if [ -f "$path" ]; then
            echo "$path"
            return 0
        fi
    done
    return 1
}

determine_model_type() {
    local model_path="$1"
    if [[ "$model_path" == *"/dtmc/"* ]]; then echo "dtmc"
    elif [[ "$model_path" == *"/ctmc/"* ]]; then echo "ctmc"
    elif [[ "$model_path" == *"/mdp/"* ]]; then echo "mdp"
    else echo "unknown"
    fi
}

get_property_extension() {
    local model_type="$1"
    case "$model_type" in
        ctmc) echo "csl" ;;
        *) echo "pctl" ;;
    esac
}

list_models() {
    echo -e "${BLUE}Available PRISM Models:${NC}"
    echo ""
    for subdir in dtmc ctmc mdp; do
        local dir="$PRISM_DIR/$subdir"
        if [ -d "$dir" ]; then
            local count=$(find "$dir" -name "*.pm" 2>/dev/null | wc -l | tr -d ' ')
            if [ "$count" -gt 0 ]; then
                echo -e "${CYAN}$subdir/${NC} ($count models)"
                for model in "$dir"/*.pm; do
                    if [ -f "$model" ]; then
                        local name=$(basename "$model" .pm)
                        local desc=$(head -5 "$model" | grep -E "^// [A-Z]" | head -1 | sed 's/^\/\/ //')
                        printf "  %-25s %s\n" "$name" "$desc"
                    fi
                done
                echo ""
            fi
        fi
    done
}

run_model() {
    local model_name="$1"
    shift
    local constants=()
    local props_file=""
    local simulate=""
    local verbose=false
    local dry_run=false

    # Parse remaining arguments
    while [[ $# -gt 0 ]]; do
        case "$1" in
            -c|--const) constants+=("-const" "$2"); shift 2 ;;
            -p|--properties) props_file="$2"; shift 2 ;;
            -s|--simulate) simulate="$2"; shift 2 ;;
            -v|--verbose) verbose=true; shift ;;
            --dry-run) dry_run=true; shift ;;
            *) shift ;;
        esac
    done

    local model_path
    model_path=$(find_model "$model_name")

    if [ -z "$model_path" ] || [ ! -f "$model_path" ]; then
        echo -e "${RED}Error: Model '$model_name' not found${NC}"
        echo "Use -l to list available models"
        return 1
    fi

    local model_type=$(determine_model_type "$model_path")
    local prop_ext=$(get_property_extension "$model_type")

    # Find property file
    local prop_path=""
    if [ -n "$props_file" ]; then
        if [ -f "$PRISM_DIR/properties/$props_file" ]; then
            prop_path="$PRISM_DIR/properties/$props_file"
        elif [ -f "$props_file" ]; then
            prop_path="$props_file"
        fi
    else
        # Try model-specific properties first, then type-based
        if [ -f "$PRISM_DIR/properties/${model_name}.${prop_ext}" ]; then
            prop_path="$PRISM_DIR/properties/${model_name}.${prop_ext}"
        elif [ -f "$PRISM_DIR/properties/${model_type}.${prop_ext}" ]; then
            prop_path="$PRISM_DIR/properties/${model_type}.${prop_ext}"
        fi
    fi

    # Build result filename
    local timestamp=$(date +%Y%m%d_%H%M%S)
    local result_file="$RESULTS_DIR/${model_name}_${timestamp}.log"
    mkdir -p "$RESULTS_DIR"

    echo -e "${BLUE}=== Running: $model_name ($model_type) ===${NC}"
    [ -n "$prop_path" ] && echo -e "Properties: $(basename "$prop_path")"

    # Build command
    local cmd="$PRISM_PATH"
    cmd="$cmd -javamaxmem $PRISM_HEAP"
    cmd="$cmd $model_path"
    [ -n "$prop_path" ] && cmd="$cmd $prop_path"
    cmd="$cmd -${ENGINE}"
    cmd="$cmd -maxiters $MAX_ITERS"
    cmd="$cmd -epsilon $EPSILON"

    # Add constants
    for c in "${constants[@]}"; do
        cmd="$cmd $c"
    done

    # Use simulation if requested
    if [ -n "$simulate" ]; then
        cmd="$cmd -sim -simsamples $simulate"
    fi

    if [ "$verbose" = true ]; then
        echo -e "${CYAN}Command: $cmd${NC}"
    fi

    if [ "$dry_run" = true ]; then
        echo "$cmd"
        return 0
    fi

    # Execute and capture output
    local start_time=$(date +%s)

    if eval "$cmd" 2>&1 | tee "$result_file"; then
        local end_time=$(date +%s)
        local duration=$((end_time - start_time))
        echo ""
        echo -e "${GREEN}PASSED${NC} ($duration seconds)"
        ((PASSED++))
    else
        echo ""
        echo -e "${RED}FAILED${NC}"
        ((FAILED++))
    fi

    ((TOTAL++))
    echo ""
}

run_all() {
    echo -e "${BLUE}Running all PRISM models...${NC}"
    echo ""

    for subdir in dtmc ctmc mdp; do
        local dir="$PRISM_DIR/$subdir"
        if [ -d "$dir" ]; then
            for model in "$dir"/*.pm; do
                if [ -f "$model" ]; then
                    local name=$(basename "$model" .pm)
                    run_model "$name" "$@"
                fi
            done
        fi
    done

    echo -e "${BLUE}=== Summary ===${NC}"
    echo -e "Total: $TOTAL  ${GREEN}Passed: $PASSED${NC}  ${RED}Failed: $FAILED${NC}"
}

# Main execution
main() {
    local model=""
    local do_list=false
    local args=()

    while [[ $# -gt 0 ]]; do
        case "$1" in
            -h|--help) usage; exit 0 ;;
            -l|--list) do_list=true; shift ;;
            -e|--engine) ENGINE="$2"; shift 2 ;;
            -c|--const|-p|--properties|-s|--simulate)
                args+=("$1" "$2"); shift 2 ;;
            -v|--verbose|--dry-run)
                args+=("$1"); shift ;;
            --export)
                EXPORT_FILE="$2"; shift 2 ;;
            -*) echo "Unknown option: $1"; usage; exit 1 ;;
            *) model="$1"; shift ;;
        esac
    done

    if [ "$do_list" = true ]; then
        list_models
        exit 0
    fi

    check_prism

    if [ -z "$model" ]; then
        run_all "${args[@]}"
    else
        run_model "$model" "${args[@]}"
    fi

    # Exit with failure if any models failed
    [ $FAILED -gt 0 ] && exit 1
    exit 0
}

main "$@"

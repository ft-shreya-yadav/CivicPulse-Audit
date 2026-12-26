"""Generate realistic synthetic civic complaint datasets for CivicPulse Audit.

Outputs (all synthetic academic demonstration data — NOT real government data):
- data/sample/civic_complaints_5_years.csv  (default 1,650 rows over ~5 years)
- data/sample/civic_complaints_small.csv    (40 rows for quick testing/preview)
- data/sample/civic_complaints_sample.zip   (ZIP containing a valid CSV of 120 rows
                                             with distinct references for import demos)

Run directly from project root:
    python scripts/generate_sample_data.py
"""

from __future__ import annotations

import argparse
import io
import random
import sys
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

# Ensure project root is importable when running script directly
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from civicpulse.config import (
    DEPARTMENT_CATEGORIES,
    SAMPLE_5Y_CSV,
    SAMPLE_DATA_DIR,
    SAMPLE_SMALL_CSV,
    SAMPLE_ZIP_PATH,
    SYNTHETIC_RANDOM_SEED,
    WARDS,
)

# Relative complaint volume weights by department (realistic urban distribution)
DEPT_VOLUME_WEIGHTS: dict[str, float] = {
    "Roads and Infrastructure": 18.0,
    "Water Supply": 15.0,
    "Solid Waste Management": 16.0,
    "Street Lighting": 12.0,
    "Drainage and Sewerage": 14.0,
    "Public Health": 9.0,
    "Parks and Gardens": 8.0,
    "Encroachment and Public Spaces": 8.0,
}

# Department-specific resolution speed profiles (mean days, std days)
# Demonstrates measurable performance differences across departments.
DEPT_RESOLUTION_PROFILES: dict[str, tuple[float, float]] = {
    "Street Lighting": (3.2, 1.8),
    "Solid Waste Management": (3.8, 2.1),
    "Water Supply": (5.2, 2.8),
    "Parks and Gardens": (6.4, 3.2),
    "Public Health": (5.8, 2.9),
    "Encroachment and Public Spaces": (8.5, 4.1),
    "Drainage and Sewerage": (9.2, 4.6),
    "Roads and Infrastructure": (11.5, 5.5),
}

# Template parts combined randomly so complaint descriptions stay varied.
LOCATION_MODIFIERS = [
    "near the main junction",
    "outside the community hall",
    "beside the primary school gate",
    "along the market lane",
    "opposite the bus shelter",
    "behind the public library",
    "near the neighborhood temple",
    "close to the residential block B",
    "adjacent to the clinic entrance",
    "along the ring road crossing",
    "near the corner grocery store",
    "beside the municipal park wall",
]

IMPACT_PHRASES = [
    "causing serious inconvenience to daily commuters",
    "creating safety hazards especially during evening hours",
    "making pedestrian movement difficult for elderly residents",
    "disrupting normal household routines since last week",
    "raising hygiene concerns among nearby families",
    "worsening whenever heavy vehicles pass through",
    "leading to repeated complaints from local shopkeepers",
    "requiring urgent inspection by field staff",
    "affecting school children traveling in the morning",
    "creating waterlogging and traffic slowdowns nearby",
]

CATEGORY_OPENERS: dict[str, list[str]] = {
    "Potholes": [
        "Deep pothole cluster observed on the carriageway",
        "Multiple wide potholes have opened after recent wear",
        "Large road depression filled with loose gravel",
    ],
    "Damaged Roads": [
        "Broken asphalt patch stretches across half the lane",
        "Cracked and uneven road surface needs resurfacing",
        "Top road layer has peeled away over several meters",
    ],
    "Damaged Footpaths": [
        "Broken concrete paving slabs along the walkway",
        "Collapsed footpath tiles expose sharp edges",
        "Uneven sidewalk curb poses a tripping risk",
    ],
    "Water Leakage": [
        "Continuous clean water leakage from a roadside valve",
        "Burst distribution pipe joint wasting drinking water",
        "Steady underground leak soaking the pavement",
    ],
    "Irregular Water Supply": [
        "Low water pressure and delayed morning supply",
        "No potable water supply received for two consecutive days",
        "Highly erratic supply timings affecting apartments",
    ],
    "Contaminated Water": [
        "Cloudy and foul-smelling tap water reported by homes",
        "Discolored drinking water flowing from supply lines",
        "Suspicious sediment noticed in morning municipal supply",
    ],
    "Garbage Accumulation": [
        "Uncollected waste pile overflowing onto the street",
        "Open dumping heap emitting strong odor",
        "Large mound of mixed household garbage left uncleared",
    ],
    "Missed Waste Collection": [
        "Door-to-door collection van skipped this lane twice",
        "Scheduled garbage pickup missed for the entire block",
        "Segregated waste bins left unattended past collection time",
    ],
    "Overflowing Dustbins": [
        "Community dustbin brimming over with scattered litter",
        "Damaged public bin overflowing across the footpath",
        "Civic waste container full with debris spilling around",
    ],
    "Streetlight Failure": [
        "Three consecutive streetlights remain completely dark at night",
        "Main LED pole lamp failed to switch on after sunset",
        "Dark unlit stretch caused by faulty streetlight circuit",
    ],
    "Damaged Lighting Pole": [
        "Corroded streetlight pole leaning dangerously over the lane",
        "Lighting pole base cover broken with exposed wiring",
        "Bent lamp post following minor vehicle collision",
    ],
    "Flickering Streetlights": [
        "Streetlight blinks continuously throughout the night",
        "Intermittent flickering lamp creating poor visibility",
        "Loose fixture causing voltage flicker on poles",
    ],
    "Blocked Drains": [
        "Stormwater drain choked with silt and plastic waste",
        "Clogged roadside grating causing dirty water backup",
        "Blocked culvert preventing rainwater runoff",
    ],
    "Sewage Overflow": [
        "Foul sewage water overflowing onto the street",
        "Chamber overflow flooding the entrance of houses",
        "Active sewer line leak emitting unbearable stench",
    ],
    "Open Manhole": [
        "Uncovered manhole chamber posing severe accident risk",
        "Cracked and dislodged manhole slab left open",
        "Missing metal drain cover in the middle of the lane",
    ],
    "Mosquito Infestation": [
        "Heavy mosquito breeding observed around stagnant puddles",
        "Increased mosquito nuisance requesting urgent fogging",
        "Swarming mosquitoes near clogged open drains",
    ],
    "Sanitation Problems": [
        "Unsanitary condition with stagnant waste water pooling",
        "Unmaintained public toilet emitting strong foul odor",
        "Dirty drainage residue left after partial cleaning",
    ],
    "Dead Animal Removal": [
        "Decomposing stray animal carcass needs urgent clearance",
        "Dead animal lying beside the service lane creating odor",
        "Sanitation clearance requested for roadside animal carcass",
    ],
    "Damaged Park Equipment": [
        "Broken swing chain and rusted slide edge in playground",
        "Damaged park bench with protruding bolts",
        "Outdoor gym machine handle snapped off",
    ],
    "Park Maintenance": [
        "Walking track littered with dry leaves and broken pavers",
        "Unclean park lawn with non-functioning garden sprinklers",
        "Cracked boundary railing requiring repainting and repair",
    ],
    "Overgrown Vegetation": [
        "Unchecked wild bushes blocking visibility along the fence",
        "Low-hanging tree branches obstructing the footpath",
        "Dense weeds covering the corner play area",
    ],
    "Blocked Public Footpath": [
        "Temporary stalls occupying the entire pedestrian walkway",
        "Construction debris dumped across the public sidewalk",
        "Vendor carts forcing pedestrians onto busy traffic lanes",
    ],
    "Public Space Obstruction": [
        "Abandoned wooden crates blocking the civic square",
        "Unauthorized material storage narrowing the access road",
        "Concrete rubble obstructing turning movement",
    ],
    "Illegal Parking Obstruction": [
        "Vehicles permanently parked in front of emergency gate",
        "Commercial vans blocking both sides of narrow lane",
        "Unauthorized roadside parking disrupting bus access",
    ],
}

RESOLUTION_REMARKS = [
    "Field crew inspected the site and completed the required repair work.",
    "Maintenance team cleared the obstruction and verified site condition.",
    "Replacement components installed and checked for normal operation.",
    "Area cleaned, disinfected, and restored to standard civic condition.",
    "Repair work completed by ward contractor and reviewed by supervisor.",
    "Pipe joint sealed, pressure tested, and road surface patched.",
    "Drain desilted and flow confirmed unobstructed during inspection.",
    "Temporary barricade removed after permanent rectification.",
]

POSITIVE_FEEDBACK = [
    "The issue was resolved quickly and the work quality is very good.",
    "Thank you for the prompt response and efficient repair by the team.",
    "Great service, the staff arrived on time and fixed everything cleanly.",
    "Very satisfied with the fast resolution and clear follow-up.",
    "Excellent work, the neighborhood condition improved immediately.",
]

NEUTRAL_FEEDBACK = [
    "The issue has been attended to and the site is currently fine.",
    "Work was completed after a routine follow-up call.",
    "Repair is done; waiting to see how it holds up over the coming weeks.",
    "Ticket closed after inspection by the ward supervisor.",
    "The complaint was handled in the standard expected manner.",
]

NEGATIVE_FEEDBACK = [
    "The problem took far too long to resolve and communication was poor.",
    "Very disappointing delay; residents suffered for days without updates.",
    "The repair was sloppy and the same issue started happening again.",
    "Terrible response time and unsatisfactory cleanup left behind.",
    "Completely frustrated with the repeated delays and lack of accountability.",
]

# Hotspot wards receive slightly higher complaint volume for realistic charts.
WARD_WEIGHTS = [
    2.2 if w in {"Ward 03", "Ward 07", "Ward 12", "Ward 15", "Ward 21"}
    else 1.4 if w in {"Ward 01", "Ward 05", "Ward 09", "Ward 18", "Ward 24"}
    else 1.0
    for w in WARDS
]


def _pick_submission_timestamp(
    rng: random.Random,
    department: str,
    start_dt: datetime,
    end_dt: datetime,
    spike_targets: set[tuple[str, int, int]],
) -> datetime:
    """Sample a historical submission timestamp with seasonal and spike patterns."""
    total_days = max(1, (end_dt - start_dt).days)

    # 12% chance to place a complaint directly into a scripted department spike month
    if rng.random() < 0.12 and spike_targets:
        dept_spikes = [t for t in spike_targets if t[0] == department]
        if dept_spikes:
            _, yr, mo = rng.choice(dept_spikes)
            day = rng.randint(1, 27)
            hour = rng.randint(7, 20)
            minute = rng.randint(0, 59)
            candidate = datetime(yr, mo, day, hour, minute, 0)
            if start_dt <= candidate <= end_dt:
                return candidate

    # Seasonal monsoon weighting (June–September) for water/drainage/roads/health
    for _ in range(5):
        offset_days = rng.randint(0, total_days)
        candidate = start_dt + timedelta(
            days=offset_days,
            hours=rng.randint(7, 21),
            minutes=rng.randint(0, 59),
            seconds=rng.randint(0, 59),
        )
        if department in {"Drainage and Sewerage", "Roads and Infrastructure", "Public Health"}:
            if candidate.month in {6, 7, 8, 9} or rng.random() < 0.55:
                return min(candidate, end_dt)
        else:
            return min(candidate, end_dt)

    return min(start_dt + timedelta(days=rng.randint(0, total_days)), end_dt)


def generate_complaints_records(
    *,
    num_records: int = 1650,
    seed: int = SYNTHETIC_RANDOM_SEED,
    start_ref_number: int = 1,
    end_date: datetime | None = None,
    years_back: int = 5,
) -> pd.DataFrame:
    """Generate a reproducible DataFrame of synthetic civic complaints."""
    rng = random.Random(seed)
    end_dt = (end_date or (datetime.now() - timedelta(hours=2))).replace(microsecond=0)
    start_dt = (end_dt - timedelta(days=years_back * 365)).replace(hour=8, minute=0, second=0)

    departments = list(DEPT_VOLUME_WEIGHTS.keys())
    dept_weights = [DEPT_VOLUME_WEIGHTS[d] for d in departments]

    # Define a few realistic department-month surge events for spike detection demos.
    end_yr = end_dt.year
    spike_targets: set[tuple[str, int, int]] = {
        ("Drainage and Sewerage", end_yr - 2, 7),
        ("Drainage and Sewerage", end_yr - 1, 8),
        ("Roads and Infrastructure", end_yr - 1, 9),
        ("Water Supply", end_yr - 3, 5),
        ("Public Health", end_yr - 1, 7),
        ("Solid Waste Management", end_yr, max(1, min(end_dt.month - 1, 10))),
    }

    rows: list[dict[str, str]] = []
    # Reserve ~5% of records as recent active complaints (last 1–40 days) for priority scoring
    recent_active_target = max(12, int(num_records * 0.05))
    recent_active_created = 0

    for i in range(num_records):
        ref_num = start_ref_number + i
        reference = f"CP-{ref_num:06d}"

        dept = rng.choices(departments, weights=dept_weights, k=1)[0]
        category = rng.choice(DEPARTMENT_CATEGORIES[dept])
        ward = rng.choices(list(WARDS), weights=WARD_WEIGHTS, k=1)[0]

        # Build varied description
        opener = rng.choice(CATEGORY_OPENERS[category])
        loc_mod = rng.choice(LOCATION_MODIFIERS)
        impact = rng.choice(IMPACT_PHRASES)
        description = f"{opener} {loc_mod}, {impact}."
        location_description = f"{loc_mod.capitalize()} ({ward})"

        # Determine submission date and status
        if recent_active_created < recent_active_target and (
            i >= num_records - recent_active_target * 2 and rng.random() < 0.7
        ):
            # Cluster some recent active complaints inside top wards for similarity scoring
            ward = rng.choice(["Ward 03", "Ward 07", "Ward 12", "Ward 15"])
            age_hours = rng.randint(6, 38 * 24)
            submitted_at = max(start_dt, end_dt - timedelta(hours=age_hours))
            status = rng.choice(["Open", "In Progress"])
            recent_active_created += 1
        else:
            submitted_at = _pick_submission_timestamp(rng, dept, start_dt, end_dt, spike_targets)
            status_roll = rng.random()
            if (end_dt - submitted_at).days <= 25:
                status = rng.choices(
                    ["Open", "In Progress", "Resolved", "Closed"],
                    weights=[0.30, 0.25, 0.25, 0.20],
                    k=1,
                )[0]
            else:
                status = rng.choices(
                    ["Open", "In Progress", "Resolved", "Closed"],
                    weights=[0.04, 0.04, 0.42, 0.50],
                    k=1,
                )[0]
            # Keep a tiny realistic backlog of overdue historical items
            if status_roll < 0.015 and (end_dt - submitted_at).days > 10:
                status = "Open" if rng.random() < 0.5 else "In Progress"

        # Determine resolution date & remarks strictly obeying lifecycle rules
        resolved_at_str = ""
        remarks_str = ""
        feedback_str = ""

        if status in {"Resolved", "Closed"}:
            mean_d, std_d = DEPT_RESOLUTION_PROFILES[dept]
            # Inject ~6% deliberate long-delay outlier complaints (28–75 days)
            if rng.random() < 0.06:
                res_days = rng.uniform(28.0, 75.0)
            else:
                res_days = max(0.25, rng.gauss(mean_d, std_d))

            resolved_dt = submitted_at + timedelta(days=res_days)
            if resolved_dt > end_dt:
                # Cap safely inside historical window while preserving resolved_dt >= submitted_at
                span_secs = max(3600, int((end_dt - submitted_at).total_seconds()))
                resolved_dt = submitted_at + timedelta(seconds=rng.randint(1800, span_secs))
            resolved_at_str = resolved_dt.strftime("%Y-%m-%d %H:%M:%S")
            remarks_str = rng.choice(RESOLUTION_REMARKS)

            # ~55% of resolved/closed complaints include citizen feedback
            if rng.random() < 0.55:
                if res_days > 14:
                    fb_pool = rng.choices(
                        [NEGATIVE_FEEDBACK, NEUTRAL_FEEDBACK, POSITIVE_FEEDBACK],
                        weights=[0.68, 0.22, 0.10],
                        k=1,
                    )[0]
                elif res_days <= 4:
                    fb_pool = rng.choices(
                        [POSITIVE_FEEDBACK, NEUTRAL_FEEDBACK, NEGATIVE_FEEDBACK],
                        weights=[0.70, 0.22, 0.08],
                        k=1,
                    )[0]
                else:
                    fb_pool = rng.choices(
                        [POSITIVE_FEEDBACK, NEUTRAL_FEEDBACK, NEGATIVE_FEEDBACK],
                        weights=[0.42, 0.35, 0.23],
                        k=1,
                    )[0]
                feedback_str = rng.choice(fb_pool)
        else:
            # Small fraction of delayed active complaints may carry negative follow-up feedback
            if (end_dt - submitted_at).days > 10 and rng.random() < 0.25:
                feedback_str = rng.choice(NEGATIVE_FEEDBACK)

        rows.append(
            {
                "complaint_reference": reference,
                "department": dept,
                "category": category,
                "ward": ward,
                "description": description,
                "location_description": location_description,
                "submitted_at": submitted_at.strftime("%Y-%m-%d %H:%M:%S"),
                "resolved_at": resolved_at_str,
                "status": status,
                "resolution_remarks": remarks_str,
                "feedback_text": feedback_str,
            }
        )

    df = pd.DataFrame(rows)
    df = df.sort_values("submitted_at").reset_index(drop=True)
    # Reassign clean chronological references after sorting so IDs follow time order
    df["complaint_reference"] = [f"CP-{start_ref_number + idx:06d}" for idx in range(len(df))]
    return df


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Generate synthetic civic complaint datasets (CSV & ZIP)."
    )
    parser.add_argument(
        "--rows",
        type=int,
        default=1650,
        help="Number of records for the 5-year dataset (minimum 1500 recommended).",
    )
    parser.add_argument(
        "--seed",
        type=int,
        default=SYNTHETIC_RANDOM_SEED,
        help="Fixed random seed for reproducibility.",
    )
    args = parser.parse_args()

    SAMPLE_DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Full 5-year synthetic dataset
    full_df = generate_complaints_records(
        num_records=max(1500, args.rows),
        seed=args.seed,
        start_ref_number=1,
    )
    full_df.to_csv(SAMPLE_5Y_CSV, index=False, encoding="utf-8")

    # 2. Small preview dataset (40 records)
    small_df = full_df.tail(40).reset_index(drop=True)
    small_df.to_csv(SAMPLE_SMALL_CSV, index=False, encoding="utf-8")

    # 3. Valid ZIP archive containing 120 distinct synthetic complaints for import demos
    zip_df = generate_complaints_records(
        num_records=120,
        seed=args.seed + 101,
        start_ref_number=5001,
        years_back=1,
    )
    csv_buf = io.StringIO()
    zip_df.to_csv(csv_buf, index=False)
    with zipfile.ZipFile(SAMPLE_ZIP_PATH, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("civic_complaints_zip_sample.csv", csv_buf.getvalue().encode("utf-8"))

    print("Synthetic datasets generated successfully (academic demonstration data only):")
    print(f"  - {SAMPLE_5Y_CSV} ({len(full_df)} rows)")
    print(f"  - {SAMPLE_SMALL_CSV} ({len(small_df)} rows)")
    print(f"  - {SAMPLE_ZIP_PATH} ({len(zip_df)} rows inside civic_complaints_zip_sample.csv)")


if __name__ == "__main__":
    main()

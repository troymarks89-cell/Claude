#!/usr/bin/env python3
"""
Trucker Life Simulation
Goal: Start as a company driver, save money, buy your own truck, build a fleet.
"""

import random
import json
import os
import sys
from dataclasses import dataclass, field, asdict
from typing import Optional

# ─────────────────────────────────────────────
# CONSTANTS
# ─────────────────────────────────────────────

GAME_VERSION = "1.0"
SAVE_FILE = "trucker_save.json"

DAYS_IN_MONTH = 28
MONTHS_IN_YEAR = 12

# Career phase thresholds (trucks owned)
PHASE_COMPANY_DRIVER = 0
PHASE_OWNER_OPERATOR = 1
PHASE_SMALL_FLEET = 3
PHASE_BIG_FLEET = 6

# ─────────────────────────────────────────────
# DATA CLASSES
# ─────────────────────────────────────────────

@dataclass
class Truck:
    name: str
    purchase_price: int
    monthly_payment: int       # if financed
    maintenance_cost: int      # per month
    fuel_efficiency: float     # miles per gallon
    age_years: float = 0.0
    mileage: int = 0
    condition: int = 100       # 0-100
    is_paid_off: bool = False
    loan_remaining: int = 0
    driver_name: Optional[str] = None  # None = player drives, str = hired driver
    driver_monthly_salary: int = 0

@dataclass
class Player:
    name: str = "Driver"
    age: int = 25
    day: int = 1
    month: int = 1
    year: int = 2024

    # Finances
    cash: int = 800
    monthly_salary: int = 4200      # company driver base
    monthly_expenses: int = 1800    # rent, food, bills
    credit_score: int = 620
    debt: int = 12000               # student loans / car loan

    # Stats (0-100)
    health: int = 75
    fatigue: int = 20
    happiness: int = 65
    stress: int = 30
    reputation: int = 50            # professional rep
    family_rel: int = 60            # family relationship quality
    social: int = 50

    # Career
    cdl_class: str = "A"
    employer: str = "BigRig Logistics"
    years_experience: float = 2.0
    miles_driven_total: int = 0
    deliveries_completed: int = 0
    deliveries_failed: int = 0
    violations: int = 0             # tickets, log violations

    # Fleet
    trucks: list = field(default_factory=list)
    total_fleet_revenue: int = 0

    # Misc
    has_spouse: bool = False
    has_kids: bool = False
    num_kids: int = 0
    home_state: str = "Texas"
    days_since_home: int = 0

    # Tracking
    week_miles: int = 0
    month_revenue: int = 0
    month_expenses_paid: int = 0
    pending_events: list = field(default_factory=list)

@dataclass
class Route:
    name: str
    origin: str
    destination: str
    miles: int
    days: int
    pay: int
    cargo: str
    hazmat: bool = False
    difficulty: int = 1     # 1-3
    requires_experience: float = 0.0
    fatigue_cost: int = 20
    rep_gain: int = 2

# ─────────────────────────────────────────────
# DISPLAY HELPERS
# ─────────────────────────────────────────────

def clear():
    os.system("cls" if os.name == "nt" else "clear")

def line(char="─", width=60):
    print(char * width)

def header(title: str):
    line()
    print(f"  {title}")
    line()

def bar(label: str, value: int, max_val: int = 100, width: int = 20):
    filled = int((value / max_val) * width)
    bar_str = "█" * filled + "░" * (width - filled)
    print(f"  {label:<14} [{bar_str}] {value}/{max_val}")

def pause(msg="Press Enter to continue..."):
    input(f"\n  {msg}")

def choose(options: list[str], prompt: str = "Your choice") -> int:
    """Display numbered options, return 0-based index."""
    print()
    for i, opt in enumerate(options, 1):
        print(f"  [{i}] {opt}")
    print()
    while True:
        try:
            raw = input(f"  {prompt} (1-{len(options)}): ").strip()
            idx = int(raw) - 1
            if 0 <= idx < len(options):
                return idx
        except (ValueError, KeyboardInterrupt):
            pass
        print(f"  Enter a number between 1 and {len(options)}.")

def money(amount: int) -> str:
    return f"${amount:,}"

def stat_color(val: int) -> str:
    if val >= 70:
        return "GOOD"
    elif val >= 40:
        return "OK"
    return "LOW"

# ─────────────────────────────────────────────
# ROUTE GENERATION
# ─────────────────────────────────────────────

CITIES = [
    "Houston TX", "Dallas TX", "Atlanta GA", "Chicago IL",
    "Los Angeles CA", "Phoenix AZ", "Nashville TN", "Denver CO",
    "Memphis TN", "Kansas City MO", "Louisville KY", "Columbus OH",
    "Charlotte NC", "Indianapolis IN", "El Paso TX", "Laredo TX",
]

CARGO_TYPES = [
    "General Freight", "Refrigerated Goods", "Auto Parts",
    "Building Materials", "Electronics", "Furniture",
    "Chemicals", "Farm Produce", "Steel Coils", "Paper Products",
]

def generate_routes(player: Player, count: int = 4) -> list[Route]:
    routes = []
    origin = player.home_state if player.days_since_home == 0 else "Current Location"

    templates = [
        # (name, miles, days, base_pay, difficulty, fatigue, rep_gain, req_exp)
        ("Local Haul",       350,  1, 900,   1, 15, 1, 0.0),
        ("Regional Run",     650,  2, 1600,  1, 25, 2, 0.5),
        ("Long Haul",       1200,  3, 2800,  2, 40, 3, 1.0),
        ("Cross-Country",   2400,  6, 5200,  2, 55, 5, 2.0),
        ("Hazmat Delivery",  800,  2, 2400,  3, 35, 6, 3.0),
        ("Overnight Sprint", 500,  1, 1300,  2, 30, 2, 1.0),
        ("Team Drive",      2800,  5, 4800,  2, 30, 4, 1.5),
        ("Priority Load",    400,  1, 1800,  3, 25, 4, 2.0),
    ]

    available = [t for t in templates if t[7] <= player.years_experience]
    if not available:
        available = templates[:2]

    selected = random.sample(available, min(count, len(available)))
    for tmpl in selected:
        name, miles, days, base_pay, diff, fatigue, rep, req_exp = tmpl
        # Vary pay ±15%
        pay = int(base_pay * random.uniform(0.85, 1.15))
        # Reputation bonus
        if player.reputation > 70:
            pay = int(pay * 1.08)
        dest = random.choice([c for c in CITIES])
        cargo = random.choice(CARGO_TYPES)
        hazmat = name == "Hazmat Delivery"
        routes.append(Route(
            name=name,
            origin=origin,
            destination=dest,
            miles=miles,
            days=days,
            pay=pay,
            cargo=cargo,
            hazmat=hazmat,
            difficulty=diff,
            requires_experience=req_exp,
            fatigue_cost=fatigue,
            rep_gain=rep,
        ))
    return routes

# ─────────────────────────────────────────────
# RANDOM EVENTS
# ─────────────────────────────────────────────

def random_road_event(player: Player, route: Route) -> list[str]:
    """Return a list of event messages that modify player state."""
    msgs = []
    events = [
        ("weigh_station_clear", 25),
        ("nothing", 20),
        ("good_weather", 10),
        ("traffic_delay", 12),
        ("tire_blowout", 8),
        ("inspection_pass", 8),
        ("inspection_fail", 5),
        ("road_closure", 6),
        ("rest_stop_find", 5),
        ("fuel_price_good", 4),
        ("accident_nearby", 4),
        ("lost_load_straps", 3),
    ]

    weights = [w for _, w in events]
    chosen = random.choices([e for e, _ in events], weights=weights, k=1)[0]

    if chosen == "nothing":
        msgs.append("The road is quiet. You make good time.")
    elif chosen == "weigh_station_clear":
        msgs.append("Weigh station: all clear. Keep rolling.")
        player.reputation = min(100, player.reputation + 1)
    elif chosen == "good_weather":
        msgs.append("Beautiful weather. You arrive a bit early — bonus pay!")
        bonus = random.randint(80, 200)
        player.cash += bonus
        msgs.append(f"  +{money(bonus)} early delivery bonus.")
        player.happiness = min(100, player.happiness + 5)
    elif chosen == "traffic_delay":
        hrs = random.randint(2, 5)
        msgs.append(f"Heavy traffic adds {hrs} hours to your drive.")
        player.fatigue = min(100, player.fatigue + 10)
        player.stress = min(100, player.stress + 8)
    elif chosen == "tire_blowout":
        cost = random.randint(400, 900)
        msgs.append(f"BLOWOUT! You pull over safely but it costs {money(cost)} to fix.")
        player.cash -= cost
        player.fatigue = min(100, player.fatigue + 15)
        player.stress = min(100, player.stress + 15)
        if player.trucks:
            player.trucks[0].condition = max(0, player.trucks[0].condition - 10)
    elif chosen == "inspection_pass":
        msgs.append("DOT roadside inspection. Your log is clean — inspector waves you through.")
        player.reputation = min(100, player.reputation + 2)
    elif chosen == "inspection_fail":
        fine = random.randint(250, 800)
        msgs.append(f"DOT inspection finds a violation. Fine: {money(fine)}.")
        player.cash -= fine
        player.violations += 1
        player.reputation = max(0, player.reputation - 5)
        player.stress = min(100, player.stress + 20)
    elif chosen == "road_closure":
        detour = random.randint(50, 150)
        msgs.append(f"Road closure forces a {detour}-mile detour. Added fuel cost.")
        fuel_cost = int(detour * 0.18)
        player.cash -= fuel_cost
        msgs.append(f"  -{money(fuel_cost)} extra fuel.")
    elif chosen == "rest_stop_find":
        msgs.append("You find a quiet rest stop. You take a solid nap.")
        player.fatigue = max(0, player.fatigue - 20)
        player.health = min(100, player.health + 5)
    elif chosen == "fuel_price_good":
        savings = random.randint(50, 150)
        msgs.append(f"Cheap diesel at a truck stop. You save {money(savings)}.")
        player.cash += savings
    elif chosen == "accident_nearby":
        msgs.append("You pass a bad accident on the highway. Everyone is shaken.")
        player.stress = min(100, player.stress + 10)
        player.happiness = max(0, player.happiness - 5)
    elif chosen == "lost_load_straps":
        cost = random.randint(100, 300)
        msgs.append(f"Load shift detected at weigh-in. Re-strapping and delay costs {money(cost)}.")
        player.cash -= cost
        player.reputation = max(0, player.reputation - 3)

    return msgs

# ─────────────────────────────────────────────
# FLEET TRUCK EVENTS
# ─────────────────────────────────────────────

def fleet_monthly_events(player: Player) -> list[str]:
    msgs = []
    for truck in player.trucks[1:]:  # Skip player's own truck
        driver = truck.driver_name or "Unnamed Driver"
        # Random event per fleet truck
        roll = random.random()
        if roll < 0.10:
            # Driver quits
            msgs.append(f"  BAD NEWS: {driver} quit your {truck.name}. Truck is idle this month.")
            truck.driver_name = None
        elif roll < 0.20:
            # Breakdown
            cost = random.randint(800, 3000)
            msgs.append(f"  {truck.name} breakdown. Repair cost: {money(cost)}.")
            player.cash -= cost
            truck.condition = max(0, truck.condition - 15)
        elif roll < 0.30:
            # Late delivery penalty
            penalty = random.randint(200, 600)
            msgs.append(f"  {driver} missed a deadline. Penalty: {money(penalty)}.")
            player.cash -= penalty
            player.reputation = max(0, player.reputation - 2)
        elif roll < 0.50:
            # Good month for that truck
            bonus = random.randint(200, 800)
            msgs.append(f"  {driver} had a great month. Extra revenue: {money(bonus)}.")
            player.cash += bonus
            player.reputation = min(100, player.reputation + 1)
        else:
            msgs.append(f"  {truck.name} / {driver}: Routine month, no issues.")
    return msgs

# ─────────────────────────────────────────────
# TRUCK MARKET
# ─────────────────────────────────────────────

TRUCK_MARKET = [
    Truck("2015 Peterbilt 579",  45000, 950,  600, 7.2, age_years=9,  mileage=480000, condition=62, loan_remaining=45000),
    Truck("2018 Kenworth T680",  68000, 1300, 500, 7.8, age_years=6,  mileage=310000, condition=74, loan_remaining=68000),
    Truck("2020 Freightliner Cascadia", 88000, 1650, 450, 8.1, age_years=4, mileage=210000, condition=83, loan_remaining=88000),
    Truck("2022 Volvo VNL 860", 105000, 1900, 400, 8.4, age_years=2, mileage=140000, condition=91, loan_remaining=105000),
    Truck("2023 Peterbilt 389", 128000, 2300, 380, 8.6, age_years=1, mileage=80000,  condition=96, loan_remaining=128000),
    Truck("2012 Mack Pinnacle",  28000, 600,  750, 6.5, age_years=12, mileage=680000, condition=44, loan_remaining=28000),
]

def show_truck_market(player: Player):
    header("TRUCK MARKET")
    print(f"  Your cash: {money(player.cash)}")
    print(f"  Credit score: {player.credit_score}")
    print()
    for i, t in enumerate(TRUCK_MARKET, 1):
        down = int(t.purchase_price * 0.15)
        can_afford = player.cash >= down and player.credit_score >= 580
        flag = "" if can_afford else " [need more credit/cash]"
        print(f"  [{i}] {t.name}")
        print(f"       Price: {money(t.purchase_price)} | Down: {money(down)} | Monthly: {money(t.monthly_payment)}")
        print(f"       Mileage: {t.mileage:,} | Condition: {t.condition}/100 | Fuel: {t.fuel_efficiency} mpg{flag}")
        print()

# ─────────────────────────────────────────────
# DRIVER HIRING
# ─────────────────────────────────────────────

DRIVER_NAMES = [
    "Bobby Ray", "Connie Mae", "Daryl Webb", "Eddie Foss",
    "Frank Dunn", "Georgia Pines", "Hank Morse", "Iris Lane",
    "Jake Tull", "Kira Stone", "Lenny Cruz", "Marge Hill",
]

def hire_driver(player: Player, truck: Truck):
    header("HIRE A DRIVER")
    name = random.choice([n for n in DRIVER_NAMES if n not in [t.driver_name for t in player.trucks]])
    exp = round(random.uniform(1, 10), 1)
    salary = random.randint(3800, 5500)
    print(f"  Applicant: {name}")
    print(f"  Experience: {exp} years")
    print(f"  Monthly salary: {money(salary)}")
    print()
    idx = choose(["Hire this driver", "Post job again (see a different candidate)", "Cancel hiring"])
    if idx == 0:
        truck.driver_name = name
        truck.driver_monthly_salary = salary
        print(f"\n  {name} is now driving your {truck.name}.")
        pause()
    elif idx == 1:
        hire_driver(player, truck)

# ─────────────────────────────────────────────
# PLAYER DASHBOARD
# ─────────────────────────────────────────────

def show_dashboard(player: Player):
    clear()
    header(f"TRUCKER LIFE SIM  —  {player.name}")
    phase = career_phase(player)
    date_str = f"Day {player.day}, Month {player.month}, Year {player.year}"
    print(f"  {date_str}   |   Phase: {phase}")
    print(f"  Cash: {money(player.cash)}   Debt: {money(player.debt)}   Net: {money(player.cash - player.debt)}")
    print(f"  Employer: {player.employer if not player.trucks else 'Self-Employed'}")
    print(f"  Trucks owned: {len(player.trucks)}   Fleet revenue MTD: {money(player.month_revenue)}")
    print()
    bar("Health", player.health)
    bar("Fatigue", player.fatigue)
    bar("Happiness", player.happiness)
    bar("Stress", player.stress)
    bar("Reputation", player.reputation)
    bar("Family", player.family_rel)
    print()
    print(f"  Experience: {player.years_experience:.1f} yrs  |  Miles: {player.miles_driven_total:,}  |  Violations: {player.violations}")
    if player.has_spouse:
        s = "kids" if player.num_kids > 1 else "kid"
        family = f"Married | {player.num_kids} {s}" if player.has_kids else "Married"
        print(f"  Family: {family}")
    print()
    if player.trucks:
        line("-")
        print("  YOUR FLEET:")
        for t in player.trucks:
            driver = "YOU" if t.driver_name is None else t.driver_name
            status = f"Condition {t.condition}/100 | {driver}"
            print(f"    {t.name}  —  {status}")
    line()

def career_phase(player: Player) -> str:
    n = len(player.trucks)
    if n == 0:
        return "Company Driver"
    elif n < PHASE_SMALL_FLEET:
        return "Owner-Operator"
    elif n < PHASE_BIG_FLEET:
        return "Small Fleet"
    return "Fleet Owner"

# ─────────────────────────────────────────────
# MORNING DECISIONS
# ─────────────────────────────────────────────

def morning_phase(player: Player):
    show_dashboard(player)
    header("MORNING — What's your plan today?")

    options = ["Hit the road — accept a delivery run"]
    if player.fatigue > 60:
        options.append("Rest day (costs nothing, recover fatigue)")
    else:
        options.append("Rest day")
    if player.trucks:
        options.append("Manage my fleet")
    options.append("Financial decisions (truck market, loans, savings)")
    options.append("Personal life (family, health, social)")
    options.append("Check stats & progress")

    idx = choose(options, "Morning choice")

    if idx == 0:
        driving_phase(player)
    elif idx == 1:
        rest_day(player)
    elif idx == 2 and player.trucks:
        fleet_management(player)
    else:
        adjusted = idx
        if not player.trucks:
            adjusted = idx  # no fleet option shifted things
        # Re-map based on what was actually shown
        # Simplify: just handle all named options
        chosen = options[idx]
        if "fleet" in chosen.lower():
            fleet_management(player)
        elif "financial" in chosen.lower():
            financial_menu(player)
        elif "personal" in chosen.lower():
            personal_menu(player)
        elif "stats" in chosen.lower():
            show_stats(player)
        else:
            financial_menu(player)

# ─────────────────────────────────────────────
# DRIVING PHASE
# ─────────────────────────────────────────────

def driving_phase(player: Player):
    if player.fatigue >= 90:
        clear()
        header("TOO TIRED TO DRIVE")
        print("  You're dangerously fatigued. Regulations require you to rest.")
        print("  Take a rest day — it's the law and your life.")
        pause()
        return

    routes = generate_routes(player)
    clear()
    header("AVAILABLE ROUTES")
    print(f"  Fatigue: {player.fatigue}/100  |  Reputation: {player.reputation}/100\n")
    for i, r in enumerate(routes, 1):
        hazmat_flag = " [HAZMAT]" if r.hazmat else ""
        print(f"  [{i}] {r.name}{hazmat_flag}")
        print(f"       {r.origin}  →  {r.destination}")
        print(f"       {r.miles} miles | {r.days} day(s) | Pay: {money(r.pay)} | Cargo: {r.cargo}")
        print(f"       Difficulty: {'★' * r.difficulty}{'☆' * (3 - r.difficulty)} | Fatigue cost: {r.fatigue_cost}")
        print()
    print(f"  [{len(routes)+1}] Decline all — take the day off")

    choice = choose([r.name for r in routes] + ["Decline all"], "Choose route")
    if choice == len(routes):
        rest_day(player)
        return

    route = routes[choice]
    execute_route(player, route)

def execute_route(player: Player, route: Route):
    clear()
    header(f"ON THE ROAD: {route.name}")
    print(f"  {route.origin}  →  {route.destination}")
    print(f"  {route.miles} miles  |  Est. {route.days} day(s)  |  Pay: {money(route.pay)}")
    print(f"  Cargo: {route.cargo}")
    pause("Start driving? Press Enter...")

    # Simulate each day of the route
    for day in range(route.days):
        clear()
        print(f"\n  Day {day+1} of {route.days} on the road...")
        print()

        # Random event each day
        events = random_road_event(player, route)
        for e in events:
            print(f"  {e}")

        # Fatigue accumulates
        daily_fatigue = max(5, route.fatigue_cost // route.days)
        player.fatigue = min(100, player.fatigue + daily_fatigue)

        # Force rest if critically fatigued
        if player.fatigue >= 85:
            print("\n  You're exhausted. You pull into a rest stop and sleep.")
            player.fatigue = max(40, player.fatigue - 30)
            player.health = min(100, player.health + 5)

        pause()

    # Delivery outcome
    clear()
    header("DELIVERY COMPLETE")

    # Check for failure conditions
    success = True
    if player.violations > 3 and random.random() < 0.15:
        success = False
        print("  Dispatcher rejected the delivery due to your violation record.")
        pay = int(route.pay * 0.3)
    elif player.fatigue >= 95:
        success = False
        print("  You were too fatigued — late delivery penalty applied.")
        pay = int(route.pay * 0.6)
    else:
        pay = route.pay
        print(f"  Delivered: {route.cargo}")
        print(f"  Route: {route.origin} → {route.destination}")

    if success:
        player.deliveries_completed += 1
        player.reputation = min(100, player.reputation + route.rep_gain)
        print(f"\n  Delivery successful! Pay: {money(pay)}")
    else:
        player.deliveries_failed += 1
        player.reputation = max(0, player.reputation - 3)
        print(f"\n  Partial pay: {money(pay)}")

    player.cash += pay
    player.miles_driven_total += route.miles
    player.week_miles += route.miles
    player.month_revenue += pay
    player.years_experience = round(player.years_experience + (route.miles / 100000), 2)
    player.days_since_home += route.days

    # Advance days
    for _ in range(route.days):
        advance_day(player)

    print(f"\n  Cash now: {money(player.cash)}")
    print(f"  Reputation: {player.reputation}/100")
    print(f"  Miles total: {player.miles_driven_total:,}")
    pause()

# ─────────────────────────────────────────────
# REST DAY
# ─────────────────────────────────────────────

def rest_day(player: Player):
    clear()
    header("REST DAY")
    print("  You're taking the day off.\n")
    options = [
        "Sleep in — recover fatigue fully",
        "Work out — improve health",
        "Call family / spend time with loved ones",
        "Study for next CDL endorsement / watch tutorials",
        "Go out with friends",
        "Work on your truck (if you own one)",
    ]
    if not player.trucks:
        options.pop(5)

    idx = choose(options, "How do you spend the day?")

    if idx == 0:
        fatigue_loss = random.randint(30, 50)
        player.fatigue = max(0, player.fatigue - fatigue_loss)
        player.health = min(100, player.health + 5)
        print(f"\n  You sleep well. Fatigue -{fatigue_loss}. Health +5.")
    elif idx == 1:
        player.health = min(100, player.health + 15)
        player.stress = max(0, player.stress - 10)
        player.fatigue = min(100, player.fatigue + 10)
        print("\n  Great workout. Health +15, Stress -10.")
    elif idx == 2:
        player.family_rel = min(100, player.family_rel + 15)
        player.happiness = min(100, player.happiness + 10)
        player.days_since_home = 0
        print("\n  Quality time with family. Relationship +15, Happiness +10.")
    elif idx == 3:
        player.reputation = min(100, player.reputation + 2)
        player.years_experience = round(player.years_experience + 0.05, 2)
        print("\n  You studied new routes and regulations. Reputation +2.")
    elif idx == 4:
        cost = random.randint(40, 120)
        player.cash -= cost
        player.social = min(100, player.social + 15)
        player.happiness = min(100, player.happiness + 10)
        player.stress = max(0, player.stress - 15)
        print(f"\n  Good times! Spent {money(cost)}. Happiness +10, Stress -15.")
    else:
        if player.trucks:
            t = player.trucks[0]
            cost = random.randint(100, 400)
            player.cash -= cost
            t.condition = min(100, t.condition + 15)
            print(f"\n  You work on your truck. Spent {money(cost)}, Condition +15.")

    advance_day(player)
    pause()

# ─────────────────────────────────────────────
# FINANCIAL MENU
# ─────────────────────────────────────────────

def financial_menu(player: Player):
    while True:
        clear()
        header("FINANCIAL DECISIONS")
        print(f"  Cash:         {money(player.cash)}")
        print(f"  Debt:         {money(player.debt)}")
        print(f"  Net worth:    {money(player.cash - player.debt)}")
        print(f"  Credit score: {player.credit_score}")
        print(f"  Monthly in:   {money(player.monthly_salary if not player.trucks else 0)} salary")
        print(f"  Monthly out:  ~{money(player.monthly_expenses)} living expenses")
        print()
        options = [
            "Buy a truck (see market)",
            f"Pay down debt ({money(player.debt)} remaining)",
            "Take out a personal loan",
            "Review truck payments & maintenance",
            "Back",
        ]
        idx = choose(options, "Financial action")

        if idx == 0:
            buy_truck_menu(player)
        elif idx == 1:
            pay_debt(player)
        elif idx == 2:
            take_loan(player)
        elif idx == 3:
            review_truck_costs(player)
        elif idx == 4:
            break

def buy_truck_menu(player: Player):
    clear()
    show_truck_market(player)
    options = [t.name for t in TRUCK_MARKET] + ["Cancel"]
    idx = choose(options, "Which truck?")
    if idx == len(TRUCK_MARKET):
        return

    truck = TRUCK_MARKET[idx]
    down_payment = int(truck.purchase_price * 0.15)

    clear()
    header(f"PURCHASE: {truck.name}")
    print(f"  Price:         {money(truck.purchase_price)}")
    print(f"  Down payment:  {money(down_payment)} (15%)")
    print(f"  Monthly loan:  {money(truck.monthly_payment)}")
    print(f"  Maintenance:   ~{money(truck.maintenance_cost)}/month")
    print(f"  Your cash:     {money(player.cash)}")
    print(f"  Credit score:  {player.credit_score}")
    print()

    if player.credit_score < 580:
        print("  DENIED — Credit score too low (need 580+).")
        pause()
        return
    if player.cash < down_payment:
        print(f"  You can't afford the down payment. Need {money(down_payment - player.cash)} more.")
        pause()
        return

    confirm = choose(["Yes, buy it!", "No, not yet"], "Confirm purchase?")
    if confirm == 1:
        return

    player.cash -= down_payment
    import copy
    new_truck = copy.deepcopy(truck)
    new_truck.loan_remaining = truck.purchase_price - down_payment
    new_truck.is_paid_off = False
    player.trucks.append(new_truck)
    player.credit_score = max(0, player.credit_score - 10)  # new hard inquiry

    print(f"\n  Congratulations! You now own a {truck.name}!")
    print(f"  Down payment: {money(down_payment)} paid.")
    if len(player.trucks) == 1:
        print("\n  You're now an OWNER-OPERATOR. The real hustle begins.")
        player.employer = "Self-Employed"
    pause()

def pay_debt(player: Player):
    clear()
    header("PAY DOWN DEBT")
    if player.debt <= 0:
        print("  You have no debt. ")
        pause()
        return
    print(f"  Current debt: {money(player.debt)}")
    print(f"  Your cash:    {money(player.cash)}")
    print()
    options = [
        f"Pay $500",
        f"Pay $1,000",
        f"Pay $2,500",
        f"Pay off everything ({money(player.debt)})",
        "Cancel",
    ]
    idx = choose(options, "Payment amount")
    amounts = [500, 1000, 2500, player.debt, 0]
    amount = amounts[idx]
    if amount == 0 or idx == 4:
        return
    if player.cash < amount:
        print(f"  Not enough cash. You have {money(player.cash)}.")
        pause()
        return
    player.cash -= amount
    player.debt = max(0, player.debt - amount)
    credit_gain = min(20, amount // 500)
    player.credit_score = min(850, player.credit_score + credit_gain)
    print(f"\n  Paid {money(amount)}. Debt remaining: {money(player.debt)}.")
    print(f"  Credit score improved by {credit_gain} → {player.credit_score}")
    pause()

def take_loan(player: Player):
    clear()
    header("PERSONAL LOAN")
    print(f"  Credit score: {player.credit_score}")
    print()
    if player.credit_score < 550:
        print("  No lender will approve you at this credit score. Build credit first.")
        pause()
        return
    max_loan = min(25000, player.credit_score * 30)
    print(f"  Max available: {money(max_loan)}")
    options = ["Borrow $2,000", "Borrow $5,000", "Borrow $10,000", f"Borrow max ({money(max_loan)})", "Cancel"]
    amounts = [2000, 5000, 10000, max_loan, 0]
    idx = choose(options, "Loan amount")
    amount = amounts[idx]
    if amount == 0:
        return
    if amount > max_loan:
        print("  Amount exceeds your limit.")
        pause()
        return
    player.cash += amount
    player.debt += int(amount * 1.12)  # 12% interest added to total debt
    player.credit_score = max(0, player.credit_score - 8)
    print(f"\n  {money(amount)} deposited. You owe {money(int(amount*1.12))} back (12% rate).")
    pause()

def review_truck_costs(player: Player):
    clear()
    header("TRUCK COSTS SUMMARY")
    if not player.trucks:
        print("  You don't own any trucks yet.")
        pause()
        return
    total_monthly = 0
    for t in player.trucks:
        print(f"  {t.name}")
        print(f"    Loan payment: {money(t.monthly_payment)}/month")
        print(f"    Maintenance:  {money(t.maintenance_cost)}/month")
        print(f"    Condition:    {t.condition}/100")
        print(f"    Loan left:    {money(t.loan_remaining)}")
        if t.driver_name:
            print(f"    Driver salary: {money(t.driver_monthly_salary)}/month")
        print()
        total_monthly += t.monthly_payment + t.maintenance_cost + (t.driver_monthly_salary if t.driver_name else 0)
    print(f"  Total fleet costs: {money(total_monthly)}/month")
    pause()

# ─────────────────────────────────────────────
# PERSONAL LIFE MENU
# ─────────────────────────────────────────────

def personal_menu(player: Player):
    while True:
        clear()
        header("PERSONAL LIFE")
        print(f"  Health:       {player.health}/100  [{stat_color(player.health)}]")
        print(f"  Happiness:    {player.happiness}/100  [{stat_color(player.happiness)}]")
        print(f"  Stress:       {player.stress}/100")
        print(f"  Family rel:   {player.family_rel}/100  [{stat_color(player.family_rel)}]")
        print(f"  Social life:  {player.social}/100")
        print(f"  Days from home: {player.days_since_home}")
        married = "Yes" if player.has_spouse else "No"
        print(f"  Married: {married}  |  Kids: {player.num_kids}")
        print()

        options = [
            "See a doctor (improve health)",
            "Gym membership decision",
            "Date / relationship",
            "Have a child (if married)",
            "Call / visit family",
            "See a therapist (reduce stress)",
            "Life insurance / emergency fund",
            "Back",
        ]
        if not player.has_spouse:
            options[2] = "Date / find a partner"
        if not player.has_spouse or player.has_kids:
            options[3] = "Start a family (requires spouse)"

        idx = choose(options, "Personal choice")

        if idx == 0:
            see_doctor(player)
        elif idx == 1:
            gym_decision(player)
        elif idx == 2:
            relationship_event(player)
        elif idx == 3:
            family_event(player)
        elif idx == 4:
            visit_family(player)
        elif idx == 5:
            see_therapist(player)
        elif idx == 6:
            emergency_fund(player)
        elif idx == 7:
            break

def see_doctor(player: Player):
    clear()
    header("DOCTOR VISIT")
    cost = random.randint(150, 400)
    print(f"  Cost: {money(cost)}")
    if player.cash < cost:
        print("  Can't afford it right now.")
        pause()
        return
    confirm = choose(["Yes, go to the doctor", "Skip it"], "Confirm?")
    if confirm == 1:
        return
    player.cash -= cost
    gain = random.randint(15, 30)
    player.health = min(100, player.health + gain)
    player.stress = max(0, player.stress - 10)
    print(f"\n  Doctor visit done. Health +{gain}, Stress -10.")
    pause()

def gym_decision(player: Player):
    clear()
    header("GYM")
    cost = 50
    print(f"  Monthly gym membership: {money(cost)}/month")
    print("  Regular exercise improves health and reduces stress daily.")
    idx = choose(["Sign up for gym", "Work out at home (free, less effective)", "Skip"], "Choice")
    if idx == 0:
        if player.cash < cost:
            print("  Can't afford it.")
            pause()
            return
        player.cash -= cost
        player.health = min(100, player.health + 10)
        player.stress = max(0, player.stress - 12)
        print("\n  Gym session! Health +10, Stress -12.")
    elif idx == 1:
        player.health = min(100, player.health + 5)
        player.stress = max(0, player.stress - 5)
        print("\n  Home workout done. Health +5, Stress -5.")
    pause()

def relationship_event(player: Player):
    clear()
    if player.has_spouse:
        header("TIME WITH PARTNER")
        cost = random.randint(50, 200)
        print(f"  Date night? Cost: {money(cost)}")
        idx = choose(["Go on a date", "Stay home together (free)", "Skip"], "Choice")
        if idx == 0 and player.cash >= cost:
            player.cash -= cost
            player.happiness = min(100, player.happiness + 15)
            player.family_rel = min(100, player.family_rel + 12)
            player.stress = max(0, player.stress - 10)
            print("\n  Great date night! Happiness +15, Family +12.")
        elif idx == 1:
            player.happiness = min(100, player.happiness + 8)
            player.family_rel = min(100, player.family_rel + 8)
            print("\n  Quiet night in. Happiness +8, Family +8.")
        else:
            player.family_rel = max(0, player.family_rel - 5)
            print("\n  Your partner is disappointed you didn't make time.")
    else:
        header("DATING")
        cost = random.randint(60, 150)
        print(f"  Go out on a date? Cost: {money(cost)}")
        idx = choose(["Go on a date", "Stay home (save money)", "Download a dating app"], "Choice")
        if idx == 0 and player.cash >= cost:
            player.cash -= cost
            player.social = min(100, player.social + 10)
            player.happiness = min(100, player.happiness + 8)
            if random.random() < 0.2 and player.happiness > 60:
                player.has_spouse = True
                print("\n  You really hit it off. You're in a relationship now!")
            else:
                print("\n  Nice date. Maybe something will come of it.")
        elif idx == 2:
            player.social = min(100, player.social + 5)
            print("\n  Profile set up. We'll see what happens.")
    pause()

def family_event(player: Player):
    clear()
    header("FAMILY PLANNING")
    if not player.has_spouse:
        print("  You need a partner first.")
        pause()
        return
    if player.has_kids and player.num_kids >= 3:
        print("  You already have 3 kids — that's a full crew!")
        pause()
        return
    monthly_kid_cost = 800
    print(f"  Having a child adds ~{money(monthly_kid_cost)}/month in expenses.")
    print(f"  Current monthly expenses: {money(player.monthly_expenses)}")
    idx = choose(["Yes, start a family!", "Not yet"], "Decision")
    if idx == 0:
        player.has_kids = True
        player.num_kids += 1
        player.monthly_expenses += monthly_kid_cost
        player.happiness = min(100, player.happiness + 20)
        player.stress = min(100, player.stress + 15)
        print(f"\n  Congratulations! You have a child. Monthly expenses +{money(monthly_kid_cost)}.")
    pause()

def visit_family(player: Player):
    clear()
    header("FAMILY TIME")
    player.family_rel = min(100, player.family_rel + 12)
    player.happiness = min(100, player.happiness + 8)
    player.days_since_home = 0
    print("  You call / visit family. They're happy to hear from you.")
    print("  Family relationship +12, Happiness +8.")
    pause()

def see_therapist(player: Player):
    clear()
    header("THERAPY SESSION")
    cost = 120
    print(f"  Session cost: {money(cost)}")
    if player.cash < cost:
        print("  Can't afford it right now.")
        pause()
        return
    confirm = choose(["Book a session", "Skip"], "Confirm?")
    if confirm == 1:
        return
    player.cash -= cost
    stress_drop = random.randint(20, 35)
    player.stress = max(0, player.stress - stress_drop)
    player.happiness = min(100, player.happiness + 8)
    print(f"\n  Good session. Stress -{stress_drop}, Happiness +8.")
    pause()

def emergency_fund(player: Player):
    clear()
    header("EMERGENCY FUND / INSURANCE")
    print("  Having savings buffers unexpected events.")
    print(f"  Current cash: {money(player.cash)}")
    print()
    idx = choose([
        "Transfer $1,000 to emergency savings",
        "Buy life insurance ($50/month deducted from expenses)",
        "Buy health insurance upgrade ($80/month)",
        "Back",
    ], "Choice")
    if idx == 0:
        if player.cash >= 1000:
            player.cash -= 1000
            player.stress = max(0, player.stress - 5)
            print("\n  $1,000 set aside. Smart move.")
        else:
            print("  Not enough cash.")
    elif idx == 1:
        player.monthly_expenses += 50
        player.health = min(100, player.health + 3)
        print("\n  Life insurance added. Monthly expenses +$50.")
    elif idx == 2:
        player.monthly_expenses += 80
        player.health = min(100, player.health + 5)
        print("\n  Better health plan active. Monthly expenses +$80.")
    pause()

# ─────────────────────────────────────────────
# FLEET MANAGEMENT
# ─────────────────────────────────────────────

def fleet_management(player: Player):
    while True:
        clear()
        header("FLEET MANAGEMENT")
        for i, t in enumerate(player.trucks):
            driver = "YOU" if t.driver_name is None else t.driver_name
            paid = "Paid off" if t.is_paid_off else f"Loan: {money(t.loan_remaining)}"
            print(f"  [{i+1}] {t.name}")
            print(f"       Condition: {t.condition}/100 | Driver: {driver} | {paid}")
        print()
        options = []
        options.append("Hire a driver for an idle truck")
        options.append("Schedule maintenance for a truck")
        options.append("Sell a truck")
        options.append("Pay off a truck loan early")
        options.append("Back")

        idx = choose(options, "Fleet action")

        if idx == 0:
            idle = [t for t in player.trucks if t.driver_name is None and player.trucks.index(t) != 0]
            # If only one truck and player drives it, all may have drivers
            if not idle and len(player.trucks) > 1:
                print("\n  All trucks already have drivers.")
                pause()
            elif len(player.trucks) == 1:
                print("\n  You only have your own truck. Buy more trucks to hire drivers.")
                pause()
            else:
                hire_driver(player, idle[0])
        elif idx == 1:
            maintain_truck(player)
        elif idx == 2:
            sell_truck(player)
        elif idx == 3:
            payoff_truck(player)
        elif idx == 4:
            break

def maintain_truck(player: Player):
    clear()
    header("TRUCK MAINTENANCE")
    for i, t in enumerate(player.trucks):
        print(f"  [{i+1}] {t.name} — Condition: {t.condition}/100")
    print()
    choice = choose([t.name for t in player.trucks] + ["Cancel"], "Which truck?")
    if choice == len(player.trucks):
        return
    t = player.trucks[choice]
    cost = int((100 - t.condition) * 25)
    if cost < 200:
        cost = 200
    print(f"\n  Full service for {t.name}: {money(cost)}")
    confirm = choose(["Schedule it", "Cancel"], "Confirm?")
    if confirm == 1:
        return
    if player.cash < cost:
        print("  Not enough cash.")
        pause()
        return
    player.cash -= cost
    t.condition = min(100, t.condition + 25)
    print(f"\n  Maintenance done. Condition improved to {t.condition}/100.")
    pause()

def sell_truck(player: Player):
    clear()
    header("SELL A TRUCK")
    for i, t in enumerate(player.trucks):
        value = int(t.purchase_price * (t.condition / 100) * 0.75)
        print(f"  [{i+1}] {t.name} — Est. value: {money(value)} | Loan: {money(t.loan_remaining)}")
    print()
    choice = choose([t.name for t in player.trucks] + ["Cancel"], "Which truck?")
    if choice == len(player.trucks):
        return
    t = player.trucks[choice]
    value = int(t.purchase_price * (t.condition / 100) * 0.75)
    net = value - t.loan_remaining
    print(f"\n  Sell {t.name} for ~{money(value)}?")
    print(f"  Loan payoff: {money(t.loan_remaining)}  →  Net: {money(net)}")
    if net < 0:
        print("  WARNING: You'd still owe money after the sale!")
    confirm = choose(["Yes, sell it", "No"], "Confirm?")
    if confirm == 1:
        return
    player.trucks.remove(t)
    player.cash += net
    if net < 0:
        player.debt += abs(net)
    print(f"\n  Sold! Net gain: {money(net)}.")
    pause()

def payoff_truck(player: Player):
    clear()
    header("PAY OFF TRUCK LOAN")
    financed = [t for t in player.trucks if not t.is_paid_off]
    if not financed:
        print("  All trucks are paid off!")
        pause()
        return
    for i, t in enumerate(financed):
        print(f"  [{i+1}] {t.name} — Remaining: {money(t.loan_remaining)}")
    choice = choose([t.name for t in financed] + ["Cancel"], "Which truck?")
    if choice == len(financed):
        return
    t = financed[choice]
    if player.cash < t.loan_remaining:
        print(f"  Not enough cash. Need {money(t.loan_remaining - player.cash)} more.")
        pause()
        return
    confirm = choose([f"Pay off {money(t.loan_remaining)}", "Cancel"], "Confirm?")
    if confirm == 1:
        return
    player.cash -= t.loan_remaining
    t.loan_remaining = 0
    t.monthly_payment = 0
    t.is_paid_off = True
    player.credit_score = min(850, player.credit_score + 15)
    print(f"\n  {t.name} is fully paid off! Credit score +15.")
    pause()

# ─────────────────────────────────────────────
# STATS SCREEN
# ─────────────────────────────────────────────

def show_stats(player: Player):
    clear()
    header("FULL STATS")
    print(f"  Name:            {player.name}, age {player.age}")
    print(f"  Date:            Day {player.day}, Month {player.month}, Year {player.year}")
    print(f"  Career:          {career_phase(player)}")
    print(f"  Experience:      {player.years_experience:.1f} years")
    print(f"  CDL Class:       {player.cdl_class}")
    print()
    print(f"  Cash:            {money(player.cash)}")
    print(f"  Debt:            {money(player.debt)}")
    print(f"  Net worth:       {money(player.cash - player.debt)}")
    print(f"  Credit score:    {player.credit_score}")
    print()
    print(f"  Miles driven:    {player.miles_driven_total:,}")
    print(f"  Deliveries:      {player.deliveries_completed} completed, {player.deliveries_failed} failed")
    print(f"  Violations:      {player.violations}")
    print()
    bar("Health", player.health)
    bar("Fatigue", player.fatigue)
    bar("Happiness", player.happiness)
    bar("Stress", player.stress)
    bar("Reputation", player.reputation)
    bar("Family", player.family_rel)
    bar("Social", player.social)
    print()
    if player.has_spouse:
        fam = f"Married | {player.num_kids} kid(s)" if player.has_kids else "Married"
        print(f"  Family status:   {fam}")
    else:
        print("  Family status:   Single")
    print(f"  Days from home:  {player.days_since_home}")
    print()
    print(f"  Trucks owned:    {len(player.trucks)}")
    for t in player.trucks:
        print(f"    • {t.name} — Condition {t.condition}/100 — {'Paid off' if t.is_paid_off else f'Loan: {money(t.loan_remaining)}'}")
    pause()

# ─────────────────────────────────────────────
# DAY / MONTH ADVANCE
# ─────────────────────────────────────────────

def advance_day(player: Player):
    player.day += 1

    # Natural stat decay / accumulation
    if player.stress > 50:
        player.health = max(0, player.health - 1)
    if player.fatigue > 70:
        player.health = max(0, player.health - 1)
    if player.days_since_home > 14:
        player.family_rel = max(0, player.family_rel - 1)
        player.happiness = max(0, player.happiness - 1)
    player.stress = min(100, player.stress + 2)

    if player.day > DAYS_IN_MONTH:
        player.day = 1
        advance_month(player)

def advance_month(player: Player):
    clear()
    header(f"END OF MONTH — Month {player.month}, Year {player.year}")

    player.month += 1
    if player.month > MONTHS_IN_YEAR:
        player.month = 1
        player.year += 1
        player.age += 1
        print(f"  HAPPY NEW YEAR! You are now {player.age} years old.")

    # Salary (company driver)
    if not player.trucks:
        salary_net = player.monthly_salary - player.monthly_expenses
        player.cash += salary_net
        print(f"  Company salary:   +{money(player.monthly_salary)}")
        print(f"  Living expenses:  -{money(player.monthly_expenses)}")
        print(f"  Net this month:   {money(salary_net)}")
    else:
        # Owner-operator: pay expenses + truck costs
        truck_costs = sum(t.monthly_payment + t.maintenance_cost + t.driver_monthly_salary for t in player.trucks if t.driver_name is not None or player.trucks.index(t) == 0)
        total_out = player.monthly_expenses + truck_costs
        print(f"  Driving revenue:  +{money(player.month_revenue)}")
        print(f"  Living expenses:  -{money(player.monthly_expenses)}")
        print(f"  Truck costs:      -{money(truck_costs)}")
        net = player.month_revenue - total_out
        player.cash += net
        print(f"  Net this month:   {money(net)}")

        # Fleet events
        if len(player.trucks) > 1:
            print()
            print("  FLEET REPORT:")
            msgs = fleet_monthly_events(player)
            for m in msgs:
                print(m)

        # Update truck loans
        for t in player.trucks:
            if not t.is_paid_off:
                t.loan_remaining = max(0, t.loan_remaining - t.monthly_payment)
                if t.loan_remaining == 0:
                    t.is_paid_off = True
                    print(f"\n  {t.name} is NOW PAID OFF!")

    # Aging trucks
    for t in player.trucks:
        t.age_years = round(t.age_years + 1/12, 2)
        t.condition = max(0, t.condition - random.randint(1, 3))

    # Debt interest
    if player.debt > 0:
        interest = int(player.debt * 0.01)
        player.debt += interest
        print(f"  Debt interest:    +{money(interest)} (debt now {money(player.debt)})")

    # Credit score slow improvement
    if player.debt < 5000:
        player.credit_score = min(850, player.credit_score + 2)

    # Reset monthly tracking
    player.month_revenue = 0
    player.month_expenses_paid = player.monthly_expenses
    player.week_miles = 0

    # Check win condition
    if len(player.trucks) >= 6:
        print()
        print("  ★ ★ ★  FLEET MILESTONE: 6+ TRUCKS!  ★ ★ ★")
        print("  You're a legitimate fleet owner. Keep growing!")

    # Cash warning
    if player.cash < 0:
        print(f"\n  WARNING: You're {money(abs(player.cash))} in the red!")
        player.stress = min(100, player.stress + 25)
        player.happiness = max(0, player.happiness - 15)
        player.debt += abs(player.cash)
        player.cash = 0

    pause("Press Enter to start next month...")

# ─────────────────────────────────────────────
# SAVE / LOAD
# ─────────────────────────────────────────────

def save_game(player: Player):
    data = asdict(player)
    # Convert trucks list (dataclasses) to dicts — asdict handles nested
    with open(SAVE_FILE, "w") as f:
        json.dump({"version": GAME_VERSION, "player": data}, f, indent=2)
    print("  Game saved.")

def load_game() -> Optional[Player]:
    if not os.path.exists(SAVE_FILE):
        return None
    try:
        with open(SAVE_FILE) as f:
            data = json.load(f)
        pd = data["player"]
        # Reconstruct trucks
        trucks = [Truck(**t) for t in pd.pop("trucks", [])]
        player = Player(**pd)
        player.trucks = trucks
        return player
    except Exception as e:
        print(f"  Save file error: {e}. Starting fresh.")
        return None

# ─────────────────────────────────────────────
# NEW GAME SETUP
# ─────────────────────────────────────────────

def new_game() -> Player:
    clear()
    header("TRUCKER LIFE SIMULATION")
    print("  You're a CDL-A driver working for BigRig Logistics.")
    print("  Your dream: own your own trucks. Build a fleet. Be your own boss.")
    print("  Manage your money, your health, your family, and your reputation.")
    print("  Every decision counts — on and off the road.")
    print()

    name = input("  Enter your trucker name: ").strip() or "Driver"
    print()

    idx = choose([
        "Young & broke (Age 22 | Cash $400 | Debt $18k | 6mo experience)",
        "Mid-career (Age 30 | Cash $800 | Debt $12k | 2yr experience)  [Recommended]",
        "Veteran driver (Age 40 | Cash $2,000 | Debt $5k | 8yr experience)",
    ], "Choose your starting profile")

    player = Player(name=name)

    if idx == 0:
        player.age = 22
        player.cash = 400
        player.debt = 18000
        player.years_experience = 0.5
        player.credit_score = 580
        player.monthly_salary = 3800
        player.reputation = 35
    elif idx == 1:
        pass  # defaults
    else:
        player.age = 40
        player.cash = 2000
        player.debt = 5000
        player.years_experience = 8.0
        player.credit_score = 680
        player.monthly_salary = 4800
        player.reputation = 65

    print()
    print(f"  Welcome, {player.name}. Time to make your mark on the open road.")
    pause("Press Enter to start your first day...")
    return player

# ─────────────────────────────────────────────
# MAIN LOOP
# ─────────────────────────────────────────────

def main_menu() -> str:
    clear()
    header("TRUCKER LIFE SIMULATION")
    print("  A text-based life & business sim")
    print()
    save_exists = os.path.exists(SAVE_FILE)
    options = []
    if save_exists:
        options.append("Continue saved game")
    options.append("New game")
    options.append("Quit")
    idx = choose(options, "Main menu")
    chosen = options[idx]
    if "Continue" in chosen:
        return "load"
    elif "New" in chosen:
        return "new"
    return "quit"

def game_loop(player: Player):
    while True:
        try:
            morning_phase(player)
            # Auto-save every 7 days
            if player.day % 7 == 0:
                save_game(player)

            # Health collapse
            if player.health <= 0:
                clear()
                header("GAME OVER — Health Collapse")
                print("  Chronic fatigue, poor diet, and stress have caught up with you.")
                print("  You're hospitalized and unable to work.")
                print(f"  Final stats — Cash: {money(player.cash)} | Trucks: {len(player.trucks)}")
                pause("Press Enter to return to main menu...")
                if os.path.exists(SAVE_FILE):
                    os.remove(SAVE_FILE)
                return

            # Bankruptcy
            if player.debt > 200000 and player.cash < 500:
                clear()
                header("GAME OVER — Bankruptcy")
                print("  Debt overwhelmed you. Banks repossessed your trucks.")
                print("  You're starting over from scratch.")
                pause("Press Enter to return to main menu...")
                if os.path.exists(SAVE_FILE):
                    os.remove(SAVE_FILE)
                return

        except KeyboardInterrupt:
            clear()
            header("PAUSE MENU")
            idx = choose(["Save and quit", "Quit without saving", "Resume game"], "Choice")
            if idx == 0:
                save_game(player)
                sys.exit(0)
            elif idx == 1:
                sys.exit(0)
            # idx == 2: resume

def main():
    while True:
        action = main_menu()
        if action == "quit":
            print("\n  Safe travels.\n")
            sys.exit(0)
        elif action == "load":
            player = load_game()
            if player is None:
                print("  No save found. Starting new game.")
                player = new_game()
        else:
            player = new_game()

        game_loop(player)

if __name__ == "__main__":
    main()

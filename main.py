import os
import random
from datetime import datetime, timedelta
from typing import Dict, Any, Optional, List

from fastapi import FastAPI, Depends, HTTPException, Header, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from pydantic import BaseModel, Field

from sqlalchemy import (
    create_engine, Column, Integer, String, Float, DateTime,
    ForeignKey, Boolean, Text, JSON
)
from sqlalchemy.orm import sessionmaker, declarative_base, Session, relationship

from passlib.context import CryptContext
from jose import jwt, JWTError
import json

# =========================
# CONFIG
# =========================
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./syndicates.db")
if DATABASE_URL.startswith("postgres://"):
    DATABASE_URL = DATABASE_URL.replace("postgres://", "postgresql://", 1)

JWT_SECRET = os.getenv("JWT_SECRET", "dev-secret-change-me")
JWT_ALG = "HS256"
ADMIN_KEY = os.getenv("ADMIN_KEY", "dev-admin-key-change-me")
FRONTEND_URL = os.getenv("FRONTEND_URL", "http://localhost:5173")

# Database setup
if DATABASE_URL.startswith("sqlite"):
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
else:
    engine = create_engine(DATABASE_URL, pool_pre_ping=True, connect_args={"sslmode": "require"})

SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False)
Base = declarative_base()
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="/token")

# =========================
# GAME DATA (Matching Frontend)
# =========================

DISTRICTS = {
    "downtown": {
        "id": "downtown",
        "name": "Downtown Core",
        "icon": "🏢",
        "color": "#00ffff",
        "type": "Central Hub",
        "danger": 3,
        "income": 5000,
        "description": "The heart of the city. High risk, high reward territory.",
        "markets": ["drugs", "weapons", "info"],
        "position": {"top": "15%", "left": "25%"}
    },
    "industrial": {
        "id": "industrial",
        "name": "Industrial District",
        "icon": "🏭",
        "color": "#ff0040",
        "type": "Manufacturing",
        "danger": 4,
        "income": 3000,
        "description": "Abandoned factories and warehouses. Perfect for storage.",
        "markets": ["weapons", "parts", "chemicals"],
        "position": {"top": "55%", "left": "15%"}
    },
    "financial": {
        "id": "financial",
        "name": "Financial District",
        "icon": "💰",
        "color": "#00ff41",
        "type": "Banking",
        "danger": 5,
        "income": 8000,
        "description": "White collar crime and corporate espionage. The big leagues.",
        "markets": ["data", "corporate", "insider"],
        "position": {"top": "30%", "left": "70%"}
    },
    "docks": {
        "id": "docks",
        "name": "The Docks",
        "icon": "⚓",
        "color": "#bf00ff",
        "type": "Port",
        "danger": 4,
        "income": 4000,
        "description": "Port authority controlled by rival cartel. Dangerous to operate here.",
        "markets": ["import", "smuggling", "humans"],
        "position": {"top": "70%", "left": "60%"}
    },
    "projects": {
        "id": "projects",
        "name": "The Projects",
        "icon": "🏠",
        "color": "#ff8000",
        "type": "Residential",
        "danger": 5,
        "income": 2000,
        "description": "Low income housing turned war zone. Street level operations.",
        "markets": ["drugs", "guns", "protection"],
        "position": {"top": "60%", "left": "40%"}
    },
    "meatpacking": {
        "id": "meatpacking",
        "name": "Meatpacking District",
        "icon": "🥩",
        "color": "#ff00ff",
        "type": "Processing",
        "danger": 5,
        "income": 3500,
        "description": "Cold storage facilities. Useful for... disposal services.",
        "markets": ["disposal", "processing", "organs"],
        "position": {"top": "25%", "left": "50%"}
    }
}

CRIMES = [
    {
        "id": "extortion",
        "name": "EXTORTION RACKET",
        "icon": "💀",
        "desc": "Collect protection money from local businesses",
        "risk": "MEDIUM",
        "risk_level": 2,
        "payout": [500, 1500],
        "heat": 10,
        "energy": 15,
        "crew_required": 0,
        "requirements": []
    },
    {
        "id": "armedrobbery",
        "name": "ARMED ROBBERY",
        "icon": "🔫",
        "desc": "Hit a liquor store or small bank branch",
        "risk": "HIGH",
        "risk_level": 3,
        "payout": [2000, 5000],
        "heat": 25,
        "energy": 25,
        "crew_required": 0,
        "requirements": ["weapon"]
    },
    {
        "id": "hijacking",
        "name": "TRUCK HIJACKING",
        "icon": "🚛",
        "desc": "Ambush transport vehicles on the highway",
        "risk": "HIGH",
        "risk_level": 3,
        "payout": [5000, 12000],
        "heat": 30,
        "energy": 35,
        "crew_required": 3,
        "requirements": []
    },
    {
        "id": "hit",
        "name": "CONTRACT KILLING",
        "icon": "🎯",
        "desc": "Professional assassination. No witnesses.",
        "risk": "EXTREME",
        "risk_level": 4,
        "payout": [10000, 25000],
        "heat": 50,
        "energy": 40,
        "crew_required": 0,
        "requirements": ["weapon"]
    },
    {
        "id": "kidnap",
        "name": "KIDNAPPING",
        "icon": "⛓️",
        "desc": "Snatch a high-value target for ransom",
        "risk": "EXTREME",
        "risk_level": 4,
        "payout": [50000, 100000],
        "heat": 60,
        "energy": 50,
        "crew_required": 5,
        "requirements": ["safehouse"]
    },
    {
        "id": "heist",
        "name": "CASINO HEIST",
        "icon": "🏦",
        "desc": "The big score. High security target.",
        "risk": "MAXIMUM",
        "risk_level": 5,
        "payout": [100000, 500000],
        "heat": 80,
        "energy": 80,
        "crew_required": 10,
        "requirements": ["weapon", "inside_man"]
    }
]

BLACK_MARKET = {
    "drugs": [
        {"id": "weed", "name": "Street Weed", "icon": "🌿", "basePrice": 50, "volatility": 0.3},
        {"id": "coke", "name": "Pure Cocaine", "icon": "❄️", "basePrice": 300, "volatility": 0.5},
        {"id": "heroin", "name": "Black Tar H", "icon": "🖤", "basePrice": 500, "volatility": 0.4},
        {"id": "meth", "name": "Crystal Blue", "icon": "💎", "basePrice": 400, "volatility": 0.6},
        {"id": "fentanyl", "name": "China White", "icon": "☠️", "basePrice": 1000, "volatility": 0.8}
    ],
    "weapons": [
        {"id": "glock", "name": "Stolen Glock", "icon": "🔫", "basePrice": 800, "volatility": 0.2, "damage": 15},
        {"id": "ak47", "name": "AK-47", "icon": "🔫", "basePrice": 2500, "volatility": 0.3, "damage": 35},
        {"id": "sniper", "name": "Sniper Rifle", "icon": "🎯", "basePrice": 8000, "volatility": 0.4, "damage": 80},
        {"id": "rpg", "name": "RPG-7", "icon": "💥", "basePrice": 25000, "volatility": 0.5, "damage": 200}
    ],
    "organs": [
        {"id": "kidney", "name": "Human Kidney", "icon": "🫘", "basePrice": 50000, "volatility": 0.2},
        {"id": "liver", "name": "Fresh Liver", "icon": "🫁", "basePrice": 75000, "volatility": 0.3},
        {"id": "heart", "name": "Donor Heart", "icon": "🫀", "basePrice": 150000, "volatility": 0.4},
        {"id": "eyes", "name": "Cornea Pair", "icon": "👁️", "basePrice": 30000, "volatility": 0.2}
    ],
    "info": [
        {"id": "bankcodes", "name": "Bank Codes", "icon": "🏦", "basePrice": 10000, "volatility": 0.5},
        {"id": "identity", "name": "Clean Identity", "icon": "🆔", "basePrice": 5000, "volatility": 0.3},
        {"id": "blackmail", "name": "Blackmail Material", "icon": "📁", "basePrice": 15000, "volatility": 0.6},
        {"id": "codes", "name": "Security Codes", "icon": "🔐", "basePrice": 8000, "volatility": 0.4}
    ]
}

CREW_ROLES = {
    "enforcer": {"name": "Enforcer", "combat_bonus": 10, "desc": "Heavy hitter for combat operations"},
    "hacker": {"name": "Hacker", "intel_bonus": 15, "desc": "Cyber warfare and security bypass"},
    "infiltrator": {"name": "Infiltrator", "stealth_bonus": 15, "desc": "Silent entry and extraction"},
    "driver": {"name": "Driver", "escape_bonus": 20, "desc": "Getaway specialist"},
    "doc": {"name": "Doc", "heal_bonus": 25, "desc": "Field medic and cyberware installer"},
    "face": {"name": "Face", "social_bonus": 20, "desc": "Negotiation and distraction"}
}

# =========================
# DATABASE MODELS
# =========================
class PlayerDB(Base):
    __tablename__ = "players"

    id = Column(Integer, primary_key=True, index=True)
    username = Column(String(50), unique=True, index=True, nullable=False)
    password_hash = Column(String(255), nullable=False)
    
    # Core Stats
    health = Column(Integer, default=100)
    max_health = Column(Integer, default=100)
    money = Column(Float, default=5000.0)
    energy = Column(Integer, default=100)
    max_energy = Column(Integer, default=100)
    heat = Column(Integer, default=0)
    reputation = Column(Integer, default=100)
    level = Column(Integer, default=1)
    experience = Column(Integer, default=0)
    
    # Location
    location = Column(String(50), default="downtown")
    
    # Combat Stats
    strength = Column(Integer, default=5)
    agility = Column(Integer, default=5)
    intelligence = Column(Integer, default=5)
    charisma = Column(Integer, default=5)
    
    # Equipment
    equipped_weapon = Column(String(50), nullable=True)
    
    # Crew Management
    crew_size = Column(Integer, default=5)
    crew_morale = Column(Integer, default=80)
    
    # Turf Control (JSON)
    controlled_turfs = Column(JSON, default=list)
    
    created_at = Column(DateTime, default=datetime.utcnow)
    last_active = Column(DateTime, default=datetime.utcnow)

    # Relationships
    inventory = relationship("InventoryDB", back_populates="player", cascade="all, delete-orphan")
    crew = relationship("CrewDB", back_populates="player", cascade="all, delete-orphan")
    market_prices = relationship("MarketPriceDB", back_populates="player", uselist=False, cascade="all, delete-orphan")


class InventoryDB(Base):
    __tablename__ = "inventory"
    
    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), index=True)
    item_type = Column(String(20))  # drug, weapon, organ, info
    item_id = Column(String(50))
    quantity = Column(Integer, default=1)
    acquired_at = Column(DateTime, default=datetime.utcnow)
    
    player = relationship("PlayerDB", back_populates="inventory")


class CrewDB(Base):
    __tablename__ = "crew"
    
    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), index=True)
    name = Column(String(50))
    role = Column(String(20))
    skill = Column(Integer, default=50)
    loyalty = Column(Integer, default=80)
    status = Column(String(20), default="active")  # active, injured, dead
    experience = Column(Integer, default=0)
    
    player = relationship("PlayerDB", back_populates="crew")


class MarketPriceDB(Base):
    __tablename__ = "market_prices"
    
    id = Column(Integer, primary_key=True)
    player_id = Column(Integer, ForeignKey("players.id"), unique=True)
    prices = Column(JSON, default=dict)  # {category: {item_id: current_price}}
    last_update = Column(DateTime, default=datetime.utcnow)
    
    player = relationship("PlayerDB", back_populates="market_prices")


class PvPMatchDB(Base):
    __tablename__ = "pvp_matches"
    
    id = Column(Integer, primary_key=True)
    attacker = Column(String(50), index=True)
    defender = Column(String(50), index=True)
    status = Column(String(20), default="pending")  # pending, active, completed
    winner = Column(String(50), nullable=True)
    attacker_hp = Column(Integer, default=100)
    defender_hp = Column(Integer, default=100)
    turn = Column(String(50))  # username of whose turn
    log = Column(Text, default="[]")  # JSON array of actions
    created_at = Column(DateTime, default=datetime.utcnow)
    resolved_at = Column(DateTime, nullable=True)


Base.metadata.create_all(bind=engine)


# =========================
# FASTAPI APP
# =========================
app = FastAPI(title="City of Syndicates API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=[FRONTEND_URL, "http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# =========================
# HELPERS
# =========================
def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def hash_password(pw: str) -> str:
    return pwd_context.hash(pw)


def verify_password(pw: str, hashed: str) -> bool:
    return pwd_context.verify(pw, hashed)


def make_token(username: str) -> str:
    payload = {"sub": username, "exp": datetime.utcnow() + timedelta(days=7)}
    return jwt.encode(payload, JWT_SECRET, algorithm=JWT_ALG)


def get_current_user(token: str = Depends(oauth2_scheme), db: Session = Depends(get_db)) -> PlayerDB:
    try:
        payload = jwt.decode(token, JWT_SECRET, algorithms=[JWT_ALG])
        username = payload.get("sub")
        if not username:
            raise HTTPException(status_code=401, detail="Invalid token")
    except JWTError:
        raise HTTPException(status_code=401, detail="Invalid token")
    
    player = db.query(PlayerDB).filter(PlayerDB.username == username).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    player.last_active = datetime.utcnow()
    db.commit()
    return player


def generate_market_prices(player: PlayerDB) -> Dict:
    """Generate dynamic market prices based on base prices and random volatility"""
    prices = {}
    for category, items in BLACK_MARKET.items():
        prices[category] = {}
        for item in items:
            base = item["basePrice"]
            vol = item["volatility"]
            # Random fluctuation between -vol% to +vol%
            fluctuation = random.uniform(-vol, vol)
            current_price = int(base * (1 + fluctuation))
            # Trend indicator
            trend = "up" if fluctuation > 0.05 else "down" if fluctuation < -0.05 else "stable"
            prices[category][item["id"]] = {
                "price": current_price,
                "trend": trend,
                "base": base
            }
    return prices


def get_or_create_market(db: Session, player: PlayerDB) -> Dict:
    """Get current market prices, regenerate if older than 5 minutes"""
    market = db.query(MarketPriceDB).filter(MarketPriceDB.player_id == player.id).first()
    
    if not market:
        prices = generate_market_prices(player)
        market = MarketPriceDB(player_id=player.id, prices=prices, last_update=datetime.utcnow())
        db.add(market)
        db.commit()
        return prices
    
    # Regenerate if stale (5 minutes)
    if datetime.utcnow() - market.last_update > timedelta(minutes=5):
        market.prices = generate_market_prices(player)
        market.last_update = datetime.utcnow()
        db.commit()
    
    return market.prices


def create_default_crew(db: Session, player: PlayerDB):
    """Create default crew for new player"""
    default_crew = [
        {"name": "Viper", "role": "enforcer", "skill": 85, "loyalty": 90},
        {"name": "Ghost", "role": "hacker", "skill": 95, "loyalty": 85},
        {"name": "Brick", "role": "enforcer", "skill": 75, "loyalty": 95},
        {"name": "Shadow", "role": "infiltrator", "skill": 90, "loyalty": 80},
        {"name": "Doc", "role": "doc", "skill": 80, "loyalty": 88},
    ]
    
    for member in default_crew:
        db.add(CrewDB(
            player_id=player.id,
            name=member["name"],
            role=member["role"],
            skill=member["skill"],
            loyalty=member["loyalty"]
        ))
    
    player.controlled_turfs = ["downtown", "industrial"]
    db.commit()


def player_to_dict(player: PlayerDB, db: Session) -> Dict:
    """Convert player to frontend-compatible dict"""
    market = get_or_create_market(db, player)
    
    # Format inventory
    inventory_items = []
    for inv in player.inventory:
        item_data = None
        for cat, items in BLACK_MARKET.items():
            for item in items:
                if item["id"] == inv.item_id:
                    item_data = {**item, "category": cat}
                    break
            if item_data:
                break
        
        if item_data:
            inventory_items.append({
                "id": inv.item_id,
                "name": item_data["name"],
                "icon": item_data["icon"],
                "type": inv.item_type,
                "quantity": inv.quantity,
                "price": market.get(inv.item_type, {}).get(inv.item_id, {}).get("price", item_data["basePrice"])
            })
    
    # Format crew
    crew_list = []
    for member in player.crew:
        role_info = CREW_ROLES.get(member.role, {})
        crew_list.append({
            "id": member.id,
            "name": member.name,
            "role": role_info.get("name", member.role),
            "role_id": member.role,
            "skill": member.skill,
            "loyalty": member.loyalty,
            "status": member.status,
            "experience": member.experience
        })
    
    # Get equipped weapon
    weapon = None
    if player.equipped_weapon:
        for cat, items in BLACK_MARKET.items():
            for item in items:
                if item["id"] == player.equipped_weapon:
                    weapon = item
                    break
            if weapon:
                break
    
    return {
        "username": player.username,
        "health": player.health,
        "maxHealth": player.max_health,
        "money": player.money,
        "energy": player.energy,
        "maxEnergy": player.max_energy,
        "heat": player.heat,
        "reputation": player.reputation,
        "level": player.level,
        "experience": player.experience,
        "location": player.location,
        "stats": {
            "strength": player.strength,
            "agility": player.agility,
            "intelligence": player.intelligence,
            "charisma": player.charisma
        },
        "crew": crew_list,
        "crewSize": player.crew_size,
        "crewMorale": player.crew_morale,
        "controlledTurfs": player.controlled_turfs,
        "equippedWeapon": weapon,
        "inventory": inventory_items
    }


# =========================
# SCHEMAS
# =========================
class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=50)
    password: str = Field(min_length=4, max_length=128)


class LoginIn(BaseModel):
    username: str
    password: str


class TravelIn(BaseModel):
    location: str


class CrimeIn(BaseModel):
    crime_id: str


class MarketTransactionIn(BaseModel):
    category: str
    item_id: str
    quantity: int = Field(default=1, ge=1)


class TurfAttackIn(BaseModel):
    turf_id: str


class PvPActionIn(BaseModel):
    match_id: int
    action: str = "attack"


# =========================
# AUTH ENDPOINTS
# =========================
@app.get("/")
def root():
    return {"message": "City of Syndicates API", "version": "2.0"}


@app.post("/register")
def register(data: RegisterIn, db: Session = Depends(get_db)):
    if db.query(PlayerDB).filter(PlayerDB.username == data.username).first():
        raise HTTPException(status_code=400, detail="Username already exists")
    
    player = PlayerDB(
        username=data.username,
        password_hash=hash_password(data.password)
    )
    db.add(player)
    db.commit()
    db.refresh(player)
    
    # Create default crew and turfs
    create_default_crew(db, player)
    
    token = make_token(player.username)
    return {
        "token": token,
        "player": player_to_dict(player, db)
    }


@app.post("/login")
def login(data: LoginIn, db: Session = Depends(get_db)):
    player = db.query(PlayerDB).filter(PlayerDB.username == data.username).first()
    if not player or not verify_password(data.password, player.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    token = make_token(player.username)
    return {
        "token": token,
        "player": player_to_dict(player, db)
    }


@app.post("/token")
def token(form_data: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    player = db.query(PlayerDB).filter(PlayerDB.username == form_data.username).first()
    if not player or not verify_password(form_data.password, player.password_hash):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    access_token = make_token(player.username)
    return {"access_token": access_token, "token_type": "bearer"}


# =========================
# CORE GAME ENDPOINTS
# =========================
@app.get("/player")
def get_player(me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    return {"player": player_to_dict(me, db)}


@app.post("/travel")
def travel(data: TravelIn, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    if data.location not in DISTRICTS:
        raise HTTPException(status_code=404, detail="Location not found")
    
    district = DISTRICTS[data.location]
    
    # Energy cost based on distance (simplified)
    energy_cost = 10
    if me.energy < energy_cost:
        raise HTTPException(status_code=400, detail="Not enough energy")
    
    me.energy -= energy_cost
    me.location = data.location
    db.commit()
    
    return {
        "message": f"Traveled to {district['name']}",
        "location": data.location,
        "player": player_to_dict(me, db)
    }


@app.get("/city")
def get_city(me: PlayerDB = Depends(get_current_user)):
    """Get full city map with current location"""
    return {
        "districts": DISTRICTS,
        "currentLocation": me.location,
        "playerLocation": DISTRICTS[me.location]["position"]
    }


@app.get("/location/{location_id}")
def get_location(location_id: str, me: PlayerDB = Depends(get_current_user)):
    if location_id not in DISTRICTS:
        raise HTTPException(status_code=404, detail="Location not found")
    
    district = DISTRICTS[location_id]
    is_controlled = location_id in (me.controlled_turfs or [])
    
    return {
        "id": location_id,
        "name": district["name"],
        "description": district["description"],
        "danger": district["danger"],
        "income": district["income"],
        "controlled": is_controlled,
        "owner": "Your Crew" if is_controlled else "Enemy Syndicate",
        "markets": district["markets"]
    }


# =========================
# CRIMES & OPERATIONS
# =========================
@app.get("/crimes")
def get_crimes(me: PlayerDB = Depends(get_current_user)):
    """Get available crimes with crew requirements check"""
    available = []
    active_crew = len([c for c in me.crew if c.status == "active"])
    
    for crime in CRIMES:
        can_do = True
        missing = []
        
        if crime["crew_required"] > active_crew:
            can_do = False
            missing.append(f"Need {crime['crew_required']} crew members")
        
        if me.energy < crime["energy"]:
            can_do = False
            missing.append("Not enough energy")
        
        if "weapon" in crime["requirements"] and not me.equipped_weapon:
            can_do = False
            missing.append("Need weapon")
        
        available.append({
            **crime,
            "canDo": can_do,
            "missingRequirements": missing
        })
    
    return {"crimes": available}


@app.post("/crimes/commit")
def commit_crime(data: CrimeIn, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    crime = next((c for c in CRIMES if c["id"] == data.crime_id), None)
    if not crime:
        raise HTTPException(status_code=404, detail="Crime not found")
    
    # Validate requirements
    active_crew = len([c for c in me.crew if c.status == "active"])
    if crime["crew_required"] > active_crew:
        raise HTTPException(status_code=400, detail="Not enough crew members")
    
    if me.energy < crime["energy"]:
        raise HTTPException(status_code=400, detail="Not enough energy")
    
    if "weapon" in crime["requirements"] and not me.equipped_weapon:
        raise HTTPException(status_code=400, detail="Weapon required")
    
    # Execute crime
    me.energy -= crime["energy"]
    me.heat = min(100, me.heat + crime["heat"])
    
    # Calculate success chance
    base_success = 0.4
    crew_bonus = min(0.3, active_crew * 0.02)
    stat_bonus = min(0.2, (me.strength + me.agility + me.intelligence) / 150)
    risk_penalty = crime["risk_level"] * 0.05
    
    success_chance = base_success + crew_bonus + stat_bonus - risk_penalty
    success = random.random() < success_chance
    
    result = {
        "success": success,
        "crime": crime["name"],
        "message": ""
    }
    
    if success:
        payout = random.randint(*crime["payout"])
        me.money += payout
        exp_gain = crime["risk_level"] * 10
        
        # Level up check
        me.experience += exp_gain
        new_level = 1 + (me.experience // 100)
        if new_level > me.level:
            me.level = new_level
            me.max_energy += 10
            result["levelUp"] = True
        
        result["payout"] = payout
        result["experience"] = exp_gain
        result["message"] = f"Successfully completed {crime['name']}! Earned ${payout:,}"
        
        # Crew experience
        for member in me.crew:
            if member.status == "active":
                member.experience += 5
                if member.experience > 100:
                    member.skill = min(100, member.skill + 1)
                    member.experience = 0
        
    else:
        # Failure consequences
        damage = random.randint(10, 30)
        me.health -= damage
        
        # Injure random crew member
        active_members = [c for c in me.crew if c.status == "active"]
        if active_members:
            victim = random.choice(active_members)
            victim.status = "injured"
            victim.loyalty = max(0, victim.loyalty - 5)
        
        result["damage"] = damage
        result["message"] = f"Operation failed! Took {damage} damage and lost crew loyalty."
        
        if me.health <= 0:
            me.health = 50
            me.money = max(0, me.money - 1000)
            result["hospitalized"] = True
            result["message"] += " Hospitalized and charged $1,000 medical fees."
    
    db.commit()
    result["player"] = player_to_dict(me, db)
    return result


# =========================
# BLACK MARKET
# =========================
@app.get("/market")
def get_market(me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get current market prices with trends"""
    prices = get_or_create_market(db, me)
    
    market_data = {}
    for category, items in BLACK_MARKET.items():
        market_data[category] = []
        for item in items:
            price_info = prices.get(category, {}).get(item["id"], {})
            market_data[category].append({
                **item,
                "currentPrice": price_info.get("price", item["basePrice"]),
                "trend": price_info.get("trend", "stable")
            })
    
    return {"market": market_data, "location": me.location}


@app.post("/market/buy")
def buy_item(data: MarketTransactionIn, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Buy item from black market"""
    if data.category not in BLACK_MARKET:
        raise HTTPException(status_code=404, detail="Category not found")
    
    item = next((i for i in BLACK_MARKET[data.category] if i["id"] == data.item_id), None)
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    
    prices = get_or_create_market(db, me)
    current_price = prices.get(data.category, {}).get(data.item_id, {}).get("price", item["basePrice"])
    total_cost = current_price * data.quantity
    
    if me.money < total_cost:
        raise HTTPException(status_code=400, detail="Not enough money")
    
    me.money -= total_cost
    
    # Add to inventory
    existing = db.query(InventoryDB).filter(
        InventoryDB.player_id == me.id,
        InventoryDB.item_type == data.category,
        InventoryDB.item_id == data.item_id
    ).first()
    
    if existing:
        existing.quantity += data.quantity
    else:
        db.add(InventoryDB(
            player_id=me.id,
            item_type=data.category,
            item_id=data.item_id,
            quantity=data.quantity
        ))
    
    # Auto-equip weapons if none equipped
    if data.category == "weapons" and not me.equipped_weapon:
        me.equipped_weapon = data.item_id
    
    db.commit()
    
    return {
        "message": f"Bought {data.quantity}x {item['name']}",
        "item": item,
        "totalCost": total_cost,
        "player": player_to_dict(me, db)
    }


@app.post("/market/sell")
def sell_item(data: MarketTransactionIn, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Sell item to black market"""
    inventory = db.query(InventoryDB).filter(
        InventoryDB.player_id == me.id,
        InventoryDB.item_type == data.category,
        InventoryDB.item_id == data.item_id
    ).first()
    
    if not inventory or inventory.quantity < data.quantity:
        raise HTTPException(status_code=400, detail="Not enough items to sell")
    
    prices = get_or_create_market(db, me)
    current_price = prices.get(data.category, {}).get(data.item_id, {}).get("price", 100)
    total_sale = int(current_price * data.quantity * 0.8)  # 80% sell price
    
    me.money += total_sale
    inventory.quantity -= data.quantity
    
    if inventory.quantity <= 0:
        db.delete(inventory)
        # Unequip if sold all
        if data.category == "weapons" and me.equipped_weapon == data.item_id:
            me.equipped_weapon = None
    
    db.commit()
    
    return {
        "message": f"Sold {data.quantity}x items",
        "totalSale": total_sale,
        "player": player_to_dict(me, db)
    }


@app.post("/inventory/equip")
def equip_item(data: MarketTransactionIn, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Equip weapon from inventory"""
    if data.category != "weapons":
        raise HTTPException(status_code=400, detail="Can only equip weapons")
    
    inventory = db.query(InventoryDB).filter(
        InventoryDB.player_id == me.id,
        InventoryDB.item_type == data.category,
        InventoryDB.item_id == data.item_id
    ).first()
    
    if not inventory:
        raise HTTPException(status_code=404, detail="Item not in inventory")
    
    me.equipped_weapon = data.item_id
    db.commit()
    
    return {
        "message": "Weapon equipped",
        "player": player_to_dict(me, db)
    }


# =========================
# TURF WAR
# =========================
@app.get("/turfs")
def get_turfs(me: PlayerDB = Depends(get_current_user)):
    """Get all turfs and their status"""
    turfs = []
    for tid, district in DISTRICTS.items():
        is_controlled = tid in (me.controlled_turfs or [])
        turfs.append({
            "id": tid,
            "name": district["name"],
            "icon": district["icon"],
            "color": district["color"],
            "danger": district["danger"],
            "income": district["income"],
            "controlled": is_controlled,
            "owner": "Your Crew" if is_controlled else "Enemy Syndicate",
            "canAttack": not is_controlled and me.energy >= 50
        })
    return {"turfs": turfs, "dailyIncome": sum(DISTRICTS[t]["income"] for t in (me.controlled_turfs or []))}


@app.post("/turfs/attack")
def attack_turf(data: TurfAttackIn, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Attack enemy turf"""
    if data.turf_id not in DISTRICTS:
        raise HTTPException(status_code=404, detail="Turf not found")
    
    if data.turf_id in (me.controlled_turfs or []):
        raise HTTPException(status_code=400, detail="Already controlled")
    
    if me.energy < 50:
        raise HTTPException(status_code=400, detail="Need 50 energy to attack")
    
    district = DISTRICTS[data.turf_id]
    active_crew = len([c for c in me.crew if c.status == "active"])
    
    if active_crew < 3:
        raise HTTPException(status_code=400, detail="Need at least 3 active crew members")
    
    me.energy -= 50
    
    # Combat calculation
    player_power = (me.strength * 3) + (me.agility * 2) + sum(c.skill for c in me.crew if c.status == "active")
    enemy_power = district["danger"] * 100 + random.randint(50, 150)
    
    result = {
        "success": player_power > enemy_power,
        "playerPower": player_power,
        "enemyPower": enemy_power
    }
    
    if result["success"]:
        # Take control
        current_turfs = list(me.controlled_turfs or [])
        current_turfs.append(data.turf_id)
        me.controlled_turfs = current_turfs
        
        # Rewards
        me.reputation += 50
        me.money += district["income"]
        result["message"] = f"Victory! Seized control of {district['name']}"
        result["reputationGain"] = 50
        
        # Crew gains
        for member in me.crew:
            if member.status == "active":
                member.experience += 20
                member.skill = min(100, member.skill + random.randint(1, 3))
    else:
        # Defeat consequences
        casualties = random.randint(1, min(2, active_crew))
        injured = random.sample([c for c in me.crew if c.status == "active"], casualties)
        
        for member in injured:
            member.status = "injured"
            member.loyalty = max(0, member.loyalty - 10)
        
        me.health -= random.randint(20, 40)
        result["message"] = f"Defeat! Lost the turf war. {casualties} crew members injured."
        result["casualties"] = casualties
        
        if me.health <= 0:
            me.health = 30
            result["hospitalized"] = True
    
    db.commit()
    result["player"] = player_to_dict(me, db)
    return result


# =========================
# CREW MANAGEMENT
# =========================
@app.get("/crew")
def get_crew(me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get detailed crew info"""
    return {
        "crew": [
            {
                "id": c.id,
                "name": c.name,
                "role": CREW_ROLES.get(c.role, {}).get("name", c.role),
                "roleId": c.role,
                "skill": c.skill,
                "loyalty": c.loyalty,
                "status": c.status,
                "experience": c.experience,
                "canHeal": c.status == "injured" and me.money >= 500
            }
            for c in me.crew
        ],
        "maxCrew": me.crew_size,
        "morale": me.crew_morale
    }


@app.post("/crew/heal/{crew_id}")
def heal_crew(crew_id: int, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Heal injured crew member"""
    member = db.query(CrewDB).filter(CrewDB.id == crew_id, CrewDB.player_id == me.id).first()
    if not member:
        raise HTTPException(status_code=404, detail="Crew member not found")
    
    if member.status != "injured":
        raise HTTPException(status_code=400, detail="Crew member is not injured")
    
    cost = 500
    if me.money < cost:
        raise HTTPException(status_code=400, detail="Not enough money ($500 needed)")
    
    me.money -= cost
    member.status = "active"
    member.loyalty = min(100, member.loyalty + 5)
    
    db.commit()
    
    return {
        "message": f"{member.name} has recovered",
        "player": player_to_dict(me, db)
    }


@app.post("/crew/recruit")
def recruit_crew(me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Recruit new crew member (if under max)"""
    current_crew = len(me.crew)
    if current_crew >= me.crew_size:
        raise HTTPException(status_code=400, detail="Crew at maximum capacity")
    
    cost = 2000 * (current_crew + 1)
    if me.money < cost:
        raise HTTPException(status_code=400, detail=f"Need ${cost:,} to recruit")
    
    # Generate random crew member
    roles = list(CREW_ROLES.keys())
    role = random.choice(roles)
    names = ["Razor", "Spike", "Neo", "Cipher", "Phantom", "Venom", "Blade", "Ghost"]
    name = random.choice(names)
    
    # Ensure unique name
    existing_names = [c.name for c in me.crew]
    counter = 1
    base_name = name
    while name in existing_names:
        name = f"{base_name} {counter}"
        counter += 1
    
    new_crew = CrewDB(
        player_id=me.id,
        name=name,
        role=role,
        skill=random.randint(40, 70),
        loyalty=random.randint(60, 80)
    )
    
    me.money -= cost
    db.add(new_crew)
    db.commit()
    
    return {
        "message": f"Recruited {name} the {CREW_ROLES[role]['name']}",
        "crew": {
            "id": new_crew.id,
            "name": new_crew.name,
            "role": CREW_ROLES[role]["name"],
            "skill": new_crew.skill,
            "loyalty": new_crew.loyalty,
            "status": "active"
        },
        "player": player_to_dict(me, db)
    }


# =========================
# PvP COMBAT
# =========================
@app.get("/pvp/queue")
def pvp_queue(me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Find or create PvP match"""
    # Look for open match
    open_match = db.query(PvPMatchDB).filter(
        PvPMatchDB.status == "pending",
        PvPMatchDB.attacker != me.username
    ).first()
    
    if open_match:
        # Join existing
        open_match.defender = me.username
        open_match.status = "active"
        open_match.turn = open_match.attacker  # Attacker goes first
        db.commit()
        
        return {
            "matchId": open_match.id,
            "status": "active",
            "role": "defender",
            "opponent": open_match.attacker,
            "yourHp": 100,
            "enemyHp": 100,
            "turn": open_match.attacker
        }
    
    # Create new match
    match = PvPMatchDB(
        attacker=me.username,
        status="pending"
    )
    db.add(match)
    db.commit()
    
    return {
        "matchId": match.id,
        "status": "waiting",
        "role": "attacker",
        "message": "Waiting for opponent..."
    }


@app.get("/pvp/match/{match_id}")
def get_match(match_id: int, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Get match status"""
    match = db.query(PvPMatchDB).filter(PvPMatchDB.id == match_id).first()
    if not match:
        raise HTTPException(status_code=404, detail="Match not found")
    
    if me.username not in (match.attacker, match.defender):
        raise HTTPException(status_code=403, detail="Not your match")
    
    is_attacker = me.username == match.attacker
    opponent = match.defender if is_attacker else match.attacker
    
    return {
        "matchId": match.id,
        "status": match.status,
        "yourHp": match.a_hp if is_attacker else match.b_hp,
        "enemyHp": match.b_hp if is_attacker else match.a_hp,
        "turn": match.turn,
        "isYourTurn": match.turn == me.username,
        "opponent": opponent,
        "winner": match.winner,
        "log": json.loads(match.log) if match.log else []
    }


@app.post("/pvp/action")
def pvp_action(data: PvPActionIn, me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Execute PvP action"""
    match = db.query(PvPMatchDB).filter(PvPMatchDB.id == data.match_id).first()
    if not match or match.status != "active":
        raise HTTPException(status_code=400, detail="Match not active")
    
    if match.turn != me.username:
        raise HTTPException(status_code=400, detail="Not your turn")
    
    is_attacker = me.username == match.attacker
    opponent_name = match.defender if is_attacker else match.attacker
    
    # Calculate damage
    base_damage = (me.strength * 2) + random.randint(5, 15)
    if me.equipped_weapon:
        weapon = next((w for cat in BLACK_MARKET.values() for w in cat if w["id"] == me.equipped_weapon), None)
        if weapon:
            base_damage += weapon.get("damage", 0)
    
    # Defense reduces damage
    if data.action == "defend":
        base_damage = int(base_damage * 0.6)
    
    # Apply damage
    if is_attacker:
        match.b_hp = max(0, match.b_hp - base_damage)
        match.turn = match.defender
    else:
        match.a_hp = max(0, match.a_hp - base_damage)
        match.turn = match.attacker
    
    # Log action
    log = json.loads(match.log) if match.log else []
    log.append({
        "player": me.username,
        "action": data.action,
        "damage": base_damage,
        "timestamp": datetime.utcnow().isoformat()
    })
    match.log = json.dumps(log)
    
    # Check win
    if match.a_hp <= 0 or match.b_hp <= 0:
        match.status = "completed"
        match.winner = me.username
        match.resolved_at = datetime.utcnow()
        
        # Rewards
        me.wins += 1
        me.money += 500
        me.reputation += 25
        me.experience += 50
        
        # Update opponent
        opponent = db.query(PlayerDB).filter(PlayerDB.username == opponent_name).first()
        if opponent:
            opponent.losses += 1
    
    db.commit()
    
    return {
        "damage": base_damage,
        "match": {
            "matchId": match.id,
            "status": match.status,
            "yourHp": match.a_hp if is_attacker else match.b_hp,
            "enemyHp": match.b_hp if is_attacker else match.a_hp,
            "turn": match.turn,
            "winner": match.winner
        },
        "player": player_to_dict(me, db)
    }


# =========================
# REST & RECOVERY
# =========================
@app.post("/rest")
def rest(me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Recover energy and reduce heat"""
    me.energy = min(me.max_energy, me.energy + 40)
    me.heat = max(0, me.heat - 5)
    
    # Heal slightly
    me.health = min(me.max_health, me.health + 10)
    
    db.commit()
    
    return {
        "message": "Rested. Energy +40, Heat -5, Health +10",
        "player": player_to_dict(me, db)
    }


@app.post("/hospital")
def hospital(me: PlayerDB = Depends(get_current_user), db: Session = Depends(get_db)):
    """Full heal at hospital (costs money)"""
    if me.health >= me.max_health:
        return {"message": "Already at full health", "player": player_to_dict(me, db)}
    
    cost = (me.max_health - me.health) * 10
    if me.money < cost:
        raise HTTPException(status_code=400, detail=f"Need ${cost} for treatment")
    
    me.money -= cost
    me.health = me.max_health
    me.heat = max(0, me.heat - 10)  # Hospital reduces heat
    
    db.commit()
    
    return {
        "message": f"Fully healed for ${cost}",
        "player": player_to_dict(me, db)
    }


# =========================
# LEADERBOARD
# =========================
@app.get("/leaderboard")
def leaderboard(limit: int = 20, db: Session = Depends(get_db)):
    """Get top players"""
    players = db.query(PlayerDB).order_by(
        PlayerDB.reputation.desc(),
        PlayerDB.money.desc()
    ).limit(limit).all()
    
    return {
        "leaders": [
            {
                "rank": i + 1,
                "username": p.username,
                "level": p.level,
                "reputation": p.reputation,
                "money": p.money,
                "wins": p.wins,
                "controlledTurfs": len(p.controlled_turfs or [])
            }
            for i, p in enumerate(players)
        ]
    }


# =========================
# ADMIN ENDPOINTS
# =========================
def require_admin(x_admin_key: Optional[str] = Header(default=None)):
    if not x_admin_key or x_admin_key != ADMIN_KEY:
        raise HTTPException(status_code=403, detail="Admin key required")


@app.post("/admin/money", dependencies=[Depends(require_admin)])
def admin_money(username: str, amount: float, db: Session = Depends(get_db)):
    player = db.query(PlayerDB).filter(PlayerDB.username == username).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    player.money += amount
    db.commit()
    
    return {"message": f"Added ${amount} to {username}", "player": player_to_dict(player, db)}


@app.post("/admin/reset", dependencies=[Depends(require_admin)])
def admin_reset(username: str, db: Session = Depends(get_db)):
    player = db.query(PlayerDB).filter(PlayerDB.username == username).first()
    if not player:
        raise HTTPException(status_code=404, detail="Player not found")
    
    # Reset stats
    player.money = 5000
    player.health = 100
    player.energy = 100
    player.heat = 0
    player.reputation = 100
    player.level = 1
    player.experience = 0
    player.location = "downtown"
    player.controlled_turfs = ["downtown", "industrial"]
    player.equipped_weapon = None
    
    # Clear inventory and crew
    db.query(InventoryDB).filter(InventoryDB.player_id == player.id).delete()
    db.query(CrewDB).filter(CrewDB.player_id == player.id).delete()
    
    db.commit()
    
    # Recreate defaults
    create_default_crew(db, player)
    
    return {"message": f"Reset {username}", "player": player_to_dict(player, db)}


# WebSocket for real-time updates (optional enhancement)
@app.websocket("/ws/{username}")
async def websocket_endpoint(websocket: WebSocket, username: str):
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_text()
            # Handle real-time updates (market prices, PvP invites, etc.)
            await websocket.send_text(f"Echo: {data}")
    except WebSocketDisconnect:
        pass

from fastapi import FastAPI, APIRouter, HTTPException, Depends, UploadFile, File, status
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials
from fastapi.staticfiles import StaticFiles
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
import os
import logging
from pathlib import Path
from pydantic import BaseModel, EmailStr
from typing import List, Optional
import uuid
from datetime import datetime, timedelta
import sqlite3
import jwt
from passlib.context import CryptContext
import shutil

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# SQLite setup
DB_PATH = ROOT_DIR / "blog_platform.db"
UPLOADS_DIR = ROOT_DIR / "uploads"
UPLOADS_DIR.mkdir(exist_ok=True)

# JWT settings
SECRET_KEY = os.environ.get('SECRET_KEY', 'your-secret-key-change-in-production')
ALGORITHM = "HS256"
ACCESS_TOKEN_EXPIRE_MINUTES = 30 * 24 * 60  # 30 days

# Password hashing
pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")
security = HTTPBearer()

# Create the main app
app = FastAPI()
api_router = APIRouter(prefix="/api")

# Database initialization
def init_db():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    # Users table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS users (
            id TEXT PRIMARY KEY,
            username TEXT UNIQUE NOT NULL,
            email TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            bio TEXT DEFAULT '',
            profile_pic TEXT DEFAULT '',
            banner_pic TEXT DEFAULT '',
            created_at TEXT NOT NULL
        )
    ''')
    
    # Blogs table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS blogs (
            id TEXT PRIMARY KEY,
            user_id TEXT NOT NULL,
            title TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Comments table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS comments (
            id TEXT PRIMARY KEY,
            blog_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            content TEXT NOT NULL,
            created_at TEXT NOT NULL,
            FOREIGN KEY (blog_id) REFERENCES blogs(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    # Favorites table
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS favorites (
            id TEXT PRIMARY KEY,
            blog_id TEXT NOT NULL,
            user_id TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(blog_id, user_id),
            FOREIGN KEY (blog_id) REFERENCES blogs(id),
            FOREIGN KEY (user_id) REFERENCES users(id)
        )
    ''')
    
    conn.commit()
    conn.close()

init_db()

# Helper functions
def get_db():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn

def hash_password(password: str) -> str:
    return pwd_context.hash(password)

def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)

def create_access_token(data: dict):
    to_encode = data.copy()
    expire = datetime.utcnow() + timedelta(minutes=ACCESS_TOKEN_EXPIRE_MINUTES)
    to_encode.update({"exp": expire})
    encoded_jwt = jwt.encode(to_encode, SECRET_KEY, algorithm=ALGORITHM)
    return encoded_jwt

def decode_token(token: str):
    try:
        payload = jwt.decode(token, SECRET_KEY, algorithms=[ALGORITHM])
        return payload
    except jwt.ExpiredSignatureError:
        raise HTTPException(status_code=401, detail="Token has expired")
    except jwt.JWTError:
        raise HTTPException(status_code=401, detail="Could not validate credentials")

async def get_current_user(credentials: HTTPAuthorizationCredentials = Depends(security)):
    token = credentials.credentials
    payload = decode_token(token)
    user_id = payload.get("sub")
    if user_id is None:
        raise HTTPException(status_code=401, detail="Invalid authentication credentials")
    return user_id

# Pydantic Models
class UserRegister(BaseModel):
    username: str
    email: EmailStr
    password: str

class UserLogin(BaseModel):
    email: EmailStr
    password: str

class UserProfile(BaseModel):
    id: str
    username: str
    email: str
    bio: str
    profile_pic: str
    banner_pic: str
    created_at: str

class UserUpdate(BaseModel):
    bio: Optional[str] = None

class BlogCreate(BaseModel):
    title: str
    content: str

class BlogResponse(BaseModel):
    id: str
    user_id: str
    username: str
    profile_pic: str
    title: str
    content: str
    created_at: str
    updated_at: str
    favorites_count: int
    is_favorited: bool = False

class CommentCreate(BaseModel):
    content: str

class CommentResponse(BaseModel):
    id: str
    blog_id: str
    user_id: str
    username: str
    profile_pic: str
    content: str
    created_at: str

# Auth Routes
@api_router.post("/auth/register")
async def register(user: UserRegister):
    conn = get_db()
    cursor = conn.cursor()
    
    # Check if user exists
    cursor.execute("SELECT id FROM users WHERE email = ? OR username = ?", (user.email, user.username))
    if cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=400, detail="Email or username already registered")
    
    # Create user
    user_id = str(uuid.uuid4())
    password_hash = hash_password(user.password)
    created_at = datetime.utcnow().isoformat()
    
    cursor.execute(
        "INSERT INTO users (id, username, email, password_hash, created_at) VALUES (?, ?, ?, ?, ?)",
        (user_id, user.username, user.email, password_hash, created_at)
    )
    conn.commit()
    conn.close()
    
    # Create token
    access_token = create_access_token(data={"sub": user_id})
    return {"access_token": access_token, "token_type": "bearer"}

@api_router.post("/auth/login")
async def login(user: UserLogin):
    conn = get_db()
    cursor = conn.cursor()
    
    cursor.execute("SELECT id, password_hash FROM users WHERE email = ?", (user.email,))
    result = cursor.fetchone()
    conn.close()
    
    if not result or not verify_password(user.password, result['password_hash']):
        raise HTTPException(status_code=401, detail="Invalid credentials")
    
    access_token = create_access_token(data={"sub": result['id']})
    return {"access_token": access_token, "token_type": "bearer"}

# User Routes
@api_router.get("/users/me", response_model=UserProfile)
async def get_current_user_profile(user_id: str = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return dict(user)

@api_router.put("/users/me")
async def update_user_profile(update: UserUpdate, user_id: str = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    
    if update.bio is not None:
        cursor.execute("UPDATE users SET bio = ? WHERE id = ?", (update.bio, user_id))
    
    conn.commit()
    conn.close()
    return {"message": "Profile updated successfully"}

@api_router.post("/users/upload-image")
async def upload_image(file: UploadFile = File(...), image_type: str = "profile", user_id: str = Depends(get_current_user)):
    # Save file
    file_extension = file.filename.split('.')[-1]
    filename = f"{user_id}_{image_type}_{uuid.uuid4()}.{file_extension}"
    file_path = UPLOADS_DIR / filename
    
    with open(file_path, "wb") as buffer:
        shutil.copyfileobj(file.file, buffer)
    
    # Update user record
    conn = get_db()
    cursor = conn.cursor()
    
    if image_type == "profile":
        cursor.execute("UPDATE users SET profile_pic = ? WHERE id = ?", (filename, user_id))
    elif image_type == "banner":
        cursor.execute("UPDATE users SET banner_pic = ? WHERE id = ?", (filename, user_id))
    
    conn.commit()
    conn.close()
    
    return {"filename": filename, "url": f"/uploads/{filename}"}

@api_router.get("/users/{user_id}", response_model=UserProfile)
async def get_user_profile(user_id: str):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    conn.close()
    
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    
    return dict(user)

# Blog Routes
@api_router.post("/blogs")
async def create_blog(blog: BlogCreate, user_id: str = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    
    blog_id = str(uuid.uuid4())
    now = datetime.utcnow().isoformat()
    
    cursor.execute(
        "INSERT INTO blogs (id, user_id, title, content, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?)",
        (blog_id, user_id, blog.title, blog.content, now, now)
    )
    conn.commit()
    conn.close()
    
    return {"id": blog_id, "message": "Blog created successfully"}

@api_router.get("/blogs", response_model=List[BlogResponse])
async def get_blogs(user_id: Optional[str] = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    
    query = '''
        SELECT 
            b.id, b.user_id, b.title, b.content, b.created_at, b.updated_at,
            u.username, u.profile_pic,
            COUNT(DISTINCT f.id) as favorites_count
        FROM blogs b
        LEFT JOIN users u ON b.user_id = u.id
        LEFT JOIN favorites f ON b.id = f.blog_id
        GROUP BY b.id
        ORDER BY favorites_count DESC, b.created_at DESC
    '''
    
    cursor.execute(query)
    blogs = cursor.fetchall()
    
    # Check if current user favorited each blog
    result = []
    for blog in blogs:
        blog_dict = dict(blog)
        cursor.execute(
            "SELECT id FROM favorites WHERE blog_id = ? AND user_id = ?",
            (blog['id'], user_id)
        )
        blog_dict['is_favorited'] = cursor.fetchone() is not None
        result.append(blog_dict)
    
    conn.close()
    return result

@api_router.get("/blogs/search", response_model=List[BlogResponse])
async def search_blogs(keyword: str, user_id: Optional[str] = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    
    query = '''
        SELECT 
            b.id, b.user_id, b.title, b.content, b.created_at, b.updated_at,
            u.username, u.profile_pic,
            COUNT(DISTINCT f.id) as favorites_count
        FROM blogs b
        LEFT JOIN users u ON b.user_id = u.id
        LEFT JOIN favorites f ON b.id = f.blog_id
        WHERE b.title LIKE ? OR b.content LIKE ?
        GROUP BY b.id
        ORDER BY favorites_count DESC, b.created_at DESC
    '''
    
    search_term = f"%{keyword}%"
    cursor.execute(query, (search_term, search_term))
    blogs = cursor.fetchall()
    
    result = []
    for blog in blogs:
        blog_dict = dict(blog)
        cursor.execute(
            "SELECT id FROM favorites WHERE blog_id = ? AND user_id = ?",
            (blog['id'], user_id)
        )
        blog_dict['is_favorited'] = cursor.fetchone() is not None
        result.append(blog_dict)
    
    conn.close()
    return result

@api_router.get("/blogs/{blog_id}", response_model=BlogResponse)
async def get_blog(blog_id: str, user_id: Optional[str] = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    
    query = '''
        SELECT 
            b.id, b.user_id, b.title, b.content, b.created_at, b.updated_at,
            u.username, u.profile_pic,
            COUNT(DISTINCT f.id) as favorites_count
        FROM blogs b
        LEFT JOIN users u ON b.user_id = u.id
        LEFT JOIN favorites f ON b.id = f.blog_id
        WHERE b.id = ?
        GROUP BY b.id
    '''
    
    cursor.execute(query, (blog_id,))
    blog = cursor.fetchone()
    
    if not blog:
        conn.close()
        raise HTTPException(status_code=404, detail="Blog not found")
    
    blog_dict = dict(blog)
    cursor.execute(
        "SELECT id FROM favorites WHERE blog_id = ? AND user_id = ?",
        (blog_id, user_id)
    )
    blog_dict['is_favorited'] = cursor.fetchone() is not None
    
    conn.close()
    return blog_dict

@api_router.get("/users/{user_id}/blogs", response_model=List[BlogResponse])
async def get_user_blogs(user_id: str, current_user_id: Optional[str] = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    
    query = '''
        SELECT 
            b.id, b.user_id, b.title, b.content, b.created_at, b.updated_at,
            u.username, u.profile_pic,
            COUNT(DISTINCT f.id) as favorites_count
        FROM blogs b
        LEFT JOIN users u ON b.user_id = u.id
        LEFT JOIN favorites f ON b.id = f.blog_id
        WHERE b.user_id = ?
        GROUP BY b.id
        ORDER BY b.created_at DESC
    '''
    
    cursor.execute(query, (user_id,))
    blogs = cursor.fetchall()
    
    result = []
    for blog in blogs:
        blog_dict = dict(blog)
        cursor.execute(
            "SELECT id FROM favorites WHERE blog_id = ? AND user_id = ?",
            (blog['id'], current_user_id)
        )
        blog_dict['is_favorited'] = cursor.fetchone() is not None
        result.append(blog_dict)
    
    conn.close()
    return result

# Comment Routes
@api_router.post("/blogs/{blog_id}/comments")
async def add_comment(blog_id: str, comment: CommentCreate, user_id: str = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    
    # Check if blog exists
    cursor.execute("SELECT id FROM blogs WHERE id = ?", (blog_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Blog not found")
    
    comment_id = str(uuid.uuid4())
    created_at = datetime.utcnow().isoformat()
    
    cursor.execute(
        "INSERT INTO comments (id, blog_id, user_id, content, created_at) VALUES (?, ?, ?, ?, ?)",
        (comment_id, blog_id, user_id, comment.content, created_at)
    )
    conn.commit()
    conn.close()
    
    return {"id": comment_id, "message": "Comment added successfully"}

@api_router.get("/blogs/{blog_id}/comments", response_model=List[CommentResponse])
async def get_comments(blog_id: str):
    conn = get_db()
    cursor = conn.cursor()
    
    query = '''
        SELECT c.*, u.username, u.profile_pic
        FROM comments c
        LEFT JOIN users u ON c.user_id = u.id
        WHERE c.blog_id = ?
        ORDER BY c.created_at DESC
    '''
    
    cursor.execute(query, (blog_id,))
    comments = cursor.fetchall()
    conn.close()
    
    return [dict(comment) for comment in comments]

# Favorite Routes
@api_router.post("/blogs/{blog_id}/favorite")
async def toggle_favorite(blog_id: str, user_id: str = Depends(get_current_user)):
    conn = get_db()
    cursor = conn.cursor()
    
    # Check if blog exists
    cursor.execute("SELECT id FROM blogs WHERE id = ?", (blog_id,))
    if not cursor.fetchone():
        conn.close()
        raise HTTPException(status_code=404, detail="Blog not found")
    
    # Check if already favorited
    cursor.execute("SELECT id FROM favorites WHERE blog_id = ? AND user_id = ?", (blog_id, user_id))
    existing = cursor.fetchone()
    
    if existing:
        # Remove favorite
        cursor.execute("DELETE FROM favorites WHERE blog_id = ? AND user_id = ?", (blog_id, user_id))
        conn.commit()
        conn.close()
        return {"favorited": False, "message": "Removed from favorites"}
    else:
        # Add favorite
        favorite_id = str(uuid.uuid4())
        created_at = datetime.utcnow().isoformat()
        cursor.execute(
            "INSERT INTO favorites (id, blog_id, user_id, created_at) VALUES (?, ?, ?, ?)",
            (favorite_id, blog_id, user_id, created_at)
        )
        conn.commit()
        conn.close()
        return {"favorited": True, "message": "Added to favorites"}

# Include router
app.include_router(api_router)

# Mount uploads directory
app.mount("/uploads", StaticFiles(directory=str(UPLOADS_DIR)), name="uploads")

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=os.environ.get('CORS_ORIGINS', '*').split(','),
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)